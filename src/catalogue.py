"""The pets folder on disk: every pet's sprite sheet, frames and species. No Qt here (docs/adr/0001).

    <root>/<species>/<name>/   sheet.*, optional pet.json (flip, frame edits) and frames/ cut from the sheet

A pet's species is the folder it sits in; a pet with no species of its own lives in <root>/<name>/<name>/.
(Families are lineups the user builds in the shop, not folders.) Pet names are unique across species: the shop knows a pet by its name alone."""
import json
import re
import shutil
import sys
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import extract_frames

SEEDED = ".seeded"  # in the pets root: names already copied from the bundle, one per line


def seed(bundle: Path, target: Path) -> None:
    """Copy each pet bundled with the app into target once: a pet the user removed never comes back,
    a pet new to the bundle still shows up, and a pet the user already has is left alone."""
    target.mkdir(parents=True, exist_ok=True)
    migrate_flat(target)
    marker = target / SEEDED
    done = set(marker.read_text().split()) if marker.exists() else set()
    new = [p for p in extract_frames.pet_folders(bundle) if p.name not in done]
    have = {p.name for p in extract_frames.pet_folders(target)}
    for p in new:
        if p.name not in have:
            shutil.copytree(p, target / p.parent.name / p.name)
    if new:
        marker.write_text("".join(f"{n}\n" for n in sorted(done | {p.name for p in new})))


def migrate_flat(root: Path) -> None:
    """Pets from before species folders sat in <root>/<name>/, their species in pet.json under its old key "family":
    move each one to <root>/<species>/<name>/ and drop that key from its pet.json."""
    flat = [d for d in extract_frames.subdirs(root) if extract_frames.sheet_of(d)]
    if not flat:
        return
    staging = Path(tempfile.mkdtemp(dir=root, prefix=".moving-"))  # all out first: a species may share a pet's name
    for d in flat:
        d.rename(staging / d.name)
    for d in sorted(staging.iterdir()):
        f = d / "pet.json"
        conf = json.loads(f.read_text()) if f.exists() else {}
        species = conf.pop("family", None) or d.name
        if conf:
            f.write_text(json.dumps(conf))
        elif f.exists():
            f.unlink()
        (root / species).mkdir(exist_ok=True)
        d.rename(root / species / d.name)
    staging.rmdir()


ANIMS = extract_frames.ROWS
FRAMES = extract_frames.COLS
INCOMING = ".incoming"  # in the pets root: new arrivals being unpacked


class CatalogueError(Exception):
    pass


class NameMissing(CatalogueError):
    pass


class NameTaken(CatalogueError):
    def __init__(self, name):
        super().__init__(name)
        self.name = name


class BadSheet(CatalogueError):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class TrashFailed(CatalogueError):
    def __init__(self, name):
        super().__init__(name)
        self.name = name


@dataclass(frozen=True)
class PetEntry:
    name: str
    species: str  # the folder it sits in


@dataclass(frozen=True)
class Draft:
    """A new arrival: its sheet copied and cut, waiting for a name."""
    folder: Path
    suggested_name: str


def title_of(name):
    """A pet's or species' name as the user reads it: golden_retriever -> Golden Retriever."""
    return name.replace("_", " ").title()


def say(e):
    """What the shop tells the user about a catalogue error."""
    if isinstance(e, NameTaken):
        return f"There is already a pet called {title_of(e.name)}."
    if isinstance(e, TrashFailed):
        return f"Couldn't move {title_of(e.name)} to the Trash."
    return "Give your pet a name." if isinstance(e, NameMissing) else str(e)


