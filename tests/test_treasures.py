import random

from test_shop import DictStore, shop
from treasures import KINDS, REST, Treasures


def make(store=None):
    s, _, stage = shop(active="cat")
    t = Treasures(s, DictStore() if store is None else store, random.Random(1), lambda: t.time)
    t.time = 1000.0
    return t, stage


def test_each_comes_before_any_comes_again_and_all_are_kept():
    t, _ = make()
    assert {t.find("focus") for _ in KINDS} == set(KINDS)
    again = t.find("focus")
    t, _ = make(t.store)
    assert t.count(again) == 2 and sum(map(t.count, KINDS)) == len(KINDS) + 1


def test_the_pet_says_so_in_one_bubble():
    t, stage = make()
    kind = t.bring("cat", "breathe", "Well done.", 7)
    assert stage.said == ("cat", f"Well done. I brought you {KINDS[kind]}.") and stage.shown == kind
    assert stage.lasts == 7


def test_moments_of_rest_share_one_an_hour():
    t, stage = make()
    assert t.bring("cat", "breathe")
    t.time += REST - 1
    assert t.bring("cat", "stretch", "Good stretch.") is None and stage.said == ("cat", "Good stretch.")
    assert make(t.store)[0].find("breathe") is None  # nor after a restart
    assert t.find("focus")
    t.time += 1
    assert t.find("stretch")
    t.time = 5.0  # the clock was set back
    assert t.find("breathe")


def test_broken_settings_and_kinds_from_a_newer_version():
    assert make(DictStore(treasures="[2]", treasures_rest="soon"))[0].find("breathe")
    t, _ = make(DictStore(treasures='{"comet": 2, "leaf": "x"}'))
    t.find("focus")
    assert '"comet": 2' in t.store["treasures"] and t.count("leaf") <= 1
