"""
Folder settings form, shared by the setup wizard and the Settings dialog.
"""

from pathlib import Path
from typing import Optional

from PyQt6.QtCore import pyqtSignal

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLineEdit, QPushButton, QLabel, QFileDialog, QCheckBox
)

from config.settings import AppSettings
from detection.emulator_paths import EmulatorDetector
from i18n import tr
from utils.esde import MEDIA_TYPES
from ui.widgets import section as _section, wide_line_edit, align_labels


def _hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setProperty("role", "hint")
    return label


def _same_folder(a: str, b: str) -> bool:
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return a == b


class PathsForm(QWidget):
    """ROMs and BIOS folders, ES-DE media, and emulator-specific folders"""

    roms_folder_changed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.detector = EmulatorDetector()
        self._fields = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        self.status_label.setProperty("role", "muted")
        layout.addWidget(self.status_label)

        forms = []

        def section(*args):
            forms.append(_section(*args))
            return forms[-1]

        form = section(layout, tr("Library"), tr("Where downloaded games and BIOS files go."))
        form.addRow(tr("ROMs folder:"), self._path_row("roms", tr("Choose your ROMs folder")))
        form.addRow("", _hint(tr(
            "Games go in a subfolder per system, named the way ES-DE expects "
            "(e.g. roms/gc, roms/ps2).")))
        form.addRow(tr("BIOS folder:"), self._path_row("bios", tr("Choose your BIOS folder")))
        form.addRow("", _hint(tr(
            "Laid out like RetroArch's System folder. Point RetroArch's System "
            "directory, and PCSX2's and ARMSX2's BIOS folder, here.")))

        form = section(layout, "ES-DE", tr("Artwork and game details for ES-DE."))
        form.addRow(tr("Media folder:"), self._path_row("esde_media", tr("Choose ES-DE's media folder")))
        form.addRow(tr("Gamelists folder:"), self._path_row(
            "esde_gamelists", tr("Choose ES-DE's gamelists folder")))
        form.addRow("", _hint(tr(
            "Game titles, descriptions, release dates, etc. from RomM are saved here. "
            "Usually ~/ES-DE/gamelists.")))
        media_box = QWidget()
        grid = QGridLayout(media_box)
        grid.setContentsMargins(0, 0, 0, 0)
        self._media_checks = {}
        for i, (folder, label) in enumerate(MEDIA_TYPES):
            check = QCheckBox(tr(label))
            self._media_checks[folder] = check
            grid.addWidget(check, i // 3, i % 3)
        form.addRow(tr("Download:"), media_box)
        form.addRow("", _hint(tr("Artwork RomM has for each game. Videos and manuals can be large.")))

        form = section(layout, "RetroArch")
        form.addRow(tr("Saves folder:"), self._path_row("ra_saves", tr("Choose RetroArch's saves folder")))

        form = section(layout, "Dolphin")
        form.addRow(tr("User folder:"), self._path_row("dolphin_user", tr("Choose Dolphin's user folder")))
        form.addRow("", _hint(tr(
            "Needed for the GameCube BIOS: Dolphin loads it from "
            "<user folder>/GC/<region>/IPL.bin. Usually "
            "~/Library/Application Support/Dolphin.")))
        form.addRow(tr("Saves folder:"), self._path_row("dolphin_saves", tr("Choose Dolphin's saves folder")))

        form = section(layout, "PCSX2")
        form.addRow(tr("Extra BIOS folder:"), self._path_row(
            "pcsx2_bios", tr("Choose a folder for {name}'s BIOS files", name="PCSX2")))
        form.addRow("", _hint(tr(
            "Usually empty: PS2 BIOS files go in your BIOS folder, so point {name} there. "
            "Fill this in only if {name} must use another folder; the files are copied there too.",
            name="PCSX2")))
        form.addRow(tr("Memory cards:"), self._path_row(
            "pcsx2_saves", tr("Choose {name}'s memory card folder", name="PCSX2")))

        form = section(layout, "ARMSX2")
        form.addRow(tr("Extra BIOS folder:"), self._path_row(
            "armsx2_bios", tr("Choose a folder for {name}'s BIOS files", name="ARMSX2")))
        form.addRow("", _hint(tr(
            "Usually empty: PS2 BIOS files go in your BIOS folder, so point {name} there. "
            "Fill this in only if {name} must use another folder; the files are copied there too.",
            name="ARMSX2")))
        form.addRow(tr("Memory cards:"), self._path_row(
            "armsx2_saves", tr("Choose {name}'s memory card folder", name="ARMSX2")))
        layout.addSpacing(8)
        align_labels(forms)

        detect_btn = QPushButton(tr("Detect Folders"))
        detect_btn.setToolTip(tr("Fill empty fields from installed emulators and ES-DE"))
        detect_btn.clicked.connect(self.auto_detect)
        layout.addWidget(detect_btn)

        layout.addStretch()

    def _path_row(self, key: str, title: str) -> QWidget:
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        edit = wide_line_edit(QLineEdit())
        browse = QPushButton(tr("Browse…"))
        browse.clicked.connect(lambda: self._browse(edit, title))
        h.addWidget(edit, 1)
        h.addWidget(browse)
        self._fields[key] = edit
        if key == "roms":
            edit.textChanged.connect(lambda text: self.roms_folder_changed.emit(text.strip()))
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
        else:
            missing.append("PCSX2")

        armsx2 = detected["armsx2"]
        if armsx2["detected"]:
            found.append("ARMSX2")
            self._fill_if_empty("armsx2_saves", armsx2.get("saves", ""))
        else:
            missing.append("ARMSX2")

        warnings = []
        bios = self.value("bios")
        for name, info in (("PCSX2", pcsx2), ("ARMSX2", armsx2)):
            theirs = info.get("bios", "") if info["detected"] else ""
            if bios and theirs and not _same_folder(theirs, bios):
                warnings.append(tr(
                    "{name} looks for BIOS files in {theirs}. Change its BIOS folder to "
                    "{bios} in {name}'s settings so it finds the PS2 BIOS.",
                    name=name, theirs=theirs, bios=bios))
        esde = detected["esde"]
        if esde["detected"]:
            found.append("ES-DE")
            if esde.get("roms") and not esde.get("roms_available"):
                warnings.append(tr(
                    "ES-DE's ROMs folder ({folder}) isn't available. If it's on "
                    "an external drive, connect it before downloading.", folder=esde["roms"]))
            if esde.get("media") and esde.get("media") == esde.get("roms"):
                warnings.append(tr(
                    "ES-DE's \"Game media directory\" setting is your ROMs folder, so "
                    "ES-DE looks for artwork in roms/<system>/covers. If your artwork is "
                    "somewhere else (usually ~/ES-DE/downloaded_media), change that "
                    "setting in ES-DE under Other Settings, then click Detect Folders again."))
            self._fill_if_empty("roms", esde.get("roms", ""))
            self._fill_if_empty("esde_media", esde.get("media", ""))
            self._fill_if_empty("esde_gamelists", esde.get("gamelists", ""))
        else:
            missing.append("ES-DE")

        parts = []
        if found:
            parts.append(tr("Found: {names}.", names=", ".join(found)))
        if missing:
            parts.append(tr("Not found: {names}. Choose those folders yourself if you use them.",
                            names=", ".join(missing)))
        self.status_label.setText(" ".join(parts + warnings))

    def validate(self) -> Optional[str]:
        """Error message if a required folder is missing, else None"""
        if not self.value("roms"):
            return tr("Choose a ROMs folder.")
        if not self.value("bios"):
            return tr("Choose a BIOS folder.")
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
        self.set_value("armsx2_bios", settings.armsx2_bios_dir)
        self.set_value("armsx2_saves", settings.get_emulator_path("armsx2", "saves"))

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
        settings.armsx2_bios_dir = self.value("armsx2_bios")
        settings.set_emulator_path("armsx2", "saves", self.value("armsx2_saves"))
