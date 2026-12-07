"""
Auto-detection of emulator configuration paths
"""

import os
import re
import configparser
from pathlib import Path
from typing import Optional, Dict
import xml.etree.ElementTree as ET


class EmulatorDetector:
    """Detects emulator installation and configuration paths"""
    
    def __init__(self):
        self.home = Path.home()
        self.app_support = self.home / "Library" / "Application Support"
    
    def detect_all(self) -> Dict[str, Dict[str, str]]:
        """Detect all emulator paths"""
        results = {
            "retroarch": self.detect_retroarch(),
            "dolphin": self.detect_dolphin(),
            "pcsx2": self.detect_pcsx2(),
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
        """Detect RetroArch paths from config"""
        result = {"saves": "", "bios": "", "detected": False}
        
        config_paths = [
            self.app_support / "RetroArch" / "retroarch.cfg",
            self.home / ".config" / "retroarch" / "retroarch.cfg"
        ]
        
        config_file = None
        retroarch_dir = None
        for path in config_paths:
            if path.exists():
                config_file = path
                retroarch_dir = path.parent
                break
        
        if not config_file:
            return result
        
        result["detected"] = True
        
        try:
            with open(config_file, 'r') as f:
                content = f.read()
            
            def get_value(key: str) -> Optional[str]:
                pattern = rf'^{key}\s*=\s*"?([^"\n]+)"?\s*$'
                match = re.search(pattern, content, re.MULTILINE)
                if match:
                    value = match.group(1).strip('"')
                    if value and value != "default":
                        return value
                return None
            
            saves = get_value("savefile_directory")
            if saves:
                result["saves"] = self._resolve_path(saves, retroarch_dir)
            else:
                default_saves = retroarch_dir / "saves"
                if default_saves.exists():
                    result["saves"] = str(default_saves)
            
            bios = get_value("system_directory")
            if bios:
                result["bios"] = self._resolve_path(bios, retroarch_dir)
            else:
                default_bios = retroarch_dir / "system"
                if default_bios.exists():
                    result["bios"] = str(default_bios)
            
        except Exception:
            pass
        
        return result
    
    def detect_dolphin(self) -> Dict[str, str]:
        """Detect Dolphin paths from config"""
        result = {"saves": "", "user_dir": "", "detected": False}
        
        dolphin_dir = self.app_support / "Dolphin"
        config_file = dolphin_dir / "Config" / "Dolphin.ini"
        
        if not config_file.exists():
            return result
        
        result["detected"] = True
        
        try:
            config = configparser.ConfigParser()
            config.read(config_file)
            
            gc_path = dolphin_dir / "GC"
            wii_path = dolphin_dir / "Wii"
            
            if config.has_option("General", "GCMPath"):
                raw_path = config.get("General", "GCMPath")
                gc_path = Path(self._resolve_path(raw_path, dolphin_dir))
            
            if gc_path.exists():
                result["saves"] = str(gc_path)
            elif wii_path.exists():
                result["saves"] = str(wii_path)
            else:
                result["saves"] = str(dolphin_dir / "GC")
            
            result["user_dir"] = str(dolphin_dir)
            
        except Exception:
            result["saves"] = str(dolphin_dir / "GC")
            result["user_dir"] = str(dolphin_dir)
        
        return result
    
    def detect_pcsx2(self) -> Dict[str, str]:
        """Detect PCSX2 paths from config"""
        result = {"saves": "", "bios": "", "detected": False}
        
        pcsx2_dirs = [
            self.app_support / "PCSX2",
            self.home / "Library" / "Application Support" / "PCSX2",
            self.home / ".config" / "PCSX2"
        ]
        
        pcsx2_dir = None
        for path in pcsx2_dirs:
            if path.exists():
                pcsx2_dir = path
                break
        
        if not pcsx2_dir:
            return result
        
        result["detected"] = True
        
        config_files = [
            pcsx2_dir / "inis" / "PCSX2.ini",
            pcsx2_dir / "inis" / "PCSX2_ui.ini",
            pcsx2_dir / "PCSX2.ini"
        ]
        
        config_file = None
        for path in config_files:
            if path.exists():
                config_file = path
                break
        
        try:
            if config_file:
                config = configparser.ConfigParser()
                config.read(config_file)
                
                if config.has_option("Folders", "MemoryCards"):
                    raw_path = config.get("Folders", "MemoryCards")
                    result["saves"] = self._resolve_path(raw_path, pcsx2_dir)
                if config.has_option("Folders", "Bios"):
                    raw_path = config.get("Folders", "Bios")
                    result["bios"] = self._resolve_path(raw_path, pcsx2_dir)
        except Exception:
            pass
        
        if not result["saves"]:
            result["saves"] = str(pcsx2_dir / "memcards")
        
        if not result["bios"]:
            result["bios"] = str(pcsx2_dir / "bios")
        
        return result
    
    def detect_esde(self) -> Dict[str, str]:
        """Detect ES-DE paths from config"""
        result = {"media": "", "roms": "", "detected": False}
        
        esde_dirs = [
            self.app_support / "ES-DE",
            self.home / ".emulationstation",
            self.home / "ES-DE"
        ]
        
        esde_dir = None
        for path in esde_dirs:
            if path.exists():
                esde_dir = path
                break
        
        if not esde_dir:
            return result
        
        result["detected"] = True
        
        settings_file = esde_dir / "es_settings.xml"
        
        if settings_file.exists():
            try:
                tree = ET.parse(settings_file)
                root = tree.getroot()
                
                for setting in root.findall(".//string"):
                    name = setting.get("name")
                    value = setting.get("value")
                    
                    if name == "MediaDirectory" and value:
                        result["media"] = self._resolve_path(value, esde_dir)
                    elif name == "ROMDirectory" and value:
                        result["roms"] = self._resolve_path(value, esde_dir)
                        
            except Exception:
                pass
        
        if not result["media"]:
            result["media"] = str(esde_dir / "downloaded_media")
        
        return result
