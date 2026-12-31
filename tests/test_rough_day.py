import random

import pytest

import rough_day
from exercises import EXERCISES, Exercises
from focus import Focus
from live_stage import SCREEN, live
from rough_day import ANOTHER, BREATH, CLOSE, HEAVY, HELLO, HELP, IDEA, LASTS, OKAY, STAY, STAYING, STEPS, RoughDay, places
from test_shop import DictStore


def begin(active="cat,golden,puppy", pet="golden", pace="playful", **kw):
    s, stage = live(active=active, pace=pace, **kw)
    b = Exercises(s, Focus(s, DictStore(), random.Random(1)), random.Random(1))
    r = RoughDay(s, b, random.Random(1))
    r.start(0, pet)
    return r, s, stage, b


def wait(r, stage, seconds, now=0):
    for i in range(seconds):
        stage.go(1)
        r.tick(now + i + 1)


def test_pets_come_walking_and_lie_down_close_without_covering_each_other():
    r, s, stage, _ = begin(cursor=(1000, 500))
    anims = set()
    stage.go(60, each=lambda: anims.update(life.cur[0] for life in stage.lives.values()))
    lives = sorted(stage.lives.values(), key=lambda life: life.x)
    assert {life.cur[0] for life in lives} == {"sleep"} and "run" not in anims
    for a, b in zip(lives, lives[1:]):
        assert b.x - a.x == pytest.approx(CLOSE * a.sw, abs=5)
    assert abs(lives[1].x - 1000) < 10
    places_ = [life.x for life in lives]
    stage.go(120)
    assert [life.x for life in lives] == places_


def test_they_fit_the_screen_and_stay_out_of_its_corners():
    assert places([100, 100], 5000, 0, 2000) == [1460, 1540]
    assert places([100], 0, 0, 2000) == [500]
    crowd = places([200] * 20, 1000, 0, 2000)
    assert crowd[0] >= 100 and crowd[-1] <= 1900.001 and crowd == sorted(crowd)


def test_the_one_asked_talks_once_it_is_there_then_stays_silent():
    r, _, stage, _ = begin()
    assert stage.said[-1] == ("golden", rough_day.COMING)
    wait(r, stage, 40)
    pet, text = stage.said[-1]
    assert pet == "golden" and text in HELLO and set(stage.choices) == {IDEA, STAY}
    stage.choices[IDEA]()
    assert stage.said[-1][1] in STEPS and set(stage.choices) == {OKAY, ANOTHER}
    said = len(stage.said)
    if r.last != BREATH:
        stage.choices[OKAY]()
    wait(r, stage, 300, now=40)
    assert len(stage.said) == said and r.on


def test_just_stay_with_me_is_a_full_answer_and_leads_to_help():
    r, _, stage, _ = begin()
    wait(r, stage, 40)
    stage.choices[STAY]()
    assert stage.said[-1][1] == STAYING and set(stage.choices) == {HEAVY}
    stage.choices[HEAVY]()
    assert stage.said[-1][1] == HELP


def test_never_the_same_idea_twice_in_a_row():
    r, _, stage, _ = begin()
    seen = []
    r.idea()
    for _ in range(200):
        seen.append(stage.said[-1][1])
        stage.choices[ANOTHER]()
    assert all(a != b for a, b in zip(seen, seen[1:])) and set(seen) == set(STEPS)


def test_the_users_pace_is_back_afterwards_and_nothing_is_saved():
    for end in (lambda r: r.stop(), lambda r: r.tick(LASTS)):
        r, s, stage, _ = begin()
        assert {life.pace for life in stage.lives.values()} == {"asleep"}
        saved = dict(s.store)
        end(r)
        assert not r.on and {life.pace for life in stage.lives.values()} == {"playful"} and s.pace == "playful"
        assert s.store == saved and "asleep" not in saved.values()


def test_by_itself_it_ends_without_a_word():
    r, _, stage, _ = begin()
    said = len(stage.said)
    r.tick(LASTS)
    assert len(stage.said) == said


def test_nobody_out_one_comes():
    r, s, stage, _ = begin(active="", pet=None)
    assert len(s.out()) == 1 and r.pet == s.out()[0] and not stage.life(r.pet).airborne


def test_nobody_at_all():
    r, s, _, _ = begin(active="cat")
    r.stop()
    for p in s.names():
        s.remove(p)
    r.start(0)
    assert not r.on and not s.resting


def test_a_breath_in_the_middle_does_not_end_it():
    r, s, stage, b = begin()
    wait(r, stage, 40)
    while r.last != BREATH:
        r.idea()
    stage.choices[OKAY]()
    assert b.pet == "golden" and stage.life("golden").exercising()
    stage.go(70)
    assert b.pet is None and r.on and not s.hushed
    stage.go(20)
    assert {life.cur[0] for life in stage.lives.values()} == {"sleep"}
    r.stop()
    assert {life.pace for life in stage.lives.values()} == {"playful"}


@pytest.mark.parametrize("focus_first", [True, False])
def test_a_focus_in_the_middle_does_not_end_it_nor_the_other_way_round(focus_first):
    r, s, stage, _ = begin()
    f = Focus(s, DictStore(), random.Random(1))
    f.start(0)
    assert r.on
    if focus_first:
        f.stop()
        assert r.on and s._pace() == "asleep"
        r.stop()
    else:
        r.stop()
        assert f.state == "focus" and s._pace() == "asleep"
        f.stop()
    assert {life.pace for life in stage.lives.values()} == {"playful"}


def test_the_only_pet_is_on_the_cushion_the_help_still_shows():
    r, s, stage, _ = begin(active="cat")
    Focus(s, DictStore(), random.Random(1)).start(0)
    told = []
    r.aside = told.append
    r.heavy()
    assert r.on and told == [HELP]


@pytest.mark.parametrize("kind", EXERCISES)
@pytest.mark.parametrize("whole", [True, False])
def test_any_exercise_in_the_middle_leaves_it_on(kind, whole):
    r, s, stage, ex = begin()
    stage.go(40)
    ex.start(kind, "golden")
    assert r.on and s.hushed
    stage.go(80 if whole else 5)
    ex.stop()
    stage.go(20)
    assert r.on and not s.hushed and {life.cur[0] for life in stage.lives.values()} == {"sleep"}


def test_everyone_sent_home_ends_it():
    r, s, _, _ = begin()
    s.set_all(False)
    assert not r.on and not s.resting


def test_words_are_plain():
    words = [rough_day.COMING, *HELLO, STAYING, HELP, *STEPS, rough_day.ENDED]
    assert 12 <= len(STEPS) <= 15 and len(set(STEPS)) == len(STEPS)
    assert not any(bad in w.lower() for w in words for bad in ("should ", "!", "http", "www", "feeling", "better", "promise"))


def test_it_follows_the_cursor_to_its_screen():
    from pet_life import Rect
    r, _, stage, _ = begin(screens=(SCREEN, Rect(1920, 0, 3840, 1040)), cursor=(2900, 500))
    stage.go(90)
    assert all(life.x > 1920 for life in stage.lives.values())
