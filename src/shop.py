"""The pet shop's roster and preferences: which pets are out, the families the user built, size, chase,
pace and less motion.
No Qt here (docs/adr/0001): pets that are out live on a Stage, preferences in a store with
QSettings' value()/setValue()/remove()."""
import json
from dataclasses import dataclass
from typing import Callable, Protocol

from pet_life import ASLEEP, PACES, STILL, PetLife

DEFAULT_SIZE = 0.45  # Small


@dataclass(frozen=True)
class Species:
    """Pets of one kind, grouped on the shelf like a category (the folder they sit in)."""
    name: str
    pets: tuple[str, ...]
    out: tuple[str, ...]


@dataclass(frozen=True)
class Family:
    """A lineup the user built from any pets, each at most once. Letting it out brings exactly these pets out."""
    name: str  # as the user typed it
    pets: tuple[str, ...]


class FamilyError(Exception):
    """What to tell the user, as the message."""


class Stage(Protocol):
    """Where pets that are out live."""
    def let_out(self, pet: str, size: float, chase: bool, pace: str) -> None: ...
    def bring_home(self, pet: str) -> None: ...
    def configure(self, pet: str, size: float, chase: bool, pace: str) -> None: ...
    def perform(self, pet: str, action: str, to: float | None = None) -> None: ...  # a pet_life.Command: "call", "nap", "sit"…
    def life(self, pet: str) -> PetLife: ...               # of a pet that is out: where it is, how big
    def exercise(self, pet: str, kind: str, ended: Callable[[bool], None]) -> None:
        """kind: a pet_life.Command. ended(whole) is called once it is over; see exercises.py."""
    def say(self, pet: str, text: str, choices=(), lasts: float | None = None, show: str | None = None) -> None:
        """In a bubble over the pet, instead of any other bubble: one short line, and up to two (label, callback).
        Ignored, it fades after `lasts` seconds; math.inf: once the mouse has moved, so whoever looked elsewhere has seen
        it. show: a treasure (treasures.py) to draw beside the words. The pet on the cushion speaks from there; nothing is
        said for one that is nowhere to be seen."""
    def tuck(self, pet: str | None) -> None: ...           # off the screen while on the cushion (focus.py); None: nobody
    def rename(self, old: str, new: str) -> None: ...      # a pet that is out keeps its window
    def redraw(self, pet: str) -> None: ...                # its frames changed on disk


def as_bool(v, default):
    return default if v is None else v if isinstance(v, bool) else str(v).lower() in ("true", "1")


def as_float(v, default):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def as_list(v):
    """A comma list; QSettings may hand it back already split."""
    return [str(x) for x in v] if isinstance(v, (list, tuple)) else [x for x in str(v or "").split(",") if x]


def as_families(v, known):
    """The `families` key: JSON [[name, [pet, …]], …]. Unknown pets and broken entries are dropped."""
    try:
        raw = json.loads(v) if v else []
    except (TypeError, ValueError):
        return []
    out = []
    for item in raw if isinstance(raw, list) else []:
        if isinstance(item, list) and len(item) == 2 and isinstance(item[0], str) and isinstance(item[1], list):
            pets = list(dict.fromkeys(p for p in item[1] if p in known))
            if item[0].strip() and not any(n.lower() == item[0].strip().lower() for n, _ in out):
                out.append((item[0].strip(), pets))
    return out


