#!/usr/bin/env python3
"""
Bito-RomM-ES - download ROMs, BIOS files, and ES-DE artwork from a RomM server
"""

import sys
import os

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt, QSettings
from PyQt6.QtGui import QIcon
from pathlib import Path

from app_info import APP_NAME, APP_AUTHOR, APP_DOMAIN
from config.settings import AppSettings
from ui.main_window import MainWindow
from ui.setup_wizard import SetupWizard


def app_icon_path() -> Path:
    """The app icon: bundled in the built app, or the build output / source image"""
    bundled = getattr(sys, "_MEIPASS", None)
    if bundled:
        return Path(bundled) / "assets" / "icon.png"
    here = Path(__file__).resolve().parent
    built = here / "build" / "icon" / "icon.png"
    return built if built.exists() else here / "assets" / "icon.png"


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
    app.setStyle("macos")
    
    # Load settings
    settings = AppSettings()
    
    # Check if first run
    if not settings.is_configured():
        wizard = SetupWizard(settings)
        if wizard.exec() != 1:  # User cancelled
            sys.exit(0)
    
    # Show main window
    window = MainWindow(settings)
    window.show()
    
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
