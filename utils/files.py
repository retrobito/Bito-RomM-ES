"""
File-system helpers: safe names, images, and laying out multi-file games for ES-DE.

Everything here is plain Python with no network or Qt, so it can be unit-tested.
"""

import io
import re
import zipfile
from pathlib import Path
from typing import Callable, List, Optional, Set, Tuple

from i18n import tr

# Cue-sheet style files that point at other files (.bin, .img, ...). When a game
# has any of these, they are what an emulator should be given.
SHEET_EXTENSIONS = {".cue", ".gdi", ".ccd", ".mds", ".toc"}
# Self-contained disc images.
DISC_EXTENSIONS = {
    ".chd", ".iso", ".cdi", ".pbp", ".rvz", ".gcz", ".wbfs", ".wia",
    ".cso", ".ciso", ".zso", ".nrg",
}
PLAYLIST_EXTENSION = ".m3u"
EXTRACT_CHUNK = 1024 * 1024


class FolderUnavailable(Exception):
    """A folder the user chose isn't set, or isn't there (e.g. drive unplugged)"""


def is_macos_junk(member_name: str) -> bool:
    """A zip entry that only holds macOS's hidden files (__MACOSX/, .DS_Store, ._*)"""
    parts = [p for p in member_name.replace("\\", "/").split("/") if p]
    return any(p == "__MACOSX" or p == ".DS_Store" or p.startswith("._") for p in parts)


def safe_name(name: str) -> str:
    """
    A single path component that is safe to create inside a folder.

    Names come from the RomM server, so anything that could climb out of the
    target folder ("../", absolute paths, backslashes) is stripped.
    """
    name = (name or "").replace("\\", "/").replace("\0", "").split("/")[-1].strip()
    if name in ("", ".", ".."):
        raise ValueError(tr("Unusable file name: {name}", name=repr(name)))
    return name


def natural_key(name: str):
    """Sort key that puts 'Disc 2' before 'Disc 10'."""
    return [int(part) if part.isdigit() else part.lower()
            for part in re.split(r"(\d+)", name)]


# Images

def image_for_esde(data: bytes) -> Optional[Tuple[bytes, str]]:
    """
    Image bytes and extension that ES-DE can read (PNG or JPEG).

    PNG and JPEG are passed through unchanged. Anything else (e.g. WebP) is
    converted to PNG. Returns None if the data isn't an image.
    """
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return data, ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return data, ".jpg"
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as img:
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGBA")
            out = io.BytesIO()
            img.save(out, format="PNG")
            return out.getvalue(), ".png"
    except Exception:
        return None


# Where ES-DE looks for media

def media_stem(entry: Path) -> str:
    """
    Name ES-DE expects for a game's media files (without the image extension).

    ES-DE uses the ROM's name, not the game's title, and only strips the
    extension from files: 'Super Mario World (USA).sfc' -> 'Super Mario World (USA)'.
    Folders keep their full name, including ones it treats as a game file:
    'Night Trap (USA).m3u/' -> 'Night Trap (USA).m3u'.
    (ES-DE's FileSystemUtil getStem() skips directories.)
    """
    if entry.is_dir():
        return entry.name
    return Path(entry.name).stem


# Multi-file games

def extract_zip(zip_path: Path, target: Path,
                progress_callback: Optional[Callable[[int, int], None]] = None,
                skip_macos_junk: bool = False) -> None:
    """
    Extract a zip into target, refusing members that would land outside it.

    progress_callback(done, total) is called as data is written, in
    uncompressed bytes. It may raise to stop the extraction.
    skip_macos_junk: leave out __MACOSX/, .DS_Store and ._ files (for SD cards).
    """
    target.mkdir(parents=True, exist_ok=True)
    root = target.resolve()
    with zipfile.ZipFile(zip_path) as zf:
        members = zf.infolist()
        if skip_macos_junk:
            members = [m for m in members if not is_macos_junk(m.filename)]
        for member in members:
            dest = (target / member.filename).resolve()
            if dest != root and root not in dest.parents:
                raise ValueError(tr("Zip entry outside the target folder: {name}", name=member.filename))

        total = sum(m.file_size for m in members)
        done = 0
        for member in members:
            dest = target / member.filename
            if member.is_dir():
                dest.mkdir(parents=True, exist_ok=True)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(member) as src, open(dest, "wb") as out:
                while True:
                    chunk = src.read(EXTRACT_CHUNK)
                    if not chunk:
                        break
                    out.write(chunk)
                    done += len(chunk)
                    if progress_callback:
                        progress_callback(done, total)


def flatten_single_folder(folder: Path) -> None:
    """If folder only contains one subfolder, move that subfolder's contents up."""
    children = [c for c in folder.iterdir() if c.name != ".DS_Store"]
    if len(children) != 1 or not children[0].is_dir():
        return
    inner = children[0]
    temp = folder / (inner.name + ".flatten-tmp")
    inner.rename(temp)
    for item in temp.iterdir():
        item.rename(folder / item.name)
    temp.rmdir()


def _pick_playlist(playlists: List[Path], base_name: str) -> Path:
    for p in playlists:
        if p.stem == base_name:
            return p
    return sorted(playlists, key=lambda p: natural_key(p.name))[0]


def arrange_game_folder(folder: Path, base_name: str, system_extensions: Set[str]) -> str:
    """
    Decide what an extracted multi-file game folder should be called so ES-DE
    shows it as a single game, writing an .m3u playlist for multi-disc games.

    Returns the folder name to use inside the system's ROM folder:
      - 'Game.m3u' for multi-disc games (with Game.m3u inside, listing the discs)
      - 'Game.cue' (etc.) when there is a single disc to launch
      - base_name when there is nothing obvious to launch; ES-DE then shows
        the folder and the user picks the file inside.
    """
    files = [f for f in folder.iterdir() if f.is_file()]
    by_ext = lambda exts: sorted((f for f in files if f.suffix.lower() in exts),
                                 key=lambda f: natural_key(f.name))

    primary: Optional[Path] = None
    playlists = by_ext({PLAYLIST_EXTENSION})
    if playlists:
        primary = _pick_playlist(playlists, base_name)
    else:
        discs = by_ext(SHEET_EXTENSIONS) or by_ext(DISC_EXTENSIONS)
        if len(discs) == 1:
            primary = discs[0]
        elif len(discs) > 1 and PLAYLIST_EXTENSION in system_extensions:
            primary = folder / (base_name + PLAYLIST_EXTENSION)
            primary.write_text("".join(f"{d.name}\n" for d in discs), encoding="utf-8")

    if primary is None or primary.suffix.lower() not in system_extensions:
        return base_name
    return primary.name
