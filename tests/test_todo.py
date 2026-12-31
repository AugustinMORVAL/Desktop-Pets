import json
import random
from datetime import datetime

from test_shop import DictStore
from thoughts import LONGEST
from todo import MOST, STEPS, TODAY, Todo, short


def at(day, hour, minute=0):
    return datetime(2026, 5, day, hour, minute).timestamp()


def make(*texts, store=None, now=at(4, 10)):
    clock = [now]
    t = Todo(DictStore() if store is None else store, lambda: clock[0])
    t.at = lambda *when: clock.__setitem__(0, at(*when))
    for x in texts:
        t.add(x)
    return t


def texts(tasks):
    return [t.text for t in tasks]


def test_today_has_room_for_three_and_later_takes_the_rest():
    t = make("  buy   milk ", "b", "c", "d")
    assert texts(t.today) == ["buy milk", "b", "c"] and texts(t.later) == ["d"]
    assert t.undoing[0] == "Today has its three things, so it waits in Later."
    assert t.add("b") is t.today[1] and len(t.today) == TODAY  # not twice
    assert t.place_of(t.add("e", to="later").id) == "later" and t.undoing[0] == "It's in Later."
    assert not t.move(t.later[0].id, "today") and texts(t.later) == ["d", "e"]
    first = t.today[0]
    assert t.move(first.id, "later") and texts(t.later) == ["buy milk", "d", "e"]
    assert t.move(t.later[1].id, "today") and texts(t.today) == ["b", "c", "d"]
    assert t.get(first.id) is first and not t.move("nobody", "today")


def test_what_cannot_be_kept():
    t = make()
    assert t.add("  ") is None and t.add("x" * (LONGEST + 1)) is None and t.add("x" * LONGEST)
    for i in range(TODAY - 1 + MOST):
        assert t.add(str(i))
    assert t.add("one more") is None and t.add("0") and len(t.later) == MOST
    before = t.today[0].id
    t.tick(t.today[1].id)
    t.untick(t.done[0].id)  # what was there always finds its place back
    assert len(t.today) == TODAY and t.today[0].id == before


def test_every_change_is_on_the_disk_at_once():
    store = DictStore()
    t = make("a", "Call Zoé; \"today\", [really]", "c", "d", store=store)
    seen = []
    t.subscribe(lambda: seen.append(store["todo"]))
    a = t.today[0].id
    for change in (lambda: t.add("e"), lambda: t.add_step(a, "open the file"), lambda: t.add_step(a, "write one line"),
                   lambda: t.tick_step(a, 0), lambda: t.shift(a, 1), lambda: t.tick(a), lambda: t.add_done("got up"),
                   lambda: t.rename(t.later[0].id, "D"), lambda: t.move(t.later[1].id, "today"),
                   lambda: t.remove(t.today[0].id), t.rest_later, t.undo, lambda: t.untick(a)):
        n = len(seen)
        change()
        assert len(seen) == n + 1
        again = make(store=store)
        assert (again.today, again.later, again.done) == (t.today, t.later, t.done) and not again.damaged


def test_reorder():
    t = make("a", "b", "c")
    b = t.today[1].id
    t.shift(b, -1)
    assert texts(t.today) == ["b", "a", "c"]
    t.shift(b, -1)
    t.shift("nobody", 1)
    assert texts(t.today) == ["b", "a", "c"]
    t.shift(b, 1)
    t.shift(b, 1)
    assert texts(t.today) == ["a", "c", "b"]


def test_tick_and_not_done_after_all():
    t = make("a", "b", "c", "d")
    joys = []
    t.ticked = lambda: joys.append(1)
    b, d = t.today[1].id, t.later[0].id
    t.tick(b)
    t.tick(b)
    assert texts(t.today) == ["a", "c"] and texts(t.done) == ["b"] and joys == [1] and t.later  # nothing moves by itself
    t.add("e")
    t.untick(b)  # its place was taken: it waits on top of Later
    assert texts(t.today) == ["a", "c", "e"] and texts(t.later) == ["b", "d"] and not t.done
    t.tick(d)
    t.untick(d)
    assert texts(t.later) == ["b", "d"] and t.get(d).id == d
    t.add_done("got up")
    assert texts(t.done) == ["got up"] and len(joys) == 3
    t.untick(t.done[0].id)
    assert not t.done and t.place_of("nobody") is None


def test_undo():
    t = make("a", "b", "c")
    b = t.today[1].id
    was = texts(t.today)
    for change in (lambda: t.tick(b), lambda: t.remove(b), lambda: t.move(b, "later"), t.rest_later,
                   lambda: t.rename(b, "B")):
        change()
        assert t.undoing
        t.undo()
        assert texts(t.today) == was and not t.later and not t.done and t.get(b) and not t.undoing
        t.undo()  # once
        assert texts(t.today) == was
    t.add_step(b, "one")
    t.add_step(b, "two")
    t.remove_step(b, 0)
    t.undo()
    assert texts(t.get(b).steps) == ["one", "two"]
    t.tick_step(b, 0)
    t.undo()
    assert t.get(b).next_step().text == "one"
    t.remove(b)
    t.forget()
    t.undo()
    assert t.get(b) is None