class Shop:
    """The only writer of the store keys `active` (pets out), `families`, `scale`, `chase`, `pace` and `less_motion`.
    Subscribers get one call after each command and must only read."""

    def __init__(self, roster: list[tuple[str, str]], store, stage: Stage, reduced=False):
        self.roster = list(roster)  # (pet, species) in shelf order
        self.store, self.stage = store, stage
        self.pets_out = set()
        self.subscribers = []
        self.redrawn = None  # while subscribers are called after redraw(): the pet whose pictures to load again
        self.size = as_float(store.value("scale"), DEFAULT_SIZE)
        self.chase = as_bool(store.value("chase"), True)
        pace = str(store.value("pace"))
        if pace not in PACES:  # someone new starts calm; whoever used the app before (`active` is always saved) keeps balanced
            pace = "calm" if store.value("active") is None and store.value("pace") is None else "balanced"
            store.setValue("pace", pace)
        self.pace = pace
        # over the user's pace, never saved
        self.asleep = False   # while they focus (focus.py)
        self.hushed = False   # during an exercise (exercises.py): the other pets keep their place
        self.resting = False  # on a rough day (rough_day.py): they lie down and stay quiet
        self.reduced = reduced  # their system asks for less motion (pets.py tells)
        self.follow_motion = as_bool(store.value("less_motion"), True)  # whether to do as it asks
        self.tucked = None  # the pet on the cushion, off the screen meanwhile
        self._families = as_families(store.value("families"), set(self.names()))  # [(name, [pet])]
        for s in self.species():
            store.remove(f"variant/{s.name}")  # each species' lead pet, from before families were built
        first = self.roster[0][0] if self.roster else ""  # first launch: one pet out
        for pet in as_list(store.value("active", first)):
            if pet in self.names():  # unknown pets are dropped
                self._let_out(pet)
        self._save_active()

    # reading
    def names(self):
        return [p for p, _ in self.roster]

    def species(self) -> list[Species]:
        groups = {}
        for pet, sp in self.roster:
            groups.setdefault(sp, []).append(pet)
        return [Species(sp, tuple(ps), tuple(p for p in ps if p in self.pets_out)) for sp, ps in groups.items()]

    def species_of(self, pet):
        return next(sp for p, sp in self.roster if p == pet)

    def families(self) -> list[Family]:
        return [Family(n, tuple(ps)) for n, ps in self._families]

    def family(self, name) -> Family | None:
        return next((f for f in self.families() if f.name == name), None)

    def families_of(self, pet) -> list[str]:
        return [n for n, ps in self._families if pet in ps]

    def family_is_out(self, name) -> bool:
        """Exactly its pets are out, and it has some."""
        f = self.family(name)
        return bool(f and f.pets) and self.pets_out == set(f.pets)

    def is_out(self, pet) -> bool:
        return pet in self.pets_out

    def out(self) -> list[str]:
        return [p for p in self.names() if p in self.pets_out]

    def on_screen(self) -> list[str]:
        """The pets the user can see: those out, but for the one on the cushion."""
        return [p for p in self.out() if p != self.tucked]

    @property
    def less_motion(self) -> bool:
        """Pets keep their place: the system asks for less motion, and the user lets the app follow it."""
        return self.reduced and self.follow_motion

    @property
    def quiet(self) -> bool:
        """Pets are asked not to play for now, by a focus, a rough day or an exercise."""
        return self.asleep or self.resting or self.hushed

    def subscribe(self, fn: Callable[[], None]) -> Callable[[], None]:
        self.subscribers.append(fn)
        return lambda: fn in self.subscribers and self.subscribers.remove(fn)

    # commands: pets
    def toggle(self, pet):
        """Bring a pet home, or let it out."""
        self._bring_home(pet) if self.is_out(pet) else self._let_out(pet)
        self._changed()

    def set_all(self, on):
        """Every pet out, or all home."""
        self.set_pets(self.names(), on)

    def set_pets(self, pets, on):
        for p in pets:
            self._let_out(p) if on else self._bring_home(p)
        self._changed()

    def set_size(self, scale):
        self.size = scale
        self.store.setValue("scale", scale)
        self._configure()

    def set_chase(self, on):
        self.chase = bool(on)
        self.store.setValue("chase", "true" if on else "false")
        self._configure()

    def set_pace(self, pace):
        self.pace = pace
        self.store.setValue("pace", pace)
        self._configure()

    def set_asleep(self, on):
        """Every pet sleeps, whatever the user's pace; False gives it back."""
        if on != self.asleep:
            self.asleep = on
            self._configure()

    def set_hushed(self, on):
        self.hushed = on
        self._configure()

    def set_resting(self, on):
        """Apart from asleep and hushed: a focus or an exercise that ends in the middle doesn't end it."""
        self.resting = on
        self._configure()

    def set_reduced(self, on):
        self.reduced = on
        self._configure()

    def set_follow_motion(self, on):
        self.follow_motion = bool(on)
        self.store.setValue("less_motion", "true" if on else "false")
        self._configure()

    def tuck(self, pet):
        """Onto the cushion, off the screen; None: nobody."""
        self.tucked = pet
        self.stage.tuck(pet)

    def somebody(self):
        """With nobody on the screen, one comes out, already on the ground: in the air it wouldn't answer."""
        if not self.on_screen() and (home := [p for p in self.names() if p != self.tucked]):
            self.hushed = True
            self._let_out(home[0])
            self.hushed = False
            self._configure()

    def interact(self, action):
        """Every pet out does it; with nobody on the screen, one comes out for it."""
        self.somebody()
        for p in self.out():
            self.stage.perform(p, action)
        self._changed()

    def redraw(self, pet):
        """The pet's frames changed on disk: everything showing it loads them again."""
        if self.is_out(pet):
            self.stage.redraw(pet)
        self.redrawn = pet
        self._changed()
        self.redrawn = None

    def add(self, pet, species):
        """A new pet joins the shelf and comes out."""
        self.roster.append((pet, species))
        self._let_out(pet)
        self._changed()

    def rename(self, old, new, species):
        """`species`: the renamed pet's species now (a lone pet's species follows its name).
        Its families keep it under the new name."""
        if new == old:
            return
        self.roster = [(new, species) if p == old else (p, s) for p, s in self.roster]
        if old in self.pets_out:
            self.pets_out.discard(old)
            self.pets_out.add(new)
            self.stage.rename(old, new)
        for _, ps in self._families:
            ps[:] = [new if p == old else p for p in ps]
        self._save_families()
        self._changed()

    def remove(self, pet):
        """The pet leaves the shelf and every family; a family left empty stays, to be filled again."""
        if self.is_out(pet):
            self._bring_home(pet)
        self.roster = [(p, s) for p, s in self.roster if p != pet]
        for _, ps in self._families:
            if pet in ps:
                ps.remove(pet)
        self._save_families()
        self._changed()

    # commands: families
    def let_out_family(self, name):
        """Its pets come out and every other pet goes home; if exactly its pets are out already, all go home."""
        f = self.family(name)
        keep = set() if self.family_is_out(name) else set(f.pets)
        for p in self.out():
            if p not in keep:
                self._bring_home(p)
        for p in f.pets:
            if p in keep:
                self._let_out(p)
        self._changed()

    def create_family(self, text, pets=()) -> str:
        """Raises FamilyError. Returns the family's name."""
        name = self._free_family_name(text)
        self._families.append((name, list(dict.fromkeys(p for p in pets if p in self.names()))))
        self._save_families()
        self._changed()
        return name

    def rename_family(self, old, text) -> str:
        """Raises FamilyError. Returns the family's new name."""
        name = " ".join(text.split())
        if name == old:
            return old
        name = self._free_family_name(text, but=old)
        self._families = [(name if n == old else n, ps) for n, ps in self._families]
        self._save_families()
        self._changed()
        return name

    def delete_family(self, name):
        """Its pets stay in the shop, out or home as they are."""
        self._families = [(n, ps) for n, ps in self._families if n != name]
        self._save_families()
        self._changed()

    def set_member(self, family, pet, on):
        """Put a pet in a family (at the end) or take it out."""
        ps = next(ps for n, ps in self._families if n == family)
        if on and pet not in ps and pet in self.names():
            ps.append(pet)
        elif not on and pet in ps:
            ps.remove(pet)
        self._save_families()
        self._changed()

    # inside
    def _free_family_name(self, text, but=None):
        name = " ".join(str(text).split())
        if not name:
            raise FamilyError("Give your family a name.")
        if any(n.lower() == name.lower() and n != but for n, _ in self._families):
            raise FamilyError(f"There is already a family called {name}.")
        return name

    def _pace(self):
        """What pets go by right now."""
        return ASLEEP if self.asleep or self.resting else STILL if self.hushed or self.less_motion else self.pace

    def _let_out(self, pet):
        if pet not in self.pets_out:
            self.stage.let_out(pet, self.size, self.chase, self._pace())
            self.pets_out.add(pet)

    def _bring_home(self, pet):
        if pet in self.pets_out:
            self.stage.bring_home(pet)
            self.pets_out.discard(pet)

    def _configure(self):
        for p in self.out():
            self.stage.configure(p, self.size, self.chase, self._pace())
        self._changed()

    def _save_active(self):
        self.store.setValue("active", ",".join(self.out()))

    def _save_families(self):
        self.store.setValue("families", json.dumps([[n, ps] for n, ps in self._families]))

    def _changed(self):
        self._save_active()
        for fn in list(self.subscribers):
            fn()
