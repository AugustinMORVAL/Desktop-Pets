"""Someone who takes a break with a pet between two tasks, or throws it a ball."""
import pytest

NAMES = {"breathe": "Breathe with me", "stretch": "Stretch with me", "look_away": "Look away"}


# ---------------------------------------------------------------- helpers, also for test_breaks_play_pets.py and _screens.py
class Quick:
    """The pets' clock, for a time that goes by at once."""

    def __init__(self, ms):
        self.ms = ms

    def restart(self):
        return self.ms

    start = restart


def go(user, seconds, each=lambda: None, until=lambda: False, ms=33):
    """The pets live on for so long, in no time. each(): called at every moment. True as soon as until() is."""
    clock = user.pets.ticker()
    real, clock.clock = clock.clock, Quick(ms)
    try:
        for _ in range(round(seconds * 1000 / ms)):
            clock.tick()
            each()
            if until():
                return True
        return False
    finally:
        clock.clock = real
        real.start()
        user.wait(1)


def let_out(user, n):
    """The first n pets are out, on the ground, and the others home."""
    user.shop.set_all(False)
    user.shop.set_pets(user.shop.names()[:n], True)
    go(user, 4)
    return user.shop.out()


def shows(user, pet):
    """What is drawn of a pet right now: a pet_life.Frame."""
    return user.stage.windows[pet][0].frame


def middle(user, pet):
    x, _, w, _ = shows(user, pet).window
    return x + w // 2


def hearts(user, pet):
    return {p.text for p in shows(user, pet).particles}


def bubble_of(user):
    """The name of the pet that is speaking, or None."""
    b = user.stage.bubble
    return next((p for p, (w, *_) in user.stage.windows.items() if b.isVisible() and b.over is w), None)


def mouse_at(user, x, y):
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QCursor
    QCursor.setPos(QPoint(round(x), round(y)))
    user.wait(1)


def press(widget, x, y):
    """The mouse button goes down on a widget, by its place on the screen."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    QTest.mousePress(widget, Qt.LeftButton, pos=widget.mapFromGlobal(QPoint(round(x), round(y))))


def move(user, widget, x, y):
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    at = QPointF(round(x), round(y))
    mouse_at(user, x, y)
    e = QMouseEvent(QMouseEvent.MouseMove, QPointF(widget.mapFromGlobal(QPoint(round(x), round(y)))), at,
                    Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
    user.app.sendEvent(widget, e)


def let_go(widget, x, y):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    QTest.mouseRelease(widget, Qt.LeftButton, pos=widget.mapFromGlobal(QPoint(round(x), round(y))))


def drag(user, widget, by, steps=6):
    """Takes a widget by its middle, and lets go of it (dx, dy) further, the hand still moving."""
    start = widget.mapToGlobal(widget.rect().center())
    x, y = start.x(), start.y()
    mouse_at(user, x, y)
    press(widget, x, y)
    for i in range(1, steps + 1):
        move(user, widget, x + by[0] * i / steps, y + by[1] * i / steps)
        go(user, 0.02, ms=20)
    let_go(widget, x + by[0], y + by[1])


def tap(user, pet):
    """A click on a pet, where it is now."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    w = user.stage.windows[pet][0]
    QTest.mouseClick(w, Qt.LeftButton, pos=w.rect().center())


def from_home(user, need):
    """Home, with one of its tiles open."""
    home = user.window("home")
    if not home.choices[need].isVisible():
        user.click(home.needs[need])
    return home


def words(menu):
    return [a.text() for a in menu.actions() if a.isVisible() and not a.isSeparator()]


def sub(menu, name):
    """The entries under one of a menu's entries."""
    return words(next(a.menu() for a in menu.actions() if a.text() == name))


def less_motion(user):
    """Their computer asks for less motion, from now on."""
    user.shop.set_reduced(True)


