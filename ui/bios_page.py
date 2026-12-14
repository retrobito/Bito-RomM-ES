"""
BIOS page: every BIOS/firmware file on the RomM server, grouped by
platform, showing whether it's installed and where it goes.

Shown inside the main window (no popups). Select files the usual way
(click, Cmd-click, Shift-click); selecting a platform row selects all of
its files.
"""

import html
from typing import Dict, List, Optional

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QPushButton,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from api.romm_client import RomMClient, RomMError
from config.settings import AppSettings
from i18n import N_, ntr, tr
from config.cards import local_name
from utils.downloader import Downloader
from ui import threads
from ui.theme import theme
from ui.download_manager import BIOS, FAILED, DownloadManager, Job
from ui.downloads_panel import format_size, job_status_text
from ui.widgets import (
    ACTIVE_COLOR, ERROR_COLOR, NoticeBar, page_header, set_item_icon, set_text_color,
)

COL_NAME, COL_SIZE, COL_STATUS, COL_DEST = range(4)
ROLE_DATA = Qt.ItemDataRole.UserRole

# status -> (text, through tr(); icon, icon colour role, text colour)
STATUS_TEXT = {
    "installed": (N_("Installed"), "circle-check", "text", None),
    "partial": (N_("Partly installed"), "warning", "muted", None),
    "missing": (N_("Not installed"), None, "text", None),
    "unavailable": (N_("Can't place"), "warning", "accent", ERROR_COLOR),
}


class FetchFirmwareThread(QThread):
    loaded = pyqtSignal(list, list)  # firmware, platforms
    failed = pyqtSignal(str)

    def __init__(self, client: RomMClient):
        super().__init__()
        self.client = client

    def run(self):
        try:
            self.loaded.emit(self.client.get_firmware(), self.client.get_platforms())
        except RomMError as e:
            self.failed.emit(str(e))


