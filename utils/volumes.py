"""
SD cards and external drives: finding them, keeping macOS's hidden files off
them, and ejecting them.

macOS leaves files on every FAT/exFAT card it touches:

  ._<name>          "AppleDouble" files holding extended attributes. macOS
                    tags every file an app creates (com.apple.provenance), so
                    each file and folder written gets one of these.
  .DS_Store         Finder's window settings, in every folder it shows.
  .fseventsd        file-change log, created when the card is mounted.
  .Spotlight-V100   Spotlight's index.
  .Trashes          the card's Trash.
  __MACOSX          leftovers inside zips made on a Mac.

Handhelds show these as broken games, so the app deletes the ._ files of
everything it writes right away (remove_appledouble), and "Clean & Eject"
removes the rest just before ejecting (clean_volume). Deleting .fseventsd
right before ejecting keeps it off the card; macOS only creates it again
the next time the card is mounted on a Mac.

Spotlight starts indexing a card as soon as it's inserted, and while it does,
`diskutil eject` can wait for minutes, then stay stuck for every eject after
it (its storagekitd helper hangs; Finder's eject still works). So the app
turns indexing off for its cards (stop_spotlight, which needs no admin
rights), and eject() asks DiskArbitration directly, like Finder does
(diskarb.py), with diskutil and umount as fallbacks.
.Spotlight-V100 itself is protected: apps can't delete it without admin
rights, so it's left alone (with indexing off it only holds its settings).

Everything here is plain Python with no Qt, so it can be unit-tested.
"""

import os
import plistlib
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from i18n import tr

IS_MAC = sys.platform == "darwin"

# Start of every AppleDouble (._) file
APPLEDOUBLE_MAGIC = b"\x00\x05\x16\x07"

# Made by macOS at the top of a volume (and the marker older versions of
# this app left to keep Spotlight off)
ROOT_JUNK = (".metadata_never_index",
    ".fseventsd", ".Trashes", ".TemporaryItems",
    ".DocumentRevisions-V100", ".apdisk", ".com.apple.timemachine.donotpresent",
)
# Spotlight's folder: deleted when macOS allows it (it usually doesn't)
SPOTLIGHT_FOLDER = ".Spotlight-V100"
# Made by macOS in any folder
FILE_JUNK = (".DS_Store",)
FOLDER_JUNK = ("__MACOSX",)

# Asks Spotlight not to index the volume. It is left on the card on purpose:
# it's one empty file, and stops the much larger .Spotlight-V100 folder.


@dataclass(frozen=True)
class Volume:
    """A mounted SD card or external drive"""
    mount: Path
    name: str
    uuid: str = ""        # "" when the system doesn't report one
    filesystem: str = ""  # e.g. "MS-DOS FAT32", "ExFAT"
    total: int = 0        # bytes


# Volume details by (mount point, device): diskutil is slow, and a device
# number changes whenever something is mounted again
_info_cache: Dict[Tuple[str, int], Optional[Volume]] = {}
_cache_lock = threading.Lock()


def _diskutil_volume(mount: Path) -> Optional[Volume]:
    """The volume at mount if it's a writable SD card or external drive (macOS)"""
    try:
        out = subprocess.run(["diskutil", "info", "-plist", str(mount)],
                             capture_output=True, timeout=15).stdout
        info = plistlib.loads(out)
    except (OSError, subprocess.SubprocessError, plistlib.InvalidFileException, ValueError):
        return None
    if not info.get("WritableVolume", info.get("Writable", False)):
        return None
    removable = info.get("Ejectable") or info.get("RemovableMedia") or info.get("Removable")
    if info.get("Internal") and not removable:
        return None  # the Mac's own disk (or another volume on it)
    return Volume(
        mount=mount,
        name=info.get("VolumeName") or mount.name,
        uuid=info.get("VolumeUUID") or "",
        filesystem=info.get("FilesystemName") or info.get("FilesystemType") or "",
        total=int(info.get("TotalSize") or info.get("VolumeSize") or 0),
    )


def _generic_volume(mount: Path) -> Optional[Volume]:
    """The volume at mount, on systems without diskutil (no UUID: matched by name)"""
    try:
        total = shutil.disk_usage(mount).total
    except OSError:
        total = 0
    return Volume(mount=mount, name=mount.name or str(mount), total=total)


