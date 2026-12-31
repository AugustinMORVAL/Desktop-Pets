"""What a pet does with My list (todo.py): a small joy when something is done, picking one thing, closing the day.
No Qt here (docs/adr/0001). A pet only speaks of the list when asked, and on a rough day (rough_day.py) it pushes nothing."""
import random
import time

from focus import FIVE
from todo import FULL, short

GOT_IT = {"today": "Got it. It's in Today.", "later": "Got it. It waits in Later."}
KEPT = "Got it. I'll remember."
EMPTY = "Your list is empty, and that's fine."
ENOUGH = "You did what you could today, and that's enough. Rest well."
ENOUGH_ROUGH = "That's enough for today. We're staying close."


class ListPet:
    def __init__(self, todo, shop, focus, exercises, rough, rng=random, now=time.time):
        self.todo, self.shop, self.focus, self.exercises, self.rough = todo, shop, focus, exercises, rough
        self.rng, self.now = rng, now
        self.pet = None  # the last one that spoke
        self.hush = lambda: False  # what a pet says on a rough day is in the bubble: that stays
        self.note = lambda words: None  # says it when there is no pet at all
        self.show = lambda id: None     # one was picked: the page points at it
        self.closed = lambda: None      # the day is closed: opens what was done today
        todo.ticked = self.cheer

    def free(self) -> bool:
        """Whether picking one thing can lead to a focus, and closing the day to a nap: not in the middle of a focus."""
        return self.focus.state != "focus"

    def can_pick(self) -> bool:
        return self.free() and not self.rough.on

    def cheer(self):
        """Something is done: a hop with a heart; with less motion, sitting. Not while the pets are asked to be quiet."""
        here = self.shop.on_screen()
        if here and not self.shop.quiet:
            self.shop.stage.perform(self.rng.choice(here), "treat")

    def kept(self, words=KEPT, pet=None):
        """A short word that something was put on the list."""
        here = self.shop.on_screen()
        if here and not self.exercises.pet and not self.hush():
            self.shop.stage.say(pet if pet in here else self.rng.choice(here), words)

    def take_thought(self, text) -> bool:
        """A thought that was kept during a focus goes on the list."""
        task = self.todo.add(text)
        self.kept(GOT_IT[self.todo.place_of(task.id)] if task else FULL)
        return task is not None

    def pick(self, pet=None):
        """Picks one thing for the user, and says it with a way to begin."""
        if not self.can_pick():
            return
        task = self.todo.pick(self.rng)
        if not task:
            return self._say(pet, EMPTY)
        self.show(task.id)
        more = len(self.todo.today) + len(self.todo.later) > 1
        begin = f"Just {FIVE} minutes", lambda: self.focus.start(self.now(), FIVE, task.text)
        self._say(pet, f"How about “{short(task.text)}”?",
                  (begin, ("Another one", lambda: self.pick(self.pet)) if more else ("Not now", lambda: None)))

    def enough(self, pet=None):
        """Closes the day: a warm word, then a nap. Nothing on the list changes, and nothing stops the user from going on."""
        if not self.free():
            return
        self.closed()
        if self.rough.on:  # they are lying down close by already
            return self.hush() or self._say(pet, ENOUGH_ROUGH)
        self._say(pet, ENOUGH)
        self.shop.interact("nap")

    # inside
    def _say(self, pet, words, choices=()):
        """By this pet, else by one in sight, else by one that comes out for it."""
        shop = self.shop
        self.exercises.stop()  # its bubble would be lost, and its pet busy
        here = shop.on_screen()
        home = [p for p in shop.names() if p != shop.tucked]
        if not here and home:
            here = [self.rng.choice(home)]
            shop.toggle(here[0])
        elif not here and shop.tucked:
            here = [shop.tucked]  # it speaks from the cushion
        self.pet = pet if pet in here else self.rng.choice(here) if here else None
        if here:
            if choices and self.pet != shop.tucked:
                shop.stage.perform(self.pet, "listen")
            shop.stage.say(self.pet, words, choices)
        else:
            self.note(words)
