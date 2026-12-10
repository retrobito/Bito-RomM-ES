#!/usr/bin/env python3
"""
BitoRomMES - download ROMs, BIOS files, and ES-DE artwork from a RomM server
"""

import subprocess
import sys
import os

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt, QLibraryInfo, QTranslator
from PyQt6.QtGui import QIcon
from pathlib import Path

import i18n
from app_info import APP_NAME, APP_AUTHOR, APP_DOMAIN
from config.settings import AppSettings
from ui.main_window import MainWindow
from ui.theme import theme


def app_icon_path() -> Path:
    """The app icon: bundled in the built app, or the build output / source image"""
    bundled = getattr(sys, "_MEIPASS", None)
    if bundled:
        return Path(bundled) / "assets" / "icon.png"
    here = Path(__file__).resolve().parent
    built = here / "build" / "icon" / "icon.png"
    return built if built.exists() else here / "assets" / "icon.png"


def set_up_language(app: QApplication, setting: str) -> None:
    """
    Show the app in the chosen language (or the system's, for "auto"), including
    Qt's own text, e.g. the Cut/Copy/Paste menu of text boxes
    """
    code = i18n.resolve(setting, i18n.system_languages())
    i18n.set_language(code)
    if code == "en":
        return
    translator = QTranslator(app)
    folder = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    if translator.load(f"qtbase_{code}", folder):
        app.installTranslator(translator)


def relaunch() -> None:
    """Start a new copy of the app (this one is about to exit)"""
    if getattr(sys, "frozen", False):
        executable = Path(sys.executable)
        bundle = next((p for p in executable.parents if p.suffix == ".app"), None)
        if sys.platform == "darwin" and bundle is not None:
            command = ["open", "-n", str(bundle)]
        else:
            command = [sys.executable, *sys.argv[1:]]
    else:
        command = [sys.executable, *sys.argv]
    subprocess.Popen(command, start_new_session=True)


def main():
    # Enable high DPI scaling
    os.environ["QT_AUTO_SCREEN_SCALE_FACTOR"] = "1"
    
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_AUTHOR)
    app.setOrganizationDomain(APP_DOMAIN)
    icon = app_icon_path()
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    
    # Set macOS-specific attributes
    app.setAttribute(Qt.ApplicationAttribute.AA_DontShowIconsInMenus, False)
    # Load settings
    settings = AppSettings()
    set_up_language(app, settings.language)

    # Colours, typeface and icons (the Theme setting: auto, dark or light)
    theme.set_mode(settings.theme)
    theme.setup(app)
    
    # Show main window (it shows first-run setup itself when needed)
    window = MainWindow(settings)
    window.show()
    
    code = app.exec()
    if window.restart_requested:
        relaunch()
    sys.exit(code)


if __name__ == "__main__":
    main()
