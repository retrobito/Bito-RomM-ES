"""
Game browsing widget with grid view and lazy loading
"""

import shutil

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QScrollArea,
    QLabel, QFrame, QApplication, QMenu, QToolButton
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QTimer, QRect
from PyQt6.QtGui import QPixmap, QImage

from api.romm_client import RomMClient, RomMError
from config.settings import AppSettings
from utils.downloader import Downloader, FolderUnavailable, require_folder
from ui.download_manager import DownloadManager
from ui.downloads_panel import format_size
from ui.game_detail import GameDetailWidget
from ui.widgets import NoticeBar
from ui import threads


class FetchRomsThread(QThread):
    """Thread for fetching ROMs"""
    loaded = pyqtSignal(list)
    error = pyqtSignal(str)
    
    def __init__(self, client: RomMClient, platform_id=None, 
                 collection_id=None, search=None):
        super().__init__()
        self.client = client
        self.platform_id = platform_id
        self.collection_id = collection_id
        self.search = search
    
    def run(self):
        try:
            if self.collection_id:
                roms = self.client.get_roms(collection_id=self.collection_id)
            elif self.search:
                roms = self.client.get_roms(search=self.search)
            elif self.platform_id:
                roms = self.client.get_roms(platform_id=self.platform_id)
            else:
                roms = self.client.get_roms()
            self.loaded.emit(roms)
        except RomMError as e:
            self.error.emit(str(e))


class CoverLoaderThread(QThread):
    """Thread for loading a single cover"""
    loaded = pyqtSignal(int, bytes)  # rom_id, data
    
    def __init__(self, client: RomMClient, rom: dict):
        super().__init__()
        self.client = client
        self.rom = rom
    
    def run(self):
        try:
            data = self.client.get_rom_cover(self.rom)
            if data:
                self.loaded.emit(self.rom.get("id"), data)
        except Exception:
            pass


