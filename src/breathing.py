"""Breathe with me: one pet sits and breathes slowly for about a minute, and the user follows.
No Qt here (docs/adr/0001): the pet does the breathing (pet_life.py), the Stage tells when it is over."""
import random

WHOLE = "That was a whole minute. Well done."
EARLY = "That was good. Every breath counts."


class Breathing:
    """`pet` is the one breathing with the user, or None. Subscribers get a call when that changes."""

    def __init__(self, shop, rng=random):
        self.shop, self.rng = shop, rng
        self.pet = None
        self.subscribers = []
        shop.subscribe(self._shop_changed)

    # reading
    def subscribe(self, fn):
        self.subscribers.append(fn)

    def available(self) -> bool:
        """Whether there is a pet to breathe with, on the screen or to let out."""
        return any(p != self.shop.tucked for p in self.shop.names())

    # commands
    def start(self, pet=None):
        """With this pet if it is on the screen, else with one that is; if none is, one comes out."""
        if self.pet or not self.available():
            return
        shop = self.shop
        here = shop.on_screen()
        if pet not in here:
            pet = self.rng.choice(here or [p for p in shop.names() if p != shop.tucked])
        shop.set_hushed(True)  # first: one let out now is there at once, instead of dropping in
        if not here:
            shop.toggle(pet)
        self.pet = pet
        shop.stage.breathe(pet, self._ended)
        self._changed()

    def stop(self):
        if self.pet:
            self.shop.stage.perform(self.pet, "sit")

    def toggle(self, pet=None):
        self.stop() if self.pet else self.start(pet)

    # inside
    def _ended(self, whole):
        """At its end, or cut short: by the user, or by anything else the pet was asked."""
        pet, self.pet = self.pet, None
        self.shop.set_hushed(False)
        self.shop.stage.say(pet, WHOLE if whole else EARLY)
        self._changed()

    def _shop_changed(self):
        if self.pet and self.pet not in self.shop.on_screen():
            self.stop() if self.shop.is_out(self.pet) else self._ended(False)  # on the cushion; or home, or gone

    def _changed(self):
        for fn in list(self.subscribers):
            fn()
