"""
Small shared widgets and helpers.

The app doesn't use popup dialogs: confirmations, errors, and notices are
shown in a NoticeBar inside the window.
"""

from typing import Callable, List, Optional, Tuple

from PyQt6.QtCore import QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QButtonGroup, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QTableWidgetItem, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ui.theme import RED, divider, repolish, theme
from i18n import tr


def button_text(text: str) -> str:
    """text for a button or menu, where "&" would otherwise mark a keyboard shortcut"""
    return text.replace("&", "&&")


def set_text_color(item, column: Optional[int], color: Optional[str]) -> None:
    """
    Set an item's text colour, or go back to the normal text colour when
    color is None. (Setting QColor() instead would draw black text, which
    is unreadable in dark mode.)
    """
    value = QColor(color) if color else None
    if isinstance(item, QTreeWidgetItem):
        item.setData(column, Qt.ItemDataRole.ForegroundRole, value)
    elif isinstance(item, QTableWidgetItem):
        item.setData(Qt.ItemDataRole.ForegroundRole, value)


def set_item_icon(item, column: Optional[int], icon: Optional[str], role: str = "text") -> None:
    """Show one of the app's icons (or none) in a tree or table item"""
    from PyQt6.QtGui import QIcon
    value = theme.icon(icon, role) if icon else QIcon()
    if isinstance(item, QTreeWidgetItem):
        item.setIcon(column, value)
    elif isinstance(item, QTableWidgetItem):
        item.setIcon(value)


class StatusText(QWidget):
    """A line of status text with an optional icon in front"""

    ICON_SIZE = 16

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        # The icon box is one text line tall, so the icon sits centred on
        # the first line, even when the text wraps
        self.icon = QLabel()
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon.hide()
        layout.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.label, 1)
        self._icon = None
        theme.changed.connect(self._update_icon)

    def text(self) -> str:
        return self.label.text()

    def setText(self, text: str) -> None:
        self.set_status(text)

    def set_status(self, text: str, icon: Optional[str] = None, role: str = "text") -> None:
        """role: the colour of the icon and text: text, muted, or accent"""
        self.label.setText(text)
        self.label.setProperty("role", None if role == "text" else role)
        repolish(self.label)
        self._icon = (icon, role) if icon else None
        self._update_icon()

    def _update_icon(self):
        if self._icon is None:
            self.icon.hide()
            return
        name, role = self._icon
        self.icon.setFixedSize(self.ICON_SIZE, max(self.ICON_SIZE, self.label.fontMetrics().height()))
        self.icon.setPixmap(theme.icon(name, role).pixmap(QSize(self.ICON_SIZE, self.ICON_SIZE), self.devicePixelRatioF()))
        self.icon.show()


# Status colours for list items. Only the red stays the same in light and
# dark mode; "normal" text is None, so it follows the theme.
ERROR_COLOR = RED
ACTIVE_COLOR = RED

# kind -> (icon, icon colour role)
_KINDS = {
    "info": ("info", "muted"),
    "question": ("help", "accent"),
    "warning": ("warning", "accent"),
    "error": ("warning", "accent"),
    "success": ("circle-check", "text"),
}

Action = Tuple[str, Callable[[], None]]