class GameCard(QFrame):
    """Individual game card widget"""
    
    clicked = pyqtSignal(dict)
    
    CARD_WIDTH = 160
    CARD_HEIGHT = 240
    COVER_WIDTH = 144
    COVER_HEIGHT = 192
    
    def __init__(self, rom: dict, settings: AppSettings, is_downloaded: bool = False):
        super().__init__()
        self.rom = rom
        self.settings = settings
        self.rom_id = rom.get("id")
        self.cover_loaded = False
        self.cover_loading = False
        self.is_downloaded = is_downloaded
        
        # Get device pixel ratio for HiDPI support
        self.pixel_ratio = QApplication.primaryScreen().devicePixelRatio()
        
        self.setFrameStyle(QFrame.Shape.Box)
        self.setFixedSize(self.CARD_WIDTH, self.CARD_HEIGHT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("""
            GameCard {
                background: #2d2d2d;
                border: 1px solid #3d3d3d;
                border-radius: 8px;
            }
            GameCard:hover {
                border: 1px solid #5d5d5d;
                background: #3d3d3d;
            }
        """)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(4)
        
        # Cover container for overlay
        self.cover_container = QWidget()
        self.cover_container.setFixedSize(self.COVER_WIDTH, self.COVER_HEIGHT)
        
        self.cover_label = QLabel(self.cover_container)
        self.cover_label.setFixedSize(self.COVER_WIDTH, self.COVER_HEIGHT)
        self.cover_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover_label.setStyleSheet("background: #1d1d1d; border-radius: 4px; color: #888888;")
        self.cover_label.setText("")
        self.cover_label.setScaledContents(False)
        
        # Download indicator
        self.download_badge = QLabel(self.cover_container)
        self.download_badge.setFixedSize(24, 24)
        self.download_badge.move(self.COVER_WIDTH - 28, 4)
        self.download_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.download_badge.setStyleSheet("""
            QLabel {
                background: #4caf50;
                border-radius: 12px;
                color: white;
                font-size: 14px;
                font-weight: bold;
            }
        """)
        self.download_badge.setText("✓")
        self.download_badge.setVisible(is_downloaded)
        
        layout.addWidget(self.cover_container)
        
        name = rom.get("name", rom.get("fs_name", "Unknown"))
        if len(name) > 20:
            name = name[:18] + "..."
        name_label = QLabel(name)
        name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name_label.setStyleSheet("color: white; font-size: 11px;")
        name_label.setWordWrap(True)
        name_label.setMaximumHeight(32)
        layout.addWidget(name_label)
    
    def set_cover(self, data: bytes):
        """Set cover image from bytes with HiDPI support"""
        image = QImage()
        image.loadFromData(data)
        
        if not image.isNull():
            # Target size in physical pixels for HiDPI
            target_width = int(self.COVER_WIDTH * self.pixel_ratio)
            target_height = int(self.COVER_HEIGHT * self.pixel_ratio)
            
            # Scale the image
            if image.width() > target_width or image.height() > target_height:
                # Scale down large images
                scaled_image = image.scaled(
                    target_width, target_height,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation
                )
            elif image.width() < self.COVER_WIDTH and image.height() < self.COVER_HEIGHT:
                # Don't scale up very small images - just use as is
                scaled_image = image
            else:
                # Image is roughly the right size
                scaled_image = image.scaled(
                    target_width, target_height,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation
                )
            
            pixmap = QPixmap.fromImage(scaled_image)
            pixmap.setDevicePixelRatio(self.pixel_ratio)
            self.cover_label.setPixmap(pixmap)
        else:
            self.cover_label.setText("No Cover")
        
        self.cover_loaded = True
        self.cover_loading = False
    
    def set_downloaded(self, downloaded: bool):
        """Update download status"""
        self.is_downloaded = downloaded
        self.download_badge.setVisible(downloaded)
    
    def needs_cover(self) -> bool:
        """Check if this card needs its cover loaded"""
        return not self.cover_loaded and not self.cover_loading
    
    def mousePressEvent(self, event):
        self.clicked.emit(self.rom)


class FlowGridWidget(QWidget):
    """Widget that arranges children in a responsive grid"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.items = []
        self.spacing = 12
        self.margin = 12
        self.item_width = GameCard.CARD_WIDTH
        self.item_height = GameCard.CARD_HEIGHT
    
    def add_item(self, widget):
        """Add a widget to the grid"""
        widget.setParent(self)
        self.items.append(widget)
        self._relayout()
    
    def clear(self):
        """Remove all items"""
        for item in self.items:
            item.deleteLater()
        self.items.clear()
        self._relayout()
    
    def _relayout(self):
        """Recalculate layout based on current width"""
        if not self.items:
            self.setMinimumHeight(0)
            return
        
        width = self.width()
        if width < self.item_width + self.margin * 2:
            width = self.item_width + self.margin * 2
        
        # Calculate columns based on available width
        available_width = width - self.margin * 2
        columns = max(1, (available_width + self.spacing) // (self.item_width + self.spacing))
        
        # Calculate starting x to center the grid
        total_items_width = columns * self.item_width + (columns - 1) * self.spacing
        start_x = (width - total_items_width) // 2
        
        # Position items
        x = start_x
        y = self.margin
        col = 0
        
        for item in self.items:
            item.move(x, y)
            item.show()
            
            col += 1
            if col >= columns:
                col = 0
                x = start_x
                y += self.item_height + self.spacing
            else:
                x += self.item_width + self.spacing
        
        # Calculate total height
        rows = (len(self.items) + columns - 1) // columns
        total_height = rows * (self.item_height + self.spacing) + self.margin * 2
        self.setMinimumHeight(total_height)
    
    def resizeEvent(self, event):
        """Handle resize"""
        super().resizeEvent(event)
        self._relayout()


class GameBrowser(QWidget):
    """Main game browsing widget with lazy loading"""
    
    def __init__(self, client: RomMClient, settings: AppSettings, manager: DownloadManager):
        super().__init__()
        self.client = client
        self.settings = settings
        self.manager = manager
        self.downloader = Downloader(client, settings)
        self.current_roms = []
        self.cards = {}  # rom_id -> GameCard
        self.active_loaders = []  # Active cover loader threads
        self._fetch_generation = 0  # ignore results from superseded fetches
        self.max_concurrent_loads = 6
        
        self._setup_ui()
        
        # Timer for debouncing scroll events
        self.scroll_timer = QTimer()
        self.scroll_timer.setSingleShot(True)
        self.scroll_timer.timeout.connect(self._load_visible_covers)
    
    def set_client(self, client: RomMClient):
        """Use a new RomM connection (after settings change)"""
        self.client = client
        self.downloader = Downloader(client, self.settings)
        self.detail_widget.set_client(client)

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        header = QWidget()
        header.setStyleSheet("background: #1d1d1d; padding: 10px;")
        header_layout = QHBoxLayout(header)
        
        self.title_label = QLabel("All Games")
        self.title_label.setStyleSheet("font-size: 18px; font-weight: bold; color: white;")
        header_layout.addWidget(self.title_label)
        
        self.count_label = QLabel("")
        self.count_label.setStyleSheet("color: gray;")
        header_layout.addWidget(self.count_label)
        
        header_layout.addStretch()

        # "Download All", with artwork updates for games you already have in its menu
        self.bulk_btn = QToolButton()
        self.bulk_btn.setText("Download All")
        self.bulk_btn.setToolTip("Download every game shown here that you don't have yet")
        self.bulk_btn.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.bulk_btn.clicked.connect(self._download_all)
        menu = QMenu(self.bulk_btn)
        menu.addAction("Download All Missing Games…", self._download_all)
        menu.addAction("Update Artwork & Details for Downloaded Games…", self._update_all)
        self.bulk_btn.setMenu(menu)
        self.bulk_btn.setEnabled(False)
        self.bulk_btn.setStyleSheet(
            "QToolButton { background: #0066cc; color: white; border-radius: 5px;"
            " padding: 6px 12px; font-weight: bold; }"
            "QToolButton:disabled { background: #444; color: #999; }")
        header_layout.addWidget(self.bulk_btn)
        layout.addWidget(header)

        # Confirmations and messages, inside the window (no popups)
        self.notice = NoticeBar()
        notice_row = QHBoxLayout()
        notice_row.setContentsMargins(10, 6, 10, 0)
        notice_row.addWidget(self.notice)
        layout.addLayout(notice_row)
        
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        
        # Connect scroll events
        self.scroll_area.verticalScrollBar().valueChanged.connect(self._on_scroll)
        
        self.grid_widget = FlowGridWidget()
        self.scroll_area.setWidget(self.grid_widget)
        layout.addWidget(self.scroll_area)
        
        self.detail_widget = GameDetailWidget(self.client, self.settings, self.manager)
        self.detail_widget.hide()
        self.detail_widget.close_requested.connect(self._hide_detail)
        self.manager.rom_downloaded.connect(self.mark_downloaded)
        layout.addWidget(self.detail_widget)
    
    def _on_scroll(self):
        """Handle scroll events with debouncing"""
        self.scroll_timer.start(100)  # 100ms debounce
    
    def _get_visible_cards(self) -> list:
        """Get list of cards currently visible in viewport"""
        visible = []
        viewport = self.scroll_area.viewport()
        viewport_rect = viewport.rect()
        
        for rom_id, card in self.cards.items():
            # Get card position relative to viewport
            card_pos = card.mapTo(viewport, card.rect().topLeft())
            card_rect = QRect(card_pos, card.size())
            
            # Check if card intersects with viewport (with margin for preloading)
            expanded_viewport = viewport_rect.adjusted(0, -300, 0, 300)
            if expanded_viewport.intersects(card_rect):
                visible.append(card)
        
        return visible
    
    def _load_visible_covers(self):
        """Load covers for visible cards that need them"""
        # Clean up finished loaders
        self.active_loaders = [l for l in self.active_loaders if l.isRunning()]
        
        # Get visible cards that need covers
        visible_cards = self._get_visible_cards()
        cards_needing_covers = [c for c in visible_cards if c.needs_cover()]
        
        # Calculate how many new loaders we can start
        available_slots = self.max_concurrent_loads - len(self.active_loaders)
        
        # Start loaders for visible cards
        for card in cards_needing_covers[:available_slots]:
            card.cover_loading = True
            loader = CoverLoaderThread(self.client, card.rom)
            loader.loaded.connect(self._on_cover_loaded)
            threads.start(loader)
            self.active_loaders.append(loader)
    
    def _on_cover_loaded(self, rom_id: int, data: bytes):
        """Handle cover loaded"""
        card = self.cards.get(rom_id)
        if card:
            card.set_cover(data)
        
        # Try to load more visible covers
        self._load_visible_covers()
    
    def _clear_grid(self):
        """Clear all items from grid"""
        # Stop scroll timer
        self.scroll_timer.stop()
        
        # Loaders still running finish in the background; their covers are
        # ignored if the card is gone.
        self.active_loaders.clear()
        
        self.cards.clear()
        self.grid_widget.clear()
    
    def _populate_grid(self, roms: list):
        """Populate grid with game cards"""
        self._clear_grid()
        self.current_roms = roms
        
        for rom in roms:
            is_downloaded = self.downloader.is_rom_downloaded(rom)
            card = GameCard(rom, self.settings, is_downloaded)
            card.clicked.connect(self._on_game_clicked)
            self.grid_widget.add_item(card)
            self.cards[rom.get("id")] = card
        
        self.count_label.setText(f"{len(roms)} games")
        self.bulk_btn.setEnabled(bool(roms))
        
        # Load visible covers after grid is populated
        QTimer.singleShot(100, self._load_visible_covers)
    
    def _on_game_clicked(self, rom: dict):
        """Show game detail panel"""
        self.detail_widget.set_game(rom)
        self.detail_widget.show()
    
    def _hide_detail(self):
        """Hide detail panel"""
        self.detail_widget.hide()
    
    def mark_downloaded(self, rom_id: int):
        """Mark a ROM as downloaded"""
        card = self.cards.get(rom_id)
        if card:
            card.set_downloaded(True)
    
    def load_platform(self, platform: dict):
        """Load games for a platform"""
        self.title_label.setText(platform.get("name", "Platform"))
        self.count_label.setText("Loading...")
        self._hide_detail()
        
        self._fetch(FetchRomsThread(
            self.client, 
            platform_id=platform.get("id")
        ))
    
    def load_collection(self, collection: dict):
        """Load games for a collection"""
        self.title_label.setText(collection.get("name", "Collection"))
        self.count_label.setText("Loading...")
        self._hide_detail()
        
        self._fetch(FetchRomsThread(
            self.client,
            collection_id=collection.get("id")
        ))
    
    def load_all_games(self):
        """Load all games"""
        self.title_label.setText("All Games")
        self.count_label.setText("Loading...")
        self._hide_detail()
        
        self._fetch(FetchRomsThread(self.client))
    
    def search_games(self, query: str):
        """Search for games"""
        self.title_label.setText(f"Search: {query}")
        self.count_label.setText("Searching...")
        self._hide_detail()
        
        self._fetch(FetchRomsThread(self.client, search=query))
    
    def _fetch(self, thread: FetchRomsThread):
        """Run a ROM fetch; results of any earlier fetch still running are ignored"""
        self._fetch_generation += 1
        generation = self._fetch_generation
        self.current_roms = []
        self.bulk_btn.setEnabled(False)  # until the new list arrives
        self.notice.hide()  # a confirmation was about the previous list
        thread.loaded.connect(
            lambda roms: generation == self._fetch_generation and self._populate_grid(roms))
        thread.error.connect(
            lambda error: generation == self._fetch_generation and self._on_error(error))
        threads.start(thread)

    def _on_error(self, error: str):
        self.count_label.setText(f"Error: {error}")

    # Bulk downloads

    def _view_name(self) -> str:
        return self.title_label.text()

    def _download_all(self):
        roms = self.current_roms
        try:
            roms_root = require_folder(self.settings.roms_folder, "ROMs folder")
        except FolderUnavailable as e:
            self.notice.show_notice(str(e), "error")
            return

        busy = self.manager.active_rom_ids()
        have_ids = {r.get("id") for r in roms if self.downloader.is_rom_downloaded(r)}
        missing = [r for r in roms if r.get("id") not in have_ids and r.get("id") not in busy]
        if not missing:
            self.notice.show_notice(
                f"You already have every game in {self._view_name()}, "
                "or the rest are already in the download queue.", "info")
            return

        size = sum(int(r.get("fs_size_bytes") or 0) for r in missing)
        free = shutil.disk_usage(roms_root).free
        largest = max(int(r.get("fs_size_bytes") or 0) for r in missing)
        if size + largest > free:
            # Multi-file games are briefly stored twice (zip + unpacked)
            self.notice.show_notice(
                f"Not enough space: these {len(missing)} games need {format_size(size)}, but "
                f"only {format_size(free)} is free on the drive with your ROMs folder.", "error")
            return

        text = (f"<b>Download {len(missing)} games from {self._view_name()}?</b> "
                f"{format_size(size)} ({format_size(free)} free).")
        if have_ids:
            text += f" {len(have_ids)} you already have will be skipped."
        text += " Artwork and game details are saved with each game."
        self.notice.show_notice(text, "question",
                                actions=[("Download", lambda: self.manager.enqueue_roms(missing))],
                                dismiss="Cancel")

    def _update_all(self):
        busy = self.manager.active_rom_ids()
        have = [r for r in self.current_roms
                if r.get("id") not in busy and self.downloader.is_rom_downloaded(r)]
        if not have:
            self.notice.show_notice(
                f"You haven't downloaded any games from {self._view_name()} yet.", "info")
            return
        self.notice.show_notice(
            f"<b>Update artwork and game details for the {len(have)} games from "
            f"{self._view_name()} you've downloaded?</b> Games aren't downloaded again; "
            "artwork you already have is replaced with RomM's.", "question",
            actions=[("Update", lambda: self.manager.enqueue_roms(have, artwork_only=True))],
            dismiss="Cancel")
    
    def cleanup(self):
        """Clean up resources"""
        self.scroll_timer.stop()
        self.active_loaders.clear()
