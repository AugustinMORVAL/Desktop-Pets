"""Someone who finds it hard to start and gets distracted: focus, the cushion, the thoughts it holds, the break, its game."""
import time

import pytest


# ---------------------------------------------------------------- what they do again and again
def home(user):
    """Home, with the choice of Focus open."""
    page = user.window("home")
    if not page.thing.isVisible():
        user.click(page, "Focus")
    return page


def write(field, words):
    """Typed at the end of a field. An emoji or an accent comes in as the system's keyboards send them: QTest has no key for it."""
    from PySide6.QtGui import QInputMethodEvent
    from PySide6.QtWidgets import QApplication
    e = QInputMethodEvent()
    e.setCommitString(words)
    QApplication.sendEvent(field, e)


def start(user, thing="", minutes=None):
    """From Home: the one thing typed, the length picked, Start. Gives the cushion."""
    page = home(user)
    if minutes:
        user.click(page, f"{minutes} min")
    write(page.thing, thing)
    user.click(page, "Start focusing")
    return cushion(user)


def cushion(user):
    c = user.panel.cushion
    assert c.isVisible(), "no cushion on the screen"
    return c


def everyone_out(user):
    user.click(user.window("home"), "Everyone out")


def time_up(user):
    """The minutes have gone by."""
    user.panel.focus.until = time.time()
    user.until(lambda: "Well done!" in cushion(user).words(), "the end of the focus")


def question(user, words="What next?"):
    """Time is up, and the hearts are gone: what the pet on the cushion asks."""
    time_up(user)
    user.panel.focus.until -= 3
    return user.until(lambda: words in user.bubble() and user.bubble(), words)


def answer(user, words):
    """A button of the bubble."""
    user.click(user.stage.bubble, words)


def answers(user):
    return [b.text() for b in user.buttons(user.stage.bubble)]


def break_over(user):
    user.panel.focus.until = time.time()
    user.until(lambda: not user.panel.focus.state, "the end of the break")


def cross(user, twice=True):
    """The ✕ of the cushion: it asks first."""
    from focus_timer import CROSS
    for _ in range(1 + twice):
        user.click(user.panel.cushion, at=CROSS.center().toPoint())


