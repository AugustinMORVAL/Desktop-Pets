import json
import shutil

import pytest

import extract_frames
from catalogue import (ANIMS, FRAMES, INCOMING, BadSheet, Catalogue, NameMissing, NameTaken, PetEntry, TrashFailed,
                       migrate_flat)


def make_pet(root, name, sheet, species=None, **paint):
    folder = root / (species or name) / name
    sheet(folder / "sheet.png", **paint)
    return folder


def catalogue(tmp_path, trash=lambda p: False):
    return Catalogue(tmp_path, trash)


def test_pets_lists_species_from_its_folder(tmp_path, sheet):
    make_pet(tmp_path, "rex", sheet, species="dog")
    make_pet(tmp_path, "cat", sheet)
    (tmp_path / ".hidden" / "ghost").mkdir(parents=True)
    (tmp_path / "empty" / "nobody").mkdir(parents=True)
    pets = catalogue(tmp_path).pets()
    assert pets == [PetEntry("cat", "cat"), PetEntry("rex", "dog")]
    c = catalogue(tmp_path)
    assert all(c.frame("rex", a, i).exists() for a in ANIMS for i in range(FRAMES))


def test_pets_skips_uncuttable_sheet(tmp_path, sheet, capsys):
    make_pet(tmp_path, "cat", sheet)
    (tmp_path / "junk" / "junk").mkdir(parents=True)
    (tmp_path / "junk" / "junk" / "sheet.png").write_bytes(b"not an image")
    assert [p.name for p in catalogue(tmp_path).pets()] == ["cat"]
    assert "skipping junk" in capsys.readouterr().err


def test_pets_recuts_when_sheet_changes(tmp_path, sheet):
    make_pet(tmp_path, "cat", sheet)
    c = catalogue(tmp_path)
    c.pets()
    before = c.frame("cat", "idle", 0).read_bytes()
    sheet(tmp_path / "cat" / "cat" / "sheet.png", hue=40)
    c.pets()
    assert c.frame("cat", "idle", 0).read_bytes() != before


def test_frame_uses_the_extract_frames_name(tmp_path, sheet):
    make_pet(tmp_path, "rex", sheet, species="dog")
    c = catalogue(tmp_path)
    assert c.frame("rex", "sit", 5) == tmp_path / "dog" / "rex" / "frames" / extract_frames.frame_name("sit", 5)


def test_the_bundled_pets_are_sorted_by_species():
    entries = {p.name: p.parent.name for p in extract_frames.pet_folders(extract_frames.PETS)}
    assert entries["biscuit"] == "dog" and entries["olive"] == "cat"


def test_unpack_then_adopt_with_species(tmp_path, sheet):
    make_pet(tmp_path, "rex", sheet, species="dog")
    c = catalogue(tmp_path)
    draft = c.unpack(sheet(tmp_path.parent / "src" / "My Pokémon.png"))
    assert draft.folder.parent == tmp_path / INCOMING and draft.suggested_name == "my_pokemon"
    assert c.frame(draft, "walk", 0).exists()
    assert [p.name for p in c.pets()] == ["rex"]  # drafts are not listed
    entry = c.adopt(draft, "Fido", "dog")
    assert entry == PetEntry("fido", "dog")
    assert c.pets() == [PetEntry("fido", "dog"), PetEntry("rex", "dog")]
    assert (tmp_path / "dog" / "fido").is_dir() and not draft.folder.exists()


def test_unpack_suggests_a_free_name(tmp_path, sheet):
    make_pet(tmp_path, "cat", sheet)
    make_pet(tmp_path, "rex", sheet, species="dog")
    c = catalogue(tmp_path)
    assert c.unpack(sheet(tmp_path.parent / "src" / "cat.png")).suggested_name == "cat_2"
    assert c.unpack(sheet(tmp_path.parent / "src" / "rex.png")).suggested_name == "rex_2"  # taken in another species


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


def test_rename_species_founder_keeps_species(tmp_path, sheet):
    make_pet(tmp_path, "dog", sheet)
    make_pet(tmp_path, "puppy", sheet, species="dog")
    c = catalogue(tmp_path)
    c.pets()
    assert c.rename("dog", "Rex") == PetEntry("rex", "dog")
    assert c.pets() == [PetEntry("puppy", "dog"), PetEntry("rex", "dog")]
    assert c.frame("rex", "idle", 0).exists()
    assert c.rename("puppy", "Pup") == PetEntry("pup", "dog")  # another pet of the species stays in it too


def test_rename_lone_pet_takes_species_along(tmp_path, sheet):
    make_pet(tmp_path, "cat", sheet)
    c = catalogue(tmp_path)
    assert c.rename("cat", "Kitty") == PetEntry("kitty", "kitty")
    assert (tmp_path / "kitty" / "kitty").is_dir() and not (tmp_path / "cat").exists()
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
    assert trashed == [tmp_path / "cat" / "cat"]


