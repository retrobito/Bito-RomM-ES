"""
Download utilities for ROMs, BIOS, and cover art
"""

import shutil
from pathlib import Path
from typing import Optional, Callable, List
from dataclasses import dataclass, field

from api.romm_client import RomMClient, RomMError
from config.settings import AppSettings
from platforms.bios import plan_bios


@dataclass
class DownloadResult:
    """Result of a download operation"""
    success: bool
    path: Optional[Path] = None
    error: Optional[str] = None
    extra_paths: List[Path] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


class Downloader:
    """Handles downloading of ROMs, BIOS, and cover art"""
    
    def __init__(self, client: RomMClient, settings: AppSettings):
        self.client = client
        self.settings = settings
    
    def download_rom(self, rom: dict, 
                      progress_callback: Optional[Callable] = None) -> DownloadResult:
        """Download a ROM file"""
        try:
            filename = rom.get("fs_name", f"rom_{rom.get('id')}")
            slug, fs_slug = self._platform_of(rom)
            
            destination = self.settings.get_rom_path(slug, filename, fs_slug)
            destination.parent.mkdir(parents=True, exist_ok=True)
            
            self.client.download_rom(rom, destination, progress_callback)
            
            return DownloadResult(success=True, path=destination)
            
        except RomMError as e:
            return DownloadResult(success=False, error=str(e))
        except Exception as e:
            return DownloadResult(success=False, error=f"Unexpected error: {str(e)}")
    
    def download_cover(self, rom: dict) -> DownloadResult:
        """Download cover art for a ROM"""
        try:
            game_name = rom.get("name", rom.get("fs_name", f"rom_{rom.get('id')}"))
            game_name = self._clean_filename(game_name)
            slug, fs_slug = self._platform_of(rom)
            
            destination = self.settings.get_cover_path(slug, game_name, fs_slug)
            
            success = self.client.download_cover(rom, destination)
            
            if success:
                return DownloadResult(success=True, path=destination)
            else:
                return DownloadResult(success=False, error="No cover art available")
                
        except Exception as e:
            return DownloadResult(success=False, error=str(e))
    
    def download_bios(self, firmware: dict, platform_slug: str,
                       progress_callback: Optional[Callable] = None) -> DownloadResult:
        """
        Download a BIOS/firmware file to every place it belongs.

        It is downloaded once, to the first destination, then copied to the
        others (e.g. Dolphin's user folder for the GameCube IPL).
        """
        file_name = firmware.get("file_name", "")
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
            self.client.download_firmware(firmware, first.path, progress_callback)
            for dest in others:
                dest.path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(first.path, dest.path)
        except RomMError as e:
            return DownloadResult(success=False, error=str(e), warnings=plan.warnings)
        except OSError as e:
            return DownloadResult(success=False, error=f"Couldn't write BIOS file: {e}",
                                  warnings=plan.warnings)

        return DownloadResult(success=True, path=first.path,
                              extra_paths=[d.path for d in others],
                              warnings=plan.warnings)

    @staticmethod
    def _platform_of(rom: dict):
        """RomM platform slug and server folder name for a ROM"""
        fs_slug = rom.get("platform_fs_slug")
        slug = rom.get("platform_slug") or fs_slug or "unknown"
        return slug, fs_slug

    def download_rom_with_cover(self, rom: dict,
                                  progress_callback: Optional[Callable] = None) -> tuple:
        """Download ROM and its cover art"""
        rom_result = self.download_rom(rom, progress_callback)
        cover_result = self.download_cover(rom)
        return rom_result, cover_result
    
    def _clean_filename(self, name: str) -> str:
        """Clean a string for use as filename"""
        invalid_chars = '<>:"/\\|?*'
        for char in invalid_chars:
            name = name.replace(char, '_')
        return name.strip()
    
    def is_rom_downloaded(self, rom: dict) -> bool:
        """Check if a ROM is already downloaded"""
        filename = rom.get("fs_name", "")
        slug, fs_slug = self._platform_of(rom)
        
        if not filename or slug == "unknown":
            return False
        
        path = self.settings.get_rom_path(slug, filename, fs_slug)
        return path.exists()
    
    def get_download_size(self, rom: dict) -> str:
        """Get formatted download size"""
        size = rom.get("fs_size_bytes", 0)
        if size < 1024:
            return f"{size} B"
        elif size < 1024 * 1024:
            return f"{size / 1024:.1f} KB"
        elif size < 1024 * 1024 * 1024:
            return f"{size / (1024 * 1024):.1f} MB"
        else:
            return f"{size / (1024 * 1024 * 1024):.2f} GB"
