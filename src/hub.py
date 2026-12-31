"""The Desktop Pets window: a steady place to manage the pet shop, sidebar on the left, one page per topic.

The tray pop-up is quick but fragile on Windows (focus, clicks outside); this is an ordinary window that
stays until you close it. It drives the same Shop and Catalogue as the pop-up, so both always agree.
New pages go in Hub.PAGES. Imports nothing from pets.py: that module runs as __main__.
"""
import platform
import random
import re
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QEvent, QObject, QPoint, QPointF, QRectF, QSettings, QSize, Qt, QTime, QTimer, QUrl
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QFontDatabase, QGuiApplication, QIcon, QKeySequence,
                           QLinearGradient, QShortcut,
                           QPainter, QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QComboBox, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QSizePolicy,
                               QStackedWidget, QStyledItemDelegate, QToolButton, QVBoxLayout, QWidget)
from shiboken6 import isValid

from catalogue import ANIMS, FRAMES, BadSheet, CatalogueError, clean_name, say, title_of
from exercises import EXERCISES
from focus import LENGTHS
from market import MarketError, origin
from pet_file import is_pet_file, load as load_pet_file
from pet_life import PACES, SCREEN_FPS
from sheet_prompt import AI_TOOLS, BASE, prefills, sheet_prompt, tool_url
from shop import FamilyError
from version import __version__


# ---------------------------------------------------------------- shop work shared with the pop-up
def rename_pet(shop, catalogue, old, text):
    """Returns an error message, or None when done."""
    try:
        entry = catalogue.rename(old, text)
    except CatalogueError as e:
        return say(e)
    shop.rename(old, entry.name, entry.species)
    return None


def remove_pet(shop, catalogue, name):
    """Brings the pet home, then sends it to the Trash. Returns an error message, or None when done."""
    if shop.is_out(name):
        shop.toggle(name)
    try:
        catalogue.remove(name)
    except CatalogueError as e:
        return say(e)
    shop.remove(name)
    return None


PET_IMAGES = "*.png *.webp *.jpg *.jpeg"


def unpack_any(catalogue, market, path):
    """A sprite sheet or a pet file as a new arrival. Raises BadSheet or MarketError; see why_not()."""
    if is_pet_file(path):
        return load_pet_file(path, catalogue, market.creator_id if market else "")
    return catalogue.unpack(path)


def why_not(e):
    """What to tell the user when unpack_any() failed."""
    return f"Couldn't cut frames from it: {e.reason}" if isinstance(e, BadSheet) else str(e)


def species_choices(shop):
    """For a "pick one you have, or type a new one" species box: shown title (lower case) -> species name."""
    return {title_of(sp.name).lower(): sp.name for sp in shop.species()}


def chosen_species(shop, typed):
    """The species typed in such a box: one the shop has, a new one, or None (a species of its own)."""
    typed = typed.strip()
    return species_choices(shop).get(typed.lower()) or clean_name(typed) or None


def pets_line(n):
    return f"{n} pet{'s' * (n != 1)}"


# ---------------------------------------------------------------- look
ACCENT, ACCENT_INK = "#f0a35e", "#000000"
# Windows 11 (WinUI) dark: a Mica backdrop showing through, translucent layers and cards on it, 4 px controls
HUB_CSS = """
* { font-family: "Segoe UI Variable Text", "Segoe UI", "Helvetica Neue", Arial; font-size: 14px; color: #ffffff; }
QWidget#hub { background: $bg; }
QWidget#hub[mica="true"] { background: transparent; }
QPushButton { outline: none; }  /* FocusRing shows the focus instead */
QLabel#brand { font-size: 14px; font-weight: 600; }
QPushButton#nav {
    text-align: left; border: none; border-radius: 4px; padding: 9px 12px 9px 44px;
    background: transparent; color: #ffffff; font-size: 14px;
}
QPushButton#nav:hover { background: rgba(255, 255, 255, 15); }
QPushButton#nav:pressed { background: rgba(255, 255, 255, 10); color: #c5c5c5; }
QPushButton#nav:checked { background: rgba(255, 255, 255, 15); }
QFrame#content { background: $content; border: 1px solid $edge; border-radius: 8px; }
QFrame#group { background: $card; border: 1px solid $edge; border-radius: 8px; }
QFrame#group[link="true"]:hover { background: rgba(255, 255, 255, 21); }
QFrame#group[link="true"]:focus { border-color: ACCENT; }
QFrame#row { background: transparent; border: none; }
QFrame#row[lit="true"] { background: rgba(255, 255, 255, 13); border-left: 3px solid ACCENT; }
QFrame#line { background: $line; border: none; max-height: 1px; min-height: 1px; }
QLabel#heroTitle { font-family: "Segoe UI Variable Display", "Segoe UI"; font-size: 28px; font-weight: 600;
                   background: transparent; }
QLabel#heroSub { color: #e3d6c8; font-size: 14px; background: transparent; }
QLabel#section { font-size: 14px; font-weight: 600; padding-top: 6px; }
QLabel#species { font-size: 14px; font-weight: 600; }
QLabel#rowTitle { font-size: 14px; }
QLabel#pill { color: $sub; background: rgba(255, 235, 210, 20); border-radius: 8px; padding: 0 7px;
              font-size: 11px; font-weight: 600; }
QLabel#rowSub { color: $sub; font-size: 12px; }
QLabel#rowSub[error="true"] { color: #ff99a4; }
QLabel#empty { color: $sub; font-size: 14px; padding: 18px; }
QLabel#emptyTitle { font-size: 14px; font-weight: 600; }
QPushButton#primary {
    background: ACCENT; color: ACCENT_INK; border: 1px solid rgba(255, 255, 255, 20); border-radius: 4px;
    padding: 6px 16px; font-weight: 600;
}
QPushButton#primary:hover { background: #f3b37a; }
QPushButton#primary:pressed { background: #d99556; color: rgba(0, 0, 0, 160); }
QPushButton#primary:disabled { background: rgba(255, 255, 255, 40); color: rgba(255, 255, 255, 93); border-color: transparent; }
QPushButton#ghost, QPushButton#danger, QToolButton#icon {
    background: rgba(255, 255, 255, 15); border: 1px solid rgba(255, 255, 255, 18);
    border-bottom-color: rgba(255, 255, 255, 10); border-radius: 4px; padding: 5px 12px;
}
QToolButton#icon { padding: 4px 10px; font-size: 13px; }
QPushButton#ghost:hover, QPushButton#danger:hover, QToolButton#icon:hover { background: rgba(255, 255, 255, 21); }
QPushButton#ghost:pressed, QPushButton#danger:pressed, QToolButton#icon:pressed {
    background: rgba(255, 255, 255, 8); color: #c5c5c5;
}
QPushButton#danger { color: #ff99a4; }
QPushButton#ghost:disabled, QToolButton#icon:disabled { color: rgba(255, 255, 255, 93); }
QToolButton#icon[quiet="true"] { background: transparent; border-color: transparent; }
QToolButton#icon[armed="true"] { background: #c42b1c; border-color: #c42b1c; color: #ffffff; }
QPushButton#play:disabled { background: rgba(255, 255, 255, 6); }
QPushButton#play {
    background: rgba(255, 255, 255, 13); border: 1px solid rgba(0, 0, 0, 51); border-radius: 8px;
    padding: 16px 6px; font-size: 14px;
}
QPushButton#play:hover { background: rgba(255, 255, 255, 21); }
QPushButton#play:pressed { background: rgba(255, 255, 255, 8); color: #c5c5c5; }
QToolButton#seg {
    background: rgba(255, 255, 255, 15); border: 1px solid rgba(255, 255, 255, 18); padding: 5px 14px; border-radius: 0;
}
QToolButton#seg:hover { background: rgba(255, 255, 255, 21); }
QToolButton#seg:checked { background: ACCENT; color: ACCENT_INK; font-weight: 600; border-color: ACCENT; }
QToolButton#seg:disabled { background: rgba(255, 255, 255, 6); color: rgba(255, 255, 255, 93); }
QToolButton#seg:checked:disabled { background: rgba(255, 255, 255, 40); border-color: transparent; }
QToolButton#action {
    background: rgba(255, 255, 255, 15); border: 1px solid rgba(255, 255, 255, 18); border-radius: 4px; padding: 5px 4px;
}
QToolButton#action:hover { background: rgba(255, 255, 255, 21); }
QToolButton#action:checked { background: ACCENT; border-color: ACCENT; color: ACCENT_INK; font-weight: 600; }
QToolButton#chip {
    background: rgba(255, 255, 255, 15); border: 1px solid rgba(255, 255, 255, 18); border-radius: 4px;
    padding: 4px 10px 4px 4px; color: #ffffff;
}
QToolButton#chip:hover { background: rgba(255, 255, 255, 21); }
QToolButton#chip:checked { background: ACCENT; border-color: ACCENT; color: ACCENT_INK; font-weight: 600; }
QLabel#chipSpecies { color: #c5c5c5; font-size: 12px; font-weight: 600; padding-top: 6px; }
QPushButton#link { background: transparent; border: none; padding: 0; color: #f3b37a; font-size: 12px; text-align: left; }
QPushButton#link:hover { color: ACCENT; text-decoration: underline; }
QLineEdit, QComboBox {
    background: rgba(255, 255, 255, 15); border: 1px solid rgba(255, 255, 255, 18);
    border-bottom: 1px solid rgba(255, 255, 255, 140); border-radius: 4px; padding: 5px 10px;
    selection-background-color: ACCENT; selection-color: ACCENT_INK;
}
QLineEdit:hover, QComboBox:hover { background: rgba(255, 255, 255, 21); }
QLineEdit:focus, QComboBox:focus { background: #1f1f1f; border-bottom: 2px solid ACCENT; }
/* 0: a list under the box on every system; the Mac's own menu would cover the box and ignore these colours */
QComboBox { combobox-popup: 0; padding-right: 26px; }
QComboBox::drop-down { border: none; background: transparent; width: 26px; }
QComboBox::down-arrow { image: url("CHEVRON"); width: 10px; height: 6px; }
QComboBox QAbstractItemView {
    background: $menu; border: 1px solid rgba(255, 255, 255, 30); border-radius: 8px; padding: 4px; outline: none;
}
QComboBox QAbstractItemView::item { min-height: 28px; padding: 0 6px; border-radius: 4px; color: #ffffff; }
QComboBox QAbstractItemView::item:hover, QComboBox QAbstractItemView::item:selected {
    background: ACCENT; color: ACCENT_INK;
}
QFrame#status { background: $card; border: 1px solid $edge; border-radius: 8px; }
QLabel#statusText { color: $sub; }
/* Settings, after OhMyGame's: a title, then groups of a heading and a card of rows */
QLabel#settingsTitle { font-family: "Segoe UI Variable Display", "Segoe UI"; font-size: 28px; font-weight: 600; }
QLabel#settingsSub { color: $sub; font-size: 14px; }
QLabel#groupTitle { font-size: 14px; font-weight: 600; }
QLabel#groupSub { color: $sub; font-size: 12px; }
QLabel#navHeading { color: #9d9d9d; font-size: 12px; font-weight: 600; padding: 0 12px 2px 12px; }
QFrame#row[link="true"]:hover, QFrame#row[link="true"]:focus { background: rgba(255, 255, 255, 10); }
QLabel#note { background: rgba(255, 255, 255, 10); border-radius: 8px; padding: 8px 12px; color: $sub; font-size: 12px; }
QLabel#note[tone="success"] { background: rgba(108, 203, 95, 30); color: #6ccb5f; }
QLabel#mark { background: transparent; }
QToolTip { background: #2c2c2c; color: #ffffff; border: 1px solid rgba(0, 0, 0, 51); padding: 4px 8px; }
QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 6px; margin: 4px 2px 4px 0; }
QScrollBar::handle:vertical { background: rgba(255, 255, 255, 110); border-radius: 2px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
""".replace("ACCENT_INK", ACCENT_INK).replace("ACCENT", ACCENT).replace(
    "CHEVRON", (BASE / "assets" / "chevron_light.svg").as_posix())

# The colours behind the window (Settings → Appearance):
# name -> (title, hint, $tokens in HUB_CSS, preview colours: sidebar, panel, lines, text box)
PALETTES = {
    "neutral": ("Neutral", "Plain greys", {
        "$bg": "#202020", "$content": "rgba(58, 58, 58, 77)", "$card": "rgba(255, 255, 255, 13)",
        "$edge": "rgba(0, 0, 0, 51)", "$line": "rgba(0, 0, 0, 60)", "$sub": "#c5c5c5", "$menu": "#2c2c2c"},
        ("#1c1c1c", "#2a2a2a", "#555555", "#353535")),
    "warm": ("Warm", "Cosy browns, like the shop", {
        "$bg": "#221c17", "$content": "rgba(74, 58, 44, 90)", "$card": "rgba(255, 230, 200, 15)",
        "$edge": "rgba(0, 0, 0, 64)", "$line": "rgba(0, 0, 0, 70)", "$sub": "#d6c6b4", "$menu": "#3b3027"},
        ("#211b16", "#30271f", "#5e4f42", "#3b3027")),
    "contrast": ("High contrast", "Layers pushed further apart", {
        "$bg": "#101010", "$content": "rgba(20, 20, 20, 200)", "$card": "rgba(255, 255, 255, 26)",
        "$edge": "rgba(255, 255, 255, 46)", "$line": "rgba(255, 255, 255, 40)", "$sub": "#ececec", "$menu": "#2c2c2c"},
        ("#080808", "#1f1f1f", "#7a7a7a", "#2c2c2c")),
}
DEFAULT_PALETTE = "warm"  # matches the shop-front banners; used until someone picks one in Settings
ZOOMS = (0.9, 1.0, 1.1, 1.25)  # text size, Settings → Appearance; Ctrl + / Ctrl - / Ctrl 0 in the window


def hub_css(palette=DEFAULT_PALETTE, zoom=1.0):
    css = HUB_CSS
    for token, value in PALETTES.get(palette, PALETTES[DEFAULT_PALETTE])[2].items():
        css = css.replace(token, value)
    return re.sub(r"font-size: (\d+)px", lambda m: f"font-size: {round(int(m.group(1)) * zoom)}px", css)


def label(text, name, **kw):
    return QLabel(text, objectName=name, **kw)


def plain(text, name, **kw):
    """A label that never reads its text as rich text."""
    w = label("", name, **kw)
    w.setTextFormat(Qt.PlainText)
    w.setText(text)
    return w


