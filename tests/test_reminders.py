import json
import os
import random
import time
from datetime import datetime
from types import SimpleNamespace

import pytest

from exercises import Exercises
from focus import CHEER, Focus
from last_word import LastWord
from reminders import (AWAY, LONGEST, MOST, SNOOZE, Reminders, Teller, easy_moments, following, instant, moment_words)
from rough_day import RoughDay
from test_shop import DictStore, shop
from thoughts import Thoughts
from treasures import Treasures


@pytest.fixture
def zone():
    """Puts the computer in a time zone, as a flight or summer time does."""
    if not hasattr(time, "tzset"):
        pytest.skip("Windows can't be put in a time zone by a test")
    was = os.environ.get("TZ")

    def go(name):
        os.environ["TZ"] = name
        time.tzset()
    yield go
    os.environ.pop("TZ", None)
    if was is not None:
        os.environ["TZ"] = was
    time.tzset()


def at(text):
    return datetime.fromisoformat(text).timestamp()


def said_between(r, start, end, step=300):
    """When reminders came between two moments, on the clock of that place; each is ticked away at once."""
    out, now = [], start
    while now <= end:
        r.tick(now)
        for x in r.to_say(False):
            out.append(f"{datetime.fromtimestamp(now):%d %H:%M}")
            r.told([x])
            r.done(x)
        now += step
    return out


# ---------------------------------------------------------------- moments
def test_the_easy_moments_make_sense_at_any_hour():
    names = lambda t: [n for n, _ in easy_moments(at(t))]  # noqa: E731
    first = ["In 10 minutes", "In 1 hour"]
    assert names("2026-12-31T08:00:00") == first + ["This afternoon, 14:00", "Tomorrow, 9:00"]
    assert names("2026-12-31T13:00:00") == first + ["This evening, 19:00", "Tomorrow, 9:00"]
    assert names("2026-12-31T18:00:00") == first + ["Tomorrow, 9:00"]
    assert names("2026-12-31T01:00:00") == first + ["This morning, 9:00", "Tomorrow, 9:00"]
    assert easy_moments(at("2026-12-31T18:00:00"))[-1][1] == "2027-01-01T09:00:00"
    for hour in range(24):
        now = at(f"2026-02-28T{hour:02}:59:59")
        assert all(instant(m) > now for _, m in easy_moments(now))


def test_moments_in_words():
    now = at("2026-12-31T08:00:00")
    assert moment_words(now + 3600, now) == "today at 9:00"
    assert moment_words("2027-01-01T09:05:00", now) == "tomorrow at 9:05"
    assert moment_words("2027-01-02T19:00:00", now) == "Saturday 2 January at 19:00"
    assert moment_words("2028-01-02T19:00:00", now) == "Sunday 2 January 2028 at 19:00"


# ---------------------------------------------------------------- clocks
def test_every_day_goes_through_the_ends_of_months(zone):
    zone("Europe/Paris")
    r = Reminders(DictStore())
    r.add("water the plants", "2028-02-27T09:00:00", "day")
    assert said_between(r, at("2028-02-27T08:00:00"), at("2028-03-02T08:00:00")) == [
        "27 09:00", "28 09:00", "29 09:00", "01 09:00"]


def test_weekdays_leave_the_weekend_alone(zone):
    zone("Europe/Paris")
    r = Reminders(DictStore())
    x = r.add("stand-up", "2027-01-02T09:00:00", "weekday")  # picked on a Saturday
    assert x.at == "2027-01-04T09:00:00"
    assert said_between(r, at("2027-01-02T08:00:00"), at("2027-01-12T08:00:00"), 600) == [
        f"{d:02} 09:00" for d in (4, 5, 6, 7, 8, 11)]


def test_summer_time_loses_and_doubles_nothing(zone):
    zone("Europe/Paris")
    r = Reminders(DictStore())
    r.add("usual", "2026-03-28T09:00:00", "day")
    r.add("at night", "2026-03-28T02:30:00", "day")  # 2:30 doesn't exist on the 29th
    assert said_between(r, at("2026-03-28T00:00:00"), at("2026-03-30T12:00:00")) == [
        "28 02:30", "28 09:00", "29 03:30", "29 09:00", "30 02:30", "30 09:00"]
    r = Reminders(DictStore())
    r.add("usual", "2026-10-24T09:00:00", "day")
    r.add("at night", "2026-10-24T02:30:00", "day")  # 2:30 comes twice on the 25th
    assert said_between(r, at("2026-10-24T00:00:00"), at("2026-10-26T12:00:00")) == [
        "24 02:30", "24 09:00", "25 02:30", "25 09:00", "26 02:30", "26 09:00"]


