"""
SD Cards & Drives page: add a card (or external drive) to download to, give
it a name and folders, choose it again later, or forget it. Shown inside
the main window (no popups).

Each card has its own ROMs and BIOS folders, optional ES-DE folders, and
its own platform folder names. Nothing here changes this computer's
folders in Settings.
"""

from pathlib import Path
from typing import Dict, List, Optional

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QScrollArea, QStackedWidget, QTabWidget, QVBoxLayout, QWidget,
)

from app_info import APP_NAME
from config.cards import clean_relative, local_name, new_card, relative_to_card
from i18n import tr
from ui.destinations import Destinations
from ui.download_manager import DownloadManager
from ui.downloads_panel import format_size
from ui.platform_folders import PlatformFoldersTable
from ui.theme import theme
from ui.widgets import (
    NoticeBar, align_labels, button_text, page_header, section, wide_line_edit,
)
from utils import volumes
from utils.esde import MEDIA_TYPES
from utils.volumes import Volume


def _hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setProperty("role", "hint")
    return label


def _scrolling(widget: QWidget) -> QScrollArea:
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setWidget(widget)
    return scroll


def _volume_details(volume: Volume) -> str:
    parts = [str(volume.mount)]
    if volume.filesystem:
        parts.append(volume.filesystem)
    if volume.total:
        parts.append(format_size(volume.total))
    free = volumes.free_space(volume.mount)
    if free is not None:
        parts.append(tr("{size} free", size=format_size(free)))
    return " · ".join(parts)


class CardRow(QFrame):
    """One card or drive in the list: icon, name and details, with its buttons underneath"""

    def __init__(self, icon: str, name: str, lines: List[str], parent=None):
        super().__init__(parent)
        self.setObjectName("CardRow")
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 12, 12, 12)
        row.setSpacing(12)
        picture = QLabel()
        picture.setFixedSize(26, 26)
        picture.setPixmap(theme.icon(icon).pixmap(
            QSize(26, 26), self.devicePixelRatioF()))
        row.addWidget(picture, 0, Qt.AlignmentFlag.AlignTop)
        column = QVBoxLayout()
        column.setSpacing(2)
        title_row = QHBoxLayout()
        title = QLabel(name)
        title.setFont(theme.font(15, 600))
        title_row.addWidget(title, 1)
        self.badges = QHBoxLayout()
        title_row.addLayout(self.badges)
        column.addLayout(title_row)
        for line in lines:
            label = QLabel(line)
            label.setWordWrap(True)
            label.setProperty("role", "muted")
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            column.addWidget(label)
        self.buttons = QHBoxLayout()
        self.buttons.setSpacing(6)
        self.buttons.setContentsMargins(0, 6, 0, 0)
        self.buttons.addStretch()
        column.addLayout(self.buttons)
        row.addLayout(column, 1)

    def add_button(self, text: str, callback, icon: str = "", accent: bool = False,
                   tip: str = "") -> QPushButton:
        button = QPushButton(button_text((" " + text) if icon else text))
        if icon:
            button.setIcon(theme.icon(icon, "on_accent" if accent else "text"))
            button.setIconSize(QSize(16, 16))
        button.setProperty("accent", accent)
        button.setAutoDefault(False)
        button.setToolTip(tip)
        button.clicked.connect(callback)
        self.buttons.insertWidget(self.buttons.count() - 1, button)
        return button

    def add_badge(self, text: str, icon: str = "circle-check"):
        picture = QLabel()
        picture.setPixmap(theme.icon(icon).pixmap(QSize(16, 16), self.devicePixelRatioF()))
        self.badges.addWidget(picture, 0, Qt.AlignmentFlag.AlignVCenter)
        self.badges.addSpacing(6)
        label = QLabel(text)
        label.setFont(theme.font(13, 600))
        self.badges.addWidget(label, 0, Qt.AlignmentFlag.AlignVCenter)


