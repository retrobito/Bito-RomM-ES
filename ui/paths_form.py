"""
Folder settings form, shared by the setup wizard and the Settings dialog.
"""

from pathlib import Path
from typing import Optional

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox, QGridLayout,
    QLineEdit, QPushButton, QLabel, QFileDialog, QCheckBox
)

from config.settings import AppSettings
from detection.emulator_paths import EmulatorDetector
from utils.esde import MEDIA_TYPES


def _hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setStyleSheet("color: gray; font-size: 11px;")
    return label


class PathsForm(QWidget):
    """ROMs and BIOS folders, ES-DE media, and emulator-specific folders"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.detector = EmulatorDetector()
        self._fields = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet("color: gray;")
        layout.addWidget(self.status_label)

        main = QGroupBox("Your folders")
        form = QFormLayout(main)
        form.addRow("ROMs:", self._path_row("roms", "Choose your ROMs folder"))
        form.addRow("", _hint(
            "Games go in a subfolder per system, named the way ES-DE expects "
            "(e.g. roms/gc, roms/ps2)."))
        form.addRow("BIOS:", self._path_row("bios", "Choose your BIOS folder"))
        form.addRow("", _hint(
            "Laid out like RetroArch's System folder, so you can point RetroArch's "
            "System/BIOS directory here. PS2 BIOS files go in bios/pcsx2/bios."))
        layout.addWidget(main)

        esde = QGroupBox("ES-DE")
        form = QFormLayout(esde)
        form.addRow("Media folder:", self._path_row("esde_media", "Choose ES-DE's media folder"))
        form.addRow("Gamelists folder:", self._path_row(
            "esde_gamelists", "Choose ES-DE's gamelists folder"))
        form.addRow("", _hint(
            "Game titles, descriptions, release dates, etc. from RomM are saved here. "
            "Usually ~/ES-DE/gamelists."))

        media_box = QWidget()
        grid = QGridLayout(media_box)
        grid.setContentsMargins(0, 0, 0, 0)
        self._media_checks = {}
        for i, (folder, label) in enumerate(MEDIA_TYPES):
            check = QCheckBox(label)
            self._media_checks[folder] = check
            grid.addWidget(check, i // 3, i % 3)
        form.addRow("Download:", media_box)
        form.addRow("", _hint("Artwork RomM has for each game. Videos and manuals can be large."))
        layout.addWidget(esde)

        emus = QGroupBox("Emulators")
        form = QFormLayout(emus)
        form.addRow("Dolphin user folder:", self._path_row(
            "dolphin_user", "Choose Dolphin's user folder"))
        form.addRow("", _hint(
            "Needed only for GameCube BIOS: Dolphin loads it from "
            "<user folder>/GC/<region>/IPL.bin. Usually "
            "~/Library/Application Support/Dolphin."))
        form.addRow("PCSX2 BIOS folder:", self._path_row(
            "pcsx2_bios", "Choose PCSX2's BIOS folder"))
        form.addRow("", _hint(
            "Optional. Leave empty if PCSX2 uses bios/pcsx2/bios; otherwise PS2 "
            "BIOS files are copied here too."))
        layout.addWidget(emus)

        saves = QGroupBox("Save folders")
        form = QFormLayout(saves)
        form.addRow("RetroArch saves:", self._path_row("ra_saves", "Choose RetroArch's saves folder"))
        form.addRow("Dolphin saves:", self._path_row("dolphin_saves", "Choose Dolphin's saves folder"))
        form.addRow("PCSX2 memory cards:", self._path_row("pcsx2_saves", "Choose PCSX2's memory card folder"))
        layout.addWidget(saves)

        detect_btn = QPushButton("Detect Folders")
        detect_btn.setToolTip("Fill empty fields from installed emulators and ES-DE")
        detect_btn.clicked.connect(self.auto_detect)
        layout.addWidget(detect_btn)

        layout.addStretch()

    def _path_row(self, key: str, title: str) -> QWidget:
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        edit = QLineEdit()
        browse = QPushButton("Browse…")
        browse.clicked.connect(lambda: self._browse(edit, title))
        h.addWidget(edit)
        h.addWidget(browse)
        self._fields[key] = edit
        return row

    def _browse(self, edit: QLineEdit, title: str):
        start = edit.text() or str(Path.home())
        folder = QFileDialog.getExistingDirectory(self, title, start)
        if folder:
            edit.setText(folder)

    def value(self, key: str) -> str:
        return self._fields[key].text().strip()

    def set_value(self, key: str, value: str):
        self._fields[key].setText(value or "")

    def _fill_if_empty(self, key: str, value: str) -> bool:
        if value and not self.value(key):
            self.set_value(key, value)
            return True
        return False

    def auto_detect(self):
        """Fill empty fields from detected installs. Never overwrites a value."""
        detected = self.detector.detect_all()
        found, missing = [], []

        ra = detected["retroarch"]
        if ra["detected"]:
            found.append("RetroArch")
            self._fill_if_empty("bios", ra.get("bios", ""))
            self._fill_if_empty("ra_saves", ra.get("saves", ""))
        else:
            missing.append("RetroArch")

        dolphin = detected["dolphin"]
        if dolphin["detected"]:
            found.append("Dolphin")
            self._fill_if_empty("dolphin_user", dolphin.get("user_dir", ""))
            self._fill_if_empty("dolphin_saves", dolphin.get("saves", ""))
        else:
            missing.append("Dolphin")

        pcsx2 = detected["pcsx2"]
        if pcsx2["detected"]:
            found.append("PCSX2")
            self._fill_if_empty("pcsx2_saves", pcsx2.get("saves", ""))
            self._fill_if_empty("pcsx2_bios", pcsx2.get("bios", ""))
        else:
            missing.append("PCSX2")

        warnings = []
        esde = detected["esde"]
        if esde["detected"]:
            found.append("ES-DE")
            if esde.get("roms") and not esde.get("roms_available"):
                warnings.append(
                    f"ES-DE's ROMs folder ({esde['roms']}) isn't available. If it's on "
                    "an external drive, connect it before downloading.")
            if esde.get("media") and esde.get("media") == esde.get("roms"):
                warnings.append(
                    "ES-DE's \"Game media directory\" setting is your ROMs folder, so "
                    "ES-DE looks for artwork in roms/<system>/covers. If your artwork is "
                    "somewhere else (usually ~/ES-DE/downloaded_media), change that "
                    "setting in ES-DE under Other Settings, then click Detect Folders again.")
            self._fill_if_empty("roms", esde.get("roms", ""))
            self._fill_if_empty("esde_media", esde.get("media", ""))
            self._fill_if_empty("esde_gamelists", esde.get("gamelists", ""))
        else:
            missing.append("ES-DE")

        parts = []
        if found:
            parts.append("Found: " + ", ".join(found) + ".")
        if missing:
            parts.append("Not found: " + ", ".join(missing) +
                         ". Choose those folders yourself if you use them.")
        self.status_label.setText(" ".join(parts + warnings))

    def validate(self) -> Optional[str]:
        """Error message if a required folder is missing, else None"""
        if not self.value("roms"):
            return "Choose a ROMs folder."
        if not self.value("bios"):
            return "Choose a BIOS folder."
        return None

    def load(self, settings: AppSettings):
        self.set_value("roms", settings.roms_folder)
        self.set_value("bios", settings.bios_folder)
        self.set_value("esde_media", settings.esde_media_path)
        self.set_value("esde_gamelists", settings.esde_gamelists_path)
        chosen = set(settings.esde_media_types)
        for folder, check in self._media_checks.items():
            check.setChecked(folder in chosen)
        self.set_value("dolphin_user", settings.dolphin_user_dir)
        self.set_value("pcsx2_bios", settings.pcsx2_bios_dir)
        self.set_value("ra_saves", settings.get_emulator_path("retroarch", "saves"))
        self.set_value("dolphin_saves", settings.get_emulator_path("dolphin", "saves"))
        self.set_value("pcsx2_saves", settings.get_emulator_path("pcsx2", "saves"))

    def apply(self, settings: AppSettings):
        settings.roms_folder = self.value("roms")
        settings.bios_folder = self.value("bios")
        settings.esde_media_path = self.value("esde_media")
        settings.esde_gamelists_path = self.value("esde_gamelists")
        settings.esde_media_types = [f for f, c in self._media_checks.items() if c.isChecked()]
        settings.dolphin_user_dir = self.value("dolphin_user")
        settings.pcsx2_bios_dir = self.value("pcsx2_bios")
        settings.set_emulator_path("retroarch", "saves", self.value("ra_saves"))
        settings.set_emulator_path("dolphin", "saves", self.value("dolphin_saves"))
        settings.set_emulator_path("pcsx2", "saves", self.value("pcsx2_saves"))
