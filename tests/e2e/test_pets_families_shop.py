"""The pet shop: the pop-up under the menu-bar icon."""
import shutil

from pets_families import key, pet_file, pick, pop_up, right_click, sheet, write
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel


def family(user, name, *pets):
    user.shop.create_family(name, pets)


def new_pet(user, path):
    """A click on the cardboard box, then this file."""
    pick(path)
    user.click(pop_up(user).new_slot)
    return user.panel.arrival


def unpacked(user, card):
    user.until(lambda: card.add_btn.isEnabled(), "the box to be unpacked")
    return card


def test_a_click_lets_a_pet_out_and_home(user):
    panel = pop_up(user)
    user.click(panel.cards["honey"])
    assert "honey" in user.stage.windows and panel.cards["honey"].out
    user.click(panel.cards["honey"])
    assert "honey" not in user.stage.windows and not panel.cards["honey"].out and panel.isVisible()
    user.click(panel, "Everyone out")
    assert len(user.stage.windows) == 11
    user.click(panel, "All home")
    assert not user.stage.windows


def test_a_family_on_the_top_shelf(user):
    family(user, "Crew", "honey", "kuma")
    panel = pop_up(user)
    user.click(panel.family_cards["Crew"])
    assert set(user.stage.windows) == {"honey", "kuma"}
    user.click(panel.family_cards["Crew"])
    assert not user.stage.windows
    right_click(user, panel.family_cards["Crew"])
    assert not panel.isVisible() and user.hub.page["families"].isVisible()
    user.click(pop_up(user).new_family)
    assert not panel.isVisible() and user.hub.page["families"].isVisible()


def test_an_empty_family_opens_where_its_pets_are_picked(user):
    family(user, "Nobody")
    user.click(pop_up(user).family_cards["Nobody"])
    assert user.hub.page["families"].isVisible() and "biscuit" in user.stage.windows


def test_esc_closes_it(user):
    panel = pop_up(user)
    key(user, panel, Qt.Key_Escape)
    assert not panel.isVisible() and user.shop.out()


def test_right_click_renames(user):
    family(user, "<b>é🐾</b>", "honey")
    panel = pop_up(user)
    right_click(user, panel.cards["honey"])
    menu = panel.menu
    sub, = [w for w in menu.findChildren(QLabel) if "in <b>é🐾</b>" in w.text()]
    assert sub.textFormat() == Qt.PlainText, "read as rich text: the <b> would vanish"
    write(user, menu.edit, "Kuma", enter=True)
    assert "already a pet called Kuma" in user.reads(menu)
    write(user, menu.edit, "Miel")
    user.click(menu, "Rename")
    assert "miel" in panel.cards and "honey" not in panel.cards
    user.reopen()
    assert "miel" in user.panel.cards and user.shop.families_of("miel")


def test_right_click_removes_after_asking(user):
    panel = pop_up(user)
    right_click(user, panel.cards["biscuit"])
    user.click(panel.menu, "Remove from shop")
    assert "biscuit" in panel.cards
    key(user, panel.menu, Qt.Key_Escape)  # changes their mind
    right_click(user, panel.cards["biscuit"])
    user.click(panel.menu, "Remove from shop")
    user.click(panel.menu, "Click again to remove Biscuit")
    assert "biscuit" not in panel.cards and "biscuit" not in user.stage.windows
    user.reopen()
    assert "biscuit" not in user.panel.cards


def test_the_cardboard_box(user):
    card = unpacked(user, new_pet(user, sheet(user.work / "Bob.png")))
    assert card.edit.text() == "Bob"
    write(user, card.edit, "Honey", enter=True)
    assert "already a pet called Honey" in user.reads(card)
    write(user, card.species.lineEdit(), "Dog")
    write(user, card.edit, "Rex")
    user.click(card, "Add to shop")
    assert "rex" in user.panel.cards and "rex" in user.stage.windows and user.shop.species_of("rex") == "dog"


def test_the_cardboard_box_changing_their_mind(user):
    pick(None)
    user.click(pop_up(user).new_slot)
    assert not hasattr(user.panel, "arrival")
    card = unpacked(user, new_pet(user, sheet(user.work / "Bob.png")))
    key(user, card, Qt.Key_Escape)
    assert "bob" not in user.panel.cards and not list((user.folder / ".incoming").glob("*"))


def test_the_cardboard_box_with_a_pet_file_or_a_broken_one(user):
    card = unpacked(user, new_pet(user, pet_file(user.work / "o.deskpet", by="Tom")))
    assert "By Tom" in user.reads(card) and card.edit.text() == "Olive"
    user.click(card, "Add to shop")
    assert user.shop.species_of("olive") == "cat"
    (user.work / "bad.png").write_bytes(b"no")
    new_pet(user, user.work / "bad.png")
    said = user.until(lambda: [c for c in user.app.topLevelWidgets() if isinstance(c, user.pets.ShopCard) and c.isVisible()
                               and "That didn't work" in user.reads(c)], "a word about it")[0]
    assert "6 columns x 8 rows" in user.reads(said)
    user.click(said, "OK")
    assert len(user.panel.cards) == 12


def test_the_box_goes_on_in_the_window_to_edit_frames(user):
    card = unpacked(user, new_pet(user, sheet(user.work / "Bob.png")))
    write(user, card.edit, "Ziggy")
    write(user, card.species.lineEdit(), "Lemur")
    user.click(card, "Edit frames ↗")
    page = user.hub.page["add"]
    assert page.isVisible() and page.manager.isVisible()
    user.click(page.manager, "Done")
    user.click(page, "Add to shop")
    assert user.shop.species_of("ziggy") == "lemur" and "ziggy" in user.panel.cards


def test_size_paws_and_the_window_agree(user):
    panel = pop_up(user)
    was = user.stage.windows["biscuit"][0].width()
    user.click(panel, "Large")
    assert user.stage.windows["biscuit"][0].width() > was
    settings = user.window("settings")
    settings.show_section("pets")
    user.wait()
    user.click(settings, "Tiny")
    panel = pop_up(user)
    assert user.button(panel, "Tiny").isChecked() and not user.button(panel, "Large").isChecked()
    user.reopen()
    assert user.button(pop_up(user), "Tiny").isChecked()


def test_chase_only_when_they_arent_calm(user):
    panel = pop_up(user)
    assert not panel.chase.isEnabled() and "CALM PETS DON'T CHASE" in user.reads(panel)
    user.shop.set_pace("playful")
    user.wait()
    was = user.shop.chase
    user.click(panel, "Chase")
    assert user.shop.chase != was
    user.reopen()
    assert user.panel.chase.isChecked() != was


def test_with_many_pets_the_shelves_scroll(user):
    for n in range(12):
        shutil.copytree(user.folder / "dog" / "honey", user.folder / "dog" / f"puppy_{n}")
    user.reopen()
    panel = pop_up(user)
    bar = panel.scroll.verticalScrollBar()
    assert bar.maximum() > 0 and panel.new_slot.visibleRegion().isEmpty()
    bar.setValue(bar.maximum())
    user.wait()
    assert not panel.new_slot.visibleRegion().isEmpty()
    assert user.button(panel, "Everyone out").isVisible()
