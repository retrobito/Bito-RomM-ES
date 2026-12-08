"""
Remembers where each ROM was saved.

A multi-file game's final name (e.g. 'Game.m3u/') is only known after it has
been unpacked, so it can't be worked out from the RomM data alone. Paths are
stored relative to the ROMs folder and grouped by server, since ROM ids are
only unique within one RomM server.
"""

import json
import os
import threading
from pathlib import Path
from typing import Dict, Optional

_instances: Dict[Path, "DownloadIndex"] = {}
_instances_lock = threading.Lock()


class DownloadIndex:
    FILE_NAME = "downloads.json"

    @classmethod
    def at(cls, data_dir: Path) -> "DownloadIndex":
        """The shared index for a data folder (one per file, safe across threads)."""
        path = Path(data_dir) / cls.FILE_NAME
        with _instances_lock:
            if path not in _instances:
                _instances[path] = cls(path)
            return _instances[path]

    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self._data: Dict[str, Dict[str, str]] = {}
        try:
            loaded = json.loads(path.read_text())
            if isinstance(loaded, dict):
                self._data = loaded
        except (OSError, ValueError):
            pass

    def get(self, server: str, rom_id) -> Optional[str]:
        """Saved path (relative to the ROMs folder), if known"""
        with self._lock:
            return self._data.get(server, {}).get(str(rom_id))

    def set(self, server: str, rom_id, relative_path: str) -> None:
        with self._lock:
            self._data.setdefault(server, {})[str(rom_id)] = relative_path
            self._save()

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self._data, indent=1))
        os.replace(tmp, self.path)
