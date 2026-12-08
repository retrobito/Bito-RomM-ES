"""
Main application window
"""

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QListWidget, QListWidgetItem, QLabel, QPushButton,
    QToolBar, QStatusBar, QLineEdit
)
from PyQt6.QtCore import Qt, QSize, QThread, pyqtSignal
from PyQt6.QtGui import QAction, QKeySequence

from app_info import APP_NAME
from config.settings import AppSettings
from api.romm_client import RomMClient, RomMError
from ui.settings_dialog import SettingsDialog
from ui.game_browser import GameBrowser
from ui.sync_dialog import SyncDialog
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
        self.client = RomMClient(settings.server_url, settings.api_key)
        
        self.platforms = []
        self.collections = []
        self._load_generation = 0  # ignore results from superseded loads
        
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(500, 400)
        self.resize(1200, 800)
        
        self._setup_ui()
        self._setup_toolbar()
        self._setup_statusbar()
        self._setup_menubar()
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
        
        layout = QHBoxLayout(central_widget)
        layout.setContentsMargins(0, 0, 0, 0)
        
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
        
        self.game_browser = GameBrowser(self.client, self.settings)
        splitter.addWidget(self.game_browser)
        
        splitter.setSizes([200, 800])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        
        layout.addWidget(splitter)
    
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
        
        sync_action = QAction("Sync Saves", self)
        sync_action.triggered.connect(self._show_sync_dialog)
        toolbar.addAction(sync_action)
        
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
        self.game_browser.load_platform(platform)
    
    def _on_collection_selected(self, item: QListWidgetItem):
        collection = item.data(Qt.ItemDataRole.UserRole)
        self.platforms_list.clearSelection()
        self.game_browser.load_collection(collection)
    
    def _show_all_games(self):
        self.platforms_list.clearSelection()
        self.collections_list.clearSelection()
        self.game_browser.load_all_games()
    
    def _on_search(self):
        query = self.search_input.text().strip()
        if query:
            self.platforms_list.clearSelection()
            self.collections_list.clearSelection()
            self.game_browser.search_games(query)
    
    def _show_settings(self):
        dialog = SettingsDialog(self.settings, self, platforms=self.platforms)
        if dialog.exec():
            self.client = RomMClient(self.settings.server_url, self.settings.api_key)
            self.game_browser.set_client(self.client)
            self._load_data()
    
    def _show_sync_dialog(self):
        dialog = SyncDialog(self.client, self.settings, self.platforms, self)
        dialog.exec()
    
    def closeEvent(self, event):
        """Clean up when window closes"""
        self.game_browser.cleanup()
        threads.wait_all(5000)
        event.accept()
