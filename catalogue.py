"""The pets folder on disk: every pet's sprite sheet, frames and family. No Qt here (docs/adr/0001)."""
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
    marker = target / SEEDED
    done = set(marker.read_text().split()) if marker.exists() else set()
    new = [p for p in sorted(bundle.iterdir()) if p.is_dir() and not p.name.startswith(".")
           and p.name not in done] if bundle.is_dir() else []
    for p in new:
        if not (target / p.name).exists():
            shutil.copytree(p, target / p.name)
    if new:
        marker.write_text("".join(f"{n}\n" for n in sorted(done | {p.name for p in new})))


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
    family: str  # its own name when pet.json gives none


@dataclass(frozen=True)
class Draft:
    """A new arrival: its sheet copied and cut, waiting for a name."""
    folder: Path
    suggested_name: str


def clean_name(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()  # Pokémon -> Pokemon
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


class Catalogue:
    """Every pet in a pets root: pets/<name>/ with sheet.*, optional pet.json and cut frames/.
    Only unpack() may run off the GUI thread; it writes only inside its own draft folder."""

    def __init__(self, root: Path, trash: Callable[[Path], bool]):
        self.root, self.trash = root, trash
        shutil.rmtree(root / INCOMING, ignore_errors=True)  # arrivals left by a crash

    def pets(self) -> list[PetEntry]:
        """Sorted; cuts missing or stale frames; skips (and logs) a sheet that can't be cut."""
        out = []
        for d in self._folders():
            try:
                extract_frames.ensure(d)
            except Exception as e:  # a sheet that can't be cut shouldn't stop the others
                print(f"skipping {d.name}: {e}", file=sys.stderr)
                continue
            out.append(PetEntry(d.name, self._family(d)))
        return out

    def frame(self, pet: "str | Draft", anim, i) -> Path:
        folder = pet.folder if isinstance(pet, Draft) else self.root / pet
        return folder / "frames" / extract_frames.frame_name(anim, i)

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
        while (self.root / name).exists():
            name += "_2"
        return Draft(folder, name)

    def adopt(self, draft: Draft, text, family=None) -> PetEntry:
        """Name a new arrival and put it in the catalogue. Raises NameMissing or NameTaken (the draft stays)."""
        name = self._free_name(text)
        if family:
            self._write_conf(draft.folder, family=family)
        draft.folder.rename(self.root / name)
        return PetEntry(name, family or name)

    def discard(self, draft: Draft) -> None:
        shutil.rmtree(draft.folder, ignore_errors=True)

    def rename(self, name, text) -> PetEntry:
        """Raises NameMissing or NameTaken. A pet that gives its name to a family with other variants
        keeps the family together: its pet.json pins family=<old name>."""
        if clean_name(text) == name:
            return PetEntry(name, self._family(self.root / name))
        new = self._free_name(text)
        founder = self._family(self.root / name) == name and any(
            d.name != name and self._family(d) == name for d in self._folders())
        (self.root / name).rename(self.root / new)
        if founder:
            self._write_conf(self.root / new, family=name)
        return PetEntry(new, self._family(self.root / new))

    def remove(self, name) -> None:
        """Send a pet's folder to the Trash. Raises TrashFailed; the pet then stays listed."""
        if not self.trash(self.root / name):
            raise TrashFailed(name)

    # inside
    def _folders(self):
        return [d for d in sorted(self.root.iterdir() if self.root.is_dir() else [])
                if d.is_dir() and not d.name.startswith(".") and extract_frames.sheet_of(d)]

    def _free_name(self, text):
        name = clean_name(text)
        if not name:
            raise NameMissing()
        if (self.root / name).exists():
            raise NameTaken(name)
        return name

    @staticmethod
    def _conf(folder):
        f = folder / "pet.json"
        return json.loads(f.read_text()) if f.exists() else {}

    def _family(self, folder):
        return self._conf(folder).get("family") or folder.name

    def _write_conf(self, folder, **values):
        (folder / "pet.json").write_text(json.dumps({**self._conf(folder), **values}))
