import random

import pytest

from exercises import Exercises
from fetch import LEAVES, Fetch, mouth
from focus import Focus
from live_stage import SCREEN, live
from pet_life import SLOW, Rect, World
from test_shop import DictStore


def out(pet="cat", **kw):
    s, stage = live(**kw)
    f = Fetch(s)
    f.start(pet)
    stage.go(2, f)
    return f, s, stage


def fling(f, vx, vy):
    f.ball.hold(f.ball.x, f.ball.y)
    f.ball.drag_v = [vx, vy]
    f.release()


def back(f, stage, seconds=90):
    """Until the ball is given back; what the pet and the ball did meanwhile."""
    seen, life = {"anims": set(), "states": []}, stage.life(f.pet)

    def look():
        if f.ball:
            seen["anims"].add(life.cur[0])
            if seen["states"][-1:] != [f.ball.state]:
                seen["states"].append(f.ball.state)
    for _ in range(seconds):
        stage.go(1, f, look)
        if not f.ball or f.ball.state == "rest":
            break
    stage.go(2, f, look)  # comes to a stop
    return seen


def test_the_pet_brings_the_ball_back_where_it_was_thrown_from_and_is_happy():
    f, _, stage = out()
    start = f.ball.x
    fling(f, 900, -700)
    seen = back(f, stage)
    assert seen["states"] == ["thrown", "carried", "rest"] and "run" in seen["anims"]
    life = stage.life("cat")
    assert abs(f.ball.x - start) < life.sw and abs(life.x - start) < life.sw and f.ball.y == life.y == SCREEN.bottom
    assert life.particles or "play" in seen["anims"]
    stage.go(20, f)
    assert life.posture == "sit" and f.ball.state == "rest"  # waits for the next throw


def test_without_dragging_a_click_or_the_menu_throws_it_gently():
    f, _, stage = out()
    x = f.ball.x
    f.start()
    assert f.ball.state == "thrown" and f.ball.vx
    stage.go(0.5, f)
    assert f.ball.x != x
    assert back(f, stage)["states"][-1] == "rest"


def test_a_calm_pet_trots():
    f, _, stage = out(pace="calm")
    fling(f, 900, -700)
    seen = back(f, stage)
    assert seen["states"][-1] == "rest" and "walk" in seen["anims"] and "run" not in seen["anims"]


def test_with_less_motion_the_ball_rolls_a_little_and_the_pet_walks():
    s, stage = live()
    s.set_reduced(True)
    f = Fetch(s)
    f.start("cat")
    stage.go(2, f)
    x, high = f.ball.x, []
    fling(f, 900, -900)
    seen = back(f, stage)
    assert seen["states"] == ["thrown", "carried", "rest"] and seen["anims"] <= {"idle", "walk", "sit"}
    f.start()
    x = f.ball.x
    stage.go(0.4, f, lambda: high.append(f.ball.y))
    assert 0 < abs(f.ball.x - x) < 150 and min(high) > SCREEN.bottom - 60


def test_one_fetches_the_others_do_not_mind():
    f, _, stage = out(pet=None, active="cat,golden,puppy")
    cat, golden, puppy = (stage.life(p) for p in ("cat", "golden", "puppy"))
    assert [p for p, life in stage.lives.items() if life.ball] == [f.pet]
    for life, x in ((cat, 300), (golden, 900), (puppy, 1700)):
        life.x = x
    f.ball.x = 1650
    fling(f, 0, 0)
    assert f.pet == "puppy" and puppy.ball and not cat.ball and not golden.ball  # the nearest
    f.stop()
    f.start("cat")
    f.ball.x = 1650
    fling(f, 0, 0)
    assert f.pet == "cat"  # the one asked, wherever it is


def test_asked_for_something_else_on_its_way_back_it_goes_and_gets_it_again():
    f, _, stage = out()
    fling(f, 900, -700)
    while f.ball.state != "carried":
        stage.go(0.1, f)
    stage.perform("cat", "treat")
    assert f.ball.state == "thrown" and f.ball.airborne
    assert back(f, stage)["states"][-2:] == ["carried", "rest"]


def test_the_user_may_take_it_from_its_mouth():
    f, _, stage = out()
    fling(f, 900, -700)
    while f.ball.state != "carried":
        stage.go(0.1, f)
    f.ball.hold(f.ball.x, f.ball.y)
    stage.go(8, f)
    assert f.ball.state == "held" and stage.life("cat").posture == "sit"