def button(text, name, slot, kind=QPushButton):
    b = kind(objectName=name, text=text)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(slot)
    return b


class DropDown(QComboBox):
    """A box whose list looks like the window's and opens under it, on every system. Left to itself, a Mac puts its
    own menu over the box, narrower than it and in a white frame."""

    GAP = 4

    def __init__(self, **kw):
        super().__init__(**kw)
        self.setItemDelegate(QStyledItemDelegate(self))  # the default one ignores the style sheet's items
        menu = self.view().window()
        menu.setWindowFlags(Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        menu.setAttribute(Qt.WA_TranslucentBackground)

    def showPopup(self):
        super().showPopup()
        menu = self.view().window()
        menu.setFixedWidth(self.width())
        top = self.mapToGlobal(QPoint(0, 0))
        y = top.y() + self.height() + self.GAP
        if y + menu.height() > self.screen().availableGeometry().bottom():  # no room under the box: above it
            y = top.y() - menu.height() - self.GAP
        menu.move(top.x(), y)


# Segoe Fluent Icons (Windows 11; Segoe MDL2 Assets on Windows 10): the glyphs Windows' own apps use.
# Elsewhere, an emoji stands in.
GLYPHS = {"pets": ("\uEB51", "🐶"), "families": ("\uE716", "🏠"), "add": ("\uE710", "＋"), "play": ("\uE7FC", "🧶"),
          "settings": ("\uE713", "⚙"), "rename": ("\uE70F", "✎"), "remove": ("\uE74D", "🗑"),
          "members": ("\uE716", "🐾"), "list": ("\uE9D5", "📝"),
          "home": ("\uE80F", "⌂"), "general": ("\uE713", "⚙"), "appearance": ("\uE790", "🎨"), "about": ("\uE946", "ℹ"), "back": ("\uE72B", "←"),
          "market": ("\uE719", "🛍"), "friends": ("\uE8FA", "👋"), "share": ("\uE72D", "↗"),
          "website": ("\uE774", "🌐"), "code": ("\uE943", "</>"), "issue": ("\uEBE8", "🐞"), "changelog": ("\uE81C", "🕘"), "copy": ("\uE8C8", "⧉")}
_icon_font = []


def icon_font():
    if not _icon_font:
        have = set(QFontDatabase.families())
        _icon_font.append(next((f for f in ("Segoe Fluent Icons", "Segoe MDL2 Assets") if f in have), None))
    return _icon_font[0]


def glyph_icon(name, size=16, color="#ffffff"):
    dpr = 2
    pm = QPixmap(size * dpr, size * dpr)
    pm.fill(Qt.transparent)
    qp = QPainter(pm)
    font = QFont(icon_font())
    font.setPixelSize(size * dpr)
    qp.setFont(font)
    qp.setPen(QColor(color))
    qp.drawText(pm.rect(), Qt.AlignCenter, GLYPHS[name][0])
    qp.end()
    pm.setDevicePixelRatio(dpr)
    return QIcon(pm)


def show(b, icon, text=""):
    """A tool button's icon (by GLYPHS name, or None) and text."""
    b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
    b.setIconSize(QSize(14, 14))
    if icon and icon_font():
        b.setIcon(glyph_icon(icon))
        b.setText(f" {text}" if text else "")  # a breath between icon and text
    else:
        b.setIcon(QIcon())
        b.setText(f"{GLYPHS[icon][1]}  {text}".strip() if icon else text)


def repolish(w):
    w.style().unpolish(w)
    w.style().polish(w)


def tell(line, text, error=False):
    """A status line under a form or a page."""
    line.setProperty("error", error)
    repolish(line)
    line.setText(text)
    line.setVisible(bool(text))


def armed(b, question, then):
    """A button that asks first: the first click shows `question`, a second one within 4 s runs then()."""
    text = b.text()
    calm = QTimer(b, singleShot=True, interval=4000)
    calm.timeout.connect(lambda: b.setText(text))

    def click():
        if b.text() != question:
            b.setText(question)
            calm.start()
            return
        calm.stop()
        b.setEnabled(False)
        then()
    b.clicked.connect(click)


class Opens:
    """Mixed into a frame: a click anywhere on it but on its buttons, or Enter while it has the focus, runs opened()."""

    def make_link(self, name):
        self.setProperty("link", True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(name)

    def mousePressEvent(self, e):
        e.setAccepted(e.button() == Qt.LeftButton)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.opened()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.opened()
        else:
            super().keyPressEvent(e)


class QuietTools(QObject):
    """Keeps a row's icon buttons flat until the mouse is over the row, so a long list doesn't read as a wall of
    buttons. They are still there, and boxed again as soon as the row is under the mouse."""

    def __init__(self, row):
        super().__init__(row)
        row.installEventFilter(self)
        self.hush(row, True)

    @staticmethod
    def hush(row, on):
        for b in row.findChildren(QToolButton, "icon"):
            if b.property("quiet") != on:
                b.setProperty("quiet", on)
                repolish(b)

    def eventFilter(self, row, e):
        if e.type() in (QEvent.Enter, QEvent.Leave):
            # Not right now: Qt also sends these while it destroys a row under the mouse, and walking its half-deleted
            # children then crashes the app. A destroyed row takes this timer with it.
            on = e.type() == QEvent.Leave
            QTimer.singleShot(0, self, lambda: self.hush(self.parent(), on))
        return False


class FocusRing(QWidget):
    """Shows which button the keyboard is on: a light ring with a dark edge, so it stands out on every palette, on the
    accent colour and on the shop's cream."""

    def __init__(self, button):
        super().__init__(button)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.resize(button.size())
        button.installEventFilter(self)
        self.show()

    def eventFilter(self, button, e):
        if e.type() == QEvent.Resize:
            self.resize(button.size())
        return False

    def paintEvent(self, _):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        curve = 6 if self.height() > 24 else r.height() / 2  # a switch is round
        for width, color in ((4, "#3a2414"), (2, "#fff4de")):
            qp.setPen(QPen(QColor(color), width))
            qp.drawRoundedRect(r, curve, curve)


_ring = []  # the one shown, if any


def ring_focus(_, now):
    """For QApplication.focusChanged, in every window of the app. Only when the keyboard moved the focus: whoever
    clicks knows where they are."""
    ring = _ring.pop() if _ring else None
    if ring and isValid(ring):  # it goes with its button, when that is deleted
        ring.hide()
        ring.deleteLater()
    if isinstance(now, QAbstractButton) and now.window().testAttribute(Qt.WA_KeyboardFocusChange):
        _ring.append(FocusRing(now))


class Dot(QWidget):
    """A small status dot: green when out, a quiet brown when home."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(8, 8)
        self.on = False

    def set_on(self, on):
        if on != self.on:
            self.on = on
            self.update()

    def paintEvent(self, _):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        qp.setPen(Qt.NoPen)
        qp.setBrush(QColor("#8fd17f" if self.on else "#8a7866"))
        qp.drawEllipse(QRectF(1, 1, 6, 6))


class Switch(QAbstractButton):
    """An on/off switch, like a phone's."""

    def __init__(self, on=False, tip=""):
        super().__init__(checkable=True, checked=on, toolTip=tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(40, 20)

    def sizeHint(self):
        return QSize(40, 20)

    def paintEvent(self, _):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        qp.setOpacity(1.0 if self.isEnabled() else 0.4)
        hover = self.underMouse() and self.isEnabled()
        k = 14 if hover else 12  # the knob grows a little under the mouse, as on Windows
        if self.isChecked():
            qp.setPen(Qt.NoPen)
            qp.setBrush(QColor("#f3b37a" if hover else ACCENT))
            qp.drawRoundedRect(QRectF(0, 0, 40, 20), 10, 10)
            qp.setBrush(QColor("#000000"))
            qp.drawEllipse(QRectF(40 - 4 - k + (k - 12) / 2, (20 - k) / 2, k, k))
        else:
            qp.setPen(QPen(QColor(255, 255, 255, 154), 1))
            qp.setBrush(QColor(255, 255, 255, 15 if hover else 0))
            qp.drawRoundedRect(QRectF(0.5, 0.5, 39, 19), 9.5, 9.5)
            qp.setPen(Qt.NoPen)
            qp.setBrush(QColor(255, 255, 255, 205))
            qp.drawEllipse(QRectF(4 - (k - 12) / 2, (20 - k) / 2, k, k))

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)


def paw(qp, c, size, angle, color):
    """A paw print centred on c: a pad and four toes, turned by angle (degrees)."""
    qp.save()
    qp.translate(c)
    qp.rotate(angle)
    qp.scale(size / 10, size / 10)
    qp.setBrush(color)
    qp.drawEllipse(QRectF(-3.6, -0.6, 7.2, 5.6))
    for x, y, r in ((-4.6, -3.0, 1.5), (-1.7, -5.2, 1.6), (1.7, -5.2, 1.6), (4.6, -3.0, 1.5)):
        qp.drawEllipse(QPointF(x, y), r, r * 1.2)
    qp.restore()


def paw_pixmap(size=14, color=ACCENT):
    dpr = 2
    pm = QPixmap(size * dpr, size * dpr)
    pm.fill(Qt.transparent)
    qp = QPainter(pm)
    qp.setRenderHint(QPainter.Antialiasing)
    qp.setPen(Qt.NoPen)
    paw(qp, QPointF(pm.width() / 2, pm.height() * 0.58), pm.width() * 0.75, 0, QColor(color))
    qp.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def species_heading(title, n):
    """A species' heading on the Pets page: a little paw, its name, and how many pets it has."""
    head = QWidget()
    lay = QHBoxLayout(head)
    lay.setContentsMargins(2, 6, 0, 0)
    lay.setSpacing(8)
    mark = QLabel(fixedSize=QSize(14, 14))
    mark.setPixmap(paw_pixmap())
    lay.addWidget(mark, 0, Qt.AlignVCenter)
    lay.addWidget(label(title, "species"), 0, Qt.AlignVCenter)
    pill = label(str(n), "pill", alignment=Qt.AlignCenter)
    pill.setFixedHeight(18)
    pill.setMinimumWidth(22)
    lay.addWidget(pill, 0, Qt.AlignVCenter)
    lay.addStretch()
    return head


def brand_mark(size=28):
    """The app's mark in the sidebar: a dark paw on a rounded accent tile."""
    dpr = 2
    pm = QPixmap(size * dpr, size * dpr)
    pm.fill(Qt.transparent)
    qp = QPainter(pm)
    qp.setRenderHint(QPainter.Antialiasing)
    qp.setPen(Qt.NoPen)
    qp.setBrush(QColor(ACCENT))
    qp.drawRoundedRect(QRectF(pm.rect()), 8 * dpr, 8 * dpr)
    paw(qp, QPointF(pm.width() / 2, pm.height() * 0.56), pm.width() * 0.42, 0, QColor("#2a1a0e"))
    qp.end()
    pm.setDevicePixelRatio(dpr)
    return pm


def paw_spots(seed):
    """Where a shop front's wall has its paw prints: (x, y, size, angle), x and y from 0 to 1."""
    rnd = random.Random(seed)
    return [(rnd.random(), rnd.random(), rnd.uniform(9, 15), rnd.uniform(-35, 35)) for _ in range(14)]


def shop_front(qp, r, paws):
    """Paints a pet shop's front: a striped awning, a warm wall dotted with paw prints, a wooden shelf at its foot.
    Returns the shelf's rectangle."""
    frame = QPainterPath()
    frame.addRoundedRect(r, 8, 8)
    qp.setClipPath(frame)
    qp.setPen(Qt.NoPen)
    # the shop's wall, lit warm from the window
    wall = QLinearGradient(r.topLeft(), r.bottomRight())
    wall.setColorAt(0, QColor("#4a2c1a"))
    wall.setColorAt(0.55, QColor("#5c3722"))
    wall.setColorAt(1, QColor("#6e4128"))
    qp.fillRect(r, wall)
    for x, y, size, angle in paws:
        paw(qp, QPointF(r.left() + x * r.width(), r.top() + 26 + y * (r.height() - 40)), size, angle,
            QColor(255, 214, 170, 22))
    # the awning: cream and orange stripes, scalloped along its edge, with a soft shadow on the wall
    band, rad = Hero.AWNING, Hero.SCALLOP
    shade = QLinearGradient(0, r.top() + band, 0, r.top() + band + rad + 10)
    shade.setColorAt(0, QColor(0, 0, 0, 90))
    shade.setColorAt(1, QColor(0, 0, 0, 0))
    qp.fillRect(QRectF(r.left(), r.top() + band, r.width(), rad + 10), shade)
    stripe = 2 * rad
    i, x = 0, r.left()
    while x < r.right():
        qp.setBrush(QColor(ACCENT if i % 2 == 0 else "#fbe6cf"))
        qp.drawRect(QRectF(x, r.top(), stripe + 0.5, band + 1))
        qp.drawChord(QRectF(x, r.top() + band - rad, stripe, 2 * rad), 180 * 16, 180 * 16)
        i, x = i + 1, x + stripe
    qp.setBrush(QColor(255, 255, 255, 60))  # the awning's rolled top edge
    qp.drawRect(QRectF(r.left(), r.top(), r.width(), 3))
    # the wooden shelf at the foot, a lit edge on top and a darker lip below
    shelf = QRectF(r.left(), r.bottom() - Hero.SHELF, r.width(), Hero.SHELF)
    wood = QLinearGradient(shelf.topLeft(), shelf.bottomLeft())
    wood.setColorAt(0, QColor("#a0683c"))
    wood.setColorAt(1, QColor("#7a4b29"))
    qp.fillRect(shelf, wood)
    qp.fillRect(QRectF(shelf.left(), shelf.top(), shelf.width(), 2), QColor("#c48a55"))
    qp.setBrush(QColor(0, 0, 0, 35))
    for gx in range(int(shelf.left()) + 60, int(shelf.right()), 140):  # plank joints
        qp.drawRect(QRectF(gx, shelf.top() + 2, 1, shelf.height() - 2))
    qp.setClipping(False)
    qp.setPen(QColor("#3a2c20"))
    qp.setBrush(Qt.NoBrush)
    qp.drawPath(frame)
    return shelf


class Hero(QFrame):
    """A page's banner, a pet shop's front: a striped awning, a warm wall dotted with paw prints, the page's title,
    and pets walking along the shelf at its foot."""

    AWNING, SCALLOP, SHELF = 16, 11, 14  # awning band, its scallops' radius, the shelf the pets walk on
    TOP = 16 + AWNING + SCALLOP  # the title sits clear of the awning

    def __init__(self, title, sub=""):
        super().__init__()
        self.setMinimumHeight(130)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)  # as tall as its content, never more
        self.walkers = []
        self.paws = paw_spots(title)
        self.side = None
        lay = self.lay = QVBoxLayout(self)
        lay.setContentsMargins(26, self.TOP, 26, 20 + self.SHELF)
        lay.setSpacing(6)
        lay.addWidget(label(title, "heroTitle"))
        self.sub = label(sub, "heroSub", wordWrap=True)
        lay.addWidget(self.sub)
        lay.addStretch()
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        lay.addLayout(self.actions)

    def add_action(self, b):
        self.setMinimumHeight(180)  # room for the buttons and the pets walking beside them
        self.actions.addWidget(b)

    def finish_actions(self):
        self.actions.addStretch()

    def set_side(self, w):
        """A widget pinned to the banner's right, the title and actions kept clear of it.
        Call fit_side() when its size changes."""
        self.side = w
        w.setParent(self)
        self.fit_side()

    def fit_side(self):
        w = self.side
        room = w.width() + 26 + 24 if w and w.isVisibleTo(self) else 26
        self.lay.setContentsMargins(26, self.TOP, room, 20 + self.SHELF)
        if w and w.isVisibleTo(self):
            self.setMinimumHeight(max(180, w.height() + self.AWNING + self.SCALLOP + self.SHELF + 28))
        self.place_side()

    def place_side(self):
        if self.side:
            top, bottom = self.AWNING + self.SCALLOP, self.height() - self.SHELF
            self.side.move(self.width() - 26 - self.side.width(), top + (bottom - top - self.side.height()) // 2)

    def resizeEvent(self, e):
        self.place_side()
        super().resizeEvent(e)

    def set_walkers(self, pixmaps):
        self.walkers = pixmaps
        self.update()

    def paintEvent(self, _):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        shelf = shop_front(qp, r, self.paws)
        # pets walking in place along the shelf, bottom right
        x = r.right() - 24
        for pm in reversed(self.walkers):
            dpr = pm.devicePixelRatio()
            w, h = pm.width() / dpr, pm.height() / dpr
            x -= w
            if x < r.width() * 0.45:
                break
            qp.drawPixmap(QRectF(x, shelf.top() + 1 - h, w, h), pm, QRectF(pm.rect()))
            x -= 10


def empty_state(hub, title, text, action=None):
    """Nothing to show yet: one of the pets asleep, what's missing, and a way to get it."""
    box = group()
    row = QFrame(objectName="row")
    lay = QHBoxLayout(row)
    lay.setContentsMargins(18, 14, 16, 14)
    lay.setSpacing(16)
    pic = QLabel(fixedSize=QSize(72, 48), alignment=Qt.AlignHCenter | Qt.AlignBottom)
    names = hub.shop.names()
    if names:
        pic.setPixmap(hub.look(random.Random(title).choice(names), "sleep", 5, 64))
    else:
        pic.setPixmap(paw_pixmap(28))
    lay.addWidget(pic, 0, Qt.AlignVCenter)
    col = QVBoxLayout()
    col.setSpacing(2)
    col.addWidget(label(title, "emptyTitle"))
    col.addWidget(label(text, "rowSub", wordWrap=True))
    lay.addLayout(col, 1)
    if action:
        lay.addWidget(action, 0, Qt.AlignVCenter)
    add_row(box, row)
    box.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)  # as tall as its line, never stretched
    return box


def group():
    """A rounded box of rows separated by thin lines."""
    box = QFrame(objectName="group")
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    return box


def add_row(box, row):
    lay = box.layout()
    if lay.count():
        lay.addWidget(QFrame(objectName="line"))
    lay.addWidget(row)


class LinkRow(QFrame):
    """A whole row that is clickable, lit under the mouse."""

    def __init__(self, slot):
        super().__init__(objectName="row")
        self.slot = slot
        self.setProperty("link", True)
        self.setAttribute(Qt.WA_Hover)
        self.setCursor(Qt.PointingHandCursor)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.slot()
        super().mouseReleaseEvent(e)


def setting(title, sub, *controls, icon=None, link=None):
    """A row: title and hint on the left, its controls on the right. icon: a GLYPHS name drawn before the title;
    link: what clicking anywhere on the row does."""
    row = LinkRow(link) if link else QFrame(objectName="row")
    row.setMinimumHeight(56)
    lay = QHBoxLayout(row)
    lay.setContentsMargins(16, 12, 16, 12)
    lay.setSpacing(14)
    if icon:
        mark = QLabel(objectName="mark", fixedSize=QSize(28, 28), alignment=Qt.AlignCenter)
        if icon_font():
            mark.setPixmap(glyph_icon(icon, 16).pixmap(16, 16))
        else:
            mark.setText(GLYPHS[icon][1])
        lay.addWidget(mark, 0, Qt.AlignVCenter)
    col = QVBoxLayout()
    col.setSpacing(2)
    col.addWidget(label(title, "rowTitle"))
    if sub:
        col.addWidget(label(sub, "rowSub", wordWrap=True))
    lay.addLayout(col, 1)
    for c in controls:
        if isinstance(c, (Switch, QComboBox)):  # nothing written on them: a screen reader says the row's title
            c.setAccessibleName(title)
        lay.addWidget(c, 0, Qt.AlignVCenter)
    return row


def scrolling(inner):
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    area.setWidget(inner)
    return area


def page_body():
    body = QWidget()
    lay = QVBoxLayout(body)
    lay.setContentsMargins(24, 24, 24, 24)
    lay.setSpacing(12)
    return body, lay


class AnimSheet(QWidget):
    """Every animation of a pet (or a new arrival) playing side by side, 4 per line, each on a ground line and at
    the speed it plays on screen: to check a sprite sheet was cut well (a pet floating, sinking, clipped or facing
    left shows at a glance) and see how it will move. Runs its own clock while shown."""

    COLS, CELL_H, LABEL_H, PET_H = 4, 112, 24, 80

    def __init__(self, hub, speeds=True):
        """speeds: say how many frames a second each one plays."""
        super().__init__()
        self.hub, self.pet, self.speeds = hub, None, speeds
        self.clock = QElapsedTimer()
        self.clock.start()
        self.timer = QTimer(self, interval=33)
        self.timer.timeout.connect(self.update)
        self.setMinimumHeight(self.height_for())
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def height_for(self):
        lines = -(-len(ANIMS) // self.COLS)
        return lines * (self.CELL_H + self.LABEL_H) + (lines - 1) * 8

    def sizeHint(self):
        return QSize(4 * 150, self.height_for())

    def show_pet(self, pet):
        if pet is not self.pet:
            self.pet = pet
            self.clock.restart()
        self.update()

    def showEvent(self, e):
        self.timer.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self.timer.stop()
        super().hideEvent(e)

    def paintEvent(self, _):
        if self.pet is None:
            return
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        qp.setRenderHint(QPainter.SmoothPixmapTransform)
        gap = 8
        t = self.clock.elapsed() / 1000
        w = (self.width() - gap * (self.COLS - 1)) / self.COLS
        for n, anim in enumerate(ANIMS):
            col, line = n % self.COLS, n // self.COLS
            cell = QRectF(col * (w + gap), line * (self.CELL_H + self.LABEL_H + gap), w, self.CELL_H)
            qp.setPen(Qt.NoPen)
            qp.setBrush(QColor(0, 0, 0, 60))
            qp.drawRoundedRect(cell, 10, 10)
            ground = cell.bottom() - 14
            qp.setPen(QColor(255, 255, 255, 30))
            qp.drawLine(QPointF(cell.left() + 10, ground), QPointF(cell.right() - 10, ground))
            i = int(t * SCREEN_FPS[anim]) % FRAMES
            pm = self.hub.look(self.pet, anim, i, self.PET_H)
            if not pm.isNull():
                dpr = pm.devicePixelRatio()
                pw, ph = pm.width() / dpr, pm.height() / dpr
                if pw > cell.width() - 8:  # a wide pet: shrink to fit the cell
                    pw, ph = cell.width() - 8, ph * (cell.width() - 8) / pw
                qp.drawPixmap(QRectF(cell.center().x() - pw / 2, ground - ph, pw, ph), pm, QRectF(pm.rect()))
            qp.setPen(QColor("#c5c5c5"))
            qp.drawText(QRectF(cell.left(), cell.bottom() + 2, w, self.LABEL_H), Qt.AlignCenter,
                        f"{anim}  ·  {SCREEN_FPS[anim]} fps" if self.speeds else title_of(anim))


# ---------------------------------------------------------------- Pets page
class PetRow(Opens, QFrame):
    """One pet at a glance: how it looks now, its name, where it is, and a switch to let it out or bring it home.
    A click anywhere else opens its card, where everything about it is seen and changed."""

    def __init__(self, hub, pet):
        super().__init__(objectName="row")
        self.hub, self.pet = hub, pet
        self.make_link(f"{title_of(pet)}: open its card")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 8, 16, 8)
        lay.setSpacing(12)
        self.pic = QLabel(fixedSize=QSize(56, 48), alignment=Qt.AlignCenter)
        lay.addWidget(self.pic)
        col = QVBoxLayout()
        col.setSpacing(1)
        col.addWidget(label(title_of(pet), "rowTitle"))
        self.sub = label("", "rowSub", wordWrap=True)
        self.sub.setTextFormat(Qt.PlainText)  # may name a marketplace creator
        self.dot = Dot()
        status = QHBoxLayout()
        status.setSpacing(6)
        status.addWidget(self.dot, 0, Qt.AlignVCenter)
        status.addWidget(self.sub, 1)
        col.addLayout(status)
        lay.addLayout(col, 1)
        self.switch = Switch(tip="Out on screen / at home")
        self.switch.setAccessibleName(f"{title_of(pet)} out on screen")
        self.switch.toggled.connect(lambda _: hub.shop.toggle(pet))
        lay.addWidget(self.switch, 0, Qt.AlignVCenter)

    def opened(self):
        self.hub.open_card(self.pet)

    def show_state(self):
        out = self.hub.shop.is_out(self.pet)
        self.switch.blockSignals(True)
        self.switch.setChecked(out)
        self.switch.blockSignals(False)
        self.dot.set_on(out)
        where = "Out on screen" if out else "At home"
        if found := self.hub.origin(self.pet):
            theirs = found["creator"] != self.hub.market.creator_id
            where += f"  ·  by {found['by']}" if theirs else (
                "  ·  shared with friends" if found.get("private") else "  ·  on the marketplace")
        fams = self.hub.shop.families_of(self.pet)
        self.sub.setText(where + (f"  ·  in {', '.join(fams)}" if fams else ""))

    def tick(self, i):
        out = self.hub.shop.is_out(self.pet)
        self.pic.setPixmap(self.hub.look(self.pet, "walk", i, 40) if out else self.hub.look(self.pet, "sit", 5, 40, faded=True))


class PetsPage(QWidget):
    def __init__(self, hub):
        super().__init__()
        self.hub = hub
        body, self.lay = page_body()
        self.hero = Hero("Your pets")
        self.hero.add_action(button("Everyone out", "primary", lambda: hub.shop.set_all(True)))
        self.hero.add_action(button("All home", "ghost", lambda: hub.shop.set_all(False)))
        self.hero.add_action(button("＋  Add a pet", "ghost", lambda: hub.go("add")))
        self.hero.finish_actions()
        self.lay.addWidget(self.hero)
        self.sections = QVBoxLayout()
        self.sections.setSpacing(12)
        self.lay.addLayout(self.sections)
        self.lay.addStretch()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrolling(body))
        self.rows = {}
        self.roster = None

    def refresh(self):
        shop = self.hub.shop
        species = shop.species()
        roster = [(sp.name, sp.pets) for sp in species]
        if roster != self.roster:
            self.rebuild(species)
            self.roster = roster
        n, out = len(shop.names()), len(shop.out())
        self.hero.sub.setText(f"{n} pet{'s' * (n != 1)}  ·  {out} out on screen.  "
                              "Click a pet for its card.")
        for row in self.rows.values():
            row.show_state()

    def rebuild(self, species):
        while self.sections.count():
            w = self.sections.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.rows = {}
        if not species:
            self.sections.addWidget(empty_state(self.hub, "No pets yet", "Add one from a sprite sheet, or describe one "
                                                "and let an AI draw it.",
                                                button("Add a pet", "ghost", lambda: self.hub.go("add"))))
            return
        for sp in species:  # one section per species, like a category
            self.sections.addWidget(species_heading(title_of(sp.name), len(sp.pets)))
            box = group()
            for pet in sp.pets:
                self.rows[pet] = PetRow(self.hub, pet)
                add_row(box, self.rows[pet])
            self.sections.addWidget(box)

    def tick(self, i):
        self.hero.set_walkers([self.hub.look(p, "walk", i, 56) for p in self.hub.shop.out()[:6]])
        for r in self.rows.values():
            r.tick(i)


