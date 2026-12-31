"""The window's part about reminders and pinned notes: what is remembered, and every note, up or taken down. Each widget
stands on its own, so a page can put it where it likes."""
import time

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from focus_help import breakable
from hub import add_row, button, group, label, plain, setting, show, tell
from note_window import COLORS
from notes import FULL, FULL_LIST
from pixel_art import LINE


def where(b):
    """The place of a button on the screen, for what opens by it."""
    return QRect(b.mapToGlobal(QPoint(0, 0)), b.size())


def remind_button(remind, text):
    """A small button that asks when to be reminded of this."""
    b = button("Remind me", "icon", lambda: remind(by=where(b), text=text), QToolButton)
    b.setAccessibleName(f"Remind me: {text}")
    return b


def swatch(paper):
    """The colour of a note, as a small paper."""
    pic = QLabel(fixedSize=QSize(18, 18))
    pm = QPixmap(36, 36)
    pm.fill(QColor(COLORS[paper][0]))
    qp = QPainter(pm)
    qp.setPen(QColor(LINE))
    qp.drawRect(0, 0, 35, 35)
    qp.fillRect(1, 31, 34, 4, QColor(COLORS[paper][1]))
    qp.end()
    pm.setDevicePixelRatio(2)
    pic.setPixmap(pm)
    return pic


class RowButton(QToolButton):
    def mouseDoubleClickEvent(self, e):
        """Once is enough: the second click would be for the next row, which has just slid under the mouse."""


class Listed(QWidget):
    """A heading with its buttons, then a box of rows, built again only when something in it looks different."""

    def __init__(self, title, core, *buttons):
        super().__init__()
        self.core, self.shown = core, None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.setSpacing(12)
        head = QHBoxLayout()
        head.setSpacing(6)
        head.addWidget(label(title, "section"))
        head.addStretch()
        self.undo = button("Undo", "ghost", lambda: core.undo())
        for b in (self.undo, *buttons):
            head.addWidget(b)
        lay.addLayout(head)
        self.rows = QVBoxLayout()
        lay.addLayout(self.rows)
        core.subscribe(self.refresh)

    def hideEvent(self, e):
        super().hideEvent(e)
        if self.core.gone and not e.spontaneous():  # they left the page: too late
            self.core.forget()

    def fill(self, looks, rows):
        """looks: whatever the rows show; rows(): the widgets."""
        self.undo.setVisible(bool(self.core.gone))
        if looks == self.shown:
            return
        self.shown = looks
        while self.rows.count():
            old = self.rows.takeAt(0).widget()
            old.hide()
            old.deleteLater()  # later: one of its buttons may be the one just clicked
        box = group()
        for row in rows():
            add_row(box, row)
        self.rows.addWidget(box)

    def row(self, text, sub, *controls, first=None):
        row = QFrame(objectName="row")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(16, 10, 16, 10)
        lay.setSpacing(6)
        if first:
            lay.addWidget(first)
            lay.addSpacing(6)
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(plain(breakable(text), "rowTitle", wordWrap=True))
        col.addWidget(label(sub, "rowSub", wordWrap=True))
        lay.addLayout(col, 1)
        for name, icon, act in controls:
            b = button(name, "icon", lambda _=False, act=act: act(), RowButton)
            if icon:
                show(b, icon)
                b.setToolTip(name)
            b.setAccessibleName(f"{name}: {text}")
            lay.addWidget(b)
        return row


class ReminderList(Listed):
    """What the pets remember, those that wait on top. remind(by, change) opens the box (remind_box.py)."""

    def __init__(self, reminders, remind):
        self.new = button("Remind me…", "ghost", lambda: remind(by=where(self.new)))
        super().__init__("Reminders", reminders, self.new)
        self.remind = remind
        self.refresh()

    def showEvent(self, e):
        super().showEvent(e)
        self.refresh()  # "tomorrow" may be today by now

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == e.Type.ActivationChange:
            self.update()

    def paintEvent(self, e):
        """Drawn, so scrolled to, in the window in front: they have seen what waits, on top of the rows."""
        if self.core.unseen() and self.isActiveWindow() and e.rect().bottom() > self.rows.geometry().top() + 20:
            QTimer.singleShot(0, self, self.core.look)

    def refresh(self):
        now = time.time()
        listed = self.core.listed()
        self.fill([(id(x), x.text, x.when(now)) for x in listed], lambda: [self.line(x, now) for x in listed] or [
            setting("Nothing to remember yet", "A few words, one click on a moment, and a pet tells you then.")])

    def line(self, x, now):
        r = self.core
        waits = [("Done", None, lambda: r.done(x)), ("In 10 minutes", None, lambda: r.snooze([x], time.time()))]
        return self.row(x.text, x.when(now), *waits * x.waiting,
                        ("Change", "rename", lambda: self.remind(by=where(self.new), change=x)),
                        ("Remove", "remove", lambda: r.remove(x)))


class NoteList(Listed):
    """Every note, up or taken down. pin(note, by) opens the paper to write on: a new one without a note."""

    def __init__(self, notes, pin):
        self.hide_all = button("", "ghost", lambda: notes.hide(not notes.hidden))
        self.hide_all.setToolTip("For a call or a shared screen")
        super().__init__("Notes", notes, self.hide_all, button("Pin a note…", "ghost", self.write))
        self.pin = pin
        self.said = label("", "rowSub")
        self.said.hide()
        self.layout().addWidget(self.said)
        self.refresh()

    def write(self):
        tell(self.said, "" if self.pin() else FULL_LIST if self.core.full() else FULL)

    def refresh(self):
        notes = self.core
        self.hide_all.setVisible(bool(notes.up()))
        self.hide_all.setText("Show notes" if notes.hidden else "Hide notes")
        self.fill([(id(n), n.text, n.paper, n.up, notes.hidden) for n in notes.all], lambda: [
            self.line(n) for n in notes.all] or [
            setting("No notes yet", "A small paper with a few words that stays on your screen.")])

    def line(self, n):
        notes = self.core
        up = ("Take down", None, lambda: notes.take_down(n)) if n.up else ("Put up", None, lambda: tell(
            self.said, "" if notes.put_up(n) else FULL))
        return self.row(n.text, "Hidden for now" if n.up and notes.hidden else "On your screen" if n.up else "Taken down", up,
                        ("Edit", "rename", lambda: self.pin(n)), ("Throw away", "remove", lambda: notes.throw_away(n)),
                        first=swatch(n.paper))


class RemindersAndNotes(QWidget):
    """Both, one under the other."""

    def __init__(self, reminders, notes, remind, pin):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self.reminders, self.notes = ReminderList(reminders, remind), NoteList(notes, pin)
        lay.addWidget(self.reminders)
        lay.addWidget(self.notes)
