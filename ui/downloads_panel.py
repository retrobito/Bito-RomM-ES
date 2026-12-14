"""
Downloads page: everything queued, running, and finished, with overall
progress and buttons to cancel, retry, and clear.
"""

from typing import Dict

from PyQt6.QtCore import Qt

from i18n import N_, tr
from PyQt6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QProgressBar,
    QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ui.widgets import ACTIVE_COLOR, ERROR_COLOR, page_header, set_item_icon, set_text_color
from ui.download_manager import (
    BIOS, CANCELLED, DONE, EXTRAS, FAILED, QUEUED, RUNNING, SKIPPED,
    DownloadManager, Job,
)

COL_NAME, COL_PLATFORM, COL_TARGET, COL_STATUS = range(4)

# Job stage (English, as the downloader names it) -> text shown, through tr()
STAGE_TEXT = {
    "Starting": N_("Starting…"),
    "Downloading": N_("Downloading"),
    "Finishing": N_("Writing to disk…"),
    "Unpacking": N_("Unpacking"),
    "Getting game details": N_("Getting game details…"),
    "Saving game details": N_("Saving game details…"),
    "Cancelling": N_("Cancelling…"),
}
# Finished, cancelled and skipped jobs use the normal text colour
STATUS_COLORS = {FAILED: ERROR_COLOR, RUNNING: ACTIVE_COLOR}
# status -> (icon, icon colour role)
STATUS_ICONS = {
    QUEUED: ("clock", "muted"), RUNNING: ("download", "accent"), DONE: ("circle-check", "text"),
    FAILED: ("warning", "accent"), CANCELLED: ("x", "muted"), SKIPPED: ("circle-check", "muted"),
    "warning": ("warning", "accent"),
}
KIND_LABEL = {EXTRAS: N_("Artwork & details: {name}"), BIOS: N_("BIOS: {name}")}


def job_status_text(job: Job, manager: DownloadManager, position: int = 0) -> str:
    if job.status == QUEUED:
        return tr("Queued (#{n})", n=position or manager.queue_position(job))
    if job.status == RUNNING:
        stage = STAGE_TEXT.get(job.stage)
        # Other stages (e.g. "Saving covers") come already translated
        text = tr(stage) if stage else f"{job.stage}…"
        if job.percent is not None and not text.endswith("…"):
            text += f" {job.percent}%"
        elif not text.endswith("…"):
            text += "…"
        return text
    if job.status == DONE:
        return job.message
    if job.status == FAILED:
        return tr("Failed: {error}", error=job.message)
    return job.message  # cancelled / skipped


