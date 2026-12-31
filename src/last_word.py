"""What is said when a focus is over. No Qt here (docs/adr/0001).
One thing after the other, never all at once:
1. time is up: the system's notification, for whoever looks elsewhere, and hearts over the cushion;
2. the hearts are gone (focus.CHEER), and any other bubble too (focus.busy): one bubble over the cushion, with the treasure
   and one question. "Keep going?" after Just 5 minutes, and its "Break time" leads to the usual one: which break?
3. the thoughts that were kept wait on a tag of the cushion, without a word. Only once it is gone, after the break or because
   the focus was stopped early, a pet on the screen says that it has them, unless they were seen."""
import time

from focus import FIVE, MORE
from thoughts import n_thoughts
from treasures import KINDS


class LastWord:
    def __init__(self, focus, exercises, treasures, thoughts, now=time.time):
        self.focus, self.exercises, self.treasures, self.thoughts, self.now = focus, exercises, treasures, thoughts, now
        self.notify = lambda minutes: None  # the system's notification
        self.offer = lambda *words_and_treasure: None  # asks which break they would like, in the cushion's bubble
        self.show = lambda: None  # opens the thoughts that were kept
        self.note = lambda n: None  # n thoughts were kept, and no pet is in sight to say so
        self.hush = lambda: False  # what a pet says on a rough day (rough_day.py) is in the bubble: that goes first
        self.found = None  # the treasure still to be shown
        focus.announce, focus.over = self.time_up, self.over

    def time_up(self, minutes):
        self.found = self.treasures.find("focus") if self.focus.pet else None  # on the shelf at once: a quit loses nothing
        self.notify(minutes)

    def over(self, pet, early):
        found, self.found = None if early else self.found, None
        if self.exercises.pet or self.hush():
            return  # its bubble matters more: the treasure is on the shelf, and pets.py gives the thoughts back later
        words = [f"I brought you {KINDS[found]}."] if found else []
        if self.focus.offers():
            if self.focus.length == FIVE:
                self._say(pet, ["That was 5 minutes.", *words, "Keep going?"],
                          ((f"{MORE} more", lambda: self.focus.go_on(self.now())), ("Break time", lambda: self.offer())), found)
            else:
                self.offer(" ".join([*words, "What next?"]), found)
        elif self.thoughts.fresh:
            self.give_back(pet, ["That still counts."] if early else words, found)
        elif early or words:
            self._say(pet, words or ["That still counts. Rest a little."], show=found)

    def give_back(self, pet=None, words=(), found=None):
        """The thoughts handed over since last time, if any: also when the app starts, if it was quit during a focus."""
        n = self.thoughts.fresh
        if n and not self.hush():
            if not self._say(pet or self.focus.pet, [*words, f"I kept {n_thoughts(n)} for you."],
                             (("Show me", self.show), ("Later", lambda: None)), found):
                self.note(n)
            self.thoughts.given()

    def _say(self, pet, words, choices=(), show=None) -> bool:
        """By this pet, or by another in sight if it isn't."""
        shop = self.focus.shop
        here = shop.on_screen()
        if pet not in here and not (pet and pet == shop.tucked):
            pet = here[0] if here else None
        if pet:
            shop.stage.say(pet, " ".join(words), choices, show=show)
        return bool(pet)
