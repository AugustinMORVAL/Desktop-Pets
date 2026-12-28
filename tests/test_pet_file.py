import json
import os
import zipfile

import pytest
from PIL import Image

import extract_frames
import market
import pet_bio
import pet_file
from catalogue import Catalogue
from market import Market, MarketError


class Prefs(dict):
    def value(self, key, default=None):
        return self.get(key, default)

    def setValue(self, key, value):
        self[key] = value


def maker(name="Zoé", **kw):
    return Market(Prefs({"market/name": name}), url="https://market.test", **kw)


@pytest.fixture
def stock(tmp_path):
    (tmp_path / "pets").mkdir()
    return Catalogue(tmp_path / "pets", lambda p: False)


@pytest.fixture
def saved(tmp_path, sheet):
    """Zoé's ziggy, edited, saved as a file: (its folder, the file, Zoé's market)."""
    folder = tmp_path / "zoe" / "lemur" / "ziggy"
    sheet(folder / "sheet.png")
    (folder / "pet.json").write_text(json.dumps({"flip": ["idle"], "note": "private", "bio": {"text": "Steals socks"}}))
    zoe, path = maker(), tmp_path / "ziggy.deskpet"
    pet_file.save(zoe, folder, "ziggy", "lemur", path)
    return folder, path, zoe


def rewrite(path, about=None, **entries):
    """The same file with pet.json fields or whole entries changed; an entry of None is left out."""
    with zipfile.ZipFile(path) as z:
        files = {n: z.read(n) for n in z.namelist()}
    files["pet.json"] = json.dumps({**json.loads(files["pet.json"]), **(about or {})}).encode()
    files.update({n.replace("_", "."): data for n, data in entries.items()})
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n, data in files.items():
            if data is not None:
                z.writestr(n, data)


def test_a_file_brings_the_pet_its_edits_and_its_maker(saved, stock):
    folder, path, zoe = saved
    draft = pet_file.load(path, stock)
    assert (draft.suggested_name, draft.species) == ("ziggy", "lemur")
    entry = stock.adopt(draft, "Ziggy", draft.species)
    mine = stock.folder_of(entry.name)
    assert market.origin(mine) == {"id": "", "creator": zoe.creator_id, "by": "Zoé"}
    assert pet_bio.read(mine) == {"text": "Steals socks"}
    assert extract_frames.config(mine).keys() == {"flip", "from", "bio"} and extract_frames.up_to_date(mine)
    extract_frames.extract(folder)
    look = lambda f: Image.open(f / "frames" / "idle_0.png").convert("RGBA").tobytes()  # noqa: E731
    assert look(mine) == look(folder)


def test_the_key_never_leaves(saved):
    _, path, zoe = saved
    with zipfile.ZipFile(path) as z:
        assert sorted(z.namelist()) == ["pet.json", "sheet.webp"]
        about = z.read("pet.json").decode()
    assert zoe.key() not in about and "private" not in about


def test_someone_elses_pet_cannot_be_passed_on(saved, stock, tmp_path):
    entry = stock.adopt(pet_file.load(saved[1], stock), "ziggy")
    folder, me, out = stock.folder_of(entry.name), maker("Me"), tmp_path / "again.deskpet"
    with pytest.raises(MarketError, match="Zoé"):
        pet_file.save(me, folder, "ziggy", "lemur", out)
    with pytest.raises(MarketError, match="Zoé"):
        me.share_pet(folder, "ziggy", "lemur")
    with pytest.raises(MarketError, match="came as a file"):
        me.share_family("Friends", [(folder, "ziggy", "lemur")])
    assert not out.exists()


def test_the_apps_own_pets_and_nameless_makers_are_refused(tmp_path, sheet):
    folder = tmp_path / "bundle" / "cat" / "olive"
    sheet(folder / "sheet.png")
    with pytest.raises(MarketError, match="came with the app"):
        pet_file.save(maker(bundle=tmp_path / "bundle"), folder, "olive", "cat", tmp_path / "x.deskpet")
    with pytest.raises(MarketError, match="name first"):
        pet_file.save(maker(""), folder, "olive", "cat", tmp_path / "x.deskpet")
    with pytest.raises(MarketError, match="Couldn't save"):
        pet_file.save(maker(), folder, "olive", "cat", tmp_path / "nowhere" / "x.deskpet")


def test_your_own_file_comes_back_as_yours(saved, stock):
    _, path, zoe = saved
    assert market.origin(pet_file.load(path, stock, zoe.creator_id).folder) is None


def test_what_a_file_says_is_cleaned(saved, stock):
    rewrite(saved[1], {"name": "../../Evil", "species": "../x", "by": "  Zoé\n\u202eeoZ " + "a" * 50,
                       "config": {"flip": 3, "from": {"id": "forged"}, "other": 1}, "bio": "junk"})
    draft = pet_file.load(saved[1], stock)
    came = market.origin(draft.folder)
    assert (draft.suggested_name, draft.species) == ("evil", "x") and draft.folder.parent.parent == stock.root
    assert came["id"] == "" and len(came["by"]) == 30 and came["by"].isprintable()
    assert extract_frames.config(draft.folder).keys() == {"from"}


@pytest.mark.parametrize("change", [
    {"about": {"format": "1"}}, {"about": {"by": " "}}, {"about": {"creator": "me"}}, {"about": {"name": 3}},
    {"about": {"config": []}}, {"pet_json": b"[]"}, {"pet_json": b"{"}, {"pet_json": None}, {"sheet_webp": None},
    {"sheet_webp": b"not an image"}, {"sheet_webp": b"RIFF\0\0\0\0WEBPjunk"},
    {"sheet_webp": b"\0" * 5_000_000}, {"pet_json": b" " * 5_000_000}])  # small once zipped, big when opened
def test_a_damaged_file_leaves_nothing_behind(saved, stock, change):
    rewrite(saved[1], **change)
    with pytest.raises(MarketError):
        pet_file.load(saved[1], stock)
    incoming = stock.root / ".incoming"
    assert not incoming.exists() or not any(incoming.iterdir())


def test_other_files_and_newer_ones_say_why(saved, stock, tmp_path):
    fake = tmp_path / "fake.deskpet"
    fake.write_bytes(b"hello")
    with pytest.raises(MarketError, match="damaged"):
        pet_file.load(fake, stock)
    rewrite(saved[1], {"format": 2})
    with pytest.raises(MarketError, match="newer"):
        pet_file.load(saved[1], stock)
    assert pet_file.is_pet_file("Ziggy.DESKPET") and not pet_file.is_pet_file("ziggy.webp")


def test_the_pet_file_a_copy_is_started_with(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert pet_file.in_args(["--background", "Zoé's 宠物.DESKPET"]) == os.path.join(os.getcwd(), "Zoé's 宠物.DESKPET")
    assert pet_file.in_args(["--background", "sheet.webp"]) == pet_file.in_args([]) == ""


def test_what_a_second_copy_says(tmp_path):
    path = str(tmp_path / "Zoé's 宠物.deskpet")
    assert pet_file.asked(pet_file.ask(path)) == path
    assert pet_file.ask() == b"show"  # what older versions say, and understand


@pytest.mark.parametrize("said", [b"", b"show", b"open ", b"open pet.deskpet", b"open \xff\xfe", b"quit",
                                  pet_file.ask(os.path.abspath("notes.txt")), pet_file.ask(os.path.abspath("cut.desk")),
                                  pet_file.ask(os.path.abspath("x" * pet_file.MAX_ASK + ".deskpet"))])
def test_anything_else_only_shows_the_window(said):
    assert pet_file.asked(said) == ""
