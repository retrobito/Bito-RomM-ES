"""
Download utilities for ROMs, BIOS, and cover art
"""

import os
import shutil
import threading
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional

from api.romm_client import DownloadCancelled, RomMClient, RomMError, is_multi_file
from config.settings import AppSettings
from platforms.bios import plan_bios
from platforms.profiles import system_extensions
from utils.download_index import DownloadIndex
from utils.files import (
    arrange_game_folder, extract_zip, flatten_single_folder, image_for_esde,
    media_stem, safe_name,
)

ESDE_IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg")


class FolderUnavailable(Exception):
    """A folder the user chose isn't set, or isn't there (e.g. drive unplugged)"""


@dataclass
class DownloadResult:
    """Result of a download operation"""
    success: bool
    path: Optional[Path] = None
    error: Optional[str] = None
    extra_paths: List[Path] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    cancelled: bool = False


def require_folder(path: str, label: str) -> Path:
    """
    The folder as a Path, or FolderUnavailable if it isn't set or doesn't exist.

    Never create a missing top-level folder: if it lives on an external drive
    that isn't connected, creating it would quietly fill the internal disk.
    """
    if not path:
        raise FolderUnavailable(f"No {label} is set. Choose one in Settings.")
    folder = Path(path)
    if not folder.is_dir():
        raise FolderUnavailable(
            f"The {label} ({folder}) isn't available. If it's on an external "
            "drive, check that the drive is connected."
        )
    return folder


