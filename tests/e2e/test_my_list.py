"""My list, as someone who forgets things and is quickly overwhelmed by lists uses it."""
import time
from datetime import datetime, timedelta

import pytest


# ---------------------------------------------------------------- what they do there
def tell(user, *things):
    """Types things into the page, one after the other. The page."""
    page = user.window("list")
    for words in things:
        page.text.clear()
        user.type(page.text, words, enter=True)
    return page


def today(user):
    return [t.text for t in user.hub.todo.today]


def later(user):
    return [t.text for t in user.hub.todo.later]


def done(user):
    return [t.text for t in user.hub.todo.done]


def press(user, key, times=1):
    """A key, wherever the keyboard is in the window."""
    from PySide6.QtTest import QTest
    for _ in range(times):
        QTest.keyClick(user.app.focusWidget() or user.hub, key)
        user.wait(10)


def paste(user, field, words):
    """As Ctrl+V does; also for what a test can't type, such as é or 🐾."""
    from PySide6.QtGui import QGuiApplication
    QGuiApplication.clipboard().setText(words)
    field.setFocus()
    field.selectAll()
    field.paste()
    user.wait()


def double_click(user, widget):
    """Two quick clicks at the same place in the window, whatever is there for the second one."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    QTest.mouseDClick(user.hub.windowHandle(), Qt.LeftButton, Qt.NoModifier, widget.mapTo(user.hub, widget.rect().center()))
    user.wait()


def step_field(page):
    """The line for a tiny step, in the one thing that is open."""
    return next(r.step for r in page.rows.values() if hasattr(r, "step"))


def at(user, day, hour, minute=0):
    """It is this time, that many days from now; also once the app is opened again."""
    import todo
    when = (datetime.now() + timedelta(days=day)).replace(hour=hour, minute=minute, second=0).timestamp()
    todo.Todo.__init__.__defaults__ = (lambda: when,)
    user.hub.todo.clock = lambda: when


def box_for(user):
    """Remember this…, from a pet's menu."""
    user.choose(user.menu(user.shop.out()[0]), "My list", "Remember this")
    box = user.panel.list_box
    assert box.isVisible()
    return box


def list_menu(user):
    """What My list offers in the pet shop: {its words: the entry}."""
    user.panel.show()
    user.click(user.panel.list_btn)
    entries = {a.text(): a for a in user.panel.asking.actions()}
    user.panel.asking.close()
    return entries


def answer(user, words):
    """Clicks a choice in what a pet says."""
    user.click(user.stage.bubble, words)


# ---------------------------------------------------------------- Today and Later
def test_an_empty_list_asks_for_nothing(user):
    """The first time: a kind word, and no button that has nothing to work on."""
    page = user.window("list")
    said = user.reads(page)
    assert "Nothing on your list" in said and "One small thing is plenty" in said
    assert "Pick one for me" not in said and "Undo" not in said and "Later" not in [b.text() for b in user.buttons(page)]


def test_the_fourth_thing_waits_in_later_and_the_page_says_so(user):
    page = tell(user, "water the plants", "call Tom", "find my keys")
    assert "It's in Today." in user.reads(page)
    tell(user, "sort the photos")
    assert "Today has its three things, so it waits in Later." in user.reads(page)
    assert today(user) == ["water the plants", "call Tom", "find my keys"]
    assert "sort the photos" not in user.reads(page), "Later is folded: it must not overwhelm"


def test_later_unfolds_and_folds_again(user):
    page = tell(user, "one", "two", "three", "four")
    user.click(page, "Show what waits in Later")
    assert "four" in user.reads(page)
    user.click(page, "Hide what waits in Later")
    assert "four" not in user.reads(page)


def test_moving_to_a_full_today_says_what_to_do(user):
    page = tell(user, "one", "two", "three", "four")
    user.click(page, "Show what waits in Later")
    user.click(page, "Move to Today: four")
    assert "Today has its three things. Move one to Later first." in user.reads(page) and later(user) == ["four"]
    user.click(page, "More: two")
    user.click(page, "Not today: two")
    user.click(page, "Move to Today: four")
    assert today(user) == ["one", "three", "four"] and later(user) == ["two"]