def test_ten_minutes_are_ten_minutes_when_the_clocks_change(zone):
    zone("Europe/Paris")
    r = Reminders(DictStore())
    now = at("2026-03-29T01:55:00")
    r.tick(now)
    r.add("tea", now + 600)
    r.tick(now + 599)
    assert not r.to_say(False)
    r.tick(now + 600)
    assert len(r.to_say(False)) == 1


def test_another_time_zone_nine_is_nine_there(zone):
    zone("Europe/Paris")
    r = Reminders(DictStore())
    r.add("every day", "2026-06-01T09:00:00", "day")
    r.add("once", "2026-06-02T10:00:00")
    assert said_between(r, at("2026-06-01T08:00:00"), at("2026-06-01T20:00:00")) == ["01 09:00"]
    now = at("2026-06-01T20:00:00")
    zone("America/New_York")
    assert said_between(r, now, at("2026-06-02T20:00:00")) == ["02 09:00", "02 10:00"]
    now = at("2026-06-02T20:00:00")
    zone("Asia/Tokyo")  # where it is the 3rd, 9:00 sharp
    assert said_between(r, now, at("2026-06-04T10:00:00")) == ["03 09:00", "04 09:00"]


def test_a_clock_set_wrong_then_right():
    r = Reminders(DictStore())
    now = at("2026-06-01T09:00:00")
    r.tick(now - 10)
    daily, once = r.add("daily", "2026-06-01T09:00:00", "day"), r.add("once", now + 600)
    r.tick(now)
    r.told([daily])
    r.tick(now - 1800)  # half an hour back: 9:00 comes again, but it was said
    assert not r.to_say(False) and once.at == now + 600 - 1800
    r.tick(now + 400 * 86400)  # a year ahead for a moment
    assert daily.at.startswith("2027")
    r.tick(now + 7200)
    assert daily.at == "2026-06-02T09:00:00"
    late = r.add("next month", "2026-07-15T09:00:00", "day")  # its first time is left alone
    r.tick(now + 7205)
    assert late.at == "2026-07-15T09:00:00"


def test_asleep_for_days_it_comes_once():
    r = Reminders(DictStore())
    x = r.add("daily", "2026-06-01T09:00:00", "day")
    r.tick(at("2026-06-01T08:00:00"))
    r.tick(at("2026-06-05T11:00:00"))
    assert r.to_say(False) == [x] and x.at == "2026-06-06T09:00:00"
    assert following("2026-06-01T09:00:00", "weekday", at("2026-06-05T09:00:00")) == "2026-06-08T09:00:00"


# ---------------------------------------------------------------- what is kept
def test_it_survives_a_crash_at_any_point():
    store = DictStore()
    r = Reminders(store)
    r.add("  call   <b>Tom</b> ", 1000.0, anyway=True)
    r.add("daily", "2026-06-01T09:00:00", "day")
    again = Reminders(store)
    assert [vars(x) for x in again.all] == [vars(x) for x in r.all] and again.all[0].text == "call <b>Tom</b>"
    again.tick(1000)
    r = Reminders(store)
    assert [x.text for x in r.to_say(True)] == ["call <b>Tom</b>"]  # due, not said yet when it stopped
    r.told(r.to_say(True))
    assert Reminders(store).waiting()[0].waiting and Reminders(store).unseen() == 1


