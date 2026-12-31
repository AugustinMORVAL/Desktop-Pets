"""Rough day: the pets lie down close to the user and stay quiet for a while; one of them offers one tiny thing.
Nothing is asked about how the user feels, and nothing is kept: not what they chose, not even that it was used.
No Qt here (docs/adr/0001): time comes in through tick(now), in seconds, about once a second while it is on."""
import math
import random

LASTS = 30 * 60  # s
ARRIVES = 25     # s: the longest its first words wait for the pet to be there
CLOSE = 0.8      # of their width between two pets lying side by side: sheets leave some room around a sleeper

# Every word a pet says here, for people who may feel low or anxious. TO BE REVIEWED by a mental health professional: none
# has read them yet. No mood question, no promise, no "you should", nothing to finish.
COMING = "I'm coming over."
HELLO = ("I'm here. You don't have to do anything.",
         "We're right beside you. No hurry.",
         "It's one of those days. We're staying close.")
IDEA, STAY = "One tiny idea", "Just stay with me"  # the two answers to HELLO; IDEA is in the menu too
STAYING = "Okay. We're staying right here."
HEAVY = "It feels too heavy"  # an answer to STAYING, and in the menu
HELP = ("If this feels too heavy to carry alone, or you might hurt yourself, please talk to someone today: "
        "someone close, a doctor, or your local emergency number.")
BREATH = "Maybe breathe slowly with me for a minute?"  # "Okay" starts Breathe with me (exercises.py)
STEPS = ("Maybe a sip of water?",
         "Maybe look out of the window for a moment?",
         "Maybe let your jaw go loose and your shoulders drop?",
         BREATH,
         "Maybe open a window for some air?",
         "Maybe a few words to someone you like? “Hi” is plenty.",
         "Maybe a song you like?",
         "Maybe some cool water on your face?",
         "Maybe nothing at all for a minute?",
         "Maybe feel both your feet on the floor?",
         "Maybe something soft around your shoulders?",
         "Maybe hold something warm in your hands?",
         "Maybe let one small task wait until tomorrow?")
OKAY, ANOTHER = "Okay", "Another one"
ENDED = "Okay. We're still around."  # ended by the user; by itself, it ends without a word


def places(widths, x, left, right):
    """Where pets this wide lie side by side around x: never in a corner of their screen, and all of them on it."""
    centres = [0.0]
    for a, b in zip(widths, widths[1:]):
        centres.append(centres[-1] + CLOSE * (a + b) / 2)
    first, last, span = widths[0] / 2, widths[-1] / 2, centres[-1]
    squeeze = min(1.0, (right - left - first - last) / span) if span else 1.0  # a whole crowd: closer still
    span *= squeeze
    quarter = (right - left) / 4
    start = min(right - quarter, max(left + quarter, x)) - span / 2
    start = max(left + first, min(right - last - span, start))
    return [start + c * squeeze for c in centres]


class RoughDay:
    """`on`, and `pet`: the one that talks. Subscribers get a call when it starts and ends. Not kept if the app quits."""

    def __init__(self, shop, exercises, rng=random):
        self.shop, self.exercises, self.rng = shop, exercises, rng
        self.on, self.pet = False, None
        self.until = 0.0
        self.arrives = None  # until when its first words wait; None: said
        self.last = None     # the last step offered
        self.aside = lambda text: None  # shows HELP when no pet is on the screen to say it (the only one is on the cushion)
        self.subscribers = []
        shop.subscribe(self._shop_changed)

    # reading
    def subscribe(self, fn):
        self.subscribers.append(fn)

    def available(self) -> bool:
        """Whether there is a pet to come over, on the screen or to let out."""
        return any(p != self.shop.tucked for p in self.shop.names())

    # commands
    def start(self, now, pet=None):
        """pet: the one asked, which does the talking."""
        if self.on or not self.available():
            return
        shop = self.shop
        self.exercises.stop()
        shop.set_resting(True)  # first: one let out now is there at once, instead of dropping in
        if not shop.on_screen():
            shop.toggle(self.rng.choice([p for p in shop.names() if p != shop.tucked]))
        self.on, self.pet, self.last = True, pet, None
        self.until, self.arrives = now + LASTS, now + ARRIVES
        self._gather()
        shop.stage.say(self._speaker(), COMING)
        self._changed()

    def stop(self):
        """Ended by the user."""
        if self.on:
            self._end()
            if self._speaker():
                self.shop.stage.say(self.pet, ENDED)

    def idea(self):
        """One tiny thing, another than the last."""
        if self.on:
            self.last = self.rng.choice([s for s in STEPS if s != self.last])
            okay = (lambda: self.exercises.start("breathe", self.pet)) if self.last == BREATH else lambda: None
            self._ask(self.last, (OKAY, okay), (ANOTHER, self.idea))

    def stay(self):
        self._ask(STAYING, (HEAVY, self.heavy))

    def heavy(self):
        if self._speaker():
            self._ask(HELP, (OKAY, lambda: None), lasts=120)
        else:
            self.aside(HELP)

    def tick(self, now):
        if not self.on:
            return
        if now >= self.until:
            self._end()
        elif self.arrives and self._speaker() and (
                now >= self.arrives or not self.shop.stage.life(self.pet).walking()):
            if self.exercises.pet:  # they are busy with something better
                self.arrives = None
            else:
                self._ask(self.rng.choice(HELLO), (IDEA, self.idea), (STAY, self.stay))

    # inside
    def _ask(self, text, *choices, lasts=None):
        self.arrives = None  # whatever is said first, it needs no other hello
        self.exercises.stop()
        if self._speaker():
            self.shop.stage.perform(self.pet, "listen")
            self.shop.stage.say(self.pet, text, choices, lasts)

    def _speaker(self):
        """The one that talks: it stays the same while it is on the screen."""
        here = self.shop.on_screen()
        if self.pet not in here:
            self.pet = min(here, key=self._away, default=None)
        return self.pet

    def _away(self, pet):
        life = self.shop.stage.life(pet)
        return math.dist((life.x, life.y), life.world.cursor)

    def _gather(self):
        """Everyone walks over, in the order they stand, so that nobody has to go past another."""
        stage = self.shop.stage
        pets = sorted(self.shop.on_screen(), key=lambda p: stage.life(p).x)
        world = stage.life(pets[0]).world
        x, y = world.cursor
        screen = next((g for g in world.screens if g.left <= x < g.right and g.top <= y < g.bottom), world.primary)
        for pet, to in zip(pets, places([stage.life(p).sw for p in pets], x, screen.left, screen.right)):
            stage.perform(pet, "settle", to)

    def _end(self):
        self.on, self.arrives = False, None
        self.shop.set_resting(False)
        self._changed()

    def _shop_changed(self):
        if self.on and not self.shop.out():  # everyone was sent home
            self._end()

    def _changed(self):
        for fn in list(self.subscribers):
            fn()
