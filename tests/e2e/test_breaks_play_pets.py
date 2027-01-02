"""Someone who plays with the pets on their screen: with the mouse, from a pet's menu, from Home and the pet shop."""
import pytest
from test_breaks_play import (NAMES, bubble_of, drag, from_home, go, hearts, less_motion, let_go, let_out, middle, mouse_at, move,
                              press, shows, sub, tap, words)


def does(user, pet, seconds, *anims, what=""):
    """The pet does one of these within so many seconds."""
    seen = set()
    assert go(user, seconds, lambda: seen.add(shows(user, pet).sprite[0]), lambda: seen & set(anims)), \
        f"no {what or anims}, only {seen}"


def asleep(user, pet):
    user.choose(user.menu(pet), "goes home")
    user.shop.set_pets([pet], True)
    go(user, 4)
    user.shop.interact("nap")
    go(user, 5)
    assert shows(user, pet).sprite[0] == "sleep"


# ---------------------------------------------------------------- the mouse
def test_a_click_makes_it_happy(user):
    pets = let_out(user, 2)
    tap(user, pets[0])
    assert "♥" in hearts(user, pets[0]) and not hearts(user, pets[1])


@pytest.mark.parametrize("pause", [0.1, 0.2, 0.3])
def test_four_quick_clicks_and_it_runs_off(user, pause):
    """However it took the first ones: it may well be in the middle of a hop at the fourth."""
    pet, = let_out(user, 1)
    for _ in range(5):
        for _ in range(4):
            tap(user, pet)
            go(user, pause)
        does(user, pet, 3, "run", what="running off")
        go(user, 12)


def test_with_less_motion_four_clicks_do_not_make_it_run(user):
    less_motion(user)
    pet, = let_out(user, 1)
    x, seen = middle(user, pet), set()
    for _ in range(4):
        tap(user, pet)
        go(user, 0.2)
    assert "!" in hearts(user, pet)
    go(user, 20, lambda: seen.add(shows(user, pet).sprite[0]))
    assert middle(user, pet) == x and not seen & {"walk", "run", "jump"}


def test_a_click_wakes_it_up_and_it_stretches(user):
    pet, = let_out(user, 1)
    asleep(user, pet)
    tap(user, pet)
    assert "!" in hearts(user, pet)
    does(user, pet, 4, "stretch")


def test_the_mouse_resting_on_it_makes_it_purr(user):
    pet, = let_out(user, 1)
    user.choose(user.menu(pet), "Play", "Play")
    x, y, w, h = shows(user, pet).window
    mouse_at(user, x + w / 2, y + h * 0.75)
    assert go(user, 10, until=lambda: "♥" in hearts(user, pet))


def test_picked_up_it_follows_the_hand_and_falls_when_let_go(user):
    pet, = let_out(user, 1)
    w = user.stage.windows[pet][0]
    floor = w.y()
    at = w.mapToGlobal(w.rect().center())
    press(w, at.x(), at.y())
    for i in range(1, 20):
        move(user, w, 200 + 10 * i, 300)
        go(user, 0.03)
    go(user, 1)  # the hand is still
    assert abs(middle(user, pet) - 390) < 3 and w.y() < floor - 100
    let_go(w, 390, 300)
    go(user, 2)
    assert w.y() == floor and abs(middle(user, pet) - 390) < 60


def test_thrown_it_flies(user):
    pet, = let_out(user, 1)
    w = user.stage.windows[pet][0]
    way = 1 if middle(user, pet) < 400 else -1
    drag(user, w, (way * 150, -150))
    start, far = middle(user, pet), []
    go(user, 1.5, lambda: far.append((middle(user, pet) - start) * way))
    assert max(far) > 60
    go(user, 4)
    screen = user.app.primaryScreen().availableGeometry()
    assert screen.left() <= middle(user, pet) <= screen.right()


def test_waving_the_mouse_near_a_playful_pet_makes_it_run_after_it(user):
    user.shop.set_pace("playful")
    pet, = let_out(user, 1)

    def wave(i=[0]):
        i[0] += 1
        x, y, w, h = shows(user, pet).window
        mouse_at(user, x + w / 2 + (150 if i[0] % 6 < 3 else -150), y + h / 2)
    assert go(user, 40, wave, lambda: "!" in hearts(user, pet))


