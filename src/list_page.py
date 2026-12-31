"""The window's My list page, made of small widgets, and the row of Today's things for wherever a focus is started.
What is on the list is todo.py's; what a pet says about it, list_pet.py's."""
import html
import time

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QFrame, QHBoxLayout, QLineEdit, QPushButton, QSizePolicy, QToolButton,
                               QVBoxLayout, QWidget)

from focus import FIVE
from focus_help import breakable
from hub import ACCENT, Hero, QuietTools, add_row, button, empty_state, group, label, page_body, plain, scrolling
from reminder_list import RemindersAndNotes, remind_button
from thoughts import LONGEST
from todo import FULL, STEPS, TODAY_FULL

HINT = "Three things at most for today. The rest can wait in Later."
WHOLE = "That's as much as fits in one."
INDENT = 38  # what belongs to a thing lines up with its words


class Tick(QAbstractButton):
    """A box to tick, named for whoever can't see it."""

    def __init__(self, name, slot, on=False):
        super().__init__()
        self.on = on
        self.setAccessibleName(name)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFixedSize(26, 26)
        self.clicked.connect(lambda: slot())

    def sizeHint(self):
        return QSize(26, 26)

    def mouseDoubleClickEvent(self, e):
        """Once is enough: the second click would be for the next row, which has just slid under the mouse."""

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(3.5, 3.5, -3.5, -3.5)
        qp.setPen(QPen(QColor(ACCENT) if self.on or self.underMouse() else QColor(255, 255, 255, 154), 1.5))
        qp.setBrush(QColor(ACCENT) if self.on else QColor(255, 255, 255, 12))
        qp.drawRoundedRect(box, 5, 5)
        if self.on:
            qp.setPen(QPen(QColor("#000000"), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            c = box.center()
            qp.drawPolyline([c + QPointF(x, y) for x, y in ((-4.5, 0), (-1.5, 3.5), (4.5, -3.5))])


class Small(QToolButton):
    mouseDoubleClickEvent = Tick.mouseDoubleClickEvent


def field(name, placeholder, enter, text=""):
    """A line to type in; Enter runs enter()."""
    line = QLineEdit(text, maxLength=LONGEST, placeholderText=placeholder)
    line.setAccessibleName(name)
    line.returnPressed.connect(enter)
    return line


def small(text, slot, name):
    """A quiet button in a row; name says what it is about, for a screen reader."""
    b = button(text, "icon", lambda: slot(), Small)
    b.setAccessibleName(name)
    return b


def line_of(*widgets, indent=0):
    lay = QHBoxLayout()
    lay.setContentsMargins(indent, 0, 0, 0)
    lay.setSpacing(6)
    for w in widgets:
        lay.addWidget(w, isinstance(w, QLineEdit))
    return lay


class TaskRow(QFrame):
    """One thing on the list. Folded: its words, and its next step only. Unfolded: all its steps, and what can be done
    with it. page.kept(widget, *key) remembers what the keyboard may come back to once the rows are made again."""

    def __init__(self, page, task, place, unfolded):
        super().__init__(objectName="row")
        self.page, self.task, self.todo = page, task, page.todo
        self.setProperty("lit", page.lit == task.id)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 11, 14, 11)
        lay.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(12)
        head.addWidget(self.keep(Tick(f"Done: {task.text}", lambda: self.todo.tick(task.id)), "tick"))
        if page.renaming == task.id:
            self.name = self.keep(field("Change its words", "", self.rename, task.text), "name")
            head.addWidget(self.name, 1)
            head.addWidget(self.small("Save", self.rename))
            head.addWidget(self.small("Cancel", lambda: page.rename(None)))
        else:
            head.addWidget(plain(breakable(task.text), "rowTitle", wordWrap=True), 1)
            if place == "today":
                head.addWidget(self.start("Focus on it"))
            else:
                head.addWidget(self.small("Move to Today", lambda: self.move("today")))
            head.addWidget(self.small("Less" if unfolded else "More",
                                      lambda: page.unfold(None if unfolded else task.id), "fold"))
        lay.addLayout(head)

        if unfolded:
            for i, step in enumerate(task.steps):
                lay.addLayout(self.step_line(i, step, step.text))
        elif step := task.next_step():
            lay.addLayout(self.step_line(task.steps.index(step), step, f"Next: {step.text}", whole=False))
        if task.stepped():  # asked, never done by itself
            line = line_of(label("All its steps are done. Is it done too?", "rowSub", wordWrap=True), indent=INDENT)
            line.addWidget(self.small("Yes, it's done", lambda: self.todo.tick(task.id)))
            lay.addLayout(line)
        if not unfolded:
            self.quiet = QuietTools(self)
            return
        if len(task.steps) < STEPS:
            self.step = self.keep(field("A tiny step", "A tiny step, like “open the file”", self.add_step), "step")
            lay.addLayout(line_of(self.step, self.small("Add step", self.add_step), indent=INDENT))

        self.helps = line_of(self.start(f"Just {FIVE} minutes", FIVE), indent=INDENT)
        if place == "later":
            self.helps.insertWidget(0, self.start("Focus on it"))
        self.helps.addWidget(self.keep(remind_button(page.hub.remind, task.text), "remind"))
        self.helps.addStretch()
        lay.addLayout(self.helps)

        tasks = getattr(self.todo, place)
        up, down = (self.small(arrow, lambda by=by: self.todo.shift(task.id, by), key, words)
                    for arrow, by, key, words in (("↑", -1, "up", "Move up"), ("↓", 1, "down", "Move down")))
        up.setEnabled(tasks[0] is not task)
        down.setEnabled(tasks[-1] is not task)
        tools = line_of(up, down, self.small("Edit", lambda: page.rename(task.id)),
                        self.small("Remove", lambda: self.todo.remove(task.id)), indent=INDENT)
        if place == "today":
            tools.insertWidget(2, self.small("Not today", lambda: self.move("later")))
        tools.addStretch()
        lay.addLayout(tools)

    def keep(self, w, key):
        return self.page.kept(w, self.task.id, key)

    def small(self, text, slot, key=None, words=None):
        b = small(text, slot, f"{words or text}: {self.task.text}")
        if words:
            b.setToolTip(words)
        return self.keep(b, key or text)

    def start(self, text, minutes=None):
        """A button that starts a focus with this as its one thing."""
        b = self.small(text, lambda: self.page.focus.start(time.time(), minutes, self.task.text))
        b.setEnabled(self.page.focus.state != "focus")
        self.page.starts.append(b)
        return b

    def step_line(self, i, step, text, whole=True):
        tick = Tick(f"{'Not done after all' if step.done else 'Done'}: {step.text}",
                    lambda: self.todo.tick_step(self.task.id, i, not step.done), step.done)
        lay = line_of(self.keep(tick, f"step {i}" if whole else "next"), indent=INDENT - 4)
        lay.addWidget(plain(breakable(text), "rowSub", wordWrap=True), 1)
        if whole:
            b = small("✕", lambda: self.todo.remove_step(self.task.id, i), f"Remove the step: {step.text}")
            b.setToolTip("Remove this step")
            b.setProperty("quiet", True)
            lay.addWidget(self.keep(b, f"remove {i}"))
        return lay

    def add_step(self):
        text = self.step.text()
        self.step.clear()  # first: the rows are made again, with what is still typed
        self.todo.add_step(self.task.id, text)

    def rename(self):
        was, self.page.renaming = self.todo.saved, None
        self.todo.rename(self.task.id, self.name.text())
        if self.todo.saved == was:
            self.page.rebuild()

    def move(self, to):
        if not self.todo.move(self.task.id, to):
            self.page.tell(TODAY_FULL)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self.page.renaming:
            self.page.rename(None)
        else:
            super().keyPressEvent(e)


class ListPage(QWidget):
    """My list, with the reminders and the pinned notes under it (reminder_list.py)."""

    def __init__(self, hub):
        super().__init__()
        self.hub, self.todo, self.pet, self.focus = hub, hub.todo, hub.list_pet, hub.focus
        self.unfolded = self.renaming = self.lit = None  # ids of Tasks
        self.later_open = self.closing = False
        self.notice = ""   # what to say instead of what was just done
        self.names = None  # the pets there were, for the one in an empty list
        self.keys, self.starts = {}, []
        body, lay = page_body()
        self.lay = lay
        self.hero = Hero("My list", "Your pets keep it for you.")
        lay.addWidget(self.hero)
        self.card = QVBoxLayout()  # once the day is closed
        lay.addLayout(self.card)

        self.text = field("Something for your list", "Something to do, or to remember…", self.add)
        self.text.textEdited.connect(lambda t: self.tell(WHOLE if len(t) >= LONGEST else ""))
        self.add_btn = button("Add", "primary", self.add)
        self.add_part = QWidget()
        self.add_part.setLayout(line_of(self.text, self.add_btn))
        lay.addWidget(self.add_part)
        self.line = plain("", "rowSub", wordWrap=True)
        self.undo = button("Undo", "ghost", lambda: self.todo.undo())
        self.undo.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        keep = self.undo.sizePolicy()
        keep.setRetainSizeWhenHidden(True)  # nothing jumps as it comes and goes
        self.undo.setSizePolicy(keep)
        line = line_of(self.line, self.undo, indent=4)
        line.setStretch(0, 1)
        self.said_part = QWidget()
        self.said_part.setLayout(line)
        lay.addWidget(self.said_part)

        self.pick_btn = button("Pick one for me", "ghost", lambda: self.pet.pick())
        self.today_part, self.today = self.part("Today", self.pick_btn)
        self.later_btn = button("", "ghost", self.toggle_later)
        self.later_part, self.later = self.part("Later", self.later_btn)
        self.enough_btn = button("Enough for today", "ghost", lambda: self.pet.enough())
        self.rest_btn = button("Put the rest in Later", "ghost", lambda: self.todo.rest_later())
        self.back_btn = button("Back to my list", "ghost", self.go_on)
        self.done_part, self.done = self.part("Done today", self.enough_btn, self.rest_btn, self.back_btn)
        self.did = field("Something you did today", "Add something you did. Getting up counts.", self.add_done)
        self.did_btn = button("Add", "ghost", self.add_done)
        self.did_btn.setAccessibleName("Add something you did")
        self.done_part.layout().addLayout(line_of(self.did, self.did_btn))

        self.others = RemindersAndNotes(hub.reminders, hub.notes, hub.remind, hub.pin)
        lay.addWidget(self.others)
        lay.addStretch()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = scrolling(body)
        outer.addWidget(self.scroll)
        self.todo.subscribe(self.changed)
        self.pet.show, self.pet.closed = self.light, self.close_day
        self.focus.subscribe(self.show_state)
        hub.rough.subscribe(self.show_state)
        self.refresh()

    def part(self, title, *buttons):
        """A section with its heading. Returns it, and the layout its rows go into."""
        part = QWidget()
        lay = QVBoxLayout(part)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.setSpacing(12)
        head = QHBoxLayout()
        head.addWidget(label(title, "section"), 1, Qt.AlignVCenter)
        for b in buttons:
            head.addWidget(b, 0, Qt.AlignVCenter)
        lay.addLayout(head)
        rows = QVBoxLayout()
        lay.addLayout(rows)
        self.lay.addWidget(part)
        return part, rows

    # what they do
    def add(self):
        text, was = self.text.text(), self.todo.saved
        if text.strip():
            if self.todo.add(text):
                self.text.clear()
                if self.todo.saved == was:
                    self.tell("It's on your list already.")
            else:
                self.tell(FULL)
        self.text.setFocus()

    def add_done(self):
        if self.did.text().strip():
            if self.todo.add_done(self.did.text()):
                self.did.clear()
            else:
                self.tell(FULL)
        self.did.setFocus()

    def unfold(self, id):
        self.unfolded, self.renaming = id, None
        self.rebuild()

    def rename(self, id):
        self.renaming = id
        self.rebuild()
        if id:
            self.keys[id, "name"].setFocus()

    def toggle_later(self):
        self.later_open = not self.later_open
        self.rebuild()

    # what a pet does with them
    def light(self, id):
        """The one a pet picked."""
        self.lit = id
        self.later_open = self.later_open or self.todo.place_of(id) == "later"
        self.rebuild()
        self.lay.activate()
        self.scroll.ensureWidgetVisible(self.rows[id])

    def show_reminders(self):
        """Scrolled to the reminders, those that wait on top."""
        self.lay.activate()
        self.scroll.widget().adjustSize()
        self.scroll.verticalScrollBar().setValue(self.others.y())

    def close_day(self):
        """Enough for today: what was done stays in sight, the list is out of it."""
        self.closing = True
        self.todo.forget()
        self.rebuild()
        self.back_btn.setFocus()
        self.scroll.verticalScrollBar().setValue(0)

    def go_on(self):
        self.closing = False
        self.rebuild()
        self.text.setFocus()

    # showing it
    def tell(self, words):
        self.notice = words
        self.show_line()

    def show_line(self):
        undoing = None if self.notice else self.todo.undoing
        self.undo.setVisible(bool(undoing))
        self.said_part.setVisible(bool(undoing or self.notice or not self.closing))
        self.line.setText(self.notice or (breakable(undoing[0]) if undoing else "Part of your list couldn't be read. "
                          "Everything that could be is here." if self.todo.damaged else HINT))

    def show_state(self):
        """A focus or a rough day began or ended; a focus also tells once a second."""
        for b in self.starts:
            b.setEnabled(self.focus.state != "focus")
        self.pick_btn.setEnabled(self.pet.free())
        self.enough_btn.setEnabled(self.pet.free())
        some = self.todo.today or self.todo.later
        self.pick_btn.setVisible(bool(some) and not self.hub.rough.on)  # on such a day, nothing asks for a choice

    def kept(self, w, *key):
        self.keys[key] = w
        return w

    def changed(self):
        self.notice, self.lit = "", None
        self.rebuild()

    def rebuild(self):
        at = self.focusWidget()
        key = next((k for k, w in self.keys.items() if w is at), None)
        typed = {k: w.text() for k, w in self.keys.items() if isinstance(w, QLineEdit)}
        self.keys, self.starts, self.rows = {("rest",): self.rest_btn}, [], {}
        todo = self.todo
        fill(self.today, self.section("today") if todo.today else
             empty_state(self.hub, "Nothing for today", "Move something up from Later, or leave it like that.") if todo.later else
             empty_state(self.hub, "Nothing on your list", "One small thing is plenty. Type it above, or tell a pet: "
                                                           "right-click it, then My list."))
        for part in (self.add_part, self.today_part, self.enough_btn, self.others):
            part.setVisible(not self.closing)
        self.back_btn.setVisible(self.closing)
        self.rest_btn.setVisible(self.closing and bool(todo.today))
        self.later_part.setVisible(bool(todo.later) and not self.closing)
        self.later_btn.setText("Hide" if self.later_open else "Show")
        self.later_btn.setAccessibleName(f"{self.later_btn.text()} what waits in Later")
        fill(self.later, self.section("later") if self.later_open and todo.later else None)
        box = group() if todo.done else None
        for t in todo.done:
            add_row(box, self.done_row(t))
        fill(self.done, box)
        words = "Here is what you did." if todo.done else "Now it's time to rest."
        fill(self.card, empty_state(self.hub, "That's enough for today",
                                    words + (" What is left can stay, or wait in Later." if todo.today else ""))
             if self.closing else None)
        for k, text in typed.items():
            if k in self.keys and text != self.keys[k].text():
                self.keys[k].setText(text)
        self.show_line()
        self.show_state()
        tabs = list(stops(self.lay))
        for a, b in zip(tabs, tabs[1:]):  # as they are seen, not as they were made
            QWidget.setTabOrder(a, b)
        if key:  # the keyboard stays where it was; if that is gone, where it can be taken back
            back = (self.keys.get(key), self.keys.get((key[0], "fold")), self.undo, self.text)
            next((w for w in back if w and w.isEnabled() and w.isVisibleTo(self)), self.back_btn).setFocus()

    def section(self, place):
        box = group()
        for t in getattr(self.todo, place):
            self.rows[t.id] = TaskRow(self, t, place, t.id == self.unfolded)
            add_row(box, self.rows[t.id])
        return box

    def done_row(self, task):
        row = QFrame(objectName="row")
        words = "Take it away" if task.extra else "Not done after all"
        tick = Tick(f"{words}: {task.text}", lambda: self.todo.untick(task.id), True)
        tick.setToolTip(words)
        lay = line_of(self.kept(tick, task.id, "done"))
        lay.setContentsMargins(14, 8, 14, 8)
        lay.setSpacing(12)
        lay.addWidget(plain(breakable(task.text), "rowTitle", wordWrap=True), 1)
        row.setLayout(lay)
        return row

    def refresh(self):
        """The shop changed."""
        names = self.hub.shop.names()
        if names != self.names:
            self.names = names
            self.rebuild()

    def tick(self, i):
        self.hero.set_walkers([self.hub.look(p, "walk", i, 56) for p in self.hub.shop.out()[:6]])
        if not i:
            self.new_day()

    def new_day(self):
        """The day that was closed is over: the list is back."""
        if self.todo.new_day() and self.closing:
            self.closing = False
            self.rebuild()

    def showEvent(self, e):
        self.new_day()
        if not e.spontaneous():
            self.rebuild()
        super().showEvent(e)

    def hideEvent(self, e):
        super().hideEvent(e)
        if not e.spontaneous():  # they left the page: shown again, it starts afresh
            self.closing, self.unfolded, self.renaming, self.lit, self.notice = False, None, None, None, ""
            self.todo.forget()


def fill(lay, w):
    """This widget, or nothing, instead of what was there."""
    while lay.count():
        old = lay.takeAt(0).widget()
        old.hide()
        old.deleteLater()  # later: one of its buttons may be the one just clicked
    if w:
        lay.addWidget(w)
        w.show()  # now, not in a moment: the keyboard may go back to something in it


def stops(lay):
    """What Tab stops at in a layout, in the order it is seen."""
    for i in range(lay.count()):
        item = lay.itemAt(i)
        w = item.widget()
        if w is not None and w.focusPolicy() & Qt.TabFocus:
            yield w
        inner = item.layout() if w is None else w.layout()
        if inner is not None:
            yield from stops(inner)


class Pick(QPushButton):
    """One of Today's things, cut to the room there is."""

    def __init__(self, text, slot):
        super().__init__(objectName="ghost")
        self.whole = text
        self.setAccessibleName(f"One thing: {text}")
        self.setToolTip(f"<span>{html.escape(text)}</span>")
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.clicked.connect(lambda: slot(text))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.setText(self.fontMetrics().elidedText(self.whole, Qt.ElideRight, self.width() - 28).replace("&", "&&"))


class TodayPicks(QWidget):
    """Today's things, to click as the one thing a focus is for: they are written into `line`, where typing stays possible.
    Hidden while Today is empty."""

    def __init__(self, todo, focus, line):
        super().__init__()
        self.todo, self.line, self.shown = todo, line, None
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(6)
        todo.subscribe(self.refresh)
        focus.subscribe(lambda: self.setEnabled(focus.state != "focus"))
        self.refresh()

    def refresh(self):
        texts = [t.text for t in self.todo.today]
        if texts == self.shown:
            return
        self.shown = texts
        while self.lay.count():
            old = self.lay.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        before = self.line
        for text in texts:
            b = Pick(text, self.pick)
            self.lay.addWidget(b, 1)
            QWidget.setTabOrder(before, b)  # as it is seen, not as it was made
            before = b
        self.setVisible(bool(texts))

    def pick(self, text):
        self.line.setText(text)
        self.line.setCursorPosition(0)
        self.line.setFocus()
