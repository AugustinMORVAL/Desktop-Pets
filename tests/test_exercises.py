import math
import random

import pytest

from exercises import EXERCISES, Exercises
from focus import Focus
from test_shop import DictStore, shop


def make(active="cat,puppy", **kw):
    s, _, stage = shop(active=active, **kw)
    f = Focus(s, DictStore(), random.Random(1))
    e = Exercises(s, f, random.Random(1))
    e.finished = []
    e.done = lambda pet, kind: e.finished.append((pet, kind))
    return e, s, stage


def finish_focus(e):
    e.focus.start(0)
    e.focus.until = 0
    e.focus.tick(0)
    assert e.focus.offers()


@pytest.mark.parametrize("kind", EXERCISES)
def test_the_pet_asked_does_it_and_the_others_keep_their_place(kind):
    e, s, stage = make()
    heard = []
    e.subscribe(lambda: heard.append((e.pet, e.kind)))
    e.start(kind, "puppy")
    assert stage.exercises == ("puppy", kind) and ("configure", "cat", 0.45, True, "still") in stage.calls
    stage.ended(True)
    assert stage.said == ("puppy", EXERCISES[kind].whole) and heard == [("puppy", kind), (None, None)]
    assert e.finished == [("puppy", kind)] and stage.calls[-1][-1] == "balanced" and s.pace == "balanced"
    assert stage.lasts == (math.inf if kind == "look_away" else None)  # they look elsewhere: until they are back


def test_stopped_early_it_still_ends_with_a_kind_word():
    e, _, stage = make()
    e.start("stretch")
    pet = e.pet
    assert pet in ("cat", "puppy")
    e.stop()
    assert e.pet is None and stage.said == (pet, EXERCISES["stretch"].early) and stage.lasts is None and not e.finished


def test_one_at_a_time_the_new_one_takes_over():
    e, s, stage = make()
    e.start("breathe", "cat")
    e.start("stretch", "puppy")
    assert (e.pet, e.kind) == stage.exercises == ("puppy", "stretch") and s.hushed


def test_less_motion_looks_away_on_the_spot():
    e, s, stage = make()
    s.set_reduced(True)
    e.start("look_away", "cat")
    assert stage.exercises == ("cat", "turn_away") and e.kind == "look_away"


def test_nobody_out_someone_comes_and_is_there_at_once():
    e, s, stage = make(active="")
    e.start("breathe")
    assert s.out() == [e.pet] and ("let_out", e.pet, 0.45, True, "still") in stage.calls


def test_nobody_at_all():
    e, _, _ = make(active="", roster=[])
    e.start("breathe")
    assert not e.available() and e.pet is None


def test_during_a_focus_not_with_the_pet_on_the_cushion():
    e, s, stage = make()
    f = e.focus
    f.start(0)
    e.start("breathe", f.pet)
    assert e.pet and e.pet != f.pet and s._pace() == "asleep"
    e.stop()
    assert stage.calls[-1][-1] == "asleep"


def test_in_the_break_the_pet_on_the_cushion_steps_down():
    for active in ("cat", ""):  # it may have been the only one out, or home
        e, s, stage = make(active=active)
        finish_focus(e)
        pet = e.focus.pet
        assert stage.tucked == pet and e.available()
        e.start("stretch")
        assert e.pet == pet and pet in s.on_screen() and e.focus.stepped_down
        s.set_chase(False)  # a change in the shop doesn't put it back
        assert e.pet == pet
        stage.ended(True)
        assert e.focus.offers() and pet in s.on_screen()  # the break goes on
        e.focus.play()
        assert stage.tucked == pet and not e.focus.stepped_down


def test_with_a_single_pet_not_while_it_sleeps_on_the_cushion():
    e, s, _ = make(active="cat", roster=[("cat", "cat")])
    can = []
    s.subscribe(lambda: can.append(e.available()))
    e.focus.start(0)
    assert can[-1] is False
    e.focus.stop()
    assert can[-1] is True


def test_the_end_of_the_break_does_not_cut_it_short():
    e, s, stage = make()
    finish_focus(e)
    e.start("breathe")
    e.focus.until = 1
    e.focus.tick(2)
    assert e.focus.state is None and e.pet and s.hushed and not e.finished


def test_it_ends_when_its_pet_leaves_the_screen():
    for leave in (lambda e, s, pet: s.toggle(pet), lambda e, s, pet: s.remove(pet), lambda e, s, pet: s.rename(pet, "tom", "cat"),
                  lambda e, s, pet: e.focus.start(0)):
        e, s, stage = make(active="cat")
        e.start("breathe", "cat")
        leave(e, s, "cat")
        assert e.pet is None and not s.hushed and not e.finished
