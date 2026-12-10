"""
Main application window: sidebar (platforms and collections), top bar
(BIOS, Sync Saves, Downloads, search), and the page being shown.
"""

import sys
from pathlib import Path

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QListWidget, QListWidgetItem, QLabel, QPushButton, QToolButton,
    QLineEdit, QStackedWidget, QFrame, QButtonGroup, QSizePolicy,
)
from PyQt6.QtCore import Qt, QSize, QThread, pyqtSignal, QEvent, QRectF
from PyQt6.QtGui import QAction, QImage, QKeySequence, QPainter, QPainterPath, QPixmap, QShortcut

from app_info import APP_NAME
from config.settings import AppSettings
from platforms.names import short_platform_name
from api.romm_client import RomMClient, RomMError
from ui.settings_page import SettingsPage
from ui.game_browser import GameBrowser
from ui.sync_page import SyncPage
from ui.setup_view import SetupView
from ui.bios_page import BiosPage
from ui.widgets import NoticeBar
from ui.download_manager import DownloadManager, QUEUED, RUNNING
from ui.downloads_panel import DownloadsPanel
from ui.theme import theme, divider
from ui import macos
from utils.downloader import Downloader
from ui import threads


class FetchDataThread(QThread):
    """Thread for fetching data from RomM"""
    platforms_ready = pyqtSignal(list)
    collections_ready = pyqtSignal(list)
    error = pyqtSignal(str)
    
    def __init__(self, client: RomMClient):
        super().__init__()
        self.client = client
    
    def run(self):
        try:
            platforms = self.client.get_platforms()
            self.platforms_ready.emit(platforms)
            
            collections = self.client.get_collections()
            self.collections_ready.emit(collections)
        except RomMError as e:
            self.error.emit(str(e))


def _icon_path() -> Path:
    bundled = getattr(sys, "_MEIPASS", None)
    root = Path(bundled) if bundled else Path(__file__).resolve().parent.parent
    return root / "assets" / "icon.png"


class DragArea(QWidget):
    """
    An empty stretch of the sidebar or top bar. On macOS the window has no
    separate title bar, so these move the window when dragged, and zoom it
    when double-clicked, like a title bar.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

    def mousePressEvent(self, event):
        handle = self.window().windowHandle()
        if event.button() == Qt.MouseButton.LeftButton and handle is not None:
            handle.startSystemMove()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        window = self.window()
        window.showNormal() if window.isMaximized() else window.showMaximized()


class Logo(QLabel):
    """The app icon, clipped to its rounded square so it suits light and dark"""

    SIZE = 30

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(self.SIZE, self.SIZE)
        image = QImage(str(_icon_path()))
        if not image.isNull() and image.pixelColor(0, 0).alpha() == 0:
            # The built app's copy has transparent padding around the artwork
            # (see tools/make_icon.py); keep just the artwork
            pad = round(image.width() * 100 / 1024)
            image = image.copy(pad, pad, image.width() - 2 * pad, image.height() - 2 * pad)
        self._source = QPixmap.fromImage(image)

    def paintEvent(self, event):
        if self._source.isNull():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        # The artwork's rounded square fills about 94% of the image
        inset = self.SIZE * 0.03
        rect = QRectF(inset, inset, self.SIZE - 2 * inset, self.SIZE - 2 * inset)
        path = QPainterPath()
        path.addRoundedRect(rect, self.SIZE * 0.2, self.SIZE * 0.2)
        painter.setClipPath(path)
        painter.drawPixmap(self.rect(), self._source)


class NavButton(QPushButton):
    """A sidebar entry: icon, label, and a count on the right"""

    def __init__(self, text: str, icon: str = "", small: bool = False, parent=None):
        super().__init__(text, parent)
        self.setProperty("nav", True)
        self.setProperty("small", small)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if icon:
            self.setIcon(theme.icon(icon))
            self.setIconSize(QSize(18, 18))
        self._count = ""

    def set_count(self, count) -> None:
        self._count = "" if count is None else str(count)
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self._count:
            return
        painter = QPainter(self)
        font = theme.font(12)
        painter.setFont(font)
        painter.setPen(theme.qcolor("muted"))
        rect = self.rect().adjusted(0, 0, -14, 0)
        painter.drawText(rect, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self._count)


class SearchField(QFrame):
    """Search box with an icon and the keyboard shortcut shown on the right"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("SearchField")
        self.setFixedHeight(38)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 8, 0)
        layout.setSpacing(8)
        self.icon = QLabel()
        self.icon.setFixedSize(16, 16)
        layout.addWidget(self.icon)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Search library")
        self.edit.setClearButtonEnabled(False)
        self.edit.installEventFilter(self)
        layout.addWidget(self.edit, 1)
        shortcut = "⌘K" if macos.IS_MAC else "Ctrl K"
        self.kbd = QLabel(shortcut)
        self.kbd.setProperty("role", "kbd")
        layout.addWidget(self.kbd, 0, Qt.AlignmentFlag.AlignVCenter)
        theme.changed.connect(self._update_icon)
        self._update_icon()

    def _update_icon(self):
        self.icon.setPixmap(theme.icon("search", "muted").pixmap(
            QSize(16, 16), self.devicePixelRatioF()))

    def mousePressEvent(self, event):
        self.edit.setFocus()

    def eventFilter(self, obj, event):
        if obj is self.edit and event.type() in (QEvent.Type.FocusIn, QEvent.Type.FocusOut):
            focused = event.type() == QEvent.Type.FocusIn
            self.setProperty("focused", focused)
            self.style().unpolish(self)
            self.style().polish(self)
            self.kbd.setVisible(not focused)
        return False


