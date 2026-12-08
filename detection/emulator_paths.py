"""
Auto-detection of emulator configuration paths
"""

import configparser
import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, Optional, Tuple


def read_esde_settings(path: Path) -> Dict[str, str]:
    """
    Settings from ES-DE's es_settings.xml as name -> value.

    The file is a list of <string>/<bool>/<int> elements with no root
    element, so it has to be wrapped before an XML parser will accept it.
    """
    text = path.read_text(encoding="utf-8", errors="replace")
    text = re.sub(r"<\?xml[^>]*\?>", "", text, count=1)
    root = ET.fromstring(f"<settings>{text}</settings>")
    return {el.get("name"): el.get("value", "") for el in root if el.get("name")}


class EmulatorDetector:
    """Detects emulator installation and configuration paths"""

    def __init__(self, home: Optional[Path] = None):
        self.home = home or Path.home()
        self.app_support = self.home / "Library" / "Application Support"

    def detect_all(self) -> Dict[str, Dict[str, str]]:
        """Detect all emulator paths"""
        results = {
            "retroarch": self.detect_retroarch(),
            "dolphin": self.detect_dolphin(),
            "pcsx2": self.detect_pcsx2(),
            "armsx2": self.detect_armsx2(),
            "esde": self.detect_esde()
        }
        return results

    def _resolve_path(self, path_str: str, base_dir: Path) -> str:
        """Convert relative path to absolute"""
        if not path_str:
            return ""
        path_str = os.path.expanduser(path_str)
        p = Path(path_str)
        if not p.is_absolute():
            p = (base_dir / p).resolve()
        else:
            p = p.resolve()
        return str(p)

    def detect_retroarch(self) -> Dict[str, str]:
        """Detect RetroArch paths from retroarch.cfg"""
        result = {"saves": "", "bios": "", "detected": False}

        # (config file, RetroArch's user folder)
        candidates = [
            (self.app_support / "RetroArch" / "config" / "retroarch.cfg",
             self.app_support / "RetroArch"),
            (self.app_support / "RetroArch" / "retroarch.cfg", self.app_support / "RetroArch"),
            (self.home / ".config" / "retroarch" / "retroarch.cfg",
             self.home / ".config" / "retroarch"),
        ]
        found = next(((cfg, root) for cfg, root in candidates if cfg.exists()), None)
        if not found:
            return result
        config_file, retroarch_dir = found
        retroarch_dir = retroarch_dir.resolve()  # show real locations, not symlinks
        result["detected"] = True

        try:
            content = config_file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            content = ""

        def get_value(key: str) -> Optional[str]:
            match = re.search(rf'^{key}\s*=\s*"?([^"\n]*)"?\s*$', content, re.MULTILINE)
            if not match:
                return None
            value = match.group(1).strip()
            # "default" means RetroArch's built-in folder. A leading ":" means
            # "next to the RetroArch program" (mostly Windows portable installs),
            # which can't be resolved from here, so fall back to the default.
            if not value or value == "default" or value.startswith(":"):
                return None
            return value

        for key, setting, default in (("saves", "savefile_directory", "saves"),
                                      ("bios", "system_directory", "system")):
            value = get_value(setting)
            if value:
                result[key] = self._resolve_path(value, retroarch_dir)
            elif (retroarch_dir / default).exists():
                result[key] = str(retroarch_dir / default)

        return result

    def detect_dolphin(self) -> Dict[str, str]:
        """Detect Dolphin's user folder"""
        result = {"saves": "", "user_dir": "", "detected": False}

        dolphin_dir = self.app_support / "Dolphin"
        if not (dolphin_dir / "Config" / "Dolphin.ini").exists():
            return result

        result["detected"] = True
        dolphin_dir = dolphin_dir.resolve()
        result["user_dir"] = str(dolphin_dir)
        # GameCube memory cards live under GC/; Wii saves under Wii/
        result["saves"] = str(dolphin_dir / "GC")
        return result

    def _detect_pcsx2_style(self, folder_names) -> Dict[str, str]:
        """
        PCSX2 and emulators forked from it (ARMSX2) keep inis/PCSX2.ini in
        their data folder, with a [Folders] section whose paths are relative
        to that data folder.
        """
        result = {"saves": "", "bios": "", "detected": False}
        candidates = [self.app_support / n for n in folder_names] + \
                     [self.home / ".config" / n for n in folder_names]
        data_dir = next((d for d in candidates if d.exists()), None)
        if not data_dir:
            return result
        data_dir = data_dir.resolve()
        result["detected"] = True

        config_files = [data_dir / "inis" / "PCSX2.ini", data_dir / "inis" / "PCSX2_ui.ini",
                        data_dir / "PCSX2.ini"]
        config_file = next((f for f in config_files if f.exists()), None)
        try:
            if config_file:
                config = configparser.ConfigParser(strict=False, interpolation=None)
                config.read(config_file, encoding="utf-8")
                if config.has_option("Folders", "MemoryCards"):
                    result["saves"] = self._resolve_path(
                        config.get("Folders", "MemoryCards"), data_dir)
                if config.has_option("Folders", "Bios"):
                    result["bios"] = self._resolve_path(config.get("Folders", "Bios"), data_dir)
        except (configparser.Error, OSError, UnicodeDecodeError):
            pass

        result["saves"] = result["saves"] or str(data_dir / "memcards")
        result["bios"] = result["bios"] or str(data_dir / "bios")
        return result

    def detect_pcsx2(self) -> Dict[str, str]:
        """Detect PCSX2's BIOS and memory card folders"""
        return self._detect_pcsx2_style(["PCSX2"])

    def detect_armsx2(self) -> Dict[str, str]:
        """Detect ARMSX2 (a PCSX2 fork for Apple Silicon and ARM devices)"""
        return self._detect_pcsx2_style(["ARMSX2"])

    def _esde_dir(self) -> Optional[Tuple[Path, Optional[Path]]]:
        """
        (ES-DE's data folder, its es_settings.xml if present).

        The folder is returned with symlinks resolved, so a ~/ES-DE that links
        to an external drive is shown as the drive's path.
        """
        dirs = []
        custom = os.environ.get("ESDE_APPDATA_DIR")
        if custom:
            dirs.append(Path(custom).expanduser())
        dirs += [
            self.home / "ES-DE",                       # ES-DE 2.0 and later
            self.app_support / "ES-DE",
            self.home / ".emulationstation",           # older releases
        ]
        for d in dirs:
            for settings in (d / "settings" / "es_settings.xml", d / "es_settings.xml"):
                if settings.exists():
                    return d.resolve(), settings
        for d in dirs:
            if (d / "gamelists").is_dir() or (d / "settings").is_dir():
                return d.resolve(), None
        return None

    def detect_esde(self) -> Dict[str, str]:
        """Detect ES-DE's ROM, media, and gamelist folders"""
        result = {"media": "", "roms": "", "gamelists": "", "detected": False,
                  "roms_available": False}

        found = self._esde_dir()
        if not found:
            return result
        esde_dir, settings_file = found
        result["detected"] = True

        values: Dict[str, str] = {}
        if settings_file:
            try:
                values = read_esde_settings(settings_file)
            except (ET.ParseError, OSError):
                pass

        # Empty means ES-DE's default. Values with %...% placeholders point
        # next to the ES-DE program and can't be resolved from here.
        roms = values.get("ROMDirectory", "").strip()
        if not roms:
            result["roms"] = str(self.home / "ROMs")
        elif "%" not in roms:
            result["roms"] = self._resolve_path(roms, esde_dir)

        media = values.get("MediaDirectory", "").strip()
        if media and "%" not in media:
            result["media"] = self._resolve_path(media, esde_dir)
        else:
            result["media"] = str(esde_dir / "downloaded_media")

        result["gamelists"] = str(esde_dir / "gamelists")
        result["roms_available"] = bool(result["roms"]) and Path(result["roms"]).is_dir()
        return result
