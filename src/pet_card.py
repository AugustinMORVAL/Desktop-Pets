"""A pet's card: in the pet shop's window, doing whatever you pick, with what its maker says about it.
For the pets you have and those in a pet file; the marketplace's own details (market_page.py) use its window too."""
from PySide6.QtCore import QElapsedTimer, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QDialog, QGridLayout, QHBoxLayout, QLineEdit, QToolButton, QVBoxLayout,
                               QWidget)

import pet_bio
from catalogue import ANIMS, BadSheet, Draft, clean_name, title_of
from hub import (AnimSheet, Hero, add_row, armed, button, group, paw_pixmap, paw_spots, plain, remove_pet, rename_pet, setting,
                 shop_front, tell)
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
    """A pet in the window, and a button for each thing it can do; or all of them at once. With no pet yet (None),
    whoever made this shows it walking, and ask() is called to fetch it once it is wanted: then arrived()."""

    PER_ROW, PET_H = 4, 160

    def __init__(self, hub, pet, seed, anim="walk", ask=None):
        super().__init__()
        self.hub, self.pet, self.anim, self.ask = hub, pet, anim, ask
        self.want_all = False  # all at once, as soon as the pet is here
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        self.showcase = Showcase(seed)
        lay.addWidget(self.showcase)
        self.choices = QWidget()
        grid = QGridLayout(self.choices)
        grid.setContentsMargins(0, 0, 0, 0)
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
        lay.addWidget(self.choices)
        self.sheet = AnimSheet(hub, speeds=False)
        self.sheet.hide()
        lay.addWidget(self.sheet)
        self.all_btn = button("", "link", lambda: self.show_all(self.sheet.isHidden()))
        lay.addWidget(self.all_btn, 0, Qt.AlignRight)
        self.show_all(False)
        self.clock = QElapsedTimer()
        self.timer = QTimer(self, interval=33)
        self.timer.timeout.connect(self.tick)
        self.act(anim)
        self.timer.start()

    def show_all(self, on):
        """Every animation side by side, or one in the window."""
        self.want_all = on
        if on and not self.pet:
            self.ask()
            return
        self.showcase.setVisible(not on)
        self.choices.setVisible(not on)
        self.sheet.show_pet(self.pet)
        self.sheet.setVisible(on)
        self.all_btn.setText("See one at a time" if on else "See them all at once")
        if isinstance(self.window(), QDialog):
            fit_height(self.window())

    def only_window(self, on):
        """Just the pet in the window, to leave room for something else."""
        if on:
            self.show_all(False)
        self.choices.setVisible(not on)
        self.all_btn.setVisible(not on)

    def arrived(self, pet):
        """What ask() went for; None when it couldn't be had."""
        self.pet = pet
        if not pet:
            self.act("walk")
        elif self.want_all:
            self.show_all(True)
        self.clock.start()

    def act(self, anim):
        self.anim, self.want_all = anim, False
        self.actions[anim].setChecked(True)
        if anim != "walk" and not self.pet:
            self.ask()
        self.clock.start()  # from its first frame
        self.tick()

    def tick(self):
        if not self.pet:
            return
        i = card_frame(self.anim, self.clock.elapsed() / 1000)
        self.showcase.show_frame(self.hub.look(self.pet, self.anim, i, self.PET_H))


def bio_lines(bio):
    """What a pet's maker says about it, as labels."""
    lines = [plain(bio["text"], "rowTitle", wordWrap=True)] if "text" in bio else []
    return lines + [plain(f"{PetCard.ASKS[key][0]}: {bio[key]}", "rowSub", wordWrap=True)
                    for key in ("character", "likes") if key in bio]