def test_adding_with_the_mouse_and_with_nothing_typed(user):
    page = user.window("list")
    user.click(page.add_btn)
    user.type(page.text, "   ", enter=True)
    assert "Nothing on your list" in user.reads(page)
    page.text.clear()
    user.type(page.text, "  buy   milk ")
    user.click(page.add_btn)
    assert today(user) == ["buy milk"] and page.text.text() == "" and page.focusWidget() is page.text


def test_the_same_thing_twice_is_there_once(user):
    page = tell(user, "call Tom", "call Tom")
    assert "It's on your list already." in user.reads(page) and today(user) == ["call Tom"]


def test_odd_letters_are_shown_as_typed_and_kept(user):
    odd = "<b>é🐾</b> & “Zoé”"
    page = user.window("list")
    paste(user, page.text, odd)
    user.click(page.add_btn)
    assert odd in user.reads(page)
    user.click(page, "Done: " + odd)
    assert f"“{odd}” is done." in user.reads(page)
    user.reopen()
    assert odd in user.reads(user.window("list")) and done(user) == [odd]


# ---------------------------------------------------------------- done, or not
def test_a_tick_goes_to_done_today_and_a_pet_is_glad(user):
    glad = []
    perform = user.stage.perform
    user.stage.perform = lambda pet, what, to=None: (glad.append(what), perform(pet, what, to))
    page = tell(user, "water the plants", "call Tom")
    user.click(page, "Done: call Tom")
    assert today(user) == ["water the plants"] and done(user) == ["call Tom"] and glad == ["treat"]
    assert "“call Tom” is done." in user.reads(page)
    user.click(page, "Undo")
    assert today(user) == ["water the plants", "call Tom"] and not done(user) and not page.undo.isVisible()


def test_a_ticked_box_puts_the_thing_back_where_it_was(user):
    page = tell(user, "one", "two", "three")
    user.click(page, "Done: one")
    user.click(page, "Not done after all: one")
    assert today(user) == ["one", "two", "three"] and not done(user)


def test_unticked_once_today_is_full_again_it_waits_in_later(user):
    page = tell(user, "one", "two", "three")
    user.click(page, "Done: one")
    tell(user, "four")
    user.click(page, "Not done after all: one")
    assert today(user) == ["two", "three", "four"] and later(user) == ["one"]


def test_a_nervous_double_click_ticks_one_thing_only(user):
    """The next thing slides under the mouse between the two clicks."""
    page = tell(user, "one", "two", "three")
    double_click(user, user.button(page, "Done: one"))
    assert done(user) == ["one"] and today(user) == ["two", "three"]


def test_a_double_click_removes_one_step_only(user):
    page = tell(user, "cook")
    user.click(page, "More: cook")
    for words in ("wash the rice", "boil the water", "set the table"):
        user.type(step_field(page), words, enter=True)
    double_click(user, user.button(page, "Remove the step: wash the rice"))
    said = user.reads(page)
    assert "wash the rice" not in said and "boil the water" in said and "set the table" in said


# ---------------------------------------------------------------- More
def test_five_tiny_steps_and_no_sixth(user):
    page = tell(user, "tidy the desk")
    user.click(page, "More: tidy the desk")
    user.click(step_field(page))
    for i in range(5):  # the keyboard stays in the line, for the next one
        user.type(page.focusWidget(), f"step {i}", enter=True)
    said = user.reads(page)
    assert all(f"step {i}" in said for i in range(5)) and "Add step" not in said
    user.click(page, "Less: tidy the desk")
    said = user.reads(page)
    assert "Next: step 0" in said and "step 1" not in said, "folded, only the next step"


def test_the_last_step_asks_and_never_ticks_by_itself(user):
    page = tell(user, "send the letter")
    user.click(page, "More: send the letter")
    for words in ("find a stamp", "post it"):
        user.type(step_field(page), words)
        user.click(page, "Add step: send the letter")
    user.click(page, "Less: send the letter")
    user.click(page, "Done: find a stamp")
    assert "Next: post it" in user.reads(page)
    user.click(page, "Done: post it")
    assert "All its steps are done. Is it done too?" in user.reads(page) and today(user) == ["send the letter"]
    user.click(page, "Yes, it's done: send the letter")
    assert done(user) == ["send the letter"]