# ---------------------------------------------------------------- Families page
class Strip(QWidget):
    """A family's pets side by side, a little overlapped; "+N" when they don't all fit."""

    def __init__(self, width=150, height=48):
        super().__init__()
        self.setFixedSize(width, height)
        self.pixmaps = []

    def set_pixmaps(self, pixmaps):
        self.pixmaps = pixmaps
        self.update()

    def paintEvent(self, _):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.SmoothPixmapTransform)
        if not self.pixmaps:
            qp.setPen(QColor("#9d9d9d"))
            qp.drawText(self.rect(), Qt.AlignCenter, "🏠  empty")
            return
        x, more = 0.0, len(self.pixmaps)
        for pm in self.pixmaps:
            dpr = pm.devicePixelRatio()
            w, h = pm.width() / dpr, pm.height() / dpr
            if x + w > self.width() - (22 if more > 1 else 0):
                break
            qp.drawPixmap(QRectF(x, self.height() - h, w, h), pm, QRectF(pm.rect()))
            x += w * 0.7
            more -= 1
        if more:
            qp.setPen(QColor("#c5c5c5"))
            qp.drawText(QRectF(0, 0, self.width(), self.height()), Qt.AlignRight | Qt.AlignVCenter, f"+{more}")


class FamilyBox(QFrame):
    """One family: its pets, let it out, rename it, pick its pets, delete it."""

    PER_ROW = 5

    def __init__(self, page, name):
        super().__init__(objectName="group")
        self.page, self.hub, self.name = page, page.hub, name
        shop = self.hub.shop
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        head = QHBoxLayout()
        head.setContentsMargins(14, 10, 16, 10)
        head.setSpacing(12)
        self.strip = Strip()
        head.addWidget(self.strip)
        col = QVBoxLayout()
        col.setSpacing(1)
        self.title = label(name, "rowTitle")
        self.edit = QLineEdit(name)
        self.edit.hide()
        self.edit.returnPressed.connect(self.save)
        self.edit.installEventFilter(self)
        self.sub = label("", "rowSub", wordWrap=True)
        col.addWidget(self.title)
        col.addWidget(self.edit)
        col.addWidget(self.sub)
        head.addLayout(col, 1)
        self.let_btn = button("Let out", "primary", lambda: shop.let_out_family(self.name))
        self.let_btn.setToolTip("Its pets come out; every other pet goes home")
        self.pets_btn = button("", "icon", self.toggle_editor, QToolButton)
        self.pets_btn.setToolTip("Pick the pets in this family")
        self.rename_btn = button("", "icon", self.rename, QToolButton)
        show(self.rename_btn, "rename")
        self.rename_btn.setToolTip("Rename this family")
        self.remove_btn = button("", "icon", self.remove, QToolButton)
        show(self.remove_btn, "remove")
        self.remove_btn.setToolTip("Delete this family (its pets stay in the shop)")
        self.disarm = QTimer(self, singleShot=True, interval=4000)
        self.disarm.timeout.connect(lambda: self.arm(False))
        self.share_btn = None
        if self.hub.market:
            self.share_btn = button("", "icon", lambda: self.hub.share_family(self.name), QToolButton)
            show(self.share_btn, "share")
            self.share_btn.setToolTip("Share this family on the marketplace")
        for w in (self.let_btn, self.pets_btn, self.share_btn, self.rename_btn, self.remove_btn):
            if w:
                head.addWidget(w, 0, Qt.AlignVCenter)
        outer.addLayout(head)
        QuietTools(self)

        # the pet picker: every pet in the shop, by species; a lit chip is in the family
        self.editor = QWidget()
        ed = QVBoxLayout(self.editor)
        ed.setContentsMargins(16, 0, 16, 12)
        ed.setSpacing(4)
        ed.addWidget(QFrame(objectName="line"))
        self.chips = {}
        for sp in shop.species():
            ed.addWidget(label(title_of(sp.name), "chipSpecies"))
            grid = QGridLayout()
            grid.setSpacing(6)
            for i, pet in enumerate(sp.pets):
                chip = QToolButton(objectName="chip", text=title_of(pet), checkable=True)
                chip.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
                chip.setIcon(QIcon(self.hub.look(pet, "sit", 5, 28)))
                chip.setIconSize(QSize(34, 28))
                chip.setCursor(Qt.PointingHandCursor)
                chip.toggled.connect(lambda on, pet=pet: shop.set_member(self.name, pet, on))
                grid.addWidget(chip, i // self.PER_ROW, i % self.PER_ROW, Qt.AlignLeft)
                self.chips[pet] = chip
            grid.setColumnStretch(self.PER_ROW, 1)
            ed.addLayout(grid)
        outer.addWidget(self.editor)
        self.editor.setVisible(name in page.editing)
        show(self.pets_btn, None if name in page.editing else "members", "Done" if name in page.editing else "Pets")

    def show_state(self):
        shop = self.hub.shop
        fam = shop.family(self.name)
        for pet, chip in self.chips.items():
            chip.blockSignals(True)
            chip.setChecked(pet in fam.pets)
            chip.blockSignals(False)
        out = shop.family_is_out(self.name)
        self.let_btn.setText("Bring home" if out else "Let out")
        self.let_btn.setObjectName("ghost" if out else "primary")
        self.let_btn.setEnabled(bool(fam.pets))
        repolish(self.let_btn)
        if self.share_btn:
            self.share_btn.setEnabled(bool(fam.pets))
        if self.sub.property("error"):
            return
        if not fam.pets:
            self.sub.setText("No pets yet: click Pets to pick some.")
        else:
            self.sub.setText(pets_line(len(fam.pets)) + ("  ·  out on screen" if out else ""))

    def tick(self, i):
        shop = self.hub.shop
        self.strip.set_pixmaps([self.hub.look(p, "walk", i, 44) if shop.is_out(p) else
                                self.hub.look(p, "sit", 5, 44, faded=True) for p in shop.family(self.name).pets])

    def toggle_editor(self):
        on = self.editor.isHidden()
        self.editor.setVisible(on)
        show(self.pets_btn, None if on else "members", "Done" if on else "Pets")
        (self.page.editing.add if on else self.page.editing.discard)(self.name)

    # rename in place
    def rename(self):
        editing = self.edit.isHidden()
        self.title.setVisible(not editing)
        self.edit.setVisible(editing)
        show(self.rename_btn, None if editing else "rename", "Save" if editing else "")
        if editing:
            self.edit.setText(self.name)
            self.edit.selectAll()
            self.edit.setFocus()
        else:
            self.save()

    def save(self):
        try:
            new = self.hub.shop.rename_family(self.name, self.edit.text())
        except FamilyError as e:
            self.sub.setProperty("error", True)
            self.sub.setText(str(e))
            repolish(self.sub)
            self.title.hide()
            self.edit.show()
            show(self.rename_btn, None, "Save")
            self.edit.setFocus()
            return
        if self.name in self.page.editing:
            self.page.editing.discard(self.name)
            self.page.editing.add(new)
        self.cancel()  # renamed: the page rebuilds its boxes

    def cancel(self):
        self.edit.hide()
        self.title.show()
        show(self.rename_btn, "rename")
        self.sub.setProperty("error", False)
        repolish(self.sub)
        self.hub.refresh()

    def eventFilter(self, obj, e):
        if obj is self.edit and e.type() == QEvent.KeyPress and e.key() == Qt.Key_Escape:
            self.cancel()
            return True
        return False

    # delete: the first click arms the button, a second one within 4 s deletes
    def arm(self, on):
        self.remove_btn.setProperty("armed", on)
        show(self.remove_btn, None if on else "remove", f"Delete {self.name}?" if on else "")
        repolish(self.remove_btn)

    def remove(self):
        if not self.remove_btn.property("armed"):
            self.arm(True)
            self.disarm.start()
            return
        self.page.editing.discard(self.name)
        self.hub.shop.delete_family(self.name)


class FamiliesPage(QWidget):
    """The families the user built: lineups of any pets, let out together."""

    def __init__(self, hub):
        super().__init__()
        self.hub = hub
        self.editing = set()  # families whose pet picker is open
        body, lay = page_body()
        lay.addWidget(Hero("Families", "Build your own families from any pets, the ones that came with the app or "
                                       "your own. A pet can be in several families. Letting a family out brings its "
                                       "pets onto the screen and sends the others home."))
        lay.addWidget(label("New family", "section"))
        box = group()
        self.name = QLineEdit(placeholderText="e.g. Morning crew")
        self.name.setMinimumWidth(200)
        self.name.returnPressed.connect(self.create)
        add_row(box, setting("Name", "It starts with the pets out on screen now; pick more with Pets.",
                             self.name, button("Create", "primary", self.create)))
        lay.addWidget(box)
        self.error = label("", "rowSub", wordWrap=True)
        self.error.setProperty("error", True)
        self.error.hide()
        lay.addWidget(self.error)
        self.list_title = label("Your families", "section")
        lay.addWidget(self.list_title)
        self.boxes_lay = QVBoxLayout()
        self.boxes_lay.setSpacing(10)
        lay.addLayout(self.boxes_lay)
        lay.addStretch()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrolling(body))
        self.boxes = {}
        self.shape = None

    def refresh(self):
        shop = self.hub.shop
        shape = ([f.name for f in shop.families()], [(sp.name, sp.pets) for sp in shop.species()])
        if shape != self.shape:  # families or pets came or went: new boxes (a pet joining a family is just state)
            self.rebuild()
            self.shape = shape
        for b in self.boxes.values():
            b.show_state()

    def rebuild(self):
        while self.boxes_lay.count():
            w = self.boxes_lay.takeAt(0).widget()
            if w:
                w.deleteLater()
        families = self.hub.shop.families()
        self.editing &= {f.name for f in families}
        self.boxes = {f.name: FamilyBox(self, f.name) for f in families}
        for b in self.boxes.values():
            self.boxes_lay.addWidget(b)
        if not families:
            self.boxes_lay.addWidget(empty_state(self.hub, "No families yet", "Name one above: it starts with the "
                                                 "pets out on screen now."))

    def create(self):
        shop = self.hub.shop
        try:
            name = shop.create_family(self.name.text(), shop.out())
        except FamilyError as e:
            self.error.setText(str(e))
            self.error.show()
            return
        self.error.hide()
        self.name.clear()
        self.editing.add(name)  # open its pet picker
        self.shape = None
        self.refresh()

    def tick(self, i):
        for b in self.boxes.values():
            b.tick(i)


