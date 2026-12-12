"""The Desktop Pets window: a steady place to manage the pet shop, sidebar on the left, one page per topic.

The tray pop-up is quick but fragile on Windows (focus, clicks outside); this is an ordinary window that
stays until you close it. It drives the same Shop and Catalogue as the pop-up, so both always agree.
New pages go in Hub.PAGES. Imports nothing from pets.py: that module runs as __main__.
"""
import random
import threading
from pathlib import Path

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QLinearGradient, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QComboBox, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QSizePolicy, QStackedWidget,
                               QToolButton, QVBoxLayout, QWidget)

from catalogue import BadSheet, CatalogueError, clean_name, say, title_of


# ---------------------------------------------------------------- shop work shared with the pop-up
def rename_pet(shop, catalogue, old, text):
    """Returns an error message, or None when done."""
    try:
        entry = catalogue.rename(old, text)
    except CatalogueError as e:
        return say(e)
    shop.rename(old, entry.name, entry.family)
    return None


def remove_pet(shop, catalogue, name):
    """Brings the pet home, then sends it to the Trash. Returns an error message, or None when done."""
    if shop.is_out(name):
        shop.toggle(shop.family_of(name), name)
    try:
        catalogue.remove(name)
    except CatalogueError as e:
        return say(e)
    shop.remove(name)
    return None


