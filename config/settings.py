"""
Configuration management for BitoRomMES
"""

import copy
import json
import os
import shutil
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional
from platformdirs import user_data_dir, user_config_dir

from utils.download_index import DownloadIndex
from app_info import APP_NAME, APP_AUTHOR, LEGACY_APP_NAME, LEGACY_APP_AUTHOR
from platforms.profiles import default_folder
from utils.esde import MEDIA_FOLDERS

CONFIG_VERSION = 2

DEFAULTS: Dict[str, Any] = {
    "config_version": CONFIG_VERSION,
    "romm": {
        "server_url": "",
        "api_key": ""
    },
    "paths": {
        # The two folders the user chooses. ROMs go in roms/<ES-DE system>/,
        # BIOS files in a RetroArch-style system folder.
        "roms_folder": "",
        "bios_folder": "",
        "retroarch": {
            "saves": ""
        },
        "dolphin": {
            "saves": "",
            # Dolphin's user folder; needed for the GameCube IPL, which
            # Dolphin only loads from <user>/GC/<region>/IPL.bin
            "user_dir": ""
        },
        "pcsx2": {
            "saves": "",
            # Optional: PCSX2's own BIOS folder, if it doesn't point at
            # the BIOS folder. PS2 BIOS files are copied there too.
            "bios": ""
        },
        "armsx2": {
            "saves": "",
            # ARMSX2's BIOS folder; PS2 BIOS files are copied there too
            "bios": ""
        },
        "esde": {
            "media": "",
            # Where ES-DE keeps gamelist.xml files (titles, descriptions, ...)
            "gamelists": ""
        }
    },
    # ES-DE media folders to fill from RomM (see utils.esde.MEDIA_TYPES)
    "esde_media_types": list(MEDIA_FOLDERS),
    # RomM platform slug -> ROM folder name, only where the user changed it
    "platform_folders": {},
    # Colour scheme: "auto" follows the system, or "dark" / "light"
    "theme": "auto",
    # Language: "auto" follows the system, or "en" / "es"
    "language": "auto",
    # SD cards and external drives the user added (see config.cards). Each
    # has its own folders and platform folders; nothing above applies to them.
    "cards": [],
    # Where downloads go: "local" (the folders above) or a card's id
    "destination": "local",
    "configured": False
}

LOCAL = "local"


def migrate(data: Dict[str, Any]) -> Dict[str, Any]:
    """Bring a config dict from an older version up to CONFIG_VERSION."""
    data = copy.deepcopy(data)
    version = data.get("config_version", 1)

    if version < 2:
        paths = data.setdefault("paths", {})
        retroarch = paths.setdefault("retroarch", {})
        dolphin = paths.setdefault("dolphin", {})

        # v1 had a BIOS folder per emulator; RetroArch's becomes the BIOS root.
        if not paths.get("bios_folder"):
            paths["bios_folder"] = retroarch.get("bios", "")
        retroarch.pop("bios", None)

        # v1 stored Dolphin's Sys folder as its "BIOS" folder; what's actually
        # needed is the user folder that contains GC/ (and usually Sys/).
        if not dolphin.get("user_dir"):
            old_bios = dolphin.get("bios", "")
            old_saves = dolphin.get("saves", "")
            if old_bios and Path(old_bios).name == "Sys":
                dolphin["user_dir"] = str(Path(old_bios).parent)
            elif old_saves and Path(old_saves).name in ("GC", "Wii"):
                dolphin["user_dir"] = str(Path(old_saves).parent)
        dolphin.pop("bios", None)

        # v1 filled the mapping with every RomM slug as its own folder name.
        # Keep only entries the user actually changed.
        overrides = {}
        for slug, folder in data.pop("platform_mapping", {}).items():
            folder = (folder or "").strip()
            if folder and folder != slug and folder != default_folder(slug):
                overrides[slug] = folder
        data["platform_folders"] = overrides

    data["config_version"] = CONFIG_VERSION
    return data


