import random

from exercises import Exercises
from focus import BREAK, CHEER, Focus
from last_word import LastWord
from test_shop import DictStore, shop
from thoughts import Thoughts
from treasures import KINDS, Treasures


def make(active="cat", minutes=5, thoughts=(), **kw):
    s, store, stage = shop(active=active, **kw)
    f = Focus(s, store, random.Random(1))
    t = Thoughts(store)
    w = LastWord(f, Exercises(s, f, random.Random(1)), Treasures(s, store, random.Random(1)), t, lambda: 1000)
    w.shown, w.noted, w.notified, w.offered = [], [], [], []
    w.offer = lambda *what: w.offered.append(what)
    w.show, w.note, w.notify = lambda: w.shown.append(1), w.noted.append, w.notified.append
    f.start(0, minutes)
    for x in thoughts:
        t.keep(x)
    return w, f, stage


def finish(f):
    for t in range(1, f.length * 60 + CHEER + 1):
        f.tick(t)


def test_one_thing_after_the_other_when_time_is_up():
    w, f, stage = make(minutes=25, thoughts=("a", "b"))
    for t in range(1, 25 * 60 + 1):
        f.tick(t)
    assert w.notified == [25] and not w.offered and sum(w.treasures.found.values()) == 1
    f.tick(f.now + CHEER)
    (words, kind), = w.offered
    assert words == f"I brought you {KINDS[kind]}. What next?"
    assert stage.said is None and w.thoughts.fresh == 2  # they wait on the cushion's tag
    for t in range(BREAK + 1):
        f.tick(f.now + 1) if f.state else None
    assert stage.said == ("cat", "I kept your 2 thoughts for you.") and len(w.offered) == 1
    stage.choices["Show me"]()
    assert w.shown and not w.thoughts.fresh and w.thoughts.kept == ["a", "b"]


def test_nothing_more_is_said_after_the_break_if_nothing_waits():
    w, f, stage = make(minutes=25, thoughts=("a",))
    finish(f)
    w.thoughts.given()  # they clicked the tag
    f.stop()
    assert stage.said is None


def test_five_minutes_then_keep_going():
    w, f, stage = make(thoughts=("a",))
    finish(f)
    assert stage.said[1].startswith("That was 5 minutes.") and list(stage.choices) == ["15 more", "Break time"]
    stage.choices["15 more"]()
    assert f.state == "focus" and f.length == 15 and w.thoughts.fresh == 1
    f.stop()
    assert stage.said == ("cat", "That still counts. I kept your thought for you.") and stage.shown is None
    w, f, stage = make()
    finish(f)
    stage.choices["Break time"]()
    assert f.state == "done" and w.offered == [()]


def test_put_away_at_once_the_treasure_is_still_shown():
    w, f, stage = make(minutes=25)
    for t in range(1, 25 * 60 + 1):
        f.tick(t)
    f.stop()
    assert stage.said == ("cat", f"I brought you {KINDS[stage.shown]}.")


def test_stopped_early_a_kind_word_and_nothing_about_a_treasure():
    w, f, stage = make()
    f.stop()
    assert stage.said == ("cat", "That still counts. Rest a little.") and not w.treasures.found


def test_nobody_in_sight_still_tells_about_thoughts():
    w, f, stage = make(active="", thoughts=("a",))  # the one on the cushion goes home again
    f.stop()
    assert stage.said is None and w.noted == [1] and w.thoughts.kept == ["a"]
    w, f, stage = make(active="", roster=[], thoughts=("a",))  # no pet at all
    finish(f)
    assert stage.said is None and w.noted == [1] and not w.treasures.found


def test_a_focus_cut_by_a_quit_gives_its_thoughts_back_next_time():
    w, f, stage = make(thoughts=("a",))
    again = LastWord(f, w.exercises, w.treasures, Thoughts(w.thoughts.store))
    again.give_back()
    assert stage.said == ("cat", "I kept your thought for you.")
    stage.said = None
    again.give_back()
    assert stage.said is None  # once


def test_it_never_talks_over_the_breathing():
    w, f, stage = make(active="cat,puppy")
    w.exercises.start("breathe")
    finish(f)
    assert stage.said is None and sum(w.treasures.found.values()) == 1


def test_it_never_talks_over_a_rough_day():
    for end in (lambda f: f.stop(), finish):  # stopped early; or finished, and the cushion put away
        w, f, stage = make(thoughts=("a",))
        said = []
        w.hush = f.busy = lambda: not said  # the words for when it is too much are in the bubble
        end(f)
        f.stop()
        assert stage.said is None and not w.offered and w.thoughts.fresh == 1  # nothing is lost
        said.append(1)
        w.give_back()
        assert stage.said == ("cat", "I kept your thought for you.")
