"""
Main application window
"""

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QListWidget, QListWidgetItem, QLabel, QPushButton,
    QToolBar, QStatusBar, QLineEdit, QDockWidget, QStackedWidget
)
from PyQt6.QtCore import Qt, QSize, QThread, pyqtSignal
from PyQt6.QtGui import QAction, QKeySequence

from app_info import APP_NAME
from config.settings import AppSettings
from api.romm_client import RomMClient, RomMError
from ui.settings_page import SettingsPage
from ui.game_browser import GameBrowser
from ui.sync_page import SyncPage
from ui.setup_view import SetupView
from ui.bios_page import BiosPage
from ui.widgets import NoticeBar
from ui.download_manager import DownloadManager, QUEUED, RUNNING
from ui.downloads_panel import DownloadsPanel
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


class MainWindow(QMainWindow):
    """Main application window"""
    
    def __init__(self, settings: AppSettings):
        super().__init__()
        self.settings = settings
        self.downloads = None  # set up once the app is configured
        self._quitting = False
        
        self.platforms = []
        self.collections = []
        self._load_generation = 0  # ignore results from superseded loads
        
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(500, 400)
        self.resize(1200, 800)
        self._setup_menubar()

        if settings.is_configured():
            self._build_app()
        else:
            # First run: setup fills the window, then the library replaces it
            self.setMinimumSize(880, 640)
            self.setup_view = SetupView(settings)
            self.setup_view.completed.connect(self._on_setup_completed)
            self.setCentralWidget(self.setup_view)

    def _on_setup_completed(self):
        self.setup_view = None  # setCentralWidget below deletes the setup view
        self.setMinimumSize(500, 400)
        self._build_app()

    def _build_app(self):
        """The library: sidebar, pages, toolbar and downloads"""
        self.client = RomMClient(self.settings.server_url, self.settings.api_key)
        self.downloads = DownloadManager(Downloader(self.client, self.settings))
        self._setup_ui()
        self._setup_downloads()
        self._setup_toolbar()
        self._setup_statusbar()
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
    
    def _setup_ui(self):
        """Setup main UI layout"""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        outer = QVBoxLayout(central_widget)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        # Window-wide messages (e.g. quitting with downloads running)
        self.notice = NoticeBar()
        outer.addWidget(self.notice)
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        outer.addLayout(layout, 1)
        
        splitter = QSplitter(Qt.Orientation.Horizontal)
        
        sidebar = QWidget()
        sidebar.setMinimumWidth(150)
        sidebar.setMaximumWidth(300)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(10, 10, 10, 10)
        
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search games...")
        self.search_input.returnPressed.connect(self._on_search)
        sidebar_layout.addWidget(self.search_input)
        
        all_games_btn = QPushButton("All Games")
        all_games_btn.setStyleSheet("text-align: left; padding: 8px;")
        all_games_btn.clicked.connect(lambda: self._show_all_games())
        sidebar_layout.addWidget(all_games_btn)

        bios_btn = QPushButton("BIOS Files")
        bios_btn.setStyleSheet("text-align: left; padding: 8px;")
        bios_btn.clicked.connect(self._show_bios_page)
        sidebar_layout.addWidget(bios_btn)
        
        platforms_label = QLabel("PLATFORMS")
        platforms_label.setStyleSheet("color: gray; font-weight: bold; margin-top: 10px;")
        sidebar_layout.addWidget(platforms_label)
        
        self.platforms_list = QListWidget()
        self.platforms_list.itemClicked.connect(self._on_platform_selected)
        sidebar_layout.addWidget(self.platforms_list)
        
        collections_label = QLabel("COLLECTIONS")
        collections_label.setStyleSheet("color: gray; font-weight: bold; margin-top: 10px;")
        sidebar_layout.addWidget(collections_label)
        
        self.collections_list = QListWidget()
        self.collections_list.itemClicked.connect(self._on_collection_selected)
        sidebar_layout.addWidget(self.collections_list)
        
        splitter.addWidget(sidebar)
        
        # Main area: the game list, or the BIOS page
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
        splitter.addWidget(self.pages)
        
        splitter.setSizes([200, 800])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        
        layout.addWidget(splitter)
    
    def _setup_downloads(self):
        """Downloads panel along the bottom; opens itself when several jobs are queued"""
        self.downloads_dock = QDockWidget("Downloads", self)
        self.downloads_dock.setObjectName("downloads")
        self.downloads_dock.setWidget(DownloadsPanel(self.downloads))
        self.downloads_dock.setAllowedAreas(Qt.DockWidgetArea.BottomDockWidgetArea)
        self.downloads_dock.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.downloads_dock)
        self.downloads_dock.hide()

        self.downloads.jobs_added.connect(self._on_jobs_added)
        self.downloads.job_changed.connect(lambda job: self._update_downloads_title())
        self.downloads.jobs_removed.connect(lambda ids: self._update_downloads_title())

    def _on_jobs_added(self, jobs: list):
        if len(jobs) > 1:
            self.downloads_dock.show()
        self._update_downloads_title()

    def _update_downloads_title(self):
        c = self.downloads.counts()
        left = c[QUEUED] + c[RUNNING]
        self.downloads_action.setText(f"Downloads ({left})" if left else "Downloads")

    def _setup_toolbar(self):
        """Setup toolbar"""
        toolbar = QToolBar()
        toolbar.setMovable(False)
        toolbar.setIconSize(QSize(24, 24))
        self.addToolBar(toolbar)
        
        refresh_action = QAction("Refresh", self)
        refresh_action.triggered.connect(self._load_data)
        toolbar.addAction(refresh_action)
        
        toolbar.addSeparator()
        
        bios_action = QAction("BIOS", self)
        bios_action.setToolTip("Download BIOS files from RomM")
        bios_action.triggered.connect(self._show_bios_page)
        toolbar.addAction(bios_action)

        sync_action = QAction("Sync Saves", self)
        sync_action.triggered.connect(self._show_sync_page)
        toolbar.addAction(sync_action)

        toolbar.addSeparator()
        self.downloads_action = self.downloads_dock.toggleViewAction()
        self.downloads_action.setText("Downloads")
        toolbar.addAction(self.downloads_action)
        
        spacer_widget = QWidget()
        spacer_widget.setSizePolicy(
            spacer_widget.sizePolicy().Policy.Expanding,
            spacer_widget.sizePolicy().Policy.Preferred
        )
        toolbar.addWidget(spacer_widget)
        
        settings_action = QAction("Settings", self)
        settings_action.triggered.connect(self._show_settings)
        toolbar.addAction(settings_action)
    
    def _setup_statusbar(self):
        """Setup status bar"""
        self.statusbar = QStatusBar()
        self.setStatusBar(self.statusbar)
        self.statusbar.showMessage("Ready")
    
    def _load_data(self):
        """Load platforms and collections from RomM"""
        self.statusbar.showMessage("Loading...")
        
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
        self.platforms_list.clear()
        
        for platform in platforms:
            name = platform.get("name", platform.get("slug", "Unknown"))
            rom_count = platform.get("rom_count", 0)
            item = QListWidgetItem(f"{name} ({rom_count})")
            item.setData(Qt.ItemDataRole.UserRole, platform)
            self.platforms_list.addItem(item)
        
        self.statusbar.showMessage(f"Loaded {len(platforms)} platforms")
    
    def _on_collections_loaded(self, collections: list):
        self.collections = collections
        self.collections_list.clear()
        
        for collection in collections:
            name = collection.get("name", "Unknown")
            item = QListWidgetItem(f"{name}")
            item.setData(Qt.ItemDataRole.UserRole, collection)
            self.collections_list.addItem(item)
    
    def _on_load_error(self, error: str):
        self.statusbar.showMessage(f"Error: {error}")
    
    def _on_platform_selected(self, item: QListWidgetItem):
        platform = item.data(Qt.ItemDataRole.UserRole)
        self.collections_list.clearSelection()
        self.pages.setCurrentWidget(self.game_browser)
        self.game_browser.load_platform(platform)
    
    def _on_collection_selected(self, item: QListWidgetItem):
        collection = item.data(Qt.ItemDataRole.UserRole)
        self.platforms_list.clearSelection()
        self.pages.setCurrentWidget(self.game_browser)
        self.game_browser.load_collection(collection)
    
    def _show_all_games(self):
        self.platforms_list.clearSelection()
        self.collections_list.clearSelection()
        self.pages.setCurrentWidget(self.game_browser)
        self.game_browser.load_all_games()
    
    def _on_search(self):
        query = self.search_input.text().strip()
        if query:
            self.platforms_list.clearSelection()
            self.collections_list.clearSelection()
            self.pages.setCurrentWidget(self.game_browser)
            self.game_browser.search_games(query)
    
    def _show_settings(self):
        if self.pages.currentWidget() is not self.settings_page:
            self._page_before_settings = self.pages.currentWidget()
            self.settings_page.load(self.platforms)
        self._show_page(self.settings_page)

    def _close_settings(self):
        self.pages.setCurrentWidget(self._page_before_settings)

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
        self.statusbar.showMessage("Settings saved", 4000)

    def _show_page(self, page):
        self.platforms_list.clearSelection()
        self.collections_list.clearSelection()
        self.pages.setCurrentWidget(page)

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
