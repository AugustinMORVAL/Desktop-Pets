"""The frame editor: every frame of a pet, to swap, copy, mirror and crop."""
from pets_families import ANIMS, card_of, drag, frames_of, key, picture
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest


def at(frames, anim, i=None):
    return frames.grid.rect_of(anim, i).center().toPoint()


def click(user, frames, anim, i=None, mods=Qt.NoModifier):
    QTest.mouseClick(frames.grid, Qt.LeftButton, mods, at(frames, anim, i))
    user.wait()


def all_of(user, pet):
    return {(a, i): picture(user, pet, a, i) for a in ANIMS for i in range(6)}


def changed(user, pet, before):
    now = all_of(user, pet)
    return {p for p in before if now[p] != before[p]}


def test_dragging_a_frame_onto_another_swaps_them(user):
    frames, was = frames_of(user, "biscuit"), all_of(user, "biscuit")
    drag(user, frames.grid, at(frames, "walk", 0), at(frames, "sit", 3))
    now = all_of(user, "biscuit")
    assert now["walk", 0] == was["sit", 3] and now["sit", 3] == was["walk", 0]
    shown = user.stage.windows["biscuit"][0].raw["walk", 0].toImage()  # it is out: it changes on the screen too
    assert shown == QImage(now["walk", 0]).convertToFormat(shown.format())
    user.click(frames, "Undo")
    assert all_of(user, "biscuit") == was
    user.click(frames, "Redo")
    assert all_of(user, "biscuit") == now


def test_alt_copies_a_frame(user):
    frames, was = frames_of(user, "biscuit"), all_of(user, "biscuit")
    drag(user, frames.grid, at(frames, "walk", 0), at(frames, "run", 5), Qt.AltModifier)
    assert changed(user, "biscuit", was) == {("run", 5)} and picture(user, "biscuit", "run", 5) == was["walk", 0]


def test_dragging_a_name_swaps_two_animations(user):
    frames, was = frames_of(user, "biscuit"), all_of(user, "biscuit")
    drag(user, frames.grid, at(frames, "play"), at(frames, "jump", 2))  # dropped anywhere on the line
    now = all_of(user, "biscuit")
    assert all(now["jump", i] == was["play", i] and now["play", i] == was["jump", i] for i in range(6))
    user.click(frames, "Reset Jump")
    assert all(picture(user, "biscuit", "jump", i) == was["jump", i] for i in range(6))


def test_dropping_beside_the_grid_or_where_it_came_from_changes_nothing(user):
    frames, was = frames_of(user, "biscuit"), all_of(user, "biscuit")
    drag(user, frames.grid, at(frames, "walk", 0), QPointF(-50, -50).toPoint())
    drag(user, frames.grid, at(frames, "walk"), at(frames, "walk", 3))
    drag(user, frames.grid, at(frames, "walk", 1), at(frames, "sit"))  # a frame, on a name
    assert not changed(user, "biscuit", was) and not frames.undo_btn.isEnabled()


def test_picking_several_then_mirror_and_one_undo(user):
    frames, was = frames_of(user, "honey"), all_of(user, "honey")
    click(user, frames, "walk")
    assert "6 frames picked" in user.reads(frames)
    click(user, frames, "sit", 2, Qt.ControlModifier)
    click(user, frames, "walk", 0, Qt.ControlModifier)
    assert "6 frames picked" in user.reads(frames)
    user.click(frames, "Mirror")
    assert changed(user, "honey", was) == {("walk", i) for i in range(1, 6)} | {("sit", 2)}
    assert picture(user, "honey", "sit", 2) == was["sit", 2].flipped(Qt.Horizontal)
    user.click(frames, "Undo")
    assert not changed(user, "honey", was)


def test_shift_picks_everything_up_to_there(user):
    frames, was = frames_of(user, "honey"), all_of(user, "honey")
    click(user, frames, "run", 4)
    click(user, frames, "idle", 3, Qt.ShiftModifier)
    user.click(frames, "Mirror")
    assert changed(user, "honey", was) == {(a, i) for a in ("idle", "walk", "run") for i in (3, 4)}
    user.click(frames, "Mirror")  # one already mirrored turns back
    assert not changed(user, "honey", was)


def test_select_all_mirror_then_reset_frame(user):
    frames, was = frames_of(user, "honey"), all_of(user, "honey")
    user.click(frames, "Select all")
    assert "48 frames picked" in user.reads(frames)
    user.click(frames, "Mirror")
    assert len(changed(user, "honey", was)) == 48
    click(user, frames, "walk", 1)
    user.click(frames, "Reset frame")
    assert len(changed(user, "honey", was)) == 47
    user.click(frames, "Reset all")
    assert not changed(user, "honey", was)


