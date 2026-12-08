"""
First-run setup wizard
"""

from PyQt6.QtWidgets import (
    QWizard, QWizardPage, QVBoxLayout, QHBoxLayout, QLabel, 
    QLineEdit, QPushButton, QFileDialog, QFormLayout,
    QGroupBox, QTableWidget, QTableWidgetItem, QHeaderView,
    QWidget, QScrollArea, QFrame, QSizePolicy
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont

from pathlib import Path

from app_info import APP_NAME
from config.settings import AppSettings
from api.romm_client import RomMClient, RomMError
from ui.paths_form import PathsForm
from ui.platform_folders import PlatformFoldersTable
from ui import threads


class ConnectionTestThread(QThread):
    result = pyqtSignal(bool, str)
    
    def __init__(self, url: str, api_key: str):
        super().__init__()
        self.url = url
        self.api_key = api_key
    
    def run(self):
        try:
            client = RomMClient(self.url, self.api_key)
            if client.test_connection():
                self.result.emit(True, "Connection successful!")
            else:
                self.result.emit(False, "Could not connect to server")
        except Exception as e:
            self.result.emit(False, str(e))


class WelcomePage(QWizardPage):
    def __init__(self):
        super().__init__()
        self.setTitle(f"Welcome to {APP_NAME}")
        self.setSubTitle("This wizard will help you configure the app.")
        
        layout = QVBoxLayout()
        info = QLabel(
            f"{APP_NAME} lets you:\n\n"
            "• Browse your RomM library\n"
            "• Download ROMs to the correct folders\n"
            "• Download BIOS files for your emulators\n"
            "• Automatically download cover art for ES-DE\n"
            "• Sync save files between RomM and your Mac\n\n"
            "Click Next to begin setup."
        )
        info.setWordWrap(True)
        layout.addWidget(info)
        layout.addStretch()
        self.setLayout(layout)


class ConnectionPage(QWizardPage):
    def __init__(self, settings: AppSettings):
        super().__init__()
        self.settings = settings
        self.connection_valid = False
        
        self.setTitle("Connect to RomM")
        self.setSubTitle("Enter your RomM server details.")
        
        layout = QVBoxLayout()
        layout.setSpacing(15)
        
        layout.addWidget(QLabel("Server URL:"))
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("https://romm.example.com")
        self.url_input.setFixedHeight(36)
        self.url_input.textChanged.connect(self._on_input_changed)
        layout.addWidget(self.url_input)
        
        layout.addWidget(QLabel("API Key:"))
        api_row = QHBoxLayout()
        self.api_key_input = QLineEdit()
        self.api_key_input.setPlaceholderText("rmm_...")
        self.api_key_input.setFixedHeight(36)
        self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_input.textChanged.connect(self._on_input_changed)
        api_row.addWidget(self.api_key_input)
        
        self.show_key_btn = QPushButton("Show")
        self.show_key_btn.setFixedHeight(36)
        self.show_key_btn.setFixedWidth(70)
        self.show_key_btn.setCheckable(True)
        self.show_key_btn.toggled.connect(self._toggle_key_visibility)
        api_row.addWidget(self.show_key_btn)
        layout.addLayout(api_row)
        
        layout.addSpacing(10)
        
        test_row = QHBoxLayout()
        self.test_btn = QPushButton("Test Connection")
        self.test_btn.setFixedHeight(36)
        self.test_btn.clicked.connect(self._test_connection)
        test_row.addWidget(self.test_btn)
        self.status_label = QLabel("")
        test_row.addWidget(self.status_label)
        test_row.addStretch()
        layout.addLayout(test_row)
        
        layout.addStretch()
        self.setLayout(layout)
        
        self.registerField("server_url*", self.url_input)
        self.registerField("api_key*", self.api_key_input)
    
    def _toggle_key_visibility(self, checked):
        if checked:
            self.api_key_input.setEchoMode(QLineEdit.EchoMode.Normal)
            self.show_key_btn.setText("Hide")
        else:
            self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
            self.show_key_btn.setText("Show")
    
    def _on_input_changed(self):
        self.connection_valid = False
        self.status_label.setText("")
        self.completeChanged.emit()
    
    def _test_connection(self):
        url = self.url_input.text().strip()
        api_key = self.api_key_input.text().strip()
        if not url or not api_key:
            self.status_label.setText("Enter both URL and API key")
            return
        self.test_btn.setEnabled(False)
        self.status_label.setText("Testing...")
        self.test_thread = ConnectionTestThread(url, api_key)
        self.test_thread.result.connect(self._on_test_complete)
        threads.start(self.test_thread)
    
    def _on_test_complete(self, success, message):
        self.test_btn.setEnabled(True)
        self.connection_valid = success
        self.status_label.setText(("✓ " if success else "✗ ") + message)
        self.completeChanged.emit()
    
    def isComplete(self):
        return (
            bool(self.url_input.text().strip()) and 
            bool(self.api_key_input.text().strip()) and
            self.connection_valid
        )


class PathsPage(QWizardPage):
    def __init__(self, settings: AppSettings):
        super().__init__()
        self.settings = settings
        self._initialized = False

        self.setTitle("Choose Folders")
        self.setSubTitle("Where should games and BIOS files go? Anything detected "
                         "is filled in; choose the rest yourself.")

        self.form = PathsForm()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(self.form)

        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: #d04040;")

        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(scroll)
        layout.addWidget(self.error_label)
        self.setLayout(layout)

    def initializePage(self):
        if self._initialized:
            return  # keep what the user typed when they come back to this page
        self._initialized = True
        self.form.load(self.settings)
        self.form.auto_detect()

    def validatePage(self):
        error = self.form.validate()
        self.error_label.setText(error or "")
        return error is None


class PlatformFoldersPage(QWizardPage):
    def __init__(self, settings: AppSettings):
        super().__init__()
        self.settings = settings
        self._loaded = False

        self.setTitle("Platform Folders")
        self.setSubTitle("Check which folder each RomM platform downloads into.")

        self.table = PlatformFoldersTable()
        self.table.refresh_requested.connect(self._fetch)
        layout = QVBoxLayout()
        layout.addWidget(self.table)
        self.setLayout(layout)

    def initializePage(self):
        if not self._loaded:
            self._loaded = True
            self._fetch()

    def _fetch(self):
        self.table.fetch(self.field("server_url"), self.field("api_key"),
                         self.settings.platform_folders)


class SetupWizard(QWizard):
    def __init__(self, settings: AppSettings):
        super().__init__()
        self.settings = settings

        self.setWindowTitle(f"{APP_NAME} Setup")
        self.setMinimumSize(760, 720)
        self.setWizardStyle(QWizard.WizardStyle.ModernStyle)

        self.addPage(WelcomePage())
        self.addPage(ConnectionPage(settings))
        self.paths_page = PathsPage(settings)
        self.addPage(self.paths_page)
        self.folders_page = PlatformFoldersPage(settings)
        self.addPage(self.folders_page)

    def accept(self):
        self.settings.server_url = self.field("server_url").strip()
        self.settings.api_key = self.field("api_key").strip()
        self.paths_page.form.apply(self.settings)
        self.settings.platform_folders = self.folders_page.table.overrides()
        self.settings.set_configured(True)
        super().accept()
