import json

import pytest

import extract_frames
from catalogue import ANIMS, FRAMES, Catalogue
from frame_edits import FrameEdits


@pytest.fixture
def pet(tmp_path, sheet):
    folder = tmp_path / "cat" / "cat"
    sheet(folder / "sheet.png")
    Catalogue(tmp_path, lambda p: False).pets()  # cuts the frames
    return folder


def frames(folder, anim):
    return [(folder / "frames" / f"{anim}_{i}.png").read_bytes() for i in range(FRAMES)]


def everything(folder):
    return [frames(folder, a) for a in ANIMS]


def test_places_swap_copy_and_mirror_across_animations(pet):
    walk, run = frames(pet, "walk"), frames(pet, "run")
    e = FrameEdits(pet)
    e.swap(("walk", 0), ("run", 1))
    assert (frames(pet, "walk")[0], frames(pet, "run")[1]) == (run[1], walk[0])
    e.copy(("walk", 2), ("walk", 3))
    assert frames(pet, "walk")[3] == walk[2]
    e.mirror(("walk", 4))
    assert frames(pet, "walk")[4] != walk[4] and e.slot(("walk", 4)) == ("walk", 4, True)
    assert extract_frames.up_to_date(pet)
    assert FrameEdits(pet).layout == e.layout  # kept for the next launch


def test_many_places_mirror_and_reset_as_one_change(pet):
    before = everything(pet)
    e = FrameEdits(pet)
    e.mirror(("walk", 1))
    one = everything(pet)
    places = [(a, i) for a in ANIMS for i in range(FRAMES)]
    e.mirror(*places)
    assert all(e.slot(p) == (*p, p != ("walk", 1)) for p in places)  # the one already mirrored turned back
    e.undo()
    assert everything(pet) == one
    e.redo()
    e.reset_frame(*places)
    assert everything(pet) == before
    e.undo()
    assert e.slot(("sit", 3)) == ("sit", 3, True)


def test_animations_swap_and_reset(pet):
    walk, run = frames(pet, "walk"), frames(pet, "run")
    e = FrameEdits(pet)
    e.swap_anims("walk", "run")
    assert (frames(pet, "walk"), frames(pet, "run")) == (run, walk)
    e.reset_anim("walk")
    assert (frames(pet, "walk"), frames(pet, "run")) == (walk, walk)
    e.reset_all()
    assert frames(pet, "run") == run and not (pet / "pet.json").exists()


def test_a_crop_changes_its_drawing_only_and_resets(pet):
    before = everything(pet)
    e = FrameEdits(pet)
    x0, y0, x1, y1 = e.box(("idle", 0))
    e.set_box(("idle", 0), (x0, y0, x1 - 10, y1))
    assert frames(pet, "idle")[0] != before[0][0] and frames(pet, "idle")[1:] == before[0][1:]
    assert everything(pet)[1:] == before[1:]
    assert FrameEdits(pet).boxes == {("idle", 0): (x0, y0, x1 - 10, y1)}
    e.reset_boxes([("idle", 0)])
    assert everything(pet) == before


def test_a_crop_follows_a_drawing_shown_twice(tmp_path, sheet):
    sheet(tmp_path / "sheet.png", cols=4)  # places 1 and 2 show the first drawing
    e = FrameEdits(tmp_path)
    x0, y0, x1, y1 = e.box(("idle", 1))
    e.set_box(("idle", 1), (x0, y0, x1 - 10, y1))
    first, second, third = frames(tmp_path, "idle")[:3]
    assert first == second != third and set(e.boxes) == {("idle", 0), ("idle", 1)}
    e.shift_boxes({("idle", 0), ("idle", 1)}, (0, 0, -2, 0))  # both picked: still moved once
    assert e.box(("idle", 0)) == e.box(("idle", 1)) == (x0, y0, x1 - 12, y1)
    e.reset_boxes([("idle", 0)])
    assert e.boxes == {}


def test_many_crops_change_alike_as_one_change(pet):
    e = FrameEdits(pet)
    line = [("walk", i) for i in range(FRAMES)]
    auto = {c: e.box(c) for c in line}
    e.shift_boxes(line, (0, 3, 0, 0))
    assert all(e.box(c) == (x0, y0 + 3, x1, y1) for c, (x0, y0, x1, y1) in auto.items()) and set(e.boxes) == set(line)
    e.undo()
    assert e.boxes == {}
    e.shift_boxes(line, (-5, 0, -5, 0))  # moved: the first stops at the sheet's edge, no crop changes size
    assert e.box(line[0]) == auto[line[0]]
    assert all(e.box(c) == (x0 - 5, y0, x1 - 5, y1) for c, (x0, y0, x1, y1) in list(auto.items())[1:])
    e.reset_boxes(line)
    assert e.boxes == {}


def test_a_crop_may_reach_past_its_cell(pet):
    e = FrameEdits(pet)
    x0, y0, x1, y1 = e.box(("walk", 1))
    e.set_box(("walk", 1), (x0 - 12, y0 - 6, x1 + 12, y1 + 6))  # into the neighbours
    assert extract_frames.up_to_date(pet)
    e.set_box(("walk", 1), (-50, -50, 9999, 9999))
    assert e.box(("walk", 1)) == (0, 0, e.width, e.height)


def test_undo_and_redo(pet):
    before = everything(pet)
    e = FrameEdits(pet)
    e.swap(("walk", 0), ("walk", 1))
    e.mirror(("sit", 0))
    after = everything(pet)
    e.undo()
    e.undo()
    e.undo()  # nothing left to undo
    assert everything(pet) == before
    e.redo()
    e.redo()
    assert everything(pet) == after


def test_cancel_puts_back_what_was_there_when_opened(pet):
    FrameEdits(pet).mirror(("walk", 0))  # an earlier visit's edit stays
    before, saved = everything(pet), (pet / "pet.json").read_text()
    e = FrameEdits(pet)
    e.cancel()  # nothing changed yet
    e.swap(("walk", 0), ("run", 1))
    e.shift_boxes([("sit", 0), ("sit", 1)], (0, 2, 0, 2))
    e.undo()
    e.reset_all()
    e.cancel()
    assert everything(pet) == before and (pet / "pet.json").read_text() == saved


def test_broken_edits_are_ignored(pet):
    (pet / "pet.json").write_text(json.dumps({"frames": {"walk": [["fly", 0, False]], "run": 3},
                                              "boxes": {"walk:9": [0, 0, 1, 1], "run:0": [5, 0, 2, 1], "x": 1}}))
    e = FrameEdits(pet)
    assert e.layout == extract_frames.default_layout() and e.boxes == {}


def test_a_new_arrival_keeps_its_edits_when_it_is_adopted(tmp_path, sheet):
    c = Catalogue(tmp_path / "pets", lambda p: False)
    draft = c.unpack(sheet(tmp_path / "src" / "new.png"))
    assert c.sheet(draft).parent == c.folder_of(draft) == draft.folder
    places = [(a, i) for a in ANIMS for i in range(FRAMES)]
    FrameEdits(c.folder_of(draft)).mirror(*places)
    mirrored = everything(draft.folder)
    c.adopt(draft, "Rex")
    assert everything(c.folder_of("rex")) == mirrored and extract_frames.up_to_date(c.folder_of("rex"))
    assert all(FrameEdits(c.folder_of("rex")).slot(p) == (*p, True) for p in places)
