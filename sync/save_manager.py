"""
Save file synchronization between local emulators and RomM
"""

import os
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
from enum import Enum

from api.romm_client import RomMClient, RomMError
from config.settings import AppSettings


class SyncDirection(Enum):
    UPLOAD = "upload"
    DOWNLOAD = "download"
    CONFLICT = "conflict"
    SYNCED = "synced"


@dataclass
class SaveFile:
    """Represents a save file"""
    name: str
    path: Optional[Path]
    rom_id: Optional[int]
    save_id: Optional[int]
    local_modified: Optional[datetime]
    remote_modified: Optional[datetime]
    platform: str
    emulator: str
    
    @property
    def sync_direction(self) -> SyncDirection:
        """Determine sync direction based on timestamps"""
        if self.local_modified is None and self.remote_modified is None:
            return SyncDirection.SYNCED
        elif self.local_modified is None:
            return SyncDirection.DOWNLOAD
        elif self.remote_modified is None:
            return SyncDirection.UPLOAD
        elif self.local_modified > self.remote_modified:
            return SyncDirection.UPLOAD
        elif self.remote_modified > self.local_modified:
            return SyncDirection.DOWNLOAD
        else:
            return SyncDirection.SYNCED


class SaveManager:
    """Manages save file synchronization"""
    
    # Map RomM platform slugs to emulators
    PLATFORM_EMULATOR_MAP = {
        "gba": "retroarch",
        "gbc": "retroarch",
        "gb": "retroarch",
        "nes": "retroarch",
        "snes": "retroarch",
        "n64": "retroarch",
        "nds": "retroarch",
        "psx": "retroarch",
        "genesis": "retroarch",
        "sms": "retroarch",
        "gg": "retroarch",
        "pce": "retroarch",
        "gc": "dolphin",
        "gamecube": "dolphin",
        "wii": "dolphin",
        "ps2": "pcsx2",
    }
    
    def __init__(self, client: RomMClient, settings: AppSettings):
        self.client = client
        self.settings = settings
    
    def get_emulator_for_platform(self, platform: str) -> str:
        """Get the emulator used for a platform"""
        return self.PLATFORM_EMULATOR_MAP.get(platform.lower(), "retroarch")
    
    def get_local_save_path(self, platform: str, rom_name: str) -> Optional[Path]:
        """Get the local save file path for a ROM"""
        emulator = self.get_emulator_for_platform(platform)
        saves_dir = self.settings.get_emulator_path(emulator, "saves")
        
        if not saves_dir:
            return None
        
        saves_path = Path(saves_dir)
        
        # Different emulators organize saves differently
        if emulator == "retroarch":
            # RetroArch: saves/{rom_name}.srm or .sav
            for ext in [".srm", ".sav", ".state"]:
                save_file = saves_path / f"{rom_name}{ext}"
                if save_file.exists():
                    return save_file
            # Return expected path even if doesn't exist
            return saves_path / f"{rom_name}.srm"
        
        elif emulator == "dolphin":
            # Dolphin: GC/{region}/{game_id}/ or Wii/title/
            # Simplified: look for matching folder or file
            for item in saves_path.rglob(f"*{rom_name}*"):
                if item.is_file():
                    return item
            return saves_path / rom_name
        
        elif emulator == "pcsx2":
            # PCSX2: memcards/Mcd001.ps2 (shared) or per-game
            return saves_path / f"{rom_name}.ps2"
        
        return None
    
    def scan_local_saves(self, platform: str) -> List[Dict]:
        """Scan local save files for a platform"""
        emulator = self.get_emulator_for_platform(platform)
        saves_dir = self.settings.get_emulator_path(emulator, "saves")
        
        if not saves_dir or not Path(saves_dir).exists():
            return []
        
        saves = []
        saves_path = Path(saves_dir)
        
        # Find all save files
        save_extensions = {".srm", ".sav", ".state", ".ps2", ".gci", ".raw"}
        
        for save_file in saves_path.rglob("*"):
            if save_file.is_file() and save_file.suffix.lower() in save_extensions:
                stat = save_file.stat()
                saves.append({
                    "name": save_file.stem,
                    "path": save_file,
                    "modified": datetime.fromtimestamp(stat.st_mtime),
                    "size": stat.st_size,
                    "emulator": emulator
                })
        
        return saves
    
    def compare_saves(self, platform: str) -> List[SaveFile]:
        """Compare local and remote saves for a platform"""
        results = []
        
        # Get local saves
        local_saves = {s["name"]: s for s in self.scan_local_saves(platform)}
        
        # Get remote saves
        try:
            remote_saves_raw = self.client.get_saves()
            remote_saves = {}
            for save in remote_saves_raw:
                # Filter by platform if possible
                rom_info = save.get("rom", {})
                if rom_info.get("platform_slug", "").lower() == platform.lower():
                    name = save.get("file_name", "").rsplit(".", 1)[0]
                    remote_saves[name] = save
        except RomMError:
            remote_saves = {}
        
        # Combine and compare
        all_names = set(local_saves.keys()) | set(remote_saves.keys())
        
        for name in all_names:
            local = local_saves.get(name)
            remote = remote_saves.get(name)
            
            save_file = SaveFile(
                name=name,
                path=local["path"] if local else None,
                rom_id=remote.get("rom_id") if remote else None,
                save_id=remote.get("id") if remote else None,
                local_modified=local["modified"] if local else None,
                remote_modified=datetime.fromisoformat(
                    remote["updated_at"].replace("Z", "+00:00")
                ).replace(tzinfo=None) if remote and remote.get("updated_at") else None,
                platform=platform,
                emulator=local["emulator"] if local else self.get_emulator_for_platform(platform)
            )
            results.append(save_file)
        
        return results
    
    def sync_save(self, save: SaveFile, direction: Optional[SyncDirection] = None) -> bool:
        """Sync a single save file"""
        if direction is None:
            direction = save.sync_direction
        
        if direction == SyncDirection.SYNCED:
            return True
        
        try:
            if direction == SyncDirection.DOWNLOAD:
                if save.save_id and save.path:
                    return self.client.download_save(save.save_id, save.path)
            
            elif direction == SyncDirection.UPLOAD:
                if save.path and save.path.exists() and save.rom_id:
                    self.client.upload_save(save.rom_id, save.path, save.emulator)
                    return True
            
            return False
        except RomMError:
            return False
    
    def sync_all(self, platform: str, 
                  progress_callback=None) -> Tuple[int, int, int]:
        """
        Sync all saves for a platform.
        Returns: (uploaded, downloaded, failed)
        """
        saves = self.compare_saves(platform)
        uploaded = 0
        downloaded = 0
        failed = 0
        
        for i, save in enumerate(saves):
            if progress_callback:
                progress_callback(i + 1, len(saves), save.name)
            
            if save.sync_direction == SyncDirection.SYNCED:
                continue
            
            success = self.sync_save(save)
            
            if success:
                if save.sync_direction == SyncDirection.UPLOAD:
                    uploaded += 1
                else:
                    downloaded += 1
            else:
                failed += 1
        
        return uploaded, downloaded, failed
