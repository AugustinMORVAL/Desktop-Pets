"""The Pets page, and the card of a pet."""
from pets_families import card_of, frames_of, in_sight, key, pop_up, write
from PySide6.QtCore import Qt


def test_every_pet_is_under_its_species(user):
    page = user.window("pets")
    said = user.reads(page)
    for species in ("Dog", "Cat", "Red Panda", "Snake"):
        assert species in said
    assert set(page.rows) == set(user.shop.names()) and len(page.rows) == 11
    assert "11 pets  ·  1 out on screen" in said


def test_a_switch_lets_a_pet_out_and_brings_it_home(user):
    page = user.window("pets")
    user.click(page, "Honey out on screen")
    assert "honey" in user.stage.windows and "Out on screen" in user.reads(page.rows["honey"])
    user.click(page, "Honey out on screen")
    assert "honey" not in user.stage.windows and "At home" in user.reads(page.rows["honey"])


def test_everyone_out_then_all_home_twice(user):
    page = user.window("pets")
    for _ in range(2):
        user.click(page, "Everyone out")
    assert len(user.stage.windows) == 11
    for _ in range(2):
        user.click(page, "All home")
    assert not user.stage.windows and "0 out on screen" in user.reads(page)
    user.reopen()
    assert not user.shop.out()


def test_a_card_shows_each_animation_then_all_of_them(user):
    card = card_of(user, "honey")
    for words in ("Idle", "Walk", "Run", "Sit", "Sleep", "Jump", "Play", "Stretch"):
        user.click(card, words)
        assert card.show_.showcase.strip.toImage() in [user.hub.look("honey", words.lower(), i, 160).toImage() for i in range(6)]
    user.click(card, "See them all at once")
    assert card.show_.sheet.isVisible() and "Sleep" not in user.reads(card)
    user.click(card, "See one at a time")
    assert "Sleep" in user.reads(card)
    user.click(card, "Close")
    assert user.hub.card is None


def test_a_pet_that_came_with_the_app_cant_be_shared(user):
    card = card_of(user, "honey")
    assert "Came with the app" in user.reads(card)
    assert "Share" not in [b.text() for b in user.buttons(card)]


def test_the_keyboard_alone_opens_a_card_and_closes_it(user):
    row = user.window("pets").rows["kuma"]
    key(user, row, Qt.Key_Return)
    card = user.hub.card
    assert card.title == "Kuma"
    key(user, card, Qt.Key_Escape)
    assert user.hub.card is None


def test_a_name_and_a_bio_are_kept_after_a_restart(user):
    card = card_of(user, "honey")
    user.click(card, "Edit")
    write(user, card.name, "Mimi Rose")
    card.edits["text"].setText("<b>é🐾</b> " + "a" * 300)
    write(user, card.edits["likes"], "naps & socks", enter=True)
    said = user.reads(card)
    assert "Mimi Rose" in said and "<b>é🐾</b>" in said and "Favourite thing: naps & socks" in said
    assert "mimi_rose" in user.window("pets").rows
    user.click(card, "Close")
    user.reopen()
    card = card_of(user, "mimi_rose")
    assert "Favourite thing: naps & socks" in user.reads(card) and "Dog" in user.reads(card)


def test_names_that_cant_be(user):
    card = card_of(user, "honey")
    user.click(card, "Edit")
    for name, why in (("Kuma", "already a pet called Kuma"), ("", "Give your pet a name"), ("🐾", "Give your pet a name")):
        write(user, card.name, "")
        card.name.setText(name)
        user.click(card, "Save")
        assert why in user.reads(card) and card.editing
    assert "honey" in user.shop.names()


def test_changing_their_mind_while_editing(user):
    card = card_of(user, "honey")
    user.click(card, "Edit")
    write(user, card.name, "Someone else")
    key(user, card.name, Qt.Key_Escape)
    assert user.hub.card is card and "Came with the app" in user.reads(card) and "honey" in user.shop.names()
    user.click(card, "Edit")
    assert card.name.text() == "Honey"
    user.click(card, "Cancel")
    assert "honey" in user.shop.names()


def test_an_endless_name_is_no_trouble(user):
    """300 letters, held down by a cat: the pet has a name, and every page still fits."""
    card = card_of(user, "honey")
    user.click(card, "Edit")
    card.name.setText("a" * 300)
    user.click(card, "Save")
    assert not user.errors and "honey" not in user.shop.names()
    assert in_sight(user.button(card, "Close"), card)
    user.click(card, "Close")
    pet = next(p for p in user.shop.names() if p.startswith("aaa"))
    assert in_sight(user.window("pets").rows[pet].switch, user.hub)
    user.reopen()
    assert pet in user.shop.names()


def test_a_name_windows_keeps_for_itself(user):
    card = card_of(user, "honey")
    user.click(card, "Edit")
    write(user, card.name, "Aux", enter=True)
    user.click(card, "Close")
    user.reopen()
    assert "aux" in user.window("pets").rows and user.shop.species_of("aux") == "dog"


def test_removing_a_pet_asks_first(user):
    card = card_of(user, "biscuit")  # it is out
    user.click(card, "Edit")
    user.click(card, "Remove…")
    assert "biscuit" in user.shop.names() and "Remove Biscuit?" in user.reads(card)
    user.click(card, "Remove Biscuit?")
    assert user.hub.card is None and "biscuit" not in user.stage.windows and "biscuit" not in user.window("pets").rows
    user.reopen()
    assert "biscuit" not in user.shop.names()


def test_a_pet_that_cant_go_to_the_trash_stays_and_asks_again(user):
    user.panel.catalogue.trash = lambda folder: False
    card = card_of(user, "biscuit")
    user.click(card, "Edit")
    user.click(card, "Remove…")
    user.click(card, "Remove Biscuit?")
    assert "Couldn't move Biscuit to the Trash." in user.reads(card)
    user.panel.catalogue.trash = lambda folder: True
    user.click(card.remove_btn)
    assert "biscuit" in user.window("pets").rows, "one click was enough"


def test_everyone_removed(user):
    """No pet left at all: the pages and the pet shop say what to do, also after a restart."""
    for pet in user.shop.names():
        card = card_of(user, pet)
        user.click(card, "Edit")
        user.click(card, "Remove…")
        user.click(card.remove_btn)
    for again in (False, True):
        if again:
            user.reopen()
        assert "No pets yet" in user.reads(user.window("pets"))
        for page in ("home", "families", "add"):
            assert user.window(page).isVisible()
        pop_up(user).hide()


def test_renamed_or_removed_from_the_pet_shop_while_its_card_is_open(user):
    """The card, and the frame editor over it, go away with the pet."""
    frames = frames_of(user, "honey")
    assert frames.isVisible()
    assert user.panel.rename_pet("honey", "Miel") is None  # what its right-click card does
    user.wait(200)
    assert user.hub.card is None and "miel" in user.window("pets").rows
    frames_of(user, "kuma")
    user.panel.remove_pet("kuma")
    user.wait(200)
    assert user.hub.card is None and "kuma" not in user.window("pets").rows


def test_renaming_a_pet_during_a_focus(user):
    user.hub.focus.start(25)
    asleep = user.hub.focus.pet
    card = card_of(user, asleep)
    user.click(card, "Edit")
    write(user, card.name, "Dormeur", enter=True)
    assert user.panel.cushion.isVisible() and user.hub.focus.pet in user.shop.names()
    assert "Dormeur" in user.reads(user.window("pets"))
