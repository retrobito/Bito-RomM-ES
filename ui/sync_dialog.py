"""
Save synchronization dialog
"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QComboBox,
    QProgressBar, QMessageBox, QDialogButtonBox
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal

from api.romm_client import RomMClient
from config.settings import AppSettings
from sync.save_manager import SaveManager, SyncDirection


class ScanSavesThread(QThread):
    """Thread for scanning saves"""
    finished = pyqtSignal(list)
    error = pyqtSignal(str)
    
    def __init__(self, save_manager: SaveManager, platform: str):
        super().__init__()
        self.save_manager = save_manager
        self.platform = platform
    
    def run(self):
        try:
            saves = self.save_manager.compare_saves(self.platform)
            self.finished.emit(saves)
        except Exception as e:
            self.error.emit(str(e))


class SyncThread(QThread):
    """Thread for syncing saves"""
    progress = pyqtSignal(int, int, str)  # current, total, name
    finished = pyqtSignal(int, int, int)  # uploaded, downloaded, failed
    
    def __init__(self, save_manager: SaveManager, platform: str):
        super().__init__()
        self.save_manager = save_manager
        self.platform = platform
    
    def run(self):
        result = self.save_manager.sync_all(
            self.platform,
            progress_callback=lambda c, t, n: self.progress.emit(c, t, n)
        )
        self.finished.emit(*result)


class SyncDialog(QDialog):
    """Dialog for syncing saves"""
    
    def __init__(self, client: RomMClient, settings: AppSettings, 
                 platforms: list, parent=None):
        super().__init__(parent)
        self.client = client
        self.settings = settings
        self.platforms = platforms
        self.save_manager = SaveManager(client, settings)
        
        self.setWindowTitle("Sync Saves")
        self.setMinimumSize(600, 400)
        
        self._setup_ui()
    
    def _setup_ui(self):
        layout = QVBoxLayout(self)
        
        # Platform selector
        platform_layout = QHBoxLayout()
        platform_layout.addWidget(QLabel("Platform:"))
        
        self.platform_combo = QComboBox()
        for platform in self.platforms:
            name = platform.get("name", platform.get("slug", ""))
            slug = platform.get("slug", "")
            self.platform_combo.addItem(name, slug)
        self.platform_combo.currentIndexChanged.connect(self._on_platform_changed)
        platform_layout.addWidget(self.platform_combo)
        
        scan_btn = QPushButton("🔍 Scan")
        scan_btn.clicked.connect(self._scan_saves)
        platform_layout.addWidget(scan_btn)
        
        platform_layout.addStretch()
        layout.addLayout(platform_layout)
        
        # Status
        self.status_label = QLabel("Select a platform and click Scan")
        layout.addWidget(self.status_label)
        
        # Saves table
        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels([
            "Save Name", "Local Modified", "Remote Modified", "Status", "Action"
        ])
        self.table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        layout.addWidget(self.table)
        
        # Progress
        self.progress_bar = QProgressBar()
        self.progress_bar.hide()
        layout.addWidget(self.progress_bar)
        
        # Summary
        self.summary_label = QLabel("")
        layout.addWidget(self.summary_label)
        
        # Buttons
        button_layout = QHBoxLayout()
        
        self.sync_btn = QPushButton("☁️ Sync All")
        self.sync_btn.clicked.connect(self._sync_all)
        self.sync_btn.setEnabled(False)
        button_layout.addWidget(self.sync_btn)
        
        button_layout.addStretch()
        
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        button_layout.addWidget(close_btn)
        
        layout.addLayout(button_layout)
    
    def _on_platform_changed(self, index: int):
        self.table.setRowCount(0)
        self.sync_btn.setEnabled(False)
        self.summary_label.setText("")
    
    def _scan_saves(self):
        platform = self.platform_combo.currentData()
        if not platform:
            return
        
        self.status_label.setText("Scanning...")
        self.table.setRowCount(0)
        
        self.scan_thread = ScanSavesThread(self.save_manager, platform)
        self.scan_thread.finished.connect(self._on_scan_complete)
        self.scan_thread.error.connect(self._on_scan_error)
        self.scan_thread.start()
    
    def _on_scan_complete(self, saves: list):
        self.table.setRowCount(len(saves))
        
        upload_count = 0
        download_count = 0
        
        for i, save in enumerate(saves):
            # Name
            self.table.setItem(i, 0, QTableWidgetItem(save.name))
            
            # Local modified
            local_str = save.local_modified.strftime("%Y-%m-%d %H:%M") if save.local_modified else "—"
            self.table.setItem(i, 1, QTableWidgetItem(local_str))
            
            # Remote modified
            remote_str = save.remote_modified.strftime("%Y-%m-%d %H:%M") if save.remote_modified else "—"
            self.table.setItem(i, 2, QTableWidgetItem(remote_str))
            
            # Status
            direction = save.sync_direction
            if direction == SyncDirection.UPLOAD:
                status = "⬆️ Upload"
                upload_count += 1
            elif direction == SyncDirection.DOWNLOAD:
                status = "⬇️ Download"
                download_count += 1
            elif direction == SyncDirection.CONFLICT:
                status = "⚠️ Conflict"
            else:
                status = "✅ Synced"
            self.table.setItem(i, 3, QTableWidgetItem(status))
            
            # Action (placeholder)
            self.table.setItem(i, 4, QTableWidgetItem("—"))
        
        self.status_label.setText(f"Found {len(saves)} save files")
        self.summary_label.setText(
            f"📊 {upload_count} to upload, {download_count} to download"
        )
        self.sync_btn.setEnabled(upload_count > 0 or download_count > 0)
    
    def _on_scan_error(self, error: str):
        self.status_label.setText(f"Error: {error}")
        QMessageBox.warning(self, "Error", error)
    
    def _sync_all(self):
        platform = self.platform_combo.currentData()
        if not platform:
            return
        
        self.sync_btn.setEnabled(False)
        self.progress_bar.setValue(0)
        self.progress_bar.show()
        
        self.sync_thread = SyncThread(self.save_manager, platform)
        self.sync_thread.progress.connect(self._on_sync_progress)
        self.sync_thread.finished.connect(self._on_sync_complete)
        self.sync_thread.start()
    
    def _on_sync_progress(self, current: int, total: int, name: str):
        if total > 0:
            self.progress_bar.setValue(int((current / total) * 100))
        self.status_label.setText(f"Syncing: {name}")
    
    def _on_sync_complete(self, uploaded: int, downloaded: int, failed: int):
        self.progress_bar.hide()
        self.status_label.setText("Sync complete!")
        
        message = f"Uploaded: {uploaded}\nDownloaded: {downloaded}"
        if failed > 0:
            message += f"\nFailed: {failed}"
        
        QMessageBox.information(self, "Sync Complete", message)
        
        # Rescan to update table
        self._scan_saves()
