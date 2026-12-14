"""
Settings, shown as a page inside the main window (no popups)
"""

from typing import List, Optional

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QFormLayout,
    QLineEdit, QPushButton, QLabel, QTabWidget, QWidget, QScrollArea, QFrame
)

from config.cards import local_name
from config.settings import AppSettings
from app_info import APP_NAME
from i18n import AUTO, LANGUAGE_NAMES, tr
from api.romm_client import RomMClient
from ui.paths_form import PathsForm
from ui.platform_folders import PlatformFoldersTable
from ui.widgets import (
    NoticeBar, SegmentedControl, StatusText, FIELD_MIN_WIDTH, align_labels, wide_form,
    wide_line_edit, section, page_header,
)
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
            self.finished_test.emit(ok, tr("Connected") if ok else tr("Couldn't connect to the server"))
        except Exception as e:
            self.finished_test.emit(False, str(e))


def connection_fields(form: QFormLayout):
    """Server URL and API key rows, plus a Test Connection button. Returns the widgets."""
    wide_form(form)
    url_input = wide_line_edit(QLineEdit())
    url_input.setPlaceholderText("https://romm.example.com")
    form.addRow(tr("Server URL:"), url_input)

    api_row = QHBoxLayout()
    api_key_input = QLineEdit()
    api_key_input.setMinimumWidth(FIELD_MIN_WIDTH)
    api_key_input.setPlaceholderText("rmm_…")
    api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
    api_row.addWidget(api_key_input, 1)
    show_btn = QPushButton(tr("Show"))
    show_btn.setCheckable(True)
    show_btn.toggled.connect(lambda c: (
        api_key_input.setEchoMode(QLineEdit.EchoMode.Normal if c else QLineEdit.EchoMode.Password),
        show_btn.setText(tr("Hide") if c else tr("Show"))))
    api_row.addWidget(show_btn)
    form.addRow(tr("API Key:"), api_row)

    test_row = QHBoxLayout()
    test_row.setSpacing(12)  # the same gap as between the form's labels and fields
    test_btn = QPushButton(tr("Test Connection"))
    test_row.addWidget(test_btn)
    status = StatusText()
    test_row.addWidget(status, 1, Qt.AlignmentFlag.AlignVCenter)  # centred on the button
    form.addRow("", test_row)
    return url_input, api_key_input, test_btn, status


class SettingsPage(QWidget):
    """
    All app settings. Emits `saved` after Save, `closed` after Cancel.
    A new language is saved, but only used after a restart (see main.py).
    """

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

        header = page_header(layout, tr("Settings"))
        cancel_btn = QPushButton(tr("Cancel"))
        cancel_btn.clicked.connect(self.closed.emit)
        header.addWidget(cancel_btn)
        save_btn = QPushButton(tr("Save"))
        save_btn.setDefault(True)
        save_btn.clicked.connect(self._save)
        header.addWidget(save_btn)

        self.notice = NoticeBar()
        layout.addWidget(self.notice)

        tabs = QTabWidget()

        # Connection
        connection_tab = QWidget()
        connection_layout = QVBoxLayout(connection_tab)
        form = section(connection_layout, tr("RomM Server"),
                       tr("Your RomM server's address and an API key from your RomM profile."))
        (self.url_input, self.api_key_input,
         self.test_btn, self.conn_status) = connection_fields(form)
        self.test_btn.clicked.connect(self._test_connection)
        connection_layout.addStretch()
        tabs.addTab(connection_tab, tr("Connection"))

        # Folders
        self.paths_form = PathsForm()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(self.paths_form)
        tabs.addTab(scroll, tr("Folders"))

        # Platform folders
        self.platform_table = PlatformFoldersTable(note=tr(
            "These folders are for {local}. Each SD card has its own: choose Manage SD "
            "Cards & Drives under Download To in the sidebar, then Platform Folders… "
            "next to the card.", local=local_name()))
        self.paths_form.roms_folder_changed.connect(self.platform_table.set_roms_folder)
        self.platform_table.refresh_requested.connect(self._refresh_platforms)
        tabs.addTab(self.platform_table, tr("Platform Directory Mapping"))

        # Appearance
        appearance_tab = QWidget()
        appearance_layout = QVBoxLayout(appearance_tab)
        form = section(appearance_layout, tr("Appearance"),
                       tr("Auto follows your system's light or dark setting."))
        self.theme_choice = SegmentedControl(
            [("auto", tr("Auto")), ("dark", tr("Dark")), ("light", tr("Light"))])
        self.theme_choice.changed.connect(theme.set_mode)  # preview right away
        form.addRow(tr("Theme:"), self.theme_choice)
        theme_form = form

        form = section(appearance_layout, tr("Language"),
                       tr("Auto uses your system's language if it's English or Spanish, "
                          "otherwise English."))
        self.language_choice = SegmentedControl(
            [(AUTO, tr("Auto"))] + list(LANGUAGE_NAMES.items()))
        form.addRow(tr("Language:"), self.language_choice)
        restart_note = StatusText()
        restart_note.set_status(
            tr("Changing the language requires restarting {app}. "
               "Choose the language you want, then click Save.", app=APP_NAME), "info")
        form.addRow("", restart_note)
        align_labels([theme_form, form])
        appearance_layout.addStretch()
        tabs.addTab(appearance_tab, tr("Appearance"))

        layout.addWidget(tabs, 1)
        self.tabs = tabs

    def load(self, platforms: Optional[List[dict]] = None):
        """Fill the page from the saved settings, discarding unsaved edits"""
        self.notice.hide()
        self.conn_status.setText("")
        self.url_input.setText(self.settings.server_url)
        self.api_key_input.setText(self.settings.api_key)
        self.theme_choice.set_value(self.settings.theme)
        self.language_choice.set_value(self.settings.language)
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
            self.conn_status.setText(tr("Enter the server URL and API key"))
            return
        self.test_btn.setEnabled(False)
        self.conn_status.setText(tr("Testing…"))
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
                tr("Enter the server URL and API key in the Connection tab to load the platforms."))
            return
        self.platform_table.fetch(url, api_key, self.settings.platform_folders)

    def _save(self):
        url = self.url_input.text().strip()
        api_key = self.api_key_input.text().strip()
        if not url or not api_key:
            self.tabs.setCurrentIndex(0)
            self.notice.show_notice(tr("Enter the server URL and API key."), "error")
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
        self.settings.language = self.language_choice.value() or AUTO
        theme.set_mode(self.settings.theme)
        self.notice.hide()
        self.saved.emit()