class CardEditor(QWidget):
    """A card's name, folders and platform folders. Emits done(card id or "") when it closes."""

    done = pyqtSignal(str)

    def __init__(self, destinations: Destinations, parent=None):
        super().__init__(parent)
        self.destinations = destinations
        self.card: Dict = {}
        self.adding = False
        self.mount: Optional[Path] = None
        self._fields: Dict[str, QLineEdit] = {}
        self._browse: Dict[str, QPushButton] = {}
        self._prefixes: List[QLabel] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 20, 32, 20)
        layout.setSpacing(12)
        header = page_header(layout, "")
        self.title = header.title_label
        cancel = QPushButton(tr("Cancel"))
        cancel.clicked.connect(lambda: self.done.emit(""))
        header.addWidget(cancel)
        save = QPushButton(tr("Save"))
        save.setDefault(True)
        save.clicked.connect(self._save)
        header.addWidget(save)
        self.notice = NoticeBar()
        layout.addWidget(self.notice)

        self.tabs = QTabWidget()
        folders = QWidget()
        column = QVBoxLayout(folders)
        column.setContentsMargins(0, 16, 0, 0)
        column.setSpacing(12)
        forms = []

        form = section(column, tr("SD Card or Drive"))
        forms.append(form)
        self.name_edit = wide_line_edit(QLineEdit())
        self.name_edit.setPlaceholderText(tr("e.g. Retroid Pocket 5"))
        form.addRow(tr("Name:"), self.name_edit)
        self.drive_label = QLabel()
        self.drive_label.setWordWrap(True)
        self.drive_label.setProperty("role", "muted")
        form.addRow(tr("Drive:"), self.drive_label)

        form = section(column, tr("Library"), tr(
            "Folders on the card. They're created on the first download if they "
            "aren't there yet."))
        forms.append(form)
        form.addRow(tr("ROMs folder:"), self._path_row("roms_folder", "roms"))
        form.addRow("", _hint(tr(
            "Games go in a subfolder per system, named the way ES-DE expects "
            "(e.g. roms/gc, roms/ps2). If the handheld uses other names, change "
            "them in the Platform Folders tab above.")))
        form.addRow(tr("BIOS folder:"), self._path_row("bios_folder", "bios"))
        form.addRow("", _hint(tr(
            "Laid out like RetroArch's System folder, with the subfolders emulators "
            "need, e.g. dc/ for Flycast. GameCube BIOS files also go in "
            "GC/<region>/IPL.bin for standalone Dolphin.")))

        form = section(column, "ES-DE", tr(
            "Optional. Leave both folders empty to copy only games and BIOS files."))
        forms.append(form)
        form.addRow(tr("Media folder:"), self._path_row("media_folder", "ES-DE/downloaded_media"))
        form.addRow(tr("Gamelists folder:"), self._path_row("gamelists_folder", "ES-DE/gamelists"))
        media_box = QWidget()
        grid = QGridLayout(media_box)
        grid.setContentsMargins(0, 0, 0, 0)
        self._media_checks: Dict[str, QCheckBox] = {}
        for i, (folder, label) in enumerate(MEDIA_TYPES):
            check = QCheckBox(tr(label))
            self._media_checks[folder] = check
            grid.addWidget(check, i // 3, i % 3)
        form.addRow(tr("Download:"), media_box)
        form.addRow("", _hint(tr("Artwork RomM has for each game. Videos and manuals can be large.")))

        if volumes.IS_MAC:
            form = section(column, tr("macOS Files"))
            forms.append(form)
            form.addRow("", _hint(tr(
                "{app} deletes the ._ files macOS makes for everything it writes to the "
                "card, and turns Spotlight off for it. When you're done, use Clean & Eject "
                "to delete the rest (.DS_Store, .fseventsd, …) and eject the card. Only "
                ".Spotlight-V100 stays, because macOS doesn't let apps delete it; like "
                "every name starting with a dot, it's hidden on Linux and Android. macOS "
                "makes .fseventsd again each time the card is plugged into a Mac.",
                app=APP_NAME)))
        align_labels(forms)
        column.addStretch()
        self.tabs.addTab(_scrolling(folders), tr("Folders"))

        self.platform_table = PlatformFoldersTable()
        self.platform_table.refresh_requested.connect(self._fetch_platforms)
        self._fields["roms_folder"].textChanged.connect(
            lambda _t: self.platform_table.set_roms_folder(self._roms_path()))
        self.tabs.addTab(self.platform_table, tr("Platform Folders"))
        layout.addWidget(self.tabs, 1)

    def _path_row(self, key: str, placeholder: str) -> QWidget:
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        prefix = QLabel()
        prefix.setProperty("role", "muted")
        self._prefixes.append(prefix)
        h.addWidget(prefix)
        edit = QLineEdit()
        edit.setMinimumWidth(300)
        edit.setPlaceholderText(placeholder)
        edit.textChanged.connect(edit.setToolTip)
        h.addWidget(edit, 1)
        browse = QPushButton(tr("Browse…"))
        browse.clicked.connect(lambda: self._browse_for(key))
        h.addWidget(browse)
        self._fields[key] = edit
        self._browse[key] = browse
        return row

    # Opening

    FOLDERS_TAB, PLATFORMS_TAB = 0, 1

    def open(self, card: Dict, adding: bool, platforms: Optional[List[dict]], tab: int = 0):
        self.card = dict(card)
        self.adding = adding
        volume = self.destinations.volume_for(card)
        self.mount = volume.mount if volume else None
        self.notice.hide()
        self.tabs.setCurrentIndex(tab)
        name = card.get("name") or ""
        self.title.setText(tr("Add “{name}”", name=name) if adding else tr("Edit “{name}”", name=name))
        self.name_edit.setText(name)
        if volume is not None:
            self.drive_label.setText(f"{volume.name} — {_volume_details(volume)}")
        else:
            self.drive_label.setText(tr("Not connected (last seen as “{name}”). Connect it to "
                                        "browse its folders.", name=card.get("volume_name") or "?"))
        prefix = (volume.name if volume else card.get("volume_name") or "") + " /"
        for label in self._prefixes:
            label.setText(prefix)
        for key, edit in self._fields.items():
            edit.setText(card.get(key) or "")
            self._browse[key].setEnabled(volume is not None)
        chosen = set(card.get("media_types") or [])
        for folder, check in self._media_checks.items():
            check.setChecked(folder in chosen)
        self.platform_table.set_roms_folder(self._roms_path(), rescan=True)
        overrides = card.get("platform_folders") or {}
        if platforms:
            self.platform_table.set_platforms(platforms, overrides)
        else:
            self._fetch_platforms()
        self.name_edit.setFocus()

    def _fetch_platforms(self):
        settings = self.destinations.settings
        if not settings.server_url or not settings.api_key:
            self.platform_table.show_problem(tr("Connect to your RomM server in Settings first."))
            return
        self.platform_table.fetch(settings.server_url, settings.api_key,
                                  self.card.get("platform_folders") or {})

    def _roms_path(self) -> str:
        relative = clean_relative(self._fields["roms_folder"].text())
        return str(self.mount / relative) if self.mount and relative else ""

    def _browse_for(self, key: str):
        if self.mount is None:
            return
        relative = clean_relative(self._fields[key].text())
        start = self.mount / relative if relative and (self.mount / relative).is_dir() else self.mount
        folder = QFileDialog.getExistingDirectory(self, tr("Choose a folder on the card"), str(start))
        if not folder:
            return
        relative = relative_to_card(folder, self.mount)
        if relative is None:
            self.notice.show_notice(tr("That folder isn't on “{name}”. Choose a folder on the card.",
                                       name=self.name_edit.text().strip() or "?"), "error")
            return
        if not relative:
            self.notice.show_notice(tr("Choose a folder inside the card, not the card itself."), "error")
            return
        self.notice.hide()
        self._fields[key].setText(relative)

    # Saving

    def _save(self):
        name = self.name_edit.text().strip()
        if not name:
            self.notice.show_notice(tr("Give the card a name."), "error")
            self.name_edit.setFocus()
            return
        folders = {}
        for key, edit in self._fields.items():
            text = edit.text().strip()
            folders[key] = clean_relative(text)
            if text and not folders[key]:
                self.tabs.setCurrentIndex(0)
                self.notice.show_notice(tr("“{folder}” isn't a folder on the card. Use a path such "
                                           "as roms or ES-DE/gamelists.", folder=text), "error")
                edit.setFocus()
                return
        for key, label in (("roms_folder", tr("Choose a ROMs folder.")),
                           ("bios_folder", tr("Choose a BIOS folder."))):
            if not folders[key]:
                self.tabs.setCurrentIndex(0)
                self.notice.show_notice(label, "error")
                self._fields[key].setFocus()
                return
        card = dict(self.card)
        card.update(folders)
        card["name"] = name
        card["media_types"] = [f for f, c in self._media_checks.items() if c.isChecked()]
        card["platform_folders"] = self.platform_table.overrides()
        self.destinations.save_card(card)
        self.done.emit(card["id"])


class CardsPage(QWidget):
    """The saved cards, connected cards not added yet, and the card editor"""

    closed = pyqtSignal()
    clean_eject_requested = pyqtSignal(str)  # card id
    show_downloads = pyqtSignal()

    def __init__(self, destinations: Destinations, manager: DownloadManager, parent=None):
        super().__init__(parent)
        self.destinations = destinations
        self.manager = manager
        self._platforms: Optional[List[dict]] = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        outer.addWidget(self.stack)

        # The list
        list_page = QWidget()
        layout = QVBoxLayout(list_page)
        layout.setContentsMargins(32, 20, 32, 20)
        layout.setSpacing(12)
        header = page_header(layout, tr("SD Cards & Drives"))
        done = QPushButton(tr("Done"))
        done.clicked.connect(self.closed.emit)
        header.addWidget(done)
        self.notice = NoticeBar()
        layout.addWidget(self.notice)

        content = QWidget()
        column = QVBoxLayout(content)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(10)
        intro = QLabel(tr(
            "Download games and BIOS files straight to an SD card or external drive, e.g. to "
            "set up a handheld. Each card has its own folders and platform folder names; "
            "{local}'s folders in Settings aren't changed. Choose where downloads go under "
            "Download To in the sidebar.", local=local_name()))
        intro.setWordWrap(True)
        intro.setProperty("role", "muted")
        column.addWidget(intro)

        column.addSpacing(8)
        heading = QLabel(tr("Your Cards and Drives"))
        heading.setProperty("role", "section")
        column.addWidget(heading)
        self.saved_box = QVBoxLayout()
        self.saved_box.setSpacing(8)
        column.addLayout(self.saved_box)

        column.addSpacing(8)
        heading = QLabel(tr("Connected, Not Added Yet"))
        heading.setProperty("role", "section")
        column.addWidget(heading)
        self.new_box = QVBoxLayout()
        self.new_box.setSpacing(8)
        column.addLayout(self.new_box)

        if volumes.IS_MAC:
            column.addSpacing(8)
            column.addWidget(_hint(tr(
                "Clean & Eject deletes the hidden files macOS leaves on a card (.DS_Store, "
                "._ files, .fseventsd, .Trashes and __MACOSX folders), then ejects it. Games, "
                "BIOS files and everything else on the card stay as they are.")))
        column.addStretch()
        layout.addWidget(_scrolling(content), 1)
        self.stack.addWidget(list_page)

        # The editor
        self.editor = CardEditor(destinations)
        self.editor.done.connect(self._on_editor_done)
        self.stack.addWidget(self.editor)

        destinations.volumes_changed.connect(self._refresh_if_listing)
        destinations.changed.connect(self._refresh_if_listing)

    def set_platforms(self, platforms: Optional[List[dict]]):
        """RomM's platforms, for the Platform Directory Mapping tab"""
        self._platforms = platforms or None

    # The list

    def show_list(self):
        self.stack.setCurrentIndex(0)
        self.refresh()

    def _refresh_if_listing(self):
        if self.stack.currentIndex() == 0:
            self.refresh()

    @staticmethod
    def _clear(box: QVBoxLayout):
        while box.count():
            item = box.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

    def refresh(self):
        self._clear(self.saved_box)
        self._clear(self.new_box)
        current = self.destinations.current_id()

        cards = self.destinations.settings.cards
        for card in cards:
            volume = self.destinations.volume_for(card)
            folders = tr("ROMs: {roms} · BIOS: {bios}", roms=card.get("roms_folder") or "—",
                         bios=card.get("bios_folder") or "—")
            if card.get("media_folder") or card.get("gamelists_folder"):
                folders += " · " + tr("with ES-DE artwork and details")
            if volume is not None:
                lines = [_volume_details(volume), folders]
            else:
                lines = [tr("Not connected (last seen as “{name}”)",
                            name=card.get("volume_name") or "?"), folders]
            row = CardRow("sd-card", card.get("name") or "?", lines)
            if card["id"] == current:
                row.add_badge(tr("Downloading here"))
            else:
                row.add_button(tr("Download Here"), lambda _=False, c=card["id"]:
                               self.destinations.set_current(c))
            row.add_button(tr("Folders…"), lambda _=False, c=card: self._edit(c), "pencil")
            row.add_button(tr("Platform Folders…"), lambda _=False, c=card:
                           self._edit(c, CardEditor.PLATFORMS_TAB), "folder",
                           tip=tr("Which folder on the card each RomM platform downloads into"))
            if volume is not None:
                row.add_button(tr("Clean & Eject"), lambda _=False, c=card["id"]:
                               self.clean_eject_requested.emit(c), "eject",
                               tip=tr("Deletes the hidden files macOS leaves on the card "
                                      "(.DS_Store, ._ files, .fseventsd, .Trashes), then "
                                      "ejects it. Games and BIOS files aren't touched."))
            row.add_button(tr("Forget"), lambda _=False, c=card: self._confirm_forget(c), "trash")
            self.saved_box.addWidget(row)
        if not cards:
            self.saved_box.addWidget(_hint(tr("None yet. Insert an SD card or connect a drive, "
                                              "then add it below.")))

        new = self.destinations.new_volumes()
        for volume in new:
            row = CardRow("sd-card", volume.name, [_volume_details(volume)])
            row.add_button(tr("Add…"), lambda _=False, v=volume: self.add(v), "plus")
            self.new_box.addWidget(row)
        if not new:
            self.new_box.addWidget(_hint(tr(
                "Insert an SD card or connect a drive and it shows up here.")))

    def _confirm_forget(self, card: dict):
        name = card.get("name") or "?"
        if self.manager.has_active_for(card["id"]):
            self.notice.show_notice(
                tr("Downloads to “{name}” haven't finished. Wait for them or cancel them "
                   "first.", name=name), "warning",
                actions=[(tr("Show Downloads"), self.show_downloads.emit)])
            return
        text = tr("<b>Forget “{name}”?</b> {app} stops listing it and forgets its folders. "
                  "Nothing on the card is deleted, and you can add it again later.",
                  name=name.replace("<", "&lt;"), app=APP_NAME)
        self.notice.show_notice(text, "question", actions=[
            (tr("Forget"), lambda: self._forget(card))], dismiss=tr("Cancel"))

    def _forget(self, card: dict):
        self.destinations.forget_card(card["id"])
        self.notice.show_notice(tr("Forgot “{name}”.", name=card.get("name") or "?"),
                                "success", timeout_ms=4000)

    # Adding and editing

    def add(self, volume: Optional[Volume] = None):
        """
        Add a card: volume's, or the only one connected and not added yet.
        Shows the list when it isn't clear which one.
        """
        if volume is None:
            new = self.destinations.new_volumes()
            if len(new) != 1:
                self.show_list()
                if not new:
                    self.notice.show_notice(tr(
                        "Insert an SD card or connect a drive. It shows up here, "
                        "ready to add."), "info")
                return
            volume = new[0]
        card = new_card(self.destinations.settings.new_card_id(), volume)
        self.notice.hide()
        self.editor.open(card, adding=True, platforms=self._platforms)
        self.stack.setCurrentIndex(1)

    def _edit(self, card: dict, tab: int = CardEditor.FOLDERS_TAB):
        self.notice.hide()
        self.editor.open(card, adding=False, platforms=self._platforms, tab=tab)
        self.stack.setCurrentIndex(1)

    def _on_editor_done(self, card_id: str):
        adding = self.editor.adding
        self.show_list()
        if not card_id:
            return
        name = (self.destinations.settings.card(card_id) or {}).get("name") or "?"
        if adding:
            self.destinations.set_current(card_id)
            self.notice.show_notice(tr("Added “{name}”. Downloads now go to it.", name=name),
                                    "success", actions=[(tr("Back to Library"), self.closed.emit)])
        else:
            self.notice.show_notice(tr("Saved “{name}”.", name=name), "success", timeout_ms=4000)

    def editing(self) -> bool:
        return self.stack.currentIndex() == 1

