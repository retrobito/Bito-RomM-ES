"""
Table of RomM platforms and the ROM folder each one downloads into.
Shared by the setup wizard and the Settings dialog.
"""

from typing import Dict, List

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView
)

from api.romm_client import RomMClient
from platforms.profiles import default_folder, esde_system_name
from ui import threads
from ui.widgets import set_text_color

COL_NAME, COL_SLUG, COL_FOLDER, COL_ESDE = range(4)


class FetchPlatformsThread(QThread):
    loaded = pyqtSignal(list)
    failed = pyqtSignal(str)

    def __init__(self, url: str, api_key: str):
        super().__init__()
        self.url = url
        self.api_key = api_key

    def run(self):
        try:
            self.loaded.emit(RomMClient(self.url, self.api_key).get_platforms())
        except Exception as e:
            self.failed.emit(str(e))


class PlatformFoldersTable(QWidget):
    """Editable RomM platform -> ROM folder table. Only changes are stored."""

    refresh_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._defaults: Dict[str, str] = {}
        # Overrides for platforms not in the current list, kept as they are
        self._other_overrides: Dict[str, str] = {}
        self._loading = False
        self._thread = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        info = QLabel(
            "Each platform downloads into a folder inside your ROMs folder. The defaults "
            "are ES-DE's system names. Change one only if your setup uses a different name."
        )
        info.setWordWrap(True)
        layout.addWidget(info)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Platform", "RomM slug", "Folder", "ES-DE system"])
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(COL_NAME, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(COL_SLUG, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(COL_FOLDER, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(COL_ESDE, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSortingEnabled(False)
        self.table.itemChanged.connect(self._on_item_changed)
        layout.addWidget(self.table)

        row = QHBoxLayout()
        self.refresh_btn = QPushButton("Refresh from RomM")
        self.refresh_btn.clicked.connect(self.refresh_requested.emit)
        row.addWidget(self.refresh_btn)
        reset_btn = QPushButton("Reset Selected to Default")
        reset_btn.clicked.connect(self._reset_selected)
        row.addWidget(reset_btn)
        self.status_label = QLabel("")
        row.addWidget(self.status_label, 1)
        layout.addLayout(row)

    # Loading

    def fetch(self, url: str, api_key: str, overrides: Dict[str, str]):
        """Load platforms from RomM in the background"""
        if self._thread and self._thread.isRunning():
            return
        current = self.overrides() if self.table.rowCount() else overrides
        self.refresh_btn.setEnabled(False)
        self.status_label.setText("Loading platforms…")
        self._thread = FetchPlatformsThread(url, api_key)
        self._thread.loaded.connect(lambda p: self._on_loaded(p, current))
        self._thread.failed.connect(lambda e: self._on_failed(e, current))
        threads.start(self._thread)

    def _on_loaded(self, platforms: list, overrides: Dict[str, str]):
        self.refresh_btn.setEnabled(True)
        self.status_label.setText(f"{len(platforms)} platforms")
        self.set_platforms(platforms, overrides)

    def _on_failed(self, error: str, overrides: Dict[str, str]):
        self.refresh_btn.setEnabled(True)
        self.status_label.setText(f"Couldn't load platforms: {error}")
        if not self.table.rowCount() and overrides:
            # Still let the user see and edit the folders they changed
            self.set_platforms([{"slug": s, "name": s} for s in overrides], overrides)

    def set_platforms(self, platforms: List[dict], overrides: Dict[str, str]):
        self._loading = True
        self._defaults.clear()
        platforms = sorted(platforms, key=lambda p: (p.get("display_name") or
                                                     p.get("custom_name") or
                                                     p.get("name") or "").lower())
        listed = {p.get("slug") or p.get("fs_slug") or "" for p in platforms}
        self._other_overrides = {k: v for k, v in overrides.items() if k not in listed}
        self.table.setRowCount(len(platforms))
        for i, p in enumerate(platforms):
            slug = p.get("slug") or p.get("fs_slug") or ""
            default = default_folder(slug, p.get("fs_slug"))
            self._defaults[slug] = default
            name = p.get("display_name") or p.get("custom_name") or p.get("name") or slug

            name_item = QTableWidgetItem(name)
            name_item.setFlags(name_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            name_item.setData(Qt.ItemDataRole.UserRole, slug)
            self.table.setItem(i, COL_NAME, name_item)

            slug_item = QTableWidgetItem(slug)
            slug_item.setFlags(slug_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(i, COL_SLUG, slug_item)

            self.table.setItem(i, COL_FOLDER, QTableWidgetItem(overrides.get(slug) or default))

            esde_item = QTableWidgetItem()
            esde_item.setFlags(esde_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(i, COL_ESDE, esde_item)
            self._update_row(i)
        self._loading = False

    # Editing

    def _on_item_changed(self, item: QTableWidgetItem):
        if not self._loading and item.column() == COL_FOLDER:
            self._update_row(item.row())

    def _update_row(self, row: int):
        slug = self.table.item(row, COL_NAME).data(Qt.ItemDataRole.UserRole)
        folder_item = self.table.item(row, COL_FOLDER)
        folder = folder_item.text().strip()
        changed = bool(folder) and folder != self._defaults.get(slug)

        font = folder_item.font()
        font.setBold(changed)
        was_loading = self._loading
        self._loading = True
        folder_item.setFont(font)
        folder_item.setToolTip("Changed from the default "
                               f"({self._defaults.get(slug)})" if changed else "Default")

        esde_item = self.table.item(row, COL_ESDE)
        full_name = esde_system_name(folder or self._defaults.get(slug, ""))
        if full_name:
            esde_item.setText(f"✓ {full_name}")
            set_text_color(esde_item, None, None)
            esde_item.setToolTip("")
        else:
            esde_item.setText("⚠ Not an ES-DE system")
            set_text_color(esde_item, None, "#d08000")
            esde_item.setToolTip("ES-DE won't show games from this folder "
                                 "unless you've added it as a custom system.")
        self._loading = was_loading

    def _reset_selected(self):
        rows = {i.row() for i in self.table.selectedItems()}
        for row in rows:
            slug = self.table.item(row, COL_NAME).data(Qt.ItemDataRole.UserRole)
            self.table.item(row, COL_FOLDER).setText(self._defaults.get(slug, slug))

    def overrides(self) -> Dict[str, str]:
        """Folders the user changed from the default (RomM slug -> folder)"""
        result = dict(self._other_overrides)
        for row in range(self.table.rowCount()):
            slug = self.table.item(row, COL_NAME).data(Qt.ItemDataRole.UserRole)
            folder = self.table.item(row, COL_FOLDER).text().strip().strip("/")
            if folder and folder != self._defaults.get(slug):
                result[slug] = folder
        return result
