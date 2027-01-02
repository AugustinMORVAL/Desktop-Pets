"""The first minute with the app."""


def test_someone_new_finds_their_pets_and_the_window(user):
    out = user.shop.out()
    assert out and set(user.stage.windows) == set(out)
    home = user.window("home")
    assert "What do you need right now?" in user.reads(home)


def test_a_pet_goes_home_from_its_own_menu(user):
    pet = user.shop.out()[0]
    menu = user.menu(pet)
    user.choose(menu, "goes home")
    assert pet not in user.shop.out() and pet not in user.stage.windows


def test_every_page_opens(user):
    for page in user.hub.page:
        assert user.window(page).isVisible(), page


def test_the_same_pets_are_out_after_a_restart(user):
    before = set(user.shop.out())
    user.choose(user.menu(sorted(before)[0]), "goes home")
    user.reopen()
    assert set(user.shop.out()) == before - {sorted(before)[0]} == set(user.stage.windows)
