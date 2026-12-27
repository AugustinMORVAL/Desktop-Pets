"""A pet's card: in the pet shop's window, doing whatever you pick, with what its maker says about it.
For the pets you have and those in a pet file; the marketplace's own details (market_page.py) use its window too."""
from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QDialog, QGridLayout, QHBoxLayout, QLineEdit, QToolButton, QVBoxLayout,
                               QWidget)

import pet_bio
from catalogue import ANIMS, Draft, title_of
from hub import Hero, add_row, button, group, paw_pixmap, paw_spots, plain, setting, shop_front
from market import origin
from pet_life import card_frame


def draw_standing(qp, strip, i, frames, room, ground):
    """Frame i of `frames` side by side, standing on `ground`, centred in `room` and as large as fits; a paw while
    there is none."""
    if strip.isNull():
        qp.drawPixmap(QPointF(room.center().x() - 10, room.center().y() - 10), paw_pixmap(20))
        return
    fw, fh = strip.width() / frames, strip.height()
    k = min(room.height() / fh, room.width() / fw)
    qp.drawPixmap(QRectF(room.center().x() - fw * k / 2, ground - fh * k, fw * k, fh * k), strip,
                  QRectF((i % frames) * fw, 0, fw, fh))


def fit_height(dialog):
    """As tall as its content at its width. adjustSize() guesses wrong when a text wraps, and squeezes the rest."""
    lay = dialog.layout()
    lay.invalidate()
    lay.activate()
    dialog.setFixedHeight(lay.heightForWidth(dialog.width()) if lay.hasHeightForWidth() else lay.sizeHint().height())


class Showcase(QWidget):
    """The pet shop's window, with a pet in it."""

    def __init__(self, seed):
        super().__init__()
        self.strip, self.i, self.frames, self.paws = QPixmap(), 0, 1, paw_spots(seed)
        self.setFixedHeight(200)

    def show_frame(self, strip, i=0, frames=1):
        """Frame i of a picture holding `frames` of them side by side."""
        self.strip, self.i, self.frames = strip, i, frames
        self.update()

    def paintEvent(self, _):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        qp.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        shelf = shop_front(qp, r, self.paws)
        top = r.top() + Hero.AWNING + Hero.SCALLOP + 6
        draw_standing(qp, self.strip, self.i, self.frames,
                      QRectF(r.left() + 20, top, r.width() - 40, shelf.top() - top), shelf.top() + 1)


