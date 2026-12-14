"""
Game detail panel widget
"""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QProgressBar, QToolButton, QGraphicsDropShadowEffect
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QSize
from PyQt6.QtGui import QPixmap, QImage, QColor

from api.romm_client import RomMClient
from i18n import N_, tr
from config.settings import AppSettings
from utils.downloader import Downloader
from ui import threads
from ui.download_manager import CANCELLED, DONE, FAILED, RUNNING, DownloadManager
from ui.downloads_panel import format_size, job_status_text
from ui.theme import theme
from ui.widgets import StatusText

# The cover box in the drawer, 2:3 (width:height); covers fit inside it uncropped
COVER_W, COVER_H = 116, 174


class CoverThread(QThread):
    """Thread for fetching cover"""
    loaded = pyqtSignal(int, bytes)  # rom id, image data

    def __init__(self, client: RomMClient, rom: dict):
        super().__init__()
        self.client = client
        self.rom = rom

    def run(self):
        data = self.client.get_rom_cover(self.rom)
        if data:
            self.loaded.emit(self.rom.get("id"), data)


class GameDetailWidget(QFrame):
    """Game detail panel"""
    
    close_requested = pyqtSignal()
    
    def __init__(self, client: RomMClient, settings: AppSettings, manager: DownloadManager):
        super().__init__()
        self.client = client
        self.settings = settings
        self.manager = manager
        self.current_rom = None
        manager.job_changed.connect(self._on_job_changed)
        manager.jobs_added.connect(self._on_jobs_added)
        
        self.setObjectName("GameDetail")
        self.setFixedHeight(210)

        # Casts a shadow up over the game grid so the drawer reads as a layer above it
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, -4)
        shadow.setColor(QColor(0, 0, 0, 90))
        self.setGraphicsEffect(shadow)
        
        self._setup_ui()
    
    def _setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(32, 18, 24, 18)
        layout.setSpacing(20)
        
        self.cover_label = QLabel()
        self.cover_label.setObjectName("DetailCover")
        self.cover_label.setFixedSize(COVER_W, COVER_H)
        self.cover_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.cover_label)
        
        info_layout = QVBoxLayout()
        info_layout.setSpacing(5)
        
        self.title_label = QLabel()
        self.title_label.setFont(theme.font(20, 600))
        self.title_label.setWordWrap(True)
        self.title_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        info_layout.addWidget(self.title_label)
        
        self.platform_label = QLabel()
        self.platform_label.setProperty("role", "muted")
        self.platform_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        info_layout.addWidget(self.platform_label)
        
        self.file_label = QLabel()
        self.file_label.setProperty("role", "muted")
        self.file_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        info_layout.addWidget(self.file_label)
        
        info_layout.addSpacing(6)
        self.status_label = StatusText()
        info_layout.addWidget(self.status_label)
        
        info_layout.addStretch()
        layout.addLayout(info_layout, 1)
        
        actions_layout = QVBoxLayout()
        actions_layout.setSpacing(10)
        
        close_btn = QToolButton()
        close_btn.setIcon(theme.icon("x", "muted"))
        close_btn.setIconSize(QSize(16, 16))
        close_btn.setToolTip(tr("Close"))
        close_btn.clicked.connect(self.close_requested.emit)
        actions_layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)
        
        actions_layout.addStretch()
        
        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedWidth(220)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.hide()
        actions_layout.addWidget(self.progress_bar)
        
        self.download_btn = QPushButton(tr("Download Game"))
        self.download_btn.setFixedWidth(220)
        self.download_btn.setProperty("accent", True)
        self.download_btn.setIconSize(QSize(16, 16))
        self.download_btn.setAutoDefault(False)
        self.download_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.download_btn.clicked.connect(self._on_download_clicked)
        actions_layout.addWidget(self.download_btn)
        
        layout.addLayout(actions_layout)
    
    @property
    def rom_id(self):
        """Id of the game being shown, or None"""
        return self.current_rom.get("id") if self.current_rom else None

    def set_game(self, rom: dict):
        """Set the current game to display"""
        self.current_rom = rom
        
        name = rom.get("name", rom.get("fs_name", tr("Unknown")))
        self.title_label.setText(name)
        
        platform_name = rom.get("platform_display_name", rom.get("platform_slug", ""))
        self.platform_label.setText(platform_name)
        
        filename = rom.get("fs_name", "")
        size = format_size(int(rom.get("fs_size_bytes") or 0))
        self.file_label.setText(tr("File: {name} | Size: {size}", name=filename, size=size))
        
        self._refresh_state()

        self.cover_label.setText(tr("Loading…"))
        self._load_cover()
    
    @property
    def downloader(self) -> Downloader:
        """Downloads to the current destination (this computer or an SD card)"""
        return self.manager.downloader

    def set_client(self, client: RomMClient):
        """Use a new RomM connection (after settings change)"""
        self.client = client

    def on_destination_changed(self):
        self._refresh_state()

    def _set_status(self, text: str, icon: str = None, role: str = "text"):
        self.status_label.set_status(text, icon, role)

    def _set_button(self, text: str, icon: str, accent: bool):
        self.download_btn.setText(f" {text}")
        self.download_btn.setIcon(theme.icon(icon, "on_accent" if accent else "text"))
        if self.download_btn.property("accent") != accent:
            self.download_btn.setProperty("accent", accent)
            self.download_btn.style().unpolish(self.download_btn)
            self.download_btn.style().polish(self.download_btn)

    # Stages with a measurable size show a percentage; the rest a busy bar
    PERCENT_FORMATS = {"Downloading": N_("Downloading %p%"), "Unpacking": N_("Unpacking %p%")}

    def _show_progress(self, job):
        bar_format = self.PERCENT_FORMATS.get(job.stage)
        if bar_format and job.total:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(job.percent or 0)
            self.progress_bar.setFormat(tr(bar_format))
        else:
            self.progress_bar.setRange(0, 0)  # busy indicator
        self.progress_bar.show()

    def _refresh_state(self):
        """Update status, progress, and button for the game being shown"""
        rom = self.current_rom
        if rom is None:
            return
        rom_id = rom.get("id")
        job = self.manager.active_job_for_rom(rom_id)

        if job is not None and job.status == RUNNING:
            self._set_status(job_status_text(job, self.manager), "download", "accent")
            self._show_progress(job)
            self._set_button(tr("Cancel"), "x", False)
            self.download_btn.setEnabled(not job.cancel_event.is_set())
            return
        self.progress_bar.hide()
        if job is not None:  # waiting in the queue
            self._set_status(job_status_text(job, self.manager), "clock", "muted")
            self._set_button(tr("Remove from Queue"), "x", False)
            self.download_btn.setEnabled(True)
            return

        d = self.downloader
        downloaded = d.is_rom_downloaded(rom)
        if downloaded:
            self._set_button(tr("Update Artwork & Details"), "image", False)
            # A card without ES-DE folders gets no artwork
            self.download_btn.setEnabled(d.saves_extras)
        else:
            self._set_button(tr("Download Game"), "download", True)
            self.download_btn.setEnabled(True)
        self.download_btn.setToolTip(tr("Downloads to “{dest}”", dest=d.target_name)
                                     if d.is_card else "")

        last = self.manager.last_job_for_rom(rom_id)
        if last is not None and last.status == FAILED:
            self._set_status(tr("Error: {error}", error=last.message), "warning", "accent")
        elif last is not None and last.status == DONE:
            text = f"{last.message}." + (f" {last.warning}" if last.warning else "")
            if last.warning:
                self._set_status(text, "warning", "accent")
            else:
                self._set_status(text, "circle-check")
        elif downloaded:
            self._set_status(tr("On “{dest}”", dest=d.target_name) if d.is_card
                             else tr("Downloaded"), "circle-check")
        elif last is not None and last.status == CANCELLED:
            self._set_status(tr("Download cancelled"), "x", "muted")
        else:
            self._set_status(tr("Not on “{dest}”", dest=d.target_name) if d.is_card
                             else tr("Not downloaded"), None, "muted")

    def _on_job_changed(self, job):
        if (self.current_rom and job.rom_id == self.current_rom.get("id")
                and self.manager.is_current(job)):
            self._refresh_state()

    def _on_jobs_added(self, jobs: list):
        if self.current_rom and any(j.rom_id == self.current_rom.get("id") for j in jobs):
            self._refresh_state()

    def _load_cover(self):
        if not self.current_rom:
            return
        thread = CoverThread(self.client, self.current_rom)
        thread.loaded.connect(self._on_cover_loaded)
        threads.start(thread)

    def _on_cover_loaded(self, rom_id: int, data: bytes):
        if not self.current_rom or self.current_rom.get("id") != rom_id:
            return  # the user has moved on to another game
        image = QImage()
        image.loadFromData(data)
        if not image.isNull():
            ratio = self.devicePixelRatioF()
            pixmap = QPixmap.fromImage(image.scaled(
                round(COVER_W * ratio), round(COVER_H * ratio),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))
            pixmap.setDevicePixelRatio(ratio)
            self.cover_label.setPixmap(pixmap)
        else:
            self.cover_label.setText(tr("No Cover"))

    def _on_download_clicked(self):
        rom = self.current_rom
        if rom is None:
            return
        job = self.manager.active_job_for_rom(rom.get("id"))
        if job is not None:
            self.manager.cancel(job)
        elif self.downloader.is_rom_downloaded(rom):
            if self.downloader.saves_extras:
                self.manager.enqueue_roms([rom], artwork_only=True)
        else:
            self.manager.enqueue_roms([rom])
        self._refresh_state()
