"""
First-run setup, shown inside the main window (no popups or wizards)
"""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFormLayout,
    QStackedWidget, QScrollArea, QFrame
)

from app_info import APP_NAME
from config.settings import AppSettings
from i18n import N_, tr
from ui.paths_form import PathsForm
from ui.platform_folders import PlatformFoldersTable
from ui.settings_page import ConnectionTestThread, connection_fields
from ui.widgets import NoticeBar
from ui import threads


class SetupView(QWidget):
    """Welcome → Connect → Folders → Platform folders. Emits `completed` when saved."""

    completed = pyqtSignal()

    # (title, subtitle), through tr(); {app} is the app's name
    STEPS = [
        (N_("Welcome to {app}"), N_("A few steps to get you set up.")),
        (N_("Connect to RomM"),
         N_("Enter your RomM server's address and an API key, then test the connection.")),
        (N_("Choose Folders"), N_("Where should games and BIOS files go? Anything detected "
                                  "is filled in; choose the rest yourself.")),
        (N_("Platform Directory Mapping"),
         N_("Check which local folder each RomM platform downloads into.")),
    ]

    def __init__(self, settings: AppSettings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self._connected = False
        self._paths_loaded = False
        self._platforms_loaded = False
        self._setup_ui()
        self._go(0)

    def _setup_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(40, 30, 40, 24)

        self.step_label = QLabel()
        self.step_label.setProperty("role", "caption")
        outer.addWidget(self.step_label)
        self.title = QLabel()
        self.title.setProperty("role", "page-title")
        outer.addWidget(self.title)
        self.subtitle = QLabel()
        self.subtitle.setWordWrap(True)
        outer.addWidget(self.subtitle)

        self.notice = NoticeBar()
        outer.addWidget(self.notice)

        self.stack = QStackedWidget()
        outer.addWidget(self.stack, 1)

        # 1. Welcome
        welcome = QLabel(tr(
            "{app} lets you:\n\n"
            "• Browse your RomM library\n"
            "• Download games into the right ES-DE folders\n"
            "• Download BIOS files for your emulators\n"
            "• Download artwork and game details for ES-DE\n", app=APP_NAME))
        welcome.setWordWrap(True)
        welcome.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.stack.addWidget(welcome)

        # 2. Connection
        connection = QWidget()
        form = QFormLayout(connection)
        (self.url_input, self.api_key_input,
         self.test_btn, self.conn_status) = connection_fields(form)
        self.test_btn.clicked.connect(self._test_connection)
        self.url_input.textChanged.connect(self._on_connection_edited)
        self.api_key_input.textChanged.connect(self._on_connection_edited)
        self.stack.addWidget(connection)

        # 3. Folders
        self.paths_form = PathsForm()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(self.paths_form)
        self.stack.addWidget(scroll)

        # 4. Platform folders
        self.platform_table = PlatformFoldersTable()
        self.paths_form.roms_folder_changed.connect(self.platform_table.set_roms_folder)
        self.platform_table.refresh_requested.connect(self._fetch_platforms)
        self.stack.addWidget(self.platform_table)

        buttons = QHBoxLayout()
        self.back_btn = QPushButton(tr("Back"))
        self.back_btn.clicked.connect(lambda: self._go(self.stack.currentIndex() - 1))
        buttons.addWidget(self.back_btn)
        buttons.addStretch()
        self.next_btn = QPushButton(tr("Continue"))
        self.next_btn.setDefault(True)
        self.next_btn.clicked.connect(self._next)
        buttons.addWidget(self.next_btn)
        outer.addLayout(buttons)

    # Navigation

    def _go(self, index: int):
        index = max(0, min(index, len(self.STEPS) - 1))
        self.stack.setCurrentIndex(index)
        title, subtitle = self.STEPS[index]
        self.step_label.setText(tr("STEP {n} OF {total}", n=index + 1, total=len(self.STEPS)))
        self.title.setText(tr(title, app=APP_NAME))
        self.subtitle.setText(tr(subtitle))
        self.notice.hide()
        self.back_btn.setVisible(index > 0)
        last = index == len(self.STEPS) - 1
        self.next_btn.setText(tr("Start Using {app}", app=APP_NAME) if last else tr("Continue"))

        if index == 2 and not self._paths_loaded:
            self._paths_loaded = True
            self.paths_form.load(self.settings)
            self.paths_form.auto_detect()
        if index == 3 and not self._platforms_loaded:
            self._platforms_loaded = True
            self._fetch_platforms()
        self._update_next()

    def _update_next(self):
        self.next_btn.setEnabled(self.stack.currentIndex() != 1 or self._connected)

    def _next(self):
        index = self.stack.currentIndex()
        if index == 2:
            error = self.paths_form.validate()
            if error:
                self.notice.show_notice(error, "error")
                return
        if index == len(self.STEPS) - 1:
            self._finish()
        else:
            self._go(index + 1)

    # Connection

    def _credentials(self):
        return self.url_input.text().strip(), self.api_key_input.text().strip()

    def _on_connection_edited(self):
        self._connected = False
        self._platforms_loaded = False  # a different server has different platforms
        self.conn_status.setText("")
        self._update_next()

    def _test_connection(self):
        url, api_key = self._credentials()
        if not url or not api_key:
            self.conn_status.setText(tr("Enter the server URL and API key"))
            return
        self.test_btn.setEnabled(False)
        self.conn_status.setText(tr("Testing…"))
        thread = ConnectionTestThread(url, api_key)
        thread.finished_test.connect(
            lambda ok, msg, tested=(url, api_key): self._on_test_finished(ok, msg, tested))
        threads.start(thread)

    def _on_test_finished(self, ok: bool, message: str, tested):
        self.test_btn.setEnabled(True)
        if tested != self._credentials():
            return  # edited while testing
        self._connected = ok
        self.conn_status.set_status(message, "circle-check" if ok else "warning",
                                    "text" if ok else "accent")
        self._update_next()

    def _fetch_platforms(self):
        url, api_key = self._credentials()
        self.platform_table.fetch(url, api_key, self.settings.platform_folders)

    def _finish(self):
        url, api_key = self._credentials()
        self.settings.server_url = url
        self.settings.api_key = api_key
        self.paths_form.apply(self.settings)
        self.settings.platform_folders = self.platform_table.overrides()
        self.settings.set_configured(True)
        self.completed.emit()
