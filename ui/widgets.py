"""
Small shared widgets and helpers.

The app doesn't use popup dialogs: confirmations, errors, and notices are
shown in a NoticeBar inside the window.
"""

from typing import Callable, List, Optional, Tuple

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QTableWidgetItem, QTreeWidgetItem, QVBoxLayout,
)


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


# kind -> (accent colour, background tint)
_KINDS = {
    "info": ("#2196f3", "rgba(33, 150, 243, 0.14)"),
    "question": ("#2196f3", "rgba(33, 150, 243, 0.14)"),
    "warning": ("#f0a020", "rgba(240, 160, 32, 0.16)"),
    "error": ("#f44336", "rgba(244, 67, 54, 0.16)"),
    "success": ("#4caf50", "rgba(76, 175, 80, 0.16)"),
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
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.label, 1)
        self._buttons = QHBoxLayout()
        layout.addLayout(self._buttons)
        self.hide()

    def show_notice(self, text: str, kind: str = "info",
                    actions: Optional[List[Action]] = None, dismiss: Optional[str] = "OK"):
        """
        actions: (label, callback) pairs; the first is the main action.
        dismiss: label of a button that just hides the bar, or None for none.
        """
        accent, tint = _KINDS.get(kind, _KINDS["info"])
        self.setStyleSheet(
            f"QFrame#NoticeBar {{ background: {tint}; border-left: 4px solid {accent};"
            " border-radius: 4px; }")
        self.label.setText(text)
        while self._buttons.count():
            widget = self._buttons.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        for i, (label, callback) in enumerate(actions or []):
            button = QPushButton(label)
            button.setDefault(i == 0)
            button.clicked.connect(lambda _=False, cb=callback: (self.hide(), cb()))
            self._buttons.addWidget(button)
        if dismiss:
            button = QPushButton(dismiss)
            button.clicked.connect(self.hide)
            self._buttons.addWidget(button)
        self.show()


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
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("color: rgba(128, 128, 128, 0.35);")
        layout.addSpacing(6)
        layout.addWidget(line)
    layout.setProperty("has_sections", True)
    heading = QLabel(title)
    heading.setStyleSheet("font-size: 17px; font-weight: 600; margin-top: 4px;")
    layout.addWidget(heading)
    if subtitle:
        sub = QLabel(subtitle)
        sub.setWordWrap(True)
        sub.setStyleSheet("color: gray;")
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