@pytest.mark.parametrize("why", ["calm", "switched off", "less motion", "focus", "breathing"])
def test_waving_the_mouse_means_nothing_to_a_pet_that_should_not_chase(user, why):
    user.shop.set_pace("calm" if why == "calm" else "playful")
    pets = let_out(user, 2)
    if why == "switched off":
        user.panel.show()
        user.click(user.panel.chase)
        user.panel.hide()
    elif why == "less motion":
        less_motion(user)
    elif why == "focus":
        user.choose(user.menu(pets[0]), "Focus for")
    elif why == "breathing":
        user.choose(user.menu(pets[0]), "Take a break", "Breathe with me")
    pet = next(p for p in pets if p != user.shop.tucked)
    go(user, 2)
    seen, n = set(), [0]

    def wave():
        n[0] += 1
        x, y, w, h = shows(user, pet).window
        mouse_at(user, x + w / 2 + (150 if n[0] % 6 < 3 else -150), y + h / 2)
        seen.update(hearts(user, pet))
    go(user, 25, wave)
    assert "!" not in seen


# ---------------------------------------------------------------- its menu
def test_everything_the_guide_says_is_in_a_pets_menu(user):
    pet, = let_out(user, 1)
    menu = user.menu(pet)
    assert "Focus for 25 min" in words(menu) and "Just 5 minutes" in words(menu)
    assert "Open Desktop Pets" in words(menu) and any("goes home" in w for w in words(menu))
    assert {"Remember this…", "Open my list", "Remind me…", "Pin a note…"} <= set(sub(menu, "My list"))
    assert sub(menu, "Take a break") == list(NAMES.values())
    assert sub(menu, "Play") == ["Play", "Throw a ball"]


def test_a_right_click_opens_the_menu_and_esc_closes_it(user):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QContextMenuEvent
    from PySide6.QtTest import QTest
    pet, = let_out(user, 1)
    w = user.stage.windows[pet][0]
    at = w.rect().center()
    user.app.sendEvent(w, QContextMenuEvent(QContextMenuEvent.Mouse, at, w.mapToGlobal(at)))
    menu = user.panel.on_pet
    assert menu.isVisible()
    QTest.keyClick(menu, Qt.Key_Escape)
    user.wait()
    assert not menu.isVisible() and user.shop.out() == [pet]


def test_play_from_its_menu_is_for_that_pet_only(user):
    less_motion(user)  # nobody plays by themselves
    pets = let_out(user, 2)
    user.choose(user.menu(pets[1]), "Play", "Play")
    others = set()
    assert go(user, 5, lambda: others.add(shows(user, pets[0]).sprite[0]), lambda: shows(user, pets[1]).sprite[0] == "play")
    assert "play" not in others


def test_the_window_opens_from_its_menu(user):
    pet, = let_out(user, 1)
    user.hub.hide()
    user.choose(user.menu(pet), "Open Desktop Pets")
    assert user.hub.isVisible()


# ---------------------------------------------------------------- everyone, from Home and the pet shop
@pytest.mark.parametrize("asked, anim", [("Treat", "jump"), ("Play", "play"), ("Nap", "sleep")])
def test_asked_from_home_every_pet_out_does_it(user, asked, anim):
    pets = let_out(user, 3)
    home = from_home(user, "play")
    user.click(next(t for t in home.tiles if t.accessibleName() == asked))
    done = set()
    assert go(user, 8, lambda: done.update(p for p in pets if shows(user, p).sprite[0] == anim), lambda: done == set(pets))


@pytest.mark.parametrize("motion", ["usual", "less motion"])
def test_called_from_home_they_come_to_the_mouse(user, motion):
    if motion != "usual":
        less_motion(user)
    pets = let_out(user, 2)
    home = from_home(user, "play")
    user.click(next(t for t in home.tiles if t.accessibleName() == "Call"))
    mouse_at(user, 400, 700)
    close, seen = set(), set()

    def look():
        seen.update(shows(user, p).sprite[0] for p in pets)
        close.update(p for p in pets if abs(middle(user, p) - 400) < 60)
    assert go(user, 10, look, lambda: close == set(pets))
    if motion != "usual":
        assert "run" not in seen


