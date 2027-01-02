"""The Families page: lineups of pets, let out together."""
from pets_families import card_of, in_sight, key, write
from PySide6.QtCore import Qt


def create(user, name):
    page = user.window("families")
    write(user, page.name, name)
    user.click(page, "Create")
    return page


def test_a_family_starts_with_the_pets_out_and_takes_more(user):
    page = user.window("families")
    assert "No families yet" in user.reads(page)
    create(user, "Morning crew")
    box = page.boxes["Morning crew"]
    assert "1 pet  ·  out on screen" in user.reads(box)
    user.click(box, "Honey")  # its pets are open to pick from
    user.click(box, "Kuma")
    user.click(box, "Biscuit")
    assert "2 pets" in user.reads(box)
    user.click(box, "Done")
    assert "Kuma" not in user.reads(box)
    user.reopen()
    box = user.window("families").boxes["Morning crew"]
    assert "2 pets" in user.reads(box)
    user.click(box, "Let out")
    assert set(user.stage.windows) == {"honey", "kuma"}
    user.click(box, "Bring home")
    assert not user.stage.windows
    user.click(box, "Pets")
    assert box.chips["honey"].isChecked() and not box.chips["biscuit"].isChecked()


def test_enter_creates_and_names_that_cant_be_say_why(user):
    page = user.window("families")
    user.click(page, "Create")
    assert "Give your family a name." in user.reads(page)
    user.type(page.name, "Crew", enter=True)
    assert "Crew" in page.boxes and "Give your family" not in user.reads(page) and page.name.text() == ""
    user.type(page.name, "  crew ", enter=True)
    assert "already a family called crew" in user.reads(page) and len(page.boxes) == 1


def test_a_family_name_shows_as_it_was_typed(user):
    page = create(user, "x")
    box = page.boxes["x"]
    user.click(box.rename_btn)
    box.edit.setText("<b>é🐾</b> & co")
    user.click(box, "Save")
    box = page.boxes["<b>é🐾</b> & co"]
    assert box.title.textFormat() == Qt.PlainText, "read as rich text: the <b> would vanish"
    user.click(box.remove_btn)
    assert box.remove_btn.text().replace("&&", "&") == "Delete <b>é🐾</b> & co?" and "&&" in box.remove_btn.text()
    add = user.window("add")
    assert "&&" in add.fam_chips["<b>é🐾</b> & co"].text()


def test_a_very_long_family_name_leaves_its_buttons_in_reach(user):
    page = user.window("families")
    page.name.setText("a" * 200)
    user.click(page, "Create")
    (name, box), = page.boxes.items()
    user.wait(100)
    for b in (box.let_btn, box.pets_btn, box.rename_btn, box.remove_btn):
        assert in_sight(b, user.hub), b.toolTip()
    user.click(box.remove_btn)
    assert in_sight(box.remove_btn, user.hub)


def test_renaming_a_family_or_not(user):
    page = create(user, "One")
    create(user, "Two")
    box = page.boxes["Two"]
    user.click(box.rename_btn)
    write(user, box.edit, "One", enter=True)
    assert "already a family called One" in user.reads(box)
    write(user, box.edit, "")
    key(user, box.edit, Qt.Key_Return)
    assert "Give your family a name." in user.reads(box)
    key(user, box.edit, Qt.Key_Escape)
    assert "Two" in user.reads(box) and "Give your family" not in user.reads(box)
    user.click(box.rename_btn)
    write(user, box.edit, "TWO", enter=True)
    assert list(page.boxes) == ["One", "TWO"]
    user.reopen()
    assert list(user.window("families").boxes) == ["One", "TWO"]


def test_deleting_a_family_asks_first_and_its_pets_stay(user):
    page = create(user, "Crew")
    box = page.boxes["Crew"]
    user.click(box.remove_btn)
    assert "Crew" in page.boxes
    user.click(box, "Delete Crew?")
    assert not page.boxes and "No families yet" in user.reads(page)
    assert "biscuit" in user.stage.windows and len(user.shop.names()) == 11
    user.reopen()
    assert not user.window("families").boxes


def test_a_family_of_nobody(user):
    user.click(user.window("pets"), "All home")
    page = create(user, "Later")
    box = page.boxes["Later"]
    assert "No pets yet: click Pets to pick some." in user.reads(box) and not box.let_btn.isEnabled()
    user.click(box, "Noodle")
    user.click(box, "Let out")
    assert set(user.stage.windows) == {"noodle"}


def test_a_pet_in_two_families_renamed_then_removed(user):
    page = create(user, "One")
    create(user, "Two")
    for name in ("One", "Two"):
        user.click(page.boxes[name], "Honey")
    assert "in One, Two" in user.reads(user.window("pets").rows["honey"])
    card = card_of(user, "honey")
    user.click(card, "Edit")
    write(user, card.name, "Miel", enter=True)
    assert "in One, Two" in user.reads(user.window("pets").rows["miel"])
    user.click(user.window("families").boxes["Two"], "Let out")
    assert set(user.stage.windows) == {"biscuit", "miel"}
    user.click(card, "Edit")
    user.click(card, "Remove…")
    user.click(card, "Remove Miel?")
    page = user.window("families")
    assert all("1 pet" in user.reads(page.boxes[n]) for n in ("One", "Two"))
    user.reopen()
    assert [f.pets for f in user.shop.families()] == [("biscuit",), ("biscuit",)]


def test_letting_out_a_family_during_a_focus(user):
    page = create(user, "Crew")
    user.click(page.boxes["Crew"], "Honey")
    user.click(page.boxes["Crew"], "Done")
    user.hub.focus.start(25)
    user.click(page.boxes["Crew"], "Let out")
    assert set(user.shop.out()) == {"biscuit", "honey"}
    user.click(page.boxes["Crew"], "Bring home")
    assert not user.shop.out() and user.panel.cushion.isVisible()
