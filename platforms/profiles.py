"""
Where each RomM platform lives on disk.

ROM folders use ES-DE system names (roms/<system>/), because ES-DE only finds
games in folders it knows. Users can override the folder per platform.
"""

from typing import Optional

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
