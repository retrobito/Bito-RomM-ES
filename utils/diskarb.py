"""
Eject a volume through macOS's DiskArbitration framework, the way Finder does.

`diskutil eject` doesn't talk to DiskArbitration itself: it asks the
storagekitd helper, which can get stuck (e.g. after Spotlight held a card
up) and then leaves every later diskutil eject waiting forever, while
Finder's eject still works. Calling DiskArbitration directly avoids that,
and needs no admin rights for a card macOS mounted.

Uses ctypes only (no PyObjC). macOS only.
"""

import ctypes
import ctypes.util
import time
from pathlib import Path
from typing import Optional, Tuple

from i18n import tr

# DADiskUnmount option: unmount every volume on the disk, not just this one
_UNMOUNT_WHOLE = 0x00080000

# DiskArbitration status codes (DADissenter.h)
_BUSY = 0xF8DA0002
_EXCLUSIVE = 0xF8DA0004
_NOT_MOUNTED = 0xF8DA0007
_NOT_PERMITTED = 0xF8DA0008
_NOT_PRIVILEGED = 0xF8DA0009

_vp = ctypes.c_void_p
_Callback = ctypes.CFUNCTYPE(None, _vp, _vp, _vp)
_frameworks = None


class Unavailable(Exception):
    """DiskArbitration couldn't be used (not macOS, or the framework didn't load)"""


def _load():
    global _frameworks
    if _frameworks is None:
        cf_path = ctypes.util.find_library("CoreFoundation")
        da_path = ctypes.util.find_library("DiskArbitration")
        if not cf_path or not da_path:
            raise Unavailable("DiskArbitration not found")
        try:
            cf = ctypes.cdll.LoadLibrary(cf_path)
            da = ctypes.cdll.LoadLibrary(da_path)
        except OSError as e:
            raise Unavailable(str(e))
        cf.CFURLCreateFromFileSystemRepresentation.restype = _vp
        cf.CFURLCreateFromFileSystemRepresentation.argtypes = [_vp, ctypes.c_char_p, ctypes.c_long, ctypes.c_bool]
        cf.CFRunLoopGetCurrent.restype = _vp
        cf.CFRunLoopRunInMode.argtypes = [_vp, ctypes.c_double, ctypes.c_bool]
        cf.CFRunLoopStop.argtypes = [_vp]
        cf.CFRelease.argtypes = [_vp]
        cf.CFStringGetCString.restype = ctypes.c_bool
        cf.CFStringGetCString.argtypes = [_vp, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
        da.DASessionCreate.restype = _vp
        da.DASessionCreate.argtypes = [_vp]
        da.DASessionScheduleWithRunLoop.argtypes = [_vp, _vp, _vp]
        da.DASessionUnscheduleFromRunLoop.argtypes = [_vp, _vp, _vp]
        da.DADiskCreateFromVolumePath.restype = _vp
        da.DADiskCreateFromVolumePath.argtypes = [_vp, _vp, _vp]
        da.DADiskCopyWholeDisk.restype = _vp
        da.DADiskCopyWholeDisk.argtypes = [_vp]
        da.DADissenterGetStatus.restype = ctypes.c_int32
        da.DADissenterGetStatus.argtypes = [_vp]
        da.DADissenterGetStatusString.restype = _vp
        da.DADissenterGetStatusString.argtypes = [_vp]
        da.DADiskUnmount.argtypes = [_vp, ctypes.c_uint32, _Callback, _vp]
        da.DADiskEject.argtypes = [_vp, ctypes.c_uint32, _Callback, _vp]
        mode = _vp.in_dll(cf, "kCFRunLoopDefaultMode")
        _frameworks = (cf, da, mode)
    return _frameworks


def _describe(status: int, text: str) -> str:
    """What a DiskArbitration refusal means, for the user"""
    if status == _BUSY:
        return tr("an app still has a file open on it")
    if status in (_NOT_PERMITTED, _NOT_PRIVILEGED, _EXCLUSIVE):
        return tr("macOS didn't allow it")
    return text or tr("macOS error {code}", code=hex(status))


def eject(mount: Path, timeout: float = 30) -> Tuple[bool, str]:
    """
    Unmount every volume on the mount's disk, then eject the disk.
    Returns (ok, why not). Raises Unavailable if DiskArbitration can't be used.
    Run it on a background thread: it waits (up to timeout seconds) for macOS.
    """
    cf, da, mode = _load()
    path = str(mount).encode()
    session = da.DASessionCreate(None)
    if not session:
        raise Unavailable("DASessionCreate failed")
    loop = cf.CFRunLoopGetCurrent()
    da.DASessionScheduleWithRunLoop(session, loop, mode)
    owned = [session]
    results = {}

    def callback(name):
        def done(_disk, dissenter, _context):
            if dissenter:
                text = ""
                string = da.DADissenterGetStatusString(dissenter)
                if string:
                    buffer = ctypes.create_string_buffer(512)
                    if cf.CFStringGetCString(string, buffer, 512, 0x08000100):  # UTF-8
                        text = buffer.value.decode("utf-8", "replace")
                results[name] = (da.DADissenterGetStatus(dissenter) & 0xFFFFFFFF, text)
            else:
                results[name] = (0, "")
            cf.CFRunLoopStop(loop)
        return _Callback(done)

    def wait(name, deadline) -> Optional[Tuple[int, str]]:
        while name not in results and time.monotonic() < deadline:
            cf.CFRunLoopRunInMode(mode, 0.5, False)
        return results.get(name)

    try:
        url = cf.CFURLCreateFromFileSystemRepresentation(None, path, len(path), True)
        if not url:
            raise Unavailable("bad path")
        owned.append(url)
        disk = da.DADiskCreateFromVolumePath(None, session, url)
        if not disk:
            return False, tr("macOS doesn't know this disk")
        owned.append(disk)
        whole = da.DADiskCopyWholeDisk(disk)
        if whole:
            owned.append(whole)

        deadline = time.monotonic() + timeout
        unmounted = callback("unmount")  # kept alive until the callback has run
        da.DADiskUnmount(disk, _UNMOUNT_WHOLE, unmounted, None)
        result = wait("unmount", deadline)
        if result is None:
            return False, tr("macOS didn't answer in {n} seconds", n=int(timeout))
        status, text = result
        if status not in (0, _NOT_MOUNTED):
            return False, _describe(status, text)

        if whole:
            # Unmounted is already safe to remove; ejecting also makes it
            # disappear from Disk Utility, like Finder's eject
            ejected = callback("eject")
            da.DADiskEject(whole, 0, ejected, None)
            wait("eject", time.monotonic() + 10)
        return True, ""
    finally:
        da.DASessionUnscheduleFromRunLoop(session, loop, mode)
        for ref in reversed(owned):
            cf.CFRelease(ref)
