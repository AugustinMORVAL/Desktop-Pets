"""Add a pet: from a sheet they have, or one an AI is to draw."""
from pets_families import add_sheet, browser, key, pick, picture, sheet, write
from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication


def incoming(user):
    return list((user.folder / ".incoming").glob("*"))


def test_a_sheet_becomes_a_pet(user):
    page = add_sheet(user, sheet(user.work / "Ziggy.png"))
    assert page.looks_row.isVisible() and page.name.text() == "Ziggy"
    user.click(page, "Add to shop")
    pets = user.hub.page["pets"]
    assert pets.isVisible() and "ziggy" in pets.rows and "ziggy" in user.stage.windows
    assert not incoming(user) and page.name.text() == ""
    user.reopen()
    assert "ziggy" in user.stage.windows
    assert "ziggy" in user.window("pets").rows and user.shop.species_of("ziggy") == "ziggy"


def test_a_species_they_have_a_new_one_and_families(user):
    fams = user.window("families")
    user.type(fams.name, "Cats & co", enter=True)
    page = add_sheet(user, sheet(user.work / "a.png"))
    write(user, page.name, "Tigrou")
    write(user, page.species.lineEdit(), "cat")
    user.click(page, "Cats && co")
    user.click(page, "Add to shop")
    assert user.shop.species_of("tigrou") == "cat" and "in Cats & co" in user.reads(user.hub.page["pets"].rows["tigrou"])
    page = add_sheet(user, sheet(user.work / "b.png"))
    assert not any(c.isChecked() for c in page.fam_chips.values()) and page.species.currentText() == ""
    write(user, page.name, "Pika")
    write(user, page.species.lineEdit(), "Pokémon")
    write(user, page.name, "Pika", enter=True)  # Enter in the name adds it
    assert "Pokemon" in user.reads(user.hub.page["pets"]) and user.shop.species_of("pika") == "pokemon"


def test_names_that_cant_be_keep_the_new_arrival(user):
    page = add_sheet(user, sheet(user.work / "a.png"))
    for name, why in (("Honey", "already a pet called Honey"), ("", "Give your pet a name"), ("🐾 ", "Give your pet a name")):
        page.name.setText(name)
        user.click(page, "Add to shop")
        assert why in user.reads(page)
    page.name.setText("<b>é🐾</b> " + "z" * 300)
    user.click(page, "Add to shop")
    new = set(user.shop.names()) - {p.name for p in (user.pets.ASSETS / "pets").glob("*/*")}
    assert len(new) == 1 and not incoming(user)


def test_cancel_drops_it(user):
    page = add_sheet(user, sheet(user.work / "a.png"))
    user.click(page, "Cancel")
    assert "No sheet chosen yet." in user.reads(page) and not incoming(user)
    assert not page.add_btn.isEnabled() and len(user.shop.names()) == 11
    pick(None)
    user.click(page, "Choose a sheet")  # and closes the dialog
    assert "No sheet chosen yet." in user.reads(page)


def test_quitting_before_adding_leaves_nothing_behind(user):
    add_sheet(user, sheet(user.work / "a.png"))
    assert incoming(user)
    user.reopen()
    assert not incoming(user) and len(user.shop.names()) == 11


def test_sheets_drawn_with_other_column_counts(user):
    """4 columns: some drawings show twice. 8: some are left out. No frame is empty or cut in two."""
    for cols, shown in ((4, (0, 0, 1, 2, 2, 3)), (8, (0, 1, 2, 4, 5, 6))):
        path = sheet(user.work / f"with{cols}.png", cols)
        page = add_sheet(user, path)
        drawn = Image.open(path)
        for i, col in enumerate(shown):
            im = picture(user, page.draft, "walk", i)
            colours = {im.pixelColor(x, y).getRgb() for x in range(im.width()) for y in range(im.height())} - {(0, 0, 0, 0)}
            assert colours == {drawn.getpixel((col * 60 + 15, 60 + 20))}, (cols, i)
        user.click(page, "Add to shop")
    assert {"with4", "with8"} <= set(user.shop.names())


def test_images_that_are_no_sheet(user):
    """What is wrong is said in words, the page is ready for another one, and nothing stays behind."""
    broken, tiny, blank, cut = (user.work / f"{n}.png" for n in ("broken", "tiny", "blank", "cut"))
    broken.write_bytes(b"not a picture at all")
    Image.new("RGBA", (3, 3), (255, 0, 0, 255)).save(tiny)
    Image.new("RGB", (600, 800), "white").save(blank)
    sheet(cut)
    cut.write_bytes(cut.read_bytes()[:900])
    for path in (broken, tiny, blank, cut):
        page = add_sheet(user, path)
        said = page.error.text()
        assert "That didn't work." in user.reads(page) and said, path.name
        assert ".incoming" not in said and "iterable" not in said and "Errno" not in said, said
        assert not page.add_btn.isEnabled() and not incoming(user), path.name
    page = add_sheet(user, sheet(user.work / "good.png"))
    assert not page.error.isVisible()
    user.click(page, "Add to shop")
    assert "good" in user.shop.names()


