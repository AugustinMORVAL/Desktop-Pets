import json

import pytest

import extract_frames
from catalogue import ANIMS, FRAMES, INCOMING, BadSheet, Catalogue, NameMissing, NameTaken, PetEntry, TrashFailed


def make_pet(root, name, sheet, family=None, **paint):
    sheet(root / name / "sheet.png", **paint)
    if family:
        (root / name / "pet.json").write_text(json.dumps({"family": family}))
    return root / name


def catalogue(tmp_path, trash=lambda p: False):
    return Catalogue(tmp_path, trash)


def test_pets_lists_family_from_pet_json(tmp_path, sheet):
    make_pet(tmp_path, "rex", sheet, family="dog")
    make_pet(tmp_path, "cat", sheet)
    (tmp_path / ".hidden").mkdir()
    (tmp_path / "empty").mkdir()
    pets = catalogue(tmp_path).pets()
    assert pets == [PetEntry("cat", "cat"), PetEntry("rex", "dog")]
    c = catalogue(tmp_path)
    assert all(c.frame("rex", a, i).exists() for a in ANIMS for i in range(FRAMES))


def test_pets_skips_uncuttable_sheet(tmp_path, sheet, capsys):
    make_pet(tmp_path, "cat", sheet)
    (tmp_path / "junk").mkdir()
    (tmp_path / "junk" / "sheet.png").write_bytes(b"not an image")
    assert [p.name for p in catalogue(tmp_path).pets()] == ["cat"]
    assert "skipping junk" in capsys.readouterr().err


def test_pets_recuts_when_sheet_changes(tmp_path, sheet):
    make_pet(tmp_path, "cat", sheet)
    c = catalogue(tmp_path)
    c.pets()
    before = c.frame("cat", "idle", 0).read_bytes()
    sheet(tmp_path / "cat" / "sheet.png", hue=40)
    c.pets()
    assert c.frame("cat", "idle", 0).read_bytes() != before


def test_frame_uses_the_extract_frames_name():
    c = Catalogue.__new__(Catalogue)
    c.root = extract_frames.PETS
    assert c.frame("cat", "sit", 5) == extract_frames.PETS / "cat" / "frames" / extract_frames.frame_name("sit", 5)


def test_unpack_then_adopt_with_family(tmp_path, sheet):
    make_pet(tmp_path, "rex", sheet, family="dog")
    c = catalogue(tmp_path)
    draft = c.unpack(sheet(tmp_path.parent / "src" / "My Pokémon.png"))
    assert draft.folder.parent == tmp_path / INCOMING and draft.suggested_name == "my_pokemon"
    assert c.frame(draft, "walk", 0).exists()
    assert [p.name for p in c.pets()] == ["rex"]  # drafts are not listed
    entry = c.adopt(draft, "Fido", "dog")
    assert entry == PetEntry("fido", "dog")
    assert c.pets() == [PetEntry("fido", "dog"), PetEntry("rex", "dog")]
    assert not draft.folder.exists()


def test_unpack_suggests_a_free_name(tmp_path, sheet):
    make_pet(tmp_path, "cat", sheet)
    draft = catalogue(tmp_path).unpack(sheet(tmp_path.parent / "src" / "cat.png"))
    assert draft.suggested_name == "cat_2"


def test_adopt_name_taken_keeps_draft(tmp_path, sheet):
    make_pet(tmp_path, "cat", sheet)
    c = catalogue(tmp_path)
    draft = c.unpack(sheet(tmp_path.parent / "src" / "new.png"))
    with pytest.raises(NameTaken) as e:
        c.adopt(draft, "Cat")
    assert e.value.name == "cat" and draft.folder.exists()
    with pytest.raises(NameMissing):
        c.adopt(draft, " !! ")
    assert c.adopt(draft, "Tom") == PetEntry("tom", "tom")


def test_discard_drops_the_draft(tmp_path, sheet):
    c = catalogue(tmp_path)
    draft = c.unpack(sheet(tmp_path.parent / "src" / "new.png"))
    c.discard(draft)
    assert not draft.folder.exists() and c.pets() == []


def test_unpack_bad_sheet_raises_and_leaves_nothing(tmp_path):
    bad = tmp_path.parent / "src" / "bad.png"
    bad.parent.mkdir(exist_ok=True)
    bad.write_bytes(b"not an image")
    c = catalogue(tmp_path)
    with pytest.raises(BadSheet):
        c.unpack(bad)
    assert list((tmp_path / INCOMING).iterdir()) == []


def test_stale_drafts_are_cleared_on_start(tmp_path):
    (tmp_path / INCOMING / "tmp1").mkdir(parents=True)
    catalogue(tmp_path)
    assert not (tmp_path / INCOMING).exists()


def test_rename_family_founder_keeps_family(tmp_path, sheet):
    make_pet(tmp_path, "dog", sheet)
    make_pet(tmp_path, "puppy", sheet, family="dog")
    c = catalogue(tmp_path)
    c.pets()
    assert c.rename("dog", "Rex") == PetEntry("rex", "dog")
    assert c.pets() == [PetEntry("puppy", "dog"), PetEntry("rex", "dog")]
    assert c.frame("rex", "idle", 0).exists()


def test_rename_lone_pet_takes_family_along(tmp_path, sheet):
    make_pet(tmp_path, "cat", sheet)
    c = catalogue(tmp_path)
    assert c.rename("cat", "Kitty") == PetEntry("kitty", "kitty")
    assert c.rename("kitty", "kitty") == PetEntry("kitty", "kitty")  # same name: nothing to do


def test_rename_errors(tmp_path, sheet):
    make_pet(tmp_path, "cat", sheet)
    make_pet(tmp_path, "dog", sheet)
    c = catalogue(tmp_path)
    with pytest.raises(NameTaken):
        c.rename("cat", "Dog")
    with pytest.raises(NameMissing):
        c.rename("cat", "")
    assert [p.name for p in c.pets()] == ["cat", "dog"]


def test_remove_trash_failure_keeps_pet(tmp_path, sheet):
    make_pet(tmp_path, "cat", sheet)
    c = catalogue(tmp_path, trash=lambda p: False)
    with pytest.raises(TrashFailed) as e:
        c.remove("cat")
    assert e.value.name == "cat" and [p.name for p in c.pets()] == ["cat"]


def test_remove_sends_the_folder_to_the_trash(tmp_path, sheet):
    make_pet(tmp_path, "cat", sheet)
    trashed = []
    c = catalogue(tmp_path, trash=lambda p: trashed.append(p) or True)
    c.remove("cat")
    assert trashed == [tmp_path / "cat"]
