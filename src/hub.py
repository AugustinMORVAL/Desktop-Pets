"""The Desktop Pets window: a steady place to manage the pet shop, sidebar on the left, one page per topic.

The tray pop-up is quick but fragile on Windows (focus, clicks outside); this is an ordinary window that
stays until you close it. It drives the same Shop and Catalogue as the pop-up, so both always agree.
New pages go in Hub.PAGES. Imports nothing from pets.py: that module runs as __main__.
"""
import random
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QEvent, QPointF, QRectF, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QFontDatabase, QGuiApplication, QIcon, QLinearGradient,
                           QPainter, QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QComboBox, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QSizePolicy,
                               QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from catalogue import ANIMS, FRAMES, BadSheet, CatalogueError, clean_name, say, title_of
from pet_life import SCREEN_FPS
from sheet_prompt import AI_TOOLS, prefills, sheet_prompt, tool_url
from shop import FamilyError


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
QWidget#hub { background: #202020; }
QWidget#hub[mica="true"] { background: transparent; }
QLabel#brand { font-size: 14px; font-weight: 600; padding-left: 6px; }
QPushButton#nav {
    text-align: left; border: none; border-radius: 4px; padding: 9px 12px 9px 44px;
    background: transparent; color: #ffffff; font-size: 14px;
}
QPushButton#nav:hover { background: rgba(255, 255, 255, 15); }
QPushButton#nav:pressed { background: rgba(255, 255, 255, 10); color: #c5c5c5; }
QPushButton#nav:checked { background: rgba(255, 255, 255, 15); }
QFrame#content { background: rgba(58, 58, 58, 77); border: 1px solid rgba(0, 0, 0, 25); border-radius: 8px; }
QFrame#group { background: rgba(255, 255, 255, 13); border: 1px solid rgba(0, 0, 0, 51); border-radius: 8px; }
QFrame#row { background: transparent; border: none; }
QFrame#line { background: rgba(0, 0, 0, 60); border: none; max-height: 1px; min-height: 1px; }
QLabel#heroTitle { font-family: "Segoe UI Variable Display", "Segoe UI"; font-size: 28px; font-weight: 600;
                   background: transparent; }