def test_with_the_keyboard_alone(user):
    frames, was = frames_of(user, "honey"), all_of(user, "honey")
    grid = frames.grid
    for k in (Qt.Key_Left, Qt.Key_Up, Qt.Key_Down, Qt.Key_Right):  # the first two: already at the edge
        key(user, grid, k)
    assert "Walk, frame 2" in user.reads(frames)
    key(user, grid, Qt.Key_M)
    assert changed(user, "honey", was) == {("walk", 1)}
    key(user, grid, Qt.Key_M)
    key(user, grid, Qt.Key_Right, Qt.ShiftModifier)
    assert "Walk, frame 3" in user.reads(frames)
    assert picture(user, "honey", "walk", 2) == was["walk", 1] and picture(user, "honey", "walk", 1) == was["walk", 2]
    key(user, grid, Qt.Key_Z, Qt.ControlModifier)
    assert not changed(user, "honey", was)
    key(user, grid, Qt.Key_A, Qt.ControlModifier)
    assert "48 frames picked" in user.reads(frames)


def test_cropping_one_then_a_whole_line_alike(user):
    frames, was = frames_of(user, "honey"), all_of(user, "honey")
    click(user, frames, "walk", 0)
    r = frames.crop.box_rect()
    drag(user, frames.crop, QPointF(r.right(), r.center().y()).toPoint(), r.center().toPoint())
    assert picture(user, "honey", "walk", 0) != was["walk", 0]
    user.click(frames, "Reset crop")
    assert not changed(user, "honey", was)
    click(user, frames, "walk")
    r = frames.crop.box_rect()
    drag(user, frames.crop, r.bottomLeft().toPoint(), (r.bottomLeft() + QPointF(40, -40)).toPoint())  # a corner
    assert {("walk", i) for i in range(6)} <= changed(user, "honey", was)
    r = frames.crop.box_rect()
    drag(user, frames.crop, r.center().toPoint(), (r.center() + QPointF(3000, 3000)).toPoint())  # far off the sheet
    user.click(frames, "Reset crop")
    assert not changed(user, "honey", was)


def test_done_keeps_the_changes_after_a_restart_and_the_sheet_is_the_same(user):
    sheet = user.panel.catalogue.sheet("honey")
    drawn, was = sheet.read_bytes(), all_of(user, "honey")
    frames = frames_of(user, "honey")
    user.click(frames, "Select all")
    user.click(frames, "Mirror")
    user.click(frames, "Done")
    user.reopen()
    assert len(changed(user, "honey", was)) == 48 and sheet.read_bytes() == drawn
    frames = frames_of(user, "honey")
    user.click(frames, "Reset all")  # still possible, later
    user.click(frames, "Done")
    assert not changed(user, "honey", was)


def test_cancel_puts_back_only_what_changed_since_it_was_opened(user):
    frames, was = frames_of(user, "honey"), all_of(user, "honey")
    user.click(frames, "Mirror")
    user.click(frames, "Done")
    first = all_of(user, "honey")
    user.click(user.hub.card, "Edit frames…")
    frames = user.hub.card.manager
    user.click(frames, "Select all")
    user.click(frames, "Mirror")
    drag(user, frames.grid, at(frames, "walk"), at(frames, "run"))
    user.click(frames, "Undo")
    user.click(frames, "Cancel")
    assert all_of(user, "honey") == first != was
    assert user.hub.card.isVisible()  # back on its card


def test_a_name_and_bio_survive_a_frame_edit_made_while_editing(user):
    """Typed, then Edit frames… before Save: nothing typed is lost, and both are kept."""
    frames = frames_of(user, "honey")
    card = user.hub.card
    card.edits["text"].setText("Likes rain")
    card.name.setText("Pluie")
    user.click(frames, "Mirror")
    user.click(frames, "Done")
    user.click(card, "Save")
    assert "Likes rain" in user.reads(card) and "pluie" in user.shop.names()
    user.click(card, "Edit")
    user.click(card, "Edit frames…")
    assert card.manager.undo_btn.isEnabled() is False and card.manager.frame_btn.isEnabled()


def test_quitting_in_the_middle_of_frames_keeps_a_whole_pet(user):
    frames = frames_of(user, "honey")
    drag(user, frames.grid, at(frames, "walk"), at(frames, "run"))
    now = all_of(user, "honey")
    user.reopen()
    assert all_of(user, "honey") == now and "honey" in user.window("pets").rows


def test_a_sheet_gone_meanwhile_says_so(user):
    user.panel.catalogue.sheet("honey").write_bytes(b"not a picture")
    card = card_of(user, "honey")
    user.click(card, "Edit")
    user.click(card, "Edit frames…")
    assert "Couldn't open the frames" in user.reads(card) and card.manager is None
