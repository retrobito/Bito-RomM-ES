"""
Game browsing widget with grid view and lazy loading
"""

import shutil
from pathlib import Path
from typing import Optional

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QScrollArea,
    QLabel, QFrame, QMenu, QToolButton, QPushButton, QApplication
)
from PyQt6.QtCore import (
    Qt, QThread, pyqtSignal, QTimer, QRect, QRectF, QPointF, QSize, QEvent, QObject
)
from PyQt6.QtGui import QPixmap, QImage, QPainter, QPainterPath, QColor, QPen, QActionGroup

from api.romm_client import RomMClient, RomMError
from config.settings import AppSettings
from i18n import N_, ntr, tr
from platforms.names import short_platform_name
from utils.downloader import Downloader
from ui.download_manager import FAILED, RUNNING, DownloadManager
from ui.downloads_panel import format_size, job_status_text
from ui.game_detail import GameDetailWidget
from ui.theme import CREAM, divider, repolish, theme
from ui.widgets import NoticeBar, button_text
from ui import icons, threads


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


class ElidedLabel(QLabel):
    """One line of text, cut short with "…" when it doesn't fit"""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._full = text
        self.setMinimumWidth(1)
        self.setText(text)

    def set_full_text(self, text: str) -> None:
        self._full = text
        self._elide()

    def full_text(self) -> str:
        return self._full

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()

    def _elide(self):
        shown = self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight, self.width())
        self.setText(shown)
        self.setToolTip(self._full if shown != self._full else "")


