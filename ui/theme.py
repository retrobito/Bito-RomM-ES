"""
The app's look: three brand colours, the Recursive typeface, and one icon set.

    red    #BB4C41  highlights (selection, main buttons, badges)
    brown  #333332  background in dark mode, text in light mode
    cream  #F4ECD8  text in dark mode, background in light mode

Every other shade is a mix of these. By default the app follows the system's
light or dark setting and switches live when it changes; the Theme setting
can also pin it to dark or light (theme.set_mode).

Widgets style themselves with properties the stylesheet below knows about,
rather than hard-coded colours, so they follow the theme:

    label.setProperty("role", "muted")       # secondary text
    button.setProperty("accent", True)       # red main-action button
    theme.icon("download")                   # icon in the current text colour
"""

import sys
import tempfile
from pathlib import Path
from typing import Dict, Optional

from PyQt6.QtCore import QEvent, QObject, QRect, QSize, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor, QFont, QFontDatabase, QGuiApplication, QIcon, QIconEngine, QPainter, QPalette,
    QPixmap,
)
from PyQt6.QtWidgets import QAbstractScrollArea, QApplication, QComboBox, QWidget

from ui import icons

RED = "#BB4C41"
BROWN = "#333332"
CREAM = "#F4ECD8"

FONT_FAMILY = "Recursive Sans Linear Static"
LOGO_FAMILY = "Recursive Sans Casual Static"
FONT_SIZE = 13


def mix(a: str, b: str, amount_a: float) -> str:
    """amount_a of colour a, the rest b"""
    ca, cb = QColor(a), QColor(b)
    t = amount_a
    return QColor(
        round(ca.red() * t + cb.red() * (1 - t)),
        round(ca.green() * t + cb.green() * (1 - t)),
        round(ca.blue() * t + cb.blue() * (1 - t)),
    ).name()


def rgba(color: str, alpha: float) -> str:
    c = QColor(color)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha:.3f})"


def _tokens(dark: bool) -> Dict[str, str]:
    bg, fg = (BROWN, CREAM) if dark else (CREAM, BROWN)
    shade = (lambda amount: mix(fg, bg, amount))  # a little of the text colour on the background
    return {
        "bg": bg,
        "text": fg,
        "sidebar": mix("#000000", BROWN, 0.16) if dark else shade(0.05),
        "panel": mix("#000000", BROWN, 0.10) if dark else shade(0.035),
        "surface": shade(0.06 if dark else 0.045),
        "drawer": mix("#000000", BROWN, 0.24) if dark else shade(0.09),
        "hover": shade(0.10 if dark else 0.08),
        "pressed": shade(0.16 if dark else 0.13),
        "border": shade(0.14 if dark else 0.16),
        "muted": shade(0.62 if dark else 0.66),
        "disabled": shade(0.36 if dark else 0.38),
        "accent": RED,
        "accent_hover": mix(CREAM, RED, 0.12),
        "accent_pressed": mix("#000000", RED, 0.15),
        "on_accent": CREAM,
        "selected": mix(RED, bg, 0.24 if dark else 0.16),
        "selected_hover": mix(RED, bg, 0.30 if dark else 0.22),
    }


def _assets_dir() -> Path:
    bundled = getattr(sys, "_MEIPASS", None)
    if bundled:
        return Path(bundled) / "assets"
    return Path(__file__).resolve().parent.parent / "assets"


