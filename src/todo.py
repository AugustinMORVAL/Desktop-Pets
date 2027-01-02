"""My list: what the user would like to do, kept by the pets. Today has room for three things, Later for the rest, and what
was done stays in Done today until the next day begins. Nothing is counted, and nothing moves by itself.
No Qt here (docs/adr/0001). It stays in the app's settings on this computer: never sent, never logged."""
import json
import random
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from focus import one_thing
from thoughts import LONGEST

TODAY = 3    # things: few enough to begin
STEPS = 5    # tiny steps in one thing
MOST = 100   # things in Later; also what can be added by hand to Done today
NIGHT = 4    # o'clock: when the next day begins, so whoever works late isn't cut at midnight
OPEN = ("today", "later")
LISTS = (*OPEN, "done")

NO_ROOM = "Today has its three things, so it waits in Later."
FULL = "My paws are full: tick some away first."
TODAY_FULL = "Today has its three things. Move one to Later first."


def clean(text):
    return " ".join(str(text).split())


def short(text, most=60):
    """For a pet to say, or a line to show."""
    return text if len(text) <= most else text[:most - 1].rstrip() + "…"


def day_of(now):
    return str((datetime.fromtimestamp(now) - timedelta(hours=NIGHT)).date())


@dataclass
class Step:
    text: str
    done: bool = False


@dataclass
class Task:
    text: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex)  # the same for as long as it exists, also in Done today
    steps: list = field(default_factory=list)
    extra: bool = False  # never was on the list: added straight to Done today

    def next_step(self):
        """The first step still to do, or None."""
        return next((s for s in self.steps if not s.done), None)

    def stepped(self) -> bool:
        """It has steps and all of them are done: time to ask whether it is done too."""
        return bool(self.steps) and not self.next_step()