# ---------------------------------------------------------------- look
ACCENT, ACCENT_INK = "#f0a35e", "#1b1208"
HUB_CSS = """
* { font-family: "Segoe UI", "Helvetica Neue", Arial; font-size: 13px; color: #efe6da; }
QWidget#hub { background: #161412; }
QLabel#brand { font-size: 17px; font-weight: 700; }
QLabel#navSection, QLabel#section { color: #8b8178; font-size: 11px; font-weight: 700; letter-spacing: 1.5px; }
QPushButton#nav {
    text-align: left; border: none; border-radius: 8px; padding: 7px 10px;
    background: transparent; color: #d9cfc4; font-size: 14px;
}
QPushButton#nav:hover { background: #221f1c; }
QPushButton#nav:checked { background: #2a2622; color: #ffffff; font-weight: 600; }
QFrame#content { background: #1b1917; border: 1px solid #2c2824; border-radius: 16px; }
QFrame#group { background: #211e1b; border: 1px solid #2f2a26; border-radius: 12px; }
QFrame#row { background: transparent; border: none; }
QFrame#line { background: #2f2a26; border: none; max-height: 1px; min-height: 1px; }
QLabel#heroTitle { font-size: 26px; font-weight: 700; background: transparent; }
QLabel#heroSub { color: #d7c7b6; font-size: 13px; background: transparent; }
QLabel#rowTitle { font-size: 14px; font-weight: 600; }
QLabel#rowSub { color: #9a8f84; font-size: 12px; }
QLabel#rowSub[error="true"] { color: #ff8a70; }
QLabel#empty { color: #9a8f84; font-size: 13px; padding: 18px; }
QPushButton#primary {
    background: ACCENT; color: ACCENT_INK; border: none; border-radius: 9px; padding: 8px 16px; font-weight: 700;
}
QPushButton#primary:hover { background: #f5b479; }
QPushButton#primary:disabled { background: #5a4a3c; color: #2a2016; }
QPushButton#ghost {
    background: #2a2622; border: 1px solid #3a342e; border-radius: 9px; padding: 7px 14px;
}
QPushButton#ghost:hover { background: #332e29; }
QPushButton#danger {
    background: transparent; border: 1px solid #6a3328; color: #ff8a70; border-radius: 9px; padding: 7px 14px;
}
QPushButton#danger:hover { background: #3a1f19; }
QPushButton#play {
    background: #211e1b; border: 1px solid #2f2a26; border-radius: 12px; padding: 14px 6px;
    font-size: 14px; font-weight: 600;
}
QPushButton#play:hover { background: #2a2622; border-color: #4a4038; }
QPushButton#play:pressed { background: #332e29; }
QToolButton#icon {
    background: #2a2622; border: 1px solid #3a342e; border-radius: 8px; padding: 4px 9px; font-size: 12px;
}
QToolButton#icon:hover { background: #332e29; }
QToolButton#icon[armed="true"] { background: #c4513b; border-color: #c4513b; color: #ffffff; }
QToolButton#seg {
    background: #2a2622; border: 1px solid #3a342e; padding: 6px 14px; border-radius: 0;
}
QToolButton#seg:checked { background: ACCENT; color: ACCENT_INK; font-weight: 700; border-color: ACCENT; }
QLineEdit, QComboBox {
    background: #141210; border: 1px solid #3a342e; border-radius: 8px; padding: 6px 8px;
    selection-background-color: ACCENT; selection-color: ACCENT_INK;
}
QLineEdit:focus, QComboBox:focus { border-color: ACCENT; }
QComboBox QAbstractItemView { background: #211e1b; border: 1px solid #3a342e; selection-background-color: #332e29; }
QLabel#status { background: #211e1b; border: 1px solid #2f2a26; border-radius: 10px; padding: 8px 10px; color: #cfc5ba; }
QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 4px 0; }
QScrollBar::handle:vertical { background: #3a342e; border-radius: 4px; min-height: 30px; }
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


def repolish(w):
    w.style().unpolish(w)
    w.style().polish(w)


class Switch(QAbstractButton):
    """An on/off switch, like a phone's."""

    def __init__(self, on=False, tip=""):
        super().__init__(checkable=True, checked=on, toolTip=tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(42, 24)

    def sizeHint(self):
        return QSize(42, 24)

    def paintEvent(self, _):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        qp.setPen(Qt.NoPen)
        qp.setBrush(QColor(ACCENT) if self.isChecked() else QColor("#3a342e"))
        qp.drawRoundedRect(QRectF(0, 0, 42, 24), 12, 12)
        qp.setBrush(QColor("#ffffff"))
        qp.drawEllipse(QRectF(21 if self.isChecked() else 3, 3, 18, 18))


class Hero(QFrame):
    """A page's banner: a warm night sky, the page's title, and pets walking in its corner."""

    def __init__(self, title, sub=""):
        super().__init__()
        self.setMinimumHeight(110)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)  # as tall as its content, never more
        self.walkers = []
        rnd = random.Random(title)
        self.stars = [(rnd.random(), rnd.random(), rnd.choice((1.0, 1.4, 1.8))) for _ in range(34)]
        lay = QVBoxLayout(self)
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
        path.addRoundedRect(r, 14, 14)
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


