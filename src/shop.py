"""The pet shop's roster and preferences: which pets are out, each family's lead variant, size and chase.
No Qt here (docs/adr/0001): pets that are out live on a Stage, preferences in a store with
QSettings' value()/setValue()/remove()."""
from dataclasses import dataclass
from typing import Callable, Protocol

DEFAULT_SIZE = 0.45  # Small


@dataclass(frozen=True)
class Family:
    name: str
    variants: tuple[str, ...]
    lead: str
    out: tuple[str, ...]

    @property
    def shown(self) -> str:
        """The variant its spot on the shelf shows."""
        return self.lead if self.lead in self.out or not self.out else self.out[0]


class Stage(Protocol):
    """Where pets that are out live."""
    def let_out(self, pet: str, size: float, chase: bool) -> None: ...
    def bring_home(self, pet: str) -> None: ...
    def configure(self, pet: str, size: float, chase: bool) -> None: ...
    def perform(self, pet: str, action: str) -> None: ...  # "call" | "treat" | "play" | "nap"
    def rename(self, old: str, new: str) -> None: ...      # a pet that is out keeps its window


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


class Shop:
    """The only writer of the store keys `active` (shelf order), `variant/<family>`, `scale` and `chase`.
    Subscribers get one call after each command and must only read."""

    def __init__(self, roster: list[tuple[str, str]], store, stage: Stage):
        self.roster = list(roster)  # (pet, family) in shelf order
        self.store, self.stage = store, stage
        self.leads = {}             # family -> lead variant, when not its first
        self.pets_out = set()
        self.subscribers = []
        self.size = as_float(store.value("scale"), DEFAULT_SIZE)
        self.chase = as_bool(store.value("chase"), True)
        for f in self.families():
            v = store.value(f"variant/{f.name}")
            if v in f.variants:
                self.leads[f.name] = v
        first = self.roster[0][0] if self.roster else ""  # first launch: one pet out
        for pet in as_list(store.value("active", first)):
            if pet in self.names():  # unknown pets are dropped
                self._let_out(pet)
        self._save_active()

    # reading
    def names(self):
        return [p for p, _ in self.roster]

    def families(self) -> list[Family]:
        groups = {}
        for pet, fam in self.roster:
            groups.setdefault(fam, []).append(pet)
        return [Family(fam, tuple(vs), self.leads.get(fam, vs[0]), tuple(v for v in vs if v in self.pets_out))
                for fam, vs in groups.items()]

    def family(self, name) -> Family | None:
        return next((f for f in self.families() if f.name == name), None)

    def family_of(self, pet):
        return next(fam for p, fam in self.roster if p == pet)

    def is_out(self, pet) -> bool:
        return pet in self.pets_out

    def out(self) -> list[str]:
        return [p for p in self.names() if p in self.pets_out]

    def subscribe(self, fn: Callable[[], None]) -> Callable[[], None]:
        self.subscribers.append(fn)
        return lambda: fn in self.subscribers and self.subscribers.remove(fn)

    # commands
    def toggle(self, family, pet=None):
        """No pet: bring every variant home if any is out, else let the lead out.
        A pet: bring it home, or let it out and make it the lead."""
        if pet is None:
            f = self.family(family)
            for v in f.out:
                self._bring_home(v)
            if not f.out:
                self._let_out(f.lead)
        elif self.is_out(pet):
            self._bring_home(pet)
        else:
            self._let_out(pet)
            self._set_lead(family, pet)
        self._changed()

    def set_all(self, on):
        """Everyone out (the lead of each family with none out) or all home."""
        for f in self.families():
            if not on:
                for v in f.out:
                    self._bring_home(v)
            elif not f.out:
                self._let_out(f.lead)
        self._changed()

    def set_family(self, family, on):
        for v in self.family(family).variants:
            self._let_out(v) if on else self._bring_home(v)
        self._changed()

    def set_size(self, scale):
        self.size = scale
        self.store.setValue("scale", scale)
        self._configure()

    def set_chase(self, on):
        self.chase = bool(on)
        self.store.setValue("chase", "true" if on else "false")
        self._configure()

    def interact(self, action):
        for p in self.out():
            self.stage.perform(p, action)
        self._changed()

    def add(self, pet, family):
        """A new pet joins the shelf, comes out and leads its family."""
        self.roster.append((pet, family))
        self._let_out(pet)
        self._set_lead(family, pet)
        self._changed()

    def rename(self, old, new, family):
        """`family`: the renamed pet's family now (a lone pet's family follows its name)."""
        if new == old:
            return
        was = self.family_of(old)
        lead = self.family(was).lead == old
        self.roster = [(new, family) if p == old else (p, f) for p, f in self.roster]
        if old in self.pets_out:
            self.pets_out.discard(old)
            self.pets_out.add(new)
            self.stage.rename(old, new)
        if was != family:  # the spot itself took the new name
            self.leads.pop(was, None)
            self.store.remove(f"variant/{was}")
        if lead:
            self._set_lead(family, new)
        self._changed()

    def remove(self, pet):
        fam = self.family_of(pet)
        if self.is_out(pet):
            self._bring_home(pet)
        self.roster = [(p, f) for p, f in self.roster if p != pet]
        if self.leads.get(fam) == pet:
            del self.leads[fam]
        f = self.family(fam)
        if f:
            self._set_lead(fam, f.lead)  # the first variant takes over
        else:
            self.store.remove(f"variant/{fam}")
        self._changed()

    # inside
    def _let_out(self, pet):
        if pet not in self.pets_out:
            self.stage.let_out(pet, self.size, self.chase)
            self.pets_out.add(pet)

    def _bring_home(self, pet):
        if pet in self.pets_out:
            self.stage.bring_home(pet)
            self.pets_out.discard(pet)

    def _set_lead(self, family, pet):
        self.leads[family] = pet
        self.store.setValue(f"variant/{family}", pet)

    def _configure(self):
        for p in self.out():
            self.stage.configure(p, self.size, self.chase)
        self._changed()

    def _save_active(self):
        self.store.setValue("active", ",".join(self.out()))

    def _changed(self):
        self._save_active()
        for fn in list(self.subscribers):
            fn()
