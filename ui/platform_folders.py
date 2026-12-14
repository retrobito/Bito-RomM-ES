"""
Platform directory mapping: which folder inside the ROMs folder each RomM
platform downloads into. Shared by the setup wizard and Settings.

Each platform starts on the folder ES-DE expects (e.g. amstradcpc), which is
used if it exists and created on the first download if it doesn't. If it
doesn't exist but a folder with another common name does (e.g. megadrive for
genesis), that one is picked instead. Users can pick any folder already in
the ROMs folder, or type the name of a new one. The folder is looked at again
while the table is shown, so folders made in Finder show up.
"""

from typing import Dict, List

from PyQt6.QtCore import QFileSystemWatcher, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView, QComboBox, QHeaderView, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from api.romm_client import RomMClient
from i18n import tr
from platforms.profiles import (
    DUPLICATE, EXISTS, NOT_ESDE, default_folder, folder_key, folder_status, found_folder,
    local_folders,
)
from ui import threads
from ui.widgets import ERROR_COLOR, NoticeBar, set_item_icon, set_text_color

COL_NAME, COL_FOLDER, COL_STATUS = range(3)

# Combo item data for "New Folder…" (folders are str)
NEW_FOLDER = 1


def valid_folder_name(name: str) -> bool:
    """A single folder name that can be made inside the ROMs folder"""
    return bool(name) and name not in (".", "..") and not name.startswith(".") \
        and not any(c in name for c in '/\\:')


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

    def __init__(self, note: str = "", parent=None):
        """note: shown under the explanation, e.g. which destination these folders are for"""
        super().__init__(parent)
        self._platforms: List[dict] = []
        self._slugs: List[str] = []           # per row
        self._names: Dict[str, str] = {}      # slug -> platform name
        self._defaults: Dict[str, str] = {}   # slug -> ES-DE folder
        self._values: Dict[str, str] = {}     # slug -> folder it downloads into
        self._fs_slugs: Dict[str, str] = {}   # slug -> RomM's folder name
        self._chosen: set = set()             # slugs whose folder the user chose
        # Overrides for platforms not in the current list, kept as they are
        self._other_overrides: Dict[str, str] = {}
        self._roms_folder = ""
        self._existing: List[str] = []
        self._thread = None
        self._rescan = QTimer(self)
        self._rescan.setSingleShot(True)
        self._rescan.timeout.connect(self._rebuild_rows)
        # Notice folders added or removed (e.g. in Finder) while it's shown.
        # The watcher can miss changes on some card formats, so also poll.
        self._watcher = QFileSystemWatcher(self)
        self._watcher.directoryChanged.connect(lambda _p: self._check_folders())
        self._poll = QTimer(self)
        self._poll.setInterval(3000)
        self._poll.timeout.connect(self._check_folders)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 16, 0, 0)
        layout.setSpacing(10)

        info = QLabel(tr(
            "Each RomM platform downloads into a folder inside your ROMs folder. It starts "
            "on the folder ES-DE expects, and uses it if it's already there. If you use "
            "another frontend, choose one of your own folders instead, or New Folder… "
            "to type a name."))
        info.setWordWrap(True)
        layout.addWidget(info)
        if note:
            note_label = QLabel(note)
            note_label.setWordWrap(True)
            note_label.setProperty("role", "muted")
            layout.addWidget(note_label)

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

    def showEvent(self, event):
        super().showEvent(event)
        self._check_folders()
        self._poll.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._poll.stop()

    def _check_folders(self):
        """Show the folders again if some were added or removed"""
        if self._rescan.isActive() or not self._slugs:
            return
        if local_folders(self._roms_folder) != self._existing:
            self._rebuild_rows()

    def _watch(self, path: str):
        old = self._watcher.directories()
        if old != ([path] if path else []):
            if old:
                self._watcher.removePaths(old)
            if path:
                self._watcher.addPath(path)  # ignored if it doesn't exist yet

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
        self._fs_slugs.clear()
        self._chosen = {k for k, v in overrides.items() if v}
        listed = {p.get("slug") or p.get("fs_slug") or "" for p in platforms}
        self._other_overrides = {k: v for k, v in overrides.items() if k not in listed}
        for p in platforms:
            slug = p.get("slug") or p.get("fs_slug") or ""
            self._slugs.append(slug)
            self._names[slug] = p.get("display_name") or p.get("custom_name") or p.get("name") or slug
            self._fs_slugs[slug] = p.get("fs_slug") or ""
            self._defaults[slug] = default_folder(slug, p.get("fs_slug"))
            self._values[slug] = overrides.get(slug) or self._defaults[slug]
        self._rebuild_rows()

    # Rows

    def _rebuild_rows(self):
        """(Re)create every row, e.g. after the ROMs folder changed"""
        self._existing = local_folders(self._roms_folder)
        self._watch(self._roms_folder)
        self._find_existing()
        self.table.setRowCount(len(self._slugs))
        for row, slug in enumerate(self._slugs):
            name_item = QTableWidgetItem(self._names[slug])
            name_item.setToolTip(tr("RomM platform: {slug}", slug=slug))
            self.table.setItem(row, COL_NAME, name_item)
            self.table.setItem(row, COL_STATUS, QTableWidgetItem())
            self._set_folder_widget(row, slug)
        self._update_statuses()

    def _find_existing(self):
        """
        Platforms the user hasn't chosen a folder for use the ES-DE folder, or
        a folder that's already there under another common name (e.g. the
        card's megadrive folder for Genesis) if the ES-DE one isn't.
        """
        taken = {folder_key(self._values[s]) for s in self._chosen if s in self._values}
        taken |= {folder_key(d) for d in self._defaults.values()}
        for slug in self._slugs:
            if slug in self._chosen:
                continue
            found = found_folder(slug, self._fs_slugs.get(slug), self._existing,
                                 taken - {folder_key(self._defaults[slug])})
            self._values[slug] = found or self._defaults[slug]
            if found:
                taken.add(folder_key(found))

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
        combo.insertSeparator(combo.count())
        combo.addItem(tr("New Folder…"), NEW_FOLDER)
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
            self._chosen.add(slug)
            self._update_statuses()
        elif data == NEW_FOLDER:
            self._ask_folder_name(slug, combo)

    def _ask_folder_name(self, slug: str, combo: QComboBox):
        """Let the user type a new folder's name right in the dropdown"""
        combo.setEditable(True)
        combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        edit = combo.lineEdit()
        edit.clear()
        edit.setPlaceholderText(tr("Folder name, then Return"))
        edit.setFocus()
        finished = {"done": False}

        def finish():
            if finished["done"]:
                return
            finished["done"] = True
            name = edit.text().strip()
            if valid_folder_name(name):
                self._values[slug] = name
                self._chosen.add(slug)
                self.notice.hide()
            elif name:
                self.notice.show_notice(tr(
                    "“{name}” can't be a folder name. Use letters and numbers, without "
                    "/ or : and not starting with a dot.", name=name), "error")
            # Recreate the dropdown so the new folder is listed like the others
            QTimer.singleShot(0, lambda: self._refresh_row(slug))

        edit.returnPressed.connect(finish)
        edit.editingFinished.connect(finish)

    def _refresh_row(self, slug: str):
        if slug in self._slugs:
            self._set_folder_widget(self._row_of(slug), slug)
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
        if status["exists"] and folder_key(folder) != folder_key(self._defaults[self._slugs[row]]) \
                and self._slugs[row] not in self._chosen:
            where = tr("Found this folder in your ROMs folder, so games go in it.")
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
