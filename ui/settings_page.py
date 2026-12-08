"""
Settings, shown as a page inside the main window (no popups)
"""

from typing import List, Optional

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QFormLayout,
    QLineEdit, QPushButton, QLabel, QTabWidget, QWidget, QScrollArea, QFrame
)

from config.settings import AppSettings
from api.romm_client import RomMClient
from ui.paths_form import PathsForm
from ui.platform_folders import PlatformFoldersTable
from ui.widgets import NoticeBar, FIELD_MIN_WIDTH, wide_form, wide_line_edit, section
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
            self.finished_test.emit(ok, "Connected" if ok else "Couldn't connect to the server")
        except Exception as e:
            self.finished_test.emit(False, str(e))


def connection_fields(form: QFormLayout):
    """Server URL and API key rows, plus a Test Connection button. Returns the widgets."""
    wide_form(form)
    url_input = wide_line_edit(QLineEdit())
    url_input.setPlaceholderText("https://romm.example.com")
    form.addRow("Server URL:", url_input)

    api_row = QHBoxLayout()
    api_key_input = QLineEdit()
    api_key_input.setMinimumWidth(FIELD_MIN_WIDTH)
    api_key_input.setPlaceholderText("rmm_…")
    api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
    api_row.addWidget(api_key_input, 1)
    show_btn = QPushButton("Show")
    show_btn.setCheckable(True)
    show_btn.toggled.connect(lambda c: (
        api_key_input.setEchoMode(QLineEdit.EchoMode.Normal if c else QLineEdit.EchoMode.Password),
        show_btn.setText("Hide" if c else "Show")))
    api_row.addWidget(show_btn)
    form.addRow("API Key:", api_row)

    test_row = QHBoxLayout()
    test_btn = QPushButton("Test Connection")
    test_row.addWidget(test_btn)
    status = QLabel("")
    status.setWordWrap(True)
    test_row.addWidget(status, 1)
    form.addRow("", test_row)
    return url_input, api_key_input, test_btn, status


class SettingsPage(QWidget):
    """All app settings. Emits `saved` after Save, `closed` after Cancel."""

    saved = pyqtSignal()
    closed = pyqtSignal()

    def __init__(self, settings: AppSettings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)

        header = QHBoxLayout()
        title = QLabel("Settings")
        title.setStyleSheet("font-size: 18px; font-weight: bold;")
        header.addWidget(title)
        header.addStretch()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.closed.emit)
        header.addWidget(cancel_btn)
        save_btn = QPushButton("Save")
        save_btn.setDefault(True)
        save_btn.clicked.connect(self._save)
        header.addWidget(save_btn)
        layout.addLayout(header)

        self.notice = NoticeBar()
        layout.addWidget(self.notice)

        tabs = QTabWidget()

        # Connection
        connection_tab = QWidget()
        connection_layout = QVBoxLayout(connection_tab)
        form = section(connection_layout, "RomM Server",
                       "Your RomM server's address and an API key from your RomM profile.")
        (self.url_input, self.api_key_input,
         self.test_btn, self.conn_status) = connection_fields(form)
        self.test_btn.clicked.connect(self._test_connection)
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

        layout.addWidget(tabs, 1)
        self.tabs = tabs

    def load(self, platforms: Optional[List[dict]] = None):
        """Fill the page from the saved settings, discarding unsaved edits"""
        self.notice.hide()
        self.conn_status.setText("")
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
        thread = ConnectionTestThread(url, api_key)
        thread.finished_test.connect(self._on_test_finished)
        threads.start(thread)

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

    def _save(self):
        url = self.url_input.text().strip()
        api_key = self.api_key_input.text().strip()
        if not url or not api_key:
            self.tabs.setCurrentIndex(0)
            self.notice.show_notice("Enter the server URL and API key.", "error")
            return
        error = self.paths_form.validate()
        if error:
            self.tabs.setCurrentIndex(1)
            self.notice.show_notice(error, "error")
            return

        self.settings.server_url = url
        self.settings.api_key = api_key
        self.paths_form.apply(self.settings)
        self.settings.platform_folders = self.platform_table.overrides()
        self.notice.hide()
        self.saved.emit()
