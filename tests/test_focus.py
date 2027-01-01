import random

import pytest

from focus import AWAY, BREAK, CHEER, Focus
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
    run(f, now, BREAK)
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
    f.stop()
    f.set_minutes(37)  # a length of their own
    assert make(store=store)[0].minutes == 37
    for bad in ("0", "181", "-5", "soon"):
        assert make(store=DictStore({"focus/minutes": bad}))[0].minutes == 25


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


def finished():
    f, s, stage = make()
    f.start(0)
    return f, s, stage, run(f, 0, 25 * 60)


def test_only_a_finished_focus_opens_the_game():
    f, _, _ = make()
    f.play()
    f.start(0)
    f.play()
    assert not f.playing
    f.stop()
    f.play()
    assert not f.playing
    f, _, _, _ = finished()
    f.play()
    assert f.playing and f.pet


def test_the_break_ends_but_never_in_the_middle_of_a_game():
    f, _, stage, now = finished()
    f.play()
    f.leave_game()
    assert f.state == "done" and f.can_play()  # there is time for another
    f.play()
    run(f, now, BREAK + 10)
    assert f.playing and not f.can_play() and stage.tucked == f.pet
    f.leave_game()
    assert f.state is None and stage.tucked is None


def test_best_score_is_kept_with_who_did_it():
    f, _, _, _ = finished()
    assert f.score(40, "cat") and not f.score(40, "puppy") and not f.score(12, "puppy")
    again = make(store=f.store)[0]
    assert (again.best, again.best_pet) == (40, "cat")
    assert make(store=DictStore({"focus/best": "lots"}))[0].best == 0


def test_focusing_again_closes_the_game():
    f, _, _, now = finished()
    f.play()
    f.start(now)
    assert f.state == "focus" and not f.playing


def test_just_five_minutes_leaves_the_usual_length_alone():
    f, _, _ = make(store=(store := DictStore()))
    f.set_minutes(50)
    f.start(0, 5, "  Open the\nletter ")
    assert f.minutes_left() == 5 and f.thing == "Open the letter"
    now = run(f, 0, 150)
    assert f.progress() == pytest.approx(0.5)
    now, pet = run(f, now, 150), f.pet
    assert f.state == "done" and f.done == [5]
    f.go_on(now)  # a little more: the same pet, the same one thing
    assert f.state == "focus" and f.minutes_left() == 15 and (f.pet, f.thing) == (pet, "Open the letter")
    assert f.minutes == 50 and make(store=store)[0].minutes == 50
    f.stop()
    assert f.thing == "" and "letter" not in str(store)
    f.go_on(now)
    assert f.state is None  # only once time is up


def test_the_last_word_comes_after_the_hearts():
    def heard(f):
        f.words = []
        f.over = lambda pet, early: f.words.append((pet, early))
        f.start(0)
        return f, f.pet
    f, pet = heard(make()[0])
    f.stop()
    assert f.words == [(pet, True)]
    f, pet = heard(make()[0])
    now = run(f, 0, 25 * 60 + CHEER - 1)
    assert not f.words  # hearts first
    now = run(f, now, BREAK - CHEER)
    assert f.words == [(pet, False)]
    f, pet = heard(make()[0])  # straight to the game: afterwards
    now = run(f, 0, 25 * 60)
    f.play()
    now = run(f, now, 60)
    assert not f.words
    f.leave_game()
    run(f, now, 1)
    assert f.words == [(pet, False)]
    f, pet = heard(make()[0])  # typing a thought: once it is kept
    f.busy = lambda: True
    now = run(f, 0, 25 * 60 + 30)
    assert not f.words
    f.busy = lambda: False
    run(f, now, 1)
    assert f.words == [(pet, False)]
    f.stop()  # and once more when the cushion goes, for what still waits
    assert f.words == [(pet, False)] * 2 and not f.speak()