# ---------------------------------------------------------------- Add a pet
class ExampleSheet(QWidget):
    """A real sprite sheet, small, with its rows named and its 6 × 8 cells outlined: what to bring."""

    H, LABELS_W, CAPTION_H = 168, 52, 18

    def __init__(self):
        super().__init__()
        self.pm, self.name = QPixmap(), ""
        self.setToolTip("An example sprite sheet: 6 columns × 8 rows, one animation per row, the pet facing right")
        self.hide()

    def set_sheet(self, path, name):
        self.pm, self.name = (QPixmap(str(path)) if path else QPixmap()), name
        self.setVisible(not self.pm.isNull())
        if not self.pm.isNull():
            self.setFixedSize(self.LABELS_W + self.sheet_w(), self.H + self.CAPTION_H)
        self.update()

    def sheet_w(self):
        return round(self.H * self.pm.width() / self.pm.height())

    def paintEvent(self, _):
        if self.pm.isNull():
            return
        qp = QPainter(self)
        qp.setRenderHint(QPainter.SmoothPixmapTransform)
        sheet = QRectF(self.LABELS_W, 0, self.sheet_w(), self.H)
        path = QPainterPath()
        path.addRoundedRect(sheet, 6, 6)
        qp.setClipPath(path)
        qp.drawPixmap(sheet, self.pm, QRectF(self.pm.rect()))
        qp.setClipping(False)
        qp.setPen(QColor(240, 163, 94, 90))  # the cells
        cw, ch = sheet.width() / FRAMES, sheet.height() / len(ANIMS)
        for c in range(1, FRAMES):
            qp.drawLine(QPointF(sheet.left() + c * cw, sheet.top()), QPointF(sheet.left() + c * cw, sheet.bottom()))
        for r in range(1, len(ANIMS)):
            qp.drawLine(QPointF(sheet.left(), sheet.top() + r * ch), QPointF(sheet.right(), sheet.top() + r * ch))
        qp.setPen(QColor(240, 163, 94, 160))
        qp.drawPath(path)
        font = qp.font()
        font.setPixelSize(10)
        qp.setFont(font)
        qp.setPen(QColor("#d7c7b6"))
        for r, anim in enumerate(ANIMS):
            qp.drawText(QRectF(0, r * ch, self.LABELS_W - 6, ch), Qt.AlignRight | Qt.AlignVCenter, anim)
        qp.setPen(QColor("#c5c5c5"))
        qp.drawText(QRectF(sheet.left(), self.H, sheet.width(), self.CAPTION_H), Qt.AlignCenter,
                    f"Example: {title_of(self.name)}")