def to_the_end(user, kind="", seconds=80):
    """An exercise goes on to its end; everything that was said meanwhile, in order."""
    said = []

    def hear():
        if user.bubble() and said[-1:] != [user.bubble()]:
            said.append(user.bubble())
    assert go(user, seconds, hear, lambda: not user.panel.exercises.pet), f"{kind} never ended"
    hear()
    return said


# ---------------------------------------------------------------- take a break
@pytest.mark.parametrize("kind", NAMES)
def test_a_pet_does_the_exercise_picked_from_its_menu(user, kind):
    """That very pet does it, the others keep their place, and it ends with a kind word."""
    user.shop.set_pace("playful")
    pets = let_out(user, 3)
    user.choose(user.menu(pets[1]), "Take a break", NAMES[kind])
    assert user.panel.exercises.pet == pets[1]
    go(user, 0.5)
    places = {p: middle(user, p) for p in (pets[0], pets[2])}
    speakers = set()
    said = []

    def look():
        speakers.add(bubble_of(user))
        if user.bubble() and said[-1:] != [user.bubble()]:
            said.append(user.bubble())
    assert go(user, 80, look, lambda: not user.panel.exercises.pet)
    look()
    assert speakers <= {pets[1], None}
    assert {p: middle(user, p) for p in places} == places
    assert ("Well done" in said[-1]) or ("nice rest" in said[-1]), said


def test_breathing_the_bubble_says_when_and_lasts_about_a_minute(user):
    pet, = let_out(user, 1)
    user.choose(user.menu(pet), "Take a break", "Breathe with me")
    said = to_the_end(user)
    assert said[:4] == ["Breathe out…", "Breathe in…", "…a little more", "…and slowly out"]
    assert said.count("Breathe in…") == 6


def test_stretching_proposes_four_easy_ones(user):
    pet, = let_out(user, 1)
    user.choose(user.menu(pet), "Take a break", "Stretch with me")
    said = to_the_end(user)
    assert [any(w in line for line in said) for w in ("shoulders", "head", "hands", "Reach")] == [True] * 4
    assert "good stretch" in said[-1]


def test_looking_away_the_pet_goes_to_the_edge_and_comes_back(user):
    """And its bubble waits until the mouse moves: there is no sound."""
    pet, = let_out(user, 1)
    home = middle(user, pet)
    mouse_at(user, 30, 30)
    user.choose(user.menu(pet), "Take a break", "Look away")
    places = []
    assert go(user, 40, lambda: places.append(middle(user, pet)), lambda: not user.panel.exercises.pet)
    screen = user.app.primaryScreen().availableGeometry()
    wide = shows(user, pet).window[2]
    assert min(places) < screen.left() + wide or max(places) > screen.right() - wide
    assert abs(middle(user, pet) - home) < 15
    assert "I'm back" in user.bubble()
    bubble = user.stage.bubble
    for _ in range(40):  # 20 s, and more
        bubble.wait.timeout.emit()
        assert bubble.windowOpacity() == 1 and bubble.isVisible()
    mouse_at(user, 60, 60)
    bubble.wait.timeout.emit()  # seen: a little longer to read it
    bubble.wait.timeout.emit()
    user.until(lambda: not bubble.isVisible(), "the bubble to fade")


def test_with_less_motion_the_pet_looks_away_on_the_spot(user):
    less_motion(user)
    pet, = let_out(user, 1)
    x, drawn = middle(user, pet), set()
    user.choose(user.menu(pet), "Take a break", "Look away")
    assert go(user, 40, lambda: (drawn.add(shows(user, pet).sprite[0]), drawn.add(middle(user, pet))),
              lambda: not user.panel.exercises.pet)
    assert x in drawn and not any(isinstance(d, int) and d != x for d in drawn)
    assert "sleep" in drawn and "stretch" in drawn and not drawn & {"walk", "run", "jump"}
    assert "I'm back" in user.bubble()


