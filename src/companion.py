"""The work day beside your pets: focus and breaks, quiet time, breathing, and what they say about your AI tools.
No Qt here (docs/adr/0001): time comes in through tick(now), pets are reached through the Shop and its Stage."""
from dataclasses import dataclass

from ai_tools import DONE, FAILED, NEEDS, TOOL, WORKING, name_of
from shop import as_bool

# What the user can set: key -> (default, the choices offered). Minutes, but for `finished` (s of work; -1: never).
CHOICES = {
    "focus": (25, (15, 20, 25, 30, 45, 50, 60, 90)),
    "break": (5, (3, 5, 10, 15, 20)),
    "breathe": (1, (1, 2, 3, 5)),
    "quiet": (60, (30, 60, 120, 240)),
    "finished": (30, (0, 30, 120, -1)),
    "during_focus": ("needs", ("needs", "all", "none")),
}
SWITCHES = {"less_motion": True, "wait_tip": False}  # follow the system's reduced motion; "breathe while it works?"

SHORT, LONG = 12, 30  # s a message stays up
LINES = 3  # said at once
WAIT = 120  # s an AI tool has been working before a pet suggests breathing meanwhile
URGENT = (NEEDS, FAILED)


def minutes_left(until, now):
    return max(1, -int(-(until - now) // 60))


@dataclass
class Note:
    """A line a pet has to say. All of its lines show in one bubble, the most pressing first."""
    text: str
    tone: str = "plain"         # plain | needs | failed | done: its colour
    tool: str = ""              # the AI tool it is about: that tool's pet says it
    lasts: float | None = None  # s once shown; None: until things change or it is clicked
    action: str = ""            # what clicking it does, besides taking it away: "breathe"
    until: float | None = None


class Companion:
    """The only writer of the store keys under `day/` and `ai/`. Call tick(now) about once a second."""

    def __init__(self, shop, store, sessions, now):
        self.shop, self.store, self.sessions, self.now = shop, store, sessions, now
        self.settings = {}
        for key, (default, options) in CHOICES.items():
            raw = store.value(f"day/{key}")  # some stores only give strings back
            self.settings[key] = next((o for o in options if str(o) == str(raw)), default)
        for key, default in SWITCHES.items():
            self.settings[key] = as_bool(store.value(f"day/{key}"), default)
        self.reduced_motion = False  # what the system asks for
        self.phase, self.phase_until = None, 0.0  # None | "focus" | "break"
        self.quiet_until = 0.0
        self.breathing = None  # the pet breathing with the user
        self.notes = {}        # session id, or a word of ours -> Note
        self.held = {}         # session id -> Session: what there was to tell while not to be disturbed
        self.tipped = set()    # sessions the wait tip was given for
        self.showing = {}      # pet -> (text, tone) of the bubble it has
        self.subscribers = []
        shop.subscribe(self._shop_changed)
        self._apply()

    # reading
    def subscribe(self, fn):
        self.subscribers.append(fn)

    def quiet(self) -> bool:
        return self.now < self.quiet_until

    def status(self) -> str:
        """One line about now."""
        if self.quiet():
            return f"Quiet time, {minutes_left(self.quiet_until, self.now)} min left. Your pets are asleep."
        if self.phase == "focus":
            return f"Focusing, {minutes_left(self.phase_until, self.now)} min left. Your pets nap beside you."
        if self.phase == "break":
            return f"On a break, {minutes_left(self.phase_until, self.now)} min left. Look away from the screen for a bit."
        return "Your pets nap while you work, then stretch when it's time for a break."

    def pet_for(self, tool="") -> str | None:
        """The pet that speaks for a tool: the one the user chose if it is out, else the first one out."""
        out = self.shop.out()
        chosen = self.store.value(f"ai/pet/{tool}") if tool else None
        return chosen if chosen in out else next(iter(out), None)

    def chosen_pet(self, tool) -> str:
        return str(self.store.value(f"ai/pet/{tool}") or "")

    # commands
    def set(self, key, value):
        self.settings[key] = value
        self.store.setValue(f"day/{key}", ("true" if value else "false") if key in SWITCHES else value)
        self._apply()

    def set_reduced_motion(self, on):
        self.reduced_motion = bool(on)
        self._apply()

    def choose_pet(self, tool, pet):
        """`pet` speaks for `tool`; "" for whoever is out."""
        self.store.setValue(f"ai/pet/{tool}", pet)
        self._apply()

    def start_focus(self):
        self.quiet_until = 0.0
        self._phase("focus")

    def stop_focus(self):
        self._phase(None)

    def skip(self):
        """On to the break, or back to work."""
        self._phase("break" if self.phase == "focus" else "focus")

    def start_quiet(self):
        self.phase = None
        self.held.update((s.id, s) for s in self.sessions.all() if s.id in self.notes and s.state in URGENT)
        self.notes.clear()  # told again once it ends, if it still holds
        self.quiet_until = self.now + self.settings["quiet"] * 60
        self._apply()

    def end_quiet(self):
        self.quiet_until = 0.0
        self._apply()

    def breathe(self, pet=None):
        """The given pet, or one that is out, breathes with the user."""
        pet = pet or self.pet_for()
        if pet is None:
            return
        self.breathing = pet
        self.shop.stage.perform(pet, "breathe", seconds=self.settings["breathe"] * 60)
        self._apply()

    def clicked(self, pet):
        """The bubble over a pet was clicked: it goes away, and does what it offered."""
        read = self._notes_by_pet().get(pet, [])
        self.notes = {k: n for k, n in self.notes.items() if not any(n is r for r in read)}
        if any(n.action == "breathe" for n in read):
            self.breathe(pet)
        else:
            self._apply()

    # time
    def tick(self, now):
        self.now = now
        if self.phase and now >= self.phase_until:
            self._phase("break" if self.phase == "focus" else "focus")
        if self.breathing and not self.shop.stage.breathing(self.breathing):  # done, or clicked away
            self.breathing = None
        for before, after in self.sessions.update(now):
            self._heard(before, after)
        if self.held and not self._holding():
            self._tell_held()
        if self.settings["wait_tip"]:
            self._wait_tip()
        self.notes = {k: n for k, n in self.notes.items() if n.until is None or now < n.until}
        self._apply()

    # inside: focus
    def _phase(self, phase):
        was, self.phase = self.phase, phase
        self.notes.pop("phase", None)
        if phase:
            self.phase_until = self.now + self.settings[phase] * 60
        if phase == "break":
            n = self.settings["break"]
            self.notes["phase"] = Note(f"Time for a break: {n} minutes. Breathe with me?", lasts=LONG, action="breathe")
        elif phase == "focus" and was == "break":
            self.notes["phase"] = Note("Break's over. I'll nap while you work.", lasts=SHORT)
        self._apply()  # on a break pets wake up, and stretch

    # inside: AI tools
    def _holding(self, state=None):
        """Whether to keep something to tell for later."""
        if self.quiet() or self.breathing:
            return True
        during = self.settings["during_focus"]
        return self.phase == "focus" and during != "all" and not (during == "needs" and state in URGENT)

    def _heard(self, before, after):
        key = (after or before).id
        self.notes.pop(key, None)  # whatever it said is no longer so
        if after is None and key in self.held and self.held[key].state == DONE:
            return  # forgotten for its age, or closed: still done, and still to be told
        self.held.pop(key, None)
        if after is None or after.state == WORKING:
            self.tipped.discard(key)
            return
        if after.state == DONE:
            least = self.settings["finished"]
            worked = after.since - before.since if before and before.state in (WORKING, NEEDS) else 0
            if least < 0 or worked < least:
                return
        if self._holding(after.state):
            self.held[key] = after
        else:
            self._tell(after)

    def _tell(self, s):
        what = {NEEDS: "needs you", FAILED: "hit a problem", DONE: "is done"}[s.state]
        self.notes[s.id] = Note(f"{name_of(s.tool)} {what}" + (f" ({s.folder})" if s.folder else ""), s.state, s.tool,
                                None if s.state in URGENT else SHORT)
        pet = self.pet_for(s.tool)
        if pet and not self.breathing:
            self.shop.stage.perform(pet, "treat" if s.state == DONE else "notice")

    def _tell_held(self):
        held, self.held = list(self.held.values()), {}
        done = [s for s in held if s.state == DONE]
        for s in held if len(done) == 1 else (s for s in held if s.state != DONE):
            self._tell(s)
        if len(done) > 1:
            self.notes["done"] = Note(f"{len(done)} AI tools are done", DONE, done[0].tool, LONG)

    def _wait_tip(self):
        if self._holding() or self.phase or any(s.state == NEEDS for s in self.sessions.all()):
            return
        for s in self.sessions.all():
            if s.state == WORKING and s.id not in self.tipped and self.now - s.since >= WAIT:
                self.tipped.add(s.id)
                self.notes[s.id] = Note(f"{name_of(s.tool)} is still on it. Breathe with me?", tool=s.tool,
                                        lasts=LONG, action="breathe")

    # inside: showing it all
    def _notes_by_pet(self) -> dict:
        """What each pet has to say, the most pressing first."""
        rank = (NEEDS, FAILED, "plain", DONE)
        by_pet = {}
        for note in sorted(self.notes.values(), key=lambda n: rank.index(n.tone)):
            pet = self.pet_for(note.tool)
            if pet:
                by_pet.setdefault(pet, []).append(note)
        return by_pet

    def _apply(self):
        """Bring pets, bubbles and listeners up to date with all of the above."""
        still = self.reduced_motion and self.settings["less_motion"]
        self.shop.set_rest("asleep" if self.quiet() or self.phase == "focus" else "still" if still else None)
        bubbles = {}
        if not self.quiet() and not self.breathing:
            for pet, notes in self._notes_by_pet().items():
                shown, more = notes[:LINES], len(notes) - LINES
                for note in shown:
                    if note.until is None and note.lasts is not None:
                        note.until = self.now + note.lasts
                tones = [n.tone for n in shown if n.tone != "plain"]
                bubbles[pet] = ("\n".join([n.text for n in shown] + [f"+{more} more"] * (more > 0)), (tones + ["plain"])[0])
        out = self.shop.out()
        for pet in {**self.showing, **bubbles}:
            if pet in out and bubbles.get(pet) != self.showing.get(pet):
                self.shop.stage.say(pet, *bubbles.get(pet, ("", "plain")))
        self.showing = bubbles
        for fn in self.subscribers:
            fn()

    def _shop_changed(self):
        if self.shop.renamed:
            old, new = self.shop.renamed
            for tool in TOOL:
                if self.chosen_pet(tool) == old:
                    self.store.setValue(f"ai/pet/{tool}", new)
            if old in self.showing:
                self.showing[new] = self.showing.pop(old)
            if self.breathing == old:
                self.breathing = new
        out = self.shop.out()
        self.showing = {p: s for p, s in self.showing.items() if p in out}  # one that went home took its bubble along
        if self.breathing not in out:
            self.breathing = None
