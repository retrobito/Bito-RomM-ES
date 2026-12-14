"""
Download utilities for ROMs, BIOS, and cover art
"""

import os
import shutil
import threading
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Callable, List, Optional, Union

from api.romm_client import DownloadCancelled, RomMClient, RomMError, is_multi_file
from i18n import lower_first, tr
from config.settings import AppSettings
from platforms.bios import BiosPlan, plan_bios
from platforms.profiles import system_extensions
from utils.download_index import DownloadIndex
from utils.volumes import remove_appledouble

if TYPE_CHECKING:
    from config.cards import CardTarget
from utils.esde import (
    IMAGE_EXTENSIONS, MEDIA_TYPES, esde_is_running, game_details, media_sources,
    update_gamelist,
)
from utils.files import (  # noqa: F401 (FolderUnavailable is imported from here)
    FolderUnavailable, arrange_game_folder, extract_zip, flatten_single_folder,
    image_for_esde, media_stem, safe_name,
)


@dataclass
class DownloadResult:
    """Result of a download operation"""
    success: bool
    path: Optional[Path] = None
    error: Optional[str] = None
    extra_paths: List[Path] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    cancelled: bool = False
    saved: List[str] = field(default_factory=list)  # what was saved, for messages


def require_folder(path: str, label: str) -> Path:
    """
    The folder as a Path, or FolderUnavailable if it isn't set or doesn't exist.

    Never create a missing top-level folder: if it lives on an external drive
    that isn't connected, creating it would quietly fill the internal disk.
    """
    label = lower_first(label)
    if not path:
        raise FolderUnavailable(tr("No {label} is set. Choose one in Settings.", label=label))
    folder = Path(path)
    if not folder.is_dir():
        raise FolderUnavailable(tr(
            "The {label} ({folder}) isn't available. If it's on an external "
            "drive, check that the drive is connected.", label=label, folder=folder))
    return folder


def ensure_folder(path: str, label: str) -> Path:
    """
    Like require_folder, but creates the folder if the place it goes exists.

    For folders the app fills itself (e.g. ES-DE's media folder, which ES-DE
    only creates once it has scraped something). Still refuses when the
    parent is missing, which usually means the drive isn't connected.
    """
    if not path:
        raise FolderUnavailable(tr("No {label} is set. Choose one in Settings.",
                                   label=lower_first(label)))
    folder = Path(path)
    if folder.is_dir():
        return folder
    parent = folder.parent
    # Anything directly in /Volumes is a drive's mount point; never create one.
    if parent.is_dir() and parent != Path("/Volumes"):
        folder.mkdir()
        return folder
    return require_folder(path, label)  # raises with the "not available" message