# ---------------------------------------------------------------- Pets page
class PetRow(QFrame):
    """One pet: how it looks now, its name, rename, remove, and a switch to let it out or bring it home."""

    def __init__(self, hub, pet, family):
        super().__init__(objectName="row")
        self.hub, self.pet, self.family = hub, pet, family
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 8, 16, 8)
        lay.setSpacing(12)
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

        self.rename_btn = button("✎  Rename", "icon", self.rename, QToolButton)
        self.remove_btn = button("🗑", "icon", self.remove, QToolButton)
        self.remove_btn.setToolTip("Remove from the shop (its folder goes to the Trash)")
        self.disarm = QTimer(self, singleShot=True, interval=4000)
        self.disarm.timeout.connect(lambda: self.arm(False))
        self.switch = Switch(tip="Out on screen / at home")
        self.switch.toggled.connect(lambda _: hub.shop.toggle(family, pet))
        for w in (self.rename_btn, self.remove_btn, self.switch):
            lay.addWidget(w, 0, Qt.AlignVCenter)

    def show_state(self, fam):
        out = self.hub.shop.is_out(self.pet)
        self.switch.blockSignals(True)
        self.switch.setChecked(out)
        self.switch.blockSignals(False)
        if self.sub.property("error"):
            return
        where = "Out on screen" if out else "At home"
        lead = len(fam.variants) > 1 and fam.lead == self.pet
        self.sub.setText(where + ("  ·  leads the family" if lead else ""))

    def tick(self, i):
        out = self.hub.shop.is_out(self.pet)
        self.pic.setPixmap(self.hub.look(self.pet, "walk", i, 40) if out else self.hub.look(self.pet, "sit", 5, 40, faded=True))

    # rename in place
    def rename(self):
        editing = not self.edit.isVisible()
        self.name.setVisible(not editing)
        self.edit.setVisible(editing)
        self.rename_btn.setText("Save" if editing else "✎  Rename")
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
        self.rename_btn.setText("Save")
        self.edit.setFocus()

    def cancel(self):
        self.edit.hide()
        self.name.show()
        self.rename_btn.setText("✎  Rename")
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
        self.remove_btn.setText(f"Remove {title_of(self.pet)}?" if on else "🗑")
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
        families = shop.families()
        roster = [(f.name, f.variants) for f in families]
        if roster != self.roster:
            self.rebuild(families)
            self.roster = roster
        n, out = len(shop.names()), len(shop.out())
        self.hero.sub.setText(f"{n} pet{'s' * (n != 1)}  ·  {out} out on screen.  "
                              "Flip a switch to let a pet out or bring it home.")
        for f in families:
            for v in f.variants:
                self.rows[v].show_state(f)

    def rebuild(self, families):
        while self.sections.count():
            w = self.sections.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.rows = {}
        if not families:
            self.sections.addWidget(label("No pets yet: add one from a sprite sheet.", "empty"))
            return
        lone = [f for f in families if len(f.variants) == 1]
        for f in [f for f in families if len(f.variants) > 1]:
            self.section(f"{title_of(f.name)} family  ·  {len(f.variants)}".upper(), [f])
        if lone:
            self.section("On their own", lone)

    def section(self, title, families):
        self.sections.addWidget(label(title.upper(), "section"))
        box = group()
        for f in families:
            for v in f.variants:
                self.rows[v] = PetRow(self.hub, v, f.name)
                add_row(box, self.rows[v])
        self.sections.addWidget(box)

    def tick(self, i):
        self.hero.set_walkers([self.hub.look(p, "walk", i, 56) for p in self.hub.shop.out()[:6]])
        for r in self.rows.values():
            r.tick(i)


