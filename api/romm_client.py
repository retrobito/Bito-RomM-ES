"""
RomM API Client
"""

import requests
from urllib.parse import quote
from typing import Optional, List, Dict, Any
from pathlib import Path


class RomMError(Exception):
    """Custom exception for RomM API errors"""
    pass


class RomMClient:
    """Client for interacting with RomM API"""
    
    def __init__(self, server_url: str, api_key: str):
        self.server_url = server_url.rstrip("/")
        self.api_key = api_key
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json"
        })
    
    def _request(self, method: str, endpoint: str, **kwargs) -> Any:
        """Make API request"""
        url = f"{self.server_url}/api{endpoint}"
        try:
            response = self.session.request(method, url, **kwargs)
            response.raise_for_status()
            if response.content:
                return response.json()
            return None
        except requests.exceptions.ConnectionError:
            raise RomMError(f"Cannot connect to server: {self.server_url}")
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 401:
                raise RomMError("Invalid API key")
            elif e.response.status_code == 404:
                raise RomMError(f"Endpoint not found: {endpoint}")
            else:
                raise RomMError(f"HTTP Error: {e.response.status_code}")
        except requests.exceptions.RequestException as e:
            raise RomMError(f"Request failed: {str(e)}")
    
    def _extract_items(self, response: Any) -> List[Dict[str, Any]]:
        """Extract items from paginated response"""
        if response is None:
            return []
        if isinstance(response, list):
            return response
        if isinstance(response, dict):
            if "items" in response:
                return response["items"]
        return []
    
    def test_connection(self) -> bool:
        """Test if connection to RomM is successful"""
        try:
            self._request("GET", "/heartbeat")
            return True
        except RomMError:
            try:
                self.get_platforms()
                return True
            except RomMError:
                return False
    
    def get_platforms(self) -> List[Dict[str, Any]]:
        """Get all platforms"""
        response = self._request("GET", "/platforms")
        return self._extract_items(response)
    
    def get_platform(self, platform_id: int) -> Dict[str, Any]:
        """Get single platform details"""
        return self._request("GET", f"/platforms/{platform_id}")
    
    def get_roms(self, platform_id: Optional[int] = None, 
                  collection_id: Optional[int] = None,
                  search: Optional[str] = None,
                  limit: int = 10000,
                  offset: int = 0) -> List[Dict[str, Any]]:
        """Get ROMs with optional filters"""
        params = {"limit": limit, "offset": offset}
        
        if platform_id:
            params["platform_ids"] = platform_id
        if collection_id:
            params["collection_id"] = collection_id
        if search:
            params["search_term"] = search
        
        response = self._request("GET", "/roms", params=params)
        return self._extract_items(response)
    
    def get_rom(self, rom_id: int) -> Dict[str, Any]:
        """Get single ROM details"""
        return self._request("GET", f"/roms/{rom_id}")
    
    def get_cover_url(self, rom: dict) -> Optional[str]:
        """Get full cover URL from ROM data - prefer local RomM covers"""
        # Use local RomM covers first (what the user has configured)
        cover_path = rom.get("path_cover_large") or rom.get("path_cover_small")
        if cover_path:
            return f"{self.server_url}{cover_path}"
        
        # Fall back to external URL only if no local cover
        url_cover = rom.get("url_cover")
        if url_cover and url_cover.startswith("http"):
            return url_cover
        
        return None
    
    def get_rom_cover(self, rom: dict) -> Optional[bytes]:
        """Get ROM cover art as bytes"""
        cover_url = self.get_cover_url(rom)
        if not cover_url:
            return None
        try:
            response = self.session.get(cover_url)
            response.raise_for_status()
            return response.content
        except:
            return None
    
    def download_rom(self, rom: dict, destination: Path, 
                      progress_callback=None) -> bool:
        """Download ROM file to destination"""
        rom_id = rom.get("id")
        file_name = rom.get("fs_name")
        
        if not rom_id or not file_name:
            raise RomMError("ROM missing id or filename")
        
        # RomM serves the whole ROM here (a zip for multi-file ROMs).
        # /api/roms/{id}/files/content/... takes a *file* id, not a ROM id.
        url = f"{self.server_url}/api/roms/{rom_id}/content/{quote(file_name)}"
        
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            
            with self.session.get(url, stream=True) as response:
                response.raise_for_status()
                total_size = int(response.headers.get('content-length', 0))
                downloaded = 0
                
                with open(destination, 'wb') as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                            downloaded += len(chunk)
                            if progress_callback and total_size:
                                progress_callback(downloaded, total_size)
            return True
        except requests.exceptions.HTTPError as e:
            if destination.exists():
                destination.unlink()
            raise RomMError(f"Download failed: {e}")
        except Exception as e:
            if destination.exists():
                destination.unlink()
            raise RomMError(f"Download failed: {str(e)}")
    
    def download_cover(self, rom: dict, destination: Path) -> bool:
        """Download cover art to destination"""
        try:
            cover_data = self.get_rom_cover(rom)
            if cover_data:
                destination.parent.mkdir(parents=True, exist_ok=True)
                with open(destination, 'wb') as f:
                    f.write(cover_data)
                return True
            return False
        except Exception:
            return False
    
    def get_collections(self) -> List[Dict[str, Any]]:
        """Get all collections"""
        response = self._request("GET", "/collections")
        return self._extract_items(response)
    
    def get_collection(self, collection_id: int) -> Dict[str, Any]:
        """Get single collection details"""
        return self._request("GET", f"/collections/{collection_id}")
    
    def get_collection_roms(self, collection_id: int) -> List[Dict[str, Any]]:
        """Get ROMs in a collection"""
        return self.get_roms(collection_id=collection_id)
    
    def get_firmware(self, platform_id: Optional[int] = None) -> List[Dict[str, Any]]:
        """Get BIOS/firmware files"""
        params = {}
        if platform_id:
            params["platform_id"] = platform_id
        response = self._request("GET", "/firmware", params=params)
        return self._extract_items(response)
    
    def download_firmware(self, firmware: dict, destination: Path,
                           progress_callback=None) -> bool:
        """Download BIOS/firmware file"""
        firmware_id = firmware.get("id")
        file_name = firmware.get("file_name")
        if not firmware_id or not file_name:
            raise RomMError("Firmware missing id or file name")
        url = f"{self.server_url}/api/firmware/{firmware_id}/content/{quote(file_name)}"
        
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            
            with self.session.get(url, stream=True) as response:
                response.raise_for_status()
                total_size = int(response.headers.get('content-length', 0))
                downloaded = 0
                
                with open(destination, 'wb') as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                            downloaded += len(chunk)
                            if progress_callback and total_size:
                                progress_callback(downloaded, total_size)
            return True
        except Exception as e:
            if destination.exists():
                destination.unlink()
            raise RomMError(f"Firmware download failed: {str(e)}")
    
    def get_saves(self, rom_id: Optional[int] = None) -> List[Dict[str, Any]]:
        """Get save files"""
        params = {}
        if rom_id:
            params["rom_id"] = rom_id
        response = self._request("GET", "/saves", params=params)
        return self._extract_items(response)
    
    def download_save(self, save_id: int, destination: Path) -> bool:
        """Download save file"""
        url = f"{self.server_url}/api/saves/{save_id}/content"
        
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            
            with self.session.get(url, stream=True) as response:
                response.raise_for_status()
                with open(destination, 'wb') as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
            return True
        except Exception as e:
            raise RomMError(f"Save download failed: {str(e)}")
    
    def upload_save(self, rom_id: int, save_file: Path, 
                     emulator: str = "retroarch") -> Dict[str, Any]:
        """Upload save file to RomM"""
        url = f"{self.server_url}/api/saves"
        
        try:
            with open(save_file, 'rb') as f:
                files = {'file': (save_file.name, f)}
                data = {'rom_id': rom_id, 'emulator': emulator}
                response = self.session.post(url, files=files, data=data)
                response.raise_for_status()
                return response.json()
        except Exception as e:
            raise RomMError(f"Save upload failed: {str(e)}")