@pytest.mark.parametrize("kind", NAMES)
def test_a_click_on_the_pet_stops_it_and_it_counts(user, kind):
    pet, = let_out(user, 1)
    user.choose(user.menu(pet), "Take a break", NAMES[kind])
    go(user, 3)
    tap(user, pet)
    assert not user.panel.exercises.pet and "That was good" in user.bubble()
    assert "Take a break" in words(user.menu(pet))


def test_a_break_from_home_and_stop_where_it_started(user):
    let_out(user, 1)
    home = from_home(user, "break")
    user.click(home.starts["stretch"])
    assert "Stretch with me" in user.reads(home) and "is stretching with you" in user.reads(home)
    assert not home.needs["break"].isEnabled() and not home.choices["break"].isVisible()
    user.click(home, "Stop")
    assert "is stretching" not in user.reads(home) and "Every little stretch counts" in user.bubble()
    user.click(from_home(user, "break").starts["breathe"])  # and again
    assert user.panel.exercises.pet


def test_a_break_from_home_with_the_keyboard_only(user):
    """Tab to a tile and Space; then the focus is on Stop."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    let_out(user, 1)
    home = user.window("home")
    home.needs["break"].setFocus(Qt.TabFocusReason)
    QTest.keyClick(user.hub.focusWidget(), Qt.Key_Space)
    user.wait()
    for _ in range(10):
        if user.hub.focusWidget() is home.starts["breathe"]:
            break
        QTest.keyClick(user.hub.focusWidget(), Qt.Key_Tab)
    QTest.keyClick(user.hub.focusWidget(), Qt.Key_Space)
    user.wait()
    assert user.panel.exercises.pet
    assert user.hub.focusWidget() is home.exercising.btn
    QTest.keyClick(user.hub.focusWidget(), Qt.Key_Space)
    user.wait()
    assert not user.panel.exercises.pet


def test_a_break_from_the_pet_shop(user):
    pets = let_out(user, 2)
    user.panel.show()
    user.click(user.panel, "Take a break")
    assert words(user.panel.breaks) == list(NAMES.values())
    user.panel.breaks.actions()[0].trigger()
    user.panel.breaks.close()
    user.wait()
    assert user.panel.exercises.pet in pets and not user.panel.isVisible()
    user.panel.show()
    user.click(user.panel, "Stop the exercise")
    assert "Every breath counts" in user.bubble()


def test_with_everyone_home_a_pet_comes_out_for_the_break(user):
    let_out(user, 0)
    user.click(from_home(user, "break").starts["breathe"])
    pet, = user.shop.out()
    assert user.panel.exercises.pet == pet
    assert go(user, 2, until=lambda: bubble_of(user) == pet) and user.bubble() == "Breathe out…"


def test_a_break_with_no_pet_at_all(user):
    for p in list(user.shop.names()):
        user.shop.remove(p)
    home = from_home(user, "break")
    assert "Add a pet first." in user.reads(home) and not home.starts["breathe"].isEnabled()
    play = from_home(user, "play")
    assert not user.button(play, "Throw").isEnabled() and not any(t.isEnabled() for t in play.tiles)


def test_stop_is_in_the_pets_menu_during_an_exercise(user):
    pets = let_out(user, 2)
    user.choose(user.menu(pets[0]), "Take a break", "Breathe with me")
    go(user, 1)
    menu = user.menu(pets[1])  # any pet's
    assert "Take a break" not in words(menu)
    user.choose(menu, "Stop the exercise")
    assert not user.panel.exercises.pet and bubble_of(user) == pets[0]


@pytest.mark.parametrize("kind", NAMES)
def test_a_break_during_a_focus_then_the_pet_sleeps_again(user, kind):
    pets = let_out(user, 3)
    user.choose(user.menu(pets[0]), "Focus for")
    pet = next(p for p in pets if p != user.panel.focus.pet)
    user.choose(user.menu(pet), "Take a break", NAMES[kind])
    said = to_the_end(user)
    assert len(said) >= 2 and user.panel.focus.state == "focus"
    go(user, 15)
    assert shows(user, pet).sprite[0] == "sleep"


@pytest.mark.parametrize("on_cushion", [0, 1])
def test_a_focus_started_in_the_middle_of_a_break(user, on_cushion, monkeypatch):
    """The break goes on, unless its pet is the one that goes to sleep on the cushion."""
    pets = let_out(user, 2)
    monkeypatch.setattr(user.panel.focus, "rng", type("Picks", (), {"choice": lambda self, among: among[on_cushion]})())
    user.choose(user.menu(pets[0]), "Take a break", "Breathe with me")
    go(user, 3)
    user.choose(user.menu(pets[1]), "Focus for")
    if on_cushion == 0:
        assert not user.panel.exercises.pet and "Every breath counts" in user.bubble()
    else:
        assert "whole minute" in to_the_end(user)[-1]


def test_the_only_pet_is_on_the_cushion_no_break_until_it_wakes(user):
    pet = user.shop.names()[0]
    for p in user.shop.names()[1:]:
        user.shop.remove(p)
    let_out(user, 1)
    user.choose(user.menu(pet), "Focus for")
    home = from_home(user, "break")
    assert "Your pet is asleep on the cushion." in user.reads(home) and not home.starts["breathe"].isEnabled()
    user.panel.focus.stop()
    user.wait()
    assert home.starts["breathe"].isEnabled()


def test_from_the_trays_menu_with_everyone_home_one_comes_out(user):
    """On Windows; the same entries as in a pet's menu, for whoever is out."""
    from PySide6.QtWidgets import QMenu
    let_out(user, 0)
    menu = user.panel.on_pet = QMenu()
    user.pets.fill_menu(menu, user.panel)
    user.choose(menu, "Take a break", "Breathe with me")
    assert user.shop.out() == [user.panel.exercises.pet]