def tag(user, i=0):
    """A click on a tag that hangs under the cushion: the first, or the second."""
    from PySide6.QtCore import QPoint

    from focus_timer import NEXT, PX, UNDER, W
    user.click(cushion(user), at=QPoint(W // 2, round((UNDER[1] + NEXT * i + 7) * PX)))


def press(window, key, times=1):
    """A key, where the keyboard is in that window."""
    from PySide6.QtTest import QTest
    for _ in range(times):
        QTest.keyClick(window.focusWidget() or window, key)


def keys():
    from PySide6.QtCore import Qt
    return Qt


def hold(user, words):
    """A click on the cushion, the thought, Enter."""
    user.click(cushion(user))
    assert user.panel.box.isVisible()
    write(user.panel.box.edit, words)
    press(user.panel.box, keys().Key_Return)
    user.wait()


def drag(widget, dx, dy):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    a = widget.rect().center()
    QTest.mousePress(widget, Qt.LeftButton, pos=a)
    for k in (1, 2):  # the window follows the mouse, so where it is in there stays about the same
        QTest.mouseMove(widget, a + QPoint(dx, dy) / (3 - k))
    QTest.mouseRelease(widget, Qt.LeftButton, pos=a)


def kept(user):
    """The words of the thoughts that Home shows."""
    from PySide6.QtWidgets import QLabel
    seen = user.hub.page["home"].thoughts
    return [w.text().replace("\u200b", "") for w in seen.findChildren(QLabel, "rowTitle") if w.isVisible()]


# ---------------------------------------------------------------- starting
@pytest.mark.parametrize("minutes", [15, 25, 50])
def test_focus_from_home(user, minutes):
    """Each length: the cushion has it, Home too, and it is the usual one from then on, also after a restart."""
    c = start(user, minutes=minutes)
    assert c.words() == f"{minutes} min"
    assert f"{minutes} min left" in user.reads(user.hub.page["home"])
    user.reopen()
    assert not user.panel.cushion.isVisible()  # quitting ends the session
    assert f"Focus for {minutes} min" in user.panel.focus_btn.text()
    user.panel.show()
    user.click(user.panel, "Focus for")
    assert cushion(user).words() == f"{minutes} min"


def test_everyone_sleeps_and_one_is_on_the_cushion(user):
    """Every pet that is out falls asleep; one leaves the screen for the cushion, and comes back when it is over."""
    everyone_out(user)
    start(user)
    windows = {p: w[0] for p, w in user.stage.windows.items()}
    away = [p for p, w in windows.items() if not w.isVisible()]
    assert len(away) == 1 and len(windows) > 1
    assert all(w.life.pace == "asleep" for w in windows.values())
    user.click(user.hub.page["home"], "Stop")
    assert all(w.isVisible() and w.life.pace != "asleep" for w in windows.values())


def test_focus_from_a_pet_s_menu(user):
    everyone_out(user)
    pet = user.shop.out()[0]
    user.choose(user.menu(pet), "Focus for 25 min")
    assert cushion(user).words() == "25 min"
    pet = user.shop.on_screen()[0]
    user.choose(user.menu(pet), "Stop focusing (25 min left)")
    assert not user.panel.cushion.isVisible()


def test_focus_and_stop_from_the_pet_shop(user):
    user.panel.show()
    user.click(user.panel, "Focus for 25 min")
    assert cushion(user).words() == "25 min"
    user.click(user.panel, "Stop focusing (25 min left)")
    assert not user.panel.cushion.isVisible() and "Focus for 25 min" in user.reads(user.panel)


def test_only_one_focus_at_a_time(user):
    """During a focus, Home offers its end, not a second one."""
    start(user)
    page = user.window("home")
    assert not user.button(page, "Focus").isEnabled() and not page.thing.isVisible()
    user.click(page, "Stop")
    assert user.button(page, "Focus").isEnabled()


def test_focus_with_nobody_out(user):
    """Everyone is home: one sleeps on the cushion all the same, and goes home again afterwards."""
    user.click(user.window("home"), "All home")
    c = start(user)
    assert c.focus.pet in user.shop.names()
    assert answers(user) == [] and "brought you" in question(user)
    cross(user, twice=False)
    assert not user.shop.out() and not user.stage.windows


def test_focus_without_a_single_pet(user):
    """The cushion keeps the time for someone who has no pets. There is nobody to play with, and nothing breaks."""
    import shutil
    for d in user.folder.iterdir():
        shutil.rmtree(d) if d.is_dir() else None
    user.reopen()
    assert not user.shop.names()
    c = start(user, "Read")
    assert c.words() == "25 min"
    hold(user, "add a pet")
    time_up(user)
    assert user.notices[-1][0] == "Time's up, well done!"
    user.panel.focus.until -= 3
    user.until(lambda: "I kept your thought" in user.notices[-1][1], "word of the thought")
    user.click(c)
    cross(user, twice=False)
    assert not c.isVisible()


def test_the_keyboard_is_enough(user):
    """Home without the mouse: the tile, the one thing, Enter; then the keyboard is on Stop."""
    Qt = keys()
    page = user.window("home")
    user.button(page, "Focus").setFocus()
    press(user.hub, Qt.Key_Space)
    user.wait()
    for _ in range(20):
        if user.hub.focusWidget() is page.thing:
            break
        press(user.hub, Qt.Key_Tab)
    user.type(page.thing, "Write to Sam", enter=True)
    assert cushion(user).words() == "25 min"
    assert user.hub.focusWidget() is user.button(page, "Stop: Write to Sam")
    press(user.hub, Qt.Key_Space)
    user.wait()
    assert not user.panel.cushion.isVisible()


# ---------------------------------------------------------------- the one thing
def test_the_one_thing_hangs_under_the_cushion(user):
    """What they typed, whatever it is, on the cushion and on Home; forgotten when the focus is over."""
    thing = "Write <b>é🐾</b> & send it"
    c = start(user, thing)
    assert list(c.under().values()) == [thing] and thing in user.reads(user.hub.page["home"])
    assert "&lt;b&gt;é🐾&lt;/b&gt; &amp; send it" in c.toolTip()
    assert not c.grab().isNull()
    user.click(user.hub.page["home"], f"Stop: {thing}")
    page = home(user)
    assert page.thing.text() == ""
    user.click(page, "Start focusing")
    assert not c.under() and thing not in user.reads(page)


def test_nothing_or_only_spaces_is_fine(user):
    c = start(user, "    ")
    assert not c.under() and "You are focusing" in user.reads(user.hub.page["home"])


def test_a_very_long_thing(user):
    """200 letters: what fits is kept, and neither the cushion nor the window grows with it."""
    wide = user.window("home").width()
    c = start(user, "x" * 200)
    assert c.under() == {"thing": "x" * 80} and c.toolTip().count("x") >= 80
    assert user.window("home").width() == wide and user.hub.page["home"].scroll.horizontalScrollBar().maximum() == 0
    assert not c.grab().isNull()


def test_a_thing_from_today_is_ticked_on_the_cushion(user):
    """Picked instead of typed; a click on its tag ticks it on My list, another takes that back."""
    todo = user.hub.todo
    task = todo.add("Answer Léa <now>")
    page = home(user)
    user.click(page, "Answer Léa")
    assert page.thing.text() == "Answer Léa <now>"
    user.click(page, "Start focusing")
    assert "Click its tag to tick it" in cushion(user).toolTip()
    tag(user)
    assert todo.place_of(task.id) == "done" and "Not done after all?" in cushion(user).toolTip()
    assert not user.panel.box.isVisible()  # not taken for a click on the cushion
    tag(user)
    assert todo.place_of(task.id) == "today"
    question(user)  # in the break it can still be ticked
    tag(user)
    assert todo.place_of(task.id) == "done"
    user.reopen()
    assert [t.text for t in user.hub.todo.done] == ["Answer Léa <now>"]


def test_a_long_thing_from_today_can_be_ticked_too(user):
    """Longer than what the cushion's line holds, and with an emoji just where it is cut."""
    todo = user.hub.todo
    task = todo.add("a" * 79 + "🐾 and then the rest")
    page = home(user)
    user.click(page, "aaaa")
    user.click(page, "Start focusing")
    assert not cushion(user).grab().isNull()
    tag(user)
    assert todo.place_of(task.id) == "done"


# ---------------------------------------------------------------- the cushion
def test_the_cushion_stays_where_it_is_put(user):
    """Dragged, it doesn't open the box, and comes back there next time, also after a restart."""
    c = start(user)
    was = c.pos()
    drag(c, -200, -150)
    at = c.pos()
    assert at != was and not user.panel.box.isVisible()
    cross(user)
    start(user)
    assert cushion(user).pos() == at
    user.reopen()
    start(user)
    assert cushion(user).pos() == at


def test_a_cushion_left_on_a_screen_that_is_gone_comes_back(user):
    from PySide6.QtCore import QPoint, QSettings
    QSettings().setValue("focus/pos", QPoint(9000, 9000))
    c = start(user, "Read")
    assert c.screen().availableGeometry().contains(c.frameGeometry())


def test_its_tags_stay_in_sight_at_the_bottom_of_the_screen(user):
    """Left at the very bottom, it moves up as much as its tags need."""
    todo = user.hub.todo
    todo.add("Read")
    c = start(user)
    bottom = c.screen().availableGeometry().bottom()
    drag(c, -100, bottom - c.frameGeometry().bottom())
    hold(user, "a thing")
    cross(user)
    c = start(user, "Read")
    assert c.frameGeometry().bottom() <= bottom
    hold(user, "another")
    question(user)
    assert list(c.under()) == ["thing", "notes"] and c.frameGeometry().bottom() <= bottom


def test_the_cross_asks_first(user):
    c = start(user)
    cross(user, twice=False)
    assert c.words() == "Stop?" and c.isVisible()
    c.sure.setInterval(1)
    c.sure.start()
    user.until(lambda: c.words() == "25 min", "the cross to give up")
    c.sure.setInterval(4000)
    cross(user, twice=False)
    assert c.isVisible()  # it asks again
    cross(user, twice=False)
    assert not c.isVisible()


def test_a_double_click_on_the_cross_stops(user):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from focus_timer import CROSS
    c = start(user)
    QTest.mouseClick(c, Qt.LeftButton, pos=CROSS.center().toPoint())
    QTest.mouseDClick(c, Qt.LeftButton, pos=CROSS.center().toPoint())  # only its second press
    QTest.mouseRelease(c, Qt.LeftButton, pos=CROSS.center().toPoint())
    user.wait()
    assert not c.isVisible()


def test_stopping_early_brings_a_kind_word_and_nothing_else(user):
    start(user, "Read")
    cross(user)
    assert "That still counts." in user.bubble() and answers(user) == []
    assert not user.notices and not user.panel.treasures.found
    assert not user.panel.game.isVisible()


def test_the_time_stands_still_while_the_computer_sleeps(user):
    """An hour with the lid closed: as many minutes left as before."""
    c = start(user, minutes=15)
    real = time.time
    ticks = []
    user.panel.focus.subscribe(lambda: ticks.append(1))
    time.time = lambda: real() + 3600
    user.until(lambda: ticks, "the first second back")
    assert c.words() == "15 min" and user.panel.focus.state == "focus"
    time.time = real  # and the clock set back
    ticks.clear()
    user.until(lambda: ticks, "one more second")
    assert c.words() == "15 min"


def test_the_pet_on_the_cushion_is_removed(user):
    """Another takes its place, and the time goes on."""
    everyone_out(user)
    c = start(user)
    pet = c.focus.pet
    user.panel.remove_pet(pet)
    user.wait()
    assert c.isVisible() and c.focus.pet != pet and c.focus.pet in user.shop.names() and c.words() == "25 min"


def test_a_pet_let_out_during_a_focus_sleeps(user):
    start(user)
    everyone_out(user)
    assert {w[0].life.pace for w in user.stage.windows.values()} == {"asleep"}
    assert sum(not w[0].isVisible() for w in user.stage.windows.values()) == 1
    user.click(user.hub.page["home"], "All home")
    assert cushion(user).focus.pet


# ---------------------------------------------------------------- just 5 minutes
@pytest.mark.parametrize("where", ["home", "shop", "menu"])
def test_just_five_minutes(user, where):
    """From each place; the usual length stays as it was."""
    if where == "home":
        user.click(home(user), "Start just 5 minutes")
    elif where == "shop":
        user.panel.show()
        user.click(user.panel, "Just 5 minutes")
    else:
        user.choose(user.menu(user.shop.out()[0]), "Just 5 minutes")
    assert cushion(user).words() == "5 min"
    cross(user)
    assert "Focus for 25 min" in user.panel.focus_btn.text()


def test_keep_going(user):
    """After 5 minutes: 15 more, with the same pet and the same one thing, then the usual question."""
    page = home(user)
    user.type(page.thing, "Tidy the desk")
    user.click(page, "Start just 5 minutes")
    pet = cushion(user).focus.pet
    assert "brought you" in question(user, "Keep going?") and answers(user) == ["15 more", "Break time"]
    assert "That was 5 minutes, well done!" in user.reads(page)
    answer(user, "15 more")
    c = cushion(user)
    assert (c.words(), c.focus.pet, c.under()) == ("15 min", pet, {"thing": "Tidy the desk"})
    question(user)
    assert len(answers(user)) == 4 and "Focus for 25 min" in user.panel.focus_btn.text()


def test_break_time_after_five_minutes(user):
    user.click(home(user), "Start just 5 minutes")
    question(user, "Keep going?")
    answer(user, "Break time")
    assert "What would you like?" in user.bubble()
    assert [a.split(" ", 1)[1] for a in answers(user)] == ["Breathe", "Stretch", "Look away", "Play"]


def test_keep_going_from_home(user):
    page = home(user)
    user.click(page, "Start just 5 minutes")
    question(user, "Keep going?")
    user.click(page, "15 more")
    assert cushion(user).words() == "15 min" and user.bubble() == ""


# ---------------------------------------------------------------- hold this thought
def test_a_thought_is_held_and_given_back(user):
    """Click, type, Enter. Time is up: a tag says one waits, a click shows it on Home."""
    c = start(user, "Read")
    hold(user, "  buy   <b>é🐾</b> milk ")
    assert not user.panel.box.isVisible() and c.words() == "Got it."
    assert kept(user) == []  # not during the focus
    question(user)
    assert c.under() == {"notes": "1 thought"}
    user.hub.hide()
    tag(user)
    assert user.hub.isVisible() and kept(user) == ["buy <b>é🐾</b> milk"] and not c.under()


@pytest.mark.parametrize("where", ["home", "shop", "menu"])
def test_hold_a_thought_from_elsewhere(user, where):
    everyone_out(user)
    start(user)
    if where == "home":
        user.click(user.window("home"), "Hold a thought")
    elif where == "shop":
        user.panel.show()
        user.click(user.panel, "Hold this thought")
    else:
        user.choose(user.menu(user.shop.on_screen()[0]), "Hold this thought")
    user.type(user.panel.box.edit, "call mum", enter=True)
    user.click(user.hub.page["home"], "Stop") if user.hub.isVisible() else cross(user)
    assert user.bubble() == "That still counts. I kept your thought for you."
    answer(user, "Show me")
    assert kept(user) == ["call mum"]


def test_esc_keeps_nothing_but_the_words_are_still_there(user):
    Qt = keys()
    start(user)
    box = user.panel.box
    user.click(cushion(user))
    press(box, Qt.Key_Return)  # nothing typed
    assert not box.isVisible()
    user.click(cushion(user))
    user.type(box.edit, "half a tho")
    press(box, Qt.Key_Escape)
    assert not box.isVisible()
    user.click(cushion(user))
    assert box.edit.text() == "half a tho"
    user.type(box.edit, "ught", enter=True)
    question(user)
    assert cushion(user).under() == {"notes": "1 thought"}


def test_thoughts_survive_a_quit_in_the_middle(user):
    """The app quits during a focus: next time, a pet has what it was given."""
    start(user)
    hold(user, "water the plants")
    user.reopen()
    user.until(lambda: "I kept your thought for you." in user.bubble(), "the pet to tell", 15)
    answer(user, "Show me")
    assert kept(user) == ["water the plants"]


def test_thoughts_with_nobody_out(user):
    """No pet to tell on the screen: a notification does, and a click on it shows them."""
    user.click(user.window("home"), "All home")
    start(user)
    hold(user, "a thing")
    user.hub.hide()
    cross(user)
    assert user.notices[-1] == ("Desktop Pets", "I kept your thought for you. Click here to see.")
    user.tray.messageClicked.emit()
    user.wait()
    assert kept(user) == ["a thing"]


def test_the_tag_ignored_a_pet_tells_after_the_break(user):
    start(user)
    hold(user, "one")
    hold(user, "two")
    question(user)
    assert cushion(user).under() == {"notes": "2 thoughts"}
    break_over(user)
    assert user.bubble() == "I kept your 2 thoughts for you."
    answer(user, "Later")
    user.panel.show()
    user.click(user.panel, "Your thoughts (2)")
    assert kept(user) == ["one", "two"]


def test_thoughts_are_told_even_if_the_break_ends_in_an_exercise(user):
    """They stretch when the cushion leaves: that goes first, then a pet tells what it kept."""
    start(user)
    hold(user, "the bill")
    question(user)
    answer(user, "Breathe")
    break_over(user)
    user.click(user.window("home"), "Stop")
    assert user.bubble() and "kept" not in user.bubble()  # the kind word of the exercise
    user.stage.bubble.leave()
    user.until(lambda: "I kept your thought for you." in user.bubble(), "the pet to tell")


def test_copy_done_and_undo(user):
    """On Home: copy one, tick one, take it back, tick all, take that back; gone for good once they leave the page."""
    start(user)
    for words in ("milk", "a & b", "call Tom"):
        hold(user, words)
    cross(user)
    answer(user, "Show me")
    page = user.window("home")
    user.click(page, "Copy: a & b")
    assert user.app.clipboard().text() == "a & b"
    user.click(page, "Copy all")
    assert user.app.clipboard().text() == "milk\na & b\ncall Tom"
    user.click(page, "Done: a & b")
    assert kept(user) == ["milk", "call Tom"]
    user.click(page, "Undo")
    assert kept(user) == ["milk", "a & b", "call Tom"]
    user.click(page, "All done")
    assert kept(user) == []
    user.click(page, "Undo")
    assert len(kept(user)) == 3
    user.click(page, "All done")
    user.window("pets")
    assert "Your thoughts" not in user.reads(user.window("home"))
    user.reopen()
    assert not user.panel.thoughts.kept


def test_a_thought_moves_to_my_list(user):
    start(user)
    hold(user, "book the train")
    cross(user)
    answer(user, "Show me")
    user.click(user.hub.page["home"], "Add to my list: book the train")
    assert kept(user) == [] and [t.text for t in user.hub.todo.today] == ["book the train"]


def test_fifty_thoughts_and_no_more(user):
    """The 51st stays in the box, which says why. Home shows a few of them, then all."""
    start(user)
    for i in range(49):
        user.panel.thoughts.keep(f"thought {i}")
    hold(user, "the fiftieth")
    hold(user, "one too many")
    box = user.panel.box
    assert box.isVisible() and box.edit.text() == "one too many" and "My paws are full" in user.reads(box)
    press(box, keys().Key_Escape)
    cross(user)
    assert "I kept your 50 thoughts for you." in user.bubble()
    answer(user, "Show me")
    page = user.hub.page["home"]
    assert len(kept(user)) == 3
    user.click(page, "Show 47 more")
    assert len(kept(user)) == 50
    user.click(page, "Done: thought 0")
    assert len(kept(user)) == 49


def test_a_thought_of_200_letters(user):
    """It says that no more fits, and keeps the 200 letters. Its buttons stay in sight: it asks for no more room than an
    ordinary word. (How that fits the narrowest window depends on the fonts: tools/smoke.py measures it.)"""
    start(user)
    box = user.panel.box
    user.click(cushion(user))
    user.type(box.edit, "w" * 210)
    assert "as much as fits" in user.reads(box)
    press(box, keys().Key_Return)
    cross(user)
    answer(user, "Show me")
    assert kept(user) == ["w" * 200]
    page = user.hub.page["home"]
    assert page.scroll.horizontalScrollBar().maximum() == 0
    needs = page.thoughts.minimumSizeHint().width()
    user.click(page, "Done")
    user.panel.thoughts.keep("w" * 10)
    user.wait()
    assert needs <= page.thoughts.minimumSizeHint().width()


def test_a_long_paste_cut_in_the_middle_of_an_emoji(user):
    start(user)
    user.click(cushion(user))
    user.app.clipboard().setText("a" * 199 + "🐾🐾")
    user.panel.box.edit.paste()
    press(user.panel.box, keys().Key_Return)
    cross(user)
    answer(user, "Show me")
    assert kept(user)[0].startswith("a" * 199)
    user.click(user.hub.page["home"], "Copy")
    user.reopen()
    user.window("home")
    assert kept(user)[0].startswith("a" * 199)


def test_time_is_up_while_they_type(user):
    """The question waits for the end of the line; the thought is on the tag."""
    start(user)
    user.click(cushion(user))
    user.type(user.panel.box.edit, "not finis")
    time_up(user)
    user.panel.focus.until -= 3
    user.wait(1500)
    assert user.panel.box.isVisible() and user.bubble() == ""
    user.type(user.panel.box.edit, "hed", enter=True)
    user.until(lambda: "What next?" in user.bubble(), "the question")
    assert cushion(user).under() == {"notes": "1 thought"}


def test_stopped_while_they_type(user):
    """The cushion is gone, the box still there: what they keep is given back at once."""
    everyone_out(user)
    start(user)
    user.click(cushion(user))
    user.type(user.panel.box.edit, "late idea")
    user.click(user.window("home"), "Stop")
    user.type(user.panel.box.edit, "", enter=True)
    assert "I kept your thought for you." in user.bubble()


# ---------------------------------------------------------------- the break
def test_time_is_up(user):
    """The pets wake, one notification, a treasure on the shelf, and the question, on the cushion and on Home."""
    everyone_out(user)
    page = home(user)
    user.click(page, "Start focusing")
    words = question(user)
    assert [n[0] for n in user.notices] == ["Time's up, well done!"] and "25 minutes" in user.notices[0][1]
    assert words.startswith("I brought you ")
    assert all(w[0].life.pace != "asleep" for w in user.stage.windows.values())
    seen = user.reads(page)
    assert "Time's up, well done!" in seen and "Not now" in seen
    assert {"Breathe", "Stretch", "Look away"} <= {b.text() for b in user.buttons(page)}


def test_the_question_can_be_asked_again(user):
    """Left alone it fades; a click on the cushion, or on the notification, asks again, with no more treasures."""
    start(user)
    question(user)
    user.stage.bubble.leave()
    user.click(cushion(user))
    assert "What would you like?" in user.bubble()
    user.stage.bubble.leave()
    user.tray.messageClicked.emit()
    user.wait()
    assert "What would you like?" in user.bubble() and "brought" not in user.bubble()
    assert sum(user.panel.treasures.found.values()) == 1


def test_not_now_puts_the_cushion_away(user):
    page = home(user)
    user.click(page, "Start focusing")
    question(user)
    user.click(page, "Not now")
    assert not user.panel.cushion.isVisible() and user.bubble() == "" and "Not now" not in user.reads(page)
    assert set(user.shop.on_screen()) == set(user.shop.out())


def test_an_exercise_in_the_break_then_the_question_again(user):
    """The pet steps down for it, and the cushion waits; stopped, everything is offered again."""
    start(user)
    pet = cushion(user).focus.pet
    question(user)
    answer(user, "Stretch")
    assert user.stage.windows[pet][0].isVisible() and cushion(user)
    user.click(user.window("home"), "Stop: ")
    user.stage.bubble.leave()
    user.click(cushion(user))
    assert len(answers(user)) == 4


def test_a_new_focus_in_the_break(user):
    """Back to work at once, from Home: the question goes, and the pets sleep again."""
    start(user)
    question(user)
    c = start(user, "Round two")
    assert c.words() == "25 min" and user.bubble() == "" and c.under() == {"thing": "Round two"}


def test_a_new_focus_in_the_middle_of_an_exercise(user):
    start(user)
    question(user)
    answer(user, "Breathe")
    c = start(user)
    pet = c.focus.pet
    assert c.words() == "25 min" and not user.stage.windows[pet][0].isVisible()
    assert user.panel.exercises.pet is None
    user.click(user.hub.page["home"], "Stop")
    assert user.stage.windows[pet][0].isVisible()


# ---------------------------------------------------------------- the game
def play(user):
    """A finished focus, then Play."""
    start(user)
    question(user)
    answer(user, "Play")
    return user.until(lambda: user.panel.game.isVisible() and user.panel.game, "the game")


def go_on(game):
    """The offscreen desktop may not make it the active window."""
    game.paused = False


def run_into_something(user, game):
    """Until the pet bumps into the first thing."""
    def over():
        go_on(game)
        return game.game.state == "over"
    user.until(over, "a bump")


def test_a_stroll(user):
    """Someone new is offered a stroll: Space starts it, nothing is counted, Esc ends it, back to the cushion."""
    Qt = keys()
    game = play(user)
    assert not user.panel.cushion.isVisible()
    assert "Stroll" in game.message()[0] and next(b for b in user.buttons(game) if b.isChecked()).text() == "Stroll"
    press(game, Qt.Key_Space)
    assert not user.buttons(game) and "Esc to stop" in game.message()[1]
    press(game, Qt.Key_Up)  # a hop
    user.until(lambda: (go_on(game), game.game.up > 0)[1], "a hop")
    press(game, Qt.Key_Escape)
    user.wait()
    assert not game.isVisible() and cushion(user) and not user.panel.focus.best


def test_a_run_and_the_best_score(user):
    """→ and Space pick Run. The score is a new best, kept with who did it on Home, also after a restart; then Run is offered."""
    Qt = keys()
    game = play(user)
    press(game, Qt.Key_Right)
    press(game, Qt.Key_Space)
    run_into_something(user, game)
    best = game.game.score
    assert best > 0 and game.message()[0] == f"New best: {best}!"
    press(game, Qt.Key_Escape)
    line = f"Best run: {best}, with "
    assert line in user.reads(home(user))
    user.reopen()
    assert line in user.reads(home(user))
    game = play(user)
    assert next(b for b in user.buttons(game) if b.isChecked()).text() == "Run"


def test_run_again_and_again(user):
    """A press right after the bump is too soon; a moment later it starts again. A lower score isn't a best."""
    Qt = keys()
    game = play(user)
    user.click(game, "Run")
    run_into_something(user, game)
    user.panel.focus.score(9999, game.pet)
    press(game, Qt.Key_Space)
    assert game.game.state == "over"
    user.until(lambda: game.since > 0.7, "a breath")
    press(game, Qt.Key_Space)
    assert game.game.state == "running"
    run_into_something(user, game)
    assert "best 9999" in game.message()[1]


def test_the_break_ends_during_a_game(user):
    """The game goes on. After the bump there is no other, and it says so; closed, everyone is back on the screen."""
    Qt = keys()
    game = play(user)
    user.click(game, "Run")
    user.panel.focus.until = time.time()
    user.wait(1200)
    assert game.isVisible()
    run_into_something(user, game)
    assert "The break is over" in game.message()[1]
    user.until(lambda: game.since > 0.7, "a breath")
    press(game, Qt.Key_Space)
    assert game.game.state == "over"
    press(game, Qt.Key_Escape)
    user.wait()
    assert not game.isVisible() and not user.panel.cushion.isVisible()
    assert set(user.shop.on_screen()) == set(user.shop.out())


def test_the_game_waits_while_they_are_elsewhere(user):
    from PySide6.QtCore import QEvent
    game = play(user)
    user.click(game, "Stroll")
    game.isActiveWindow = lambda: False  # another app came in front
    user.app.sendEvent(game, QEvent(QEvent.ActivationChange))
    del game.isActiveWindow
    far = game.game.run
    user.wait(200)
    assert game.message() == ("Paused", "Click to go on") and game.game.run == far
    user.click(game)
    user.wait(100)
    assert game.game.run > far


def test_play_from_home(user):
    page = home(user)
    user.click(page, "Start focusing")
    question(user)
    user.click([b for b in user.buttons(page.focusing) if b.text() == "Play"][0])
    assert user.panel.game.isVisible() and user.bubble() == ""


def test_the_game_with_less_motion(user):
    """A slower stroll that hops only when asked."""
    user.shop.set_reduced(True)
    game = play(user)
    user.click(game, "Stroll")
    assert game.game.slow
    calm = game.game.speed
    press(game, keys().Key_Escape)
    user.shop.set_reduced(False)
    user.click(cushion(user))
    answer(user, "Play")
    user.click(game, "Stroll")
    assert game.game.speed > calm


def test_a_new_focus_closes_the_game(user):
    game = play(user)
    c = start(user)
    assert not game.isVisible() and c.words() == "25 min"


# ---------------------------------------------------------------- treasures
def test_treasures_are_on_the_shelf_for_good(user):
    """Two focuses, two treasures, on the shelf under Pets, also after a restart. One stopped early brings none."""
    def shelf():
        return [s.accessibleName() for s in user.window("treasures").shelf.spots if not s.accessibleName().startswith("An empty")]
    assert shelf() == []
    for _ in range(2):
        start(user)
        time_up(user)
        cross(user, twice=False)
    start(user)
    cross(user)
    seen = shelf()
    assert len(seen) == 2 and all(s.endswith(": 1") for s in seen)
    user.reopen()
    assert shelf() == seen


def test_put_away_at_once_the_treasure_is_still_shown(user):
    start(user)
    time_up(user)
    cross(user, twice=False)
    assert user.bubble().startswith("I brought you ")