def load_fonts() -> None:
    for path in sorted((_assets_dir() / "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(path))


class _IconEngine(QIconEngine):
    """Draws a named icon in a theme colour, looked up each time it's painted"""

    def __init__(self, name: str, role: str):
        super().__init__()
        self.name = name
        self.role = role

    def _color(self, mode: QIcon.Mode) -> str:
        if mode == QIcon.Mode.Disabled:
            return theme.color("disabled")
        if mode == QIcon.Mode.Selected and self.role == "text":
            return theme.color("text")
        return theme.color(self.role)

    def paint(self, painter: QPainter, rect: QRect, mode, state):
        ratio = painter.device().devicePixelRatioF() if painter.device() else 1.0
        size = min(rect.width(), rect.height())
        pixmap = icons.render(self.name, self._color(mode), size, ratio)
        x = rect.x() + (rect.width() - size) // 2
        y = rect.y() + (rect.height() - size) // 2
        painter.drawPixmap(x, y, pixmap)

    def pixmap(self, size: QSize, mode, state) -> QPixmap:
        return self.scaledPixmap(size, mode, state, 1.0)

    def scaledPixmap(self, size: QSize, mode, state, scale: float) -> QPixmap:
        side = min(size.width(), size.height())
        return icons.render(self.name, self._color(mode), side, scale)

    def clone(self):
        return _IconEngine(self.name, self.role)

    def key(self):
        return "bito-svg"


class _WheelGuard(QObject):
    """
    A dropdown only changes when it's open: the mouse wheel or trackpad over
    a closed one scrolls whatever it's in (page, table) instead.
    """

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Wheel and isinstance(obj, QComboBox):
            area = obj.parentWidget()
            while area is not None and not isinstance(area, QAbstractScrollArea):
                area = area.parentWidget()
            if area is not None:
                horizontal = abs(event.angleDelta().x()) > abs(event.angleDelta().y())
                bar = area.horizontalScrollBar() if horizontal else area.verticalScrollBar()
                QApplication.sendEvent(bar, event)
            return True  # never let the closed dropdown see it
        return False


class Theme(QObject):
    """The current colours; emits changed when switching between light and dark"""

    changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.dark = True
        self.mode = "auto"  # auto (follow the system), dark, or light
        self.tokens = _tokens(True)
        self._images = Path(tempfile.mkdtemp(prefix="bito-romm-es-theme-"))
        self._app: Optional[QApplication] = None
        self._applied: Optional[bool] = None  # the scheme last applied to the app

    # Lookups

    def color(self, role: str) -> str:
        return self.tokens.get(role, role)

    def qcolor(self, role: str) -> QColor:
        return QColor(self.color(role))

    def icon(self, name: str, role: str = "text") -> QIcon:
        """An icon from the app's set, drawn in a theme colour (text, muted, accent, on_accent)"""
        return QIcon(_IconEngine(name, role))

    def font(self, size: float = FONT_SIZE, weight: int = 400, family: str = FONT_FAMILY) -> QFont:
        font = QFont(family)
        font.setPointSizeF(size)
        font.setWeight(QFont.Weight(weight))
        return font

    # Applying

    def setup(self, app: QApplication) -> None:
        self._app = app
        self._wheel_guard = _WheelGuard(self)
        app.installEventFilter(self._wheel_guard)
        load_fonts()
        app.setStyle("Fusion")  # draws everything from the palette and stylesheet below
        app.setFont(self.font())
        hints = QGuiApplication.styleHints()
        hints.colorSchemeChanged.connect(lambda _scheme: self.apply())
        self.apply()

    def set_mode(self, mode: str) -> None:
        """auto follows the system; dark or light keeps the app in that mode"""
        if mode not in ("auto", "dark", "light"):
            mode = "auto"
        if mode == self.mode:
            return
        self.mode = mode
        hints = QGuiApplication.styleHints()
        if hasattr(hints, "setColorScheme"):
            # Qt 6.8+: also switches native parts (macOS title bar, menus).
            # Emits colorSchemeChanged when the result differs, which applies.
            hints.setColorScheme({
                "dark": Qt.ColorScheme.Dark,
                "light": Qt.ColorScheme.Light,
            }.get(mode, Qt.ColorScheme.Unknown))
        self.apply()

    def apply(self) -> None:
        if self.mode == "auto":
            scheme = QGuiApplication.styleHints().colorScheme()
            dark = scheme != Qt.ColorScheme.Light
        else:
            dark = self.mode == "dark"
        if dark == self._applied:
            return  # already showing this scheme
        self.dark = dark
        self.tokens = _tokens(self.dark)
        app = self._app
        if app is None:
            return
        self._applied = dark
        app.setPalette(self._palette())
        app.setStyleSheet(self._stylesheet())
        for widget in app.allWidgets():
            widget.update()
        self.changed.emit()

    def _palette(self) -> QPalette:
        t = self.tokens
        p = QPalette()
        role = QPalette.ColorRole
        group = QPalette.ColorGroup
        for g in (group.Active, group.Inactive):
            p.setColor(g, role.Window, QColor(t["bg"]))
            p.setColor(g, role.WindowText, QColor(t["text"]))
            p.setColor(g, role.Base, QColor(t["bg"]))
            p.setColor(g, role.AlternateBase, QColor(t["surface"]))
            p.setColor(g, role.Text, QColor(t["text"]))
            p.setColor(g, role.Button, QColor(t["surface"]))
            p.setColor(g, role.ButtonText, QColor(t["text"]))
            p.setColor(g, role.BrightText, QColor(t["on_accent"]))
            p.setColor(g, role.Highlight, QColor(t["accent"]))
            p.setColor(g, role.HighlightedText, QColor(t["on_accent"]))
            p.setColor(g, role.PlaceholderText, QColor(t["muted"]))
            p.setColor(g, role.ToolTipBase, QColor(t["panel"]))
            p.setColor(g, role.ToolTipText, QColor(t["text"]))
            p.setColor(g, role.Link, QColor(t["accent"]))
            p.setColor(g, role.LinkVisited, QColor(t["accent"]))
            p.setColor(g, role.Light, QColor(t["hover"]))
            p.setColor(g, role.Midlight, QColor(t["surface"]))
            p.setColor(g, role.Mid, QColor(t["border"]))
            p.setColor(g, role.Dark, QColor(t["border"]))
            p.setColor(g, role.Shadow, QColor(t["sidebar"]))
        for r in (role.WindowText, role.Text, role.ButtonText):
            p.setColor(group.Disabled, r, QColor(t["disabled"]))
        p.setColor(group.Disabled, role.Window, QColor(t["bg"]))
        p.setColor(group.Disabled, role.Base, QColor(t["bg"]))
        p.setColor(group.Disabled, role.Button, QColor(t["surface"]))
        p.setColor(group.Disabled, role.Highlight, QColor(t["border"]))
        return p

    def _image(self, name: str, role: str) -> str:
        """An icon written to disk for the stylesheet, at 1x and 2x"""
        color = self.color(role)
        base = self._images / f"{name}-{color.lstrip('#')}"
        for ratio, suffix in ((1, ""), (2, "@2x")):
            path = base.with_name(base.name + suffix + ".png")
            if not path.exists():
                pixmap = icons.render(name, color, 12, ratio, stroke_width=2.5)
                pixmap.save(str(path))
        return base.with_name(base.name + ".png").as_posix()

    def _stylesheet(self) -> str:
        t = self.tokens
        chevron = self._image("chevron-down", "muted")
        branch_closed = self._image("chevron-right", "muted")
        branch_open = self._image("chevron-down", "muted")
        check = self._image("check", "on_accent")
        return f"""
* {{
    font-family: "{FONT_FAMILY}";
}}
QWidget {{
    color: {t['text']};
    selection-background-color: {t['accent']};
    selection-color: {t['on_accent']};
}}
QMainWindow, QStackedWidget, QScrollArea, QScrollArea > QWidget > QWidget {{
    background: {t['bg']};
}}
QToolTip {{
    background: {t['panel']};
    color: {t['text']};
    border: 1px solid {t['border']};
    padding: 4px 6px;
}}

/* Text roles */
QLabel[role="muted"] {{ color: {t['muted']}; }}
QLabel[role="hint"] {{ color: {t['muted']}; font-size: 11px; }}
QLabel[role="caption"] {{
    color: {t['muted']}; font-size: 11px; font-weight: 600; letter-spacing: 2px;
}}
QLabel[role="title"] {{ font-size: 46px; font-weight: 300; }}
QLabel[role="platform-title"] {{ font-size: 46px; font-weight: 700; }}
QLabel[role="page-title"] {{ font-size: 30px; font-weight: 300; }}
QLabel[role="section"] {{ font-size: 17px; font-weight: 600; }}
QLabel[role="accent"] {{ color: {t['accent']}; }}
QLabel[role="logo"] {{
    font-family: "{LOGO_FAMILY}"; font-size: 22px; font-weight: 900;
}}
QLabel[role="kbd"] {{
    color: {t['muted']}; background: {t['surface']}; border: 1px solid {t['border']};
    border-radius: 4px; padding: 1px 5px; font-size: 11px;
}}
QFrame[role="divider"] {{
    background: {t['border']}; border: none; min-height: 1px; max-height: 1px;
}}

/* Buttons */
QPushButton {{
    background: {t['surface']};
    border: 1px solid {t['border']};
    border-radius: 7px;
    padding: 6px 14px;
    min-height: 18px;
}}
QPushButton:hover {{ background: {t['hover']}; }}
QPushButton:pressed, QPushButton:checked {{ background: {t['pressed']}; }}
QPushButton:disabled {{ color: {t['disabled']}; background: {t['bg']}; }}
QPushButton:default, QPushButton[accent="true"] {{
    background: {t['accent']};
    border: 1px solid {t['accent']};
    color: {t['on_accent']};
    font-weight: 600;
}}
QPushButton:default:hover, QPushButton[accent="true"]:hover {{
    background: {t['accent_hover']}; border-color: {t['accent_hover']};
}}
QPushButton:default:pressed, QPushButton[accent="true"]:pressed {{
    background: {t['accent_pressed']}; border-color: {t['accent_pressed']};
}}
QPushButton:default:disabled, QPushButton[accent="true"]:disabled {{
    background: {t['surface']}; border-color: {t['border']}; color: {t['disabled']};
}}
QPushButton[split="main"] {{
    border-top-right-radius: 0; border-bottom-right-radius: 0;
    padding: 8px 16px; font-size: 14px;
}}
QPushButton[split="menu"] {{
    border-top-left-radius: 0; border-bottom-left-radius: 0;
    padding: 8px 10px;
}}
QPushButton::menu-indicator, QToolButton::menu-indicator {{ image: none; width: 0; }}

/* Flat buttons: top bar, sidebar, sort, close */
QToolButton {{
    background: transparent;
    border: none;
    border-radius: 7px;
    padding: 6px 10px;
}}
QToolButton:hover {{ background: {t['hover']}; }}
QToolButton:pressed {{ background: {t['pressed']}; }}
QToolButton:disabled {{ color: {t['disabled']}; }}
QToolButton:checked {{ background: {t['selected']}; }}
QToolButton:checked:hover {{ background: {t['selected_hover']}; }}
QPushButton[nav="true"] {{
    background: transparent;
    border: none;
    border-left: 3px solid transparent;
    border-radius: 7px;
    padding: 9px 12px;
    font-size: 15px;
    text-align: left;
}}
QPushButton[nav="true"]:hover {{ background: {t['hover']}; }}
QPushButton[nav="true"]:checked {{
    background: {t['selected']};
    border-left: 3px solid {t['accent']};
    font-weight: 600;
}}
QPushButton[nav="true"]:checked:hover {{ background: {t['selected_hover']}; }}
QPushButton[nav="true"][small="true"] {{ font-size: 14px; padding: 7px 12px; }}

/* Segmented control: a row of checkable buttons joined together */
QPushButton[segment] {{ border-radius: 0; padding: 6px 18px; margin: 0; }}
QPushButton[segment="first"] {{ border-top-left-radius: 7px; border-bottom-left-radius: 7px; }}
QPushButton[segment="last"] {{ border-top-right-radius: 7px; border-bottom-right-radius: 7px; }}
QPushButton[segment="middle"], QPushButton[segment="last"] {{ border-left: none; }}
QPushButton[segment]:checked {{ background: {t['selected']}; font-weight: 600; }}
QPushButton[segment]:checked:hover {{ background: {t['selected_hover']}; }}

/* Sidebar */
QWidget#Sidebar {{ background: {t['sidebar']}; }}
QWidget#Sidebar QLabel[role="count"] {{ color: {t['muted']}; font-size: 12px; }}
QListWidget#LibraryList {{
    background: transparent;
    border: none;
    outline: none;
    font-size: 14px;
}}
QListWidget#LibraryList::item {{
    padding: 5px 9px;
    border-left: 3px solid transparent;
    border-radius: 5px;
    margin-right: 6px;
}}
QListWidget#LibraryList::item:hover {{ background: {t['hover']}; }}
QListWidget#LibraryList::item:selected {{
    background: {t['selected']};
    border-left: 3px solid {t['accent']};
    color: {t['text']};
}}

/* Top bar */
QWidget#TopBar {{ background: {t['bg']}; border-bottom: 1px solid {t['border']}; }}
QToolButton[topnav="true"] {{ font-size: 14px; padding: 7px 12px; }}
QFrame#SearchField {{
    background: {t['surface']};
    border: 1px solid {t['border']};
    border-radius: 9px;
}}
QFrame#SearchField[focused="true"] {{ border-color: {t['accent']}; }}
QFrame#SearchField QLineEdit {{
    background: transparent; border: none; padding: 0; font-size: 14px;
}}

/* Inputs */
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit, QTextEdit {{
    background: {t['surface']};
    border: 1px solid {t['border']};
    border-radius: 7px;
    padding: 5px 8px;
    selection-background-color: {t['accent']};
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{
    border-color: {t['accent']};
}}
QLineEdit:disabled, QComboBox:disabled {{ color: {t['disabled']}; }}
QComboBox {{ padding-right: 26px; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ image: url("{chevron}"); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{
    background: {t['panel']}; border: 1px solid {t['border']}; outline: none;
    selection-background-color: {t['selected']}; selection-color: {t['text']};
}}
QCheckBox, QRadioButton {{ spacing: 8px; }}
QCheckBox::indicator {{
    width: 16px; height: 16px; border-radius: 4px;
    border: 1px solid {t['muted']}; background: {t['surface']};
}}
QCheckBox::indicator:checked {{
    background: {t['accent']}; border-color: {t['accent']}; image: url("{check}");
}}
QCheckBox::indicator:disabled {{ border-color: {t['disabled']}; }}

/* Lists, trees, tables */
QTreeView, QTreeWidget, QTableView, QTableWidget, QListView {{
    background: {t['bg']};
    alternate-background-color: {t['surface']};
    border: 1px solid {t['border']};
    border-radius: 8px;
    outline: none;
    gridline-color: {t['border']};
}}
QTreeView::item, QTableView::item, QListView::item {{ padding: 4px 2px; }}
QTreeView::item:hover, QTableView::item:hover, QListView::item:hover {{
    background: {t['hover']};
}}
QTreeView::item:selected, QTableView::item:selected, QListView::item:selected {{
    background: {t['selected']}; color: {t['text']};
}}
QTreeView::branch {{ background: transparent; }}
QTreeView::branch:has-children:closed {{ image: url("{branch_closed}"); }}
QTreeView::branch:has-children:open {{ image: url("{branch_open}"); }}
QHeaderView {{ background: transparent; border: none; }}
QHeaderView::section {{
    background: {t['bg']};
    color: {t['muted']};
    border: none;
    border-bottom: 1px solid {t['border']};
    padding: 6px 8px;
    font-size: 11px;
    font-weight: 600;
}}
QTableCornerButton::section {{ background: {t['bg']}; border: none; }}

/* Tabs */
QTabWidget::pane {{ border: none; border-top: 1px solid {t['border']}; top: -1px; }}
QTabBar::tab {{
    background: transparent;
    color: {t['muted']};
    border: none;
    border-bottom: 2px solid transparent;
    padding: 8px 14px;
    font-size: 14px;
}}
QTabBar::tab:hover {{ color: {t['text']}; }}
QTabBar::tab:selected {{ color: {t['text']}; border-bottom: 2px solid {t['accent']}; font-weight: 600; }}

/* Progress */
QProgressBar {{
    background: {t['surface']};
    border: 1px solid {t['border']};
    border-radius: 6px;
    text-align: center;
    min-height: 14px;
    font-size: 11px;
}}
QProgressBar::chunk {{ background: {t['accent']}; border-radius: 5px; }}

/* Scroll bars */
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle {{ background: {t['border']}; border-radius: 3px; }}
QScrollBar::handle:hover {{ background: {t['muted']}; }}
QScrollBar::handle:vertical {{ min-height: 30px; }}
QScrollBar::handle:horizontal {{ min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* Menus */
QMenu {{
    background: {t['panel']};
    border: 1px solid {t['border']};
    border-radius: 8px;
    padding: 5px;
}}
QMenu::item {{ padding: 6px 22px 6px 12px; border-radius: 5px; }}
QMenu::item:selected {{ background: {t['selected']}; }}
QMenu::item:disabled {{ color: {t['disabled']}; }}
QMenu::separator {{ height: 1px; background: {t['border']}; margin: 4px 6px; }}
QMenu::icon {{ padding-left: 8px; }}

/* Splitters and docks */
QSplitter::handle {{ background: {t['border']}; }}
QSplitter::handle:horizontal {{ width: 1px; }}
QSplitter::handle:vertical {{ height: 1px; }}
QDockWidget {{ titlebar-close-icon: none; }}
QDockWidget::title {{
    background: {t['panel']};
    border-top: 1px solid {t['border']};
    padding: 8px 14px;
    text-align: left;
}}

/* Notices */
QFrame#NoticeBar {{
    background: {t['surface']};
    border: 1px solid {t['border']};
    border-left: 3px solid {t['muted']};
    border-radius: 8px;
}}
QFrame#NoticeBar[kind="error"], QFrame#NoticeBar[kind="warning"],
QFrame#NoticeBar[kind="question"] {{
    background: {rgba(t['accent'], 0.14)};
    border-color: {rgba(t['accent'], 0.45)};
    border-left: 3px solid {t['accent']};
}}
QFrame#NoticeBar QLabel {{ background: transparent; }}

/* Download destination: the sidebar picker */
QFrame#DestinationPicker {{
    background: {t['surface']};
    border: 1px solid {t['border']};
    border-radius: 8px;
}}
QFrame#DestinationPicker:hover {{ background: {t['hover']}; }}
QFrame#DestinationPicker QLabel {{ background: transparent; border: none; }}
QFrame#CardRow {{
    background: {t['surface']};
    border: 1px solid {t['border']};
    border-radius: 8px;
}}
QFrame#CardRow QLabel {{ background: transparent; }}

/* Game detail panel */
QFrame#GameDetail {{
    background: {t['drawer']};
    border: none;
    border-top: 3px solid {t['accent']};
}}
QLabel#DetailCover {{ background: {t['bg']}; border-radius: 6px; color: {t['muted']}; }}
"""


theme = Theme()


def repolish(widget: QWidget) -> None:
    """Re-apply the stylesheet after changing a property it depends on"""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


def divider() -> QWidget:
    from PyQt6.QtWidgets import QFrame
    line = QFrame()
    line.setProperty("role", "divider")
    line.setFixedHeight(1)
    return line
