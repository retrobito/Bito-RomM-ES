"""
Turning RomM data into what ES-DE reads: gamelist.xml entries and media files.

Formats follow ES-DE's own code (es-app/src/GamelistFileParser.cpp,
MetaData.cpp, scrapers/ScreenScraper.cpp):
  - <ES-DE>/gamelists/<system>/gamelist.xml holds an optional
    <alternativeEmulator> element followed by <gameList>, i.e. two top-level
    elements, so it isn't a single well-formed XML document.
  - Paths are relative to the system's ROM folder: "./Game (USA).sfc".
  - rating is 0-1, rounded up to steps of 0.1; releasedate is YYYYMMDDT000000.
"""

import math
import os
import re
import shutil
import subprocess
import sys
import threading
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from i18n import N_

# ES-DE media folder -> label shown to the user (through tr()). Order is the download order.
MEDIA_TYPES: List[Tuple[str, str]] = [
    ("covers", N_("Covers")),
    ("screenshots", N_("Screenshots")),
    ("titlescreens", N_("Title screens")),
    ("marquees", N_("Marquees (logos)")),
    ("3dboxes", N_("3D boxes")),
    ("backcovers", N_("Back covers")),
    ("fanart", N_("Fan art")),
    ("physicalmedia", N_("Physical media")),
    ("miximages", N_("Mix images")),
    ("videos", N_("Videos")),
    ("manuals", N_("Manuals")),
]
MEDIA_FOLDERS = [folder for folder, _ in MEDIA_TYPES]
# Files ES-DE reads as images; when saving one, the others are removed so
# ES-DE doesn't pick up an older copy in another format.
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp")

ROMM_RESOURCES = "/assets/romm/resources/"

# Order of fields inside a <game> entry (ES-DE writes them in this order)
GAMELIST_FIELDS = ["name", "desc", "rating", "releasedate", "developer",
                   "publisher", "genre", "players"]

_gamelist_lock = threading.Lock()
# Characters that aren't allowed in XML 1.0
_INVALID_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f]")


# What to download

def _resource(path: Optional[str]) -> Optional[str]:
    """Server path for a file RomM stores locally"""
    if not path:
        return None
    return path if path.startswith("/") else ROMM_RESOURCES + path


def media_sources(rom: dict) -> Dict[str, str]:
    """
    ES-DE media folder -> path on the RomM server, for what this ROM has.

    Only files RomM stores itself are used, never the ScreenScraper URLs in
    ss_metadata. `rom` must be the full ROM details (GET /api/roms/{id}).
    The cover isn't included; it comes from RomMClient.get_cover_url.
    """
    ss = rom.get("ss_metadata") or {}
    screenshots = rom.get("merged_screenshots") or []
    candidates = {
        "screenshots": (screenshots[0] if screenshots else None) or ss.get("screenshot_path"),
        "titlescreens": ss.get("title_screen_path"),
        # ES-DE's marquees are ScreenScraper "wheel" logos, which RomM calls logo
        "marquees": ss.get("logo_path") or ss.get("marquee_path"),
        "3dboxes": ss.get("box3d_path"),
        "backcovers": ss.get("box2d_back_path"),
        "fanart": ss.get("fanart_path"),
        "physicalmedia": ss.get("physical_path"),
        "miximages": ss.get("miximage_path") or ss.get("miximage_v2_path"),
        "videos": ss.get("video_normalized_path") or ss.get("video_path"),
        "manuals": rom.get("path_manual") if rom.get("has_manual") else None,
    }
    return {k: _resource(v) for k, v in candidates.items() if v}


# Game details

def _join(values) -> str:
    seen = []
    for v in values or []:
        name = v.get("name") if isinstance(v, dict) else v
        if name and name not in seen:
            seen.append(str(name))
    return ", ".join(seen)


def _release_date(value) -> str:
    if not value:
        return ""
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return ""
    if seconds > 1e11:  # RomM's metadatum uses milliseconds
        seconds /= 1000
    date = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=seconds)
    return date.strftime("%Y%m%dT000000")


def _rating(value) -> str:
    """RomM's 0-100 rating as ES-DE's 0-1, rounded up to 0.1 like ES-DE's scraper"""
    try:
        rating = float(value) / 100
    except (TypeError, ValueError):
        return ""
    if rating <= 0:
        return ""
    rating = min(1.0, math.ceil(round(rating / 0.1, 6)) / 10)
    return f"{rating:g}"


def game_details(rom: dict) -> Dict[str, str]:
    """gamelist.xml fields from RomM's ROM details. Empty values are left out."""
    meta = rom.get("metadatum") or {}
    details = {
        "name": rom.get("name") or "",
        "desc": (rom.get("summary") or "").replace("\r\n", "\n").strip(),
        "rating": _rating(meta.get("average_rating")),
        "releasedate": _release_date(meta.get("first_release_date")),
        "developer": _join(meta.get("developers")) or _join(meta.get("companies")),
        "publisher": _join(meta.get("publishers")),
        "genre": _join(meta.get("genres")),
        "players": str(meta.get("player_count") or ""),
    }
    return {k: _INVALID_XML.sub("", v) for k, v in details.items() if v}


# gamelist.xml

def _read_gamelist(path: Path) -> ET.Element:
    """All top-level elements of a gamelist, wrapped in one root element"""
    wrapper = ET.Element("root")
    if path.exists():
        text = path.read_text(encoding="utf-8", errors="replace")
        text = re.sub(r"<\?xml[^>]*\?>", "", text, count=1)
        wrapper = ET.fromstring(f"<root>{text}</root>")
    if wrapper.find("gameList") is None:
        ET.SubElement(wrapper, "gameList")
    return wrapper


def _write_gamelist(path: Path, wrapper: ET.Element) -> None:
    parts = ['<?xml version="1.0"?>']
    for element in wrapper:
        element.tail = None
        ET.indent(element, space="\t")
        parts.append(ET.tostring(element, encoding="unicode"))
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text("\n".join(parts) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _entry_path(text: Optional[str]) -> str:
    text = (text or "").strip()
    return text[2:] if text.startswith("./") else text


def update_gamelist(gamelist: Path, rom_name: str, details: Dict[str, str]) -> None:
    """
    Add or update one game in a gamelist.xml.

    Only the fields in `details` are changed. Everything else ES-DE keeps
    there (play count, favourites, last played, other games) is left alone.
    A one-time backup is kept as gamelist.xml.bak.
    """
    with _gamelist_lock:
        gamelist.parent.mkdir(parents=True, exist_ok=True)
        wrapper = _read_gamelist(gamelist)
        game_list = wrapper.find("gameList")

        game = next((g for g in game_list.findall("game")
                     if _entry_path(g.findtext("path")) == rom_name), None)
        if game is None:
            game = ET.SubElement(game_list, "game")
            ET.SubElement(game, "path").text = f"./{rom_name}"

        for field in GAMELIST_FIELDS:
            if field not in details:
                continue
            element = game.find(field)
            if element is None:
                element = ET.SubElement(game, field)
            element.text = details[field]

        backup = gamelist.with_name(gamelist.name + ".bak")
        if gamelist.exists() and not backup.exists():
            shutil.copy2(gamelist, backup)
        _write_gamelist(gamelist, wrapper)


def esde_is_running() -> bool:
    """True if ES-DE is open (it rewrites gamelists when it quits)"""
    if sys.platform == "win32":
        return False  # TODO when Windows is supported
    try:
        return subprocess.run(["pgrep", "-x", "ES-DE"], capture_output=True,
                              timeout=5).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False
