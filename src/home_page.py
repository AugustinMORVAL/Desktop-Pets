"""Home, where the window opens: "What do you need right now?", a few big tiles that each open a small choice under
them, and above them what is going on. Built from hub.py's pieces.
A new need is a line in HomePage's `needs` and a method making its choice. Every exercise (exercises.py) has its tile.
"""
import time

from PySide6.QtCore import QRectF, QSize, Qt, QTime, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSpacerItem, QVBoxLayout, QWidget

from catalogue import title_of
from exercises import EXERCISES
from focus import FIVE, LENGTHS, MORE
from focus_help import KeptThoughts, OneThing, breakable, just_five
from hub import Hero, add_row, button, group, label, page_body, paw_pixmap, pets_line, scrolling, segments, setting
from play_extras import FetchRow
from rough_day import CLOSE, HELP, IDEA


def greeting(hour):
    return ("Good night" if hour < 5 else "Good morning" if hour < 12 else "Good afternoon" if hour < 18
            else "Good evening")


class Tile(QPushButton):
    """Something to ask for, shown by one of the user's pets acting it: still, and moving under the mouse. A big one is
    a need, and stays lit while its choice is open."""

    def __init__(self, hub, text, anim, slot, big=False):
        super().__init__(objectName="play", checkable=big)
        self.hub, self.text_, self.anim, self.pet, self.friend = hub, text, anim, None, None
        self.tall = 80 if big else 56  # its pet's height
        self.setProperty("big", big)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(text)
        self.setMinimumHeight(self.tall + 68)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.clicked.connect(slot)
        self.still = {"sleep": 5, "sit": 5, "play": 2}.get(anim, 0)  # the frame that best says what it does
        self.frame = self.still

    def set_pet(self, pet, friend=None):
        """friend: another one, close beside it."""
        if (pet, friend) != (self.pet, self.friend):
            self.pet, self.friend = pet, friend
            self.update()

    def tick(self, i):
        frame = i if self.underMouse() else self.still
        if frame != self.frame:
            self.frame = frame
            self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        qp = QPainter(self)
        qp.setPen(QColor("#ffffff") if self.isEnabled() else QColor(255, 255, 255, 110))
        words = qp.boundingRect(QRectF(4, 0, self.width() - 8, self.height() - 12),  # two lines in a narrow window
                                Qt.AlignHCenter | Qt.AlignBottom | Qt.TextWordWrap, self.text_)
        qp.drawText(words, Qt.AlignCenter | Qt.TextWordWrap, self.text_)
        qp.setOpacity(1 if self.pet and self.isEnabled() else 0.35)
        shown = [self.hub.look(p, self.anim, self.frame, self.tall) for p in (self.pet, self.friend) if p] \
            or [paw_pixmap(28, "#ffffff")]
        sizes = [pm.deviceIndependentSize() for pm in shown]
        span = sizes[0].width() + sum(s.width() * CLOSE for s in sizes[1:])
        k = min(1.0, self.width() / span)
        x = (self.width() - span * k) / 2
        for pm, s in zip(shown, sizes):
            qp.drawPixmap(QRectF(x, words.top() - 8 - s.height() * k, s.width() * k, s.height() * k), pm, QRectF(pm.rect()))
            x += s.width() * k * CLOSE


