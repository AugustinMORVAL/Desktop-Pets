"""The window's small widgets around a focus: the one thing, Just 5 minutes, the thoughts that were kept, the shelf of
treasures. Each stands on its own, so a page can put it where it likes."""
import re
import time

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QSizePolicy, QToolButton, QVBoxLayout, QWidget

from focus import FIVE, THING
from hub import Hero, add_row, button, group, label, page_body, plain, scrolling, setting, show
from pixel_art import treasure
from treasures import KINDS


def breakable(text):
    """With places to break a very long word or link, or it would push the page wider, and the buttons beside it out of sight."""
    return re.sub(r"\S{25,}", lambda long: re.sub(r"(\S{6})(?=\S)", "\\1\u200b", long[0]), text)


class OneThing(QLineEdit):
    """What the next focus is for, if they want to say; Enter starts it. started() is called once it is."""
    started = staticmethod(lambda: None)

    def __init__(self, focus):
        super().__init__(maxLength=THING, placeholderText="Answer one e-mail…")
        self.focus = focus
        self.setAccessibleName("One thing (optional)")
        self.returnPressed.connect(self.start)
        focus.subscribe(lambda: self.setEnabled(focus.state != "focus"))

    def start(self, minutes=None):
        """The usual length, or this one."""
        self.focus.start(time.time(), minutes, self.text())
        self.clear()
        self.started()


def just_five(focus, thing):
    """The row that starts 5 minutes, for the one thing typed in `thing` if there is one."""
    b = button("Start", "ghost", lambda: thing.start(FIVE))
    b.setAccessibleName("Start just 5 minutes")
    focus.subscribe(lambda: b.setEnabled(focus.state != "focus"))
    row = setting("Just 5 minutes", "For when starting is the hard part. See how you feel after that.", b)
    row.start = b
    return row


class KeptThoughts(QWidget):
    """What was handed over during a focus: to read, copy and tick away. Hidden while there is none, and during a focus.
    to_list(text): puts one on My list, False if it can't; None: not offered."""
    FEW = 3  # shown at once: a long list isn't what they need first
    quiet = False  # on a rough day they wait, unless asked for

    def __init__(self, thoughts, focus, to_list=None):
        super().__init__()
        self.to_list = to_list
        self.thoughts, self.focus, self.shown, self.whole = thoughts, focus, None, False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        head = QHBoxLayout()
        head.setSpacing(6)
        head.addWidget(label("Your thoughts", "section"))
        head.addStretch()
        self.undo = button("Undo", "ghost", lambda: thoughts.undo())
        self.copy_all = button("Copy all", "ghost", lambda: self.copy("\n".join(thoughts.kept)))
        self.tick_all = button("All done", "ghost", lambda: thoughts.tick())
        for b in (self.undo, self.copy_all, self.tick_all):
            head.addWidget(b)
        lay.addLayout(head)
        self.rows = QVBoxLayout()
        lay.addLayout(self.rows)
        self.rest = button("", "ghost", self.show_whole)
        lay.addWidget(self.rest, 0, Qt.AlignLeft)
        thoughts.subscribe(self.refresh)
        focus.subscribe(self.refresh)
        self.refresh()

    def hideEvent(self, e):
        super().hideEvent(e)
        if not e.spontaneous():
            self.whole = False
        if self.thoughts.ticked and not e.spontaneous():  # they left the page: what was ticked is gone
            self.thoughts.forget()

    def copy(self, text):
        QGuiApplication.clipboard().setText(text)

    def show_whole(self):
        self.whole = True
        self.refresh()

    def refresh(self):
        kept = self.thoughts.kept
        self.setVisible(bool(kept or self.thoughts.ticked) and self.focus.state != "focus" and not self.quiet)
        self.undo.setVisible(bool(self.thoughts.ticked))
        self.copy_all.setVisible(len(kept) > 1)
        self.tick_all.setVisible(len(kept) > 1)
        now = kept if self.whole else kept[:self.FEW]
        more = len(kept) - len(now)
        self.rest.setVisible(more > 0)
        self.rest.setText(f"Show {more} more")
        if now == self.shown:
            return  # a focus tells once a second
        self.shown = list(now)
        while self.rows.count():
            old = self.rows.takeAt(0).widget()
            old.hide()
            old.deleteLater()  # later: one of its buttons may be the one just clicked
        box = group()
        for text in now:
            add_row(box, self.row(text))
        self.rows.addWidget(box)
        box.setVisible(bool(now))

    def row(self, text):
        row = QFrame(objectName="row")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(16, 10, 16, 10)
        lay.setSpacing(6)
        words = plain(breakable(text), "rowTitle", wordWrap=True)
        lay.addWidget(words, 1)
        copy = button("", "icon", lambda: self.copy(text), QToolButton)
        show(copy, "copy", "Copy")
        copy.setAccessibleName(f"Copy: {text}")
        done = button("Done", "icon", lambda: self.thoughts.tick(text), QToolButton)
        done.setAccessibleName(f"Done: {text}")
        lay.addWidget(copy)
        if self.to_list:  # there, it isn't needed here any more
            add = button("Add to my list", "icon", lambda: self.to_list(text) and self.thoughts.tick(text), QToolButton)
            add.setAccessibleName(f"Add to my list: {text}")
            lay.addWidget(add)
        lay.addWidget(done)
        return row


class Spot(QWidget):
    """One treasure's place on the shelf."""
    SQUARE = 3

    def __init__(self, kind):
        super().__init__()
        self.kind, self.n = kind, None
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(84)

    def set_count(self, n):
        if n != self.n:
            self.n, self.art = n, treasure(self.kind, bool(n))
            self.setAccessibleName(f"{self.kind.capitalize()}: {n}" if n else "An empty spot")
            self.setToolTip(self.accessibleName() if n else "")
            self.update()

    def paintEvent(self, _):
        qp = QPainter(self)
        w, h = self.art.width() * self.SQUARE, self.art.height() * self.SQUARE
        qp.drawImage(QRectF((self.width() - w) // 2, (56 - h) // 2 + 4, w, h), self.art, QRectF(self.art.rect()))
        if self.n:
            qp.setPen(QColor("#ffffff"))
            qp.drawText(QRectF(0, 60, self.width(), 20), Qt.AlignCenter, f"× {self.n}")


class TreasureShelf(QFrame):
    """Everything the pets brought back, and how many of each."""
    PER_ROW = 6

    def __init__(self, treasures):
        super().__init__(objectName="group")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 8)
        lay.setSpacing(2)
        self.spots = [Spot(k) for k in KINDS]
        for i in range(0, len(self.spots), self.PER_ROW):
            row = QHBoxLayout()
            for s in self.spots[i:i + self.PER_ROW]:
                row.addWidget(s)
            lay.addLayout(row)
        self.treasures = treasures
        treasures.subscribe(self.refresh)
        self.refresh()

    def refresh(self):
        for s in self.spots:
            s.set_count(self.treasures.count(s.kind))


class TreasuresPage(QWidget):
    """Under Pets: the shelf, on a page of its own."""

    def __init__(self, hub):
        super().__init__()
        self.hub = hub
        body, lay = page_body()
        self.hero = Hero("Little treasures", "What your pets bring you. Yours to keep.")
        lay.addWidget(self.hero)
        self.shelf = TreasureShelf(hub.treasures)
        lay.addWidget(self.shelf)
        lay.addStretch()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scrolling(body))

    def refresh(self):
        pass  # the shelf follows the treasures by itself

    def tick(self, i):
        self.hero.set_walkers([self.hub.look(p, "walk", i, 56) for p in self.hub.shop.out()[:6]])
