"""
SD cards and external drives as download destinations.

A card is saved in the settings as a dict:

    {"id": "card-…", "name": "Retroid Pocket",       # the name the user gave it
     "volume_uuid": "…", "volume_name": "RP5",        # how it's recognised
     "roms_folder": "roms", "bios_folder": "bios",    # relative to the card
     "media_folder": "", "gamelists_folder": "",      # optional (ES-DE)
     "media_types": [...], "platform_folders": {...}}

Folders are stored relative to the card, so it works wherever it's mounted
(/Volumes/<name> changes if the card is renamed or two have the same name).
A card is recognised by its volume UUID, or by its name where the system
doesn't report one.

CardTarget gives the downloader the same folder properties as AppSettings,
pointing inside the card. Nothing about the Mac's own folders is used.
"""

import os
import sys
from pathlib import Path, PurePosixPath
from typing import Any, Dict, List, Optional

from i18n import lower_first, tr
from platforms.profiles import default_folder
from utils.esde import MEDIA_FOLDERS
from utils.files import FolderUnavailable
from utils.volumes import Volume, is_mounted, remove_appledouble

FOLDER_KEYS = ("roms_folder", "bios_folder", "media_folder", "gamelists_folder")

# Folders handhelds commonly use, looked for (in any case) when a card is added
_ROMS_GUESSES = ("roms",)
_BIOS_GUESSES = ("bios",)
_MEDIA_GUESSES = ("ES-DE/downloaded_media",)
_GAMELISTS_GUESSES = ("ES-DE/gamelists",)


def local_name() -> str:
    """What the computer's own folders are called as a destination"""
    return tr("This Mac") if sys.platform == "darwin" else tr("This Computer")


def clean_relative(text: str) -> str:
    """
    A folder typed or picked for a card, as a path relative to the card
    ("roms", "ES-DE/gamelists"), or "" if it's empty or tries to leave the card.
    """
    parts = [p for p in PurePosixPath(text.replace("\\", "/").strip()).parts
             if p not in ("/", ".")]
    if any(p == ".." for p in parts):
        return ""
    return "/".join(parts)


def relative_to_card(folder: str, mount: Path) -> Optional[str]:
    """A folder picked in the file browser, relative to the card, or None if it's not on it"""
    try:
        return clean_relative(Path(folder).resolve().relative_to(Path(mount).resolve()).as_posix())
    except (OSError, ValueError):
        return None


def _existing_folder(mount: Path, relative: str) -> str:
    """relative as it's spelled on the card (e.g. "ROMs" for "roms"), or "" if it isn't there"""
    current, found = mount, []
    for part in relative.split("/"):
        try:
            names = {n.lower(): n for n in os.listdir(current) if (current / n).is_dir()}
        except OSError:
            return ""
        actual = names.get(part.lower())
        if actual is None:
            return ""
        found.append(actual)
        current = current / actual
    return "/".join(found)


def _first_existing(mount: Path, guesses) -> str:
    for guess in guesses:
        found = _existing_folder(mount, guess)
        if found:
            return found
    return ""


def new_card(card_id: str, volume: Volume) -> Dict[str, Any]:
    """A card for a volume, with the folders already on it filled in"""
    mount = volume.mount
    return {
        "id": card_id,
        "name": volume.name,
        "volume_uuid": volume.uuid,
        "volume_name": volume.name,
        "roms_folder": _first_existing(mount, _ROMS_GUESSES) or "roms",
        "bios_folder": _first_existing(mount, _BIOS_GUESSES) or "bios",
        "media_folder": _first_existing(mount, _MEDIA_GUESSES),
        "gamelists_folder": _first_existing(mount, _GAMELISTS_GUESSES),
        "media_types": list(MEDIA_FOLDERS),
        "platform_folders": {},
    }


def find_volume(card: Dict[str, Any], volumes: List[Volume]) -> Optional[Volume]:
    """The connected volume that is this card, if any"""
    uuid = card.get("volume_uuid") or ""
    for volume in volumes:
        if uuid and volume.uuid:
            if volume.uuid == uuid:
                return volume
        elif volume.name == card.get("volume_name"):
            return volume
    return None


class CardTarget:
    """Downloads to an SD card or drive (see the module docstring)"""

    is_card = True

    def __init__(self, card: Dict[str, Any], mount: Optional[Path], data_dir: Path):
        """mount: where the card is now (None if it isn't connected); data_dir: the app's records for it"""
        self.card = dict(card)
        self.target_id = card["id"]
        self.target_name = card.get("name") or card.get("volume_name") or "?"
        self.mount = Path(mount) if mount else None
        self.data_dir = Path(data_dir)

    @property
    def connected(self) -> bool:
        return self.mount is not None and is_mounted(self.mount)

    def _relative(self, key: str) -> str:
        return clean_relative(self.card.get(key) or "")

    def _path(self, key: str) -> str:
        relative = self._relative(key)
        if self.mount is None or not relative:
            return ""
        return str(self.mount / relative)

    # The same properties the downloader reads from AppSettings

    @property
    def roms_folder(self) -> str:
        return self._path("roms_folder")

    @property
    def bios_folder(self) -> str:
        return self._path("bios_folder")

    @property
    def esde_media_path(self) -> str:
        return self._path("media_folder")

    @property
    def esde_gamelists_path(self) -> str:
        return self._path("gamelists_folder")

    @property
    def esde_media_types(self) -> list:
        chosen = set(self.card.get("media_types", MEDIA_FOLDERS))
        return [f for f in MEDIA_FOLDERS if f in chosen]

    @property
    def dolphin_user_dir(self) -> str:
        # Standalone Dolphin on handhelds reads the GameCube IPL from
        # <bios>/GC/<region>/IPL.bin, so the BIOS folder doubles as its user folder
        return self.bios_folder

    pcsx2_bios_dir = ""   # PS2 BIOS stays in the BIOS folder itself
    armsx2_bios_dir = ""

    @property
    def platform_folders(self) -> Dict[str, str]:
        return dict(self.card.get("platform_folders") or {})

    def get_local_platform_folder(self, slug: str, fs_slug: Optional[str] = None) -> str:
        """ROM folder name on the card: the card's own override, else the ES-DE name"""
        override = (self.card.get("platform_folders") or {}).get(slug)
        return override or default_folder(slug, fs_slug)

    # Writing to the card

    def problem(self, key: str, label: str) -> Optional[str]:
        """Why a folder on the card can't be written to, or None if it can"""
        if not self.connected:
            return tr("“{name}” isn't connected. Connect it, or choose {local} under "
                      "Download To in the sidebar.", name=self.target_name, local=local_name())
        if not self._relative(key):
            return tr("No {label} is set for “{name}”. Set one in SD Cards & Drives.",
                      label=lower_first(label), name=self.target_name)
        return None

    def folder(self, key: str, label: str) -> Path:
        """
        A folder on the card, created if needed. Raises FolderUnavailable if
        the card isn't connected or the folder isn't set.
        """
        problem = self.problem(key, label)
        if problem:
            raise FolderUnavailable(problem)
        path = self.mount / self._relative(key)
        path.mkdir(parents=True, exist_ok=True)
        self.tidy([path])
        return path

    def has_folder(self, key: str) -> bool:
        return bool(self._relative(key))

    def tidy(self, paths) -> None:
        """Delete the ._ files macOS made for what was just written"""
        if self.mount is not None:
            remove_appledouble([Path(p) for p in paths if p], self.mount)