class Now(QFrame):
    """Something going on: the pet doing it, what it is, the button that ends it, and what else can be asked meanwhile.
    words: more to read under it. Hidden when nothing is."""

    def __init__(self, hub, slot, *more, words=""):
        super().__init__(objectName="group")
        self.hub, self.more, self.anim, self.pet = hub, more, "sit", None
        self.btn = button("Stop", "ghost", slot)
        row = setting("-", "-", self.btn)
        self.title, self.line = row.findChild(QLabel, "rowTitle"), row.findChild(QLabel, "rowSub")
        self.title.setTextFormat(Qt.PlainText)  # may be what they typed
        self.title.setWordWrap(True)
        self.pic = QLabel(fixedSize=QSize(72, 52), alignment=Qt.AlignHCenter | Qt.AlignBottom)
        row.layout().insertWidget(0, self.pic)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(row)
        if words:
            said = label(words, "rowTitle", wordWrap=True)
            said.setContentsMargins(102, 0, 16, 14)
            lay.addWidget(said)
        self.below = QWidget()
        buttons = QHBoxLayout(self.below)
        buttons.setContentsMargins(16, 0, 16, 14)
        buttons.setSpacing(8)
        buttons.addSpacerItem(QSpacerItem(86, 0, QSizePolicy.Maximum))  # under the text, or as near as a small window lets
        for b in more:
            buttons.addWidget(b)
        buttons.addStretch()
        lay.addWidget(self.below)
        self.hide()

    def show_(self, pet, anim, title, line, press="Stop", more=()):
        self.pet, self.anim = pet, anim
        self.title.setText(title)
        self.line.setText(line)
        self.btn.setText(press)
        self.btn.setAccessibleName(f"{press}: {title}")
        for b in self.more:
            b.setVisible(b in more)
        self.below.setVisible(bool(more))
        self.show()

    def tick(self, i):
        if self.pet in self.hub.shop.names():
            self.pic.setPixmap(self.hub.look(self.pet, self.anim, i, 48))