class ActionShow(QWidget):
    """A pet you have (or a new arrival) in the window, and a button for each thing it can do."""

    PER_ROW, PET_H = 4, 160

    def __init__(self, hub, pet, seed, anim="walk"):
        super().__init__()
        self.hub, self.pet, self.anim = hub, pet, anim
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.showcase = Showcase(seed)
        lay.addWidget(self.showcase)
        grid = QGridLayout()
        grid.setSpacing(6)
        self.group = QButtonGroup(self)
        self.actions = {}
        for n, a in enumerate(ANIMS):
            b = button(title_of(a), "action", lambda _=False, a=a: self.act(a), QToolButton)
            b.setCheckable(True)
            b.setSizePolicy(b.sizePolicy().Policy.Expanding, b.sizePolicy().Policy.Fixed)
            self.group.addButton(b)
            self.actions[a] = b
            grid.addWidget(b, n // self.PER_ROW, n % self.PER_ROW)
        lay.addLayout(grid)
        self.clock = QElapsedTimer()
        self.timer = QTimer(self, interval=33)
        self.timer.timeout.connect(self.tick)
        self.act(anim)
        self.timer.start()

    def act(self, anim):
        self.anim = anim
        self.actions[anim].setChecked(True)
        self.clock.start()  # from its first frame
        self.tick()

    def tick(self):
        i = card_frame(self.anim, self.clock.elapsed() / 1000)
        self.showcase.show_frame(self.hub.look(self.pet, self.anim, i, self.PET_H))


class PetCard(QDialog):
    """The card of a pet you have, or of a new arrival (Draft): then add() puts it in the shop."""

    WIDTH = 440
    ASKS = {"text": ("Bio", "A line or two about it"), "character": ("Character", "e.g. greedy, a bit of a thief"),
            "likes": ("Favourite thing", "e.g. naps in the sun")}

    def __init__(self, hub, pet, add=None):
        super().__init__(hub, objectName="hub")
        self.hub, self.pet, self.add = hub, pet, add
        draft = isinstance(pet, Draft)
        self.folder = hub.catalogue.folder_of(pet)
        self.title = title_of(pet.suggested_name if draft else pet)
        self.species = pet.species if draft else hub.shop.species_of(pet)
        self.came = origin(self.folder)
        market = hub.market
        self.theirs = bool(self.came) and self.came["creator"] != (market.creator_id if market else "")
        self.bundled = not self.came and bool(market) and market.comes_with_app(self.folder)
        self.setWindowTitle(self.title)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setFixedWidth(self.WIDTH)
        self.ensurePolished()  # the fonts of the style sheet, before anything is measured
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(8)
        self.show_ = ActionShow(hub, pet, self.title)
        lay.addWidget(self.show_)
        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(plain(self.title, "heroTitle", wordWrap=True), 1)
        if self.species and title_of(self.species) != self.title:  # with no species, it is a species of its own
            pill = plain(title_of(self.species), "pill")
            pill.setFixedHeight(20)
            head.addWidget(pill, 0, Qt.AlignVCenter)
        lay.addLayout(head)
        self.by = plain(f"by {self.came['by']}" if self.theirs else "Came with the app" if self.bundled else
                        "Made by you", "rowSub")
        lay.addWidget(self.by)
        self.holder = QVBoxLayout()
        lay.addLayout(self.holder)
        self.body = None
        self.show_bio()

    def fill(self, body, *buttons):
        """The part under the name, then the buttons."""
        if self.body:
            self.holder.removeWidget(self.body)
            self.body.hide()
            self.body.deleteLater()
        self.body = body
        foot = QHBoxLayout()
        foot.setContentsMargins(0, 6, 0, 0)
        foot.addStretch()
        for b in buttons:
            b.setAutoDefault(False)
            foot.addWidget(b)
        body.layout().addLayout(foot)
        self.holder.addWidget(body)
        body.show()  # a hidden widget takes no room
        fit_height(self)

    def show_bio(self):
        bio = pet_bio.read(self.folder)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(6)
        self.lines = []
        if "text" in bio:
            self.lines.append(plain(bio["text"], "rowTitle", wordWrap=True))
        for key in ("character", "likes"):
            if key in bio:
                self.lines.append(plain(f"{self.ASKS[key][0]}: {bio[key]}", "rowSub", wordWrap=True))
        for line in self.lines:
            lay.addWidget(line)
        self.edit_btn = button("Edit its bio" if bio else "Write its bio", "ghost", self.edit_bio)
        self.edit_btn.setVisible(not self.theirs)  # its maker's words
        self.close_btn = button("Close", "ghost", self.reject)
        self.add_btn = button("Add to shop", "primary", self.add_it)
        self.add_btn.setVisible(self.add is not None)
        self.fill(body, self.edit_btn, self.close_btn, self.add_btn)

    def edit_bio(self):
        bio = pet_bio.read(self.folder)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 4, 0, 0)
        box = group()
        self.edits = {}
        for key, (title, example) in self.ASKS.items():
            edit = QLineEdit(bio.get(key, ""), placeholderText=example)
            edit.setMaxLength(pet_bio.FIELDS[key])
            edit.setMinimumWidth(240)
            edit.returnPressed.connect(self.save_bio)
            self.edits[key] = edit
            add_row(box, setting(title, "", edit))
        lay.addWidget(box)
        self.save_btn = button("Save", "primary", self.save_bio)
        self.fill(body, button("Cancel", "ghost", self.show_bio), self.save_btn)
        self.edits["text"].setFocus()

    def save_bio(self):
        pet_bio.write(self.folder, {k: e.text() for k, e in self.edits.items()})
        # on the next turn: showing the bio destroys the box still busy with Enter
        QTimer.singleShot(0, self, self.show_bio)

    def add_it(self):
        self.accept()
        self.add()
