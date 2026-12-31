"""Exercises: something short a pet does with the user, one at a time: breathe, stretch, look away from the screen.
No Qt here (docs/adr/0001): the pet does it (pet_life.py), the Stage tells when it is over."""
import math
import random
from dataclasses import dataclass


@dataclass(frozen=True)
class Exercise:
    emoji: str
    short: str   # its name on a small button
    name: str
    doing: str   # after the pet's name, while it goes on
    whole: str   # what the pet says at its end
    early: str   # and when it was cut short


EXERCISES = {  # each key is a pet_life.Command
    "breathe": Exercise("🍃", "Breathe", "Breathe with me", "is breathing with you. Follow along.",
                        "That was a whole minute. Well done.", "That was good. Every breath counts."),
    "stretch": Exercise("🙆", "Stretch", "Stretch with me", "is stretching with you. Only what feels good.",
                        "That was a good stretch. Well done.", "That was good. Every little stretch counts."),
    "look_away": Exercise("🌄", "Look away", "Look away", "will tell you when. Look at something far away.",
                          "I'm back! That was a nice rest for the eyes.", "That was good. Even a short look away counts."),
}


class Exercises:
    """`pet` is the one doing an exercise with the user, `kind` which one (an EXERCISES key); both None otherwise.
    Subscribers get a call when that changes."""

    def __init__(self, shop, focus, rng=random):
        self.shop, self.focus, self.rng = shop, focus, rng
        self.pet = self.kind = None
        self.subscribers = []
        self.done = lambda pet, kind: None  # called after one done to its end, once the pet has said its kind word
        shop.subscribe(self._shop_changed)

    # reading
    def subscribe(self, fn):
        self.subscribers.append(fn)

    def available(self) -> bool:
        """Whether there is a pet to do one with: on the screen, to let out, or on the cushion once the focus is over."""
        return self.focus.offers() or any(p != self.shop.tucked for p in self.shop.names())

    # commands
    def start(self, kind, pet=None):
        """Instead of the one going on, if any. With this pet if it is on the screen, else with one that is; if none is,
        one comes out: this one if it can. In the break after a focus, the one on the cushion steps down for it."""
        self.stop()
        if not self.available():
            return
        shop, focus = self.shop, self.focus
        if focus.offers() and pet in (None, focus.pet):
            pet = focus.pet
            focus.step_down()
        here = shop.on_screen()
        could = here or [p for p in shop.names() if p != shop.tucked]
        if pet not in could:
            pet = self.rng.choice(could)
        shop.set_hushed(True)  # first: one let out now is there at once, instead of dropping in
        if not here:
            shop.toggle(pet)
        self.pet, self.kind = pet, kind
        quiet = kind == "look_away" and shop.less_motion
        shop.stage.exercise(pet, "turn_away" if quiet else kind, self._ended)
        self._changed()

    def stop(self):
        if self.pet:
            self.shop.stage.perform(self.pet, "sit")

    # inside
    def _ended(self, whole):
        """At its end, or cut short: by the user, or by anything else the pet was asked."""
        pet, kind, self.pet, self.kind = self.pet, self.kind, None, None
        self.shop.set_hushed(False)
        words, away = EXERCISES[kind], whole and kind == "look_away"  # away: said until they look at the screen again
        self.shop.stage.say(pet, words.whole if whole else words.early, lasts=math.inf if away else None)
        self._changed()
        if whole:
            self.done(pet, kind)

    def _shop_changed(self):
        if self.pet and self.pet not in self.shop.on_screen():
            self.stop() if self.shop.is_out(self.pet) else self._ended(False)  # on the cushion; or home, or gone

    def _changed(self):
        for fn in list(self.subscribers):
            fn()
