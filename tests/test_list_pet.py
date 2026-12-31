import random

from exercises import Exercises
from focus import Focus
from list_pet import EMPTY, ENOUGH, ENOUGH_ROUGH, GOT_IT, KEPT, ListPet
from live_stage import live
from rough_day import RoughDay
from test_shop import DictStore, shop
from todo import MOST, TODAY, Todo


def make(*texts, active="cat,golden", made=None):
    s, stage = made or live(active=active)
    f = Focus(s, DictStore(), random.Random(1))
    e = Exercises(s, f, random.Random(1))
    r = RoughDay(s, e, random.Random(1))
    t = Todo(DictStore())
    for x in texts:
        t.add(x)
    p = ListPet(t, s, f, e, r, random.Random(1), lambda: 1000)
    p.shown, p.closings, p.noted = [], [], []
    p.show, p.closed, p.note = p.shown.append, lambda: p.closings.append(1), p.noted.append
    return p, t, stage


def test_a_small_joy_and_none_while_the_pets_are_quiet():
    p, t, stage = make("a", "b", "c")
    t.tick(t.today[0].id)
    assert any(life.particles for life in stage.lives.values())
    stage.go(20)
    p.focus.start(0)
    t.tick(t.today[0].id)
    assert not any(life.particles for life in stage.lives.values())
    p.focus.stop()
    stage.go(20)
    p.rough.start(0)
    t.tick(t.today[0].id)
    assert not any(life.particles for life in stage.lives.values()) and len(t.done) == 3


def test_a_joy_with_less_motion_is_to_sit():
    p, t, stage = make("a")
    p.shop.set_reduced(True)
    stage.go(5)
    where = {n: life.y for n, life in stage.lives.items()}
    t.tick(t.today[0].id)
    assert any(life.particles for life in stage.lives.values())
    for _ in range(20):
        stage.go(0.1)
        assert {n: life.y for n, life in stage.lives.items()} == where


def test_pick_one_for_me():
    p, t, stage = make("a", "b", "c", "d")
    p.pick("golden")
    (who, words), task = stage.said[-1], t.get(p.shown[-1])
    assert who == "golden" and words == f"How about “{task.text}”?" and task in t.today
    assert list(stage.choices) == ["Just 5 minutes", "Another one"]
    stage.choices["Another one"]()
    assert stage.said[-1][0] == "golden" and p.shown[-1] != task.id  # the same pet, another thing
    task = t.get(p.shown[-1])
    stage.choices["Just 5 minutes"]()
    assert p.focus.state == "focus" and (p.focus.length, p.focus.thing) == (5, task.text) and t.find(p.focus.thing) is task
    n = len(stage.said)
    p.pick()  # nothing to begin in the middle of a focus
    p.enough()
    assert len(stage.said) == n and not p.closings


def test_pick_with_one_thing_or_none():
    p, t, stage = make("x" * 200)
    p.pick()
    assert list(stage.choices) == ["Just 5 minutes", "Not now"] and len(stage.said[-1][1]) < 80
    t.tick(t.today[0].id)
    p.pick()
    assert stage.said[-1][1] == EMPTY and not stage.choices


def test_someone_comes_out_to_say_it():
    p, t, stage = make("a", active="")
    p.pick()
    assert len(p.shop.out()) == 1 and "How about" in stage.said[-1][1]
    p, t, stage = make("a", active="", made=shop(roster=[])[::2])
    p.pick()
    assert p.noted == ["How about “a”?"]


def test_enough_for_today():
    p, t, stage = make("a", "b")
    t.tick(t.today[0].id)
    p.enough("cat")
    assert stage.said[-1] == ("cat", ENOUGH) and p.closings == [1] and len(t.today) == 1
    stage.go(12)
    assert {life.cur[0] for life in stage.lives.values()} == {"sleep"}


def test_a_rough_day_pushes_nothing():
    p, t, stage = make("a", "b")
    p.rough.start(0, "cat")
    n = len(stage.said)
    p.pick()
    assert not p.can_pick() and len(stage.said) == n
    p.enough()
    assert stage.said[-1][1] == ENOUGH_ROUGH and p.rough.on
    p.hush = lambda: True  # the words about who to turn to are in the bubble
    n = len(stage.said)
    p.enough()
    p.kept()
    assert len(stage.said) == n and len(p.closings) == 2


def test_a_thought_goes_on_the_list():
    p, t, stage = make(*map(str, range(TODAY)))
    p.kept(pet="golden")
    assert stage.said[-1] == ("golden", KEPT)
    assert p.take_thought("call Tom") and stage.said[-1][1] == GOT_IT["later"]
    for i in range(MOST):
        t.add(f"more {i}")
    assert not p.take_thought("one more") and "full" in stage.said[-1][1]
    n = len(stage.said)
    p.exercises.start("breathe", "cat")
    p.kept()  # its bubble says how to breathe
    assert len(stage.said) == n