def test_a_broken_one_takes_nothing_else_with_it():
    good = {"text": "ok", "at": 5, "every": ""}
    bad = [7, None, {}, {"text": "a"}, {"text": 3, "at": 5}, {"text": "a", "at": "soon"}, {"text": "a", "at": True},
           {"text": "a", "at": 1e300}, {"text": "a", "at": float("nan")}, {"text": "a", "at": 5.0, "every": "day"},
           {"text": "a", "at": 5, "every": "year"}, {"text": "a", "at": 5, "every": []}, {"text": "a", "at": 5, "later": "x"}]
    raw = json.dumps([*bad, good])
    store = DictStore(reminders=raw)
    r = Reminders(store)
    assert [x.text for x in r.all] == ["ok"] and store["reminders_damaged"] == raw
    r.tick(10)
    assert len(Reminders(store).all) == 1 and store["reminders_damaged"] == raw
    assert Reminders(DictStore(reminders='[{"text": "lost its time", "at": null}]')).to_say(False)
    for v in ("nope", "{}", "3", '["'):
        assert Reminders(DictStore(reminders=v)).all == []


def test_limits():
    r = Reminders(DictStore())
    assert r.add("  ", 5.0) is None and len(r.add("x" * 500, 5.0).text) == LONGEST
    for i in range(MOST - 1):
        assert r.add("same", 5.0)
    assert r.full() and r.add("one more", 5.0) is None and len(r.all) == MOST


def test_done_in_ten_minutes_and_undo():
    r = Reminders(DictStore())
    now = at("2026-06-01T09:00:00")
    once, daily = r.add("once", now), r.add("daily", "2026-06-01T09:00:00", "day")
    r.tick(now)
    r.told(r.to_say(False))
    assert [x.when(now) for x in r.listed()] == ["Waiting", "Waiting"] and r.unseen() == 2
    r.snooze([once, daily], now)
    assert once.when(now) == "Today at 9:10" and daily.when(now) == "Today at 9:10, then every day at 9:00"
    assert not r.waiting() and not r.unseen()
    r.tick(now + SNOOZE)
    assert r.to_say(False) == [once, daily]
    r.told([once, daily])
    r.done(once)
    r.done(daily)
    assert r.all == [daily] and not daily.waiting and daily.when(now) == "Every day at 9:00"
    r.undo()
    assert daily.waiting
    r.done(daily)
    r.remove(daily)
    r.undo()
    assert r.all == [daily]
    r.forget()
    r.undo()
    assert r.all == [daily]
    r.snooze([once], now)  # the bubble of one that was removed meanwhile
    r.done(once)
    assert r.all == [daily]


def test_ten_minutes_and_then_every_day():
    r = Reminders(DictStore())
    now = at("2026-06-01T09:00:30")
    x = r.add("stretch", now + 600, "day")
    assert (x.later, x.at) == (now + 600, "2026-06-02T09:10:00")


def test_seen_in_the_list_no_sign():
    r = Reminders(DictStore())
    x = r.add("a", 100.0)
    r.tick(100)
    assert r.unseen() == 0  # not said yet: during a focus, no sign
    r.told([x])
    assert r.unseen() == 1
    r.look()
    assert r.unseen() == 0 and x.waiting
    r.tick(100 + AWAY + 1)
    assert not r.to_say(False)  # they know


# ---------------------------------------------------------------- who says it
def make(active="cat", **kw):
    s, store, stage = shop(active=active, **kw)
    f = Focus(s, store, random.Random(1))
    e = Exercises(s, f, random.Random(1))
    r, now = Reminders(store), SimpleNamespace(t=1000.0)
    t = Teller(r, s, f, e, RoughDay(s, e, random.Random(1)), random.Random(1), lambda: now.t)
    t.shown, t.noted = [], []
    t.show, t.note = lambda: t.shown.append(1), t.noted.append

    def tick(to):
        now.t = float(to)
        t.tick(now.t)
    tick(1000)
    return t, r, stage, tick


def test_a_pet_comes_over_then_says_it():
    t, r, stage, tick = make()
    r.add("call the dentist", 1100.0)
    tick(1099)
    assert stage.exercises is None
    tick(1100)
    assert stage.exercises == ("cat", "come_over") and stage.said is None
    tick(1105)
    stage.arrive()
    assert stage.said == ("cat", "You asked me: call the dentist") and list(stage.choices) == ["Done", "In 10 minutes"]
    stage.said = None
    tick(1110)
    assert stage.said is None and r.unseen() == 1  # ignored: it waits, without a word
    stage.choices["In 10 minutes"]()
    assert r.unseen() == 0
    tick(1110 + SNOOZE)
    stage.perform("cat", "sit")  # interrupted on its way: said all the same
    assert stage.said
    stage.choices["Done"]()
    assert not r.all and stage.calls[-1] == ("perform", "cat", "treat")