def test_sent_home_in_the_middle_the_break_is_over(user):
    pets = let_out(user, 2)
    user.choose(user.menu(pets[0]), "Take a break", "Stretch with me")
    go(user, 3)
    user.choose(user.menu(pets[0]), "goes home")
    assert not user.panel.exercises.pet and user.bubble() == ""
    assert "Take a break" in words(user.menu(pets[1]))
    go(user, 60)


def test_picked_up_in_the_middle_the_break_is_over(user):
    pet, = let_out(user, 1)
    user.choose(user.menu(pet), "Take a break", "Breathe with me")
    go(user, 3)
    drag(user, user.stage.windows[pet][0], (60, -120))
    assert not user.panel.exercises.pet and "Every breath counts" in user.bubble()
    go(user, 3)


def test_renamed_in_the_middle_the_break_is_over(user):
    pet, = let_out(user, 1)
    user.choose(user.menu(pet), "Take a break", "Breathe with me")
    go(user, 3)
    user.panel.rename_pet(pet, "Zoé")
    user.wait()
    assert not user.panel.exercises.pet
    assert "Take a break" in words(user.menu(user.shop.out()[0]))


def test_changing_their_mind_another_exercise_takes_over(user):
    """From the shop's Stop, then another; only the new one goes on."""
    pet, = let_out(user, 1)
    user.choose(user.menu(pet), "Take a break", "Breathe with me")
    go(user, 3)
    user.choose(user.menu(pet), "Stop the exercise")
    user.choose(user.menu(pet), "Take a break", "Stretch with me")
    assert go(user, 2, until=lambda: "Let's stretch" in user.bubble())
    assert not any("reath" in line for line in to_the_end(user))


def test_quit_in_the_middle_of_a_break(user):
    pet, = let_out(user, 1)
    user.choose(user.menu(pet), "Take a break", "Breathe with me")
    go(user, 3)
    user.reopen()
    assert user.shop.out() == [pet] and "Take a break" in words(user.menu(pet))
    assert "is breathing" not in user.reads(user.window("home"))


