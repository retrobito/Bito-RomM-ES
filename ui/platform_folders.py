"""
Platform directory mapping: which folder inside the ROMs folder each RomM
platform downloads into. Shared by the setup wizard and Settings.

Each platform starts on the folder ES-DE expects (e.g. amstradcpc), which is
used if it exists and created on the first download if it doesn't. Users of
another frontend can pick any folder already in their ROMs folder.
"""

from typing import Dict, List

from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView, QComboBox, QHeaderView, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from api.romm_client import RomMClient
from i18n import tr
from platforms.profiles import (
    DUPLICATE, EXISTS, NOT_ESDE, default_folder, folder_key, folder_status, local_folders,
)
from ui import threads
from ui.widgets import ERROR_COLOR, NoticeBar, set_item_icon, set_text_color

COL_NAME, COL_FOLDER, COL_STATUS = range(3)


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
    """RomM platform -> local folder table. Only changes from the default are stored."""

    refresh_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._platforms: List[dict] = []
        self._slugs: List[str] = []           # per row
        self._names: Dict[str, str] = {}      # slug -> platform name
        self._defaults: Dict[str, str] = {}   # slug -> ES-DE folder
        self._values: Dict[str, str] = {}     # slug -> chosen folder
        # Overrides for platforms not in the current list, kept as they are
        self._other_overrides: Dict[str, str] = {}
        self._roms_folder = ""
        self._existing: List[str] = []
        self._thread = None
        self._rescan = QTimer(self)
        self._rescan.setSingleShot(True)
        self._rescan.timeout.connect(self._rebuild_rows)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 16, 0, 0)
        layout.setSpacing(10)

        info = QLabel(tr(
            "Each RomM platform downloads into a folder inside your ROMs folder. It starts "
            "on the folder ES-DE expects, and uses it if it's already there. If you use "
            "another frontend, choose one of your own folders instead."))
        info.setWordWrap(True)
        layout.addWidget(info)

        self.status_label = QLabel("")
        self.status_label.setProperty("role", "muted")
        self.status_label.hide()
        layout.addWidget(self.status_label)
        # Loading problems, with Try Again (refresh_requested) when it helps
        self.notice = NoticeBar()
        layout.addWidget(self.notice)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([tr("Platform"), tr("Local Folder"), tr("Status")])
        header = self.table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(COL_NAME, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(COL_FOLDER, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(COL_STATUS, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(COL_FOLDER, 230)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSortingEnabled(False)
        layout.addWidget(self.table, 1)

        note = QLabel(tr("Changing a folder doesn't move games you've already downloaded; "
                         "they stay where they are."))
        note.setProperty("role", "hint")
        note.setWordWrap(True)
        layout.addWidget(note)


    # Loading

    def set_roms_folder(self, path: str, rescan: bool = False):
        """
        The ROMs folder whose folders are offered (may change while editing).
        rescan: look at its folders again even if the path is the same.
        """
        if path != self._roms_folder or rescan:
            self._roms_folder = path
            self._rescan.start(300)  # it may be being typed

    def fetch(self, url: str, api_key: str, overrides: Dict[str, str]):
        """Load platforms from RomM in the background"""
        if self._thread and self._thread.isRunning():
            return
        current = self.overrides() if self.table.rowCount() else overrides
        self.notice.hide()
        self._set_status(tr("Loading platforms…"))
        self._thread = FetchPlatformsThread(url, api_key)
        self._thread.loaded.connect(lambda p: self._on_loaded(p, current))
        self._thread.failed.connect(lambda e: self._on_failed(e, current))
        threads.start(self._thread)

    def _set_status(self, text: str):
        self.status_label.setText(text)
        self.status_label.setVisible(bool(text))

    def show_problem(self, text: str, retry: bool = False):
        """Show why the platforms can't be loaded, with Try Again if retrying could help"""
        actions = [(tr("Try Again"), self.refresh_requested.emit)] if retry else None
        self.notice.show_notice(text, "error", actions=actions, dismiss=None)

    def _on_loaded(self, platforms: list, overrides: Dict[str, str]):
        self._set_status("")
        self.set_platforms(platforms, overrides)

    def _on_failed(self, error: str, overrides: Dict[str, str]):
        self._set_status("")
        self.show_problem(tr("Couldn't load the platforms from RomM: {error}", error=error), retry=True)
        if not self.table.rowCount() and overrides:
            # Still let the user see and edit the folders they changed
            self.set_platforms([{"slug": s, "name": s} for s in overrides], overrides)

    def set_platforms(self, platforms: List[dict], overrides: Dict[str, str]):
        platforms = sorted(platforms, key=lambda p: (p.get("display_name") or
                                                     p.get("custom_name") or
                                                     p.get("name") or "").lower())
        self._platforms = platforms
        self._slugs = []
        self._names.clear()
        self._defaults.clear()
        self._values.clear()
        listed = {p.get("slug") or p.get("fs_slug") or "" for p in platforms}
        self._other_overrides = {k: v for k, v in overrides.items() if k not in listed}
        for p in platforms:
            slug = p.get("slug") or p.get("fs_slug") or ""
            self._slugs.append(slug)
            self._names[slug] = p.get("display_name") or p.get("custom_name") or p.get("name") or slug
            self._defaults[slug] = default_folder(slug, p.get("fs_slug"))
            self._values[slug] = overrides.get(slug) or self._defaults[slug]
        self._rebuild_rows()

    # Rows

    def _rebuild_rows(self):
        """(Re)create every row, e.g. after the ROMs folder changed"""
        self._existing = local_folders(self._roms_folder)
        self.table.setRowCount(len(self._slugs))
        for row, slug in enumerate(self._slugs):
            name_item = QTableWidgetItem(self._names[slug])
            name_item.setToolTip(tr("RomM platform: {slug}", slug=slug))
            self.table.setItem(row, COL_NAME, name_item)
            self.table.setItem(row, COL_STATUS, QTableWidgetItem())
            self._set_folder_widget(row, slug)
        self._update_statuses()

    def _set_folder_widget(self, row: int, slug: str):
        combo = QComboBox()
        combo.setToolTip(tr("Folder inside your ROMs folder"))
        default, value = self._defaults[slug], self._values[slug]
        combo.addItem(default, default)
        seen = {folder_key(default)}
        if folder_key(value) not in seen and folder_key(value) not in {
                folder_key(f) for f in self._existing}:
            combo.addItem(value, value)  # saved earlier, not created yet
            seen.add(folder_key(value))
        others = [f for f in self._existing if folder_key(f) not in seen]
        if others:
            combo.insertSeparator(combo.count())
            for folder in others:
                combo.addItem(folder, folder)
        index = next((i for i in range(combo.count())
                      if isinstance(combo.itemData(i), str)
                      and folder_key(combo.itemData(i)) == folder_key(value)), 0)
        combo.setCurrentIndex(index)
        combo.activated.connect(lambda i, s=slug, c=combo: self._on_chosen(s, c, i))
        self.table.setCellWidget(row, COL_FOLDER, combo)

    def _row_of(self, slug: str) -> int:
        return self._slugs.index(slug)

    def _on_chosen(self, slug: str, combo: QComboBox, index: int):
        data = combo.itemData(index)
        if isinstance(data, str):
            self._values[slug] = data
            self._update_statuses()

    def _update_statuses(self):
        existing = {folder_key(f) for f in self._existing}
        users: Dict[str, List[str]] = {}
        for slug in self._slugs:
            users.setdefault(folder_key(self._values[slug]), []).append(slug)
        for row, slug in enumerate(self._slugs):
            folder = self._values[slug]
            others = [self._names[s] for s in users[folder_key(folder)] if s != slug]
            status = folder_status(folder, self._defaults[slug], existing, others)
            self._show_status(row, folder, status, others)

    def _show_status(self, row: int, folder: str, status: dict, others: List[str]):
        item = self.table.item(row, COL_STATUS)
        kind, system = status["kind"], status["system"]
        where = (tr("The folder is already in your ROMs folder.") if status["exists"] else
                 tr("It will be created when you download the first game."))
        if kind == DUPLICATE:
            text, icon, role, color = (tr("Also used by {names}", names=", ".join(others)),
                                       "warning", "accent", ERROR_COLOR)
            tip = tr("Games from these platforms would be mixed in one folder.") + " " + where
        elif kind == NOT_ESDE:
            text, icon, role, color = tr("Not an ES-DE folder"), "warning", "accent", ERROR_COLOR
            tip = tr("ES-DE won't show games from this folder unless you've added it as "
                     "a custom system.") + " " + where
        elif kind == EXISTS:
            text, icon, role, color = tr("Folder exists"), "circle-check", "text", None
            tip = where
        else:
            text, icon, role, color = (tr("New folder, created on first download"),
                                       "folder", "muted", None)
            tip = where
        if system:
            tip += "\n" + tr("ES-DE system: {name}", name=system)
        elif kind not in (NOT_ESDE, DUPLICATE):
            tip += "\n" + tr("ES-DE has no system for this platform.")
        item.setText(text)
        item.setToolTip(tip)
        set_item_icon(item, None, icon, role)
        set_text_color(item, None, color)

    def overrides(self) -> Dict[str, str]:
        """Folders the user changed from the default (RomM slug -> folder)"""
        result = dict(self._other_overrides)
        for slug in self._slugs:
            folder = self._values[slug].strip().strip("/")
            if folder and folder != self._defaults.get(slug):
                result[slug] = folder
        return result
