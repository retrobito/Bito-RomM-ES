"""
macOS window chrome: let the sidebar run up under the traffic-light buttons,
as in a native Mac app.

Qt draws the window content under a transparent title bar; the window
title text itself is hidden through the Objective-C runtime, since Qt has
no setting for it. Everything here does nothing on other systems, and
failures are ignored (the window just keeps a normal title bar).
"""

import ctypes
import ctypes.util
import sys

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QWidget

IS_MAC = sys.platform == "darwin"

_NS_WINDOW_TITLE_HIDDEN = 1


def extend_into_title_bar(window: QWidget) -> None:
    """Call before the window is first shown"""
    if not IS_MAC:
        return
    # In Qt 6.9+ this flag's value is ExpandedClientAreaHint on macOS
    window.setWindowFlag(Qt.WindowType.MaximizeUsingFullscreenGeometryHint, True)
    window.setWindowFlag(Qt.WindowType.NoTitleBarBackgroundHint, True)


def hide_title_text(window: QWidget) -> None:
    """Call after the window has been shown (it needs a native window)"""
    if not IS_MAC:
        return
    try:
        objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
        objc.sel_registerName.restype = ctypes.c_void_p
        objc.sel_registerName.argtypes = [ctypes.c_char_p]
        send_ptr = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(
            ("objc_msgSend", objc))
        send_long = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long)(
            ("objc_msgSend", objc))
        view = int(window.winId())
        ns_window = send_ptr(view, objc.sel_registerName(b"window"))
        if ns_window:
            send_long(ns_window, objc.sel_registerName(b"setTitleVisibility:"),
                      _NS_WINDOW_TITLE_HIDDEN)
    except Exception:
        pass