class Downloader:
    """Handles downloading of ROMs, BIOS, and cover art"""

    def __init__(self, client: RomMClient, settings: AppSettings):
        self.client = client
        self.settings = settings
        self.index = DownloadIndex.at(settings.data_dir)

    # ROMs

    def download_rom(self, rom: dict,
                     progress_callback: Optional[Callable] = None,
                     cancel: Optional[threading.Event] = None,
                     stage_callback: Optional[Callable[[str], None]] = None) -> DownloadResult:
        """
        Download a ROM into its platform folder.

        stage_callback is told what is happening ("Downloading", "Finishing",
        "Unpacking"); progress_callback reports bytes for the current stage.
        """
        stage = stage_callback or (lambda name: None)
        try:
            roms_root = require_folder(self.settings.roms_folder, "ROMs folder")
            if self._platform_of(rom)[0] == "unknown":
                raise ValueError("RomM didn't say which platform this game belongs to")
            folder_name = self._platform_folder(rom)
            system_dir = roms_root / folder_name
            name = safe_name(rom.get("fs_name") or "")

            stage("Downloading")
            if is_multi_file(rom):
                entry = self._download_multi_file(rom, system_dir, name, folder_name,
                                                  progress_callback, cancel, stage)
            else:
                entry = self.client.download_rom(rom, system_dir / name,
                                                 progress_callback, cancel, stage)

            self.index.set(self.client.server_url, rom.get("id"),
                           entry.relative_to(roms_root).as_posix())
            return DownloadResult(success=True, path=entry)

        except DownloadCancelled:
            return DownloadResult(success=False, error="Download cancelled", cancelled=True)
        except (RomMError, FolderUnavailable, ValueError) as e:
            return DownloadResult(success=False, error=str(e))
        except OSError as e:
            return DownloadResult(success=False, error=f"Couldn't save the game: {e}")
        except Exception as e:
            return DownloadResult(success=False, error=f"Unexpected error: {str(e)}")

    def _download_multi_file(self, rom: dict, system_dir: Path, name: str, folder_name: str,
                             progress_callback, cancel, stage) -> Path:
        """
        RomM sends multi-file ROMs as one zip. Unpack it into a folder that
        ES-DE shows as a single game (see utils.files.arrange_game_folder).
        """
        system_dir.mkdir(parents=True, exist_ok=True)
        # Hidden while in progress, so ES-DE never sees a half-finished game
        zip_path = system_dir / f".{name}.bito-download.zip"
        staging = system_dir / f".{name}.bito-download"
        shutil.rmtree(staging, ignore_errors=True)
        try:
            self.client.download_rom(rom, zip_path, progress_callback, cancel, stage)
            if not zipfile.is_zipfile(zip_path):
                raise RomMError("The server didn't send a zip for this multi-file game")

            stage("Unpacking")

            def unpack_progress(done: int, total: int):
                if cancel is not None and cancel.is_set():
                    raise DownloadCancelled("Download cancelled")
                if progress_callback:
                    progress_callback(done, total)

            extract_zip(zip_path, staging, unpack_progress)
            zip_path.unlink()
            stage("Finishing")
            flatten_single_folder(staging)

            final = system_dir / arrange_game_folder(staging, name,
                                                     system_extensions(folder_name))
            if final.exists():
                raise ValueError(f"{final} already exists. Move or delete it, then try again.")
            staging.rename(final)
            return final
        finally:
            if zip_path.exists():
                zip_path.unlink()
            shutil.rmtree(staging, ignore_errors=True)

    def local_entry(self, rom: dict) -> Optional[Path]:
        """Where this ROM is on disk, or None if it isn't downloaded"""
        if not self.settings.roms_folder:
            return None
        roms_root = Path(self.settings.roms_folder)

        relative = self.index.get(self.client.server_url, rom.get("id"))
        if relative:
            entry = roms_root / relative
            if entry.exists():
                return entry

        try:
            name = safe_name(rom.get("fs_name") or "")
        except ValueError:
            return None
        system_dir = roms_root / self._platform_folder(rom)
        candidates = [system_dir / name]
        if is_multi_file(rom):
            candidates.append(system_dir / (name + ".m3u"))
        for entry in candidates:
            if entry.exists():
                return entry
        return None

    def is_rom_downloaded(self, rom: dict) -> bool:
        """Check if a ROM is already downloaded"""
        return self.local_entry(rom) is not None

    # Cover art

    def download_cover(self, rom: dict, entry: Optional[Path] = None) -> DownloadResult:
        """
        Save RomM's cover where ES-DE looks for it:
        <media>/<system>/covers/<ROM file name without extension>.png|.jpg
        """
        try:
            require_folder(self.settings.esde_media_path, "ES-DE media folder")
            entry = entry or self.local_entry(rom)
            if entry is None:
                return DownloadResult(success=False, error="The game isn't downloaded")

            data = self.client.get_rom_cover(rom)
            if not data:
                return DownloadResult(success=False, error="No cover art available")
            image = image_for_esde(data)
            if image is None:
                return DownloadResult(success=False, error="The cover isn't an image ES-DE can use")
            content, ext = image

            slug, fs_slug = self._platform_of(rom)
            covers = self.settings.get_media_dir(slug, "covers", fs_slug)
            covers.mkdir(parents=True, exist_ok=True)
            stem = media_stem(entry)
            destination = covers / (stem + ext)

            # ES-DE picks one image per game; drop any in another format
            for other in ESDE_IMAGE_EXTENSIONS:
                if other != ext:
                    old = covers / (stem + other)
                    if old.exists():
                        old.unlink()
            tmp = covers / f".{stem}{ext}.part"
            tmp.write_bytes(content)
            os.replace(tmp, destination)
            return DownloadResult(success=True, path=destination)

        except FolderUnavailable as e:
            return DownloadResult(success=False, error=str(e))
        except OSError as e:
            return DownloadResult(success=False, error=f"Couldn't save the cover: {e}")

    # BIOS

    def download_bios(self, firmware: dict, platform_slug: str,
                      progress_callback: Optional[Callable] = None,
                      cancel: Optional[threading.Event] = None) -> DownloadResult:
        """
        Download a BIOS/firmware file to every place it belongs.

        It is downloaded once, to the first destination, then copied to the
        others (e.g. Dolphin's user folder for the GameCube IPL).
        """
        try:
            require_folder(self.settings.bios_folder, "BIOS folder")
            file_name = safe_name(firmware.get("file_name") or "")
        except (FolderUnavailable, ValueError) as e:
            return DownloadResult(success=False, error=str(e))

        plan = plan_bios(
            file_name,
            platform_slug,
            self.settings.bios_folder,
            dolphin_user_dir=self.settings.dolphin_user_dir,
            pcsx2_bios_dir=self.settings.pcsx2_bios_dir,
        )
        if not plan.destinations:
            return DownloadResult(success=False, error=" ".join(plan.warnings),
                                  warnings=plan.warnings)

        first, *others = plan.destinations
        try:
            self.client.download_firmware(firmware, first.path, progress_callback, cancel)
            for dest in others:
                dest.path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(first.path, dest.path)
        except DownloadCancelled:
            return DownloadResult(success=False, error="Download cancelled", cancelled=True)
        except RomMError as e:
            return DownloadResult(success=False, error=str(e), warnings=plan.warnings)
        except OSError as e:
            return DownloadResult(success=False, error=f"Couldn't write BIOS file: {e}",
                                  warnings=plan.warnings)

        return DownloadResult(success=True, path=first.path,
                              extra_paths=[d.path for d in others],
                              warnings=plan.warnings)

    # Helpers

    @staticmethod
    def _platform_of(rom: dict):
        """RomM platform slug and server folder name for a ROM"""
        fs_slug = rom.get("platform_fs_slug")
        slug = rom.get("platform_slug") or fs_slug or "unknown"
        return slug, fs_slug

    def _platform_folder(self, rom: dict) -> str:
        slug, fs_slug = self._platform_of(rom)
        return self.settings.get_local_platform_folder(slug, fs_slug)
