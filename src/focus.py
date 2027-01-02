"""Focus: work for a while, your pets asleep beside you, one of them on the cushion that keeps the time.
No Qt here (docs/adr/0001): time comes in through tick(now), in seconds, about once a second while state is set."""
import math
import random

LENGTHS = (15, 25, 50)  # minutes offered in one click
LONGEST = 180  # minutes, for a length they type
DEFAULT = 25
FIVE = 5        # "Just 5 minutes", for when starting is the hard part: never kept as the usual length
MORE = 15       # what it offers next
THING = 80      # letters in the one thing: a short line
AWAY = 60       # s without a tick: the computer slept, and that time doesn't count
BREAK = 5 * 60  # s to play once time is up; then the cushion leaves by itself
CHEER = 3       # s of hearts on the cushion before anything else is said


def one_thing(text):
    """In one short line, cut where the field it is typed in cuts it: Qt counts most emoji as two letters."""
    return " ".join(text.split()).encode("utf-16-le", "ignore")[:2 * THING].decode("utf-16-le", "ignore").rstrip()


class Focus:
    """The only writer of the store keys `focus/minutes`, `focus/best` and `focus/best_pet`. Subscribers get a call after each change and each tick.
    A session isn't kept if the app quits."""

    def __init__(self, shop, store, rng=random):
        self.shop, self.store, self.rng = shop, store, rng
        saved = str(store.value("focus/minutes"))  # some stores only give strings back
        self.minutes = int(saved) if saved.isdecimal() and 1 <= int(saved) <= LONGEST else DEFAULT  # the usual length
        self.length = self.minutes  # of the session going on, or just finished
        self.thing = ""     # the one thing it is for, if they said; forgotten afterwards
        self.state = None   # None | "focus" | "done"
        self.pet = None     # the one on the cushion; None if the shop is empty
        self.playing = False  # the game is open: the pet is in it, not on the cushion
        self.stepped_down = False  # in the break: it left the cushion for an exercise (exercises.py)
        best = str(store.value("focus/best"))
        self.best = int(best) if best.isdecimal() else 0
        self.best_pet = str(store.value("focus/best_pet") or "")
        self.now = self.until = 0.0
        self.announce = lambda minutes: None  # called once when time is up
        self.over = lambda pet, early: None  # for the last word: finished and the hearts are gone; then, or early, at stop()
        self.busy = lambda: False  # they are in the middle of something: the last word waits
        self.owed = False  # the last word of a finished one is still to come
        self.subscribers = []
        shop.subscribe(self._shop_changed)

    # reading
    def subscribe(self, fn):
        self.subscribers.append(fn)

    def minutes_left(self) -> int:
        return max(1, math.ceil((self.until - self.now) / 60))

    def progress(self) -> float:
        """How much of the session is behind you, 0 to 1."""
        if self.state != "focus":
            return float(self.state == "done")
        return min(1.0, max(0.0, 1 - (self.until - self.now) / (self.length * 60)))

    def can_play(self) -> bool:
        """A game may start: a focus was finished, and the break isn't over."""
        return self.state == "done" and self.now < self.until

    def offers(self) -> bool:
        """The break is on and the pet waits for what they would like: an exercise or the game."""
        return self.can_play() and self.pet is not None and not self.playing

    # commands
    def set_minutes(self, minutes):
        """How long the next session is; the one going on keeps its length."""
        if self.state != "focus":
            self.minutes = minutes
            self.store.setValue("focus/minutes", minutes)
        self._changed()

    def start(self, now, minutes=None, thing=""):
        """For the usual length, unless told another. thing: the one thing it is for."""
        if self.state != "focus":
            self.pet, self.thing = None, one_thing(thing)
            self._begin(now, minutes or self.minutes)

    def go_on(self, now):
        """A little more of the same, once time is up: the same pet, the same one thing."""
        if self.state == "done":
            self._begin(now, MORE)

    def stop(self):
        """Stop early, or put the cushion away once time is up: everyone is awake and back on the screen."""
        pet, early = self.pet, self.state == "focus"
        self.state = self.pet = None
        self.thing, self.playing, self.stepped_down, self.owed = "", False, False, False
        self.shop.tuck(None)
        self.shop.set_asleep(False)
        self._changed()
        self.over(pet, early)

    def speak(self) -> bool:
        """The last word of a finished focus, if it is still to come and they aren't in the middle of something."""
        if not self.owed or self.busy():
            return False
        self.owed = False
        self.over(self.pet, False)
        return True

    def play(self):
        """Open the game, if there is someone to play with."""
        if self.can_play() and self.pet:
            self.playing, self.stepped_down = True, False
            self.shop.tuck(self.pet)
            self._changed()

    def step_down(self):
        """In the break, the pet leaves the cushion and is on the screen again; the cushion stays."""
        if self.offers():
            self.stepped_down = True
            self.shop.tuck(None)
            self._changed()

    def leave_game(self):
        """Back to the cushion, or everyone back on the screen if the break is over."""
        if self.playing:
            self.playing = False
            self._changed() if self.can_play() else self.stop()

    def score(self, points, pet) -> bool:
        """Whether it is a new best; then it is kept."""
        if points <= self.best:
            return False
        self.best, self.best_pet = points, pet
        self.store.setValue("focus/best", points)
        self.store.setValue("focus/best_pet", pet)
        self._changed()
        return True

    def tick(self, now):
        gap, self.now = now - self.now, now
        if not 0 <= gap <= AWAY:  # asleep, or the clock was set: carry on from where we were
            self.until += gap
        if self.state and now >= self.until:
            if self.state == "focus":
                self.state, self.until, self.owed = "done", now + BREAK, True
                self.shop.set_asleep(False)
                self.announce(self.length)
            elif not self.playing:  # a game going on is never cut short
                self.stop()
                return
        if not self.playing and now >= self.until - BREAK + CHEER:
            self.speak()
        self._changed()

    # inside
    def _begin(self, now, minutes):
        self.state, self.now, self.length, self.until = "focus", now, minutes, now + minutes * 60
        self.playing = self.stepped_down = self.owed = False
        self._pick()
        self.shop.set_asleep(True)
        self._changed()

    def _pick(self):
        """Someone for the cushion, off the screen meanwhile: a pet that is out, else any."""
        if self.pet not in self.shop.names():
            pets = self.shop.out() or self.shop.names()
            self.pet = self.rng.choice(pets) if pets else None
        self.shop.tuck(None if self.stepped_down else self.pet)

    def _shop_changed(self):
        if self.state:
            self._pick()  # it may have been removed, renamed or let out again
            self._changed()

    def _changed(self):
        for fn in list(self.subscribers):
            fn()
