"""
RomM API Client
"""

import os
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import quote

import requests

from i18n import tr

# (connect, read) in seconds. The read timeout is the longest gap between
# bytes, not the total download time.
TIMEOUT = (10, 60)
PAGE_SIZE = 500
CHUNK_SIZE = 256 * 1024

ProgressCallback = Callable[[int, int], None]
StageCallback = Callable[[str], None]


class RomMError(Exception):
    """Custom exception for RomM API errors"""
    pass


class DownloadCancelled(RomMError):
    """The user cancelled a download"""
    pass


def is_multi_file(rom: dict) -> bool:
    """True if RomM serves this ROM as a zip of several files."""
    if rom.get("has_multiple_files") or rom.get("multi"):
        return True
    return len(rom.get("files") or []) > 1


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
        kwargs.setdefault("timeout", TIMEOUT)
        try:
            response = self.session.request(method, url, **kwargs)
            response.raise_for_status()
            if response.content:
                return response.json()
            return None
        except requests.exceptions.ConnectionError:
            raise RomMError(tr("Cannot connect to server: {url}", url=self.server_url))
        except requests.exceptions.Timeout:
            raise RomMError(tr("The server took too long to respond: {url}", url=self.server_url))
        except requests.exceptions.HTTPError as e:
            raise RomMError(self._http_error_message(e.response, endpoint))
        except requests.exceptions.RequestException as e:
            raise RomMError(tr("Request failed: {error}", error=e))

    @staticmethod
    def _http_error_message(response, what: str) -> str:
        if response.status_code == 401:
            return tr("Invalid API key")
        if response.status_code == 403:
            return tr("This API key isn't allowed to do that")
        if response.status_code == 404:
            return tr("Not found on the server: {what}", what=what)
        return tr("HTTP error: {code}", code=response.status_code)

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

    def _download(self, url: str, destination: Path,
                  progress_callback: Optional[ProgressCallback] = None,
                  cancel: Optional[threading.Event] = None,
                  stage_callback: Optional[StageCallback] = None) -> Path:
        """
        Stream url to destination.

        Data goes to '<destination>.part' and is renamed only once it is
        complete, so an interrupted download never looks like a finished one.
        """
        destination.parent.mkdir(parents=True, exist_ok=True)
        part = destination.with_name(destination.name + ".part")
        try:
            with self.session.get(url, stream=True, timeout=TIMEOUT) as response:
                response.raise_for_status()
                total = int(response.headers.get("content-length") or 0)
                # With compression, Content-Length is the compressed size.
                encoded = response.headers.get("content-encoding", "identity") != "identity"
                downloaded = 0
                with open(part, "wb") as f:
                    for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                        if cancel is not None and cancel.is_set():
                            raise DownloadCancelled(tr("Download cancelled"))
                        if chunk:
                            f.write(chunk)
                            downloaded += len(chunk)
                            if progress_callback:
                                progress_callback(downloaded, total)
                    # Writing out the last of the data can take a while on
                    # slow or external drives
                    if stage_callback:
                        stage_callback("Finishing")
                    f.flush()
                    os.fsync(f.fileno())
            if total and not encoded and downloaded != total:
                raise RomMError(tr("Download incomplete: got {done:,} of {total:,} bytes",
                                   done=downloaded, total=total))
            os.replace(part, destination)
            return destination
        except RomMError:
            raise
        except requests.exceptions.HTTPError as e:
            raise RomMError(tr("Download failed: {error}",
                                error=self._http_error_message(e.response, url)))
        except requests.exceptions.Timeout:
            raise RomMError(tr("Download failed: the server stopped responding"))
        except requests.exceptions.ConnectionError:
            raise RomMError(tr("Download failed: lost connection to {url}", url=self.server_url))
        except OSError as e:
            raise RomMError(tr("Couldn't write {path}: {error}", path=destination, error=e.strerror or e))
        except Exception as e:
            raise RomMError(tr("Download failed: {error}", error=e))
        finally:
            if part.exists():
                part.unlink()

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
                  search: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get every ROM matching the filters, a page at a time"""
        params: Dict[str, Any] = {}
        if platform_id:
            params["platform_ids"] = platform_id
        if collection_id:
            params["collection_id"] = collection_id
        if search:
            params["search_term"] = search

        roms: List[Dict[str, Any]] = []
        offset = 0
        while True:
            response = self._request("GET", "/roms",
                                     params={**params, "limit": PAGE_SIZE, "offset": offset})
            if not isinstance(response, dict):
                return self._extract_items(response)  # server doesn't paginate
            items = self._extract_items(response)
            roms.extend(items)
            offset += len(items)
            total = response.get("total")
            if not items:
                break
            if total is not None:
                if offset >= total:
                    break
            elif len(items) < PAGE_SIZE:
                break
        return roms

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
            response = self.session.get(cover_url, timeout=TIMEOUT)
            response.raise_for_status()
            return response.content
        except requests.exceptions.RequestException:
            return None

    def get_asset(self, path: str) -> Optional[bytes]:
        """A small file RomM serves (e.g. an image), or None if unavailable"""
        try:
            response = self.session.get(self.server_url + path, timeout=TIMEOUT)
            response.raise_for_status()
            return response.content
        except requests.exceptions.RequestException:
            return None

    def download_asset(self, path: str, destination: Path,
                       cancel: Optional[threading.Event] = None) -> Path:
        """Stream a large file RomM serves (e.g. a video) to destination"""
        return self._download(self.server_url + path, destination, cancel=cancel)

    def download_rom(self, rom: dict, destination: Path,
                     progress_callback: Optional[ProgressCallback] = None,
                     cancel: Optional[threading.Event] = None,
                     stage_callback: Optional[StageCallback] = None) -> Path:
        """
        Download a ROM to destination.

        RomM serves the whole ROM at this URL; for multi-file ROMs that is a
        zip. (/api/roms/{id}/files/content/... takes a *file* id, not a ROM id.)
        """
        rom_id = rom.get("id")
        file_name = rom.get("fs_name")
        if not rom_id or not file_name:
            raise RomMError(tr("RomM didn't send an id or file name for this game"))
        url = f"{self.server_url}/api/roms/{rom_id}/content/{quote(file_name)}"
        return self._download(url, destination, progress_callback, cancel, stage_callback)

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
                          progress_callback: Optional[ProgressCallback] = None,
                          cancel: Optional[threading.Event] = None) -> Path:
        """Download BIOS/firmware file"""
        firmware_id = firmware.get("id")
        file_name = firmware.get("file_name")
        if not firmware_id or not file_name:
            raise RomMError(tr("RomM didn't send an id or file name for this BIOS file"))
        url = f"{self.server_url}/api/firmware/{firmware_id}/content/{quote(file_name)}"
        return self._download(url, destination, progress_callback, cancel)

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
        self._download(url, destination)
        return True

    def upload_save(self, rom_id: int, save_file: Path,
                     emulator: str = "retroarch") -> Dict[str, Any]:
        """Upload save file to RomM"""
        url = f"{self.server_url}/api/saves"

        try:
            with open(save_file, 'rb') as f:
                files = {'file': (save_file.name, f)}
                data = {'rom_id': rom_id, 'emulator': emulator}
                response = self.session.post(url, files=files, data=data, timeout=TIMEOUT)
                response.raise_for_status()
                return response.json()
        except Exception as e:
            raise RomMError(tr("Save upload failed: {error}", error=e))
