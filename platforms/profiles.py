"""
Where each RomM platform lives on disk.

ROM folders use ES-DE system names (roms/<system>/), because ES-DE only finds
games in folders it knows. Users can override the folder per platform.
"""

import sys
from pathlib import Path
from typing import Dict, List, Optional

from platforms.esde_systems import ESDE_EXTENSIONS, ESDE_SYSTEMS, ROMM_SLUG_TO_ESDE


def is_esde_system(folder: str) -> bool:
    """True if ES-DE has a system with this folder name."""
    return folder in ESDE_SYSTEMS


def esde_system_name(folder: str) -> Optional[str]:
    """Full ES-DE system name for a folder, or None if ES-DE doesn't know it."""
    return ESDE_SYSTEMS.get(folder)


def default_folder(slug: str, fs_slug: Optional[str] = None) -> str:
    """
    Default ROM folder name for a RomM platform.

    `slug` is RomM's platform slug (e.g. "ngc"); `fs_slug` is the folder name
    on the RomM server, which may already be an ES-DE name (e.g. "gc").
    """
    if slug in ESDE_SYSTEMS:
        return slug
    if slug in ROMM_SLUG_TO_ESDE:
        return ROMM_SLUG_TO_ESDE[slug]
    if fs_slug and fs_slug in ESDE_SYSTEMS:
        return fs_slug
    # Unknown or custom platform: keep the server's folder name.
    return fs_slug or slug


def system_extensions(folder: str) -> set:
    """File extensions ES-DE accepts for a system folder (lowercase, with dot)."""
    return set(ESDE_EXTENSIONS.get(folder, "").split())


# macOS and Windows folders ignore capitals ("AmstradCPC" is "amstradcpc");
# Linux folders don't.
CASE_INSENSITIVE_FOLDERS = sys.platform in ("darwin", "win32")


def folder_key(name: str, case_insensitive: bool = CASE_INSENSITIVE_FOLDERS) -> str:
    """What makes two folder names the same folder on this system"""
    return name.casefold() if case_insensitive else name


def esde_system_for(folder: str, case_insensitive: bool = CASE_INSENSITIVE_FOLDERS) -> Optional[str]:
    """Full ES-DE system name for a folder (allowing for capitals where they don't matter)"""
    if folder in ESDE_SYSTEMS:
        return ESDE_SYSTEMS[folder]
    if case_insensitive:
        lowered = folder.casefold()
        for name, full in ESDE_SYSTEMS.items():
            if name.casefold() == lowered:
                return full
    return None


def local_folders(roms_folder: str) -> List[str]:
    """Folders directly inside the ROMs folder (none if it isn't available)"""
    if not roms_folder:
        return []
    try:
        entries = [e for e in Path(roms_folder).iterdir()
                   if e.is_dir() and not e.name.startswith(".")]
    except OSError:
        return []
    return sorted((e.name for e in entries), key=str.casefold)


# Other names people commonly give the same system's folder (other frontends,
# handheld firmware, older ES versions), used to find a folder that's already
# there. Only consulted when the ES-DE folder doesn't exist.
FOLDER_ALIASES = {
    "megadrive": ("genesis", "md"),
    "genesis": ("megadrive", "md"),
    "segacd": ("megacd",),
    "megacd": ("segacd",),
    "mastersystem": ("sms",),
    "gamegear": ("gg",),
    "dreamcast": ("dc",),
    "gc": ("gamecube", "ngc"),
    "psx": ("ps1", "ps", "playstation"),
    "nes": ("famicom", "fc"),
    "snes": ("sfc", "superfamicom"),
    "sfc": ("snes",),
    "nds": ("ds",),
    "n3ds": ("3ds",),
    "pcengine": ("tg16", "turbografx16", "pce"),
    "tg16": ("pcengine", "turbografx16", "pce"),
    "pcenginecd": ("tg-cd", "tgcd", "pcecd"),
    "tg-cd": ("pcenginecd", "tgcd", "pcecd"),
    "atarijaguar": ("jaguar",),
    "atarilynx": ("lynx",),
    "amstradcpc": ("cpc",),
    "apple2": ("appleii",),
    "ngp": ("neogeopocket",),
    "ngpc": ("neogeopocketcolor",),
    "neogeocd": ("ngcd",),
    "wonderswan": ("ws",),
    "wonderswancolor": ("wsc",),
    "atari800": ("atari8bit",),
    "windows": ("pc", "win"),
}


def folder_candidates(slug: str, fs_slug: Optional[str] = None) -> List[str]:
    """
    Folder names a platform's games may already be in, best first: the
    ES-DE folder, then RomM's names for the platform, then common aliases.
    """
    default = default_folder(slug, fs_slug)
    names = [default, fs_slug or "", slug, *FOLDER_ALIASES.get(default, ())]
    result, seen = [], set()
    for name in names:
        if name and name.casefold() not in seen:
            seen.add(name.casefold())
            result.append(name)
    return result


def found_folder(slug: str, fs_slug: Optional[str], existing: List[str],
                 taken: set, case_insensitive: bool = CASE_INSENSITIVE_FOLDERS) -> Optional[str]:
    """
    An existing folder (from `existing`, as it's spelled there) for a platform
    whose ES-DE folder isn't there, or None. `taken`: folder_key() of folders
    other platforms use, which are never offered.
    """
    by_key = {folder_key(f, case_insensitive): f for f in existing}
    candidates = folder_candidates(slug, fs_slug)
    if folder_key(candidates[0], case_insensitive) in by_key:
        return None  # the ES-DE folder is there: use it as is
    for name in candidates[1:]:
        key = folder_key(name, case_insensitive)
        if key in by_key and key not in taken:
            return by_key[key]
    return None


# Status of one platform's folder, in order of importance
DUPLICATE, NOT_ESDE, EXISTS, NEW = "duplicate", "not-esde", "exists", "new"


def folder_status(folder: str, default: str, existing: set, shared_with: List[str],
                  case_insensitive: bool = CASE_INSENSITIVE_FOLDERS) -> Dict[str, object]:
    """
    How a platform's chosen folder looks: DUPLICATE (another platform uses it
    too), NOT_ESDE (the user chose a folder ES-DE doesn't know), EXISTS, or NEW
    (created on the first download).

    existing: folder_key() of every folder in the ROMs folder.
    shared_with: names of other platforms using the same folder.
    """
    exists = folder_key(folder, case_insensitive) in existing
    system = esde_system_for(folder, case_insensitive)
    chosen = folder_key(folder, case_insensitive) != folder_key(default, case_insensitive)
    if shared_with:
        kind = DUPLICATE
    elif chosen and system is None:
        kind = NOT_ESDE
    else:
        kind = EXISTS if exists else NEW
    return {"kind": kind, "exists": exists, "system": system}