class AddPage(QWidget):
    """Pick a sprite sheet, watch it walk, name it, maybe give it a species and families."""

    def __init__(self, hub):
        super().__init__()
        self.hub = hub
        self.draft = self.failure = None
        self.worker = None
        self.manager = None  # the frame manager, while it is open on the new arrival
        self.from_file = False  # the new arrival is a pet file: its card opens first
        body, lay = page_body()
        hero = Hero("Add a pet", "A sprite sheet is one image of 6 columns × 8 rows: idle, walk, run, sit, sleep, "
                                 "jump, play, stretch, with the pet facing right. A plain background is removed.")
        hero.add_action(button("Choose a sprite sheet", "primary", self.choose))
        hero.add_action(button("Make your own", "ghost", self.toggle_make))
        hero.finish_actions()
        self.example = ExampleSheet()
        self.example_of = None
        hero.set_side(self.example)
        self.hero = hero
        lay.addWidget(hero)

        self.make_box = QWidget()
        mk = QVBoxLayout(self.make_box)
        mk.setContentsMargins(0, 0, 0, 0)
        mk.setSpacing(12)
        mk.addWidget(label("Make your own with AI", "section"))
        make = group()
        row = QFrame(objectName="row")
        rl = QVBoxLayout(row)
        rl.setContentsMargins(16, 12, 16, 12)
        rl.setSpacing(8)
        line = QHBoxLayout()
        line.setSpacing(8)
        self.describe = QLineEdit(placeholderText="Name or describe it: a ginger corgi, Totoro, my black cat with white socks…")
        self.describe.textChanged.connect(self.goal_changed)
        self.describe.returnPressed.connect(lambda: self.tool_buttons[0].click())
        line.addWidget(self.describe, 1)
        self.copy_btn = button("Copy", "ghost", self.copy_prompt)
        self.copy_btn.setToolTip("Copy the prompt, to paste in any AI image tool")
        self.tool_buttons = [self.copy_btn]
        line.addWidget(self.copy_btn)
        for name, page in AI_TOOLS:
            b = button(f"{name} ↗", "ghost", lambda _=False, nm=name, pg=page: self.open_tool(nm, pg))
            b.setToolTip(f"Open {name} with the prompt" if prefills(page) else f"Copy the prompt and open {name}")
            line.addWidget(b)
            self.tool_buttons.append(b)
        self.tool_buttons.append(self.tool_buttons.pop(0))  # Enter opens the first AI tool
        rl.addLayout(line)
        ref = QHBoxLayout()
        ref.setSpacing(8)
        self.photo = None
        self.photo_pic = QLabel()
        self.photo_pic.setFixedSize(36, 36)
        self.photo_pic.hide()
        ref.addWidget(self.photo_pic)
        self.photo_btn = button("Add a reference photo", "ghost", self.pick_photo)
        self.photo_copy = button("Copy the photo", "ghost", self.copy_photo)
        self.photo_drop = button("Remove", "ghost", lambda: self.set_photo(None))
        for b in (self.photo_btn, self.photo_copy, self.photo_drop):
            ref.addWidget(b)
        self.photo_note = label("Optional: a photo of your pet or the character. Without one, the AI draws "
                                "from your words.", "rowSub", wordWrap=True)
        ref.addWidget(self.photo_note, 1)
        rl.addLayout(ref)
        self.tool_hint = label("It goes into a ready-made prompt. Then choose the image the AI makes with "
                               "Choose a sprite sheet above.", "rowSub", wordWrap=True)
        rl.addWidget(self.tool_hint)
        add_row(make, row)
        mk.addWidget(make)
        self.make_box.hide()
        lay.addWidget(self.make_box)
        self.set_photo(None)

        head = QHBoxLayout()
        head.addWidget(label("New pet", "section"), 1)
        file_btn = button("Open a pet file", "ghost", self.choose_file)
        file_btn.setToolTip("A .deskpet file someone sent you")
        head.addWidget(file_btn)
        lay.addLayout(head)
        box = group()
        self.pic = QLabel(objectName="empty", alignment=Qt.AlignCenter)
        self.pic.setMinimumHeight(90)
        self.pic.setText("No sheet chosen yet.")
        preview = QWidget()
        pv = QVBoxLayout(preview)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(0)
        pv.addWidget(self.pic)
        self.maker = label("", "rowSub", alignment=Qt.AlignCenter, wordWrap=True)
        self.maker.setTextFormat(Qt.PlainText)  # a name typed by someone else
        self.maker.setContentsMargins(16, 0, 16, 12)
        self.maker.hide()
        pv.addWidget(self.maker)
        self.looks = AnimSheet(hub)
        self.looks_row = QFrame(objectName="row")
        lr = QVBoxLayout(self.looks_row)
        lr.setContentsMargins(16, 12, 16, 12)
        lr.setSpacing(8)
        lr.addWidget(label("Every animation: check each one stands on its line, faces right and isn't cut off.", "rowSub",
                           wordWrap=True))
        lr.addWidget(self.looks)
        self.frames_btn = button("Edit frames…", "ghost", self.edit_frames)
        self.frames_btn.setToolTip("Mirror, swap or crop its frames before adding it")
        lr.addWidget(self.frames_btn, 0, Qt.AlignLeft)
        pv.addWidget(self.looks_row)
        add_row(box, preview)
        self.name = QLineEdit(placeholderText="Its name")
        self.name.setMinimumWidth(220)
        self.name.returnPressed.connect(self.add)
        add_row(box, setting("Name", "Letters and numbers; unique in the whole shop.", self.name))
        self.species = DropDown(editable=True)
        self.species.setInsertPolicy(QComboBox.NoInsert)
        self.species.setMinimumWidth(220)
        self.species.lineEdit().setPlaceholderText("None, or e.g. Dog, Pokémon…")
        add_row(box, setting("Species", "Optional: what kind of animal it is, to group it with its kind. "
                                        "Pick one you have, or type a new one.", self.species))
        self.fam_box = QWidget()
        self.fam_grid = QGridLayout(self.fam_box)
        self.fam_grid.setContentsMargins(0, 0, 0, 0)
        self.fam_grid.setSpacing(6)
        self.fam_chips = {}
        add_row(box, setting("Families", "Optional: the families it joins. A pet can be in several.", self.fam_box))
        lay.addWidget(box)

        self.error = label("", "rowSub", wordWrap=True)
        self.error.setProperty("error", True)
        self.error.hide()
        lay.addWidget(self.error)
        row = QHBoxLayout()
        row.addStretch()
        self.cancel_btn = button("Cancel", "ghost", self.reset)
        self.add_btn = button("Add to shop", "primary", self.add)
        row.addWidget(self.cancel_btn)
        row.addWidget(self.add_btn)
        lay.addLayout(row)
        lay.addStretch()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = scrolling(body)
        outer.addWidget(self.scroll)
        self.poll = QTimer(self, interval=100)
        self.poll.timeout.connect(self.check)
        self.reset()

    def refresh(self):
        names = self.hub.shop.names()
        pet = "honey" if "honey" in names else next(iter(sorted(names)), None)
        if pet != self.example_of:  # the example pet: a bundled one if it is still here
            self.example_of = pet
            self.example.set_sheet(self.hub.catalogue.sheet(pet) if pet else None, pet or "")
            self.hero.fit_side()
        typed = self.species.currentText()
        self.species.clear()
        for sp in self.hub.shop.species():
            self.species.addItem(title_of(sp.name), sp.name)
        self.species.setCurrentIndex(-1)
        self.species.setEditText(typed)
        self.fill_families()

    FAMS_PER_ROW = 3

    def fill_families(self):
        """One chip per family, keeping the ones already picked."""
        names = [f.name for f in self.hub.shop.families()]
        if names == list(self.fam_chips):
            return
        picked = self.picked_families()
        while self.fam_grid.count():
            w = self.fam_grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.fam_chips = {}
        if not names:
            self.fam_grid.addWidget(label("No families yet: build one on the Families page.", "rowSub"), 0, 0)
            return
        for n, name in enumerate(names):
            chip = QToolButton(objectName="chip", text=f"  {name}", checkable=True, checked=name in picked)
            chip.setCursor(Qt.PointingHandCursor)
            self.fam_grid.addWidget(chip, n // self.FAMS_PER_ROW, n % self.FAMS_PER_ROW, Qt.AlignRight)
            self.fam_chips[name] = chip

    def picked_families(self):
        return [name for name, chip in self.fam_chips.items() if chip.isChecked()]

    def start_make(self, text=""):
        """Open "Make your own", with a description typed in (from Home)."""
        self.make_box.show()
        if text:
            self.describe.setText(text)
        self.describe.setFocus()

    def toggle_make(self):
        self.make_box.setVisible(not self.make_box.isVisible())
        if self.make_box.isVisible():
            self.describe.setFocus()

    def goal_changed(self):
        ready = bool(self.describe.text().strip()) or self.photo is not None
        for b in self.tool_buttons:
            b.setEnabled(ready)

    def pick_photo(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a reference photo", str(Path.home()),
                                              "Images (*.png *.jpg *.jpeg *.webp *.heic *.bmp)")
        if path:
            self.set_photo(path)

    def set_photo(self, path):
        pm = QPixmap(path) if path else QPixmap()
        self.photo = None if pm.isNull() else pm
        has = self.photo is not None
        if has:
            dpr = self.devicePixelRatioF()
            side = round(36 * dpr)
            thumb = pm.scaled(side, side, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            thumb = thumb.copy((thumb.width() - side) // 2, (thumb.height() - side) // 2, side, side)  # centre square
            thumb.setDevicePixelRatio(dpr)
            self.photo_pic.setPixmap(thumb)
            self.photo_note.setText(Path(path).name)
        else:
            self.photo_note.setText("Optional: a photo of your pet or the character. Without one, the AI draws "
                                    "from your words.")
        self.photo_pic.setVisible(has)
        self.photo_btn.setText("Change photo" if has else "Add a reference photo")
        self.photo_copy.setVisible(has)
        self.photo_drop.setVisible(has)
        self.goal_changed()

    def prompt_text(self):
        return sheet_prompt(self.describe.text(), photo=self.photo is not None)

    def copy_photo(self):
        QGuiApplication.clipboard().setPixmap(self.photo)
        self.photo_copy.setText("Copied ✓")
        QTimer.singleShot(2000, lambda: self.photo_copy.setText("Copy the photo"))

    def copy_prompt(self):
        QGuiApplication.clipboard().setText(self.prompt_text())
        self.copy_btn.setText("Copied ✓")
        QTimer.singleShot(2000, lambda: self.copy_btn.setText("Copy"))

    def open_tool(self, name, page):
        """Opens the tool with the prompt typed in when it can take one from its address, the photo then on the
        clipboard; otherwise the prompt goes on the clipboard, and Copy the photo follows."""
        if not (self.describe.text().strip() or self.photo):
            return
        text = self.prompt_text()
        typed_in = prefills(page)
        if typed_in and self.photo:
            QGuiApplication.clipboard().setPixmap(self.photo)
        else:
            QGuiApplication.clipboard().setText(text)
        QDesktopServices.openUrl(QUrl(tool_url(page, text), QUrl.TolerantMode))
        paste = "⌘V" if sys.platform == "darwin" else "Ctrl+V"
        if typed_in:
            self.tool_hint.setText(f"{name} is open with the prompt typed in: " +
                                   (f"paste your photo ({paste}), then press Enter." if self.photo else "press Enter."))
        else:
            self.tool_hint.setText(f"Prompt copied: paste it into {name} ({paste})" +
                                   (", then Copy the photo and paste it too." if self.photo else "."))

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a sprite sheet (6 columns × 8 rows)", str(Path.home()),
                                              f"Images ({PET_IMAGES})")
        if path:
            self.load(path)

    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open a pet file", str(Path.home()), "Desktop Pets files (*.deskpet)")
        if path:
            self.load(path)

    def load(self, path):
        self.drop_draft()
        self.failure = None
        self.say("")
        self.pic.setPixmap(QPixmap())
        self.pic.setText("Cutting the sheet into frames…")
        self.looks_row.hide()
        self.maker.hide()
        self.from_file = is_pet_file(path)
        self.worker = threading.Thread(target=self.unpack, args=(path,), daemon=True)
        self.worker.start()
        self.poll.start()

    def unpack(self, sheet):  # background thread: the catalogue only writes inside the new draft folder
        try:
            self.draft = unpack_any(self.hub.catalogue, self.hub.market, sheet)
        except (BadSheet, MarketError) as e:
            self.failure = e

    def check(self):
        if self.worker and self.worker.is_alive():
            return
        self.poll.stop()
        self.worker = None
        if self.failure is not None:
            self.pic.setText("That didn't work.")
            self.say(why_not(self.failure))
            QTimer.singleShot(0, self, lambda: self.scroll.ensureWidgetVisible(self.error))  # once it has its place
            return
        if self.draft:
            self.show_draft(title_of(self.draft.suggested_name))
            if self.draft.species:
                self.species.setEditText(title_of(self.draft.species))
            if self.from_file:
                self.hub.open_card(self.draft, add=self.add)

    def show_draft(self, name):
        came = origin(self.draft.folder)
        self.maker.setText(f"A pet by {came['by']}. It stays theirs: you can keep it, not share it." if came else "")
        self.maker.setVisible(bool(came))
        self.looks.show_pet(self.draft)
        self.looks_row.show()
        self.name.setText(name)
        self.name.selectAll()
        self.name.setFocus()
        self.add_btn.setEnabled(True)
        self.cancel_btn.setEnabled(True)

    def take(self, draft, name, species):
        """Go on with a new arrival unpacked elsewhere (the pet shop's card), as filled in there."""
        self.reset()
        self.draft = draft
        self.show_draft(name)
        self.species.setEditText(species)

    def edit_frames(self):
        from frame_editor import FrameManager  # here: it builds on this module
        self.say("")
        try:
            self.manager = FrameManager(self.hub, self.draft)
        except BadSheet as e:
            self.say(f"Couldn't open the frames: {e.reason}")
            return
        self.manager.finished.connect(self.frames_done)
        self.manager.open()

    def frames_done(self):
        self.manager = None

    def tick(self, i):
        if self.draft and not self.worker:
            self.pic.setPixmap(self.hub.look(self.draft, "walk", i, 72))

    def add(self):
        if not self.draft:
            return
        species = chosen_species(self.hub.shop, self.species.currentText())
        try:
            entry = self.hub.catalogue.adopt(self.draft, self.name.text(), species)
        except CatalogueError as e:
            self.say(say(e))
            return
        self.draft = None
        families = self.picked_families()
        self.reset()
        self.hub.shop.add(entry.name, entry.species)
        for fam in families:
            self.hub.shop.set_member(fam, entry.name, True)
        self.hub.go("pets")

    def say(self, text):
        self.error.setText(text)
        self.error.setVisible(bool(text))

    def drop_draft(self):
        if self.manager:  # it is showing the draft that goes
            self.manager.accept()
        if self.draft and self.hub.card and self.hub.card.pet is self.draft:
            self.hub.card.done(0)
        if self.worker:
            self.worker.join()
            self.worker = None
        if self.draft:
            self.hub.catalogue.discard(self.draft)
            self.draft = None
        self.hub.forget_drafts()

    def reset(self):
        self.drop_draft()
        self.poll.stop()
        self.say("")
        self.pic.setPixmap(QPixmap())
        self.pic.setText("No sheet chosen yet.")
        self.looks.show_pet(None)
        self.looks_row.hide()
        self.maker.hide()
        self.name.clear()
        self.species.setEditText("")
        for chip in self.fam_chips.values():
            chip.setChecked(False)
        self.add_btn.setEnabled(False)
        self.cancel_btn.setEnabled(False)


# ---------------------------------------------------------------- Play page
class PlayTile(QPushButton):
    """Call, Treat, Play or Nap for every pet out, shown by one of them acting it: still, and moving under the
    mouse. With no pet out there is nobody to play with: a dimmed paw, and the tile is off."""

    def __init__(self, hub, text, action, anim):
        super().__init__(objectName="play")
        self.hub, self.text_, self.anim, self.pet = hub, text, anim, None
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(text)
        self.setMinimumHeight(116)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.clicked.connect(lambda: hub.shop.interact(action))
        self.still = {"sleep": 5, "sit": 5, "play": 2}.get(anim, 0)  # the frame that best says what it does
        self.frame = self.still

    def set_pet(self, pet):
        self.pet = pet
        self.setEnabled(pet is not None)
        self.setToolTip("" if pet else "Let a pet out first")
        self.update()

    def tick(self, i):
        frame = i if self.underMouse() else self.still
        if frame != self.frame:
            self.frame = frame
            self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        qp = QPainter(self)
        art = QRectF(0, 8, self.width(), self.height() - 44)
        if self.pet:
            pm = self.hub.look(self.pet, self.anim, self.frame, 56)
            dpr = pm.devicePixelRatio()
            w, h = pm.width() / dpr, pm.height() / dpr
            qp.drawPixmap(QRectF(art.center().x() - w / 2, art.bottom() - h, w, h), pm, QRectF(pm.rect()))
        else:
            qp.setOpacity(0.35)
            pm = paw_pixmap(28, "#ffffff")
            qp.drawPixmap(QPointF(art.center().x() - 14, art.center().y() - 14), pm)
            qp.setOpacity(1)
        qp.setPen(QColor("#ffffff") if self.isEnabled() else QColor(255, 255, 255, 110))
        qp.drawText(QRectF(0, self.height() - 32, self.width(), 22), Qt.AlignCenter, self.text_)


def play_tiles(hub):
    return [PlayTile(hub, text, action, anim) for text, action, anim in PlayPage.INTERACTIONS]


def cast_tiles(hub, tiles):
    """Each tile gets a pet that's out, a different one where there are enough."""
    out = hub.shop.out()
    for k, t in enumerate(tiles):
        pet = out[k % len(out)] if out else None
        if pet != t.pet:
            t.set_pet(pet)


def segments(page, options, slot):
    """Buttons side by side, one of them on: options is {name: value}; slot(value) runs on a click.
    Returns (the widget, its QButtonGroup); each button has its .value."""
    seg = QWidget()
    lay = QHBoxLayout(seg)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    buttons = QButtonGroup(page)
    for name, value in options.items():
        b = button(name, "seg", lambda _=False, v=value: slot(v), QToolButton)
        b.setCheckable(True)
        b.value = value
        buttons.addButton(b)
        lay.addWidget(b)
    return seg, buttons


class BreakRow(QFrame):
    """The row that starts an exercise (exercises.py), or stops the one going on."""

    def __init__(self, exercises):
        super().__init__(objectName="group")
        self.exercises = exercises
        self.starts = {k: button(e.short, "ghost", lambda _=False, k=k: self.clicked(k)) for k, e in EXERCISES.items()}
        row = setting("Take a break", "-", *self.starts.values())
        self.line = row.findChild(QLabel, "rowSub")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(row)
        exercises.subscribe(self.refresh)
        exercises.shop.subscribe(self.refresh)
        self.refresh()

    def clicked(self, kind):
        self.exercises.stop() if self.exercises.pet else self.exercises.start(kind)

    def refresh(self):
        ex = self.exercises
        for kind, b in self.starts.items():
            b.setText("Stop" if kind == ex.kind else EXERCISES[kind].short)
            b.setEnabled(kind == ex.kind if ex.pet else ex.available())
        self.line.setText(f"{title_of(ex.pet)} {EXERCISES[ex.kind].doing}" if ex.pet
                          else "A minute with a pet, or 20 seconds for your eyes. Stop any time." if ex.available()
                          else "Your pet is asleep on the cushion." if ex.shop.names() else "Add a pet first.")


class PlayPage(QWidget):
    # what each tile says, what it asks every pet out to do, and the animation its pet shows
    INTERACTIONS = (("Call", "call", "run"), ("Treat", "treat", "sit"), ("Play", "play", "play"), ("Nap", "nap", "sleep"))

    def __init__(self, hub, sizes, desktops=None):
        super().__init__()
        self.hub = hub
        body, lay = page_body()
        lay.addWidget(Hero("Play", "Everything here is for every pet that is out on screen."))

        lay.addWidget(label("Interactions", "section"))
        grid = QGridLayout()
        grid.setSpacing(10)
        self.tiles = play_tiles(hub)
        for i, t in enumerate(self.tiles):
            grid.addWidget(t, 0, i)
        lay.addLayout(grid)
        from play_extras import FetchRow, RoughDayRow  # here: it builds on this module
        if hub.fetch:
            self.fetch_row = FetchRow(hub.fetch, hub.shop)
            lay.addWidget(self.fetch_row)

        self.thoughts = None
        if hub.thoughts:
            from focus_help import KeptThoughts, OneThing, TreasureShelf, just_five  # here: it builds on this module
            self.thoughts = KeptThoughts(hub.thoughts, hub.focus, hub.hold, hub.list_pet and hub.list_pet.take_thought)
            lay.insertWidget(1, self.thoughts)
        if hub.focus:
            lay.addWidget(label("Focus", "section"))
            box = group()
            seg, self.lengths = segments(self, {f"{n} min": n for n in LENGTHS}, hub.focus.set_minutes)
            self.thing = OneThing(hub.focus)
            add_row(box, setting("One thing", "What would you like to do? You can leave this empty.", self.thing))
            if hub.todo:
                from list_page import TodayPicks
                self.picks = TodayPicks(hub.todo, hub.focus, self.thing)
                box.layout().addWidget(self.picks)  # no line between: it belongs to the row above
            add_row(box, setting("How long", "", seg))
            self.focus_btn = button("Start", "primary", self.focus_clicked)
            row = setting("Work while they nap", "-", self.focus_btn)
            self.focus_line = row.findChild(QLabel, "rowSub")
            add_row(box, row)
            self.five = just_five(hub.focus, self.thing)
            add_row(box, self.five)
            lay.addWidget(box)
            hub.focus.subscribe(self.show_focus)
            self.show_focus()

        if hub.exercises:
            lay.addWidget(label("Break", "section"))
            self.breaks = BreakRow(hub.exercises)
            lay.addWidget(self.breaks)
        if hub.rough:
            self.rough_row = RoughDayRow(hub.rough, hub.shop)
            lay.addWidget(self.rough_row)

        if hub.treasures:
            lay.addWidget(label("Little treasures", "section"))
            self.shelf = TreasureShelf(hub.treasures)
            lay.addWidget(self.shelf)

        lay.addWidget(label("Behaviour", "section"))
        box = group()
        seg, self.paces = segments(self, {p.capitalize(): p for p in PACES}, hub.shop.set_pace)
        row = setting("Pace", "-", seg)
        self.pace_line = row.findChild(QLabel, "rowSub")
        add_row(box, row)
        self.chase = Switch(hub.shop.chase)
        self.chase.toggled.connect(hub.shop.set_chase)
        row = setting("Chase the mouse", "Wave the mouse quickly near a pet and it runs after it.", self.chase)
        self.chase_line = row.findChild(QLabel, "rowSub")
        add_row(box, row)
        self.desktops = None
        if desktops:
            enabled, set_enabled = desktops
            self.desktops = Switch(enabled())
            self.desktops.toggled.connect(set_enabled)
            add_row(box, setting("Follow me to every desktop", "Pets show on all your desktops and over full-screen "
                                 "apps. Off: they stay on the desktop they are on.", self.desktops))
        seg, self.sizes = segments(self, sizes, hub.shop.set_size)
        add_row(box, setting("Size", "How big pets are drawn on screen.", seg))
        lay.addWidget(box)
        lay.addStretch()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = scrolling(body)
        outer.addWidget(self.scroll)

    def focus_clicked(self):
        focus = self.hub.focus
        focus.stop() if focus.state == "focus" else self.thing.start()

    def show_focus(self):
        focus = self.hub.focus
        on = focus.state == "focus"
        self.focus_btn.setText("Stop" if on else "Start")
        best = f" Best: {focus.best}, with {title_of(focus.best_pet)}." if focus.best else ""
        self.focus_line.setText(f"{focus.minutes_left()} min left. Your pets are asleep." if on
                                else "Time's up, well done! Click the cushion for a break." if focus.state == "done"
                                else "Your pets sleep while you focus. Finish, and one of them takes a break with you." + best)
        for b in self.lengths.buttons():
            b.setChecked(b.value == focus.minutes)
            b.setEnabled(not on)

    def refresh(self):
        shop = self.hub.shop
        self.chase.blockSignals(True)
        self.chase.setChecked(shop.chase)
        self.chase.blockSignals(False)
        still, calm = shop.less_motion, shop.pace == "calm"
        self.chase.setEnabled(not (calm or still))
        self.pace_line.setText("Less motion is on, so pets keep their place. Change that in Settings → Appearance." if still
                               else "Calm pets stroll, sit and nap. Playful ones dash about.")
        self.chase_line.setText("Not with less motion." if still
                                else "Calm pets don't chase. Pick another pace to use this." if calm
                                else "Wave the mouse quickly near a pet and it runs after it.")
        for b in self.sizes.buttons():
            b.setChecked(abs(b.value - shop.size) < 1e-3)
        for b in self.paces.buttons():
            b.setChecked(b.value == shop.pace)
        cast_tiles(self.hub, self.tiles)

    def tick(self, i):
        for t in self.tiles:
            t.tick(i)


# ---------------------------------------------------------------- Settings page
REPO = "https://github.com/AugustinMORVAL/Desktop-Pets"
SITE = "https://augustinmorval.github.io/Desktop-Pets/"


def settings_group(lay, title, sub=""):
    """A group, as OhMyGame lays out settings: a heading (and a line under it), then a card of rows.
    Returns the card, for add_row."""
    head = QVBoxLayout()
    head.setContentsMargins(4, 10, 4, 0)
    head.setSpacing(2)
    head.addWidget(label(title, "groupTitle"))
    if sub:
        head.addWidget(label(sub, "groupSub", wordWrap=True))
    lay.addLayout(head)
    box = group()
    lay.addWidget(box)
    return box


def settings_group_head(lay, title, sub=""):
    """A group's heading with no card under it: for content laid out its own way (palette tiles)."""
    head = QVBoxLayout()
    head.setContentsMargins(4, 10, 4, 2)
    head.setSpacing(2)
    head.addWidget(label(title, "groupTitle"))
    if sub:
        head.addWidget(label(sub, "groupSub", wordWrap=True))
    lay.addLayout(head)


class PalettePreview(QAbstractButton):
    """A little window drawn in a palette, as OhMyGame shows its themes: a sidebar of lines, a panel with a title
    line and a text box with the accent dot. Outlined when it is the palette in use."""

    def __init__(self, key, slot):
        super().__init__(checkable=True)
        self.key = key
        self.setAccessibleName(f"{PALETTES[key][0]} palette")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(140, 96)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(130)
        self.setAttribute(Qt.WA_Hover)
        self.clicked.connect(lambda _=False: slot())

    def paintEvent(self, _):
        side, panel, ink, field = PALETTES[self.key][3]
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        frame = QPainterPath()
        frame.addRoundedRect(r, 8, 8)
        qp.fillPath(frame, QColor(side))
        w, h = r.width(), r.height()
        qp.setPen(Qt.NoPen)
        qp.setBrush(QColor(ink))
        for i, lw in enumerate((0.13, 0.19, 0.19)):  # the sidebar's entries
            qp.drawRoundedRect(QRectF(r.left() + w * 0.04, r.top() + h * (0.10 + 0.10 * i), w * lw, 5), 2.5, 2.5)
        pr = QRectF(r.left() + w * 0.30, r.top() + h * 0.06, w * 0.66, h * 0.88)
        qp.setBrush(QColor(panel))
        qp.drawRoundedRect(pr, 6, 6)
        qp.setBrush(QColor(ink))
        qp.drawRoundedRect(QRectF(pr.left() + pr.width() * 0.08, pr.top() + pr.height() * 0.11, pr.width() * 0.48, 6),
                           3, 3)
        qp.setBrush(QColor(ink).darker(130))
        qp.drawRoundedRect(QRectF(pr.left() + pr.width() * 0.08, pr.top() + pr.height() * 0.24, pr.width() * 0.68, 5),
                           2.5, 2.5)
        fr = QRectF(pr.left() + pr.width() * 0.08, pr.bottom() - pr.height() * 0.30, pr.width() * 0.84,
                    pr.height() * 0.19)
        qp.setBrush(QColor(field))
        qp.drawRoundedRect(fr, fr.height() / 2.6, fr.height() / 2.6)
        qp.setBrush(QColor(ACCENT))
        qp.drawEllipse(QPointF(fr.right() - fr.height() / 2, fr.center().y()), 4.5, 4.5)
        if self.isChecked() or self.underMouse():  # outline: white when picked, faint under the mouse
            qp.setBrush(Qt.NoBrush)
            qp.setPen(QPen(QColor(255, 255, 255, 235 if self.isChecked() else 90), 2))
            qp.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 10, 10)


class PaletteTile(QWidget):
    """A palette to pick: its preview, then its name and hint."""

    def __init__(self, key, slot):
        super().__init__()
        self.key = key
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.preview = PalettePreview(key, slot)
        lay.addWidget(self.preview)
        title, hint = PALETTES[key][:2]
        self.title = label(title, "rowTitle")
        lay.addWidget(self.title)
        lay.addWidget(label(hint, "rowSub"))

    def set_picked(self, on):
        self.preview.setChecked(on)
        f = self.title.font()
        f.setWeight(QFont.DemiBold if on else QFont.Normal)
        self.title.setFont(f)


def note(text, tone=""):
    n = label(text, "note", wordWrap=True)
    n.setProperty("tone", tone)
    return n


def choice(options, current, chosen):
    """A drop-down: options is [(value, text)]; chosen(value) runs when the user picks one."""
    box = DropDown()
    box.setCursor(Qt.PointingHandCursor)
    for value, text in options:
        box.addItem(text, value)
    box.setCurrentIndex(max(0, box.findData(current)))
    box.currentIndexChanged.connect(lambda i: chosen(box.itemData(i)))
    return box


def system_info(hub):
    """What a bug report needs, and nothing personal: versions, the system, how many pets."""
    from PySide6 import __version__ as pyside
    from PySide6.QtCore import qVersion
    shop = hub.shop
    return "\n".join((
        f"Desktop Pets {__version__}" + (" (built app)" if getattr(sys, "frozen", False) else ""),
        f"System: {platform.platform()}",
        f"Python {platform.python_version()} · Qt {qVersion()} · PySide6 {pyside}",
        f"Pets: {len(shop.names())}, {len(shop.out())} out · families: {len(shop.families())}",
        f"Window: palette {hub.palette}, text {round(hub.zoom * 100)}%, Mica {'on' if hub.mica else 'off'}",
    ))


class SettingsPage(QWidget):
    """Settings, after OhMyGame's: the window's sidebar turns into the list of sections (General, Appearance,
    About) with a way back; each section is a title, then groups of rows."""
    def __init__(self, hub, autostart, quit):
        super().__init__()
        self.hub = hub
        self.stack = QStackedWidget()
        self.section = {}
        sections = [("general", "General", lambda lay: self.general(lay, autostart, quit)),
                    ("appearance", "Appearance", self.appearance),
                    ("about", "About", self.about)]
        if hub.market:
            sections.insert(2, ("market", "Marketplace", self.marketplace))
        self.SECTIONS = tuple((key, title) for key, title, _ in sections)
        for key, title, build in sections:
            body, lay = page_body()
            lay.setSpacing(8)
            head = QHBoxLayout()  # the title, a little paw beside it: Settings stays plain, no shop front
            head.setSpacing(10)
            head.addWidget(label(title, "settingsTitle"))
            paw_mark = QLabel(fixedSize=QSize(18, 18))
            paw_mark.setPixmap(paw_pixmap(18))
            head.addWidget(paw_mark, 0, Qt.AlignVCenter)
            head.addStretch()
            lay.addLayout(head)
            build(lay)
            lay.addStretch()
            self.section[key] = scrolling(body)
            self.stack.addWidget(self.section[key])
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.stack)
        self.nav = self.make_nav()
        self.show_section("general")

    # the sidebar while Settings is open
    def make_nav(self):
        side = QWidget()
        lay = QVBoxLayout(side)
        lay.setContentsMargins(0, 10, 0, 2)
        lay.setSpacing(4)
        back = NavButton("back", "Back to app", self.hub.back)
        back.setCheckable(False)
        lay.addWidget(back)
        lay.addSpacing(14)
        lay.addWidget(label("Settings", "navHeading"))
        self.nav_group = QButtonGroup(self)
        for key, text in self.SECTIONS:
            b = NavButton(key, text, lambda _=False, k=key: self.show_section(k))
            self.nav_group.addButton(b)
            lay.addWidget(b)
        lay.addStretch()
        return side

    def show_section(self, key):
        self.stack.setCurrentWidget(self.section[key])
        for b in self.nav_group.buttons():
            b.setChecked(b.key == key)

    # sections
    def general(self, lay, autostart, quit):
        hub = self.hub
        if autostart:
            box = settings_group(lay, "Startup")
            says = "Your pets come out when you log in."
            sw = self.autostart = Switch(autostart.enabled())
            row = setting("Start with Windows" if autostart.IS_WIN else "Start with your Mac", says, sw)
            line = row.findChild(QLabel, "rowSub")

            def turn(on):
                error = autostart.turn(on)
                line.setText(error or says)
                line.setProperty("error", bool(error))
                repolish(line)
                if error:  # show how things are, not what was asked
                    sw.blockSignals(True)
                    sw.setChecked(autostart.enabled())
                    sw.blockSignals(False)
            sw.toggled.connect(turn)
            add_row(box, row)

        box = settings_group(lay, "Pets folder", "Your own pets and their sprite sheets. The ones that came with "
                                                 "the app are copied here once; the app never changes the originals.")
        root = hub.catalogue.root
        add_row(box, setting("Location", str(root), button("Open folder", "ghost",
                lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(root))))))

        if hub.updates:
            self.updates_group(lay, hub.updates)

        box = settings_group(lay, "System")
        add_row(box, setting("Quit Desktop Pets", "Every pet goes home and the tray icon goes away.",
                             button("Quit", "danger", quit)))
        lay.addWidget(note("Closing this window keeps your pets out: reopen it from the tray icon."))

    def updates_group(self, lay, updates):
        """The version you have, whether a newer one is out, and the buttons to look for it and install it."""
        box = settings_group(lay, "Updates")
        self.update_btn = button("Update now", "primary", updates.install)
        self.check_btn = button("Check now", "ghost", lambda: updates.check(by_hand=True))
        row = setting(f"Desktop Pets {__version__}", "…", self.update_btn, self.check_btn)
        self.update_line = row.findChild(QLabel, "rowSub")
        add_row(box, row)
        sw = Switch(updates.auto())
        sw.toggled.connect(updates.set_auto)
        add_row(box, setting("Check for updates automatically",
                             "A few seconds after Desktop Pets starts, then once a day.", sw))
        updates.subscribe(self.show_update)
        self.show_update()

    def show_update(self):
        updates = self.hub.updates
        self.update_line.setText(updates.status)
        self.update_btn.setVisible(updates.release is not None)
        self.update_btn.setEnabled(not updates.busy)
        self.check_btn.setEnabled(not updates.busy)

    def appearance(self, lay):
        hub = self.hub
        settings_group_head(lay, "Palette", "The colours behind the window. Your pets look the same in all of them.")
        tiles = QHBoxLayout()
        tiles.setSpacing(14)
        self.palette_tiles = []
        for key in PALETTES:
            t = PaletteTile(key, lambda k=key: hub.set_palette(k))
            self.palette_tiles.append(t)
            tiles.addWidget(t, 1)
        lay.addLayout(tiles)

        box = settings_group(lay, "Display")
        self.zoom_box = choice([(z, f"{round(z * 100)}%") for z in ZOOMS], hub.zoom, hub.set_zoom)
        add_row(box, setting("Zoom", "Or press Ctrl + and Ctrl −; Ctrl 0 puts it back.", self.zoom_box))
        self.motion = Switch(hub.shop.follow_motion)
        self.motion.toggled.connect(hub.shop.set_follow_motion)
        add_row(box, setting("Less motion when your computer asks", "If your system is set to reduce motion, pets keep their "
                             "place: they sit, lie down and look around.", self.motion))

    def marketplace(self, lay):
        from market_page import profile_settings  # here: it builds on this module
        self.profile_name = profile_settings(self.hub, lay)

    def about(self, lay):
        hub = self.hub
        head = QHBoxLayout()
        head.setSpacing(14)
        mark = QLabel(objectName="mark")
        icon = hub.windowIcon()
        if not icon.isNull():
            mark.setPixmap(icon.pixmap(48, 48))
        head.addWidget(mark)
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(label("Desktop Pets", "groupTitle"))
        col.addWidget(label("Little animals that live on your screen.", "settingsSub"))
        head.addLayout(col, 1)
        lay.addSpacing(6)
        lay.addLayout(head)

        box = settings_group(lay, "Project links")
        open_url = lambda url: (lambda: QDesktopServices.openUrl(QUrl(url)))  # noqa: E731
        for icon_key, title, sub, url in (
                ("website", "Website", "Download the app and see what it can do.", SITE),
                ("code", "GitHub", "The code, and how everything works.", REPO),
                ("issue", "Report an issue", "Something wrong, or an idea? Tell us on GitHub.", REPO + "/issues/new"),
                ("changelog", "Changelog", "What changed, newest first.", REPO + "/releases")):
            add_row(box, setting(title + "  ↗", sub, icon=icon_key, link=open_url(url)))

        box = settings_group(lay, "Diagnostics", "For a bug report: the app's and your system's versions and how "
                                                 "many pets you have. Pet names and your files are left out.")
        self.copied = note("Copied. Paste it into your issue.", "success")
        self.copied.hide()
        add_row(box, setting("System information", "Copy it, then paste it into the issue.",
                             button("Copy", "ghost", self.copy_info), icon="copy"))
        lay.addWidget(self.copied)

    def copy_info(self):
        QGuiApplication.clipboard().setText(system_info(self.hub))
        self.copied.show()
        QTimer.singleShot(4000, self.copied.hide)

    def refresh(self):
        for t in self.palette_tiles:
            t.set_picked(t.key == self.hub.palette)
        self.zoom_box.blockSignals(True)
        self.zoom_box.setCurrentIndex(max(0, ZOOMS.index(self.hub.zoom)))
        self.zoom_box.blockSignals(False)
        if self.hub.market and not self.profile_name.hasFocus():
            self.profile_name.setText(self.hub.market.name)