def test_a_step_can_be_unticked_and_removed(user):
    page = tell(user, "cook")
    user.click(page, "More: cook")
    user.type(step_field(page), "wash the rice", enter=True)
    user.click(page, "Done: wash the rice")
    user.click(page, "Not done after all: wash the rice")
    user.click(page, "Remove the step: wash the rice")
    assert "wash the rice" not in user.reads(page)
    user.click(page, "Undo")
    assert "wash the rice" in user.reads(page)


def test_moving_up_and_down_stops_at_the_ends(user):
    page = tell(user, "one", "two", "three")
    user.click(page, "More: three")
    assert not user.button(page, "Move down: three").isEnabled()
    user.click(page, "Move up: three")
    user.click(page, "Move up: three")
    assert today(user) == ["three", "one", "two"] and not user.button(page, "Move up: three").isEnabled()
    user.click(page, "Move down: three")
    assert today(user) == ["one", "three", "two"]


def test_changing_the_words_and_changing_their_mind(user):
    from PySide6.QtCore import Qt
    page = tell(user, "call Tom")
    user.click(page, "More: call Tom")
    user.click(page, "Edit: call Tom")
    paste(user, page.focusWidget(), "call Zoé")
    press(user, Qt.Key_Escape)
    assert today(user) == ["call Tom"] and "call Tom" in user.reads(page), "Esc leaves it as it was"
    user.click(page, "Edit: call Tom")
    paste(user, page.focusWidget(), "call Zoé")
    user.click(page, "Save: call Tom")
    assert today(user) == ["call Zoé"] and "Changed." in user.reads(page)
    user.click(page, "Undo")
    assert today(user) == ["call Tom"]


def test_changing_the_words_to_nothing_changes_nothing(user):
    from PySide6.QtCore import Qt
    page = tell(user, "call Tom")
    user.click(page, "More: call Tom")
    user.click(page, "Edit: call Tom")
    page.focusWidget().selectAll()
    press(user, Qt.Key_Backspace)
    press(user, Qt.Key_Return)
    assert today(user) == ["call Tom"] and "Edit: call Tom" in [b.accessibleName() for b in user.buttons(page)]


def test_removing_and_taking_it_back(user):
    page = tell(user, "one", "two")
    user.click(page, "More: one")
    user.click(page, "Remove: one")
    assert "“one” is off the list." in user.reads(page) and today(user) == ["two"]
    user.click(page, "Undo")
    assert today(user) == ["one", "two"]


@pytest.mark.parametrize("words, minutes", [("Focus on it", 25), ("Just 5 minutes", 5)])
def test_starting_on_a_thing(user, words, minutes):
    """The focus is for that thing, and the list doesn't offer another one meanwhile."""
    page = tell(user, "write the report")
    user.click(page, "More: write the report")
    user.click(page, words + ": write the report")
    focus = user.panel.focus
    assert focus.state == "focus" and focus.thing == "write the report" and focus.length == minutes
    assert not user.button(page, "Focus on it: write the report").isEnabled()
    assert not page.pick_btn.isEnabled() and not page.enough_btn.isEnabled()
    tell(user, "buy bread")
    user.click(page, "Done: write the report")
    assert done(user) == ["write the report"] and today(user) == ["buy bread"], "the list itself can still be used"


def test_a_thing_in_later_can_be_started_too(user):
    page = tell(user, "one", "two", "three", "four")
    user.click(page, "Show what waits in Later")
    user.click(page, "More: four")
    user.click(page, "Focus on it: four")
    assert user.panel.focus.thing == "four"


def test_the_whole_page_with_the_keyboard(user):
    """Type, Tab to the box, Space to tick, Space again to take it back."""
    from PySide6.QtCore import Qt
    page = tell(user, "one", "two")
    page.text.setFocus()
    for _ in range(12):
        if page.focusWidget().accessibleName() == "Done: one":
            break
        press(user, Qt.Key_Tab)
    assert page.focusWidget().accessibleName() == "Done: one"
    press(user, Qt.Key_Space)
    assert done(user) == ["one"] and page.focusWidget() is page.undo
    press(user, Qt.Key_Space)
    assert today(user) == ["one", "two"]


