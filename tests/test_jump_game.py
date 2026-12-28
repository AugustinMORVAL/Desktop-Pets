import random

import pytest

from jump_game import AIR, FASTEST, HANGS, JUMP_H, PET_X, STEP, THINGS, TWICE, UP, JumpGame, Thing


def play(seed, seconds, late=0.0):
    """Someone who jumps so as to be at the top right over each thing, or `late` seconds after that."""
    g = JumpGame(random.Random(seed))
    g.press()
    seen, twice = set(), False
    for _ in range(round(seconds / STEP)):
        ahead = [t for t in g.things if t.x + t.width / 2 > PET_X and t.kind not in HANGS]
        if ahead and g.up == 0:
            t = min(ahead, key=lambda t: t.x)
            twice = t.kind in TWICE
            if (t.x + t.width / 2 - PET_X) / g.speed <= UP[twice] * g.air() - late:
                g.press()
        elif g.jumps == 1 and twice and g.vy <= 0:
            g.press()
        g.advance(STEP)
        seen |= {t.kind for t in g.things}
        if g.state == "over":
            break
    return g, seen


@pytest.mark.parametrize("late", (-0.04, 0, 0.04))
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


def test_a_press_just_before_landing_is_for_the_next_jump():
    for left, jumps in ((0.08, 1), (0.25, 2)):  # earlier, it is the second jump of this one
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
        assert g.up and g.jumps == jumps


def test_a_slow_computer_plays_the_same_game():
    def after(dt, n):
        g = JumpGame(random.Random(3))
        g.press()
        for _ in range(n):
            g.advance(dt)
        return g.run, [(t.kind, t.x) for t in g.things]
    assert after(1 / 8 / 4, 32) == after(1 / 8 / 2, 16)


def test_a_second_jump_goes_higher_but_there_is_no_third():
    def top(presses):
        g = JumpGame(random.Random(1))
        g.press()
        g.press()
        best = 0
        for i in range(round(1.2 / STEP)):
            if i in presses:
                g.press()
            g.things = []
            g.advance(STEP)
            best = max(best, g.up)
        return best
    peak = round(AIR / 2 / STEP)
    assert top([]) < THINGS["tower"][1] < top([peak]) - 15
    assert top([peak, peak + 20]) == top([peak])


def test_a_lamp_is_for_not_jumping():
    g = JumpGame(random.Random(1))
    lamp = Thing("lamp", PET_X - 5)
    assert not g._bumps(lamp)
    g.up = JUMP_H
    assert g._bumps(lamp)


def test_it_gets_harder():
    def pace(from_, to):
        g, _ = play(2, from_)
        before = g.run
        g2, _ = play(2, to)
        return (g2.run - before) / (to - from_)
    assert pace(50, 60) > 1.8 * pace(1, 5)
    g = JumpGame(random.Random(1))
    slow, g.speed = g.air(), FASTEST
    assert g.air() < 0.7 * slow
    assert set(play(3, 5)[1]) <= {"yarn", "books", "box"}


def test_a_close_call_is_yours():
    g = JumpGame(random.Random(1))
    g.press()
    g.things = [Thing("box", PET_X + 9.5)]
    assert not g._bumps(g.things[0])
