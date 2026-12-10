"""
Settings, shown as a page inside the main window (no popups)
"""

from typing import List, Optional

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QFormLayout,
    QLineEdit, QPushButton, QLabel, QTabWidget, QWidget, QScrollArea, QFrame
)

from config.settings import AppSettings
from api.romm_client import RomMClient
from ui.paths_form import PathsForm
from ui.platform_folders import PlatformFoldersTable
from ui.widgets import NoticeBar, SegmentedControl, StatusText, FIELD_MIN_WIDTH, wide_form, wide_line_edit, section, page_header
from ui import threads
from ui.theme import theme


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
    test_row.setSpacing(12)  # the same gap as between the form's labels and fields
    test_btn = QPushButton("Test Connection")
    test_row.addWidget(test_btn)
    status = StatusText()
    test_row.addWidget(status, 1, Qt.AlignmentFlag.AlignVCenter)  # centred on the button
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
        layout.setContentsMargins(32, 20, 32, 20)
        layout.setSpacing(12)

        header = page_header(layout, "Settings")
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.closed.emit)
        header.addWidget(cancel_btn)
        save_btn = QPushButton("Save")
        save_btn.setDefault(True)
        save_btn.clicked.connect(self._save)
        header.addWidget(save_btn)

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
        self.paths_form.roms_folder_changed.connect(self.platform_table.set_roms_folder)
        self.platform_table.refresh_requested.connect(self._refresh_platforms)
        tabs.addTab(self.platform_table, "Platform Directory Mapping")

        # Appearance
        appearance_tab = QWidget()
        appearance_layout = QVBoxLayout(appearance_tab)
        form = section(appearance_layout, "Appearance",
                       "Auto follows your system's light or dark setting.")
        self.theme_choice = SegmentedControl([("auto", "Auto"), ("dark", "Dark"), ("light", "Light")])
        self.theme_choice.changed.connect(theme.set_mode)  # preview right away
        form.addRow("Theme:", self.theme_choice)
        appearance_layout.addStretch()
        tabs.addTab(appearance_tab, "Appearance")

        layout.addWidget(tabs, 1)
        self.tabs = tabs

    def load(self, platforms: Optional[List[dict]] = None):
        """Fill the page from the saved settings, discarding unsaved edits"""
        self.notice.hide()
        self.conn_status.setText("")
        self.url_input.setText(self.settings.server_url)
        self.api_key_input.setText(self.settings.api_key)
        self.theme_choice.set_value(self.settings.theme)
        self.paths_form.load(self.settings)
        self.platform_table.set_roms_folder(self.settings.roms_folder, rescan=True)
        if platforms:
            self.platform_table.set_platforms(platforms, self.settings.platform_folders)
        else:
            self._refresh_platforms()

    def hideEvent(self, event):
        # Leaving without saving (Cancel or the sidebar) undoes a previewed theme
        theme.set_mode(self.settings.theme)
        super().hideEvent(event)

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
        self.conn_status.set_status(message, "circle-check" if ok else "warning",
                                    "text" if ok else "accent")

    def _refresh_platforms(self):
        url = self.url_input.text().strip()
        api_key = self.api_key_input.text().strip()
        if not url or not api_key:
            self.platform_table.show_problem(
                "Enter the server URL and API key in the Connection tab to load the platforms.")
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
        self.settings.theme = self.theme_choice.value() or "auto"
        theme.set_mode(self.settings.theme)
        self.notice.hide()
        self.saved.emit()
