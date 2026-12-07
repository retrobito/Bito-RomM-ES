"""
Game detail panel widget
"""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QProgressBar
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QPixmap, QImage

from api.romm_client import RomMClient, RomMError
from config.settings import AppSettings
from utils.downloader import Downloader


class DownloadThread(QThread):
    """Thread for downloading ROM"""
    progress = pyqtSignal(int, int)
    finished = pyqtSignal(bool, str)
    
    def __init__(self, downloader: Downloader, rom: dict, download_cover: bool = True):
        super().__init__()
        self.downloader = downloader
        self.rom = rom
        self.download_cover = download_cover
    
    def run(self):
        try:
            result = self.downloader.download_rom(
                self.rom,
                progress_callback=lambda d, t: self.progress.emit(d, t)
            )
            
            if not result.success:
                self.finished.emit(False, result.error or "Download failed")
                return
            
            if self.download_cover:
                self.downloader.download_cover(self.rom)
            
            self.finished.emit(True, f"Downloaded to {result.path}")
            
        except Exception as e:
            self.finished.emit(False, str(e))


class CoverThread(QThread):
    """Thread for fetching cover"""
    finished = pyqtSignal(bytes)
    
    def __init__(self, client: RomMClient, rom: dict):
        super().__init__()
        self.client = client
        self.rom = rom
    
    def run(self):
        data = self.client.get_rom_cover(self.rom)
        if data:
            self.finished.emit(data)


class GameDetailWidget(QFrame):
    """Game detail panel"""
    
    close_requested = pyqtSignal()
    
    def __init__(self, client: RomMClient, settings: AppSettings):
        super().__init__()
        self.client = client
        self.settings = settings
        self.downloader = Downloader(client, settings)
        self.current_rom = None
        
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
        self.download_btn.clicked.connect(self._download_game)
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
        
        if self.downloader.is_rom_downloaded(rom):
            self.status_label.setText("✓ Downloaded")
            self.status_label.setStyleSheet("color: #4caf50;")
            self.download_btn.setText("Already Downloaded")
            self.download_btn.setEnabled(False)
        else:
            self.status_label.setText("Not Downloaded")
            self.status_label.setStyleSheet("color: #f90;")
            self.download_btn.setText("Download Game")
            self.download_btn.setEnabled(True)
        
        self.cover_label.setText("Loading...")
        self._load_cover()
    
    def _load_cover(self):
        if not self.current_rom:
            return
        
        self.cover_thread = CoverThread(self.client, self.current_rom)
        self.cover_thread.finished.connect(self._on_cover_loaded)
        self.cover_thread.start()
    
    def _on_cover_loaded(self, data: bytes):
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
    
    def _download_game(self):
        if not self.current_rom:
            return
        
        self.download_btn.setEnabled(False)
        self.download_btn.setText("Downloading...")
        self.progress_bar.setValue(0)
        self.progress_bar.show()
        
        self.download_thread = DownloadThread(
            self.downloader, 
            self.current_rom,
            download_cover=True
        )
        self.download_thread.progress.connect(self._on_download_progress)
        self.download_thread.finished.connect(self._on_download_finished)
        self.download_thread.start()
    
    def _on_download_progress(self, downloaded: int, total: int):
        if total > 0:
            percent = int((downloaded / total) * 100)
            self.progress_bar.setValue(percent)
    
    def _on_download_finished(self, success: bool, message: str):
        self.progress_bar.hide()
        
        if success:
            self.status_label.setText("✓ Downloaded")
            self.status_label.setStyleSheet("color: #4caf50;")
            self.download_btn.setText("Downloaded")
            self.download_btn.setEnabled(False)
            
            # Notify parent to update card
            parent = self.parent()
            while parent:
                if hasattr(parent, 'mark_downloaded'):
                    parent.mark_downloaded(self.current_rom.get("id"))
                    break
                parent = parent.parent()
        else:
            self.download_btn.setText("Download Game")
            self.download_btn.setEnabled(True)
            self.status_label.setText(f"Error: {message}")
            self.status_label.setStyleSheet("color: #f44336;")