class CoverView(QWidget):
    """
    A game's cover art, with a check badge when it's downloaded, a download
    button when it isn't, and a progress line while it downloads.
    """

    download_clicked = pyqtSignal()

    RADIUS = 6
    BADGE = 28
    MARGIN = 10
    MAX_IMAGE_HEIGHT = 900  # physical pixels kept in memory per cover

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self._image: Optional[QImage] = None
        self._cache: Optional[QPixmap] = None
        self._cache_key = None
        self.downloaded = False
        self.can_download = True
        self.progress: Optional[float] = None  # 0..1 while downloading, -1 when unknown
        self._hover = False
        self._hover_button = False
        self.selected = False  # its details are open in the drawer

    # State

    def set_selected(self, selected: bool) -> None:
        if selected != self.selected:
            self.selected = selected
            self.update()

    def set_image(self, image: Optional[QImage]) -> None:
        if image is not None and image.height() > self.MAX_IMAGE_HEIGHT:
            image = image.scaledToHeight(self.MAX_IMAGE_HEIGHT,
                                         Qt.TransformationMode.SmoothTransformation)
        self._image = image
        self._cache = None
        self.update()

    def set_state(self, downloaded: bool, can_download: bool, progress: Optional[float]) -> None:
        self.downloaded = downloaded
        self.can_download = can_download
        self.progress = progress
        self.update()

    # Geometry

    def _button_rect(self) -> QRectF:
        size = self.BADGE + 2
        return QRectF(self.width() - self.MARGIN - size, self.height() - self.MARGIN - size, size, size)

    def _button_visible(self) -> bool:
        return self.can_download and not self.downloaded

    # Mouse

    def mouseMoveEvent(self, event):
        over = self._button_visible() and self._button_rect().contains(event.position())
        if over != self._hover_button:
            self._hover_button = over
            self.update()
        super().mouseMoveEvent(event)

    def enterEvent(self, event):
        self._hover = True
        self.update()

    def leaveEvent(self, event):
        self._hover = self._hover_button = False
        self.update()

    def is_on_button(self, pos: QPointF) -> bool:
        """Whether this point (in the cover's coordinates) is on the download button"""
        return self._button_visible() and self._button_rect().contains(pos)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.is_on_button(event.position()):
            event.accept()
            self.download_clicked.emit()
            return
        event.ignore()  # the card handles it

    # Painting

    def _scaled(self, ratio: float) -> Optional[QPixmap]:
        """The whole cover, scaled to fit inside this widget without cropping"""
        if self._image is None or self._image.isNull():
            return None
        key = (self.width(), self.height(), ratio)
        if self._cache is not None and self._cache_key == key:
            return self._cache
        target_w, target_h = round(self.width() * ratio), round(self.height() * ratio)
        scaled = self._image.scaled(target_w, target_h, Qt.AspectRatioMode.KeepAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation)
        pixmap = QPixmap.fromImage(scaled)
        pixmap.setDevicePixelRatio(ratio)
        self._cache, self._cache_key = pixmap, key
        return pixmap

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        ratio = self.devicePixelRatioF()
        rect = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(rect, self.RADIUS, self.RADIUS)
        painter.setClipPath(clip)

        painter.fillRect(rect, theme.qcolor("surface"))
        pixmap = self._scaled(ratio)
        if pixmap is not None:
            w = pixmap.width() / ratio
            h = pixmap.height() / ratio
            painter.drawPixmap(QPointF((rect.width() - w) / 2, (rect.height() - h) / 2), pixmap)
        else:
            icon = icons.render("image", theme.color("disabled"), 32, ratio, 1.5)
            painter.drawPixmap(QPointF((rect.width() - 32) / 2, (rect.height() - 32) / 2), icon)

        if self._hover:
            hover = QColor(CREAM)
            hover.setAlphaF(0.07)
            painter.fillRect(rect, hover)

        # Download progress along the bottom edge
        if self.progress is not None:
            bar = QRectF(0, rect.height() - 4, rect.width(), 4)
            track = QColor("#000000")
            track.setAlphaF(0.45)
            painter.fillRect(bar, track)
            if self.progress >= 0:
                painter.fillRect(QRectF(0, bar.top(), rect.width() * min(self.progress, 1.0), 4),
                                 QColor(CREAM))

        painter.setClipping(False)
        if self.selected:
            pen = QPen(theme.qcolor("accent"), 3)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), self.RADIUS - 1, self.RADIUS - 1)
        if self.downloaded:
            size = self.BADGE
            badge = QRectF(rect.width() - self.MARGIN - size, self.MARGIN, size, size)
            self._draw_badge(painter, badge, round_shape=True, icon="check", ratio=ratio)
        elif self._button_visible():
            self._draw_badge(painter, self._button_rect(), round_shape=False, icon="download",
                             ratio=ratio, hover=self._hover_button)

    def _draw_badge(self, painter: QPainter, rect: QRectF, round_shape: bool, icon: str,
                    ratio: float, hover: bool = False):
        """Red circle or rounded square with a cream outline and icon"""
        fill = QColor(theme.color("accent_hover" if hover else "accent"))
        painter.setPen(QPen(QColor(CREAM), 1.5))
        painter.setBrush(fill)
        inner = rect.adjusted(0.75, 0.75, -0.75, -0.75)
        if round_shape:
            painter.drawEllipse(inner)
        else:
            painter.drawRoundedRect(inner, 7, 7)
        side = round(rect.width() * 0.56)
        pixmap = icons.render(icon, CREAM, side, ratio, 2.25)
        painter.drawPixmap(QPointF(rect.center().x() - side / 2, rect.center().y() - side / 2), pixmap)


