import random

from breathing import EARLY, WHOLE, Breathing
from focus import Focus
from test_shop import DictStore, shop


def make(active="cat,puppy", **kw):
    s, _, stage = shop(active=active, **kw)
    return Breathing(s, random.Random(1)), s, stage


def test_the_pet_asked_breathes_and_the_others_keep_their_place():
    b, s, stage = make()
    heard = []
    b.subscribe(lambda: heard.append(b.pet))
    b.start("puppy")
    assert b.pet == "puppy" and stage.breathes == "puppy"
    assert ("configure", "cat", 0.45, True, "still") in stage.calls
    stage.ended(True)
    assert b.pet is None and stage.said == ("puppy", WHOLE) and heard == ["puppy", None]
    assert stage.calls[-1][-1] == "balanced" and s.pace == "balanced"


def test_stopped_early_it_still_ends_with_a_kind_word():
    b, _, stage = make()
    b.toggle()
    pet = b.pet
    assert pet in ("cat", "puppy")
    b.toggle()
    assert b.pet is None and stage.said == (pet, EARLY)


def test_nobody_out_someone_comes_and_is_there_at_once():
    b, s, stage = make(active="")
    b.start()
    assert s.out() == [b.pet] and ("let_out", b.pet, 0.45, True, "still") in stage.calls


def test_nobody_at_all():
    b, _, _ = make(active="", roster=[])
    b.start()
    assert not b.available() and b.pet is None


def test_during_a_focus_not_with_the_pet_on_the_cushion():
    b, s, stage = make()
    f = Focus(s, DictStore(), random.Random(1))
    f.start(0)
    b.start(f.pet)
    assert b.pet and b.pet != f.pet and s._pace() == "asleep"
    b.stop()
    assert stage.calls[-1][-1] == "asleep"


def test_it_ends_when_its_pet_leaves_the_screen():
    for leave in (lambda s, pet: s.toggle(pet), lambda s, pet: s.remove(pet), lambda s, pet: s.rename(pet, "tom", "cat"),
                  lambda s, pet: Focus(s, DictStore(), random.Random(1)).start(0)):
        b, s, stage = make(active="cat")
        b.start("cat")
        leave(s, "cat")
        assert b.pet is None and not s.hushed