def test_a_huge_image_is_refused(user):
    """A small file that would fill the memory once open."""
    huge = user.work / "huge.png"
    Image.new("1", (20000, 20000)).save(huge)
    page = add_sheet(user, huge)
    assert "too large" in page.error.text() and len(user.shop.names()) == 11


def test_a_bad_sheet_after_a_good_one(user):
    """The one before is gone: there is nothing left to add."""
    page = add_sheet(user, sheet(user.work / "good.png"))
    (user.work / "bad.png").write_bytes(b"no")
    add_sheet(user, user.work / "bad.png")
    assert not page.add_btn.isEnabled()
    assert not incoming(user)


def test_two_sheets_of_the_same_name(user):
    for _ in range(2):
        page = add_sheet(user, sheet(user.work / "honey.png"))
        user.click(page, "Add to shop")
    assert {"honey", "honey_2", "honey_2_2"} <= set(user.shop.names())


def test_edit_frames_before_adding(user):
    page = add_sheet(user, sheet(user.work / "a.png"))
    was = picture(user, page.draft, "walk", 0)
    user.click(page, "Edit frames…")
    user.click(page.manager, "Select all")
    user.click(page.manager, "Mirror")
    user.click(page.manager, "Cancel")
    assert picture(user, page.draft, "walk", 0) == was
    user.click(page, "Edit frames…")
    user.click(page.manager, "Select all")
    user.click(page.manager, "Mirror")
    user.click(page.manager, "Done")
    user.click(page, "Add to shop")
    assert picture(user, "a", "walk", 0) == was.flipped(Qt.Horizontal)
    user.reopen()
    assert picture(user, "a", "walk", 0) == was.flipped(Qt.Horizontal)


def test_going_to_another_page_and_back_keeps_what_was_filled_in(user):
    page = add_sheet(user, sheet(user.work / "a.png"))
    write(user, page.name, "Tigrou")
    write(user, page.species.lineEdit(), "Tiger")
    user.click(user.window("pets"), "Everyone out")
    user.hub.close()
    page = user.window("add")
    assert (page.name.text(), page.species.currentText()) == ("Tigrou", "Tiger")
    user.click(page, "Add to shop")
    assert user.shop.species_of("tigrou") == "tiger"


def test_adding_a_pet_during_a_focus(user):
    user.hub.focus.start(25)
    page = add_sheet(user, sheet(user.work / "a.png"))
    user.click(page, "Add to shop")
    assert "a" in user.stage.windows and user.panel.cushion.isVisible()


def test_make_your_own_with_ai(user):
    asked, page, board = browser(), user.window("add"), QGuiApplication.clipboard()
    assert not page.copy_btn.isEnabled()
    user.type(page.describe, "   ")
    assert not page.copy_btn.isEnabled()
    write(user, page.describe, "a fox & a hat?")
    user.click(page, "Copy")
    assert board.text().startswith("Create a sprite sheet for this desktop companion: a fox & a hat?") and not asked
    user.click(page, "Gemini ↗")
    assert asked == ["https://gemini.google.com/app"] and "Prompt copied: paste it into Gemini" in user.reads(page)
    board.clear()
    key(user, page.describe, Qt.Key_Return)  # Enter: the first tool, with the prompt typed in
    assert asked[1].startswith("https://chatgpt.com/?q=Create") and "%26%20a%20hat%3F" in asked[1]
    assert "press Enter" in user.reads(page)
    user.click(page, "Random idea")
    assert page.describe.text() not in ("", "a fox & a hat?")
    idea = page.idea_btn.text()
    user.click(page.idea_btn)
    assert page.describe.text().lower() == idea.lower()


def test_a_reference_photo(user):
    asked, page, board = browser(), user.window("add"), QGuiApplication.clipboard()
    pick(sheet(user.work / "Rex.png"))
    user.click(page, "Add a reference photo")
    assert "Rex.png" in user.reads(page) and page.copy_btn.isEnabled()
    user.click(page, "ChatGPT ↗")
    assert not board.pixmap().isNull() and "paste your photo" in user.reads(page)
    user.click(page, "Copilot ↗")
    assert "attached reference photo" in board.text() and "Copy the photo" in user.reads(page)
    user.click(page, "Copy the photo")
    assert not board.pixmap().isNull() and len(asked) == 2
    user.click(page, "Remove")
    assert "Rex.png" not in user.reads(page) and not page.copy_btn.isEnabled()


def test_a_photo_that_cant_be_read_says_so(user):
    page = user.window("add")
    (user.work / "photo.heic").write_bytes(b"no")
    pick(user.work / "photo.heic")
    user.click(page, "Add a reference photo")
    assert "photo.heic" in user.reads(page), "nothing at all was said"
