import os

import pytest

from ai_tools import DONE, FAILED, NEEDS, WORKING, Sessions
from companion import WAIT, Companion
from test_shop import DictStore, FakeStage
from shop import Shop

ROSTER = [("cat", "cat"), ("puppy", "dog")]


class Stage(FakeStage):
    def __init__(self):
        super().__init__()
        self.bubbles, self.breathes = {}, set()

    def say(self, pet, text, tone):
        assert pet in self.out
        self.bubbles[pet] = text

    def perform(self, pet, action, **how):
        super().perform(pet, action)
        if action == "breathe":
            self.breathes.add(pet)

    def breathing(self, pet):
        return pet in self.breathes


class Day:
    """A companion, a clock and a signals folder."""

    def __init__(self, folder, **store):
        self.folder, self.now = folder, 10_000.0
        self.store, self.stage = DictStore(active="cat,puppy", **store), Stage()
        self.shop = Shop(ROSTER, self.store, self.stage)
        self.it = Companion(self.shop, self.store, Sessions(folder), self.now)

    def later(self, seconds):
        self.now += seconds
        self.it.tick(self.now)

    def signal(self, state, name="claude-1", folder="app"):
        f = self.folder / name
        f.write_text(f"{state}\n/work/{folder}\n")
        os.utime(f, (self.now, self.now))
        self.it.tick(self.now)

    def bubble(self, pet="cat"):
        return self.stage.bubbles.get(pet, "")


@pytest.fixture
def day(tmp_path):
    return Day(tmp_path)


def test_focus_puts_pets_to_sleep_then_a_break_wakes_them_then_it_starts_over(day):
    day.it.start_focus()
    assert day.shop.rest == "asleep" and "25 min" in day.it.status()
    day.later(25 * 60)
    assert day.it.phase == "break" and day.shop.rest is None and "break" in day.bubble()
    day.later(5 * 60)
    assert day.it.phase == "focus" and day.shop.rest == "asleep"
    day.it.stop_focus()
    assert day.shop.rest is None and day.bubble() == ""


def test_lengths_are_remembered(day, tmp_path):
    day.it.set("focus", 50)
    day.it.set("wait_tip", True)
    again = Companion(day.shop, day.store, Sessions(tmp_path), 0)
    assert again.settings["focus"] == 50 and again.settings["wait_tip"] is True
    day.store["day/focus"] = "7"  # not a length we offer
    assert Companion(day.shop, day.store, Sessions(tmp_path), 0).settings["focus"] == 25


def test_a_tool_that_needs_you_stays_told_until_it_goes_on(day):
    day.signal(WORKING)
    assert day.bubble() == ""
    day.signal(NEEDS)
    day.later(600)
    assert day.bubble() == "Claude Code needs you (app)"
    day.signal(WORKING)
    assert day.bubble() == ""


def test_only_long_work_is_worth_saying_it_is_done(day):
    day.signal(WORKING)
    day.later(5)
    day.signal(DONE)
    assert day.bubble() == ""
    day.signal(WORKING)
    day.later(40)
    day.signal(DONE)
    assert day.bubble() == "Claude Code is done (app)" and ("perform", "cat", "treat") in day.stage.calls
    day.later(20)
    assert day.bubble() == ""


def test_done_is_never_told_when_the_user_says_so(day):
    day.it.set("finished", -1)
    day.signal(WORKING)
    day.later(400)
    day.signal(DONE)
    assert day.bubble() == ""


def test_focus_holds_back_what_can_wait_and_tells_it_all_at_the_break(day):
    day.it.start_focus()
    for name in ("claude-1", "codex-2"):
        day.signal(WORKING, name)
    day.later(100)
    for name in ("claude-1", "codex-2"):
        day.signal(DONE, name)
    assert day.bubble() == ""
    day.signal(NEEDS, "claude-3")
    assert "needs you" in day.bubble()  # that one can't wait
    day.signal(WORKING, "claude-3")
    day.later(25 * 60)
    assert day.bubble() == "Time for a break: 5 minutes. Breathe with me?\n2 AI tools are done"


def test_nothing_gets_through_quiet_time_but_nothing_is_lost(day):
    day.signal(NEEDS)
    day.it.start_quiet()
    assert day.bubble() == "" and day.shop.rest == "asleep"
    day.signal(FAILED, "codex-2")
    assert day.bubble() == ""
    day.it.end_quiet()
    day.later(1)
    assert day.bubble() == "Claude Code needs you (app)\nCodex hit a problem (app)"
    day.later(600)
    assert "needs you" in day.bubble()  # and it still stays until it is dealt with, or clicked


def test_what_no_longer_holds_after_quiet_time_is_not_told(day):
    day.it.start_quiet()
    day.signal(NEEDS)
    day.signal(WORKING)
    day.it.end_quiet()
    day.later(1)
    assert day.bubble() == ""


def test_a_tool_speaks_through_its_pet_even_renamed_or_through_another_if_it_is_home(day):
    day.it.choose_pet("claude", "puppy")
    day.signal(NEEDS)
    assert "needs you" in day.bubble("puppy") and day.bubble("cat") == ""
    day.shop.rename("puppy", "rex", "dog")
    day.later(1)
    assert day.it.pet_for("claude") == "rex" and day.it.chosen_pet("claude") == "rex"
    day.shop.toggle("rex")
    day.later(1)
    assert "needs you" in day.bubble("cat")
    day.shop.set_all(False)
    day.later(1)  # nobody out: nobody speaks


def test_clicking_a_bubble_takes_it_away(day):
    day.signal(NEEDS)
    day.it.clicked("cat")
    day.later(5)
    assert day.bubble() == ""


def test_the_wait_becomes_a_breath_when_asked_for(day):
    day.signal(WORKING)
    day.later(WAIT + 1)
    assert day.bubble() == ""  # off unless turned on
    day.it.set("wait_tip", True)
    day.later(1)
    assert "Breathe with me?" in day.bubble()
    day.it.clicked("cat")
    assert day.it.breathing == "cat" and day.bubble() == ""
    day.signal(NEEDS)
    assert day.bubble() == ""  # not in the middle of a breath
    day.stage.breathes.clear()
    day.later(1)
    assert "needs you" in day.bubble()


def test_less_motion_keeps_pets_still_unless_told_not_to(day):
    day.it.set_reduced_motion(True)
    assert day.shop.rest == "still"
    day.it.start_focus()
    assert day.shop.rest == "asleep"
    day.it.stop_focus()
    day.it.set("less_motion", False)
    assert day.shop.rest is None
