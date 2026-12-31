"""Hold this thought: ideas that come up during a focus, handed to the pet and given back afterwards.
No Qt here (docs/adr/0001). They stay in the app's settings on this computer: never sent, never logged."""
import json

LONGEST = 200  # letters in one
MOST = 50      # as many as a pet can hold


def n_thoughts(n):
    return "your thought" if n == 1 else f"your {n} thoughts"


class Thoughts:
    """The only writer of the store key `thoughts` (JSON {"kept": [text, …], "fresh": n}), written at each change so that
    a crash loses nothing. `kept`: oldest first, each text once. `fresh`: how many the user wasn't told about yet."""

    def __init__(self, store):
        self.store, self.subscribers = store, []
        try:
            raw = json.loads(store.value("thoughts") or "{}")
        except (TypeError, ValueError):
            raw = {}
        raw = raw if isinstance(raw, dict) else {}
        kept, fresh = raw.get("kept"), raw.get("fresh")
        self.kept = [t for t in kept if isinstance(t, str) and t] if isinstance(kept, list) else []
        self.fresh = min(max(fresh, 0), len(self.kept)) if isinstance(fresh, int) else 0
        self.ticked = None  # what was kept before the last tick, to undo it

    def subscribe(self, fn):
        self.subscribers.append(fn)

    def full(self) -> bool:
        return len(self.kept) >= MOST

    def keep(self, text) -> bool:
        """False if it can't be held: nothing but spaces, too long, or too many already."""
        text = " ".join(text.split())
        if text in self.kept:
            return True
        if not text or len(text) > LONGEST or self.full():
            return False
        self.kept.append(text)
        self.fresh += 1
        self.ticked = None  # undoing would lose this one
        self._changed()
        return True

    def given(self):
        """The user was told about them."""
        if self.fresh:
            self.fresh = 0
            self._changed()

    def tick(self, text=None):
        """Done with this one; without a text, with all of them."""
        left = [t for t in self.kept if text is not None and t != text]
        if left != self.kept:
            self.kept, self.ticked = left, self.kept
            self.fresh = min(self.fresh, len(left))
            self._changed()

    def undo(self):
        """Bring back what was ticked last."""
        if self.ticked:
            self.kept, self.ticked = self.ticked, None
            self._changed()

    def forget(self):
        """Too late to undo."""
        self.ticked = None
        self._changed()

    def _changed(self):
        self.store.setValue("thoughts", json.dumps({"kept": self.kept, "fresh": self.fresh}))
        self.store.sync()  # to the disk now, not in a while
        for fn in list(self.subscribers):
            fn()