def _mount_points() -> List[Path]:
    """Where SD cards and external drives are mounted on this system"""
    if IS_MAC:
        roots = [Path("/Volumes")]
    elif sys.platform.startswith("win"):
        return [Path(f"{letter}:\\") for letter in "DEFGHIJKLMNOPQRSTUVWXYZ"
                if os.path.exists(f"{letter}:\\")]
    else:
        user = os.environ.get("USER", "")
        roots = [Path("/media") / user, Path("/run/media") / user, Path("/media"), Path("/mnt")]
    found = []
    for root in roots:
        try:
            entries = sorted(root.iterdir())
        except OSError:
            continue
        for entry in entries:
            if entry not in found and is_mounted(entry):
                found.append(entry)
    return found


def watch_folders() -> List[Path]:
    """Folders whose contents change when a card is inserted or removed"""
    if IS_MAC:
        return [Path("/Volumes")]
    user = os.environ.get("USER", "")
    return [p for p in (Path("/media") / user, Path("/run/media") / user) if p.is_dir()]


def is_mounted(path: Path) -> bool:
    """path is a mount point other than the system's own disk"""
    try:
        return os.path.ismount(path) and os.path.realpath(path) != os.path.realpath("/")
    except OSError:
        return False


def _usable(mount: Path) -> bool:
    """The app may read and write the volume (e.g. not a Time Machine backup)"""
    try:
        os.listdir(mount)
    except OSError:
        return False
    return os.access(mount, os.W_OK)


def list_volumes() -> List[Volume]:
    """Writable SD cards and external drives that are connected now"""
    volumes = []
    for mount in _mount_points():
        try:
            key = (str(mount), os.stat(mount).st_dev)
        except OSError:
            continue
        with _cache_lock:
            known = key in _info_cache
            volume = _info_cache.get(key)
        if not known:
            volume = None
            if _usable(mount):
                volume = _diskutil_volume(mount) if IS_MAC else _generic_volume(mount)
            with _cache_lock:
                _info_cache[key] = volume
        if volume is not None:
            volumes.append(volume)
    return volumes


def free_space(path: Path) -> Optional[int]:
    try:
        return shutil.disk_usage(path).free
    except OSError:
        return None


# Keeping macOS's files off a card

def is_appledouble(path: Path) -> bool:
    """path is a ._ file macOS made (checked by its contents, not just its name)"""
    if not path.name.startswith("._"):
        return False
    try:
        if path.is_symlink() or not path.is_file():
            return False
        with open(path, "rb") as f:
            return f.read(4) == APPLEDOUBLE_MAGIC
    except OSError:
        return False


def remove_appledouble(paths: Iterable[Path], root: Path) -> int:
    """
    Delete the ._ files macOS made for paths: for each path and each folder
    between it and root, plus everything inside a path that is a folder.
    Returns how many were deleted. Errors are ignored (Clean & Eject tries again).
    """
    root = Path(root)
    checked = set()
    removed = 0

    def remove(companion: Path):
        nonlocal removed
        if companion in checked:
            return
        checked.add(companion)
        if is_appledouble(companion):
            try:
                companion.unlink()
                removed += 1
            except OSError:
                pass

    for path in paths:
        path = Path(path)
        current = path
        while current != root and root in current.parents:
            remove(current.parent / ("._" + current.name))
            current = current.parent
        if path.is_dir() and not path.is_symlink():
            for folder, _dirs, files in os.walk(path):
                for name in files:
                    if name.startswith("._"):
                        remove(Path(folder) / name)
    return removed


def spotlight_disabled(root: Path) -> bool:
    """Whether Spotlight indexing is already off for the volume"""
    ok, message = _run(["mdutil", "-s", str(root)], 20)
    return ok and "disabled" in message.lower()


def stop_spotlight(root: Path) -> bool:
    """
    Turn Spotlight indexing off for a volume (macOS; no admin rights needed
    for an external volume). Returns True if it's off.

    The setting is kept in the card's .Spotlight-V100 folder, so it lasts
    until the card is formatted and nothing else needs to be left on the
    card. (A .metadata_never_index file would do the same, but it's one more
    file on the card, and only works if it's there before the card is
    inserted.)
    """
    if not IS_MAC:
        return True
    root = Path(root)
    if spotlight_disabled(root):
        return True
    ok, _message = _run(["mdutil", "-i", "off", str(root)], 20)
    # Changing the setting gives .Spotlight-V100 a ._ file on FAT/exFAT
    remove_appledouble([root / SPOTLIGHT_FOLDER], root)
    return ok


def _size_of(path: Path) -> int:
    try:
        if path.is_symlink() or path.is_file():
            return path.lstat().st_size
        total = 0
        for folder, _dirs, files in os.walk(path):
            for name in files:
                try:
                    total += (Path(folder) / name).lstat().st_size
                except OSError:
                    pass
        return total
    except OSError:
        return 0