class HomePage(QWidget):
    # what each tile of Play says, what it asks every pet out to do, and the animation its pet shows
    INTERACTIONS = (("Call", "call", "run"), ("Treat", "treat", "sit"), ("Play", "play", "play"), ("Nap", "nap", "sleep"))
    ACTS = {"breathe": "sit", "stretch": "stretch", "look_away": "walk"}  # what the pet of an exercise's tile does

    def __init__(self, hub):
        super().__init__()
        self.hub, self.focus, self.exercises, self.rough = hub, hub.focus, hub.exercises, hub.rough
        needs = [n for n in (  # (its key; its tile's words and its pet's animation; what makes its choice)
            ("focus", "Focus", "sleep", self.focus_choice) if self.focus else None,
            ("break", "Take a break", "sit", self.break_choice) if self.exercises else None,
            ("play", "Play", "play", self.play_choice),
            ("rough", "Rough day", "sleep", self.rough_choice) if self.rough else None) if n]

        body, lay = page_body()
        self.hero = Hero("Hello")
        self.hero.add_action(button("Everyone out", "ghost", lambda: hub.shop.set_all(True)))
        self.hero.add_action(button("All home", "ghost", lambda: hub.shop.set_all(False)))
        self.hero.finish_actions()
        lay.addWidget(self.hero)

        self.idea_btn = button(IDEA, "ghost", lambda: self.rough.idea())
        self.resting = Now(hub, lambda: self.rough.stop(), self.idea_btn, words=HELP)
        lay.addWidget(self.resting)
        self.hold_btn = button("Hold a thought", "ghost", lambda: hub.hold())
        self.hold_btn.setToolTip("Something on your mind? A pet keeps it for later")
        self.offers = [button(e.short, "ghost", lambda _=False, k=k: self.start_exercise(k)) for k, e in EXERCISES.items()]
        self.offers.append(button("Play", "ghost", lambda: self.focus.play()))  # the same as over the cushion
        self.focusing = Now(hub, self.focus_pressed, self.hold_btn, *self.offers)
        self.exercising = Now(hub, lambda: self.exercises.stop())
        lay.addWidget(self.focusing)
        lay.addWidget(self.exercising)
        self.thoughts = KeptThoughts(hub.thoughts, self.focus, hub.list_pet and hub.list_pet.take_thought) if hub.thoughts else None
        if self.thoughts:
            lay.addWidget(self.thoughts)

        lay.addWidget(label("What do you need right now?", "question", wordWrap=True))
        row = QHBoxLayout()
        row.setSpacing(10)
        lay.addLayout(row)
        self.needs, self.choices, self.opened = {}, {}, None
        self.starts = {}  # each exercise's tile
        self.calm = False  # on a rough day: the page is as quiet as it can be
        for key, text, anim, _ in needs:
            self.needs[key] = Tile(hub, text, anim, lambda _=False, k=key: self.open(k), big=True)
            row.addWidget(self.needs[key])
        for key, _, _, choice in needs:
            self.choices[key] = choice()
            self.choices[key].hide()
            lay.addWidget(self.choices[key])
        lay.addStretch()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = scrolling(body)
        outer.addWidget(self.scroll)
        for core in (self.focus, self.exercises, self.rough):
            if core:
                core.subscribe(self.show_now)

    def open(self, key):
        """Shows a need's choice under the tiles, and only that one; asked again, or None, puts it away."""
        self.opened = None if key == self.opened else key
        for k, tile in self.needs.items():
            tile.setChecked(k == self.opened)
            self.choices[k].setVisible(k == self.opened)
        if self.opened:  # once laid out: in a small window it may be below the edge
            QTimer.singleShot(0, self, lambda c=self.choices[key]: self.scroll.ensureWidgetVisible(c, 0, 24))

    # what each need offers
    def focus_choice(self):
        box, row = group(), QFrame(objectName="row")
        lay = QVBoxLayout(row)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(12)
        self.focus_line = label("", "rowSub", wordWrap=True)
        lay.addWidget(self.focus_line)
        line = QHBoxLayout()
        line.setSpacing(12)
        line.addWidget(label("One thing, if you like", "rowTitle"))
        self.thing = OneThing(self.focus)
        self.thing.started = lambda: self.started(self.focusing)
        line.addWidget(self.thing, 1)
        lay.addLayout(line)
        if self.hub.todo:
            from list_page import TodayPicks
            self.picks = TodayPicks(self.hub.todo, self.focus, self.thing)
            lay.addWidget(self.picks)
        line = QHBoxLayout()
        seg, self.lengths = segments(self, {f"{n} min": n for n in LENGTHS}, self.focus.set_minutes)
        line.addWidget(seg)
        line.addStretch()
        self.focus_btn = button("Start", "primary", lambda: self.thing.start())
        self.focus_btn.setAccessibleName("Start focusing")
        line.addWidget(self.focus_btn)
        lay.addLayout(line)
        add_row(box, row)
        self.five = just_five(self.focus, self.thing)
        add_row(box, self.five)
        return box

    def break_choice(self):
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(10)
        for kind, e in EXERCISES.items():
            self.starts[kind] = Tile(self.hub, e.short, self.ACTS[kind], lambda _=False, k=kind: self.start_exercise(k))
            row.addWidget(self.starts[kind])
        lay.addLayout(row)
        self.break_line = label("", "rowSub", wordWrap=True, alignment=Qt.AlignCenter)
        lay.addWidget(self.break_line)
        return box

    def play_choice(self):
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(10)
        lay.addLayout(row)
        self.tiles = [Tile(self.hub, text, anim, lambda _=False, a=action: self.hub.shop.interact(a))
                      for text, action, anim in self.INTERACTIONS]
        for t in self.tiles:
            row.addWidget(t)
        if self.hub.fetch:
            self.fetch_row = FetchRow(self.hub.fetch, self.hub.shop)
            lay.addWidget(self.fetch_row)
        return box

    def rough_choice(self):
        box = group()
        self.rough_btn = button("Start", "primary", self.start_rough)
        self.rough_btn.setAccessibleName("Start Rough day")
        row = setting("Rough day", "-", self.rough_btn)
        self.rough_line = row.findChild(QLabel, "rowSub")
        add_row(box, row)
        return box

    # starting and stopping
    def start_exercise(self, kind):
        self.exercises.start(kind)
        self.started(self.exercising)

    def start_rough(self):
        self.rough.start(time.time())
        self.started(self.resting)

    def started(self, now):
        """The button pressed is gone: on to the one that stops it, at the top."""
        now.btn.setFocus()
        self.scroll.verticalScrollBar().setValue(0)

    def focus_pressed(self):
        focus = self.focus
        focus.go_on(time.time()) if focus.state == "done" and focus.length == FIVE else focus.stop()

    def show_now(self):
        """What is going on, first on the page. What can't be started twice is off meanwhile, its choice put away."""
        focus, ex, rough = self.focus, self.exercises, self.rough
        doing = ex and ex.pet
        if rough:
            if rough.on:
                self.resting.show_(rough.pet, "sleep", "Rough day", "Your pets are staying close to you.", "Back to usual",
                                   [self.idea_btn])
                self.idea_btn.setEnabled(bool(self.hub.shop.on_screen()))
            else:
                self.resting.hide()
            self.set_off("rough", rough.on, "")
            self.rough_btn.setEnabled(rough.available())
            self.rough_line.setText("Your pets come and lie down close to you, and stay quiet for half an hour."
                                    if rough.available() else "Add a pet first.")
            if self.thoughts and self.calm != rough.on:  # as it starts, and as it ends
                self.calm = self.thoughts.quiet = rough.on
                self.thoughts.refresh()
        if focus:
            on = focus.state == "focus"
            if on:
                self.focusing.show_(focus.pet, "sleep", breakable(focus.thing) or "You are focusing",
                                    f"{focus.minutes_left()} min left. Your pets are asleep.",
                                    more=[self.hold_btn] if self.hub.thoughts else ())
            elif focus.offers() and not doing:  # what the pet on the cushion asks
                five = focus.length == FIVE
                self.focusing.show_(focus.pet, "sit", "That was 5 minutes, well done!" if five else "Time's up, well done!",
                                    "Keep going, or take a break?" if five else "Time for a break. What would you like?",
                                    f"{MORE} more" if five else "Not now", self.offers)
            else:
                self.focusing.hide()
            self.set_off("focus", on, "You are focusing")
            best = f" Best run: {focus.best}, with {title_of(focus.best_pet)}." if focus.best else ""
            self.focus_line.setText("Your pets sleep while you work. Finish, and one of them takes a break with you." + best)
            for b in self.lengths.buttons():
                b.setChecked(b.value == focus.minutes)
        if ex:
            if doing:
                e = EXERCISES[ex.kind]
                self.exercising.show_(ex.pet, self.ACTS[ex.kind], e.name, f"{title_of(ex.pet)} {e.doing}")
            else:
                self.exercising.hide()
            self.set_off("break", bool(doing), "One at a time")
            for t in self.starts.values():
                t.setEnabled(ex.available())
            self.break_line.setText("A minute with a pet, or 20 seconds for your eyes. Stop any time." if ex.available()
                                    else "Your pet is asleep on the cushion." if self.hub.shop.names() else "Add a pet first.")

    def set_off(self, key, off, why):
        if off and self.opened == key:
            self.open(None)
        self.needs[key].setEnabled(not off)
        self.needs[key].setToolTip(why if off else "")

    # the shop changed
    def refresh(self):
        shop = self.hub.shop
        names, out = shop.names(), shop.out()
        self.hero.sub.setText("No pets yet. Add one under Pets." if not names else f"{pets_line(len(names))}  ·  "
                              + (f"{len(out)} out on screen." if out else "all at home. Let someone out?"))
        cast = out + [p for p in names if p not in out]  # those out first, a different one on each tile if there are enough
        for k, t in enumerate((*self.needs.values(), *self.starts.values())):
            t.set_pet(cast[k % len(cast)] if cast else None)
        if "rough" in self.needs and len(cast) > 1:  # two, close together
            k = len(self.needs) - 1
            self.needs["rough"].set_pet(cast[k % len(cast)], cast[(k + 1) % len(cast)])
        here = shop.on_screen() or [p for p in names if p != shop.tucked][:1]  # nobody: the one that would come out
        for k, t in enumerate(self.tiles):
            t.set_pet(here[k % len(here)] if here else None)
            t.setEnabled(bool(here))
            t.setToolTip("" if here else "Add a pet first")
        self.show_now()

    def tick(self, i):
        does = "sleep" if self.hub.shop.asleep or self.hub.shop.resting else "walk"
        self.hero.set_walkers([self.hub.look(p, does, i, 56) for p in self.hub.shop.out()[:6]])
        for x in (*self.needs.values(), *self.starts.values(), *self.tiles, self.resting, self.focusing, self.exercising):
            x.tick(i)

    def showEvent(self, e):
        self.hero.lay.itemAt(0).widget().setText(greeting(QTime.currentTime().hour()))
        if not e.spontaneous():  # calm each time you come back to it
            self.open(None)
        super().showEvent(e)
