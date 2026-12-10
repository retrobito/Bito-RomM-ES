"""
Save sync, shown as a page inside the main window (no popups)
"""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QComboBox, QProgressBar
)
from PyQt6.QtCore import QThread, pyqtSignal

from api.romm_client import RomMClient
from config.settings import AppSettings
from i18n import ntr, tr
from sync.save_manager import SaveManager, SyncDirection
from ui.widgets import NoticeBar, page_header
from ui import threads


class ScanSavesThread(QThread):
    scan_done = pyqtSignal(list)
    error = pyqtSignal(str)

    def __init__(self, save_manager: SaveManager, platform: str):
        super().__init__()
        self.save_manager = save_manager
        self.platform = platform

    def run(self):
        try:
            self.scan_done.emit(self.save_manager.compare_saves(self.platform))
        except Exception as e:
            self.error.emit(str(e))


class SyncThread(QThread):
    progress = pyqtSignal(int, int, str)  # current, total, name
    sync_done = pyqtSignal(int, int, int)  # uploaded, downloaded, failed
    error = pyqtSignal(str)

    def __init__(self, save_manager: SaveManager, platform: str):
        super().__init__()
        self.save_manager = save_manager
        self.platform = platform

    def run(self):
        try:
            result = self.save_manager.sync_all(
                self.platform,
                progress_callback=lambda c, t, n: self.progress.emit(c, t, n))
            self.sync_done.emit(*result)
        except Exception as e:
            self.error.emit(str(e))