# ---------------------------------------------------------------- Remember this
def test_remember_this_from_a_pet(user):
    """The box stays for another one, says where each went, and Esc closes it."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    box = box_for(user)
    for words, place in (("one", "Today"), ("two", "Today"), ("three", "Today"), ("four", "Later")):
        user.type(box.edit, words, enter=True)
        assert box.isVisible() and place in box.hint.text() and not box.edit.text()
    user.type(box.edit, "half a tho")
    QTest.keyClick(box.edit, Qt.Key_Escape)
    user.wait()
    assert not box.isVisible() and user.bubble() == "Got it. I'll remember."
    assert today(user) == ["one", "two", "three"] and later(user) == ["four"]
    assert box_for(user).edit.text() == "half a tho", "what wasn't finished is still there"


def test_remember_this_with_nothing_to_say(user):
    """Enter on an empty line closes the box; no pet pretends it kept something."""
    box = box_for(user)
    user.type(box.edit, "", enter=True)
    assert not box.isVisible() and not today(user) and "remember" not in user.bubble()


def test_remember_this_from_the_pet_shop_with_no_pet_out(user):
    user.shop.set_all(False)
    list_menu(user)["Remember this…"].trigger()
    box = user.panel.list_box
    assert box.isVisible()
    user.type(box.edit, "buy milk", enter=True)
    box.close()
    assert today(user) == ["buy milk"]


def test_remember_this_during_a_focus(user):
    """The focus goes on, and nobody comes to disturb it."""
    user.panel.focus.start(time.time(), 25)
    list_menu(user)["Remember this…"].trigger()
    box = user.panel.list_box
    user.type(box.edit, "ring the bank", enter=True)
    box.close()
    assert today(user) == ["ring the bank"] and user.panel.focus.state == "focus"


# ---------------------------------------------------------------- Pick one for me
def test_pick_one_another_one_and_begin(user):
    page = tell(user, "one", "two", "three", "four")
    user.click(page, "Pick one for me")
    first = user.bubble()
    assert "How about" in first and "four" not in first, "from Today while there is something"
    lit = [r for r in page.rows.values() if r.property("lit")]
    assert len(lit) == 1 and f"“{lit[0].task.text}”" in first, "the page points at it"
    for _ in range(5):
        before = user.bubble()
        answer(user, "Another one")
        assert user.bubble() != before
    picked = user.bubble()
    answer(user, "Just 5 minutes")
    focus = user.panel.focus
    assert focus.state == "focus" and focus.length == 5 and f"“{focus.thing}”" in picked


def test_pick_from_later_when_today_is_empty(user):
    """Later unfolds, so that the one picked can be seen."""
    page = tell(user, "one")
    user.click(page, "More: one")
    user.click(page, "Not today: one")
    assert "Nothing for today" in user.reads(page)
    user.choose(user.menu(user.shop.out()[0]), "My list", "Pick one for me")
    assert "“one”" in user.bubble() and "one" in user.reads(page)
    answer(user, "Not now")
    assert not user.bubble() and user.panel.focus.state != "focus"


def test_pick_from_an_empty_list(user):
    user.choose(user.menu(user.shop.out()[0]), "My list", "Pick one for me")
    assert user.bubble() == "Your list is empty, and that's fine."


def test_pick_with_no_pet_out(user):
    """One comes out to say it."""
    page = tell(user, "one")
    user.shop.set_all(False)
    user.wait()
    user.click(page, "Pick one for me")
    assert len(user.shop.out()) == 1 and "“one”" in user.bubble()


def test_no_picking_during_a_focus(user):
    tell(user, "one")
    user.panel.focus.start(time.time(), 25)
    words = list_menu(user)
    assert "Remember this…" in words and "Pick one for me" not in words and "Enough for today" not in words


# ---------------------------------------------------------------- Done today, and enough for today
def test_adding_something_they_did_and_taking_it_away(user):
    page = tell(user)
    user.type(page.did, "got up", enter=True)
    assert "That counts." in user.reads(page) and done(user) == ["got up"] and not page.did.text()
    user.type(page.did, "   ")
    user.click(page, "Add something you did")
    assert done(user) == ["got up"]
    user.click(page, "Take it away: got up")
    assert not done(user) and not today(user), "it never was on the list"


def test_the_next_day_begins_at_four(user):
    """The window stays open all night."""
    at(user, 1, 23)
    page = tell(user, "one", "two", "three", "four")
    user.click(page, "Done: one")
    at(user, 2, 3, 59)
    user.wait(1200)
    assert done(user) == ["one"] and "Done: two" in [b.accessibleName() for b in user.buttons(page)]
    at(user, 2, 4, 1)
    user.until(lambda: not done(user), "the new day")
    assert "Not done after all: one" not in [b.accessibleName() for b in user.buttons(page)]
    assert today(user) == ["two", "three"] and later(user) == ["four"], "nothing moves by itself"


def test_enough_for_today_and_going_on(user):
    page = tell(user, "one", "two")
    user.click(page, "Done: one")
    user.click(page, "Enough for today")
    said = user.reads(page)
    assert "That's enough for today" in said and "Here is what you did." in said and "one" in said and "two" not in said
    assert "Rest well" in user.bubble()
    assert today(user) == ["two"], "nothing changes on the list"
    user.click(page, "Back to my list")
    assert "two" in user.reads(page) and "That's enough for today" not in user.reads(page)
    tell(user, "three")
    assert today(user) == ["two", "three"]


def test_enough_for_today_from_a_pets_menu_with_nothing_done(user):
    user.choose(user.menu(user.shop.out()[0]), "My list", "Enough for today")
    page = user.hub.page["list"]
    assert user.hub.isVisible() and "Now it's time to rest." in user.reads(page) and "Rest well" in user.bubble()


def test_the_pets_have_a_nap_once_the_day_is_closed(user):
    lives = [user.stage.life(p) for p in user.shop.on_screen()]
    user.until(lambda: not any(life.airborne for life in lives), "the pets to land")
    user.click(user.window("list"), "Enough for today")
    user.until(lambda: all(life.cur[0] == "sleep" for life in lives), "the nap", seconds=20)


def test_a_pet_can_still_pick_one_after_the_day_was_closed(user):
    page = tell(user, "one")
    user.click(page, "Enough for today")
    user.choose(user.menu(user.shop.out()[0]), "My list", "Pick one for me")
    assert "“one”" in user.bubble()
    answer(user, "Just 5 minutes")
    assert user.panel.focus.thing == "one"
    user.click(page, "Back to my list")
    assert "Done: one" in [b.accessibleName() for b in user.buttons(page)]


def test_the_rest_goes_to_later_in_one_click(user):
    page = tell(user, "one", "two", "three", "four")
    user.click(page, "Enough for today")
    user.click(page, "Put the rest in Later")
    assert not today(user) and later(user) == ["one", "two", "three", "four"]
    assert "Moved to Later. It can wait." in user.reads(page)
    assert "Put the rest in Later" not in user.reads(page)
    user.click(page, "Undo")
    assert today(user) == ["one", "two", "three"] and later(user) == ["four"]


def test_a_new_morning_opens_on_the_list(user):
    """They closed the day and left the window open: in the morning, the list is there, not last night's goodbye."""
    at(user, 1, 23)
    page = tell(user, "one", "two")
    user.click(page, "Done: one")
    user.click(page, "Enough for today")
    at(user, 2, 8)
    user.until(lambda: not done(user), "the new day")
    said = user.reads(page)
    assert "That's enough for today" not in said and "two" in said