class BiosPage(QWidget):
    def __init__(self, client: RomMClient, settings: AppSettings,
                 manager: DownloadManager, parent=None):
        super().__init__(parent)
        self.client = client
        self.settings = settings
        self.manager = manager
        self._platforms: Dict[int, dict] = {}
        self._file_items: Dict[int, QTreeWidgetItem] = {}  # firmware id -> item
        self._loaded = False
        self._generation = 0
        self._folder_warning = False  # the notice is showing the BIOS folder problem

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 20, 32, 20)
        layout.setSpacing(12)

        header = page_header(layout, tr("BIOS Files"))
        self.refresh_btn = QPushButton(tr("Refresh"))
        self.refresh_btn.setIcon(theme.icon("refresh"))
        self.refresh_btn.clicked.connect(self.reload)
        header.addWidget(self.refresh_btn)

        self.info = QLabel()
        self.info.setProperty("role", "muted")
        self.info.setWordWrap(True)
        layout.addWidget(self.info)

        self.notice = NoticeBar()
        layout.addWidget(self.notice)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels([tr("File"), tr("Size"), tr("Status"), tr("Goes to")])
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tree.setUniformRowHeights(True)
        header_view = self.tree.header()
        header_view.setSectionResizeMode(COL_NAME, QHeaderView.ResizeMode.Stretch)
        header_view.setSectionResizeMode(COL_SIZE, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(COL_STATUS, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(COL_DEST, QHeaderView.ResizeMode.Stretch)
        self.tree.itemSelectionChanged.connect(self._update_buttons)
        layout.addWidget(self.tree)

        row = QHBoxLayout()
        self.status_label = QLabel("")
        row.addWidget(self.status_label, 1)
        self.select_missing_btn = QPushButton(tr("Select Missing"))
        self.select_missing_btn.clicked.connect(self._select_missing)
        self.select_none_btn = QPushButton(tr("Select None"))
        self.select_none_btn.clicked.connect(self.tree.clearSelection)
        self.download_btn = QPushButton(tr("Download Selected"))
        self.download_btn.setDefault(True)
        self.download_btn.clicked.connect(self._download_selected)
        for b in (self.select_missing_btn, self.select_none_btn, self.download_btn):
            row.addWidget(b)
        layout.addLayout(row)

        manager.job_changed.connect(self._on_job_changed)
        manager.jobs_added.connect(lambda jobs: [self._on_job_changed(j) for j in jobs])
        manager.bios_finished.connect(self._refresh_statuses)

        self._update_info()
        self._update_buttons()

    # Loading

    @property
    def downloader(self) -> Downloader:
        """Downloads to the current destination (this computer or an SD card)"""
        return self.manager.downloader

    def set_client(self, client: RomMClient):
        """Use a new RomM connection (after Settings); reloads next time it's shown"""
        self.client = client
        self._loaded = False

    def on_destination_changed(self):
        """Show what's installed where downloads go now"""
        self._update_info()
        if self._loaded:
            self._refresh_statuses()

    def showEvent(self, event):
        super().showEvent(event)
        self._update_info()
        if not self._loaded:
            self.reload()
        else:
            self._refresh_statuses()  # folders may have changed in Settings

    def reload(self):
        self._loaded = True
        self._generation += 1
        generation = self._generation
        self.status_label.setText(tr("Loading BIOS files from RomM…"))
        self.refresh_btn.setEnabled(False)
        thread = FetchFirmwareThread(self.client)
        thread.loaded.connect(
            lambda f, p: generation == self._generation and self._on_loaded(f, p))
        thread.failed.connect(
            lambda e: generation == self._generation and self._on_failed(e))
        threads.start(thread)

    def _on_failed(self, error: str):
        self.refresh_btn.setEnabled(True)
        self.status_label.setText("")
        self._folder_warning = False
        self.notice.show_notice(tr("Couldn't load BIOS files from RomM: {error}", error=error),
                                "error", actions=[(tr("Try Again"), self.reload)])

    def _update_info(self):
        d = self.downloader
        if d.is_card:
            folder = d.settings.bios_folder or d.settings.card.get("bios_folder") or ""
            self.info.setText(
                tr("<b>BIOS folder on “{dest}”:</b> {folder}", dest=html.escape(d.target_name),
                   folder=html.escape(folder) or tr("not set")) + "<br>" +
                html.escape(tr("Each file goes in the subfolder its emulator expects. GameCube "
                               "files also go in GC/<region>/IPL.bin for standalone Dolphin. "
                               "Nothing is saved to {local}.", local=local_name())))
        else:
            folder = self.settings.bios_folder
            self.info.setText(
                tr("<b>BIOS folder:</b> {folder}", folder=folder or tr("not set")) + "<br>" +
                tr("Each file goes in the subfolder its emulator expects. PS2 files are also "
                   "copied to PCSX2's and ARMSX2's BIOS folders, and GameCube files to Dolphin, "
                   "when those folders are set in Settings."))
        problem = d.folder_problem("bios")
        if problem:
            self._folder_warning = True
            self.notice.show_notice(problem, "warning", dismiss=None)
        elif self._folder_warning:
            self._folder_warning = False
            self.notice.hide()

    @staticmethod
    def _platform_name(platform: dict) -> str:
        return (platform.get("display_name") or platform.get("custom_name") or
                platform.get("name") or platform.get("slug") or tr("Unknown"))

    def _on_loaded(self, firmware: list, platforms: list):
        self.refresh_btn.setEnabled(True)
        self._platforms = {p.get("id"): p for p in platforms}
        groups: Dict[int, List[dict]] = {}
        for f in firmware:
            groups.setdefault(f.get("platform_id"), []).append(f)

        self.tree.clear()
        self._file_items.clear()
        ordered = sorted(groups.items(),
                         key=lambda kv: self._platform_name(self._platforms.get(kv[0], {})).lower())
        for platform_id, files in ordered:
            parent = QTreeWidgetItem([self._platform_name(self._platforms.get(platform_id, {})),
                                      "", "", ""])
            font = parent.font(COL_NAME)
            font.setBold(True)
            parent.setFont(COL_NAME, font)
            self.tree.addTopLevelItem(parent)
            for f in sorted(files, key=lambda f: (f.get("file_name") or "").lower()):
                item = QTreeWidgetItem([f.get("file_name") or "?",
                                        format_size(int(f.get("file_size_bytes") or 0)), "", ""])
                item.setData(COL_NAME, ROLE_DATA, f)
                parent.addChild(item)
                self._file_items[f.get("id")] = item
        self.tree.expandAll()
        self._refresh_statuses()

    def _slug_and_platform(self, firmware: dict):
        platform = self._platforms.get(firmware.get("platform_id"), {})
        return platform.get("slug") or "", self._platform_name(platform)

    # Status

    def _refresh_statuses(self):
        installed = 0
        for item in self._file_items.values():
            firmware = item.data(COL_NAME, ROLE_DATA)
            slug, _ = self._slug_and_platform(firmware)
            status = self.downloader.bios_status(firmware, slug)
            item.setData(COL_STATUS, ROLE_DATA, status)
            installed += status == "installed"

            plan = self.downloader.bios_plan(firmware, slug)
            # On a card, every copy is inside the BIOS folder, created on the first download
            warnings = plan.warnings + ([] if self.downloader.is_card else [
                tr("{name}: its folder ({folder}) isn't available, so it won't be copied there.",
                   name=d.label, folder=d.root)
                for d in plan.destinations if not d.root.is_dir()])
            item.setText(COL_DEST, ", ".join(d.label for d in plan.destinations) or "—")
            set_item_icon(item, COL_DEST, "warning" if warnings else None, "accent")
            item.setToolTip(COL_DEST, "\n".join([str(d.path) for d in plan.destinations] +
                                                warnings))

            job = self._job_for(firmware)
            if job is not None and not job.finished:
                self._show_job(item, job)
            elif job is not None and job.status == FAILED:
                item.setText(COL_STATUS, tr("Failed: {error}", error=job.message))
                set_item_icon(item, COL_STATUS, "warning", "accent")
                set_text_color(item, COL_STATUS, ERROR_COLOR)
                item.setToolTip(COL_STATUS, job.message)
            else:
                text, icon, icon_role, color = STATUS_TEXT[status]
                item.setText(COL_STATUS, tr(text))
                set_item_icon(item, COL_STATUS, icon, icon_role)
                set_text_color(item, COL_STATUS, color)
                item.setToolTip(COL_STATUS, job.warning if job is not None else "")

        # Platform rows summarise their files
        for i in range(self.tree.topLevelItemCount()):
            parent = self.tree.topLevelItem(i)
            statuses = [parent.child(j).data(COL_STATUS, ROLE_DATA)
                        for j in range(parent.childCount())]
            done = statuses.count("installed")
            parent.setText(COL_STATUS, tr("{done} of {total} installed",
                                          done=done, total=len(statuses)))
            set_item_icon(parent, COL_STATUS, "circle-check" if done == len(statuses) else None)

        if self._file_items:
            self.status_label.setText(
                ntr("{n} BIOS file on RomM · {installed} installed",
                    "{n} BIOS files on RomM · {installed} installed",
                    len(self._file_items), installed=installed))
        self._update_buttons()

    def _job_for(self, firmware: dict) -> Optional[Job]:
        """The latest job for this file and the current destination"""
        for job in reversed(self.manager.jobs):
            if (job.kind == BIOS and job.item.get("id") == firmware.get("id")
                    and self.manager.is_current(job)):
                return job
        return None

    def _show_job(self, item: QTreeWidgetItem, job: Job):
        item.setText(COL_STATUS, job_status_text(job, self.manager))
        set_item_icon(item, COL_STATUS, "download", "accent")
        set_text_color(item, COL_STATUS, ACTIVE_COLOR)

    def _on_job_changed(self, job: Job):
        if job.kind != BIOS or not self.manager.is_current(job):
            return
        item = self._file_items.get(job.item.get("id"))
        if item is not None and not job.finished:
            self._show_job(item, job)

    # Selecting and downloading

    def _selected_files(self) -> List[dict]:
        """Selected files, plus every file of each selected platform row"""
        chosen: Dict[int, dict] = {}
        for item in self.tree.selectedItems():
            items = ([item.child(i) for i in range(item.childCount())]
                     if item.parent() is None else [item])
            for file_item in items:
                firmware = file_item.data(COL_NAME, ROLE_DATA)
                chosen[firmware.get("id")] = firmware
        return list(chosen.values())

    def _select_missing(self):
        self.tree.clearSelection()
        for item in self._file_items.values():
            if item.data(COL_STATUS, ROLE_DATA) in ("missing", "partial"):
                item.setSelected(True)

    def _update_buttons(self):
        count = len(self._selected_files())
        self.download_btn.setText(tr("Download Selected ({n})", n=count) if count
                                  else tr("Download Selected"))
        self.download_btn.setEnabled(bool(count))
        has_files = bool(self._file_items)
        self.select_missing_btn.setEnabled(has_files)
        self.select_none_btn.setEnabled(bool(self.tree.selectedItems()))

    def _download_selected(self):
        problem = self.downloader.folder_problem("bios")
        if problem:
            self._folder_warning = False
            self.notice.show_notice(problem, "error")
            return
        items = []
        for firmware in self._selected_files():
            slug, platform_name = self._slug_and_platform(firmware)
            items.append((firmware, slug, platform_name))
        added = self.manager.enqueue_bios(items)
        self.tree.clearSelection()
        if added:
            self._folder_warning = False
            self.notice.show_notice(
                ntr("Downloading {n} BIOS file.", "Downloading {n} BIOS files.", added) + " " +
                tr("Progress is shown here and in Downloads."), "info")