class SyncPage(QWidget):
    """Compare and sync save files with RomM"""

    def __init__(self, client: RomMClient, settings: AppSettings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.save_manager = SaveManager(client, settings)
        self._generation = 0  # ignore results for a platform no longer shown
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 20, 32, 20)
        layout.setSpacing(12)

        page_header(layout, tr("Sync Saves"))

        self.notice = NoticeBar()
        layout.addWidget(self.notice)

        platform_layout = QHBoxLayout()
        platform_layout.addWidget(QLabel(tr("Platform:")))
        self.platform_combo = QComboBox()
        self.platform_combo.currentIndexChanged.connect(self._on_platform_changed)
        platform_layout.addWidget(self.platform_combo)
        self.scan_btn = QPushButton(tr("Scan"))
        self.scan_btn.clicked.connect(self._scan_saves)
        platform_layout.addWidget(self.scan_btn)
        platform_layout.addStretch()
        layout.addLayout(platform_layout)

        self.status_label = QLabel(tr("Choose a platform and click Scan."))
        layout.addWidget(self.status_label)

        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(
            [tr("Save Name"), tr("On This Mac"), tr("On RomM"), tr("Status")])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table, 1)

        self.progress_bar = QProgressBar()
        self.progress_bar.hide()
        layout.addWidget(self.progress_bar)

        bottom = QHBoxLayout()
        self.summary_label = QLabel("")
        bottom.addWidget(self.summary_label, 1)
        self.sync_btn = QPushButton(tr("Sync All"))
        self.sync_btn.clicked.connect(self._sync_all)
        self.sync_btn.setEnabled(False)
        bottom.addWidget(self.sync_btn)
        layout.addLayout(bottom)

    def set_client(self, client: RomMClient):
        self.save_manager = SaveManager(client, self.settings)
        self._on_platform_changed()

    def set_platforms(self, platforms: list):
        current = self.platform_combo.currentData()
        self.platform_combo.blockSignals(True)
        self.platform_combo.clear()
        for platform in platforms:
            self.platform_combo.addItem(
                platform.get("name", platform.get("slug", "")), platform.get("slug", ""))
        index = self.platform_combo.findData(current)
        if index >= 0:
            self.platform_combo.setCurrentIndex(index)
        self.platform_combo.blockSignals(False)

    def _on_platform_changed(self, *_):
        self._generation += 1
        self.table.setRowCount(0)
        self.sync_btn.setEnabled(False)
        self.summary_label.setText("")
        self.status_label.setText(tr("Choose a platform and click Scan."))
        self.notice.hide()

    def _scan_saves(self):
        platform = self.platform_combo.currentData()
        if not platform:
            return
        self._generation += 1
        generation = self._generation
        self.notice.hide()
        self.status_label.setText(tr("Scanning…"))
        self.table.setRowCount(0)
        self.scan_btn.setEnabled(False)

        thread = ScanSavesThread(self.save_manager, platform)
        thread.scan_done.connect(
            lambda saves: generation == self._generation and self._on_scan_complete(saves))
        thread.error.connect(
            lambda e: generation == self._generation and self._on_error(e))
        thread.scan_done.connect(lambda _: self.scan_btn.setEnabled(True))
        thread.error.connect(lambda _: self.scan_btn.setEnabled(True))
        threads.start(thread)

    def _on_scan_complete(self, saves: list):
        self.table.setRowCount(len(saves))
        upload_count = download_count = conflicts = 0
        for i, save in enumerate(saves):
            self.table.setItem(i, 0, QTableWidgetItem(save.name))
            local = save.local_modified.strftime("%Y-%m-%d %H:%M") if save.local_modified else "—"
            remote = save.remote_modified.strftime("%Y-%m-%d %H:%M") if save.remote_modified else "—"
            self.table.setItem(i, 1, QTableWidgetItem(local))
            self.table.setItem(i, 2, QTableWidgetItem(remote))
            direction = save.sync_direction
            if direction == SyncDirection.UPLOAD:
                status = tr("Upload to RomM")
                upload_count += 1
            elif direction == SyncDirection.DOWNLOAD:
                status = tr("Download from RomM")
                download_count += 1
            elif direction == SyncDirection.CONFLICT:
                status = tr("Conflict")
                conflicts += 1
            else:
                status = tr("In sync")
            self.table.setItem(i, 3, QTableWidgetItem(status))

        self.status_label.setText(ntr("Found {n} save file.", "Found {n} save files.", len(saves)))
        summary = tr("{up} to upload, {down} to download", up=upload_count, down=download_count)
        if conflicts:
            summary += ", " + ntr("{n} conflict (left alone)", "{n} conflicts (left alone)", conflicts)
        self.summary_label.setText(summary)
        self.sync_btn.setEnabled(upload_count > 0 or download_count > 0)

    def _on_error(self, error: str):
        self.progress_bar.hide()
        self.status_label.setText("")
        self.notice.show_notice(error, "error")

    def _sync_all(self):
        platform = self.platform_combo.currentData()
        if not platform:
            return
        self.sync_btn.setEnabled(False)
        self.scan_btn.setEnabled(False)
        self.platform_combo.setEnabled(False)
        self.progress_bar.setValue(0)
        self.progress_bar.show()

        thread = SyncThread(self.save_manager, platform)
        thread.progress.connect(self._on_sync_progress)
        thread.sync_done.connect(self._on_sync_complete)
        thread.error.connect(self._on_error)
        thread.error.connect(lambda _: (self.scan_btn.setEnabled(True),
                                        self.platform_combo.setEnabled(True)))
        threads.start(thread)

    def _on_sync_progress(self, current: int, total: int, name: str):
        if total > 0:
            self.progress_bar.setValue(int(current / total * 100))
        self.status_label.setText(tr("Syncing {name}…", name=name))

    def _on_sync_complete(self, uploaded: int, downloaded: int, failed: int):
        self.progress_bar.hide()
        self.scan_btn.setEnabled(True)
        self.platform_combo.setEnabled(True)
        text = tr("Sync finished: {up} uploaded, {down} downloaded", up=uploaded, down=downloaded)
        if failed:
            text += ", " + tr("{n} failed", n=failed)
        self.notice.show_notice(text + ".", "warning" if failed else "success")
        self._scan_saves()
        self.notice.show()  # the rescan hides it; keep the result visible