# ---------------------------------------------------------------- limits
def test_two_hundred_letters_and_no_more(user):
    page = user.window("list")
    paste(user, page.text, "word " * 60)
    assert len(page.text.text()) == 200 and "That's as much as fits in one." in user.reads(page)
    user.click(page.add_btn)
    assert len(today(user)) == 1


def test_a_long_word_or_link_never_pushes_the_page_wider(user):
    """It breaks into lines, so 200 letters need no more room than 48. (Not measured against the window: without a display,
    Windows has no fonts, and draws wide boxes for letters. tools/smoke.py does that, in a real session.)"""
    page, rooms = user.window("list"), []
    for n in (48, 200):
        paste(user, page.text, "x" * n)
        user.click(page.add_btn)
        assert len(today(user)[0]) == n
        user.click(page, "More: ")
        rooms.append(page.scroll.widget().minimumSizeHint().width())
        user.click(page, "Remove: ")
    assert rooms[0] == rooms[1]


def test_a_paste_cut_in_the_middle_of_a_paw(user):
    """🐾 is two letters for Qt: the cut may fall inside it."""
    page = user.window("list")
    paste(user, page.text, "x" * 199 + "🐾")
    user.click(page.add_btn)
    assert len(today(user)) == 1
    user.click(page, "Pick one for me")
    user.reopen()
    assert len(today(user)) == 1 and user.window("list").isVisible()