class Downloader:
    """
    Handles downloading of ROMs, BIOS, and cover art.

    settings is where things go: the AppSettings (the computer's own
    folders) or a config.cards.CardTarget (an SD card or drive), which
    have the same folder properties.
    """

    def __init__(self, client: RomMClient, settings: Union[AppSettings, "CardTarget"]):
        self.client = client
        self.settings = settings
        self.is_card = getattr(settings, "is_card", False)
        self.index = DownloadIndex.at(settings.data_dir)

    @property
    def target_id(self) -> str:
        """Which destination this downloads to ("local" or a card's id)"""
        return self.settings.target_id

    @property
    def target_name(self) -> str:
        return self.settings.target_name

    def with_client(self, client: RomMClient) -> "Downloader":
        """The same destination with another RomM connection"""
        return self if client is self.client else Downloader(client, self.settings)

    # Folders

    def roms_root(self) -> Path:
        """The ROMs folder, ready to write to, or FolderUnavailable"""
        if self.is_card:
            return self.settings.folder("roms_folder", tr("ROMs folder"))
        return require_folder(self.settings.roms_folder, tr("ROMs folder"))

    def bios_root(self) -> Path:
        """The BIOS folder, ready to write to, or FolderUnavailable"""
        if self.is_card:
            return self.settings.folder("bios_folder", tr("BIOS folder"))
        return require_folder(self.settings.bios_folder, tr("BIOS folder"))

    def folder_problem(self, kind: str) -> Optional[str]:
        """
        Why downloads of kind ("roms" or "bios") can't start, or None if they
        can. Only looks: nothing is created.
        """
        label = tr("ROMs folder") if kind == "roms" else tr("BIOS folder")
        if self.is_card:
            return self.settings.problem(f"{kind}_folder", label)
        try:
            require_folder(self.settings.roms_folder if kind == "roms"
                           else self.settings.bios_folder, label)
        except FolderUnavailable as e:
            return str(e)
        return None

    def _media_root(self) -> Optional[Path]:
        """ES-DE's media folder; None if a card has none (artwork isn't wanted there)"""
        if self.is_card:
            if not self.settings.has_folder("media_folder"):
                return None
            return self.settings.folder("media_folder", tr("ES-DE media folder"))
        return ensure_folder(self.settings.esde_media_path, tr("ES-DE media folder"))

    def _gamelists_root(self) -> Optional[Path]:
        """ES-DE's gamelists folder; None if a card has none"""
        if self.is_card:
            if not self.settings.has_folder("gamelists_folder"):
                return None
            return self.settings.folder("gamelists_folder", tr("ES-DE gamelists folder"))
        return ensure_folder(self.settings.esde_gamelists_path, tr("ES-DE gamelists folder"))

    @property
    def saves_extras(self) -> bool:
        """Whether artwork and game details are saved (a card may have no ES-DE folders)"""
        if not self.is_card:
            return True
        return (self.settings.has_folder("media_folder") or
                self.settings.has_folder("gamelists_folder"))

    def _tidy(self, paths) -> None:
        """On a card, delete the ._ files macOS made for what was just written"""
        if self.is_card:
            self.settings.tidy(paths)

    # ROMs

    def download_rom(self, rom: dict,
                     progress_callback: Optional[Callable] = None,
                     cancel: Optional[threading.Event] = None,
                     stage_callback: Optional[Callable[[str], None]] = None) -> DownloadResult:
        """
        Download a ROM into its platform folder.

        stage_callback is told what is happening ("Downloading", "Finishing",
        "Unpacking", in English: the UI translates them); progress_callback
        reports bytes for the current stage.
        """
        stage = stage_callback or (lambda name: None)
        try:
            roms_root = self.roms_root()
            if self._platform_of(rom)[0] == "unknown":
                raise ValueError(tr("RomM didn't say which platform this game belongs to"))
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
            self._tidy([entry])
            return DownloadResult(success=True, path=entry)

        except DownloadCancelled:
            return DownloadResult(success=False, error=tr("Download cancelled"), cancelled=True)
        except (RomMError, FolderUnavailable, ValueError) as e:
            return DownloadResult(success=False, error=str(e))
        except OSError as e:
            return DownloadResult(success=False, error=tr("Couldn't save the game: {error}", error=e))
        except Exception as e:
            return DownloadResult(success=False, error=tr("Unexpected error: {error}", error=e))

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
                raise RomMError(tr("The server didn't send a zip for this multi-file game"))

            stage("Unpacking")

            def unpack_progress(done: int, total: int):
                if cancel is not None and cancel.is_set():
                    raise DownloadCancelled(tr("Download cancelled"))
                if progress_callback:
                    progress_callback(done, total)

            extract_zip(zip_path, staging, unpack_progress, skip_macos_junk=self.is_card)
            zip_path.unlink()
            stage("Finishing")
            # On FAT/exFAT drives macOS adds a ._ file for each file and folder
            # unpacked; they'd count as extra folders and "discs" below
            remove_appledouble([staging], system_dir)
            flatten_single_folder(staging)

            final = system_dir / arrange_game_folder(staging, name,
                                                     system_extensions(folder_name))
            if final.exists():
                raise ValueError(tr("{path} already exists. Move or delete it, then try again.", path=final))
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

    # Artwork and game details

    def _save_image(self, folder: Path, stem: str, data: bytes) -> Path:
        """Write an image as <folder>/<stem>.png|.jpg, replacing other formats"""
        image = image_for_esde(data)
        if image is None:
            raise ValueError(tr("not an image ES-DE can use"))
        content, ext = image
        folder.mkdir(parents=True, exist_ok=True)
        for other in IMAGE_EXTENSIONS:
            if other != ext:
                old = folder / (stem + other)
                if old.exists():
                    old.unlink()
        destination = folder / (stem + ext)
        tmp = folder / f".{stem}{ext}.part"
        tmp.write_bytes(content)
        os.replace(tmp, destination)
        return destination

    def download_cover(self, rom: dict, entry: Optional[Path] = None) -> DownloadResult:
        """
        Save RomM's cover where ES-DE looks for it:
        <media>/<system>/covers/<name ES-DE uses for the game>.png|.jpg
        """
        try:
            media_root = self._media_root()
            if media_root is None:
                return DownloadResult(success=False, error=tr("No ES-DE media folder is set"))
            entry = entry or self.local_entry(rom)
            if entry is None:
                return DownloadResult(success=False, error=tr("The game isn't downloaded"))
            data = self.client.get_rom_cover(rom)
            if not data:
                return DownloadResult(success=False, error=tr("No cover art available"))
            folder = media_root / entry.parent.name / "covers"
            path = self._save_image(folder, media_stem(entry), data)
            self._tidy([path])
            return DownloadResult(success=True, path=path)
        except FolderUnavailable as e:
            return DownloadResult(success=False, error=str(e))
        except ValueError as e:
            return DownloadResult(success=False, error=tr("The cover is {error}", error=e))
        except OSError as e:
            return DownloadResult(success=False, error=tr("Couldn't save the cover: {error}", error=e))

    def download_extras(self, rom: dict, entry: Optional[Path] = None,
                        cancel: Optional[threading.Event] = None,
                        stage_callback: Optional[Callable[[str], None]] = None) -> DownloadResult:
        """
        Save RomM's artwork and game details for ES-DE: each media type the
        user chose goes in <media>/<system>/<type>/, and the title,
        description, etc. go in <gamelists>/<system>/gamelist.xml.

        Missing artwork is normal and not reported. Anything that fails is
        listed in the result's warnings; the result only fails outright if
        the game itself can't be found or RomM can't be reached.
        """
        stage = stage_callback or (lambda name: None)
        entry = entry or self.local_entry(rom)
        if entry is None:
            return DownloadResult(success=False, error=tr("The game isn't downloaded"))

        stage("Getting game details")
        try:
            rom = {**rom, **(self.client.get_rom(rom.get("id")) or {})}
        except RomMError as e:
            return DownloadResult(success=False,
                                  error=tr("Couldn't get game details from RomM: {error}", error=e))

        # ES-DE names media and gamelists after the folder the game is in
        system = entry.parent.name
        stem = media_stem(entry)
        saved: List[str] = []
        warnings: List[str] = []
        labels = dict(MEDIA_TYPES)

        written: List[Path] = []  # tidied up afterwards on a card
        kinds = self.settings.esde_media_types
        if kinds:
            try:
                media_root = self._media_root()
                if media_root is None:
                    kinds = []  # a card without artwork
            except FolderUnavailable as e:
                warnings.append(tr("Artwork wasn't saved. {error}", error=e))
                kinds = []
        sources = media_sources(rom)

        for kind in kinds:
            if cancel is not None and cancel.is_set():
                self._tidy(written)
                return DownloadResult(success=False, error=tr("Download cancelled"),
                                      cancelled=True, warnings=warnings)
            label = tr(labels[kind])
            if kind != "covers" and kind not in sources:
                continue  # RomM doesn't have this one
            stage(tr("Saving {what}", what=lower_first(label)))
            folder = media_root / system / kind
            try:
                if kind == "covers":
                    data = self.client.get_rom_cover(rom)
                    if not data:
                        continue
                    written.append(self._save_image(folder, stem, data))
                elif kind in ("videos", "manuals"):
                    source = sources[kind]
                    ext = Path(source.split("?")[0]).suffix.lower()
                    ext = ext or (".mp4" if kind == "videos" else ".pdf")
                    folder.mkdir(parents=True, exist_ok=True)
                    self.client.download_asset(source, folder / (stem + ext), cancel)
                    written.append(folder / (stem + ext))
                else:
                    data = self.client.get_asset(sources[kind])
                    if not data:
                        warnings.append(tr("Couldn't download the {what} from RomM", what=lower_first(label)))
                        continue
                    written.append(self._save_image(folder, stem, data))
                saved.append(lower_first(label))
            except DownloadCancelled:
                self._tidy(written)
                return DownloadResult(success=False, error=tr("Download cancelled"),
                                      cancelled=True, warnings=warnings)
            except (RomMError, OSError, ValueError) as e:
                warnings.append(f"{label}: {e}")

        stage("Saving game details")
        try:
            gamelists = self._gamelists_root()
            if gamelists is not None:
                gamelist = gamelists / system / "gamelist.xml"
                update_gamelist(gamelist, entry.name, game_details(rom))
                written.append(gamelist.parent)  # with its backup (gamelist.xml.bak)
                saved.append(tr("game details"))
            if gamelists is not None and not self.is_card and esde_is_running():
                warnings.append(tr("ES-DE is open, so it won't show the new details until you "
                                   "quit and reopen it."))
        except FolderUnavailable as e:
            warnings.append(tr("Game details weren't saved. {error}", error=e))
        except (OSError, ET.ParseError) as e:
            warnings.append(tr("Couldn't update ES-DE's game list: {error}", error=e))

        self._tidy(written)
        return DownloadResult(success=True, path=entry, warnings=warnings, saved=saved)

    # BIOS

    def bios_plan(self, firmware: dict, platform_slug: str) -> BiosPlan:
        """Every place this BIOS file should be written, with any warnings"""
        try:
            file_name = safe_name(firmware.get("file_name") or "")
        except ValueError as e:
            return BiosPlan(warnings=[str(e)])
        return plan_bios(
            file_name,
            platform_slug,
            self.settings.bios_folder,
            dolphin_user_dir=self.settings.dolphin_user_dir,
            pcsx2_bios_dir=self.settings.pcsx2_bios_dir,
            armsx2_bios_dir=self.settings.armsx2_bios_dir,
        )

    def bios_status(self, firmware: dict, platform_slug: str) -> str:
        """
        "installed" if every copy is in place (with the right size),
        "partial" if only some are, "missing" if none are, or
        "unavailable" if there's nowhere to put it (e.g. no BIOS folder).
        """
        plan = self.bios_plan(firmware, platform_slug)
        if not plan.destinations:
            return "unavailable"
        size = firmware.get("file_size_bytes")

        def present(path: Path) -> bool:
            try:
                return path.is_file() and (not size or path.stat().st_size == int(size))
            except (OSError, ValueError):
                return False

        found = [present(d.path) for d in plan.destinations]
        if all(found):
            return "installed"
        return "partial" if any(found) else "missing"

    def download_bios(self, firmware: dict, platform_slug: str,
                      progress_callback: Optional[Callable] = None,
                      cancel: Optional[threading.Event] = None) -> DownloadResult:
        """
        Download a BIOS/firmware file to every place it belongs.

        It is downloaded once, to the first destination, then copied to the
        others (e.g. Dolphin's user folder for the GameCube IPL).
        """
        try:
            self.bios_root()
        except FolderUnavailable as e:
            return DownloadResult(success=False, error=str(e))

        plan = self.bios_plan(firmware, platform_slug)
        if not plan.destinations:
            return DownloadResult(success=False, error=" ".join(plan.warnings),
                                  warnings=plan.warnings)

        first, *others = plan.destinations
        warnings = list(plan.warnings)
        copied = []
        try:
            self.client.download_firmware(firmware, first.path, progress_callback, cancel)
            for dest in others:
                # Never create a missing emulator folder: it may be on a drive
                # that isn't connected
                if not dest.root.is_dir():
                    warnings.append(tr("Not copied for {name}: its folder ({folder}) "
                                       "isn't available. Check the folder in Settings.",
                                       name=dest.label, folder=dest.root))
                    continue
                dest.path.parent.mkdir(parents=True, exist_ok=True)
                if self.is_card:
                    shutil.copyfile(first.path, dest.path)  # no macOS attributes
                else:
                    shutil.copy2(first.path, dest.path)
                copied.append(dest.path)
        except DownloadCancelled:
            return DownloadResult(success=False, error=tr("Download cancelled"), cancelled=True)
        except RomMError as e:
            return DownloadResult(success=False, error=str(e), warnings=plan.warnings)
        except OSError as e:
            return DownloadResult(success=False, error=tr("Couldn't write the BIOS file: {error}", error=e),
                                  warnings=plan.warnings)

        self._tidy([first.path] + copied)
        return DownloadResult(success=True, path=first.path,
                              extra_paths=copied, warnings=warnings)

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