class GameCard(QWidget):
    """A game in the grid: cover, title, and status underneath"""

    clicked = pyqtSignal(dict)
    download_requested = pyqtSignal(dict)

    MIN_WIDTH = 160
    COVER_RATIO = 3 / 2  # cover height / width (2:3 width:height)
    TEXT_HEIGHT = 50

    def __init__(self, rom: dict, settings: AppSettings, is_downloaded: bool = False):
        super().__init__()
        self.rom = rom
        self.settings = settings
        self.rom_id = rom.get("id")
        self.cover_loaded = False
        self.cover_loading = False
        self.is_downloaded = is_downloaded
        self.job = None  # latest download job for this game, if any
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.cover = CoverView()
        self.cover.download_clicked.connect(lambda: self.download_requested.emit(self.rom))
        layout.addWidget(self.cover)
        layout.addSpacing(10)

        name = rom.get("name") or rom.get("fs_name") or tr("Unknown")
        self.name_label = ElidedLabel(name)
        self.name_label.setFont(theme.font(14, 600))
        layout.addWidget(self.name_label)
        layout.addSpacing(2)
        self.status_label = ElidedLabel("")
        self.status_label.setFont(theme.font(12))
        self.status_label.setProperty("role", "muted")
        layout.addWidget(self.status_label)
        layout.addStretch()

        self.set_width(self.MIN_WIDTH)
        self._update_state()

    def set_width(self, width: int) -> None:
        cover_height = round(width * self.COVER_RATIO)
        self.cover.setFixedSize(width, cover_height)
        self.setFixedSize(width, cover_height + self.TEXT_HEIGHT)

    @classmethod
    def height_for(cls, width: int) -> int:
        return round(width * cls.COVER_RATIO) + cls.TEXT_HEIGHT

    def set_cover(self, data: bytes):
        """Set cover image from bytes"""
        image = QImage()
        image.loadFromData(data)
        self.cover.set_image(None if image.isNull() else image)
        self.cover_loaded = True
        self.cover_loading = False

    def set_downloaded(self, downloaded: bool):
        """Update download status"""
        self.is_downloaded = downloaded
        self._update_state()

    def set_job(self, job) -> None:
        self.job = job
        self._update_state()

    def _update_state(self):
        job = self.job
        active = job is not None and not job.finished
        progress = None
        role = "muted"
        if active and job.status == RUNNING:
            text = job_status_text(job, None)
            progress = job.done / job.total if job.total else -1
        elif active:
            text = tr("Queued")
            progress = 0.0
        elif job is not None and job.status == FAILED and not self.is_downloaded:
            text = tr("Download failed")
            role = "accent"
            self.status_label.setToolTip(job.message)
        else:
            text = tr("Downloaded") if self.is_downloaded else ""
        self.status_label.set_full_text(text)
        if self.status_label.property("role") != role:
            self.status_label.setProperty("role", role)
            repolish(self.status_label)
        self.cover.set_state(self.is_downloaded, not active, progress)
    
    def needs_cover(self) -> bool:
        """Check if this card needs its cover loaded"""
        return not self.cover_loaded and not self.cover_loading
    
    def set_selected(self, selected: bool) -> None:
        self.cover.set_selected(selected)

    def opens_detail_at(self, global_pos: QPointF) -> bool:
        """Whether a click here opens the game's details (not its download button)"""
        return not self.cover.is_on_button(self.cover.mapFromGlobal(global_pos))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.rom)