def format_size(size: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


class DownloadsPage(QWidget):
    def __init__(self, manager: DownloadManager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self._items: Dict[int, QTreeWidgetItem] = {}
        self._status: Dict[int, str] = {}  # last status shown, per job id
        self._queued = 0  # how many jobs are waiting, kept up to date in _refresh

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 20, 32, 20)
        layout.setSpacing(12)

        page_header(layout, tr("Downloads"))

        top = QHBoxLayout()
        top.setSpacing(8)
        self.summary = QLabel(tr("No downloads"))
        self.summary.setProperty("role", "muted")
        top.addWidget(self.summary)
        self.overall = QProgressBar()
        self.overall.setMaximumWidth(260)
        self.overall.setTextVisible(False)
        top.addWidget(self.overall, 1)
        top.addStretch()
        self.cancel_selected_btn = QPushButton(tr("Cancel Selected"))
        self.cancel_selected_btn.clicked.connect(self._cancel_selected)
        self.cancel_all_btn = QPushButton(tr("Cancel All"))
        self.cancel_all_btn.clicked.connect(self.manager.cancel_all)
        self.retry_btn = QPushButton(tr("Retry Failed"))
        self.retry_btn.clicked.connect(self.manager.retry_failed)
        self.clear_btn = QPushButton(tr("Clear Finished"))
        self.clear_btn.clicked.connect(self.manager.clear_finished)
        for b in (self.cancel_selected_btn, self.cancel_all_btn, self.retry_btn, self.clear_btn):
            b.setAutoDefault(False)
            top.addWidget(b)
        layout.addLayout(top)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels([tr("Item"), tr("Platform"), tr("Download To"), tr("Status")])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        header = self.tree.header()
        header.setSectionResizeMode(COL_NAME, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(COL_PLATFORM, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(COL_TARGET, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(COL_STATUS, QHeaderView.ResizeMode.Stretch)
        self.tree.itemSelectionChanged.connect(self._update_buttons)
        layout.addWidget(self.tree, 1)

        manager.jobs_added.connect(self._on_jobs_added)
        manager.job_changed.connect(self._on_job_changed)
        manager.jobs_removed.connect(self._on_jobs_removed)
        self._update_summary()

    def _on_jobs_added(self, jobs: list):
        items = []
        for job in jobs:
            label = KIND_LABEL.get(job.kind)
            name = tr(label, name=job.title) if label else job.title
            item = QTreeWidgetItem([name, job.platform, job.target_name, ""])
            if job.target_id != "local":
                set_item_icon(item, COL_TARGET, "sd-card", "accent")
            item.setData(COL_NAME, Qt.ItemDataRole.UserRole, job.id)
            self._items[job.id] = item
            items.append(item)
        self.tree.addTopLevelItems(items)
        for job in jobs:
            # New jobs go to the end of the queue
            self._refresh(job, self._queued + 1 if job.status == QUEUED else 0)
        self._update_summary()

    def _on_job_changed(self, job: Job):
        status_changed = self._status.get(job.id) != job.status
        self._refresh(job)
        self._update_summary()
        if status_changed and job.status in (RUNNING, CANCELLED):
            # A job left the queue, so the ones behind it move up
            waiting = [j for j in self.manager.jobs if j.status == QUEUED]
            for position, other in enumerate(waiting, 1):
                self._refresh(other, position)

    def _on_jobs_removed(self, ids: list):
        for job_id in ids:
            item = self._items.pop(job_id, None)
            self._status.pop(job_id, None)
            if item is not None:
                self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(item))
        self._update_summary()

    def _refresh(self, job: Job, position: int = 0):
        item = self._items.get(job.id)
        if item is None:
            return
        old = self._status.get(job.id)
        if old != job.status:
            self._queued += (job.status == QUEUED) - (old == QUEUED)
        self._status[job.id] = job.status
        item.setText(COL_STATUS, job_status_text(job, self.manager, position))
        color = STATUS_COLORS.get(job.status)
        if job.status == DONE and job.warning:
            color = ERROR_COLOR
        set_text_color(item, COL_STATUS, color)
        set_item_icon(item, COL_STATUS, *STATUS_ICONS.get(
            "warning" if job.status == DONE and job.warning else job.status, (None,)))
        tip = job.message
        if job.warning:
            tip = f"{tip}\n{job.warning}" if tip else job.warning
        item.setToolTip(COL_STATUS, tip)

    def _update_summary(self):
        c = self.manager.counts()
        total = len(self.manager.jobs)
        finished = c[DONE] + c[FAILED] + c[CANCELLED] + c[SKIPPED]
        if not total:
            self.summary.setText(tr("No downloads"))
        else:
            parts = [tr("{done} of {total} finished", done=finished, total=total)]
            if c[FAILED]:
                parts.append(tr("{n} failed", n=c[FAILED]))
            if c[SKIPPED]:
                parts.append(tr("{n} already downloaded", n=c[SKIPPED]))
            self.summary.setText(" · ".join(parts))
        self.overall.setRange(0, max(total, 1))
        self.overall.setValue(finished)
        self.overall.setVisible(bool(total))
        self.cancel_all_btn.setEnabled(bool(c[QUEUED] or c[RUNNING]))
        self.retry_btn.setEnabled(bool(c[FAILED] or c[CANCELLED]))
        self.clear_btn.setEnabled(bool(finished))
        self._update_buttons()

    def _selected_jobs(self):
        ids = {i.data(COL_NAME, Qt.ItemDataRole.UserRole) for i in self.tree.selectedItems()}
        return [j for j in self.manager.jobs if j.id in ids]

    def _update_buttons(self):
        self.cancel_selected_btn.setEnabled(
            any(not j.finished for j in self._selected_jobs()))

    def _cancel_selected(self):
        for job in self._selected_jobs():
            self.manager.cancel(job)
