import random

import pytest

from focus import AWAY, CHEER, Focus
from test_shop import DictStore, shop


def make(active="cat,puppy", store=None, **kw):
    s, _, stage = shop(active=active, **kw)
    f = Focus(s, DictStore() if store is None else store, random.Random(1))
    f.done = []
    f.announce = f.done.append
    return f, s, stage


def run(f, start, seconds):
    for t in range(start + 1, start + seconds + 1):
        f.tick(t)
    return start + seconds


def test_a_whole_session():
    f, s, stage = make()
    f.start(100)
    assert f.pet in ("cat", "puppy") and stage.tucked == f.pet
    assert stage.calls[-1][-1] == "asleep" and s.pace == "balanced"
    assert f.minutes_left() == 25 and f.progress() == 0
    now = run(f, 100, 10 * 60)
    assert f.minutes_left() == 15 and f.progress() == pytest.approx(0.4) and not f.done
    now = run(f, now, 15 * 60)
    assert f.state == "done" and f.done == [25] and f.progress() == 1
    assert stage.calls[-1][-1] == "balanced" and stage.tucked == f.pet  # awake, and still on the cushion
    run(f, now, CHEER)
    assert f.state is None and stage.tucked is None and f.done == [25]


def test_stopping_early_wakes_everyone_and_earns_nothing():
    f, s, stage = make()
    f.start(0)
    run(f, 0, 60)
    f.stop()
    assert f.state is None and stage.tucked is None and not s.asleep and not f.done


def test_time_asleep_does_not_count():
    f, _, _ = make()
    f.start(0)
    run(f, 0, 60)
    f.tick(60 + 3 * 3600)  # the lid was closed
    assert f.state == "focus" and f.minutes_left() == 24
    f.tick(500)  # the clock was set back
    assert f.minutes_left() == 24
    f.tick(500 + AWAY)  # merely slow
    assert f.minutes_left() == 23


def test_length_is_remembered_and_fixed_once_started():
    store = DictStore()
    f, _, _ = make(store=store)
    f.set_minutes(50)
    assert make(store=store)[0].minutes == 50
    f.start(0)
    f.set_minutes(15)
    assert f.minutes == 50 and f.minutes_left() == 50
    assert make(store=DictStore({"focus/minutes": "7"}))[0].minutes == 25


def test_nobody_out_or_nobody_at_all():
    f, s, _ = make(active="")
    f.start(0)
    assert f.pet in s.names() and not s.out()
    f, _, _ = make(active="", roster=[])
    f.start(0)
    assert f.pet is None and f.state == "focus"


def test_the_pet_on_the_cushion_can_leave():
    f, s, stage = make()
    f.start(0)
    gone = f.pet
    s.remove(gone)
    assert f.pet in s.names() and stage.tucked == f.pet != gone


def test_a_pet_let_out_meanwhile_sleeps_too():
    f, s, stage = make()
    f.start(0)
    s.toggle("pony")
    assert ("let_out", "pony", 0.45, True, "asleep") in stage.calls