def clean_name(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()  # Pokémon -> Pokemon
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


class Catalogue:
    """Every pet in a pets root (see the module docstring).
    Only unpack() may run off the GUI thread; it writes only inside its own draft folder."""

    def __init__(self, root: Path, trash: Callable[[Path], bool]):
        self.root, self.trash = root, trash
        self._where = {}  # name -> folder, refreshed when a name is missing or moved
        shutil.rmtree(root / INCOMING, ignore_errors=True)  # arrivals left by a crash
        if root.is_dir():
            migrate_flat(root)

    def pets(self) -> list[PetEntry]:
        """Sorted; cuts missing or stale frames; skips (and logs) a sheet that can't be cut."""
        out = []
        for d in self._folders():
            try:
                extract_frames.ensure(d)
            except Exception as e:  # a sheet that can't be cut shouldn't stop the others
                print(f"skipping {d.name}: {e}", file=sys.stderr)
                continue
            out.append(PetEntry(d.name, d.parent.name))
        return sorted(out, key=lambda e: e.name)

    def frame(self, pet: "str | Draft", anim, i) -> Path:
        folder = pet.folder if isinstance(pet, Draft) else self._folder(pet)
        return folder / "frames" / extract_frames.frame_name(anim, i)

    def sheet(self, name) -> Path | None:
        """The sprite sheet a pet is cut from."""
        return extract_frames.sheet_of(self._folder(name))

    def frame_order(self, name, anim) -> list[tuple[int, bool]]:
        """The frame of the sheet each place of an animation shows, and whether it is mirrored."""
        return extract_frames.orders_of(self._folder(name)).get(anim, list(extract_frames.SHEET_ORDER))

    def set_frame_order(self, name, anim, order) -> None:
        """Rearrange an animation's frames. Raises BadSheet, as every edit here does."""
        self._edit(name, extract_frames.set_order, anim, order)

    def source_row(self, name, anim) -> str:
        """The sheet row an animation is drawn from: its own, unless swapped."""
        return extract_frames.rows_of(self._folder(name)).get(anim, anim)

    def swap_anims(self, name, a, b) -> None:
        self._edit(name, extract_frames.swap, a, b)

    def reset_anim(self, name, anim) -> None:
        self._edit(name, extract_frames.reset, anim)

    def cut_lines(self, name) -> tuple[list[int], list[list[int]]]:
        """Where the sheet is cut, in its pixels: 9 row edges, and 7 column edges for each row."""
        return extract_frames.cut_lines(self._folder(name))

    def cuts_edited(self, name) -> bool:
        return "cuts" in extract_frames.config(self._folder(name))

    def set_cuts(self, name, cuts) -> None:
        """Move the cut lines to (row edges, column edges); None finds them again."""
        value = cuts and {"rows": cuts[0], "cols": cuts[1]}
        self._edit(name, extract_frames.save_config, "cuts", value)

    def _edit(self, name, change, *args) -> None:
        """Change a pet's pet.json and cut its frames again; the sheet stays as it is."""
        folder = self._folder(name)
        try:
            change(folder, *args)
            extract_frames.extract(folder)
        except Exception as e:
            raise BadSheet(str(e)) from e

    def unpack(self, sheet: Path) -> Draft:
        """Copy a sheet into root/.incoming/<id>/ and cut it. Raises BadSheet, leaving nothing behind."""
        sheet = Path(sheet)
        (self.root / INCOMING).mkdir(parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(dir=self.root / INCOMING))
        try:
            shutil.copy(sheet, folder / ("sheet" + sheet.suffix.lower()))
            extract_frames.extract(folder)
        except Exception as e:
            shutil.rmtree(folder, ignore_errors=True)
            raise BadSheet(str(e)) from e
        name = clean_name(sheet.stem) or "pet"
        taken = self._names()
        while name in taken:
            name += "_2"
        return Draft(folder, name)

    def adopt(self, draft: Draft, text, species=None) -> PetEntry:
        """Name a new arrival and put it in the catalogue. Raises NameMissing or NameTaken (the draft stays)."""
        name = self._free_name(text)
        species = species or name
        (self.root / species).mkdir(exist_ok=True)
        draft.folder.rename(self.root / species / name)
        return PetEntry(name, species)

    def discard(self, draft: Draft) -> None:
        shutil.rmtree(draft.folder, ignore_errors=True)

    def rename(self, name, text) -> PetEntry:
        """Raises NameMissing or NameTaken. A pet stays in its species, except a lone pet named
        like its species (a species of its own): the species takes the new name too."""
        old = self._folder(name)
        if clean_name(text) == name:
            return PetEntry(name, old.parent.name)
        new = self._free_name(text)
        species = old.parent.name
        if species == name and extract_frames.subdirs(old.parent) == [old]:
            species = new
        (self.root / species).mkdir(exist_ok=True)
        old.rename(self.root / species / new)
        self._drop_if_empty(old.parent)
        return PetEntry(new, species)

    def remove(self, name) -> None:
        """Send a pet's folder to the Trash. Raises TrashFailed; the pet then stays listed."""
        folder = self._folder(name)
        if not self.trash(folder):
            raise TrashFailed(name)
        self._drop_if_empty(folder.parent)

    # inside
    def _folders(self):
        return extract_frames.pet_folders(self.root)

    def _names(self):
        return {d.name for d in self._folders()}

    def _folder(self, name) -> Path:
        d = self._where.get(name)
        if d is None or not d.is_dir():
            self._where = {d.name: d for d in self._folders()}
            d = self._where.get(name)
        if d is None:
            raise KeyError(name)
        return d

    def _free_name(self, text):
        name = clean_name(text)
        if not name:
            raise NameMissing()
        if name in self._names():
            raise NameTaken(name)
        return name

    @staticmethod
    def _drop_if_empty(species_folder):
        try:
            species_folder.rmdir()
        except OSError:
            pass  # still has pets (or the user's own files)