@pytest.mark.parametrize("asked", ["Call", "Treat", "Play", "Nap"])
def test_asked_from_the_pet_shop_with_everyone_home_one_comes_out_and_does_it(user, asked):
    let_out(user, 0)
    user.panel.show()
    user.click(next(user.panel.pegs.itemAt(i).widget() for i in range(4)
                    if user.panel.pegs.itemAt(i).widget().accessibleName() == asked or user.panel.pegs.itemAt(i).widget().text() == asked))
    pet, = user.shop.out()
    anims = {"Call": ("walk", "run", "play"), "Treat": ("jump",), "Play": ("play",), "Nap": ("sleep",)}[asked]
    does(user, pet, 6, *anims)


def test_a_treat_while_they_focus_then_they_sleep_again(user):
    pets = let_out(user, 2)
    user.choose(user.menu(pets[0]), "Focus for")
    pet, = user.shop.on_screen()
    go(user, 6)
    home = from_home(user, "play")
    user.click(next(t for t in home.tiles if t.accessibleName() == "Treat"))
    assert "♥" in hearts(user, pet)
    go(user, 30)
    assert shows(user, pet).sprite[0] == "sleep"


@pytest.mark.parametrize("asked, sign", [("Treat", {"♥"}), ("Play", {"play"}), ("Nap", {"sleep"}), ("Call", {"walk", "run"})])
def test_asked_at_once_pets_still_dropping_in_do_it_too(user, asked, sign):
    """They click Everyone out, then ask for something: the pets are still in the air."""
    let_out(user, 0)
    home = from_home(user, "play")
    mouse_at(user, 5, 5)
    user.click(home, "Everyone out")
    user.click(next(t for t in home.tiles if t.accessibleName() == asked))
    pets, done = user.shop.out(), set()
    go(user, 6, lambda: done.update(p for p in pets if sign & {shows(user, p).sprite[0], *hearts(user, p)}), lambda: done == set(pets))
    assert done == set(pets)


# ---------------------------------------------------------------- pace and less motion, by themselves
def test_calm_pets_never_run_or_hop_by_themselves(user):
    pets, seen = let_out(user, 3), set()
    go(user, 120, lambda: seen.update(shows(user, p).sprite[0] for p in pets))
    assert not seen & {"run", "jump"} and "walk" in seen


def test_playful_pets_dash_about(user):
    user.shop.set_pace("playful")
    pets, seen = let_out(user, 3), set()
    assert go(user, 240, lambda: seen.update(shows(user, p).sprite[0] for p in pets), lambda: "run" in seen)


def test_with_less_motion_they_keep_their_place_and_do_not_drop_in(user):
    less_motion(user)
    user.shop.set_pace("playful")
    user.shop.set_all(False)
    user.shop.set_all(True)
    pets = user.shop.out()
    places, seen = {p: shows(user, p).window for p in pets}, set()
    go(user, 60, lambda: seen.update(shows(user, p).sprite[0] for p in pets))
    assert {p: shows(user, p).window for p in pets} == places
    assert not seen & {"run", "jump", "walk"} and len(seen) > 1


# ---------------------------------------------------------------- bubbles
def test_a_bubble_fades_by_itself(user, monkeypatch):
    import bubble
    monkeypatch.setattr(bubble, "LASTS", 0.1)
    pet, = let_out(user, 1)
    mouse_at(user, 5, 5)
    user.choose(user.menu(pet), "Play", "Throw a ball")
    assert user.bubble()
    user.until(lambda: not user.bubble(), "the bubble to fade", 4)


def test_a_click_on_a_bubble_closes_it(user):
    pet, = let_out(user, 1)
    user.choose(user.menu(pet), "Play", "Throw a ball")
    user.click(user.stage.bubble)
    assert not user.bubble()


def test_a_bubble_follows_its_pet_and_never_takes_the_keyboard(user):
    from PySide6.QtCore import Qt
    pet, = let_out(user, 1)
    user.choose(user.menu(pet), "Play", "Throw a ball")
    b, w = user.stage.bubble, user.stage.windows[pet][0]
    assert bubble_of(user) == pet and b.windowFlags() & Qt.WindowDoesNotAcceptFocus
    x = middle(user, pet)
    drag(user, w, (200 if x < 400 else -200, -100))
    assert abs((b.x() + b.width() / 2) - middle(user, pet)) < 40 or b.x() <= 5 or b.geometry().right() >= 795
    user.choose(user.menu(pet), "goes home")
    assert not b.isVisible()