# ---------------------------------------------------------------- Home page
PET_IDEAS = ("a corgi in a red scarf", "a sleepy cat in pyjamas", "a dragon blowing bubbles",
             "a penguin on roller skates", "a bunny with a floppy ear", "a fox with a backpack",
             "a hedgehog in a berry hat", "a panda eating bamboo", "a cat with white socks",
             "a little robot dog", "an otter with a pebble", "a hamster in a jumper")


def greeting(hour):
    return ("Good night" if hour < 5 else "Good morning" if hour < 12 else "Good afternoon" if hour < 18
            else "Good evening")


class FamilyCard(QFrame):
    """One family on Home: its pets, its name, and a button to let it out."""

    def __init__(self, hub, name):
        super().__init__(objectName="group")
        self.hub, self.name = hub, name
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(6)
        self.strip = Strip(170, 48)
        lay.addWidget(self.strip)
        lay.addWidget(label(name, "rowTitle"))
        self.sub = label("", "rowSub")
        lay.addWidget(self.sub)
        self.let_btn = button("Let out", "primary", lambda: hub.shop.let_out_family(name))
        lay.addWidget(self.let_btn, 0, Qt.AlignLeft)

    def show_state(self):
        shop = self.hub.shop
        fam = shop.family(self.name)
        out = shop.family_is_out(self.name)
        self.sub.setText(pets_line(len(fam.pets)) + ("  ·  out now" if out else ""))
        self.let_btn.setText("Out now" if out else "Let out")
        self.let_btn.setEnabled(bool(fam.pets) and not out)

    def tick(self, i):
        shop = self.hub.shop
        self.strip.set_pixmaps([self.hub.look(p, "walk", i, 44) if shop.is_out(p) else
                                self.hub.look(p, "sit", 5, 44, faded=True) for p in shop.family(self.name).pets])


