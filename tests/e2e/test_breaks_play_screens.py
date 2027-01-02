"""Pets on a desk with two screens, the one on the right not as tall, and what happens when it is unplugged."""
import os
from pathlib import Path

if "E2E_INSIDE" in os.environ:  # in a test's own process, before the app starts; relative: "C:" would end Qt's option
    os.environ["QT_QPA_PLATFORM"] = f"offscreen:configfile={os.path.relpath(Path(__file__).with_name('two_screens.json'))}"

from test_breaks_play import back, ball, bubble_of, drag, go, let_out, middle, mouse_at, shows, tap


def feet(user, pet):
    _, y, _, h = shows(user, pet).window
    return y + h


def over_there(user, pet):
    """They drag the pet to the middle of the screen on the right, and let go."""
    w = user.stage.windows[pet][0]
    at = w.mapToGlobal(w.rect().center())
    drag(user, w, (1600 - at.x(), 200 - at.y()), steps=40)
    go(user, 4)
    assert 1000 < middle(user, pet) < 2200


def unplug(user, monkeypatch):
    """The screen on the right goes away."""
    main, side = user.app.screens()

    class Left:
        screens = staticmethod(lambda: [main])
        primaryScreen = staticmethod(lambda: main)
    monkeypatch.setattr(user.pets, "QGuiApplication", Left)
    user.app.screenRemoved.emit(side)


def test_a_pet_dropped_on_the_other_screen_stands_on_its_floor(user):
    pet, = let_out(user, 1)
    left = feet(user, pet)
    over_there(user, pet)
    assert abs(left - feet(user, pet) - 200) < 5  # that screen is 200 less tall


def test_on_the_other_screen_its_bubble_and_its_break_stay_there(user):
    pet, = let_out(user, 1)
    over_there(user, pet)
    x, places = middle(user, pet), []
    user.choose(user.menu(pet), "Take a break", "Look away")
    go(user, 2)
    assert bubble_of(user) == pet and user.stage.bubble.x() >= 1000
    assert go(user, 40, lambda: places.append(middle(user, pet)), lambda: not user.panel.exercises.pet)
    assert min(places) > 1000 and abs(middle(user, pet) - x) < 15


def test_called_from_the_other_screen_it_comes(user):
    pet, = let_out(user, 1)
    over_there(user, pet)
    mouse_at(user, 500, 700)
    for _ in range(3):  # a chase has an end; whoever is far may be called again
        user.shop.interact("call")
        if go(user, 12, until=lambda: abs(middle(user, pet) - 500) < 60):
            return
    raise AssertionError(f"it is still at {middle(user, pet)}")


def test_its_screen_is_unplugged_the_pet_comes_back(user, monkeypatch):
    pet, = let_out(user, 1)
    floor = feet(user, pet)
    over_there(user, pet)
    unplug(user, monkeypatch)
    go(user, 4)
    x, _, w, _ = shows(user, pet).window
    assert 0 <= middle(user, pet) <= 1000 and x < 1000 and abs(feet(user, pet) - floor) < 5
    tap(user, pet)
    assert "♥" in {p.text for p in shows(user, pet).particles}


def test_unplugged_in_the_middle_of_a_break_it_still_ends(user, monkeypatch):
    pet, = let_out(user, 1)
    over_there(user, pet)
    user.choose(user.menu(pet), "Take a break", "Look away")
    go(user, 8)
    unplug(user, monkeypatch)
    assert go(user, 60, until=lambda: not user.panel.exercises.pet)
    assert "I'm back" in user.bubble() and 0 <= middle(user, pet) <= 1000


def test_a_ball_thrown_to_the_other_screen_and_one_unplugged(user, monkeypatch):
    pet, = let_out(user, 1)
    user.choose(user.menu(pet), "Play", "Throw a ball")
    go(user, 2)
    at = ball(user).geometry().center()
    drag(user, ball(user), (1700 - at.x(), 300 - at.y()), steps=40)
    assert back(user, 90)[0][-1] == "rest"
    drag(user, ball(user), (1700 - ball(user).x(), 300 - ball(user).y()), steps=40)
    unplug(user, monkeypatch)
    assert back(user, 90)[0][-1] == "rest"
    go(user, 1)
    assert ball(user).geometry().center().x() <= 1000 and ball(user).y() < 800
