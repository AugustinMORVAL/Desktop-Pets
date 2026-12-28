"""A pet as one file, to give to someone without the marketplace. Qt-free (docs/adr/0001).

A .deskpet file is a zip of two entries: sheet.webp, and pet.json with
{"format": 1, "name", "species", "by": the maker's name, "creator": the hash others know them by, "config": how to draw it,
"bio": what its card says (pet_bio.py), if anything}.
The maker's key is never in it. Only your own pets can be saved, by the marketplace's rules (Market.check_yours).
A file comes from someone else: what it says is checked like a download. A pet that came as a file has "from" in its
pet.json like one from the marketplace, with no listing: {"id": "", ...}.
"""
import io
import json
import os
import re
import zipfile
from dataclasses import replace
from pathlib import Path

import pet_bio
from catalogue import clean_name
from market import MAX_SHEET, MarketError, pack, unpack

SUFFIX = ".deskpet"
FORMAT = 1
MAX_ABOUT = 20_000  # bytes of pet.json
MAX_ASK = 100_000  # bytes a second copy of the app may say to the running one; the longest path is under that
DAMAGED = "That pet file is damaged."


def is_pet_file(path):
    return Path(path).suffix.lower() == SUFFIX


def in_args(args):
    """The pet file the app was started with (a double-click on Windows and Linux), as a full path, or ""."""
    return next((os.path.abspath(a) for a in args if is_pet_file(a)), "")


def ask(path=""):
    """What a second copy of the app says to the running one: open this pet file, or only show your window."""
    return b"open " + os.fsencode(path) if path else b"show"


def asked(said):
    """The pet file ask() named, or "" for anything else: then only the window is shown."""
    if len(said) > MAX_ASK or not said.startswith(b"open "):
        return ""
    try:
        path = os.fsdecode(said[5:])
    except UnicodeDecodeError:
        return ""
    return path if os.path.isabs(path) and is_pet_file(path) else ""


def save(market, folder, name, species, path):
    """Writes one of your pets to `path`. Raises MarketError."""
    market.check_yours(folder, name)
    sheet, _, config = pack(folder)
    market.key()
    about = {"format": FORMAT, "name": name, "species": species, "by": market.name, "creator": market.creator_id,
             "config": config}
    if bio := pet_bio.read(Path(folder)):
        about["bio"] = bio
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:  # stored as it is: WebP doesn't get smaller
        z.writestr("pet.json", json.dumps(about))
        z.writestr("sheet.webp", sheet)
    try:
        Path(path).write_bytes(out.getvalue())
    except OSError as e:
        raise MarketError("Couldn't save the file there.") from e


def _entry(z, name, limit):
    """An entry's bytes, never reading more than `limit` whatever size the zip claims."""
    with z.open(name) as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise MarketError(DAMAGED)
    return data


def load(path, catalogue, mine=""):
    """The pet in a file as a new arrival, with its name and species. `mine`: your creator id; your own pet comes back
    as yours. Raises MarketError or BadSheet, leaving nothing behind."""
    try:
        with zipfile.ZipFile(path) as z:
            about = json.loads(_entry(z, "pet.json", MAX_ABOUT))
            sheet = _entry(z, "sheet.webp", MAX_SHEET)
    except MarketError:
        raise
    except Exception as e:  # not a zip, an entry missing, encrypted or cut short, not JSON…
        raise MarketError(DAMAGED) from e
    if not isinstance(about, dict) or type(about.get("format")) is not int:
        raise MarketError(DAMAGED)
    if about["format"] > FORMAT:
        raise MarketError("That pet file was made by a newer Desktop Pets. Update the app to open it.")
    texts = [about.get(k) for k in ("name", "species", "by", "creator")]
    if not all(isinstance(t, str) for t in texts) or not isinstance(about.get("config"), dict):
        raise MarketError(DAMAGED)
    name, species, by, creator = texts
    by = pet_bio.one_line(by, 30)
    if not by or not re.fullmatch(r"[0-9a-f]{32}", creator):
        raise MarketError(DAMAGED)
    name, species = clean_name(name), clean_name(species)
    came = None if creator == mine else {"id": "", "creator": creator, "by": by}
    draft = unpack(sheet, name, about["config"], came, catalogue)
    if bio := pet_bio.clean(about.get("bio")):
        pet_bio.write(draft.folder, bio)
    return replace(draft, species="" if species == name else species)