def _skip_vanished(function, path, exc_info):
    """
    rmtree error handler: deleting a file on FAT/exFAT also deletes its ._
    file, which rmtree has already listed. Anything else is a real error.
    """
    if not issubclass(exc_info[0], FileNotFoundError):
        raise exc_info[1]


@dataclass
class CleanResult:
    removed: int = 0                 # files and folders deleted
    freed: int = 0                   # bytes
    failed: List[str] = field(default_factory=list)  # what couldn't be deleted, and why
    spotlight_kept: bool = False     # macOS didn't allow deleting .Spotlight-V100


def clean_volume(root: Path, progress: Optional[Callable[[int], None]] = None) -> CleanResult:
    """
    Delete macOS's hidden files from a volume (see the module docstring).
    Games, BIOS files and everything else are left alone. progress(folders)
    is called now and then with the number of folders looked at.
    """
    root = Path(root)
    result = CleanResult()

    def delete(path: Path):
        if not (path.exists() or path.is_symlink()):
            return
        size = _size_of(path)
        try:
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path, onerror=_skip_vanished)
            else:
                path.unlink()
        except FileNotFoundError:
            pass
        except OSError as e:
            # rmtree may have got part of the way; it only counts if it's gone
            if path.exists() or path.is_symlink():
                result.failed.append(f"{path.relative_to(root)}: {e.strerror or e}")
                return
        if path.exists() or path.is_symlink():
            result.failed.append(str(path.relative_to(root)))
            return
        result.removed += 1
        result.freed += size

    for name in ROOT_JUNK:
        path = root / name
        if path.exists() or path.is_symlink():
            delete(path)
    spotlight = root / SPOTLIGHT_FOLDER
    if spotlight.exists():
        failed_before = len(result.failed)
        delete(spotlight)
        if len(result.failed) > failed_before:
            # Protected by macOS: not an error the user can do anything about
            del result.failed[failed_before:]
            result.spotlight_kept = True

    folders = 0
    for folder, dirs, files in os.walk(root):
        folder = Path(folder)
        folders += 1
        if progress and folders % 200 == 0:
            progress(folders)
        if folder == root and SPOTLIGHT_FOLDER in dirs:
            dirs.remove(SPOTLIGHT_FOLDER)
        for name in list(dirs):
            if name in FOLDER_JUNK:
                delete(folder / name)
                dirs.remove(name)
        for name in files:
            path = folder / name
            if name in FILE_JUNK or (name.startswith("._") and is_appledouble(path)):
                delete(path)
    if progress:
        progress(folders)
    return result


def _run(command: List[str], timeout: int) -> Tuple[bool, str]:
    """Run a command: (it worked, its message). A timeout counts as not working."""
    try:
        r = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, tr("{command} didn't finish in {n} seconds", command=command[0], n=timeout)
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)
    return r.returncode == 0, (r.stderr.strip() or r.stdout.strip())


# How long macOS's eject may take before the volume is unmounted directly
EJECT_TIMEOUT = 20


def eject(mount: Path, step: Optional[Callable[[str], None]] = None) -> Tuple[bool, str]:
    """
    Eject the volume, or at least unmount it so it's safe to remove.
    Returns (ok, the system's message if it failed). step(name) is told
    "unmounting" when the slower fallbacks are tried.

    On macOS it asks DiskArbitration directly, like Finder (see diskarb.py:
    `diskutil eject` goes through a helper that can get stuck). If that's
    unavailable or refuses, it tries `diskutil eject`, then unmounting the
    volume directly, which works for volumes mounted by this user.
    """
    mount = Path(mount)
    if sys.platform.startswith("win"):
        return False, tr("Eject it from the system tray instead.")
    _run(["sync"], 60)
    messages = []
    if IS_MAC:
        from utils import diskarb
        try:
            ok, message = diskarb.eject(mount)
        except diskarb.Unavailable:
            ok, message = False, ""
        if ok or not is_mounted(mount):
            return True, ""
        messages.append(message)
        if step:
            step("unmounting")
        ok, message = _run(["diskutil", "eject", str(mount)], EJECT_TIMEOUT)
        if ok or not is_mounted(mount):
            return True, ""
    elif step:
        step("unmounting")
    ok, direct = _run(["umount", str(mount)], 30)
    if ok or not is_mounted(mount):
        return True, ""
    # Busy: something has a file open (e.g. a Finder window counting files).
    # No downloads to the card are running, so unmount it anyway.
    ok, forced = _run(["umount", "-f", str(mount)], 30)
    if ok or not is_mounted(mount):
        return True, ""
    # umount's own message ("Operation not permitted") only means the volume
    # was mounted by macOS, not this user; DiskArbitration's says why
    return False, next((m for m in messages if m), "") or forced or direct