def test_untouched_it_leaves_and_costs_nothing_at_rest():
    f, _, stage = out()
    assert not f.ball.moving() and stage.life("cat").tick_ms() == SLOW
    stage.go(LEAVES, f)
    assert f.ball is None and stage.life("cat").ball is None


def test_not_while_pets_are_quiet():
    for quiet in (lambda s: Focus(s, DictStore(), random.Random(1)).start(0), lambda s: Exercises(s, Focus(s, DictStore())).start("breathe"),
                  lambda s: s.set_all(False)):
        f, s, _ = out(active="cat,golden")
        quiet(s)
        assert f.ball is None and not f.available()
        f.start()
        assert f.ball is None


def test_its_pet_leaves_another_goes_on():
    for leave in (lambda s: s.toggle("cat"), lambda s: s.remove("cat"), lambda s: s.rename("cat", "tom", "cat")):
        f, s, stage = out(active="cat,golden")
        fling(f, 900, -700)
        while f.ball.state != "carried":
            stage.go(0.1, f)
        leave(s)
        assert f.pet in ("golden", "tom") and [p for p, life in stage.lives.items() if life.ball] == [f.pet]
        assert back(f, stage)["states"][-1] == "rest"


LAYOUTS = {
    "lower to the right": (SCREEN, Rect(1920, 0, 3840, 1400)),
    "higher to the right": (Rect(0, 0, 1920, 1080), Rect(1920, 0, 3840, 1010)),
    "a gap, or a Dock between them": (SCREEN, Rect(2000, 0, 3840, 1040)),
    "one above the other": (Rect(0, 0, 1920, 1040), Rect(300, -1080, 2220, 0)),
    "three above each other": (Rect(0, 0, 1920, 1040), Rect(0, -1080, 1920, 0), Rect(0, 1080, 1920, 2100)),
}


@pytest.mark.parametrize("pace", ["balanced", "calm"])
@pytest.mark.parametrize("layout", LAYOUTS)
def test_it_never_gets_stuck(layout, pace):
    screens, rng = LAYOUTS[layout], random.Random(3)
    f, _, stage = out(screens=screens, pace=pace)
    left, right = min(r.left for r in screens), max(r.right for r in screens)
    top, bottom = min(r.top for r in screens), max(r.bottom for r in screens)
    for _ in range(12):
        if not f.ball:
            f.start("cat")
        f.ball.hold(f.ball.x, f.ball.y)
        f.ball.x, f.ball.y = rng.uniform(left - 50, right + 50), rng.uniform(top, bottom + 80)  # also over a Dock or a gap
        f.ball.drag_v = [rng.uniform(-3000, 3000), rng.uniform(-3000, 1000)]
        f.release()
        seen = back(f, stage)
        ball = f.ball
        assert seen["states"][-1] == "rest" and any(r.left <= ball.x <= r.right and ball.y == r.bottom for r in screens)
        x, floor = ball.origin
        assert abs(ball.x - x) < 120, "given back where it was thrown"
        if floor in [r.bottom for r in screens if r.left <= ball.x <= r.right]:  # not just over a ledge
            assert ball.y == floor, "on the screen it was thrown from"


def test_its_screen_is_unplugged():
    far = Rect(1920, 0, 3840, 1400)
    f, _, stage = out(screens=(SCREEN, far))
    f.ball.x, f.ball.y = 3000, 1400
    stage.go(1, f)
    stage.world = World((900, 500), (SCREEN,), SCREEN)
    stage.go(1, f)
    assert f.ball.x <= SCREEN.right and f.ball.y == SCREEN.bottom


def test_mouth_is_the_front_of_the_head_not_of_the_paws():
    #        a head at the front, a body, and a paw stretched further ahead at the bottom
    spans = [(60, 10, 30, 20), (10, 30, 70, 30), (10, 60, 90, 20)]
    x, y = mouth(spans)
    assert x == 90 and 10 < y < 30


def test_thrown_again_from_the_mouth_of_the_pet_that_has_it():
    f, _, stage = out()
    fling(f, 900, -700)
    while f.ball.state != "carried":
        stage.go(0.1, f)
    f.throw()
    assert f.ball.state == "thrown"
    assert back(f, stage)["states"][-2:] == ["carried", "rest"]


def test_another_pet_asked_while_the_ball_is_out_goes_for_it():
    f, s, _ = out("cat")
    other = next(p for p in s.on_screen() if p != "cat") if len(s.on_screen()) > 1 else None
    if not other:
        other = next(p for p in s.names() if p != "cat")
        s.toggle(other)
    f.start(other)
    assert f.pet == other
