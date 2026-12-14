"""
Where downloads go: this computer's folders, or an SD card / drive.

Destinations keeps track of the connected cards and the chosen destination.
The sidebar's DestinationPicker shows and chooses it; its menu also has
Clean & Eject for the chosen card.
"""

import threading
from pathlib import Path
from typing import List, Optional, Set, Tuple, Union

from PyQt6.QtCore import QFileSystemWatcher, QObject, QSize, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QActionGroup
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QMenu, QSizePolicy, QVBoxLayout,
)

from config.cards import CardTarget, find_volume, local_name
from config.settings import LOCAL, AppSettings
from i18n import tr
from ui.downloads_panel import format_size
from ui.theme import repolish, theme
from ui.widgets import button_text
from utils import volumes
from utils.volumes import Volume

Target = Union[AppSettings, CardTarget]

# How often to look for cards being inserted or removed, besides watching /Volumes
POLL_MS = 5000


class Destinations(QObject):
    """The saved cards, which of them are connected, and the current destination"""

    changed = pyqtSignal()          # the current destination, or whether it's connected
    volumes_changed = pyqtSignal()  # a card was inserted, removed, added, edited or forgotten

    def __init__(self, settings: AppSettings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self._volumes: List[Volume] = []
        self._volumes_key = None
        self._state = None  # (destination, mount) last announced with changed
        self._spotlight_done: Set[Tuple[str, str]] = set()  # (mount, uuid) handled

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(700)  # macOS mounts in several steps
        self._debounce.timeout.connect(self.refresh)
        self._watcher = QFileSystemWatcher(self)
        folders = [str(p) for p in volumes.watch_folders() if p.is_dir()]
        if folders:
            self._watcher.addPaths(folders)
        self._watcher.directoryChanged.connect(lambda _path: self._debounce.start())
        self._poll = QTimer(self)
        self._poll.setInterval(POLL_MS)
        self._poll.timeout.connect(self.refresh)
        self._poll.start()
        self.refresh()

    # Looking up

    def refresh(self):
        """Look at which cards are connected now"""
        found = volumes.list_volumes()
        key = [(v.mount, v.uuid, v.name) for v in found]
        if key == self._volumes_key:
            return
        self._volumes, self._volumes_key = found, key
        self._remember_volume_names()
        self._stop_spotlight()
        self.volumes_changed.emit()
        self._announce()

    def _remember_volume_names(self):
        """A card renamed on another computer is still recognised by its UUID; keep its new name"""
        for card in self.settings.cards:
            volume = find_volume(card, self._volumes)
            if volume is not None and volume.name != card.get("volume_name"):
                card["volume_name"] = volume.name
                self.settings.save_card(card)

    def _stop_spotlight(self):
        """
        Spotlight starts indexing a card as soon as it's inserted, which also
        holds up ejecting it. Turn indexing off for saved cards (in the
        background: mdutil can take a moment).
        """
        for card in self.settings.cards:
            volume = self.volume_for(card)
            if volume is None:
                continue
            key = (str(volume.mount), volume.uuid)
            if key not in self._spotlight_done:
                self._spotlight_done.add(key)
                threading.Thread(target=volumes.stop_spotlight, args=(volume.mount,),
                                 daemon=True).start()

    def _announce(self, force: bool = False):
        target = self.current()
        state = (self.settings.destination, getattr(target, "mount", None))
        if force or state != self._state:
            self._state = state
            self.changed.emit()

    def volumes(self) -> List[Volume]:
        return list(self._volumes)

    def volume_for(self, card: dict) -> Optional[Volume]:
        return find_volume(card, self._volumes)

    def new_volumes(self) -> List[Volume]:
        """Connected cards and drives that haven't been added"""
        cards = self.settings.cards
        return [v for v in self._volumes if not any(find_volume(c, [v]) for c in cards)]

    def target(self, card_id: str) -> Target:
        """Where downloads to card_id (or LOCAL) go"""
        card = self.settings.card(card_id) if card_id != LOCAL else None
        if card is None:
            return self.settings
        volume = self.volume_for(card)
        return CardTarget(card, volume.mount if volume else None,
                          self.settings.card_data_dir(card_id))

    def current(self) -> Target:
        return self.target(self.settings.destination)

    def current_id(self) -> str:
        return self.settings.destination

    @staticmethod
    def name_of(target: Target) -> str:
        return target.target_name

    # Changing

    def set_current(self, card_id: str):
        if card_id != self.settings.destination:
            self.settings.destination = card_id
        self._announce()

    def save_card(self, card: dict):
        self.settings.save_card(card)
        self._stop_spotlight()
        self.volumes_changed.emit()
        # Its folders may have changed, so downloads need a new target
        self._announce(force=card.get("id") == self.settings.destination)

    def forget_card(self, card_id: str):
        self.settings.forget_card(card_id)
        self.volumes_changed.emit()
        self._announce()


class CleanEjectThread(QThread):
    """Delete macOS's hidden files from a card, then eject it"""

    # "cleaning" (with the number of folders looked at), "ejecting" or "unmounting"
    step = pyqtSignal(str, int)
    result = pyqtSignal(object, bool, str)  # CleanResult, ejected, the system's message

    def __init__(self, mount: Path):
        super().__init__()
        self.mount = mount

    def run(self):
        try:
            self.step.emit("cleaning", 0)
            volumes.stop_spotlight(self.mount)
            cleaned = volumes.clean_volume(
                self.mount, lambda folders: self.step.emit("cleaning", folders))
            self.step.emit("ejecting", 0)
            ejected, message = volumes.eject(self.mount, lambda name: self.step.emit(name, 0))
        except Exception as e:  # never leave the UI waiting
            self.result.emit(volumes.CleanResult(failed=[str(e)]), False, str(e))
            return
        self.result.emit(cleaned, ejected, message)


def describe(target: Target) -> Tuple[str, str]:
    """(icon, second line) for a destination, e.g. ("sd-card", "41.2 GB free")"""
    if not target.is_card:
        return "laptop", tr("Main folders")
    if not target.connected:
        return "sd-card", tr("Not connected")
    free = volumes.free_space(target.mount)
    return "sd-card", (tr("{size} free", size=format_size(free)) if free is not None
                       else str(target.mount))


class _ElidedLabel(QLabel):
    """One line of text, shortened with "…" to fit (the sidebar is narrow)"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._full = ""
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def set_full_text(self, text: str):
        self._full = text
        self._elide()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()

    def _elide(self):
        super().setText(self.fontMetrics().elidedText(
            self._full, Qt.TextElideMode.ElideRight, max(self.width(), 1)))


class DestinationPicker(QFrame):
    """
    The sidebar's "Download to" box: shows the destination, and its menu
    switches between this computer and the saved cards.
    """

    chosen = pyqtSignal(str)        # LOCAL or a card id
    add_requested = pyqtSignal()
    manage_requested = pyqtSignal()
    clean_eject_requested = pyqtSignal(str)  # card id

    def __init__(self, destinations: Destinations, parent=None):
        super().__init__(parent)
        self.destinations = destinations
        self.setObjectName("DestinationPicker")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 8, 10, 8)
        row.setSpacing(10)
        self.icon = QLabel()
        self.icon.setFixedSize(22, 22)
        row.addWidget(self.icon)
        column = QVBoxLayout()
        column.setSpacing(1)
        self.name_label = _ElidedLabel()
        self.name_label.setFont(theme.font(14, 600))
        column.addWidget(self.name_label)
        self.detail_label = _ElidedLabel()
        self.detail_label.setProperty("role", "muted")
        self.detail_label.setFont(theme.font(11.5))
        column.addWidget(self.detail_label)
        row.addLayout(column, 1)
        self.chevron = QLabel()
        self.chevron.setFixedSize(16, 16)
        row.addWidget(self.chevron)
        for label in (self.icon, self.name_label, self.detail_label, self.chevron):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        destinations.changed.connect(self.refresh)
        destinations.volumes_changed.connect(self.refresh)
        theme.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        target = self.destinations.current()
        icon, detail = describe(target)
        problem = target.is_card and not target.connected
        self.name_label.set_full_text(target.target_name)
        self.detail_label.set_full_text(detail)
        self.setToolTip(f"{target.target_name} — {detail}\n" +
                        tr("Choose where games and BIOS files are downloaded to"))
        self.icon.setPixmap(theme.icon("warning" if problem else icon,
                                       "accent" if problem else "text").pixmap(
            QSize(22, 22), self.devicePixelRatioF()))
        self.chevron.setPixmap(theme.icon("chevron-down", "muted").pixmap(
            QSize(16, 16), self.devicePixelRatioF()))
        if self.property("card") != target.is_card:
            self.setProperty("card", target.is_card)
            repolish(self)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._show_menu()
            return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._show_menu()
            return
        super().keyPressEvent(event)

    def _show_menu(self):
        menu = QMenu(self)
        group = QActionGroup(menu)
        current = self.destinations.current_id()
        choices = [(LOCAL, local_name(), "laptop")]
        for card in self.destinations.settings.cards:
            name = card.get("name") or "?"
            if self.destinations.volume_for(card) is None:
                name = tr("{name} (not connected)", name=name)
            choices.append((card["id"], name, "sd-card"))
        for key, name, icon in choices:
            action = menu.addAction(theme.icon(icon), name)
            action.setCheckable(True)
            action.setChecked(key == current)
            group.addAction(action)
            action.triggered.connect(lambda _=False, k=key: self.chosen.emit(k))
        menu.addSeparator()
        target = self.destinations.current()
        if target.is_card and target.connected:
            menu.addAction(theme.icon("eject"), button_text(tr("Clean & Eject “{name}”",
                                                               name=target.target_name)),
                           lambda: self.clean_eject_requested.emit(target.target_id))
        menu.addAction(theme.icon("plus"), tr("Add SD Card or Drive…"), self.add_requested.emit)
        menu.addAction(theme.icon("settings"), button_text(tr("Manage SD Cards & Drives…")),
                       self.manage_requested.emit)
        menu.setMinimumWidth(self.width())
        menu.exec(self.mapToGlobal(self.rect().bottomLeft()))