class NoticeBar(QFrame):
    """
    A message strip inside the window, with optional action buttons.
    Hidden until show_notice() is called; any button hides it again.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("NoticeBar")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 8, 8)
        layout.setSpacing(10)
        self.icon = QLabel()
        self.icon.setFixedSize(18, 18)
        layout.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        self._kind = "info"
        theme.changed.connect(self._update_icon)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.label, 1)
        self._buttons = QHBoxLayout()
        layout.addLayout(self._buttons)
        self.hide()

    def show_notice(self, text: str, kind: str = "info",
                    actions: Optional[List[Action]] = None, dismiss: Optional[str] = "",
                    timeout_ms: int = 0):
        """
        actions: (label, callback) pairs; the first is the main action.
        dismiss: label of a button that just hides the bar ("" for OK), or None for none.
        timeout_ms: hide the bar by itself after this long (0: stay until dismissed).
        """
        self._kind = kind if kind in _KINDS else "info"
        self.setProperty("kind", self._kind)
        repolish(self)
        self._update_icon()
        self.label.setText(text)
        while self._buttons.count():
            widget = self._buttons.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        for i, (label, callback) in enumerate(actions or []):
            button = QPushButton(button_text(label))
            button.setProperty("accent", i == 0)
            button.setAutoDefault(False)
            button.clicked.connect(lambda _=False, cb=callback: (self.hide(), cb()))
            self._buttons.addWidget(button)
        if dismiss is not None:
            button = QPushButton(dismiss or tr("OK"))
            button.setAutoDefault(False)
            button.clicked.connect(self.hide)
            self._buttons.addWidget(button)
        if timeout_ms:
            self._timer.start(timeout_ms)
        else:
            self._timer.stop()
        self.show()

    def _update_icon(self):
        name, role = _KINDS[self._kind]
        self.icon.setPixmap(theme.icon(name, role).pixmap(QSize(18, 18), self.devicePixelRatioF()))


def page_header(layout: QVBoxLayout, title: str) -> QHBoxLayout:
    """
    A page's large title with a line under it, added to layout. Returns the
    title's row, so buttons can be added on the right.
    """
    row = QHBoxLayout()
    row.setSpacing(8)
    label = QLabel(title)
    label.setProperty("role", "title")
    row.addWidget(label)
    row.addStretch()
    layout.addLayout(row)
    layout.addSpacing(6)
    layout.addWidget(divider())
    layout.addSpacing(6)
    row.title_label = label
    return row


# Text boxes are at least this wide, so a typical folder path is readable
FIELD_MIN_WIDTH = 460


def wide_form(form: QFormLayout) -> QFormLayout:
    """
    Let fields fill the available width. (The macOS style otherwise keeps
    them at their small default size, so paths get cut off.)
    """
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    form.setHorizontalSpacing(12)
    form.setVerticalSpacing(8)
    return form


def wide_line_edit(edit: QLineEdit) -> QLineEdit:
    """A text box wide enough to show a path, with the full text as a tooltip"""
    edit.setMinimumWidth(FIELD_MIN_WIDTH)
    edit.textChanged.connect(edit.setToolTip)
    return edit


def section(layout: QVBoxLayout, title: str, subtitle: str = "") -> QFormLayout:
    """
    Add a section with a large heading (e.g. "ES-DE", "RetroArch") to layout,
    and return the form for its fields.
    """
    if layout.property("has_sections"):
        layout.addSpacing(10)
        layout.addWidget(divider())
        layout.addSpacing(6)
    layout.setProperty("has_sections", True)
    heading = QLabel(title)
    heading.setProperty("role", "section")
    layout.addWidget(heading)
    if subtitle:
        sub = QLabel(subtitle)
        sub.setWordWrap(True)
        sub.setProperty("role", "muted")
        layout.addWidget(sub)
    form = wide_form(QFormLayout())
    form.setContentsMargins(0, 4, 0, 0)
    layout.addLayout(form)
    return form


def align_labels(forms) -> None:
    """Give several forms the same label column width, so their fields line up"""
    labels = []
    for form in forms:
        for row in range(form.rowCount()):
            item = form.itemAt(row, QFormLayout.ItemRole.LabelRole)
            if item is not None and item.widget() is not None:
                labels.append(item.widget())
    width = max((label.sizeHint().width() for label in labels), default=0)
    for label in labels:
        label.setMinimumWidth(width)
        if isinstance(label, QLabel):
            label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)


class SegmentedControl(QWidget):
    """A row of joined buttons, exactly one of them chosen. Emits changed(key)."""

    changed = pyqtSignal(str)

    def __init__(self, options: List[Tuple[str, str]], parent=None):
        """options: (key, label) pairs, in order"""
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self._group = QButtonGroup(self)
        self._buttons = {}
        for i, (key, label) in enumerate(options):
            button = QPushButton(label)
            button.setCheckable(True)
            button.setAutoDefault(False)
            position = "first" if i == 0 else "last" if i == len(options) - 1 else "middle"
            button.setProperty("segment", position)
            button.clicked.connect(lambda _checked, k=key: self.changed.emit(k))
            self._group.addButton(button)
            self._buttons[key] = button
            layout.addWidget(button)
        layout.addStretch()

    def value(self) -> str:
        for key, button in self._buttons.items():
            if button.isChecked():
                return key
        return ""

    def set_value(self, key: str) -> None:
        """Choose an option without emitting changed"""
        button = self._buttons.get(key)
        if button is not None:
            button.setChecked(True)