# ---------------------------------------------------------------- throw a ball
def back(user, seconds=60):
    """The ball is thrown: until it is back on the ground. Everything it went through, the pet's pictures, and who had it."""
    states, drawn, who = [], set(), set()

    def look():
        ball = user.panel.fetch.ball
        if ball and states[-1:] != [ball.state]:
            states.append(ball.state)
        if ball and ball.state == "carried":
            who.add(user.panel.fetch.pet)
            drawn.add(shows(user, user.panel.fetch.pet).sprite[0])
    look()
    assert go(user, seconds, look, lambda: states[-1:] == ["rest"]), states
    return states, drawn, who


def ball(user):
    return user.panel.ball


def test_the_pet_asked_brings_the_ball_back(user):
    """Even if another one is nearer."""
    pets = let_out(user, 3)
    user.choose(user.menu(pets[2]), "Play", "Throw a ball")
    assert ball(user).isVisible() and "Drag the ball" in user.bubble() and bubble_of(user) == pets[2]
    go(user, 2)
    user.click(ball(user))
    states, _, who = back(user)
    assert states == ["thrown", "carried", "rest"] and who == {pets[2]}
    assert "♥" in hearts(user, pets[2])


def test_throwing_from_another_pets_menu_that_one_fetches(user):
    """The ball is out already, and it is this pet they ask now."""
    pets = let_out(user, 3)
    user.choose(user.menu(pets[2]), "Play", "Throw a ball")
    go(user, 2)
    user.choose(user.menu(pets[0]), "Play", "Throw the ball")
    assert back(user)[2] == {pets[0]}


def test_thrown_from_home_the_nearest_pet_fetches_it(user):
    pets = let_out(user, 3)
    home = from_home(user, "play")
    user.click(home, "Throw")
    go(user, 2)
    at = ball(user).geometry().center().x()
    near = min(pets, key=lambda p: abs(middle(user, p) - at))
    user.click(home, "Throw")
    assert back(user)[2] == {near}


def test_dragged_the_ball_flies_and_comes_back_where_it_was_thrown_from(user):
    pet, = let_out(user, 1)
    user.choose(user.menu(pet), "Play", "Throw a ball")
    go(user, 2)
    way = 1 if ball(user).x() < 400 else -1
    drag(user, ball(user), (way * 120, -80))
    start = ball(user).geometry().center().x()
    far = []
    assert user.panel.fetch.ball.state == "thrown"
    assert go(user, 60, lambda: far.append(abs(ball(user).geometry().center().x() - start)),
              lambda: user.panel.fetch.ball.state == "rest")
    assert max(far) > 40
    go(user, 2)
    assert abs(ball(user).geometry().center().x() - start) < 60


def test_put_away_from_the_menu_or_with_a_right_click(user):
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QContextMenuEvent
    pet, = let_out(user, 1)
    user.choose(user.menu(pet), "Play", "Throw a ball")
    assert sub(user.menu(pet), "Play") == ["Play", "Throw the ball", "Put the ball away"]
    user.choose(user.menu(pet), "Play", "Put the ball away")
    assert not ball(user).isVisible()
    user.choose(user.menu(pet), "Play", "Throw a ball")
    user.app.sendEvent(ball(user), QContextMenuEvent(QContextMenuEvent.Mouse, QPoint(3, 3), ball(user).mapToGlobal(QPoint(3, 3))))
    assert not ball(user).isVisible()
    go(user, 3)


def test_left_alone_for_a_minute_it_leaves(user):
    pet, = let_out(user, 1)
    user.choose(user.menu(pet), "Play", "Throw a ball")
    go(user, 50)
    assert ball(user).isVisible()
    go(user, 15)
    assert not ball(user).isVisible() and sub(user.menu(pet), "Play") == ["Play", "Throw a ball"]


def test_a_ball_from_home_with_everyone_home(user):
    let_out(user, 0)
    home = from_home(user, "play")
    user.click(home, "Throw")
    assert len(user.shop.out()) == 1 and ball(user).isVisible()
    user.click(home, "Throw")
    back(user)
    user.click(home, "Put away")
    assert not ball(user).isVisible()
    assert not [b for b in user.buttons(home) if b.text() == "Put away"]