def test_less_motion_and_a_pet_that_leaves_on_its_way():
    t, r, stage, tick = make()
    t.shop.set_reduced(True)
    r.add("a", 1100.0)
    tick(1100)
    assert stage.exercises is None and stage.said == ("cat", "You asked me: a")
    t.shop.set_reduced(False)
    r.add("b", 1200.0)
    tick(1200)
    t.shop.toggle("cat")
    t.shop.toggle("pony")
    tick(1205)
    assert stage.exercises == ("pony", "come_over")
    tick(1205 + t.TRIP)  # it never got there
    stage.arrive()
    assert stage.said == ("pony", "You asked me: b")


def test_several_at_once_in_one_line():
    t, r, stage, tick = make()
    for x in "abc":
        r.add(x, 1100.0)
    tick(9000)
    stage.arrive()
    assert stage.said == ("cat", "3 things you asked me to remember") and list(stage.choices) == ["Show me"]
    stage.choices["Show me"]()
    assert t.shown and len(r.waiting()) == 3


def test_nobody_on_the_screen():
    t, r, stage, tick = make(active="")
    r.add("a", 1100.0)
    tick(1100)
    tick(1105)
    assert t.noted == ["You asked me: a"] and stage.said is None and r.unseen() == 1


def test_once_more_when_they_are_back_and_never_again():
    t, r, stage, tick = make()
    t.shop.set_reduced(True)
    r.add("a", 1100.0)
    tick(1100)
    for back in (True, False, False):
        stage.said = None
        tick(t.reminders.now + 60)
        assert stage.said is None
        tick(t.reminders.now + AWAY + 1)
        assert bool(stage.said) == back


def test_a_focus_first_with_its_last_words():
    t, r, stage, tick = make(active="cat,pony")
    f = t.focus
    LastWord(f, t.exercises, Treasures(t.shop, DictStore()), Thoughts(DictStore()))
    r.add("later", 1100.0)
    r.add("now please", 1200.0, anyway=True)
    f.start(1000, 15)
    tick(1100)
    assert stage.said is None and not r.unseen()
    tick(1200)
    assert stage.said[1] == "You asked me: now please" and stage.exercises is None  # nobody walks about
    stage.said = None
    f.tick(1000)
    f.until, f.now = 1300, 1299
    f.tick(1300)
    tick(1301)
    assert f.owed and stage.exercises is None  # hearts, then the pet on the cushion asks: before anything else
    f.tick(1300 + CHEER)
    t.busy = lambda: True  # its bubble
    tick(1310)
    assert stage.exercises is None
    t.busy = lambda: False
    f.play()
    tick(1330)
    assert stage.exercises is None  # nor during the game
    f.leave_game()
    tick(1340)
    stage.arrive()
    assert stage.said[1] == "You asked me: later"


def test_only_the_cushion_is_there():
    t, r, stage, tick = make()
    t.focus.start(1000)
    r.add("a", 1100.0, anyway=True)
    tick(1100)
    assert stage.said == ("cat", "You asked me: a") and not t.noted


def test_quiet_on_a_rough_day_and_during_an_exercise():
    t, r, stage, tick = make()
    r.add("a", 1100.0)
    t.shop.set_resting(True)
    tick(1100)
    assert stage.said is None and stage.exercises is None
    x = r.add("anyway", 1150.0, anyway=True)
    t.rough.arrives = 1200
    tick(1150)
    assert stage.said is None  # its first words go first
    t.rough.arrives = None
    tick(1155)
    assert stage.said == ("cat", "You asked me: anyway") and x.waiting
    t.shop.set_resting(False)
    t.exercises.start("breathe")
    tick(1200)
    assert stage.exercises == ("cat", "breathe")
    t.exercises.stop()
    tick(1205)
    assert stage.exercises == ("cat", "come_over")


def test_changed_it_keeps_its_place():
    r = Reminders(DictStore())
    a, b = r.add("a", 5.0), r.add("b", 6.0)
    c = r.add("c", 7.0, instead=a)
    assert r.all == [c, b]
    assert r.add("d", 8.0, instead=a) in r.all and len(r.all) == 3  # the other was ticked away meanwhile
