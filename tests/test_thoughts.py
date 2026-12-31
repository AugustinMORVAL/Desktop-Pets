from test_shop import DictStore
from thoughts import LONGEST, MOST, Thoughts


def test_thoughts_survive_a_quit_until_ticked():
    store = DictStore()
    Thoughts(store).keep("  buy   milk ")
    t = Thoughts(store)
    assert t.kept == ["buy milk"] and t.fresh == 1
    t.keep("Call Zoé; \"today\", [really]")
    t.given()
    t = Thoughts(store)
    assert len(t.kept) == 2 and t.fresh == 0
    t.tick("buy milk")
    assert Thoughts(store).kept == ['Call Zoé; "today", [really]']
    t.undo()
    assert Thoughts(store).kept[0] == "buy milk"
    t.tick()
    assert not Thoughts(store).kept
    t.undo()
    assert len(t.kept) == 2


def test_what_cannot_be_held_is_said():
    t = Thoughts(DictStore())
    assert not t.keep("  ") and not t.keep("x" * (LONGEST + 1))
    assert t.keep("x" * LONGEST) and t.keep("x" * LONGEST) and len(t.kept) == 1  # said twice, kept once
    for i in range(MOST - 1):
        assert t.keep(str(i))
    assert t.full() and not t.keep("one more") and len(t.kept) == MOST and t.keep("0")


def test_an_undo_never_loses_a_newer_thought():
    t = Thoughts(DictStore())
    t.keep("a")
    t.tick("a")
    t.keep("b")
    t.undo()
    assert t.kept == ["b"]


def test_broken_settings():
    for v in ("nope", "[1]", '{"kept": 3, "fresh": "x"}', '{"kept": [1, "", "ok"], "fresh": 9}'):
        t = Thoughts(DictStore(thoughts=v))
        assert t.kept in ([], ["ok"]) and t.fresh == len(t.kept)
