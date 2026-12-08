"""
Settings dialog
"""

from typing import List, Optional

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox,
    QLineEdit, QPushButton, QLabel, QTabWidget, QWidget, QScrollArea,
    QFrame, QDialogButtonBox
)

from config.settings import AppSettings
from api.romm_client import RomMClient
from ui.paths_form import PathsForm
from ui.platform_folders import PlatformFoldersTable
from ui import threads


class ConnectionTestThread(QThread):
    finished_test = pyqtSignal(bool, str)

    def __init__(self, url: str, api_key: str):
        super().__init__()
        self.url = url
        self.api_key = api_key

    def run(self):
        try:
            ok = RomMClient(self.url, self.api_key).test_connection()
            self.finished_test.emit(ok, "Connected" if ok else "Couldn't connect")
        except Exception as e:
            self.finished_test.emit(False, str(e))


class SettingsDialog(QDialog):
    """Settings dialog for configuring all app settings"""

    def __init__(self, settings: AppSettings, parent=None,
                 platforms: Optional[List[dict]] = None):
        super().__init__(parent)
        self.settings = settings
        self._test_thread = None

        self.setWindowTitle("Settings")
        self.setMinimumSize(760, 620)

        self._setup_ui()
        self._load_settings(platforms)

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        tabs = QTabWidget()

        # Connection
        connection_tab = QWidget()
        connection_layout = QVBoxLayout(connection_tab)
        group = QGroupBox("RomM Server")
        form = QFormLayout(group)

        self.url_input = QLineEdit()
        form.addRow("Server URL:", self.url_input)

        api_row = QHBoxLayout()
        self.api_key_input = QLineEdit()
        self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        api_row.addWidget(self.api_key_input)
        show_btn = QPushButton("Show")
        show_btn.setCheckable(True)
        show_btn.toggled.connect(
            lambda c: self.api_key_input.setEchoMode(
                QLineEdit.EchoMode.Normal if c else QLineEdit.EchoMode.Password
            )
        )
        api_row.addWidget(show_btn)
        form.addRow("API Key:", api_row)

        test_row = QHBoxLayout()
        self.test_btn = QPushButton("Test Connection")
        self.test_btn.clicked.connect(self._test_connection)
        test_row.addWidget(self.test_btn)
        self.conn_status = QLabel("")
        test_row.addWidget(self.conn_status, 1)
        form.addRow("", test_row)

        connection_layout.addWidget(group)
        connection_layout.addStretch()
        tabs.addTab(connection_tab, "Connection")

        # Folders
        self.paths_form = PathsForm()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(self.paths_form)
        tabs.addTab(scroll, "Folders")

        # Platform folders
        self.platform_table = PlatformFoldersTable()
        self.platform_table.refresh_requested.connect(self._refresh_platforms)
        tabs.addTab(self.platform_table, "Platform Folders")

        layout.addWidget(tabs)

        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: #d04040;")
        layout.addWidget(self.error_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save_and_close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.tabs = tabs

    def _load_settings(self, platforms: Optional[List[dict]]):
        self.url_input.setText(self.settings.server_url)
        self.api_key_input.setText(self.settings.api_key)
        self.paths_form.load(self.settings)
        if platforms:
            self.platform_table.set_platforms(platforms, self.settings.platform_folders)
        else:
            self._refresh_platforms()

    def _test_connection(self):
        url = self.url_input.text().strip()
        api_key = self.api_key_input.text().strip()
        if not url or not api_key:
            self.conn_status.setText("Enter the server URL and API key")
            return
        self.test_btn.setEnabled(False)
        self.conn_status.setText("Testing…")
        self._test_thread = ConnectionTestThread(url, api_key)
        self._test_thread.finished_test.connect(self._on_test_finished)
        threads.start(self._test_thread)

    def _on_test_finished(self, ok: bool, message: str):
        self.test_btn.setEnabled(True)
        self.conn_status.setText(("✓ " if ok else "✗ ") + message)

    def _refresh_platforms(self):
        url = self.url_input.text().strip()
        api_key = self.api_key_input.text().strip()
        if not url or not api_key:
            self.platform_table.status_label.setText("Enter the server URL and API key first")
            return
        self.platform_table.fetch(url, api_key, self.settings.platform_folders)

    def _save_and_close(self):
        error = self.paths_form.validate()
        if error:
            self.error_label.setText(error)
            self.tabs.setCurrentIndex(1)
            return

        self.settings.server_url = self.url_input.text().strip()
        self.settings.api_key = self.api_key_input.text().strip()
        self.paths_form.apply(self.settings)
        self.settings.platform_folders = self.platform_table.overrides()
        self.accept()

    def done(self, result):
        for thread in (self._test_thread, self.platform_table._thread):
            if thread is not None and thread.isRunning():
                thread.wait(5000)
        super().done(result)