class HomePage(QWidget):
    """Where the window opens, after OhMyGame's home: a greeting, a box to make a new pet (with ideas), your
    families to let out, and quick play."""
    CARDS = 3  # families shown; the rest are on the Families page

    def __init__(self, hub):
        super().__init__()
        self.hub = hub
        body, lay = page_body()
        self.hero = Hero("Hello")
        self.hero.add_action(button("Everyone out", "primary", lambda: hub.shop.set_all(True)))
        self.hero.add_action(button("All home", "ghost", lambda: hub.shop.set_all(False)))
        if hub.market:
            self.hero.add_action(button("Browse the marketplace", "ghost", lambda: hub.go("market")))
        self.hero.finish_actions()
        lay.addWidget(self.hero)

        # make a new pet: the prompt box
        box = settings_group(lay, "What pet do you want next?",
                             "Describe it and an AI draws its sprite sheet; or add one you already have.")
        row = QFrame(objectName="row")
        rl = QVBoxLayout(row)
        rl.setContentsMargins(16, 14, 16, 14)
        rl.setSpacing(10)
        line = QHBoxLayout()
        line.setSpacing(8)
        self.describe = QLineEdit(placeholderText="Describe a pet: a ginger corgi, Totoro, my black cat with white socks…")
        self.describe.returnPressed.connect(self.make)
        line.addWidget(self.describe, 1)
        line.addWidget(button("Make it", "primary", self.make))
        rl.addLayout(line)
        ideas = QHBoxLayout()
        ideas.setSpacing(6)
        dice = button("🎲  Random idea", "ghost", self.random_idea)
        ideas.addWidget(dice)
        self.idea_btns = []
        for _ in range(1):
            b = button("", "ghost", lambda _=False: None)
            b.clicked.disconnect()
            b.clicked.connect(lambda _=False, b=b: self.use_idea(b.idea))
            ideas.addWidget(b)
            self.idea_btns.append(b)
        ideas.addStretch()
        ideas.addWidget(button("Choose a sprite sheet", "ghost", lambda: hub.go("add")))
        rl.addLayout(ideas)
        add_row(box, row)
        self.rnd = random.Random()
        self.shuffle_ideas()

        # families, like OhMyGame's recent projects
        head = QHBoxLayout()
        head.setContentsMargins(4, 10, 4, 0)
        head.addWidget(label("Your families", "groupTitle"))
        head.addStretch()
        self.all_fams = button("All families  →", "ghost", lambda: hub.go("families"))
        head.addWidget(self.all_fams)
        lay.addLayout(head)
        self.cards_lay = QHBoxLayout()
        self.cards_lay.setSpacing(10)
        lay.addLayout(self.cards_lay)
        self.cards = {}
        self.fam_names = None

        # quick play
        play_head = label("Play with the pets that are out", "groupTitle")
        play_head.setContentsMargins(4, 10, 4, 0)
        lay.addWidget(play_head)
        grid = QHBoxLayout()
        grid.setSpacing(10)
        self.tiles = play_tiles(hub)
        for t in self.tiles:
            grid.addWidget(t)
        lay.addLayout(grid)
        lay.addStretch()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrolling(body))

    # make a new pet
    def shuffle_ideas(self):
        for b, idea in zip(self.idea_btns, self.rnd.sample(PET_IDEAS, len(self.idea_btns))):
            b.idea = idea
            b.setText(idea[0].upper() + idea[1:])

    def random_idea(self):
        self.describe.setText(self.rnd.choice(PET_IDEAS))
        self.describe.setFocus()
        self.shuffle_ideas()

    def use_idea(self, idea):
        self.describe.setText(idea)
        self.describe.setFocus()

    def make(self):
        self.hub.page["add"].start_make(self.describe.text().strip())
        self.describe.clear()
        self.hub.go("add")

    # the shop changed
    def refresh(self):
        shop = self.hub.shop
        out = len(shop.out())
        self.hero.sub.setText(f"{pets_line(len(shop.names()))}  ·  "
                              + (f"{out} out on screen." if out else "all at home. Let someone out?"))
        cast_tiles(self.hub, self.tiles)
        names = [f.name for f in shop.families()]
        if names != self.fam_names:
            self.fam_names = names
            self.rebuild_cards(names)
        for c in self.cards.values():
            c.show_state()

    def rebuild_cards(self, names):
        while self.cards_lay.count():
            w = self.cards_lay.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.cards = {}
        self.all_fams.setVisible(len(names) > self.CARDS)
        if not names:
            self.cards_lay.addWidget(empty_state(self.hub, "No families yet", "A family is a lineup of pets you let "
                                                 "out together.",
                                                 button("Build one", "ghost", lambda: self.hub.go("families"))), 1)
            return
        for name in names[:self.CARDS]:
            self.cards[name] = FamilyCard(self.hub, name)
            self.cards_lay.addWidget(self.cards[name], 1)
        for _ in range(self.CARDS - len(self.cards)):  # keep cards the same width when there are few
            self.cards_lay.addStretch(1)

    def tick(self, i):
        self.hero.set_walkers([self.hub.look(p, "walk", i, 56) for p in self.hub.shop.out()[:6]])
        for c in self.cards.values():
            c.tick(i)
        for t in self.tiles:
            t.tick(i)

    def showEvent(self, e):
        self.hero.lay.itemAt(0).widget().setText(greeting(QTime.currentTime().hour()))
        super().showEvent(e)