class FlowGridWidget(QWidget):
    """Arranges game cards in columns that fill the available width"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.items = []
        self.h_spacing = 24
        self.v_spacing = 22
        self.side_margin = 32
        self.top_margin = 4
        self.bottom_margin = 32
        self.item_width = GameCard.MIN_WIDTH
    
    def add_item(self, widget):
        """Add a widget to the grid"""
        widget.setParent(self)
        self.items.append(widget)
    
    def set_items(self, widgets):
        """Lay out these widgets (already added) in this order"""
        self.items = list(widgets)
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
        
        available = max(self.width() - self.side_margin * 2, GameCard.MIN_WIDTH)
        columns = max(1, (available + self.h_spacing) // (GameCard.MIN_WIDTH + self.h_spacing))
        width = int((available - (columns - 1) * self.h_spacing) / columns)
        height = GameCard.height_for(width)
        
        for index, item in enumerate(self.items):
            if item.width() != width:
                item.set_width(width)
            row, col = divmod(index, columns)
            item.move(self.side_margin + col * (width + self.h_spacing),
                      self.top_margin + row * (height + self.v_spacing))
            item.show()
        
        rows = (len(self.items) + columns - 1) // columns
        self.setMinimumHeight(self.top_margin + rows * (height + self.v_spacing) + self.bottom_margin)
    
    def resizeEvent(self, event):
        """Handle resize"""
        super().resizeEvent(event)
        self._relayout()


class MenuButton(QToolButton):
    """A flat button with a chevron on the right that opens a menu"""

    def __init__(self, text: str, icon: str, parent=None):
        super().__init__(parent)
        self.setText(text)
        self.setIcon(theme.icon(icon))

    def setText(self, text: str) -> None:
        super().setText(f" {text}")  # a little space after the icon
        self.setIconSize(QSize(16, 16))
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("QToolButton { padding-right: 28px; font-size: 14px; }")

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        ratio = self.devicePixelRatioF()
        chevron = icons.render("chevron-down", theme.color("text"), 14, ratio)
        painter.drawPixmap(QPointF(self.width() - 22, (self.height() - 14) / 2), chevron)


class _OutsideClickWatcher(QObject):
    """
    While the detail drawer is open, closes it on a click anywhere except the
    drawer itself and the game cards (a card click shows or toggles its game).
    """

    def __init__(self, browser: "GameBrowser"):
        super().__init__(browser)
        self.browser = browser

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.MouseButtonPress and isinstance(obj, QWidget):
            self.browser._on_press_while_open(obj, event.globalPosition())
        return False


class GameBrowser(QWidget):
    """Main game browsing widget with lazy loading"""

    clean_eject_requested = pyqtSignal(str)  # card id

    def __init__(self, client: RomMClient, settings: AppSettings, manager: DownloadManager):
        super().__init__()
        self.client = client
        self.settings = settings
        self.manager = manager
        self.current_roms = []
        self.cards = {}  # rom_id -> GameCard
        self.active_loaders = []  # Active cover loader threads
        self._fetch_generation = 0  # ignore results from superseded fetches
        self.max_concurrent_loads = 6
        self.filter_key = "all"
        self._selected_card: Optional[GameCard] = None
        self._outside_click_watcher = _OutsideClickWatcher(self)
        
        self._setup_ui()
        self._update_eject_button()

        # Timer for debouncing scroll events
        self.scroll_timer = QTimer()
        self.scroll_timer.setSingleShot(True)
        self.scroll_timer.timeout.connect(self._load_visible_covers)
    
    @property
    def downloader(self) -> Downloader:
        """Downloads to the current destination (this computer or an SD card)"""
        return self.manager.downloader

    def set_client(self, client: RomMClient):
        """Use a new RomM connection (after settings change)"""
        self.client = client
        self.detail_widget.set_client(client)

    def on_destination_changed(self):
        """Show which games are on the new destination, and its downloads"""
        d = self.downloader
        for rom_id, card in self.cards.items():
            card.is_downloaded = d.is_rom_downloaded(card.rom)
            card.set_job(self.manager.last_job_for_rom(rom_id))
        self.notice.hide()  # a confirmation was about the previous destination
        if self.filter_key != "all":
            self._apply_filter()
        self.detail_widget.on_destination_changed()
        self._update_eject_button()

    def _update_eject_button(self):
        """Clean & Eject is offered next to Download All while downloading to a connected card"""
        target = self.downloader.settings
        show = bool(target.is_card and target.connected)
        self.eject_btn.setVisible(show)
        if show:
            self.eject_btn.setToolTip(tr(
                "Delete the hidden files macOS leaves on “{name}”, then eject it",
                name=target.target_name))

    FILTERS = [
        ("all", N_("All Games")),
        ("downloaded", N_("Downloaded Only")),
        ("missing", N_("Not Downloaded Only")),
    ]

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QVBoxLayout()
        header.setContentsMargins(32, 22, 32, 10)
        header.setSpacing(0)
        title_row = QHBoxLayout()
        title_row.setSpacing(2)
        self.title_label = ElidedLabel("")
        self.title_label.setProperty("role", "platform-title")
        title_row.addWidget(self.title_label, 1)

        # Clean & Eject for the card being downloaded to (hidden otherwise)
        self.eject_btn = QPushButton(" " + button_text(tr("Clean & Eject")))
        self.eject_btn.setIcon(theme.icon("eject"))
        self.eject_btn.setIconSize(QSize(18, 18))
        self.eject_btn.setAutoDefault(False)
        self.eject_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.eject_btn.clicked.connect(
            lambda: self.clean_eject_requested.emit(self.downloader.target_id))
        title_row.addWidget(self.eject_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        title_row.addSpacing(10)

        # "Download All", with artwork updates for games you already have in its menu
        self.bulk_btn = QPushButton(" " + tr("Download All"))
        self.bulk_btn.setIcon(theme.icon("download", "on_accent"))
        self.bulk_btn.setIconSize(QSize(18, 18))
        self.bulk_btn.setProperty("accent", True)
        self.bulk_btn.setProperty("split", "main")
        self.bulk_btn.setToolTip(tr("Download every game shown here that you don't have yet"))
        self.bulk_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bulk_btn.clicked.connect(self._download_all)
        self.bulk_menu_btn = QPushButton()
        self.bulk_menu_btn.setIcon(theme.icon("chevron-down", "on_accent"))
        self.bulk_menu_btn.setIconSize(QSize(18, 18))
        self.bulk_menu_btn.setProperty("accent", True)
        self.bulk_menu_btn.setProperty("split", "menu")
        self.bulk_menu_btn.setToolTip(tr("More download options"))
        self.bulk_menu_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        menu = QMenu(self.bulk_menu_btn)
        menu.addAction(theme.icon("download"), tr("Download All Missing Games…"), self._download_all)
        menu.addAction(theme.icon("image"), tr("Update Artwork & Details for Downloaded Games…"),
                       self._update_all)
        self.bulk_menu_btn.setMenu(menu)
        for button in (self.bulk_btn, self.bulk_menu_btn):
            button.setAutoDefault(False)
            button.setEnabled(False)
            title_row.addWidget(button, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addLayout(title_row)
        header.addSpacing(14)
        header.addWidget(divider())
        header.addSpacing(14)

        info_row = QHBoxLayout()
        self.count_label = QLabel("")
        self.count_label.setProperty("role", "caption")
        info_row.addWidget(self.count_label)
        info_row.addStretch()
        self.filter_btn = MenuButton(tr(dict(self.FILTERS)[self.filter_key]), "filter")
        self.filter_btn.setToolTip(tr("Which games to show"))
        filter_menu = QMenu(self.filter_btn)
        filter_group = QActionGroup(filter_menu)
        for key, label in self.FILTERS:
            action = filter_menu.addAction(tr(label))
            action.setCheckable(True)
            action.setChecked(key == self.filter_key)
            action.triggered.connect(lambda _=False, k=key: self._set_filter(k))
            filter_group.addAction(action)
        self.filter_btn.setMenu(filter_menu)
        info_row.addWidget(self.filter_btn)
        header.addLayout(info_row)
        layout.addLayout(header)

        # Confirmations and messages, inside the window (no popups)
        self.notice = NoticeBar()
        notice_row = QHBoxLayout()
        notice_row.setContentsMargins(32, 0, 32, 12)
        notice_row.addWidget(self.notice)
        layout.addLayout(notice_row)
        
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        
        # Connect scroll events
        self.scroll_area.verticalScrollBar().valueChanged.connect(self._on_scroll)
        
        self.grid_widget = FlowGridWidget()
        self.scroll_area.setWidget(self.grid_widget)
        layout.addWidget(self.scroll_area, 1)
        
        self.detail_widget = GameDetailWidget(self.client, self.settings, self.manager)
        self.detail_widget.hide()
        self.detail_widget.close_requested.connect(self._hide_detail)
        self.manager.rom_downloaded.connect(self.mark_downloaded)
        self.manager.jobs_added.connect(self._on_jobs_added)
        self.manager.job_changed.connect(self._on_job_changed)
        layout.addWidget(self.detail_widget)

    def _on_jobs_added(self, jobs: list):
        for job in jobs:
            if not self.manager.is_current(job):
                continue
            card = self.cards.get(job.rom_id) if job.rom_id is not None else None
            if card is not None:
                card.set_job(job)

    def _on_job_changed(self, job):
        if not self.manager.is_current(job):
            return
        card = self.cards.get(job.rom_id) if job.rom_id is not None else None
        if card is not None and (card.job is None or card.job is job or card.job.finished):
            card.set_job(job)

    def _download_one(self, rom: dict):
        """The download button on a cover"""
        problem = self.downloader.folder_problem("roms")
        if problem:
            self.notice.show_notice(problem, "error")
            return
        self.manager.enqueue_roms([rom])

    def _set_filter(self, key: str):
        self.filter_key = key
        self.filter_btn.setText(tr(dict(self.FILTERS)[key]))
        self.scroll_area.verticalScrollBar().setValue(0)
        self._apply_filter()

    def _apply_filter(self):
        """Show the cards that match the filter, in shelf order, and hide the rest"""
        cards = [self.cards[r.get("id")] for r in self.current_roms if r.get("id") in self.cards]
        key = self.filter_key
        if key == "downloaded":
            shown = [c for c in cards if c.is_downloaded]
        elif key == "missing":
            shown = [c for c in cards if not c.is_downloaded]
        else:
            shown = cards
        visible = set(map(id, shown))
        for card in cards:
            if id(card) not in visible:
                card.hide()
        if self._selected_card is not None and id(self._selected_card) not in visible:
            self._hide_detail()
        self.grid_widget.set_items(shown)
        self._update_count(len(shown), len(cards))
        QTimer.singleShot(50, self._load_visible_covers)

    def _update_count(self, shown: int, total: int) -> None:
        if shown == total:
            self.count_label.setText(ntr("{n} GAME", "{n} GAMES", total))
        else:
            self.count_label.setText(ntr("{shown} OF {n} GAME", "{shown} OF {n} GAMES",
                                         total, shown=shown))
    
    def _on_scroll(self):
        """Handle scroll events with debouncing"""
        self.scroll_timer.start(100)  # 100ms debounce
    
    def _get_visible_cards(self) -> list:
        """Get list of cards currently visible in viewport"""
        visible = []
        viewport = self.scroll_area.viewport()
        viewport_rect = viewport.rect()
        
        for rom_id, card in self.cards.items():
            if card.isHidden():
                continue  # filtered out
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
        self._selected_card = None
        self.grid_widget.clear()
    
    def _populate_grid(self, roms: list):
        """Populate grid with game cards"""
        self._clear_grid()
        self.current_roms = roms
        
        jobs = {}
        for job in self.manager.jobs:  # latest job per game, for this destination
            if job.rom_id is not None and self.manager.is_current(job):
                jobs[job.rom_id] = job
        for rom in roms:
            is_downloaded = self.downloader.is_rom_downloaded(rom)
            card = GameCard(rom, self.settings, is_downloaded)
            card.clicked.connect(self._on_game_clicked)
            card.download_requested.connect(self._download_one)
            if rom.get("id") in jobs:
                card.set_job(jobs[rom.get("id")])
            self.grid_widget.add_item(card)
            self.cards[rom.get("id")] = card
        
        self.bulk_btn.setEnabled(bool(roms))
        self.bulk_menu_btn.setEnabled(bool(roms))
        self.scroll_area.verticalScrollBar().setValue(0)
        
        # Lays out the grid, sets the count, and loads the covers in view
        self._apply_filter()
    
    def _on_game_clicked(self, rom: dict):
        """Show this game's details; clicking the game shown again closes them"""
        if self.detail_widget.isVisible() and self.detail_widget.rom_id == rom.get("id"):
            self._hide_detail()
            return
        self.detail_widget.set_game(rom)
        self._select_card(self.cards.get(rom.get("id")))
        if not self.detail_widget.isVisible():
            self.detail_widget.show()
            QApplication.instance().installEventFilter(self._outside_click_watcher)
    
    def _hide_detail(self):
        """Hide detail panel"""
        QApplication.instance().removeEventFilter(self._outside_click_watcher)
        self.detail_widget.hide()
        self._select_card(None)

    def _select_card(self, card: Optional[GameCard]) -> None:
        if self._selected_card is not None and self._selected_card is not card:
            try:
                self._selected_card.set_selected(False)
            except RuntimeError:
                pass  # the card was already deleted with the grid
        self._selected_card = card
        if card is not None:
            card.set_selected(True)

    def _on_press_while_open(self, target: QWidget, global_pos) -> None:
        """A mouse press somewhere in the app while the drawer is open"""
        widget = target
        while widget is not None:
            if widget is self.detail_widget:
                return  # inside the drawer
            if isinstance(widget, GameCard) and widget.parent() is self.grid_widget:
                if widget.opens_detail_at(global_pos):
                    return  # the card's click shows, switches, or closes the details
                break  # its download button counts as outside
            widget = widget.parentWidget()
        self._hide_detail()
    
    def mark_downloaded(self, rom_id: int):
        """Mark a ROM as downloaded"""
        card = self.cards.get(rom_id)
        if card:
            card.set_downloaded(True)
            if self.filter_key != "all":
                self._apply_filter()
    
    def load_platform(self, platform: dict):
        """Load games for a platform"""
        name = short_platform_name(platform.get("name") or tr("Platform"), platform.get("slug"))
        self.title_label.set_full_text(name)
        self._source = tr("the {name} platform", name=name)
        self.count_label.setText(tr("LOADING…"))
        self._hide_detail()
        
        self._fetch(FetchRomsThread(
            self.client, 
            platform_id=platform.get("id")
        ))
    
    def load_collection(self, collection: dict):
        """Load games for a collection"""
        name = collection.get("name", tr("Collection"))
        self.title_label.set_full_text(name)
        self._source = tr("the “{name}” collection", name=name)
        self.count_label.setText(tr("LOADING…"))
        self._hide_detail()
        
        self._fetch(FetchRomsThread(
            self.client,
            collection_id=collection.get("id")
        ))
    
    def search_games(self, query: str):
        """Search for games"""
        self.title_label.set_full_text(f"“{query}”")
        self._source = tr("the search results for “{query}”", query=query)
        self.count_label.setText(tr("SEARCHING…"))
        self._hide_detail()
        
        self._fetch(FetchRomsThread(self.client, search=query))
    
    def _fetch(self, thread: FetchRomsThread):
        """Run a ROM fetch; results of any earlier fetch still running are ignored"""
        self._fetch_generation += 1
        generation = self._fetch_generation
        self.current_roms = []
        self.bulk_btn.setEnabled(False)  # until the new list arrives
        self.bulk_menu_btn.setEnabled(False)
        self.notice.hide()  # a confirmation was about the previous list
        thread.loaded.connect(
            lambda roms: generation == self._fetch_generation and self._populate_grid(roms))
        thread.error.connect(
            lambda error: generation == self._fetch_generation and self._on_error(error))
        threads.start(thread)

    def _on_error(self, error: str):
        self.count_label.setText("")
        self.notice.show_notice(tr("Couldn't load the games: {error}", error=error), "error")

    # Bulk downloads

    def _view_name(self) -> str:
        """What's being shown, for prompts, e.g. the “Favourites” collection"""
        return getattr(self, "_source", "") or self.title_label.full_text()

    def _download_all(self):
        roms = self.current_roms
        d = self.downloader  # the confirmation is for this destination
        problem = d.folder_problem("roms")
        if problem:
            self.notice.show_notice(problem, "error")
            return
        # The card's ROMs folder may not exist until the first download
        roms_root = d.settings.mount if d.is_card else Path(d.settings.roms_folder)

        busy = self.manager.active_rom_ids()
        have_ids = {r.get("id") for r in roms if d.is_rom_downloaded(r)}
        missing = [r for r in roms if r.get("id") not in have_ids and r.get("id") not in busy]
        if not missing:
            self.notice.show_notice(tr(
                "You already have every game in {name}, "
                "or the rest are already in the download queue.", name=self._view_name()), "info")
            return

        size = sum(int(r.get("fs_size_bytes") or 0) for r in missing)
        free = shutil.disk_usage(roms_root).free
        largest = max(int(r.get("fs_size_bytes") or 0) for r in missing)
        if size + largest > free and d.is_card:
            self.notice.show_notice(ntr(
                "Not enough space: this game needs {size}, but "
                "only {free} is free on “{dest}”.",
                "Not enough space: these {n} games need {size}, but "
                "only {free} is free on “{dest}”.",
                len(missing), size=format_size(size), free=format_size(free),
                dest=d.target_name), "error")
            return
        if size + largest > free:
            # Multi-file games are briefly stored twice (zip + unpacked)
            self.notice.show_notice(ntr(
                "Not enough space: this game needs {size}, but "
                "only {free} is free on the drive with your ROMs folder.",
                "Not enough space: these {n} games need {size}, but "
                "only {free} is free on the drive with your ROMs folder.",
                len(missing), size=format_size(size), free=format_size(free)), "error")
            return

        if d.is_card:
            text = ntr("<b>Download {n} game from {name} to “{dest}”?</b> {size} ({free} free).",
                       "<b>Download {n} games from {name} to “{dest}”?</b> {size} ({free} free).",
                       len(missing), name=self._view_name(), dest=d.target_name,
                       size=format_size(size), free=format_size(free))
        else:
            text = ntr("<b>Download {n} game from {name}?</b> {size} ({free} free).",
                       "<b>Download {n} games from {name}?</b> {size} ({free} free).",
                       len(missing), name=self._view_name(),
                       size=format_size(size), free=format_size(free))
        if have_ids:
            text += " " + ntr("{n} game you already have will be skipped.",
                              "{n} games you already have will be skipped.", len(have_ids))
        if d.saves_extras:
            text += " " + tr("Artwork and game details are saved with each game.")
        self.notice.show_notice(text, "question",
                                actions=[(tr("Download"),
                                          lambda: self.manager.enqueue_roms(missing, downloader=d))],
                                dismiss=tr("Cancel"))

    def _update_all(self):
        d = self.downloader
        if not d.saves_extras:
            self.notice.show_notice(tr(
                "“{dest}” has no ES-DE folders, so no artwork or game details are saved "
                "to it. Set them in SD Cards & Drives.", dest=d.target_name), "info")
            return
        busy = self.manager.active_rom_ids()
        have = [r for r in self.current_roms
                if r.get("id") not in busy and d.is_rom_downloaded(r)]
        if not have:
            self.notice.show_notice(
                tr("You haven't downloaded any games from {name} yet.", name=self._view_name()),
                "info")
            return
        text = ntr("<b>Update artwork and game details for the {n} game from "
                   "{name} you've downloaded?</b>",
                   "<b>Update artwork and game details for the {n} games from "
                   "{name} you've downloaded?</b>", len(have), name=self._view_name())
        text += " " + tr("Games aren't downloaded again; "
                         "artwork you already have is replaced with RomM's.")
        self.notice.show_notice(
            text, "question",
            actions=[(tr("Update"), lambda: self.manager.enqueue_roms(
                have, artwork_only=True, downloader=d))],
            dismiss=tr("Cancel"))
    
    def cleanup(self):
        """Clean up resources"""
        QApplication.instance().removeEventFilter(self._outside_click_watcher)
        self.scroll_timer.stop()
        self.active_loaders.clear()
