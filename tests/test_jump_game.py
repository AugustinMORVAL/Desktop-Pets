import random

import pytest

from jump_game import AIR, FASTEST, JUMP_H, PET_X, STEP, THINGS, JumpGame, Thing


def play(seed, seconds, late=0.0):
    """Someone who jumps so as to be at the top right over each thing, or `late` seconds after that."""
    g = JumpGame(random.Random(seed))
    g.press()
    seen = set()
    for _ in range(round(seconds / STEP)):
        ahead = [t for t in g.things if t.x + t.width / 2 > PET_X]
        if ahead and g.up == 0:
            t = min(ahead, key=lambda t: t.x)
            if (t.x + t.width / 2 - PET_X) / g.speed <= AIR / 2 - late:
                g.press()
        g.advance(STEP)
        seen |= {t.kind for t in g.things}
        if g.state == "over":
            break
    return g, seen


@pytest.mark.parametrize("late", (-0.06, 0, 0.06))
def test_everything_can_be_jumped_even_at_full_speed(late):
    for seed in range(8):
        g, seen = play(seed, 120, late)
        assert g.state == "running" and g.speed == FASTEST and seen == set(THINGS), (seed, g.score)


def test_without_jumping_it_ends_at_the_first_thing():
    g = JumpGame(random.Random(1))
    g.advance(5)
    assert g.state == "ready" and g.score == 0  # nothing moves before you start
    g.press()
    for _ in range(600):
        g.advance(1 / 60)
    assert g.state == "over" and 0 < g.score < 60
    ended = g.score
    g.advance(0.1)
    assert g.score == ended
    g.press()
    assert g.state == "running" and g.score == 0 and not g.things


def test_a_jump_goes_up_and_comes_down():
    g = JumpGame(random.Random(1))
    g.press()
    assert g.up == 0  # the first press only starts
    g.press()
    ups = []
    for _ in range(round((AIR + 0.05) / STEP)):
        g.advance(STEP)
        ups.append(g.up)
    assert max(ups) == pytest.approx(JUMP_H, rel=0.05) and ups[-1] == 0


def test_a_press_just_before_landing_jumps_again_but_not_long_before():
    for left, again in ((0.08, True), (0.4, False)):
        g = JumpGame(random.Random(1))
        g.press()
        g.press()
        g.advance(STEP * 2)
        while g.up:
            if not g.asked and g.vy < 0 and g.up <= -g.vy * left:
                g.press()
                break
            g.advance(STEP)
        for _ in range(round((left + 0.1) / STEP)):
            g.advance(STEP)
        assert bool(g.up) == again


def test_a_slow_computer_plays_the_same_game():
    def after(dt, n):
        g = JumpGame(random.Random(3))
        g.press()
        for _ in range(n):
            g.advance(dt)
        return g.run, [(t.kind, t.x) for t in g.things]
    assert after(1 / 8 / 4, 32) == after(1 / 8 / 2, 16)


def test_a_close_call_is_yours():
    g = JumpGame(random.Random(1))
    g.press()
    g.things = [Thing("box", PET_X + 9.5)]
    assert not g._bumps(g.things[0])