# ---------------------------------------------------------------- Add a pet
class AddPage(QWidget):
    """Pick a sprite sheet, watch it walk, name it, maybe give it a family."""

    def __init__(self, hub):
        super().__init__()
        self.hub = hub
        self.draft = self.failure = None
        self.worker = None
        body, lay = page_body()
        hero = Hero("Add a pet", "A sprite sheet is one image of 6 columns × 8 rows: idle, walk, run, sit, sleep, "
                                 "jump, play, stretch, with the pet facing right. A plain background is removed.")
        hero.add_action(button("Choose a sprite sheet…", "primary", self.choose))
        hero.finish_actions()
        lay.addWidget(hero)

        lay.addWidget(label("NEW PET", "section"))
        box = group()
        self.pic = QLabel(objectName="empty", alignment=Qt.AlignCenter)
        self.pic.setMinimumHeight(90)
        self.pic.setText("No sheet chosen yet.")
        add_row(box, self.pic)
        self.name = QLineEdit(placeholderText="Its name")
        self.name.setMinimumWidth(220)
        self.name.returnPressed.connect(self.add)
        add_row(box, setting("Name", "Letters and numbers; unique in the whole shop.", self.name))
        self.family = QComboBox(editable=True)
        self.family.setInsertPolicy(QComboBox.NoInsert)
        self.family.setMinimumWidth(220)
        self.family.lineEdit().setPlaceholderText("None, or e.g. Dog, Pokémon…")
        add_row(box, setting("Family", "Optional. Pick one you have to add a variant, or type a new one.", self.family))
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
        typed = self.family.currentText()
        self.family.clear()
        for f in self.hub.shop.families():
            self.family.addItem(title_of(f.name), f.name)
        self.family.setCurrentIndex(-1)
        self.family.setEditText(typed)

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
        typed = self.family.currentText().strip()
        known = {title_of(f.name).lower(): f.name for f in self.hub.shop.families()}
        family = known.get(typed.lower()) or clean_name(typed) or None  # existing, new, or none
        try:
            entry = self.hub.catalogue.adopt(self.draft, self.name.text(), family)
        except CatalogueError as e:
            self.say(say(e))
            return
        self.draft = None
        self.reset()
        self.hub.shop.add(entry.name, entry.family)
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
        self.name.clear()
        self.family.setEditText("")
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

        lay.addWidget(label("INTERACTIONS", "section"))
        grid = QGridLayout()
        grid.setSpacing(10)
        for i, (emoji, text, action) in enumerate(self.INTERACTIONS):
            grid.addWidget(button(f"{emoji}\n{text}", "play", lambda _=False, a=action: hub.shop.interact(a)), 0, i)
        lay.addLayout(grid)

        lay.addWidget(label("BEHAVIOUR", "section"))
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
            lay.addWidget(label("WINDOWS", "section"))
            box = group()
            sw = Switch(enabled())
            sw.toggled.connect(set_enabled)
            add_row(box, setting("Start with Windows", "Your pets come out when you log in.", sw))
            lay.addWidget(box)

        lay.addWidget(label("PETS", "section"))
        box = group()
        root = hub.catalogue.root
        add_row(box, setting("Pets folder", str(root), button("Open", "ghost",
                lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(root))))))
        lay.addWidget(box)

        lay.addWidget(label("APP", "section"))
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
class Hub(QWidget):
    """The window. go(page) shows a page; present() brings the window to the front."""

    def __init__(self, shop, catalogue, sizes, quit, autostart=None, icon=None):
        super().__init__(objectName="hub")
        self.shop, self.catalogue = shop, catalogue
        self.setWindowTitle("Desktop Pets")
        if icon is not None:
            self.setWindowIcon(icon)
        self.setAttribute(Qt.WA_StyledBackground)
        self.setStyleSheet(HUB_CSS)
        self.resize(940, 660)
        self.setMinimumSize(760, 520)
        self.looks = {}  # (pet or draft folder, anim, i, height, faded) -> pixmap

        root = QHBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(12)

        side = QVBoxLayout()
        side.setContentsMargins(6, 14, 0, 2)
        side.setSpacing(2)
        side.addWidget(label("🐾  Desktop Pets", "brand"))
        side.addSpacing(14)
        self.nav = QButtonGroup(self)
        self.pages = QStackedWidget()
        self.page = {}
        pages = (("SHOP", (("pets", "🐶   Pets", PetsPage(self)),
                           ("add", "＋   Add a pet", AddPage(self)),
                           ("play", "🧶   Play", PlayPage(self, sizes)))),
                 ("APP", (("settings", "⚙   Settings", SettingsPage(self, autostart, quit)),)))
        for section, items in pages:
            side.addWidget(label(section, "navSection"))
            side.addSpacing(2)
            for key, text, page in items:
                b = button(text, "nav", lambda _=False, k=key: self.go(k))
                b.setCheckable(True)
                b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                b.key = key
                self.nav.addButton(b)
                side.addWidget(b)
                self.page[key] = page
                self.pages.addWidget(page)
            side.addSpacing(12)
        side.addStretch()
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
        self.status.setText(f"<span style='color:{'#6fd08c' if out else '#8b8178'}'>●</span>  "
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
        self.timer.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self.timer.stop()
        super().hideEvent(e)