def test_a_ball_from_the_pet_shop(user):
    let_out(user, 1)
    user.panel.show()
    user.click(user.panel.fetch_btn)
    assert ball(user).isVisible() and not user.panel.isVisible()
    user.panel.show()
    user.click(user.panel.fetch_btn)
    assert words(user.panel.asking) == ["Throw the ball", "Put the ball away"]
    user.panel.asking.actions()[1].trigger()
    user.panel.asking.close()
    assert not ball(user).isVisible()


@pytest.mark.parametrize("calm", ["calm", "less motion"])
def test_a_calm_pet_trots_and_with_less_motion_it_walks(user, calm):
    user.shop.set_pace("calm" if calm == "calm" else "playful")
    if calm != "calm":
        less_motion(user)
    pet, = let_out(user, 1)
    user.choose(user.menu(pet), "Play", "Throw a ball")
    go(user, 3)
    floor, top, drawn = ball(user).y(), [], set()
    user.click(ball(user))

    def look():
        drawn.add(shows(user, pet).sprite[0])
        if user.panel.fetch.ball.state == "thrown":
            top.append(ball(user).y())
    assert go(user, 60, look, lambda: user.panel.fetch.ball.state == "rest")
    assert "walk" in drawn and "run" not in drawn
    assert (min(top) >= floor - 3) == (calm != "calm")  # with less motion it only rolls


def test_no_ball_during_a_focus_or_an_exercise(user):
    pets = let_out(user, 2)
    user.choose(user.menu(pets[0]), "Play", "Throw a ball")
    user.choose(user.menu(pets[0]), "Take a break", "Breathe with me")
    home = from_home(user, "play")
    assert not ball(user).isVisible()
    assert not user.button(home, "Throw").isEnabled() and "Not while your pets are resting" in user.reads(home)
    assert not any("ball" in w for w in words(user.menu(pets[0])))
    user.choose(user.menu(pets[0]), "Stop the exercise")
    assert user.button(home, "Throw").isEnabled()
    user.choose(user.menu(pets[0]), "Play", "Throw a ball")
    user.choose(user.menu(pets[0]), "Focus for")
    assert not ball(user).isVisible() and not user.button(home, "Throw").isEnabled()


def test_the_pet_with_the_ball_goes_home_another_goes_on(user):
    pets = let_out(user, 2)
    user.choose(user.menu(pets[0]), "Play", "Throw a ball")
    go(user, 2)
    user.click(ball(user))
    assert go(user, 30, until=lambda: user.panel.fetch.ball.state == "carried")
    user.choose(user.menu(pets[0]), "goes home")
    assert ball(user).isVisible()
    assert back(user)[2] == {pets[1]}
    user.choose(user.menu(pets[1]), "goes home")
    assert not ball(user).isVisible()


def test_taking_the_ball_out_of_its_mouth(user):
    pet, = let_out(user, 1)
    user.choose(user.menu(pet), "Play", "Throw a ball")
    go(user, 2)
    user.click(ball(user))
    assert go(user, 30, until=lambda: user.panel.fetch.ball.state == "carried")
    drag(user, ball(user), (90, -60))
    assert back(user)[0][-1] == "rest"


def test_everything_asked_in_a_hurry_with_a_ball_out(user):
    """Clicks on the ball and the pet, treats, the pet picked up: the ball still comes back."""
    pet, = let_out(user, 1)
    user.choose(user.menu(pet), "Play", "Throw a ball")
    for _ in range(3):
        user.click(ball(user))
        go(user, 0.4)
        user.shop.interact("treat")
        tap(user, pet)
        go(user, 0.7)
    drag(user, user.stage.windows[pet][0], (40, -90))
    if user.panel.fetch.ball.state != "rest":
        assert back(user)[0][-1] == "rest"
