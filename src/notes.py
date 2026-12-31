"""Pinned notes: a few words on a small paper that stays on the screen, or waits in the list of notes.
No Qt here (docs/adr/0001): note_window.py draws them."""
import math
from dataclasses import dataclass

from saved import load, save, words_of
from shop import as_bool

LONGEST = 200  # letters in one
MOST_UP = 5    # on the screen at once
MOST = 50      # with those in the list
PAPERS = ("butter", "rose", "mint", "sky")
FULL = "Five notes are plenty for one screen. Take one down first?"
FULL_LIST = "My paws are full of notes. Throw some away first?"
HIDDEN = "Got it. It's with your hidden notes."
GAP = 14       # between the edge of the screen and a new note, and between two of them


@dataclass(eq=False)
class Note:
    text: str
    paper: str = PAPERS[0]
    x: int | None = None  # where they left it; None: nowhere yet
    y: int | None = None
    folded: bool = False
    up: bool = True       # on the screen; else only in the list


def note(raw) -> Note:
    """From what was saved; an error if it makes no sense."""
    x, y = raw.get("x"), raw.get("y")
    if type(x) is not int or type(y) is not int:
        x = y = None
    paper = raw.get("paper")
    return Note(words_of(raw["text"], LONGEST), paper if paper in PAPERS else PAPERS[0], x, y, raw.get("folded") is True,
                raw.get("up") is True)


class Notes:
    """The only writer of the store keys `notes` and `notes_hidden`, written at each change so that a crash loses nothing."""

    def __init__(self, store):
        self.store, self.subscribers = store, []
        self.all = load(store, "notes", note)
        for n in self.up()[MOST_UP:]:
            n.up = False
        self.hidden = as_bool(store.value("notes_hidden"), False)  # all of them, for a call: still so after a restart
        self.gone = None  # (place, itself) of the one thrown away last, to undo it

    # reading
    def subscribe(self, fn):
        self.subscribers.append(fn)

    def up(self) -> list:
        return [n for n in self.all if n.up]

    def room(self) -> bool:
        """Whether one more can go up."""
        return len(self.up()) < MOST_UP

    def full(self) -> bool:
        return len(self.all) >= MOST

    # commands
    def write(self, text, paper, n=None, at=(None, None)):
        """A new note, pinned up at (x, y), or other words on this one. None if it can't be: no words, or no room. While
        the notes are hidden it is too: the others may be private."""
        text = "\n".join(" ".join(line.split()) for line in text.strip().splitlines())[:LONGEST].strip()
        if not text or n is None and (self.full() or not self.room()):
            return None
        if n is None:
            n = Note(text, paper, *at)
            self.all.append(n)
        n.text, n.paper = text, paper
        self._changed()
        return n

    def move(self, n, x, y):
        n.x, n.y = x, y
        self._changed()

    def fold(self, n):
        n.folded = not n.folded
        self._changed()

    def take_down(self, n):
        n.up = False
        self._changed()

    def put_up(self, n) -> bool:
        """False if there are as many as fit."""
        if not n.up and not self.room():
            return False
        n.up, n.folded = True, False
        self._changed()
        return True

    def throw_away(self, n):
        if n in self.all:
            self.gone = self.all.index(n), n
            self.all.remove(n)
            self._changed()

    def undo(self):
        """Bring back what was thrown away last; into the list, if there is no more room for it on the screen."""
        if self.gone:
            (i, n), self.gone = self.gone, None
            n.up = n.up and self.room()
            self.all.insert(i, n)
            self._changed()

    def forget(self):
        """Too late to undo."""
        self.gone = None
        self._changed()

    def hide(self, on):
        """All of them off the screen, or back."""
        self.hidden = on
        self._changed()

    # inside
    def _changed(self):
        self.store.setValue("notes_hidden", "true" if self.hidden else "false")
        save(self.store, "notes", self.all)
        for fn in list(self.subscribers):
            fn()


# ---------------------------------------------------------------- where they go; every box is (x, y, w, h)
def on_a_screen(box, screens):
    """(x, y) of a box so that all of it is on a screen: the one its middle is on, else the nearest. Where they left it
    isn't changed: it goes back there once that screen is back."""
    x, y, w, h = box
    cx, cy = x + w / 2, y + h / 2

    def away(s):
        return math.hypot(max(s[0] - cx, 0, cx - s[0] - s[2]), max(s[1] - cy, 0, cy - s[1] - s[3]))
    sx, sy, sw, sh = min(screens, key=away)
    return max(sx, min(x, sx + sw - w)), max(sy, min(y, sy + sh - h))


def free_spot(size, taken, screen):
    """(x, y) for a new one: under the others along the right edge, then in the next column; the first place if all is taken."""
    (w, h), (sx, sy, sw, sh) = size, screen
    first = x, y = sx + sw - w - GAP, sy + GAP
    while x >= sx:
        while y + h <= sy + sh:
            hit = next((b for b in taken if x < b[0] + b[2] and b[0] < x + w and y < b[1] + b[3] and b[1] < y + h), None)
            if not hit:
                return x, y
            y = hit[1] + hit[3] + GAP
        x, y = x - w - GAP, sy + GAP
    return first


def beside(pet, boxes) -> bool:
    """Whether a pet stands right next to one of these, not over it."""
    x, y, w, h = pet
    return any(by < y + h and y < by + bh and 0 <= max(bx - x - w, x - bx - bw) < w / 2 for bx, by, bw, bh in boxes)