# ---------------------------------------------------------------- the window
class NavButton(QPushButton):
    """A sidebar entry as in Windows' own apps: an icon and its page's name; the page shown is highlighted."""

    def __init__(self, key, text, slot):
        super().__init__(text, objectName="nav", checkable=True)
        self.key = key
        self.count = ""  # drawn at the right, like a folder's count in Windows' own apps
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.clicked.connect(slot)

    def paintEvent(self, e):
        super().paintEvent(e)
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        code, emoji = GLYPHS[self.key]
        font = QFont(icon_font()) if icon_font() else QFont(self.font())
        font.setPixelSize(16)
        qp.setFont(font)
        qp.setPen(QColor("#ffffff"))
        qp.drawText(QRectF(12, 0, 20, self.height()), Qt.AlignCenter, code if icon_font() else emoji)
        if self.isChecked():  # the page shown: a short accent bar on the left, as in Windows
            qp.setPen(Qt.NoPen)
            qp.setBrush(QColor(ACCENT))
            qp.drawRoundedRect(QRectF(0, self.height() / 2 - 8, 3, 16), 1.5, 1.5)
        if self.count:
            qp.setFont(self.font())
            qp.setPen(QColor(255, 255, 255, 150))
            qp.drawText(QRectF(0, 0, self.width() - 12, self.height()), Qt.AlignRight | Qt.AlignVCenter, self.count)

    def set_count(self, n):
        text = str(n) if n else ""
        if text != self.count:
            self.count = text
            self.update()


def win_build():
    return sys.getwindowsversion().build if sys.platform == "win32" else 0


def native_frame(w, mica):
    """Windows: a dark title bar that blends with the window and, from Windows 11 22H2, the Mica backdrop
    behind its translucent parts. Returns whether Mica is on."""
    if not win_build():
        return False
    import ctypes
    from ctypes import wintypes

    def attr(a, v):
        val = ctypes.c_int(v)
        return ctypes.windll.dwmapi.DwmSetWindowAttribute(wintypes.HWND(int(w.winId())), a, ctypes.byref(val),
                                                          ctypes.sizeof(val)) == 0
    try:
        attr(20, 1) or attr(19, 1)  # DWMWA_USE_IMMERSIVE_DARK_MODE (19 before Windows 10 20H1)
        if not (mica and attr(38, 2)):  # DWMWA_SYSTEMBACKDROP_TYPE: Mica
            return False

        class Margins(ctypes.Structure):
            _fields_ = [("left", ctypes.c_int), ("right", ctypes.c_int), ("top", ctypes.c_int), ("bottom", ctypes.c_int)]
        # Mica behind the whole window, not only its title bar
        return ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(wintypes.HWND(int(w.winId())),
                                                                 ctypes.byref(Margins(-1, -1, -1, -1))) == 0
    except (OSError, AttributeError):
        return False


class Hub(QWidget):
    """The window. go(page) shows a page; present() brings the window to the front."""

    def __init__(self, shop, catalogue, sizes, quit, autostart=None, icon=None, updates=None, market=None,
                 desktops=None, focus=None, exercises=None, thoughts=None, treasures=None, hold=lambda: None,
                 fetch=None, rough=None, todo=None, list_pet=None):
        super().__init__(objectName="hub")
        self.focus = focus  # the Focus sessions (focus.py), on the Play page; None: not offered
        self.exercises = exercises  # what a pet does with you in a break (exercises.py), on the Play page too; None: not offered
        self.thoughts, self.treasures = thoughts, treasures  # what a focus leaves behind (thoughts.py, treasures.py), same
        self.hold = hold  # opens the thought box
        self.fetch, self.rough = fetch, rough  # the ball (fetch.py) and Rough day (rough_day.py), on the Play page too
        self.todo, self.list_pet = todo, list_pet  # My list (todo.py, list_pet.py); None: not offered
        self.shop, self.catalogue = shop, catalogue
        self.updates = updates  # the Updates checker (pets.py), shown in Settings; None: no updates there
        self.market = market if market and market.available else None  # None: no marketplace anywhere
        self.setWindowTitle("Desktop Pets")
        if icon is not None:
            self.setWindowIcon(icon)
        self.setAttribute(Qt.WA_StyledBackground)
        self.mica = win_build() >= 22621  # Windows 11 22H2: the system draws Mica behind what we leave clear
        if self.mica:
            self.setAttribute(Qt.WA_TranslucentBackground)
        self.setProperty("mica", self.mica)
        # the window's own preferences (Settings), in the app's settings scope beside the shop's
        self.prefs = QSettings()
        self.palette = str(self.prefs.value("window/palette", DEFAULT_PALETTE))
        if self.palette not in PALETTES:
            self.palette = DEFAULT_PALETTE
        try:
            self.zoom = min(ZOOMS, key=lambda z: abs(z - float(self.prefs.value("window/zoom", 1.0))))
        except (TypeError, ValueError):
            self.zoom = 1.0
        self.back_to = "home"
        self.card = None  # the PetCard open, if any
        self.setStyleSheet(hub_css(self.palette, self.zoom))
        self.resize(940, 660)
        self.setMinimumSize(760, 520)
        self.looks = {}  # (pet or draft folder, anim, i, height, faded) -> pixmap

        root = QHBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(12)

        side = QVBoxLayout()  # the app's pages; while Settings is open, its sections take its place
        side.setContentsMargins(0, 10, 0, 2)
        side.setSpacing(4)
        brand = QHBoxLayout()
        brand.setContentsMargins(8, 0, 0, 0)
        brand.setSpacing(10)
        mark = QLabel(fixedSize=QSize(28, 28))
        mark.setPixmap(brand_mark())
        brand.addWidget(mark)
        brand.addWidget(label("Desktop Pets", "brand"), 1)
        side.addLayout(brand)
        side.addSpacing(16)
        self.nav = QButtonGroup(self)
        self.pages = QStackedWidget()
        self.page = {}
        top = (("home", "Home", HomePage(self)), ("pets", "Pets", PetsPage(self)), ("families", "Families", FamiliesPage(self)),
               ("add", "Add a pet", AddPage(self)), ("play", "Play", PlayPage(self, sizes, desktops)))
        if self.market:
            from market_page import MarketPage  # here: it builds on this module
            from friends_page import FriendsPage
            top = (*top[:4], ("market", "Marketplace", MarketPage(self)), ("friends", "Friends", FriendsPage(self)), *top[4:])
        if self.todo:
            from list_page import ListPage
            top = (top[0], ("list", "My list", ListPage(self)), *top[1:])
        bottom = (("settings", "Settings", SettingsPage(self, autostart, quit)),)
        for items in (top, bottom):  # like Windows' own apps: the pages on top, Settings at the bottom
            for key, text, page in items:
                b = NavButton(key, text, lambda _=False, k=key: self.go(k))
                self.nav.addButton(b)
                side.addWidget(b)
                self.page[key] = page
                self.pages.addWidget(page)
            if items is top:
                side.addStretch()
        side.addSpacing(6)
        self.status = QFrame(objectName="status")  # how many pets are out, one of them walking beside it
        st = QHBoxLayout(self.status)
        st.setContentsMargins(10, 4, 12, 4)
        st.setSpacing(8)
        self.status_pet = QLabel(fixedSize=QSize(30, 30), alignment=Qt.AlignCenter)
        self.status_text = label("", "statusText")
        st.addWidget(self.status_pet)
        st.addWidget(self.status_text, 1)
        side.addWidget(self.status)
        self.main_side = QWidget()
        self.main_side.setLayout(side)
        self.sidebar = QStackedWidget()
        self.sidebar.setFixedWidth(200)
        self.sidebar.addWidget(self.main_side)
        self.sidebar.addWidget(self.page["settings"].nav)
        root.addWidget(self.sidebar)

        content = QFrame(objectName="content")
        c = QVBoxLayout(content)
        c.setContentsMargins(0, 0, 0, 0)
        c.addWidget(self.pages)
        root.addWidget(content, 1)

        self.frame_i = 0
        self.timer = QTimer(self, interval=110)
        self.timer.timeout.connect(self.tick)
        for keys, step in ((("Ctrl++", "Ctrl+="), 1), (("Ctrl+-",), -1), (("Ctrl+0",), 0)):
            for k in keys:
                QShortcut(QKeySequence(k), self, lambda step=step: self.step_zoom(step))
        shop.subscribe(self.refresh)
        self.refresh()
        self.go("home")

    # pages
    def go(self, key):
        if key != "settings":
            self.back_to = key
        self.sidebar.setCurrentWidget(self.page["settings"].nav if key == "settings" else self.main_side)
        self.pages.setCurrentWidget(self.page[key])
        for b in self.nav.buttons():
            b.setChecked(b.key == key)
        self.tick(advance=False)

    def show_thoughts(self):
        """Where the thoughts kept during a focus are read and ticked away."""
        self.go("play")
        self.present()
        self.thoughts.given()
        self.page["play"].scroll.verticalScrollBar().setValue(0)  # they are on top

    def show_list(self):
        self.go("list")
        self.present()

    def nav_button(self, key):
        return next(b for b in self.nav.buttons() if b.key == key)

    def offer(self, key, on):
        """Puts one of the marketplace's pages in the sidebar, or takes it out: then nobody is left on it."""
        self.nav_button(key).setVisible(on)
        if not on and self.back_to == key:
            self.back_to = "market"
        if not on and self.pages.currentWidget() is self.page[key]:
            self.go("market")

    def open_card(self, pet, add=None):
        """A pet's card, or a new arrival's; add(): what its Add to shop does."""
        from pet_card import PetCard  # here: it builds on this module
        self.card = PetCard(self, pet, add)
        self.card.finished.connect(self.card_closed)
        self.card.open()

    def card_closed(self):
        self.card = None

    def open_file(self, path):
        """A pet file opened from outside the app: its card, as from Add a pet. What is being edited is finished first."""
        if self.page["add"].manager or (self.card and self.card.editing):
            QTimer.singleShot(500, self, lambda: self.open_file(path))
            return
        if self.card:
            self.card.done(0)
        self.go("add")
        self.page["add"].load(path)

    # the marketplace
    def origin(self, pet):
        """Where a pet came from, if it was shared (market.origin); None without a marketplace."""
        return origin(self.catalogue.folder_of(pet)) if self.market else None

    def share_pet(self, pet, parent=None, with_friends=False):
        from market_page import share_pet_dialog
        self.dialog = share_pet_dialog(self, pet, parent, with_friends)
        self.dialog.open()

    def share_family(self, name):
        from market_page import share_family_dialog
        self.dialog = share_family_dialog(self, name)
        self.dialog.open()

    def back(self):
        """Out of Settings, to the page it was opened from."""
        self.go(self.back_to)

    # preferences (Settings)
    def set_palette(self, key):
        self.palette = key
        self.prefs.setValue("window/palette", key)
        self.restyle()

    def set_zoom(self, zoom):
        self.zoom = zoom
        self.prefs.setValue("window/zoom", zoom)
        self.restyle()

    def step_zoom(self, step):
        i = ZOOMS.index(self.zoom)
        self.set_zoom(ZOOMS[min(len(ZOOMS) - 1, max(0, i + step))] if step else 1.0)

    def restyle(self):
        self.setStyleSheet(hub_css(self.palette, self.zoom))
        self.page["settings"].refresh()

    def refresh(self):
        """The Shop changed: forget looks of pets that left or were redrawn, then let every page re-read it."""
        names = set(self.shop.names())
        if self.card:
            self.card.refresh()
        keep = names - {self.shop.redrawn}
        self.looks = {k: v for k, v in self.looks.items() if not isinstance(k[0], str) or k[0] in keep}
        for p in self.page.values():
            p.refresh()
        out = len(self.shop.out())
        self.status_text.setText(f"<b style='color:#ffffff'>{out}</b> pet{'s' * (out != 1)} out" if out
                                 else "Everyone's home")
        self.nav_button("pets").set_count(len(names))
        self.tick_status()

    def tick_status(self):
        out, names = self.shop.out(), self.shop.names()
        if out:
            self.status_pet.setPixmap(self.look(out[0], "walk", self.frame_i, 26))
        elif names:  # everyone's home: one of them asleep
            self.status_pet.setPixmap(self.look(names[0], "sleep", self.frame_i, 26, faded=True))
        else:
            self.status_pet.clear()

    def present(self):
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    # looks
    def look(self, pet, anim, i, height, faded=False):
        """A pet's (or a new arrival's) frame at a given height, cached."""
        key = (pet if isinstance(pet, str) else pet.folder, anim, i, height, faded)
        if key not in self.looks:
            dpr = self.devicePixelRatioF() or 1.0
            src = QPixmap(str(self.catalogue.frame(pet, anim, i)))
            pm = src.scaledToHeight(round(height * dpr), Qt.SmoothTransformation) if not src.isNull() else src
            if faded and not pm.isNull():
                dim = QPixmap(pm.size())
                dim.fill(Qt.transparent)
                qp = QPainter(dim)
                qp.setOpacity(0.4)
                qp.drawPixmap(0, 0, pm)
                qp.end()
                pm = dim
            pm.setDevicePixelRatio(dpr)
            self.looks[key] = pm
        return self.looks[key]

    def forget_drafts(self):
        self.looks = {k: v for k, v in self.looks.items() if isinstance(k[0], str)}

    def tick(self, advance=True):
        if advance:
            self.frame_i = (self.frame_i + 1) % 6
        page = self.pages.currentWidget()
        if hasattr(page, "tick"):
            page.tick(self.frame_i)
        if self.sidebar.currentWidget() is self.main_side:
            self.tick_status()

    def showEvent(self, e):
        if not getattr(self, "framed", False):
            self.framed = True
            if not native_frame(self, self.mica) and self.mica:  # Mica refused: an opaque window then
                self.mica = False
                self.setAttribute(Qt.WA_TranslucentBackground, False)
                self.setProperty("mica", False)
                repolish(self)
        self.timer.start()
        super().showEvent(e)

    def closeEvent(self, e):  # closing hides the window; the app goes on in the tray
        super().closeEvent(e)
        if getattr(self, "on_close", None):
            self.on_close()

    def hideEvent(self, e):
        self.timer.stop()
        if not e.spontaneous():  # closed (not minimized): it opens on Home next time
            self.go("home")
        super().hideEvent(e)