def test_tiny_steps():
    t = make("a")
    a = t.today[0]
    assert not a.stepped() and a.next_step() is None
    for i in range(STEPS):
        assert t.add_step(a.id, f"step  {i}")
    assert not t.add_step(a.id, "one more") and not t.add_step(a.id, " ") and not t.add_step("nobody", "x")
    t.tick_step(a.id, 1)
    assert a.next_step().text == "step 0"
    for i in range(STEPS):
        t.tick_step(a.id, i)
    assert a.stepped() and t.place_of(a.id) == "today"  # ticking the last one doesn't tick the thing
    t.tick_step(a.id, 4, False)
    assert a.next_step().text == "step 4"
    t.tick_step(a.id, 9)
    t.remove_step(a.id, 9)


def test_the_next_day_begins_at_four():
    t = make("a", "b", "c", "d", now=at(4, 22))
    t.tick(t.today[0].id)
    left = texts(t.today), texts(t.later)
    t.at(5, 3, 59)
    assert not t.new_day() and texts(t.done) == ["a"]
    t.at(5, 4)
    assert t.new_day() and not t.done and (texts(t.today), texts(t.later)) == left
    t.add_done("late call")
    t.at(4, 23)  # flown west, or the clock was set back: nothing is lost
    assert t.new_day() and texts(t.done) == ["late call"]
    again = make(store=t.store, now=at(9, 12))  # the app was closed for days
    assert not again.done and (texts(again.today), texts(again.later)) == left


def test_ticking_after_midnight_starts_the_right_day():
    t = make("a", "b", now=at(4, 22))
    t.tick(t.today[0].id)
    t.at(5, 9)
    t.tick(t.today[0].id)
    assert texts(t.done) == ["b"]


def test_picking():
    t, rng = make(), random.Random(3)
    assert t.pick(rng) is None
    t.add("z", to="later")
    assert t.pick(rng).text == t.pick(rng).text == "z"  # the only one there is
    for x in "abc":
        t.add(x)
    last = None
    for _ in range(50):
        got = t.pick(rng).text
        assert got in "abc" and got != last
        last = got
    for x in list(t.today)[1:]:
        t.tick(x.id)
    assert {t.pick(rng).text for _ in range(6)} == {t.today[0].text, "z"}


def test_the_thing_a_focus_is_for():
    long = "word " * 30
    t = make("buy milk", long)
    assert t.find("buy  milk").text == "buy milk" and t.find("") is None and t.find("else") is None
    assert t.find(long[:80]) is t.today[1]
    paws = t.add("🐾" + "a" * 100)
    assert t.find("🐾" + "a" * 78) is paws  # as Qt cuts it: an emoji is two letters there
    t.remove(paws.id)
    milk = t.today[0].id
    t.tick(milk)
    assert t.find("buy milk").id == milk and t.place_of(milk) == "done"  # still found, to take it back
    t.add("buy milk")
    assert t.find("buy milk").id != milk


GOOD = {"id": "g", "text": "good", "steps": [["one", True], "bad", [1, 2], ["two", False]]}


def test_a_damaged_value_never_loses_the_rest():
    for raw in ("nope", "[1]", "3", "[" * 100_000):
        store = DictStore(todo=raw, todo_before=json.dumps({"today": [GOOD], "later": [], "done": [], "day": "2026-05-04"}))
        t = make(store=store)
        assert texts(t.today) == ["good"] and t.damaged and store["todo_damaged"] == raw
        t.add("x")
        assert not make(store=store).damaged and len(make(store=store).today) == 2
    raw = json.dumps({"today": [GOOD, 3, {"text": ""}, {"text": 5}, GOOD], "later": "?", "done": [{"text": "d"}], "day": 7})
    store = DictStore(todo=raw)
    t = make(store=store)
    assert texts(t.today) == ["good", "good"] and texts(t.done) == ["d"] and t.damaged and store["todo_damaged"] == raw
    assert [(s.text, s.done) for s in t.today[0].steps] == [("one", True), ("two", False)]
    assert t.today[0].id == "g" != t.today[1].id
    t.forget()
    assert not t.damaged


def test_more_than_three_from_elsewhere_waits_in_later():
    raw = json.dumps({"today": [{"text": x} for x in "abcde"], "later": [{"text": "f"}], "done": [], "day": "2026-05-04"})
    t = make(store=DictStore(todo=raw))
    assert texts(t.today) == list("abc") and texts(t.later) == list("def")


def test_short():
    assert short("abc") == "abc" and len(short("x" * 200)) == 60 and short("x" * 200).endswith("…")