class MainWindow(QMainWindow):
    """Main application window"""

    PLATFORMS, COLLECTIONS = "platforms", "collections"
    
    def __init__(self, settings: AppSettings):
        super().__init__()
        self.settings = settings
        self.downloads = None  # set up once the app is configured
        self._quitting = False
        
        self.platforms = []
        self.collections = []
        self._load_generation = 0  # ignore results from superseded loads
        self._library_mode = self.PLATFORMS
        self._selection = None  # ("platform" | "collection" | "all", id) shown in the browser
        self._top_spacers = []  # space kept clear of the macOS window buttons
        
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(760, 520)
        self.resize(1240, 820)
        macos.extend_into_title_bar(self)
        # The sidebar keeps clear of the window buttons itself (see _update_safe_area)
        self.setAttribute(Qt.WidgetAttribute.WA_ContentsMarginsRespectsSafeArea, False)
        self._setup_menubar()

        if settings.is_configured():
            self._build_app()
        else:
            # First run: setup fills the window, then the library replaces it
            self.setMinimumSize(880, 640)
            self.setup_view = SetupView(settings)
            self.setup_view.completed.connect(self._on_setup_completed)
            container = QWidget()
            column = QVBoxLayout(container)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(0)
            spacer = DragArea()
            self._top_spacers.append(spacer)
            column.addWidget(spacer)
            column.addWidget(self.setup_view, 1)
            self.setCentralWidget(container)
        self._update_safe_area()

    def showEvent(self, event):
        super().showEvent(event)
        handle = self.windowHandle()
        if handle is not None and not getattr(self, "_watching_safe_area", False):
            self._watching_safe_area = True
            handle.safeAreaMarginsChanged.connect(lambda _m: self._update_safe_area())
            macos.hide_title_text(self)
        self._update_safe_area()

    def _update_safe_area(self):
        """Keep content clear of the macOS window buttons"""
        handle = self.windowHandle()
        top = handle.safeAreaMargins().top() if handle is not None else 0
        if macos.IS_MAC and handle is None:
            top = 28  # not shown yet; the usual title bar height
        for spacer in self._top_spacers:
            spacer.setFixedHeight(top)

    def _on_setup_completed(self):
        self.setup_view = None  # setCentralWidget below deletes the setup view
        self._top_spacers = []
        self.setMinimumSize(760, 520)
        self._build_app()
        self._update_safe_area()

    def _build_app(self):
        """The library: sidebar, pages, top bar and downloads"""
        self.client = RomMClient(self.settings.server_url, self.settings.api_key)
        self.downloads = DownloadManager(Downloader(self.client, self.settings))
        self._setup_ui()
        self._setup_downloads()
        self._setup_app_menus()
        self._load_data()
    
    def _setup_menubar(self):
        """Setup menu bar"""
        menubar = self.menuBar()
        
        # File menu
        file_menu = menubar.addMenu("File")
        
        quit_action = QAction("Quit", self)
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        quit_action.setMenuRole(QAction.MenuRole.QuitRole)
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

    def _setup_app_menus(self):
        """Menu items and shortcuts for the library"""
        settings_action = QAction("Settings…", self)
        settings_action.setShortcut(QKeySequence.StandardKey.Preferences)
        settings_action.setMenuRole(QAction.MenuRole.PreferencesRole)
        settings_action.triggered.connect(self._show_settings)
        self.menuBar().actions()[0].menu().insertAction(
            self.menuBar().actions()[0].menu().actions()[0], settings_action)

        view_menu = self.menuBar().addMenu("View")
        all_action = QAction("All Games", self)
        all_action.triggered.connect(self._show_all_games)
        view_menu.addAction(all_action)
        refresh_action = QAction("Refresh Library", self)
        refresh_action.setShortcut(QKeySequence.StandardKey.Refresh)
        refresh_action.triggered.connect(self._load_data)
        view_menu.addAction(refresh_action)
        view_menu.addSeparator()
        downloads_action = QAction("Show Downloads", self)
        downloads_action.setShortcut(QKeySequence("Ctrl+Shift+D"))
        downloads_action.triggered.connect(self.downloads_btn.toggle)
        view_menu.addAction(downloads_action)

        find = QShortcut(QKeySequence("Ctrl+K"), self)
        find.activated.connect(self._focus_search)
        find_std = QShortcut(QKeySequence.StandardKey.Find, self)
        find_std.activated.connect(self._focus_search)
    
    def _setup_ui(self):
        """Setup main UI layout"""
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._build_sidebar())
        splitter.addWidget(self._build_content())
        splitter.setSizes([250, 990])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        self.setCentralWidget(splitter)

    def _build_sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        sidebar.setMinimumWidth(210)
        sidebar.setMaximumWidth(340)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(0, 0, 0, 16)
        layout.setSpacing(0)

        spacer = DragArea()
        self._top_spacers.append(spacer)
        layout.addWidget(spacer)

        # Logo
        logo_row = DragArea()
        logo_layout = QHBoxLayout(logo_row)
        logo_layout.setContentsMargins(20, 14, 16, 18)
        logo_layout.setSpacing(10)
        logo_layout.addWidget(Logo())
        name = QLabel(APP_NAME)
        name.setProperty("role", "logo")
        name.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        logo_layout.addWidget(name)
        logo_layout.addStretch()
        layout.addWidget(logo_row)

        inner = QVBoxLayout()
        inner.setContentsMargins(16, 0, 16, 0)
        inner.setSpacing(4)
        inner.addWidget(divider())
        inner.addSpacing(12)

        # Platforms / Collections: which list the library shows
        self.platforms_btn = NavButton("Platforms", "gamepad")
        self.collections_btn = NavButton("Collections", "bookmark")
        group = QButtonGroup(self)
        group.setExclusive(True)
        for button, mode in ((self.platforms_btn, self.PLATFORMS),
                             (self.collections_btn, self.COLLECTIONS)):
            button.setCheckable(True)
            group.addButton(button)
            button.clicked.connect(lambda _=False, m=mode: self._set_library_mode(m))
            inner.addWidget(button)
        self.platforms_btn.setChecked(True)

        inner.addSpacing(12)
        inner.addWidget(divider())
        inner.addSpacing(16)

        self.library_label = QLabel("LIBRARY")
        self.library_label.setProperty("role", "caption")
        self.library_label.setContentsMargins(4, 0, 0, 6)
        inner.addWidget(self.library_label)
        layout.addLayout(inner)

        self.library_list = QListWidget()
        self.library_list.setObjectName("LibraryList")
        self.library_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.library_list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.library_list.itemClicked.connect(self._on_library_item_clicked)
        list_row = QHBoxLayout()
        list_row.setContentsMargins(16, 0, 4, 0)
        list_row.addWidget(self.library_list)
        layout.addLayout(list_row, 1)

        bottom = QVBoxLayout()
        bottom.setContentsMargins(16, 8, 16, 0)
        bottom.setSpacing(8)
        bottom.addWidget(divider())
        self.settings_btn = NavButton("Settings", "settings", small=True)
        self.settings_btn.setCheckable(True)
        self.settings_btn.clicked.connect(self._toggle_settings)
        bottom.addWidget(self.settings_btn)
        layout.addLayout(bottom)
        return sidebar

    def _build_content(self) -> QWidget:
        content = QWidget()
        column = QVBoxLayout(content)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)

        # Top bar
        top_bar = DragArea()
        top_bar.setObjectName("TopBar")
        top_bar.setFixedHeight(64)
        bar = QHBoxLayout(top_bar)
        bar.setContentsMargins(24, 0, 24, 0)
        bar.setSpacing(6)
        self.bios_btn = self._top_button("BIOS", "cpu", "Download BIOS files from RomM")
        self.bios_btn.clicked.connect(self._show_bios_page)
        self.sync_btn = self._top_button("Sync Saves", "sync", "Compare and sync save files with RomM")
        self.sync_btn.clicked.connect(self._show_sync_page)
        self.downloads_btn = self._top_button("Downloads", "download", "Show the download queue")
        self.downloads_btn.toggled.connect(self._set_downloads_visible)
        for button in (self.bios_btn, self.sync_btn, self.downloads_btn):
            bar.addWidget(button)
        bar.addStretch()
        self.search = SearchField()
        self.search.setMinimumWidth(240)
        self.search.setMaximumWidth(380)
        self.search.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.search.edit.returnPressed.connect(self._on_search)
        bar.addWidget(self.search, 1)
        column.addWidget(top_bar)

        # Window-wide messages (e.g. quitting with downloads running)
        self.notice = NoticeBar()
        notice_row = QHBoxLayout()
        notice_row.setContentsMargins(24, 12, 24, 0)
        notice_row.addWidget(self.notice)
        column.addLayout(notice_row)

        # The page being shown, with the downloads panel below it
        self.pages = QStackedWidget()
        self.game_browser = GameBrowser(self.client, self.settings, self.downloads)
        self.pages.addWidget(self.game_browser)
        self.bios_page = BiosPage(self.client, self.settings, self.downloads)
        self.pages.addWidget(self.bios_page)
        self.sync_page = SyncPage(self.client, self.settings)
        self.pages.addWidget(self.sync_page)
        self.settings_page = SettingsPage(self.settings)
        self.settings_page.saved.connect(self._on_settings_saved)
        self.settings_page.closed.connect(self._close_settings)
        self.pages.addWidget(self.settings_page)
        self._page_before_settings = self.game_browser
        self.pages.currentChanged.connect(lambda _i: self._update_nav())

        self.vertical = QSplitter(Qt.Orientation.Vertical)
        self.vertical.setChildrenCollapsible(False)
        self.vertical.addWidget(self.pages)
        column.addWidget(self.vertical, 1)
        return content

    def _top_button(self, text: str, icon: str, tip: str) -> QToolButton:
        button = QToolButton()
        button.setText(f" {text}")  # a little space after the icon
        button.setToolTip(tip)
        button.setIcon(theme.icon(icon))
        button.setIconSize(QSize(18, 18))
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        button.setProperty("topnav", True)
        button.setCheckable(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        return button

    def _setup_downloads(self):
        """Downloads panel below the page; opens itself when several jobs are queued"""
        self.downloads_panel = DownloadsPanel(self.downloads)
        self.downloads_panel.close_requested.connect(lambda: self.downloads_btn.setChecked(False))
        self.vertical.addWidget(self.downloads_panel)
        self.vertical.setStretchFactor(0, 1)
        self.vertical.setStretchFactor(1, 0)
        self.downloads_panel.hide()

        self.downloads.jobs_added.connect(self._on_jobs_added)
        self.downloads.job_changed.connect(lambda job: self._update_downloads_title())
        self.downloads.jobs_removed.connect(lambda ids: self._update_downloads_title())

    def _set_downloads_visible(self, visible: bool):
        self.downloads_panel.setVisible(visible)
        if visible:
            total = self.vertical.height()
            self.vertical.setSizes([max(total - 260, 200), 260])

    def _on_jobs_added(self, jobs: list):
        if len(jobs) > 1:
            self.downloads_btn.setChecked(True)
        self._update_downloads_title()

    def _update_downloads_title(self):
        c = self.downloads.counts()
        left = c[QUEUED] + c[RUNNING]
        self.downloads_btn.setText(f" Downloads ({left})" if left else " Downloads")

    def _focus_search(self):
        self.search.edit.setFocus()
        self.search.edit.selectAll()

    # Library list

    def _set_library_mode(self, mode: str):
        self._library_mode = mode
        self.platforms_btn.setChecked(mode == self.PLATFORMS)
        self.collections_btn.setChecked(mode == self.COLLECTIONS)
        self._fill_library_list()

    def _fill_library_list(self):
        self.library_list.clear()
        if self._library_mode == self.PLATFORMS:
            entries = [("all", None, "All Games", None)]
            for platform in self.platforms:
                name = short_platform_name(
                    platform.get("name") or platform.get("slug") or "Unknown", platform.get("slug"))
                entries.append(("platform", platform.get("id"), name, platform))
        else:
            entries = [("collection", c.get("id"), c.get("name", "Unknown"), c)
                       for c in self.collections]
        for kind, key, name, data in entries:
            item = QListWidgetItem(name)
            item.setData(Qt.ItemDataRole.UserRole, (kind, key, data))
            if kind == "platform":
                count = data.get("rom_count", 0)
                full = data.get("name") or name
                item.setToolTip(f"{full}: {count} game{'s' if count != 1 else ''}")
            self.library_list.addItem(item)
            if self._selection == (kind, key) and self.pages.currentWidget() is self.game_browser:
                item.setSelected(True)
                self.library_list.setCurrentItem(item)

    def _on_library_item_clicked(self, item: QListWidgetItem):
        kind, key, data = item.data(Qt.ItemDataRole.UserRole)
        self._selection = (kind, key)
        self.pages.setCurrentWidget(self.game_browser)
        if kind == "all":
            self.game_browser.load_all_games()
        elif kind == "platform":
            self.game_browser.load_platform(data)
        else:
            self.game_browser.load_collection(data)

    def _update_nav(self):
        page = self.pages.currentWidget()
        self.bios_btn.setChecked(page is self.bios_page)
        self.sync_btn.setChecked(page is self.sync_page)
        self.settings_btn.setChecked(page is self.settings_page)
        if page is not self.game_browser:
            self.library_list.clearSelection()
    
    def _load_data(self):
        """Load platforms and collections from RomM"""
        self._load_generation += 1
        generation = self._load_generation
        current = lambda: generation == self._load_generation

        thread = FetchDataThread(self.client)
        thread.platforms_ready.connect(lambda p: current() and self._on_platforms_loaded(p))
        thread.collections_ready.connect(lambda c: current() and self._on_collections_loaded(c))
        thread.error.connect(lambda e: current() and self._on_load_error(e))
        threads.start(thread)
    
    def _on_platforms_loaded(self, platforms: list):
        self.platforms = platforms
        self.sync_page.set_platforms(platforms)
        self.platforms_btn.set_count(len(platforms))
        if self._library_mode == self.PLATFORMS:
            self._fill_library_list()
    
    def _on_collections_loaded(self, collections: list):
        self.collections = collections
        self.collections_btn.set_count(len(collections))
        if self._library_mode == self.COLLECTIONS:
            self._fill_library_list()
    
    def _on_load_error(self, error: str):
        self.notice.show_notice(f"Couldn't load your library: {error}", "error",
                                actions=[("Try Again", self._load_data)])
    
    def _show_all_games(self):
        self._set_library_mode(self.PLATFORMS)
        self._selection = ("all", None)
        self.pages.setCurrentWidget(self.game_browser)
        self._fill_library_list()
        self.game_browser.load_all_games()
    
    def _on_search(self):
        query = self.search.edit.text().strip()
        if query:
            self._selection = None
            self.library_list.clearSelection()
            self.pages.setCurrentWidget(self.game_browser)
            self.game_browser.search_games(query)

    def _toggle_settings(self):
        if self.pages.currentWidget() is self.settings_page:
            self._close_settings()
        else:
            self._show_settings()
    
    def _show_settings(self):
        if self.pages.currentWidget() is not self.settings_page:
            self._page_before_settings = self.pages.currentWidget()
            self.settings_page.load(self.platforms)
        self._show_page(self.settings_page)

    def _close_settings(self):
        self.pages.setCurrentWidget(self._page_before_settings)
        if self._page_before_settings is self.game_browser:
            self._fill_library_list()  # show the selection again
        self._update_nav()

    def _on_settings_saved(self):
        self.client = RomMClient(self.settings.server_url, self.settings.api_key)
        self.game_browser.set_client(self.client)
        self.downloads.set_downloader(Downloader(self.client, self.settings))
        self.bios_page.set_client(self.client)
        self.sync_page.set_client(self.client)
        self._close_settings()
        if self.pages.currentWidget() is self.bios_page:
            self.bios_page.reload()
        self._load_data()
        self.notice.show_notice("Settings saved.", "success", dismiss=None, timeout_ms=4000)

    def _show_page(self, page):
        self.pages.setCurrentWidget(page)
        self._update_nav()

    def _show_bios_page(self):
        self._show_page(self.bios_page)

    def _quit_anyway(self):
        self._quitting = True
        self.close()  # closeEvent cancels downloads and waits for them

    def _show_sync_page(self):
        self._show_page(self.sync_page)
    
    def closeEvent(self, event):
        """Clean up when window closes"""
        if self.downloads is None:  # still in first-run setup
            threads.wait_all(5000)
            event.accept()
            return
        if self.downloads.has_active() and not self._quitting:
            # Ask in the window rather than with a popup
            c = self.downloads.counts()
            self.notice.show_notice(
                f"{c[QUEUED] + c[RUNNING]} downloads haven't finished. If you quit now, the "
                "current one is cancelled and nothing half-finished is left behind.",
                "warning", actions=[("Quit Anyway", self._quit_anyway)],
                dismiss="Keep Downloading")
            self.raise_()
            self.activateWindow()
            event.ignore()
            return
        self.game_browser.cleanup()
        self.downloads.shutdown(5000)
        threads.wait_all(5000)
        event.accept()
