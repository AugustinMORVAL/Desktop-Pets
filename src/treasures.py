"""Little treasures: what a pet brings back after a finished focus or an exercise, and where they are kept.
They are never lost, and nothing about them asks for more: no days, no rarity, no "x of y".
No Qt here (docs/adr/0001): pixel_art.py draws them."""
import json
import random
import time

KINDS = {  # how each is spoken of
    "leaf": "a leaf", "shell": "a shell", "button": "a button", "acorn": "an acorn", "feather": "a feather",
    "pebble": "a pebble", "flower": "a flower", "star": "a little star", "marble": "a marble", "key": "an old key",
    "mushroom": "a mushroom", "cherries": "some cherries"}
REST = 60 * 60  # s between two that a moment of rest brings: a minute of breathing is for itself, not for collecting


class Treasures:
    """The only writer of the store keys `treasures` (JSON {kind: how many}) and `treasures_rest`."""

    def __init__(self, shop, store, rng=random, clock=time.time):
        self.shop, self.store, self.rng, self.clock = shop, store, rng, clock
        try:
            raw = json.loads(store.value("treasures") or "{}")
        except (TypeError, ValueError):
            raw = {}
        # a kind this version doesn't know is kept as well: a newer one may have brought it
        self.found = {k: n for k, n in raw.items() if isinstance(n, int) and n > 0} if isinstance(raw, dict) else {}
        self.subscribers = []

    def subscribe(self, fn):
        self.subscribers.append(fn)

    def count(self, kind) -> int:
        return self.found.get(kind, 0)

    def bring(self, pet, why, word="", lasts=None):
        """The one call for anything that did the user good: in one bubble, the pet says `word` and shows a treasure, if
        it has one. why: see find(); lasts: see Stage.say. Returns the treasure, or None."""
        kind = self.find(why)
        text = " ".join(t for t in (word, kind and f"I brought you {KINDS[kind]}.") if t)
        if text:
            self.shop.stage.say(pet, text, lasts=lasts, show=kind)
        return kind

    def find(self, why):
        """One more on the shelf, one of those there are fewest of. why: "focus" always finds one; anything else is a
        moment of rest (an exercise), and those share one an hour. None if it is too soon."""
        if why != "focus":
            now = self.clock()
            try:
                if 0 <= now - float(self.store.value("treasures_rest")) < REST:
                    return None
            except (TypeError, ValueError):
                pass  # the first one
            self.store.setValue("treasures_rest", now)
        least = min(map(self.count, KINDS))
        kind = self.rng.choice([k for k in KINDS if self.count(k) == least])
        self.found[kind] = self.count(kind) + 1
        self.store.setValue("treasures", json.dumps(self.found))
        for fn in list(self.subscribers):
            fn()
        return kind