def test_a_hundred_things_in_later_then_the_pets_paws_are_full(user):
    todo = user.hub.todo
    for i in range(102):
        todo.add(f"thing {i}")
    page = tell(user, "thing 102")
    assert len(later(user)) == 100
    tell(user, "one too many")
    assert "My paws are full: tick some away first." in user.reads(page) and page.text.text() == "one too many"
    box = box_for(user)
    user.type(box.edit, "one too many", enter=True)
    assert box.isVisible() and "paws are full" in box.hint.text() and box.edit.text() == "one too many"
    box.close()
    user.click(page, "Done: thing 0")
    user.click(page.add_btn)
    assert today(user)[-1] == "one too many"


# ---------------------------------------------------------------- a thought, a restart, a night
def test_a_thought_moves_to_the_list(user):
    user.panel.thoughts.keep("look up that song")
    home = user.window("home")
    user.click(home, "Add to my list: look up that song")
    assert today(user) == ["look up that song"] and "look up that song" not in user.panel.thoughts.kept
    assert "It's in Today" in user.bubble()


def test_a_thought_stays_when_the_list_is_full(user):
    for i in range(103):
        user.hub.todo.add(f"thing {i}")
    user.panel.thoughts.keep("look up that song")
    user.click(user.window("home"), "Add to my list: look up that song")
    assert user.panel.thoughts.kept == ["look up that song"] and "paws are full" in user.bubble()


def test_everything_is_kept_after_a_quit(user):
    """They quit in the middle of writing a step."""
    page = tell(user, "one", "two", "three", "four")
    user.click(page, "More: two")
    user.type(step_field(page), "a step", enter=True)
    user.click(page, "Done: one")
    user.reopen()
    assert today(user) == ["two", "three"] and later(user) == ["four"] and done(user) == ["one"]
    page = user.window("list")
    assert "Next: a step" in user.reads(page) and "Undo" not in user.reads(page)
    user.click(page, "Not done after all: one")
    assert "one" in today(user)


def test_a_night_with_the_app_closed(user):
    page = tell(user, "one", "two")
    user.click(page, "Done: one")
    at(user, 1, 9)
    user.reopen()
    assert not done(user) and today(user) == ["two"]
    assert "one" not in user.reads(user.window("list")).split("\n")


def test_leaving_the_page_folds_things_again(user):
    page = tell(user, "one", "two")
    user.click(page, "More: one")
    user.click(page, "Remove: one")
    user.window("home")
    user.window("list")
    assert "Undo" not in user.reads(page) and today(user) == ["two"]


def test_less_motion(user):
    """A tick is still greeted, without a hop."""
    user.shop.set_reduced(True)
    lives = [user.stage.life(p) for p in user.shop.on_screen()]
    user.until(lambda: not any(life.airborne for life in lives), "the pets to land")
    page = tell(user, "one")
    user.click(page, "Done: one")
    assert done(user) == ["one"]
    for _ in range(20):
        user.wait(30)
        assert not any(life.airborne for life in lives)