def test_remove_drops_the_emptied_species_folder(tmp_path, sheet):
    make_pet(tmp_path, "rex", sheet, species="dog")
    make_pet(tmp_path, "fido", sheet, species="dog")
    c = catalogue(tmp_path, trash=lambda p: shutil.rmtree(p) or True)
    c.remove("rex")
    assert (tmp_path / "dog").is_dir()
    c.remove("fido")
    assert not (tmp_path / "dog").exists()


def test_flat_pets_move_into_species_folders(tmp_path, sheet):
    """Pets from before species folders: <root>/<name>/ with the species in pet.json (old key "family")."""
    for name, conf in [("aa", {"family": "zz", "flip": "all"}), ("zz", {}), ("cat", None)]:
        sheet(tmp_path / name / "sheet.png")
        if conf is not None:
            (tmp_path / name / "pet.json").write_text(json.dumps(conf))
    migrate_flat(tmp_path)
    assert (json.loads((tmp_path / "zz" / "aa" / "pet.json").read_text()) == {"flip": "all"})
    assert not (tmp_path / "zz" / "zz" / "pet.json").exists()  # nothing left in it
    assert catalogue(tmp_path).pets() == [PetEntry("aa", "zz"), PetEntry("cat", "cat"), PetEntry("zz", "zz")]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["cat", "zz"]


def test_frame_edits_rearrange_mirror_and_reset(tmp_path, sheet):
    folder = make_pet(tmp_path, "cat", sheet)
    (folder / "pet.json").write_text('{"flip": ["idle"]}')
    c = catalogue(tmp_path)
    c.pets()
    before = [c.frame("cat", "walk", i).read_bytes() for i in range(FRAMES)]
    run = c.frame("cat", "run", 0).read_bytes()
    order = c.frame_order("cat", "walk")
    order[0], order[1], order[2] = (1, False), (0, False), (4, True)
    c.set_frame_order("cat", "walk", order)
    after = [c.frame("cat", "walk", i).read_bytes() for i in range(FRAMES)]
    assert after[:2] == [before[1], before[0]] and after[3:] == before[3:]
    assert after[2] not in before  # mirrored
    assert c.frame("cat", "run", 0).read_bytes() == run
    assert extract_frames.up_to_date(folder)
    assert catalogue(tmp_path).frame_order("cat", "walk") == order  # kept for the next launch
    c.set_frame_order("cat", "walk", extract_frames.SHEET_ORDER)
    assert [c.frame("cat", "walk", i).read_bytes() for i in range(FRAMES)] == before
    assert json.loads((folder / "pet.json").read_text()) == {"flip": ["idle"]}


def test_broken_frame_edits_are_ignored(tmp_path, sheet):
    folder = make_pet(tmp_path, "cat", sheet)
    (folder / "pet.json").write_text('{"order": {"walk": [[9, false]], "fly": [], "run": 3}}')
    c = catalogue(tmp_path)
    assert [p.name for p in c.pets()] == ["cat"]
    assert c.frame_order("cat", "walk") == extract_frames.SHEET_ORDER


def test_swapped_animations_trade_drawings_and_edits(tmp_path, sheet):
    folder = make_pet(tmp_path, "cat", sheet)
    c = catalogue(tmp_path)
    c.pets()
    read = lambda a: [c.frame("cat", a, i).read_bytes() for i in range(FRAMES)]  # noqa: E731
    walk, run = read("walk"), read("run")
    order = c.frame_order("cat", "walk")
    order[0], order[1] = order[1], order[0]
    c.set_frame_order("cat", "walk", order)
    edited = read("walk")
    c.swap_anims("cat", "walk", "run")
    assert (read("walk"), read("run")) == (run, edited)
    assert c.source_row("cat", "walk") == "run" and c.frame_order("cat", "run") == order
    assert extract_frames.up_to_date(folder)
    c.reset_anim("cat", "walk")
    assert (read("walk"), read("run")) == (walk, run)
    assert c.source_row("cat", "run") == "run"


def test_moved_cuts_are_applied_kept_and_reset(tmp_path, sheet):
    folder = make_pet(tmp_path, "cat", sheet)
    c = catalogue(tmp_path)
    c.pets()
    before = c.frame("cat", "idle", 0).read_bytes()
    rows, cols = c.cut_lines("cat")
    moved = [list(r) for r in cols]
    moved[0][1] -= 10
    c.set_cuts("cat", (rows, moved))
    assert catalogue(tmp_path).cut_lines("cat") == (rows, moved) and c.cuts_edited("cat")
    assert c.frame("cat", "idle", 0).read_bytes() != before
    assert extract_frames.up_to_date(folder)
    c.set_cuts("cat", None)
    assert c.frame("cat", "idle", 0).read_bytes() == before and not (folder / "pet.json").exists()
    (folder / "pet.json").write_text('{"cuts": {"rows": [0, 5], "cols": []}}')  # of another sheet: ignored
    assert c.cut_lines("cat") == (rows, cols)