class Todo:
    """`today`, `later` and `done`: Tasks in the order they are shown; read only, and read again after each change. The only
    writer of the store keys `todo` (JSON), `todo_before` (as it was when the app last started) and `todo_damaged` (what
    couldn't be read, kept aside). Written at each change, so that a crash loses nothing. Subscribers get a call after each
    change and must only read."""

    def __init__(self, store, clock=time.time):
        self.store, self.clock, self.subscribers = store, clock, []
        self.ticked = lambda: None  # called once something is done, for a small joy (list_pet.py)
        self.undoing = None  # (what was just done, in words; the JSON of how it was before)
        self.picked = None   # id of the one a pet picked last
        self.was_in = {}     # id of a ticked one -> (which list, where in it)
        raw = store.value("todo")
        lists, self.damaged = read(raw)
        if self.damaged:  # nothing is thrown away: what can't be read waits aside, for whoever helps
            store.setValue("todo_damaged", str(raw))
            lists = lists or read(store.value("todo_before"))[0]
        elif raw:
            store.setValue("todo_before", raw)
        self._show(lists or {})
        self.saved = self._json()
        self.new_day()

    # reading
    def subscribe(self, fn):
        self.subscribers.append(fn)

    def get(self, id):
        """The Task, on the list or in Done today; None if it is gone."""
        return next((t for k in LISTS for t in getattr(self, k) if t.id == id), None)

    def place_of(self, id):
        """"today", "later", "done", or None."""
        return next((k for k in LISTS for t in getattr(self, k) if t.id == id), None)

    def find(self, thing):
        """The Task a focus is for, by its one thing (focus.Focus.thing); one that is done only if none is open."""
        thing = clean(thing)
        return next((t for t in (*self.today, *self.later, *reversed(self.done)) if thing and one_thing(t.text) == thing),
                    None)

    # commands: adding
    def add(self, text, to="today"):
        """Returns the Task: in Today while there is room, else in Later (place_of tells). One already on the list isn't
        added twice. None if it can't be: nothing but spaces, too long, or Later is full."""
        text = clean(text)
        same = next((t for t in self.today + self.later if t.text == text), None)
        if same or not text or len(text) > LONGEST:
            return same
        room = len(self.today) < TODAY
        place = to if room else "later"
        if place == "later" and len(self.later) >= MOST:
            return None
        task = Task(text)
        getattr(self, place).append(task)
        self._changed(NO_ROOM if place != to else f"It's in {place.capitalize()}.")
        return task

    def add_done(self, text):
        """Something they did that never was on the list. Returns the Task, or None as add() does."""
        text = clean(text)
        self.new_day()
        if not text or len(text) > LONGEST or len(self.done) >= MOST:
            return None
        task = Task(text, extra=True)
        self.done.append(task)
        self._changed("That counts.")
        self.ticked()
        return task

    def rename(self, id, text) -> bool:
        task, text = self.get(id), clean(text)
        if not task or not text or len(text) > LONGEST:
            return False
        if text != task.text:
            task.text = text
            self._changed("Changed.")
        return True

    # commands: done, or not
    def tick(self, id):
        """Done: it goes to Done today."""
        if self.place_of(id) in OPEN:
            self.new_day()
            task = self.get(id)
            self.was_in[id] = self._take(task)
            self.done.append(task)
            self._changed(f"“{short(task.text)}” is done.")
            self.ticked()

    def untick(self, id):
        """Not done after all: back where it was. One that never was on the list just leaves."""
        task = self.get(id)
        if self.place_of(id) != "done":
            return
        if task.extra:
            return self.remove(id)
        self._take(task)
        self._insert(task, *self.was_in.pop(id, ("today", TODAY)))
        self._changed()

    def remove(self, id):
        if task := self.get(id):
            self._take(task)
            self._changed(f"“{short(task.text)}” is off the list.")

    def undo(self):
        """Take back what was just done."""
        if self.undoing:
            self._show(read(self.undoing[1])[0])
            self._changed()

    def forget(self):
        """Nothing more to say about what was just done: too late to undo."""
        self.undoing, self.damaged = None, False

    # commands: where things are
    def move(self, id, to) -> bool:
        """To "today" (its end) or "later" (its top). False if there is no room in Today."""
        place = self.place_of(id)
        if place not in OPEN or place == to:
            return place == to
        if to == "today" and len(self.today) >= TODAY:
            return False
        task = self.get(id)
        self._take(task)
        self._insert(task, to, 0 if to == "later" else TODAY)
        self._changed(f"Moved to {to.capitalize()}.")
        return True

    def shift(self, id, by):
        """One place up (-1) or down (1) in its list."""
        tasks = getattr(self, self.place_of(id) or "today")
        i = next((i for i, t in enumerate(tasks) if t.id == id), None)
        if i is not None and 0 <= i + by < len(tasks):
            tasks.insert(i + by, tasks.pop(i))
            self._changed()

    def rest_later(self):
        """What is left in Today goes back to Later."""
        if self.today:
            self.later, self.today = self.today + self.later, []
            self._changed("Moved to Later. It can wait.")

    # commands: tiny steps
    def add_step(self, id, text) -> bool:
        """False if it can't be: nothing but spaces, too long, or it has STEPS already."""
        task, text = self.get(id), clean(text)
        if not task or not text or len(text) > LONGEST or len(task.steps) >= STEPS:
            return False
        task.steps.append(Step(text))
        self._changed("Step added.")
        return True

    def tick_step(self, id, i, done=True):
        """The last one never ticks the task: see Task.stepped()."""
        task = self.get(id)
        if task and 0 <= i < len(task.steps) and task.steps[i].done != done:
            task.steps[i].done = done
            self._changed("One step done." if done else None)

    def remove_step(self, id, i):
        task = self.get(id)
        if task and 0 <= i < len(task.steps):
            del task.steps[i]
            self._changed("Step removed.")

    # choosing
    def pick(self, rng=random):
        """One thing for whoever finds it hard to choose: from Today, else from Later, and another than last time if there
        is one. None if the list is empty."""
        others = lambda tasks: [t for t in tasks if t.id != self.picked]  # noqa: E731
        some = others(self.today) or others(self.later) or self.today or self.later
        if not some:
            return None
        task = rng.choice(some)
        self.picked = task.id
        return task

    # the day
    def new_day(self) -> bool:
        """Once the next day has begun, Done today starts afresh; Today and Later stay as they are. To be called now and
        then by whoever shows them."""
        day = day_of(self.clock())
        if day == self.day:
            return False
        if day > self.day:  # else the clock was set back, or they flew west: the day isn't over
            self.done = []
        self.day = day
        self._changed()
        return True

    # inside
    def _take(self, task):
        """Out of the list it is in. Returns where it was."""
        place = self.place_of(task.id)
        tasks = getattr(self, place)
        i = tasks.index(task)
        del tasks[i]
        return place, i

    def _insert(self, task, place, i):
        """There, or on top of Later if Today was filled meanwhile."""
        if place == "today" and len(self.today) >= TODAY:
            place, i = "later", 0
        getattr(self, place).insert(i, task)

    def _show(self, lists):
        self.today, self.later, self.done = (lists.get(k, []) for k in LISTS)
        self.later, self.today = self.today[TODAY:] + self.later, self.today[:TODAY]
        self.day = lists.get("day") or day_of(self.clock())

    def _json(self):
        return json.dumps({**{k: [as_json(t) for t in getattr(self, k)] for k in LISTS}, "day": self.day})

    def _changed(self, words=None):
        """words: what was just done, if it can be taken back."""
        before, self.saved = self.saved, self._json()
        self.undoing = (words, before) if words else None
        self.store.setValue("todo", self.saved)
        self.store.sync()  # to the disk now, not in a while
        self._tell()

    def _tell(self):
        for fn in list(self.subscribers):
            fn()


# ---------------------------------------------------------------- in the store
def as_json(t):
    return {"id": t.id, "text": t.text, "steps": [[s.text, s.done] for s in t.steps], **({"extra": True} if t.extra else {})}


def read(raw):
    """({"today": [Task], …, "day": text}, or None if none of it can be read; whether anything had to be left out)"""
    if not raw:
        return None, False
    try:
        data = json.loads(raw)
    except (TypeError, ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        return None, True
    lists, seen, damaged = {}, set(), False
    for k in LISTS:
        items = data.get(k)
        tasks = [as_task(d, seen) for d in items] if isinstance(items, list) else [None]
        lists[k] = [t for t in tasks if t]
        damaged = damaged or None in tasks
    try:
        lists["day"] = str(datetime.strptime(data.get("day"), "%Y-%m-%d").date())
    except (TypeError, ValueError):
        damaged = True
    return lists, damaged


def as_task(d, seen):
    """None if it can't be read. A step that can't be is left out on its own. seen: ids taken already."""
    if not isinstance(d, dict) or not isinstance(d.get("text"), str) or not clean(d["text"]):
        return None
    steps = d.get("steps")
    task = Task(clean(d["text"]), extra=d.get("extra") is True,
                steps=[Step(clean(s[0]), s[1] is True) for s in (steps if isinstance(steps, list) else [])
                       if isinstance(s, list) and len(s) == 2 and isinstance(s[0], str) and clean(s[0])])
    if isinstance(d.get("id"), str) and d["id"] and d["id"] not in seen:
        task.id = d["id"]
    seen.add(task.id)
    return task
