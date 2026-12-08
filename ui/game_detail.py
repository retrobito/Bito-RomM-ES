"""
Game detail panel widget
"""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QProgressBar
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QPixmap, QImage

from api.romm_client import RomMClient
from config.settings import AppSettings
from utils.downloader import Downloader
from ui import threads
from ui.download_manager import CANCELLED, DONE, FAILED, RUNNING, DownloadManager
from ui.downloads_panel import job_status_text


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
        self.downloader = Downloader(client, settings)
        self.current_rom = None
        manager.job_changed.connect(self._on_job_changed)
        manager.jobs_added.connect(self._on_jobs_added)
        
        self.setFrameStyle(QFrame.Shape.Box)
        self.setStyleSheet("""
            GameDetailWidget {
                background: #252525;
                border-top: 1px solid #3d3d3d;
            }
        """)
        self.setFixedHeight(200)
        
        self._setup_ui()
    
    def _setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 15, 20, 15)
        
        self.cover_label = QLabel()
        self.cover_label.setFixedSize(120, 160)
        self.cover_label.setStyleSheet("background: #1d1d1d; border-radius: 4px;")
        self.cover_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.cover_label)
        
        info_layout = QVBoxLayout()
        info_layout.setSpacing(5)
        
        self.title_label = QLabel("Game Title")
        self.title_label.setStyleSheet("font-size: 18px; font-weight: bold; color: white;")
        self.title_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        info_layout.addWidget(self.title_label)
        
        self.platform_label = QLabel("Platform")
        self.platform_label.setStyleSheet("color: #888;")
        self.platform_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        info_layout.addWidget(self.platform_label)
        
        self.file_label = QLabel("File: filename.rom | Size: 0 MB")
        self.file_label.setStyleSheet("color: #666;")
        self.file_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        info_layout.addWidget(self.file_label)
        
        self.status_label = QLabel("Not Downloaded")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet("color: #f90;")
        self.status_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        info_layout.addWidget(self.status_label)
        
        info_layout.addStretch()
        layout.addLayout(info_layout, 1)
        
        actions_layout = QVBoxLayout()
        actions_layout.setSpacing(10)
        
        close_btn = QPushButton("✕")
        close_btn.setFixedSize(30, 30)
        close_btn.clicked.connect(self.close_requested.emit)
        actions_layout.addWidget(close_btn, alignment=Qt.AlignmentFlag.AlignRight)
        
        actions_layout.addStretch()
        
        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedWidth(200)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.hide()
        actions_layout.addWidget(self.progress_bar)
        
        self.download_btn = QPushButton("Download Game")
        self.download_btn.setFixedWidth(200)
        self.download_btn.setStyleSheet("""
            QPushButton {
                background: #0066cc;
                color: white;
                border: none;
                padding: 10px;
                border-radius: 5px;
                font-weight: bold;
            }
            QPushButton:hover {
                background: #0077ee;
            }
            QPushButton:disabled {
                background: #444;
            }
        """)
        self.download_btn.clicked.connect(self._on_download_clicked)
        actions_layout.addWidget(self.download_btn)
        
        layout.addLayout(actions_layout)
    
    def _format_size(self, size_bytes: int) -> str:
        """Format bytes to human readable size"""
        if size_bytes < 1024:
            return f"{size_bytes} B"
        elif size_bytes < 1024 * 1024:
            return f"{size_bytes / 1024:.1f} KB"
        elif size_bytes < 1024 * 1024 * 1024:
            return f"{size_bytes / (1024 * 1024):.1f} MB"
        else:
            return f"{size_bytes / (1024 * 1024 * 1024):.2f} GB"
    
    def set_game(self, rom: dict):
        """Set the current game to display"""
        self.current_rom = rom
        
        name = rom.get("name", rom.get("fs_name", "Unknown"))
        self.title_label.setText(name)
        
        platform_name = rom.get("platform_display_name", rom.get("platform_slug", ""))
        self.platform_label.setText(platform_name)
        
        filename = rom.get("fs_name", "unknown")
        size = rom.get("fs_size_bytes", 0)
        size_str = self._format_size(size)
        self.file_label.setText(f"File: {filename} | Size: {size_str}")
        
        self._refresh_state()

        self.cover_label.setText("Loading...")
        self._load_cover()
    
    def set_client(self, client: RomMClient):
        """Use a new RomM connection (after settings change)"""
        self.client = client
        self.downloader = Downloader(client, self.settings)

    def _set_status(self, text: str, color: str):
        self.status_label.setText(text)
        self.status_label.setStyleSheet(f"color: {color};")

    # Stages with a measurable size show a percentage; the rest a busy bar
    PERCENT_FORMATS = {"Downloading": "Downloading %p%", "Unpacking": "Unpacking %p%"}

    def _show_progress(self, job):
        bar_format = self.PERCENT_FORMATS.get(job.stage)
        if bar_format and job.total:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(job.percent or 0)
            self.progress_bar.setFormat(bar_format)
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
            self._set_status(job_status_text(job, self.manager), "#2196f3")
            self._show_progress(job)
            self.download_btn.setText("Cancel")
            self.download_btn.setEnabled(not job.cancel_event.is_set())
            return
        self.progress_bar.hide()
        if job is not None:  # waiting in the queue
            self._set_status(job_status_text(job, self.manager), "#2196f3")
            self.download_btn.setText("Remove from Queue")
            self.download_btn.setEnabled(True)
            return

        downloaded = self.downloader.is_rom_downloaded(rom)
        self.download_btn.setText("Update Artwork & Details" if downloaded else "Download Game")
        self.download_btn.setEnabled(True)

        last = self.manager.last_job_for_rom(rom_id)
        if last is not None and last.status == FAILED:
            self._set_status(f"Error: {last.message}", "#f44336")
        elif last is not None and last.status == DONE:
            text = f"✓ {last.message}." + (f" {last.warning}" if last.warning else "")
            self._set_status(text, "#f90" if last.warning else "#4caf50")
        elif downloaded:
            self._set_status("✓ Downloaded", "#4caf50")
        elif last is not None and last.status == CANCELLED:
            self._set_status("Download cancelled", "#888")
        else:
            self._set_status("Not Downloaded", "#f90")

    def _on_job_changed(self, job):
        if self.current_rom and job.rom_id == self.current_rom.get("id"):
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
            pixmap = QPixmap.fromImage(image)
            scaled = pixmap.scaled(
                120, 160,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )
            self.cover_label.setPixmap(scaled)
        else:
            self.cover_label.setText("No Cover")

    def _on_download_clicked(self):
        rom = self.current_rom
        if rom is None:
            return
        job = self.manager.active_job_for_rom(rom.get("id"))
        if job is not None:
            self.manager.cancel(job)
        elif self.downloader.is_rom_downloaded(rom):
            self.manager.enqueue_roms([rom], artwork_only=True)
        else:
            self.manager.enqueue_roms([rom])
        self._refresh_state()
