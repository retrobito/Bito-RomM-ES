"""
Game detail panel widget
"""

import threading

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QProgressBar
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QPixmap, QImage

from api.romm_client import RomMClient, RomMError
from config.settings import AppSettings
from utils.downloader import Downloader
from ui import threads


class DownloadThread(QThread):
    """Downloads a ROM (unless it's already there), then its artwork and details"""
    progress = pyqtSignal(int, int)
    stage = pyqtSignal(str)  # e.g. "Downloading", "Unpacking", "Saving screenshots"
    done = pyqtSignal(int, bool, str, str)  # rom id, success, message, warning

    def __init__(self, downloader: Downloader, rom: dict, download_rom: bool = True):
        super().__init__()
        self.downloader = downloader
        self.rom = rom
        self.download_rom = download_rom
        self.cancel_event = threading.Event()

    def run(self):
        rom_id = self.rom.get("id")
        try:
            entry = None
            if self.download_rom:
                result = self.downloader.download_rom(
                    self.rom,
                    progress_callback=lambda d, t: self.progress.emit(d, t),
                    cancel=self.cancel_event,
                    stage_callback=self.stage.emit,
                )
                if not result.success:
                    self.done.emit(rom_id, False, result.error or "Download failed", "")
                    return
                entry = result.path

            extras = self.downloader.download_extras(
                self.rom, entry, cancel=self.cancel_event, stage_callback=self.stage.emit)
            if extras.cancelled and not self.download_rom:
                self.done.emit(rom_id, False, "Cancelled", "")
                return
            warnings = list(extras.warnings)
            if not extras.success and not extras.cancelled:
                warnings.insert(0, extras.error or "Artwork and details weren't saved")
            saved = ", ".join(extras.saved) if extras.saved else "nothing new"
            self.done.emit(rom_id, True, f"Saved {saved}", " ".join(warnings))

        except Exception as e:
            self.done.emit(rom_id, False, str(e), "")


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
    downloaded = pyqtSignal(int)  # rom id
    
    def __init__(self, client: RomMClient, settings: AppSettings):
        super().__init__()
        self.client = client
        self.settings = settings
        self.downloader = Downloader(client, settings)
        self.current_rom = None
        self._download_thread = None  # one download at a time, for now
        self._download_stage = "Downloading"
        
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

    def _downloading(self) -> bool:
        return self._download_thread is not None and self._download_thread.isRunning()

    def _downloading_current(self) -> bool:
        return (self._downloading() and self.current_rom is not None and
                self._download_thread.rom.get("id") == self.current_rom.get("id"))

    def _set_status(self, text: str, color: str):
        self.status_label.setText(text)
        self.status_label.setStyleSheet(f"color: {color};")

    def _refresh_state(self):
        """Update status and button for the game being shown"""
        rom = self.current_rom
        if rom is None:
            return
        self.progress_bar.setVisible(self._downloading_current())
        if self._downloading_current():
            self._set_status(
                self.STAGE_TEXT.get(self._download_stage, (f"{self._download_stage}…",))[0],
                "#2196f3")
            self.download_btn.setText("Cancel Download")
            self.download_btn.setEnabled(True)
        elif self.downloader.is_rom_downloaded(rom):
            self._set_status("✓ Downloaded", "#4caf50")
            self.download_btn.setText("Update Artwork & Details")
            self.download_btn.setEnabled(True)
        elif self._downloading():
            self._set_status("Not Downloaded", "#f90")
            self.download_btn.setText("Another Download Running")
            self.download_btn.setEnabled(False)
        else:
            self._set_status("Not Downloaded", "#f90")
            self.download_btn.setText("Download Game")
            self.download_btn.setEnabled(True)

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
        if self._downloading_current():
            self.cancel_download()
            self.download_btn.setEnabled(False)
            self.download_btn.setText("Cancelling…")
            return
        if not self.current_rom or self._downloading():
            return

        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("Downloading %p%")
        self.progress_bar.setTextVisible(True)
        already_there = self.downloader.is_rom_downloaded(self.current_rom)
        thread = DownloadThread(self.downloader, self.current_rom,
                                download_rom=not already_there)
        thread.progress.connect(self._on_download_progress)
        thread.stage.connect(self._on_download_stage)
        thread.done.connect(self._on_download_finished)
        self._download_thread = thread
        self._download_stage = "Downloading"
        threads.start(thread)
        self._refresh_state()

    def cancel_download(self):
        if self._downloading():
            self._download_thread.cancel_event.set()

    # Stages with a measurable size show a percentage; the rest show a busy bar
    STAGE_TEXT = {
        "Downloading": ("Downloading…", "Downloading %p%"),
        "Unpacking": ("Unpacking…", "Unpacking %p%"),
        "Finishing": ("Writing to disk…", None),
        "Saving cover art": ("Saving cover art…", None),
    }

    def _on_download_stage(self, stage: str):
        self._download_stage = stage
        if not self._downloading_current():
            return
        status, bar_format = self.STAGE_TEXT.get(stage, (f"{stage}…", None))
        self._set_status(status, "#2196f3")
        if bar_format:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.progress_bar.setFormat(bar_format)
        else:
            self.progress_bar.setRange(0, 0)  # busy indicator

    def _on_download_progress(self, downloaded: int, total: int):
        if not self._downloading_current():
            return
        if total > 0:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(int(downloaded * 100 / total))
        else:
            self.progress_bar.setRange(0, 0)  # size unknown: busy indicator

    def _on_download_finished(self, rom_id: int, success: bool, message: str, warning: str):
        self._download_thread = None
        if success:
            self.downloaded.emit(rom_id)
        self._refresh_state()
        if not self.current_rom or self.current_rom.get("id") != rom_id:
            return
        if not success:
            self._set_status(f"Error: {message}", "#f44336")
        elif warning:
            self._set_status(f"✓ Downloaded. {message}. {warning}", "#f90")
        else:
            self._set_status(f"✓ Downloaded. {message}.", "#4caf50")