class AppSettings:
    """
    Manages application settings and configuration.

    It is also the "This Mac" download destination: the downloader reads its
    folder properties. A card's destination (config.cards.CardTarget) has the
    same properties, pointing inside the card.
    """

    target_id = LOCAL
    is_card = False

    @property
    def target_name(self) -> str:
        from config.cards import local_name
        return local_name()

    def __init__(self, config_dir: Optional[Path] = None, cache_dir: Optional[Path] = None,
                 legacy_config_dir: Optional[Path] = None,
                 legacy_data_dir: Optional[Path] = None):
        if config_dir is None:
            config_dir = Path(user_config_dir(APP_NAME, APP_AUTHOR))
            legacy_config_dir = Path(user_config_dir(LEGACY_APP_NAME, LEGACY_APP_AUTHOR))
        if cache_dir is None and legacy_data_dir is None:
            legacy_data_dir = Path(user_data_dir(LEGACY_APP_NAME, LEGACY_APP_AUTHOR))
        self.config_dir = config_dir
        self.config_file = self.config_dir / "config.json"
        self.cache_dir = cache_dir or Path(user_data_dir(APP_NAME, APP_AUTHOR)) / "cache"
        # Local state that isn't a setting (e.g. which ROMs were downloaded where)
        self.data_dir = self.cache_dir.parent

        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        if legacy_config_dir is not None:
            self._adopt_legacy_config(legacy_config_dir)
        if legacy_data_dir is not None:
            self._adopt_legacy_data(legacy_data_dir)

        self._settings = self._load()

    def _adopt_legacy_config(self, legacy_dir: Path):
        """Copy settings saved under the app's old name. The old folder is left alone."""
        old = legacy_dir / "config.json"
        if self.config_file.exists() or not old.exists():
            return
        for f in legacy_dir.glob("config*.json"):
            shutil.copy2(f, self.config_dir / f.name)
        os.chmod(self.config_file, 0o600)

    def _adopt_legacy_data(self, legacy_dir: Path):
        """Copy the downloaded-games record saved under the app's old name."""
        name = DownloadIndex.FILE_NAME
        old, new = legacy_dir / name, self.data_dir / name
        if new.exists() or not old.exists() or old.resolve() == new.resolve():
            return
        shutil.copy2(old, new)

    def _load(self) -> Dict[str, Any]:
        """Load settings from file, upgrading older configs"""
        if not self.config_file.exists():
            return copy.deepcopy(DEFAULTS)
        try:
            with open(self.config_file, "r") as f:
                loaded = json.load(f)
        except (json.JSONDecodeError, IOError):
            return copy.deepcopy(DEFAULTS)

        if loaded.get("config_version", 1) < CONFIG_VERSION:
            backup = self.config_file.with_name(
                f"config.v{loaded.get('config_version', 1)}.json"
            )
            if not backup.exists():
                shutil.copy2(self.config_file, backup)
            settings = self._merge_dicts(DEFAULTS, migrate(loaded))
            self._settings = settings
            self.save()
            return settings

        return self._merge_dicts(DEFAULTS, loaded)

    @staticmethod
    def _merge_dicts(base: dict, override: dict) -> dict:
        """Deep merge two dictionaries without modifying either"""
        result = copy.deepcopy(base)
        for key, value in override.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = AppSettings._merge_dicts(result[key], value)
            else:
                result[key] = copy.deepcopy(value)
        return result

    def save(self):
        """Write settings atomically, readable only by the current user"""
        tmp = self.config_file.with_suffix(".json.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(self._settings, f, indent=2)
        os.replace(tmp, self.config_file)
        os.chmod(self.config_file, 0o600)

    def is_configured(self) -> bool:
        """Check if initial setup has been completed"""
        return self._settings.get("configured", False)

    def set_configured(self, value: bool = True):
        """Mark setup as complete"""
        self._settings["configured"] = value
        self.save()

    # RomM settings
    @property
    def server_url(self) -> str:
        return self._settings["romm"]["server_url"]

    @server_url.setter
    def server_url(self, value: str):
        self._settings["romm"]["server_url"] = value.rstrip("/")
        self.save()

    @property
    def api_key(self) -> str:
        return self._settings["romm"]["api_key"]

    @api_key.setter
    def api_key(self, value: str):
        self._settings["romm"]["api_key"] = value
        self.save()

    # The two main folders
    @property
    def roms_folder(self) -> str:
        return self._settings["paths"]["roms_folder"]

    @roms_folder.setter
    def roms_folder(self, value: str):
        self._settings["paths"]["roms_folder"] = value
        self.save()

    @property
    def bios_folder(self) -> str:
        return self._settings["paths"]["bios_folder"]

    @bios_folder.setter
    def bios_folder(self, value: str):
        self._settings["paths"]["bios_folder"] = value
        self.save()

    # Emulator-specific folders
    @property
    def dolphin_user_dir(self) -> str:
        return self._settings["paths"]["dolphin"]["user_dir"]

    @dolphin_user_dir.setter
    def dolphin_user_dir(self, value: str):
        self._settings["paths"]["dolphin"]["user_dir"] = value
        self.save()

    @property
    def pcsx2_bios_dir(self) -> str:
        return self._settings["paths"]["pcsx2"]["bios"]

    @pcsx2_bios_dir.setter
    def pcsx2_bios_dir(self, value: str):
        self._settings["paths"]["pcsx2"]["bios"] = value
        self.save()

    @property
    def armsx2_bios_dir(self) -> str:
        return self._settings["paths"]["armsx2"]["bios"]

    @armsx2_bios_dir.setter
    def armsx2_bios_dir(self, value: str):
        self._settings["paths"]["armsx2"]["bios"] = value
        self.save()

    def get_emulator_path(self, emulator: str, path_type: str) -> str:
        """Get an emulator-specific path (e.g. saves)"""
        return self._settings["paths"].get(emulator, {}).get(path_type, "")

    def set_emulator_path(self, emulator: str, path_type: str, value: str):
        """Set an emulator-specific path"""
        self._settings["paths"].setdefault(emulator, {})[path_type] = value
        self.save()

    @property
    def esde_media_path(self) -> str:
        return self._settings["paths"]["esde"]["media"]

    @esde_media_path.setter
    def esde_media_path(self, value: str):
        self._settings["paths"]["esde"]["media"] = value
        self.save()

    @property
    def esde_gamelists_path(self) -> str:
        return self._settings["paths"]["esde"]["gamelists"]

    @esde_gamelists_path.setter
    def esde_gamelists_path(self, value: str):
        self._settings["paths"]["esde"]["gamelists"] = value
        self.save()

    @property
    def esde_media_types(self) -> list:
        """ES-DE media folders to download, in download order"""
        chosen = set(self._settings.get("esde_media_types", MEDIA_FOLDERS))
        return [f for f in MEDIA_FOLDERS if f in chosen]

    @esde_media_types.setter
    def esde_media_types(self, value: list):
        self._settings["esde_media_types"] = [f for f in MEDIA_FOLDERS if f in set(value)]
        self.save()

    # Appearance
    THEMES = ("auto", "dark", "light")

    @property
    def theme(self) -> str:
        """auto (follow the system), dark, or light"""
        value = self._settings.get("theme", "auto")
        return value if value in self.THEMES else "auto"

    @theme.setter
    def theme(self, value: str):
        self._settings["theme"] = value if value in self.THEMES else "auto"
        self.save()

    LANGUAGES = ("auto", "en", "es")

    @property
    def language(self) -> str:
        """auto (follow the system), en, or es"""
        value = self._settings.get("language", "auto")
        return value if value in self.LANGUAGES else "auto"

    @language.setter
    def language(self, value: str):
        self._settings["language"] = value if value in self.LANGUAGES else "auto"
        self.save()

    # Platform folders
    @property
    def platform_folders(self) -> Dict[str, str]:
        """User overrides only: RomM slug -> folder name"""
        return dict(self._settings.get("platform_folders", {}))

    @platform_folders.setter
    def platform_folders(self, value: Dict[str, str]):
        self._settings["platform_folders"] = dict(value)
        self.save()

    def get_local_platform_folder(self, slug: str, fs_slug: Optional[str] = None) -> str:
        """ROM folder name for a RomM platform: the user's override, else the ES-DE name"""
        override = self._settings.get("platform_folders", {}).get(slug)
        return override or default_folder(slug, fs_slug)

    def get_rom_path(self, platform: str, filename: str, fs_slug: Optional[str] = None) -> Path:
        """Get full path for a ROM file"""
        local_folder = self.get_local_platform_folder(platform, fs_slug)
        return Path(self.roms_folder) / local_folder / filename

    def get_media_dir(self, platform: str, kind: str, fs_slug: Optional[str] = None) -> Path:
        """ES-DE media folder for a platform, e.g. <media>/snes/covers"""
        local_folder = self.get_local_platform_folder(platform, fs_slug)
        return Path(self.esde_media_path) / local_folder / kind

    # SD cards and external drives

    @property
    def cards(self) -> List[Dict[str, Any]]:
        """The cards the user added, in the order they were added (copies)"""
        return copy.deepcopy(self._settings.get("cards", []))

    def card(self, card_id: str) -> Optional[Dict[str, Any]]:
        return next((c for c in self.cards if c.get("id") == card_id), None)

    @staticmethod
    def new_card_id() -> str:
        return "card-" + uuid.uuid4().hex[:12]

    def save_card(self, card: Dict[str, Any]):
        """Add a card, or replace the saved card with the same id"""
        cards = self._settings.setdefault("cards", [])
        card = copy.deepcopy(card)
        for i, existing in enumerate(cards):
            if existing.get("id") == card.get("id"):
                cards[i] = card
                break
        else:
            cards.append(card)
        self.save()

    def forget_card(self, card_id: str):
        """Remove a card and what the app remembers about it. Nothing on the card changes."""
        self._settings["cards"] = [c for c in self._settings.get("cards", [])
                                   if c.get("id") != card_id]
        if self._settings.get("destination") == card_id:
            self._settings["destination"] = LOCAL
        self.save()
        shutil.rmtree(self.card_data_dir(card_id), ignore_errors=True)

    def card_data_dir(self, card_id: str) -> Path:
        """Where the app keeps its own records about a card (on this computer)"""
        return self.data_dir / "cards" / card_id

    @property
    def destination(self) -> str:
        """Where downloads go: LOCAL, or the id of a saved card"""
        value = self._settings.get("destination", LOCAL)
        if value != LOCAL and self.card(value) is None:
            return LOCAL
        return value

    @destination.setter
    def destination(self, value: str):
        self._settings["destination"] = value if self.card(value) is not None else LOCAL
        self.save()

    def get_all_settings(self) -> Dict[str, Any]:
        """Get all settings as dictionary"""
        return copy.deepcopy(self._settings)

    def update_all_settings(self, settings: Dict[str, Any]):
        """Update all settings at once"""
        self._settings = self._merge_dicts(DEFAULTS, settings)
        self.save()
