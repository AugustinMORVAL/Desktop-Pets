"""A pet as a file: given to someone, and one someone sent."""
from pets_families import add_sheet, card_of, pet_file, pick, picture, sheet, write
from PySide6.QtCore import QUrl
from PySide6.QtGui import QFileOpenEvent


def double_click(user, path):
    """What macOS tells the app when a file is opened in the Finder."""
    user.app.hub = user.hub
    user.app.sendEvent(user.app, QFileOpenEvent(QUrl.fromLocalFile(str(path))))
    user.wait()


def opened(user):
    """The card of the pet in the file, once it is there."""
    return user.until(lambda: user.hub.card if user.hub.card and user.hub.card.draft else None, "the file's card")


def refused(user):
    page = user.hub.page["add"]
    user.until(lambda: not page.poll.isActive() and page.error.text(), "a word about the file")
    return user.reads(page)


def save(user, pet, path):
    user.click(card_of(user, pet), "Share")
    d = user.hub.dialog
    user.until(lambda: not d.asking)
    write(user, d.name, "Zoé <b>")
    user.click(d.agree)
    pick(path)
    user.click(d, "Save as a file…")
    user.until(lambda: "Saving" not in d.line.text() and d.line.text(), "the file")
    said = user.reads(d)
    user.click(d, "Close" if "Saved" in said else "Cancel")
    return said


def test_a_pet_saved_then_opened_again(user):
    page = add_sheet(user, sheet(user.work / "Ziggy.png"))
    write(user, page.species.lineEdit(), "Lemur")
    user.click(page, "Edit frames…")
    user.click(page.manager, "Mirror")
    user.click(page.manager, "Done")
    user.click(page, "Add to shop")
    card = card_of(user, "ziggy")
    assert "Made by you" in user.reads(card)
    user.click(card, "Edit")
    write(user, card.edits["character"], "a thief", enter=True)
    user.click(card, "Close")
    file = user.work / "Ziggy é.deskpet"
    assert "Saved as Ziggy é.deskpet" in save(user, "ziggy", file)
    user.click(user.hub.card, "Close")
    drawn = picture(user, "ziggy", "idle", 0)
    double_click(user, file)  # they still have it
    card = opened(user)
    said = user.reads(card)
    assert "a thief" in said and "Lemur" in said and "Made by you" in said
    user.click(card, "Add to shop")
    assert user.shop.species_of("ziggy_2") == "lemur" and picture(user, "ziggy_2", "idle", 0) == drawn


def test_a_file_that_cant_be_saved_there(user):
    page = add_sheet(user, sheet(user.work / "Ziggy.png"))
    user.click(page, "Add to shop")
    assert "Couldn't save the file there." in save(user, "ziggy", user.work / "nowhere" / "z.deskpet")


def test_someone_elses_pet_stays_theirs(user):
    double_click(user, pet_file(user.work / "o.deskpet", by="Tom <b>", bio={"text": "Sweet <i>one</i>"}))
    card = opened(user)
    said = user.reads(card)
    assert "by Tom <b>" in said and "Sweet <i>one</i>" in said and "olive" not in user.shop.names()
    user.click(card, "Close")
    page = user.hub.page["add"]
    assert "A pet by Tom <b>. It stays theirs" in user.reads(page) and "olive" not in user.shop.names()
    user.click(page, "Add to shop")
    card = card_of(user, "olive")
    assert "Share" not in [b.text() for b in user.buttons(card)] and "by Tom <b>" in user.reads(card)
    user.click(card, "Edit")
    assert not card.edits  # its bio is its maker's
    write(user, card.name, "Mine", enter=True)
    user.click(card, "Close")
    user.reopen()
    assert "by Tom <b>" in user.reads(user.window("pets").rows["mine"])
    assert "Share" not in [b.text() for b in user.buttons(card_of(user, "mine"))]


def test_opened_from_add_a_pet_twice(user):
    file = pet_file(user.work / "o.deskpet")
    page = user.window("add")
    for name in ("olive", "olive_2"):
        user.window("add")
        pick(file)
        user.click(page, "Open a pet file")
        user.click(opened(user), "Add to shop")
        assert name in user.stage.windows and user.shop.species_of(name) == "cat"


def test_files_that_are_no_pet(user):
    damaged, newer = user.work / "d.deskpet", pet_file(user.work / "n.deskpet", format=9)
    damaged.write_bytes(b"PK no")
    for path, why in ((damaged, "damaged"), (user.work / "gone.deskpet", "damaged"), (newer, "newer Desktop Pets"),
                      (pet_file(user.work / "c.deskpet", creator="me"), "damaged")):
        double_click(user, path)
        assert why in refused(user) and user.hub.card is None
    double_click(user, pet_file(user.work / "o.deskpet"))
    user.click(opened(user), "Add to shop")
    assert "olive" in user.shop.names()


def test_the_species_of_a_file_doesnt_go_to_the_next_sheet(user):
    double_click(user, pet_file(user.work / "o.deskpet"))
    user.click(opened(user), "Close")
    page = add_sheet(user, sheet(user.work / "Bob.png"))
    user.click(page, "Add to shop")
    assert user.shop.species_of("bob") == "bob"


def test_a_file_opened_while_editing_a_pet_waits(user):
    card = card_of(user, "honey")
    user.click(card, "Edit")
    write(user, card.name, "Mie")
    double_click(user, pet_file(user.work / "o.deskpet"))
    assert user.hub.card is card and card.name.text() == "Mie"
    user.click(card, "Save")
    assert opened(user).title == "Olive" and "mie" in user.shop.names()


def test_a_file_opened_while_another_one_is_shown(user):
    double_click(user, pet_file(user.work / "o.deskpet"))
    opened(user)
    double_click(user, pet_file(user.work / "p.deskpet", name="plum"))
    user.until(lambda: user.hub.card and user.hub.card.title == "Plum")
    user.click(user.hub.card, "Add to shop")
    assert "plum" in user.shop.names() and "olive" not in user.shop.names()
    assert not list((user.folder / ".incoming").glob("*"))