QLabel#heroSub { color: #e3d6c8; font-size: 14px; background: transparent; }
QLabel#section { font-size: 14px; font-weight: 600; padding-top: 6px; }
QLabel#rowTitle { font-size: 14px; }
QLabel#rowSub { color: #c5c5c5; font-size: 12px; }
QLabel#rowSub[error="true"] { color: #ff99a4; }
QLabel#empty { color: #c5c5c5; font-size: 14px; padding: 18px; }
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
QPushButton#ghost:disabled { color: rgba(255, 255, 255, 93); }
QToolButton#icon[armed="true"] { background: #c42b1c; border-color: #c42b1c; color: #ffffff; }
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
QToolButton#chip {
    background: rgba(255, 255, 255, 15); border: 1px solid rgba(255, 255, 255, 18); border-radius: 4px;
    padding: 4px 10px 4px 4px; color: #ffffff;
}
QToolButton#chip:hover { background: rgba(255, 255, 255, 21); }
QToolButton#chip:checked { background: ACCENT; border-color: ACCENT; color: ACCENT_INK; font-weight: 600; }
QLabel#chipSpecies { color: #c5c5c5; font-size: 12px; font-weight: 600; padding-top: 6px; }
QLineEdit, QComboBox {
    background: rgba(255, 255, 255, 15); border: 1px solid rgba(255, 255, 255, 18);
    border-bottom: 1px solid rgba(255, 255, 255, 140); border-radius: 4px; padding: 5px 10px;
    selection-background-color: ACCENT; selection-color: ACCENT_INK;
}
QLineEdit:hover, QComboBox:hover { background: rgba(255, 255, 255, 21); }
QLineEdit:focus, QComboBox:focus { background: #1f1f1f; border-bottom: 2px solid ACCENT; }
QComboBox QAbstractItemView {
    background: #2c2c2c; border: 1px solid rgba(0, 0, 0, 51); border-radius: 8px; padding: 4px;
    selection-background-color: rgba(255, 255, 255, 15);
}
QLabel#status { background: rgba(255, 255, 255, 13); border: 1px solid rgba(0, 0, 0, 51); border-radius: 8px;
                padding: 8px 12px; color: #c5c5c5; }
QToolTip { background: #2c2c2c; color: #ffffff; border: 1px solid rgba(0, 0, 0, 51); padding: 4px 8px; }
QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 6px; margin: 4px 2px 4px 0; }
QScrollBar::handle:vertical { background: rgba(255, 255, 255, 110); border-radius: 2px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
""".replace("ACCENT_INK", ACCENT_INK).replace("ACCENT", ACCENT)


def label(text, name, **kw):
    return QLabel(text, objectName=name, **kw)


def button(text, name, slot, kind=QPushButton):
    b = kind(objectName=name, text=text)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(slot)
    return b


# Segoe Fluent Icons (Windows 11; Segoe MDL2 Assets on Windows 10): the glyphs Windows' own apps use.
# Elsewhere, an emoji stands in.
GLYPHS = {"pets": ("\uEB51", "🐶"), "families": ("\uE716", "🏠"), "add": ("\uE710", "＋"), "play": ("\uE7FC", "🧶"),
          "settings": ("\uE713", "⚙"), "rename": ("\uE70F", "✎"), "remove": ("\uE74D", "🗑"),
          "members": ("\uE716", "🐾"), "closed": ("\uE76C", "▸"), "open": ("\uE70D", "▾")}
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
        hover = self.underMouse()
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


class Hero(QFrame):
    """A page's banner: a warm night sky, the page's title, and pets walking in its corner."""

    def __init__(self, title, sub=""):
        super().__init__()
        self.setMinimumHeight(110)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)  # as tall as its content, never more
        self.walkers = []
        rnd = random.Random(title)
        self.stars = [(rnd.random(), rnd.random(), rnd.choice((1.0, 1.4, 1.8))) for _ in range(34)]
        self.side = None
        lay = self.lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 22, 26, 20)
        lay.setSpacing(6)
        lay.addWidget(label(title, "heroTitle"))
        self.sub = label(sub, "heroSub", wordWrap=True)
        lay.addWidget(self.sub)
        lay.addStretch()
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        lay.addLayout(self.actions)

    def add_action(self, b):
        self.setMinimumHeight(150)  # room for the buttons and the pets walking beside them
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
        self.lay.setContentsMargins(26, 22, room, 20)
        if w and w.isVisibleTo(self):
            self.setMinimumHeight(max(150, w.height() + 28))
        self.place_side()

    def place_side(self):
        if self.side:
            self.side.move(self.width() - 26 - self.side.width(), (self.height() - self.side.height()) // 2)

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
        sky = QLinearGradient(r.topLeft(), r.bottomRight())
        sky.setColorAt(0, QColor("#1a1410"))
        sky.setColorAt(0.6, QColor("#2e1f13"))
        sky.setColorAt(1, QColor("#4a2e17"))
        path = QPainterPath()
        path.addRoundedRect(r, 8, 8)
        qp.fillPath(path, sky)
        qp.setPen(Qt.NoPen)
        for x, y, s in self.stars:
            qp.setBrush(QColor(255, 210, 150, 90 + int(60 * s)))
            qp.drawEllipse(QPointF(r.left() + x * r.width(), r.top() + y * r.height()), s, s)
        qp.setPen(QColor("#3a2c20"))
        qp.setBrush(Qt.NoBrush)
        qp.drawPath(path)
        # pets walking in place along the bottom right, as if on a little stage
        x = r.right() - 24
        for pm in reversed(self.walkers):
            dpr = pm.devicePixelRatio()
            w, h = pm.width() / dpr, pm.height() / dpr
            x -= w
            if x < r.width() * 0.45:
                break
            qp.drawPixmap(QRectF(x, r.bottom() - 14 - h, w, h), pm, QRectF(pm.rect()))
            x -= 10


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


def setting(title, sub, *controls):
    """A row: title and hint on the left, its controls on the right."""
    row = QFrame(objectName="row")
    lay = QHBoxLayout(row)
    lay.setContentsMargins(16, 12, 16, 12)
    col = QVBoxLayout()
    col.setSpacing(2)
    col.addWidget(label(title, "rowTitle"))
    if sub:
        col.addWidget(label(sub, "rowSub", wordWrap=True))
    lay.addLayout(col, 1)
    for c in controls:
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

    COLS, CELL_H, LABEL_H, PET_H = 4, 112, 20, 80

    def __init__(self, hub):
        super().__init__()
        self.hub, self.pet = hub, None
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
                        f"{anim}  ·  {SCREEN_FPS[anim]} fps")


# ---------------------------------------------------------------- Pets page
class PetRow(QFrame):
    """One pet: how it looks now, its name, rename, remove, and a switch to let it out or bring it home."""

    def __init__(self, hub, pet):
        super().__init__(objectName="row")
        self.hub, self.pet = hub, pet
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 8, 16, 8)
        outer.setSpacing(10)
        lay = QHBoxLayout()
        lay.setSpacing(12)
        outer.addLayout(lay)
        self.pic = QLabel()
        self.pic.setFixedSize(56, 48)
        self.pic.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.pic)

        col = QVBoxLayout()
        col.setSpacing(1)
        self.name = label(title_of(pet), "rowTitle")
        self.edit = QLineEdit(title_of(pet))
        self.edit.hide()
        self.edit.returnPressed.connect(self.save)
        self.edit.installEventFilter(self)
        self.sub = label("", "rowSub")
        col.addWidget(self.name)
        col.addWidget(self.edit)
        col.addWidget(self.sub)
        lay.addLayout(col, 1)

        self.looks_btn = button("", "icon", self.toggle_looks, QToolButton)
        show(self.looks_btn, "closed", "Animations")
        self.looks_btn.setToolTip("See every animation of this pet")
        self.rename_btn = button("", "icon", self.rename, QToolButton)
        show(self.rename_btn, "rename", "Rename")
        self.remove_btn = button("", "icon", self.remove, QToolButton)
        show(self.remove_btn, "remove")
        self.remove_btn.setToolTip("Remove from the shop (its folder goes to the Trash)")
        self.disarm = QTimer(self, singleShot=True, interval=4000)
        self.disarm.timeout.connect(lambda: self.arm(False))
        self.switch = Switch(tip="Out on screen / at home")
        self.switch.toggled.connect(lambda _: hub.shop.toggle(pet))
        for w in (self.looks_btn, self.rename_btn, self.remove_btn, self.switch):
            lay.addWidget(w, 0, Qt.AlignVCenter)
        self.looks = AnimSheet(hub)
        self.looks.hide()
        outer.addWidget(self.looks)

    def toggle_looks(self):
        on = not self.looks.isVisible()
        self.looks.setVisible(on)
        show(self.looks_btn, "open" if on else "closed", "Animations")
        if on:
            self.looks.show_pet(self.pet)

    def show_state(self):
        out = self.hub.shop.is_out(self.pet)
        self.switch.blockSignals(True)
        self.switch.setChecked(out)
        self.switch.blockSignals(False)
        if self.sub.property("error"):
            return
        where = "Out on screen" if out else "At home"
        fams = self.hub.shop.families_of(self.pet)
        self.sub.setText(where + (f"  ·  in {', '.join(fams)}" if fams else ""))

    def tick(self, i):
        out = self.hub.shop.is_out(self.pet)
        self.pic.setPixmap(self.hub.look(self.pet, "walk", i, 40) if out else self.hub.look(self.pet, "sit", 5, 40, faded=True))

    # rename in place
    def rename(self):
        editing = not self.edit.isVisible()
        self.name.setVisible(not editing)
        self.edit.setVisible(editing)
        show(self.rename_btn, None if editing else "rename", "Save" if editing else "Rename")
        if editing:
            self.edit.setText(title_of(self.pet))
            self.edit.selectAll()
            self.edit.setFocus()
        else:
            self.save()

    def save(self):
        err = rename_pet(self.hub.shop, self.hub.catalogue, self.pet, self.edit.text())
        if not err:  # renamed: the page rebuilds its rows (same name: nothing changed, just stop editing)
            self.cancel()
            return
        self.sub.setProperty("error", True)  # this row stays: show why, keep editing
        self.sub.setText(err)
        repolish(self.sub)
        self.name.hide()
        self.edit.show()
        show(self.rename_btn, None, "Save")
        self.edit.setFocus()

    def cancel(self):
        self.edit.hide()
        self.name.show()
        show(self.rename_btn, "rename", "Rename")
        self.sub.setProperty("error", False)
        repolish(self.sub)
        self.hub.refresh()

    def eventFilter(self, obj, e):
        if obj is self.edit and e.type() == QEvent.KeyPress and e.key() == Qt.Key_Escape:
            self.cancel()
            return True
        return False

    # remove: the first click arms the button, a second one within 4 s removes
    def arm(self, on):
        self.remove_btn.setProperty("armed", on)
        show(self.remove_btn, None if on else "remove", f"Remove {title_of(self.pet)}?" if on else "")
        repolish(self.remove_btn)

    def remove(self):
        if not self.remove_btn.property("armed"):
            self.arm(True)
            self.disarm.start()
            return
        err = remove_pet(self.hub.shop, self.hub.catalogue, self.pet)
        if err:
            self.arm(False)
            self.sub.setProperty("error", True)
            self.sub.setText(err)
            repolish(self.sub)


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
                              "Flip a switch to let a pet out or bring it home.")
        for row in self.rows.values():
            row.show_state()

    def rebuild(self, species):
        while self.sections.count():
            w = self.sections.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.rows = {}
        if not species:
            self.sections.addWidget(label("No pets yet: add one from a sprite sheet.", "empty"))
            return
        for sp in species:  # one section per species, like a category
            self.sections.addWidget(label(f"{title_of(sp.name)}  ·  {len(sp.pets)}", "section"))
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
        for w in (self.let_btn, self.pets_btn, self.rename_btn, self.remove_btn):
            head.addWidget(w, 0, Qt.AlignVCenter)
        outer.addLayout(head)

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
            self.boxes_lay.addWidget(label("No families yet: name one above.", "empty"))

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

        lay.addWidget(label("New pet", "section"))
        box = group()
        self.pic = QLabel(objectName="empty", alignment=Qt.AlignCenter)
        self.pic.setMinimumHeight(90)
        self.pic.setText("No sheet chosen yet.")
        preview = QWidget()
        pv = QVBoxLayout(preview)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(0)
        pv.addWidget(self.pic)
        self.looks = AnimSheet(hub)
        self.looks_row = QFrame(objectName="row")
        lr = QVBoxLayout(self.looks_row)
        lr.setContentsMargins(16, 12, 16, 12)
        lr.setSpacing(8)
        lr.addWidget(label("Every animation: check each one stands on its line, faces right and isn't cut off.", "rowSub",
                           wordWrap=True))
        lr.addWidget(self.looks)
        pv.addWidget(self.looks_row)
        add_row(box, preview)
        self.name = QLineEdit(placeholderText="Its name")
        self.name.setMinimumWidth(220)
        self.name.returnPressed.connect(self.add)
        add_row(box, setting("Name", "Letters and numbers; unique in the whole shop.", self.name))
        self.species = QComboBox(editable=True)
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
        outer.addWidget(scrolling(body))
        self.poll = QTimer(self, interval=100)
        self.poll.timeout.connect(self.check)
        self.reset()

    def refresh(self):
        names = self.hub.shop.names()
        pet = "golden" if "golden" in names else next(iter(sorted(names)), None)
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
                                              "Images (*.png *.webp *.jpg *.jpeg)")
        if path:
            self.load(path)

    def load(self, path):
        self.drop_draft()
        self.failure = None
        self.say("")
        self.pic.setPixmap(QPixmap())
        self.pic.setText("Cutting the sheet into frames…")
        self.looks_row.hide()
        self.worker = threading.Thread(target=self.unpack, args=(path,), daemon=True)
        self.worker.start()
        self.poll.start()

    def unpack(self, sheet):  # background thread: the catalogue only writes inside the new draft folder
        try:
            self.draft = self.hub.catalogue.unpack(sheet)
        except BadSheet as e:
            self.failure = e

    def check(self):
        if self.worker and self.worker.is_alive():
            return
        self.poll.stop()
        self.worker = None
        if self.failure is not None:
            self.pic.setText("That sheet didn't work.")
            self.say(f"Couldn't cut frames from it: {self.failure.reason}")
            return
        if self.draft:
            self.looks.show_pet(self.draft)
            self.looks_row.show()
            self.name.setText(title_of(self.draft.suggested_name))
            self.name.selectAll()
            self.name.setFocus()
            self.add_btn.setEnabled(True)
            self.cancel_btn.setEnabled(True)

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
        self.name.clear()
        self.species.setEditText("")
        for chip in self.fam_chips.values():
            chip.setChecked(False)
        self.add_btn.setEnabled(False)
        self.cancel_btn.setEnabled(False)


# ---------------------------------------------------------------- Play page
class PlayPage(QWidget):
    INTERACTIONS = (("🔔", "Call", "call"), ("🍪", "Treat", "treat"), ("🧶", "Play", "play"), ("🛏️", "Nap", "nap"))

    def __init__(self, hub, sizes):
        super().__init__()
        self.hub = hub
        body, lay = page_body()
        lay.addWidget(Hero("Play", "Everything here is for every pet that is out on screen."))

        lay.addWidget(label("Interactions", "section"))
        grid = QGridLayout()
        grid.setSpacing(10)
        for i, (emoji, text, action) in enumerate(self.INTERACTIONS):
            grid.addWidget(button(f"{emoji}\n{text}", "play", lambda _=False, a=action: hub.shop.interact(a)), 0, i)
        lay.addLayout(grid)

        lay.addWidget(label("Behaviour", "section"))
        box = group()
        self.chase = Switch(hub.shop.chase)
        self.chase.toggled.connect(hub.shop.set_chase)
        add_row(box, setting("Chase the mouse", "Wave the mouse quickly near a pet and it runs after it.", self.chase))
        seg = QWidget()
        seg_lay = QHBoxLayout(seg)
        seg_lay.setContentsMargins(0, 0, 0, 0)
        seg_lay.setSpacing(0)
        self.sizes = QButtonGroup(self)
        for name, scale in sizes.items():
            b = button(name, "seg", lambda _=False, s=scale: hub.shop.set_size(s), QToolButton)
            b.setCheckable(True)
            b.scale = scale
            self.sizes.addButton(b)
            seg_lay.addWidget(b)
        add_row(box, setting("Size", "How big pets are drawn on screen.", seg))
        lay.addWidget(box)
        lay.addStretch()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrolling(body))

    def refresh(self):
        shop = self.hub.shop
        self.chase.blockSignals(True)
        self.chase.setChecked(shop.chase)
        self.chase.blockSignals(False)
        for b in self.sizes.buttons():
            b.setChecked(abs(b.scale - shop.size) < 1e-3)


# ---------------------------------------------------------------- Settings page
class SettingsPage(QWidget):
    def __init__(self, hub, autostart, quit):
        super().__init__()
        body, lay = page_body()
        lay.addWidget(Hero("Settings"))
        if autostart:
            enabled, set_enabled = autostart
            lay.addWidget(label("Windows", "section"))
            box = group()
            sw = Switch(enabled())
            sw.toggled.connect(set_enabled)
            add_row(box, setting("Start with Windows", "Your pets come out when you log in.", sw))
            lay.addWidget(box)

        lay.addWidget(label("Pets", "section"))
        box = group()
        root = hub.catalogue.root
        add_row(box, setting("Pets folder", str(root), button("Open folder", "ghost",
                lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(root))))))
        lay.addWidget(box)

        lay.addWidget(label("App", "section"))
        box = group()
        add_row(box, setting("Quit Desktop Pets", "Every pet goes home and the tray icon goes away.",
                             button("Quit", "danger", quit)))
        lay.addWidget(box)
        lay.addStretch()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrolling(body))

    def refresh(self):
        pass


# ---------------------------------------------------------------- the window
class NavButton(QPushButton):
    """A sidebar entry as in Windows' own apps: an icon and its page's name; the page shown is highlighted."""

    def __init__(self, key, text, slot):
        super().__init__(text, objectName="nav", checkable=True)
        self.key = key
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

    def __init__(self, shop, catalogue, sizes, quit, autostart=None, icon=None):
        super().__init__(objectName="hub")
        self.shop, self.catalogue = shop, catalogue
        self.setWindowTitle("Desktop Pets")
        if icon is not None:
            self.setWindowIcon(icon)
        self.setAttribute(Qt.WA_StyledBackground)
        self.mica = win_build() >= 22621  # Windows 11 22H2: the system draws Mica behind what we leave clear
        if self.mica:
            self.setAttribute(Qt.WA_TranslucentBackground)
        self.setProperty("mica", self.mica)
        self.setStyleSheet(HUB_CSS)
        self.resize(940, 660)
        self.setMinimumSize(760, 520)
        self.looks = {}  # (pet or draft folder, anim, i, height, faded) -> pixmap

        root = QHBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(12)

        side = QVBoxLayout()
        side.setContentsMargins(0, 10, 0, 2)
        side.setSpacing(4)
        side.addWidget(label("🐾  Desktop Pets", "brand"))
        side.addSpacing(16)
        self.nav = QButtonGroup(self)
        self.pages = QStackedWidget()
        self.page = {}
        top = (("pets", "Pets", PetsPage(self)), ("families", "Families", FamiliesPage(self)),
               ("add", "Add a pet", AddPage(self)), ("play", "Play", PlayPage(self, sizes)))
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
        self.status = label("", "status")
        side.addWidget(self.status)
        sidebar = QWidget()
        sidebar.setFixedWidth(200)
        sidebar.setLayout(side)
        root.addWidget(sidebar)

        content = QFrame(objectName="content")
        c = QVBoxLayout(content)
        c.setContentsMargins(0, 0, 0, 0)
        c.addWidget(self.pages)
        root.addWidget(content, 1)

        self.frame_i = 0
        self.timer = QTimer(self, interval=110)
        self.timer.timeout.connect(self.tick)
        shop.subscribe(self.refresh)
        self.refresh()
        self.go("pets")

    # pages
    def go(self, key):
        self.pages.setCurrentWidget(self.page[key])
        for b in self.nav.buttons():
            b.setChecked(b.key == key)
        self.tick(advance=False)

    def refresh(self):
        """The Shop changed: forget looks of pets that left, then let every page re-read it."""
        names = set(self.shop.names())
        self.looks = {k: v for k, v in self.looks.items() if not isinstance(k[0], str) or k[0] in names}
        for p in self.page.values():
            p.refresh()
        out = len(self.shop.out())
        self.status.setText(f"<span style='color:{'#6ccb5f' if out else '#9d9d9d'}'>●</span>  "
                            f"{out} pet{'s' * (out != 1)} out")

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

    def hideEvent(self, e):
        self.timer.stop()
        super().hideEvent(e)