class PetCard(QDialog):
    """The card of a pet you have: what it does, who made it, its bio. Edit turns it into the one place to change it:
    name, bio, frames, and Remove. Also a new arrival's (Draft), only to look at: then add() puts it in the shop."""

    WIDTH = 440
    ASKS = {"text": ("Bio", "A line or two about it"), "character": ("Character", "e.g. greedy, a bit of a thief"),
            "likes": ("Favourite thing", "e.g. naps in the sun")}

    def __init__(self, hub, pet, add=None):
        super().__init__(hub, objectName="hub")
        self.hub, self.pet, self.add = hub, pet, add
        self.draft = isinstance(pet, Draft)
        self.editing = self.renaming = False
        self.manager = None  # the frame manager, once opened
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setFixedWidth(self.WIDTH)
        self.ensurePolished()  # the fonts of the style sheet, before anything is measured
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(8)
        self.show_ = ActionShow(hub, pet, self.title)
        lay.addWidget(self.show_)
        self.holder = QVBoxLayout()
        lay.addLayout(self.holder)
        self.body = None
        self.view()

    # what is known of it, read again each time: sharing, renaming and editing change it
    @property
    def title(self):
        return title_of(self.pet.suggested_name if self.draft else self.pet)

    @property
    def folder(self):
        return self.hub.catalogue.folder_of(self.pet)

    @property
    def came(self):
        return origin(self.folder)

    @property
    def theirs(self):
        market = self.hub.market
        return bool(self.came) and self.came["creator"] != (market.creator_id if market else "")

    @property
    def bundled(self):
        return not self.came and bool(self.hub.market) and self.hub.market.comes_with_app(self.folder)

    def fill(self, body, left, right):
        """The part under the window, then its buttons."""
        if self.body:
            self.holder.removeWidget(self.body)
            self.body.hide()
            self.body.deleteLater()
        self.body = body
        self.line = plain("", "rowSub", wordWrap=True)
        self.line.hide()
        body.layout().addWidget(self.line)
        foot = QHBoxLayout()
        foot.setContentsMargins(0, 6, 0, 0)
        for b in left:
            foot.addWidget(b)
        foot.addStretch()
        for b in right:
            foot.addWidget(b)
        for b in (*left, *right):
            b.setAutoDefault(False)
        body.layout().addLayout(foot)
        self.holder.addWidget(body)
        body.show()  # a hidden widget takes no room
        fit_height(self)

    def say(self, error):
        tell(self.line, error, error=True)
        fit_height(self)

    # looking at it
    def view(self):
        self.editing = False
        self.setWindowTitle(self.title)
        self.show_.only_window(False)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        head = QHBoxLayout()
        head.setSpacing(10)
        title = plain(self.title, "heroTitle", wordWrap=True)
        title.setMinimumWidth(1)  # a very long word is cut off, instead of pushing the buttons out of the card
        head.addWidget(title, 1)
        species = self.pet.species if self.draft else self.hub.shop.species_of(self.pet)
        if species and title_of(species) != self.title:  # with no species, it is a species of its own
            pill = plain(title_of(species), "pill")
            pill.setFixedHeight(20)
            head.addWidget(pill, 0, Qt.AlignVCenter)
        lay.addLayout(head)
        self.by = plain(f"by {self.came['by']}" if self.theirs else "Came with the app" if self.bundled else
                        "Made by you", "rowSub")
        lay.addWidget(self.by)
        self.lines = bio_lines(pet_bio.read(self.folder))
        for line in self.lines:
            lay.addWidget(line)
        self.edit_btn = button("Edit", "ghost", self.edit)
        self.edit_btn.setToolTip("Its name, its bio, its frames, or remove it")
        self.share_btn = button("Share", "ghost", lambda: self.hub.share_pet(self.pet, self))
        self.share_btn.setToolTip("Put it on the marketplace, or save it as a file to send")
        close = button("Close", "ghost", self.reject)
        self.add_btn = button("Add to shop", "primary", self.add_it)
        self.fill(body, [] if self.draft else [self.edit_btn, self.share_btn],
                  [close, self.add_btn] if self.add else [close])
        self.refresh()

    def refresh(self):
        """The shop or the marketplace changed."""
        if self.draft or self.renaming:
            return
        if self.pet not in self.hub.shop.names():  # removed, or renamed from the pet shop
            self.done(0)
        elif not self.editing:  # someone else's pet is theirs to share, and everyone has the app's own
            self.share_btn.setVisible(bool(self.hub.market) and not self.theirs and not self.bundled)
            self.share_btn.setText("Shared" if self.came else "Share")

    # changing it
    def edit(self):
        self.editing = True
        self.show_.only_window(True)  # room for the rest
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        box = group()
        self.name = QLineEdit(self.title)
        self.edits = {}
        rows = [("Name", self.name)]
        if not self.theirs:  # the bio is its maker's words
            bio = pet_bio.read(self.folder)
            for key, (title, example) in self.ASKS.items():
                self.edits[key] = QLineEdit(bio.get(key, ""), placeholderText=example)
                self.edits[key].setMaxLength(pet_bio.FIELDS[key])
                rows.append((title, self.edits[key]))
        for title, field in rows:
            field.setMinimumWidth(240)
            field.returnPressed.connect(self.save)
            add_row(box, setting(title, "", field))
        self.frames_btn = button("Edit frames…", "ghost", self.edit_frames)
        add_row(box, setting("Frames", "Mirror, swap or crop them.", self.frames_btn))
        lay.addWidget(box)
        end = group()
        self.remove_btn = button("Remove…", "danger", lambda: None)
        armed(self.remove_btn, f"Remove {self.title}?", self.remove)
        add_row(end, setting("Remove from your pets", "Its folder goes to the Trash." + (
            " It stays on the marketplace: to take it off, stop sharing it first." if self.came and not self.theirs
            else ""), self.remove_btn))
        lay.addWidget(end)
        for b in (self.frames_btn, self.remove_btn):
            b.setAutoDefault(False)
        self.save_btn = button("Save", "primary", self.save)
        self.fill(body, [], [button("Cancel", "ghost", self.view), self.save_btn])
        self.name.setFocus()

    def save(self):
        if self.name.text() != self.title:
            self.renaming = True  # the shop tells everyone before this knows its new name
            error = rename_pet(self.hub.shop, self.hub.catalogue, self.pet, self.name.text())
            self.renaming = False
            if error:
                self.say(error)
                return
            self.pet = self.show_.pet = self.show_.sheet.pet = clean_name(self.name.text())
        if self.edits:
            pet_bio.write(self.folder, {k: e.text() for k, e in self.edits.items()})
        # on the next turn: showing the card again destroys the box still busy with Enter
        QTimer.singleShot(0, self, self.view)

    def edit_frames(self):
        from frame_editor import FrameManager  # here: it builds on hub.py too
        try:
            self.manager = FrameManager(self.hub, self.pet, self)
        except BadSheet as e:
            self.say(f"Couldn't open the frames: {e.reason}")
            return
        self.manager.open()

    def remove(self):
        if error := remove_pet(self.hub.shop, self.hub.catalogue, self.pet):  # done: refresh() closes this
            self.say(error)
            self.remove_btn.setEnabled(True)

    def reject(self):
        """Esc while editing goes back to the card, not out of it."""
        if self.editing:
            self.view()
        else:
            super().reject()

    def add_it(self):
        self.accept()
        self.add()
