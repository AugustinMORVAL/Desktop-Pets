"""Someone who must not forget a call: they ask a pet, get on with a busy day, and are told."""
import os
import time
from datetime import datetime, timedelta

import pytest
from PySide6.QtCore import QCoreApplication, QPoint, QPointF, Qt
from PySide6.QtGui import QInputMethodEvent, QMouseEvent
from PySide6.QtTest import QTest

REAL, AHEAD = time.time, [0]
time.time = lambda: REAL() + AHEAD[0]  # before the app is there: it keeps the function
YELLOW = "#ffc35c"
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
          "December")  # the app speaks English everywhere


# ---------------------------------------------------------------- their day
def pass_time(user, seconds=0, to=None):
    """The clock goes on, or to a moment; then the app has its next look at it, as it does every five seconds."""
    AHEAD[0] = to.timestamp() - REAL() if to else AHEAD[0] + seconds
    user.panel.look_around.timeout.emit()
    user.wait()


def sleep_laptop(user, seconds):
    """The lid is closed: nothing looks at the clock until it is opened again."""
    user.panel.look_around.stop()
    pass_time(user, seconds)
    user.panel.look_around.start()


def tomorrow_at(hour, minute=0, days=1):
    return datetime.combine(datetime.fromtimestamp(time.time()).date() + timedelta(days=days),
                            datetime.min.time()).replace(hour=hour, minute=minute)


def ask(user, words=None, moment=None):
    """Remind me… from a pet's menu. The box that opens, unless they went on and picked a moment."""
    user.choose(user.menu(user.shop.on_screen()[0]), "My list", "Remind me…")
    box = user.panel.remind_box
    assert box.isVisible()
    if words:
        user.type(box.edit, words)
    if moment:
        user.click(box, moment)
        assert not box.isVisible()
        user.stage.bubble.leave()  # "Got it", read
    return box


def told(user, words="You asked me: "):
    """Waits for a pet to walk over and say it."""
    def said():
        text = user.bubble()
        return words in text and text
    return user.until(said, f"a pet to say {words!r}", 40)


def silent(user, times=3):
    """However often the app looks, no pet says anything of a reminder."""
    for _ in range(times):
        pass_time(user, 5)
        user.wait(150)
        assert "ask" not in user.bubble() and not user.panel.teller.coming
    return True


def ignore(user):
    """They don't answer: the bubble fades by itself."""
    user.stage.bubble.wait.start(1)
    user.until(lambda: not user.bubble(), "the bubble to fade")


def dot(user):
    """Whether the icon has the yellow dot."""
    return user.tray.icon().pixmap(64, 64).toImage().pixelColor(50, 14).name() == YELLOW


def reminders(user):
    """The reminders on the My list page."""
    page = user.window("list")
    return page.others.reminders


def letters(field, words):
    """Letters that aren't on every keyboard: they come as from an emoji picker or a dead key."""
    e = QInputMethodEvent()
    e.setCommitString(words)
    QCoreApplication.sendEvent(field, e)


def set_when(user, box, when):
    """A day from the calendar, a time typed in, and Set."""
    box.day.setDate(when.date())
    box.hour.setFocus()
    for section, digits in ((box.hour.Section.HourSection, f"{when:%H}"), (box.hour.Section.MinuteSection, f"{when:%M}")):
        box.hour.setSelectedSection(section)
        user.type(box.hour, digits)
    user.click(box, "Remind me on this day, at this time")


def every_day_at_nine(user, words, kind="Every day", first=None):
    """From tomorrow, unless told."""
    box = ask(user, words)
    user.click(box, "Every day, or even while I focus…")
    user.click(box, kind)
    set_when(user, box, first or tomorrow_at(9))
    user.stage.bubble.leave()


def double_click(user, page, name):
    """The second click goes to whatever is under the mouse by then."""
    b = user.button(page, name)
    window = b.window()
    user.hub.page["list"].scroll.ensureWidgetVisible(b)
    user.wait()
    at = b.mapTo(window, b.rect().center())
    user.click(b)
    under = window.childAt(at)
    for kind in (QMouseEvent.MouseButtonDblClick, QMouseEvent.MouseButtonRelease):
        user.app.sendEvent(under, QMouseEvent(kind, QPointF(under.mapFrom(window, at)), QPointF(window.mapToGlobal(at)),
                                              Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
    user.wait()


# ---------------------------------------------------------------- asking
def test_a_call_in_ten_minutes(user):
    """The usual one: a pet's menu, a few words, one click; ten minutes later a pet says it, and it's done."""
    box = ask(user, "call the dentist")
    user.click(box, "In 10 minutes")
    assert not box.isVisible() and user.bubble().startswith("Got it: ")
    user.stage.bubble.leave()
    pass_time(user, 9 * 60)
    assert silent(user)
    pass_time(user, 60)
    assert told(user) == "You asked me: call the dentist"
    user.click(user.stage.bubble, "Done")
    assert not user.bubble() and "call the dentist" not in user.reads(reminders(user))


def test_in_ten_minutes_again(user):
    ask(user, "tea", "In 1 hour")
    pass_time(user, 3601)
    told(user)
    user.click(user.stage.bubble, "In 10 minutes")
    assert not dot(user) and silent(user)
    pass_time(user, 10 * 60)
    assert told(user) == "You asked me: tea"


def test_from_the_pet_shop(user):
    """The Mac's pop-up under the menu-bar icon: My list, then Remind me…"""
    from PySide6.QtCore import QRect
    user.panel.popup_at(QRect(300, 0, 20, 20))
    user.wait()
    user.panel.ask = lambda button, fill: (setattr(user, "asked", user.pets.QMenu()), fill(user.asked))
    user.click(user.panel, "My list")
    next(a for a in user.asked.actions() if a.text() == "Remind me…").trigger()
    user.wait()
    assert user.panel.remind_box.isVisible() and not user.panel.isVisible()


def test_from_the_page_and_from_a_thing_on_the_list(user):
    page, box = user.window("list"), user.panel.remind_box
    user.click(page.others.reminders, "Remind me…")
    assert box.isVisible() and box.edit.text() == ""
    QTest.keyClick(box.edit, Qt.Key_Escape)
    assert not box.isVisible()
    letters(page.text, "ring Zoé")
    user.click(page.add_btn)
    user.click(page, "More: ring Zoé")
    user.click(page, "Remind me: ring Zoé")
    assert box.edit.text() == "ring Zoé"
    user.click(box, "Tomorrow, 9:00")
    assert user.bubble() == "Got it: tomorrow at 9:00."
    assert "Tomorrow at 9:00" in user.reads(page.others.reminders)


def test_no_words_nothing_is_set(user):
    box = ask(user)
    user.click(box, "In 10 minutes")
    user.type(box.edit, "   ", enter=True)
    assert box.isVisible() and "First a few words" in user.reads(box)
    assert "Nothing to remember yet" in user.reads(reminders(user))


def test_what_was_typed_is_there_when_they_come_back(user):
    box = ask(user, "call mum")
    QTest.keyClick(box.edit, Qt.Key_Escape)
    assert not box.isVisible()
    assert ask(user).edit.text() == "call mum"


def test_two_hundred_letters_and_odd_ones(user):
    """What they typed is said as typed: no more than 200 letters, and no letter means anything to the app."""
    box = ask(user, "x" * 300)
    assert len(box.edit.text()) == 200 and "as much as fits" in user.reads(box)
    box.edit.selectAll()
    letters(box.edit, "<b>é🐾</b> & co")
    user.click(box, "In 10 minutes")
    user.stage.bubble.leave()
    assert "<b>é🐾</b> & co" in user.reads(reminders(user))
    pass_time(user, 601)
    assert told(user) == "You asked me: <b>é🐾</b> & co"


def test_with_the_keyboard_only(user):
    """Words, Enter, and Enter again on the first moment; Esc closes from anywhere in the box."""
    box = ask(user, "stretch")
    QTest.keyClick(box.edit, Qt.Key_Return)
    user.wait()
    assert box.isVisible() and box.focusWidget().text() == "In 10 minutes"  # nothing set before they choose
    QTest.keyClick(box.focusWidget(), Qt.Key_Return)
    assert not box.isVisible()
    assert "stretch" in user.reads(reminders(user))
    user.stage.bubble.leave()
    box = ask(user)
    user.click(box, "Every day, or even while I focus…")
    for w in (box.day, box.hour, box.anyway, box.more):
        w.setFocus()
        QTest.keyClick(w, Qt.Key_Escape)
        assert not box.isVisible(), w
        box.show()


# ---------------------------------------------------------------- another time, or every day
def test_a_day_and_a_time_of_their_choice(user):
    box = ask(user, "train")
    day = tomorrow_at(17, days=3)
    set_when(user, box, day.replace(minute=45))
    assert f"{day.day} {MONTHS[day.month - 1]} at 17:45" in user.reads(reminders(user))
    user.stage.bubble.leave()
    pass_time(user, to=day.replace(minute=44))
    assert silent(user)
    pass_time(user, to=day.replace(minute=46))
    assert told(user) == "You asked me: train"


def test_a_moment_that_has_passed(user):
    box = ask(user, "too late")
    pass_time(user, 2 * 86400)  # the box stayed open
    user.click(box, "Remind me on this day, at this time")
    assert box.isVisible() and "passed already" in user.reads(box)


def test_every_day(user):
    """It comes back the day after, whether it was done or not, and says it isn't for anything vital."""
    box = ask(user, "water the plants")
    user.click(box, "Every day, or even while I focus…")
    assert "medicine" not in user.reads(box)
    user.click(box, "Every day")
    assert "Please don't count on this for medicine" in user.reads(box)
    set_when(user, box, tomorrow_at(9))
    user.stage.bubble.leave()
    assert "Every day at 9:00" in user.reads(reminders(user))
    user.hub.hide()
    nine = tomorrow_at(9, 1)
    for i in range(2):
        pass_time(user, to=nine + timedelta(days=i))
        told(user)
        user.click(user.stage.bubble, "Done")
        user.stage.bubble.leave()
    assert "Every day at 9:00" in user.reads(reminders(user))


def test_weekdays_leave_the_weekend_alone(user):
    friday = next(d for d in (tomorrow_at(9, days=n) for n in range(1, 9)) if d.weekday() == 4)
    every_day_at_nine(user, "stand-up", "Weekdays", friday)
    pass_time(user, to=friday + timedelta(minutes=1))
    told(user)
    user.click(user.stage.bubble, "Done")
    user.stage.bubble.leave()
    for days in (1, 2):
        pass_time(user, to=friday + timedelta(days=days, minutes=1))
        assert silent(user, 1)
    pass_time(user, to=friday + timedelta(days=3, minutes=1))
    assert told(user) == "You asked me: stand-up"


# ---------------------------------------------------------------- not answered
def test_left_to_fade_it_waits_with_a_dot(user):
    """No nagging: a dot on the icon until they have seen it, and a line in the menus that takes them there."""
    ask(user, "call back", "In 10 minutes")
    assert not dot(user)
    pass_time(user, 601)
    told(user)
    ignore(user)
    assert dot(user) and "1 reminder waiting" in user.tray.toolTip() and silent(user)
    user.choose(user.menu(user.shop.on_screen()[0]), "My list", "1 reminder waiting")
    page = user.hub.page["list"]
    assert page.isVisible() and "Waiting" in user.reads(page.others.reminders)
    user.until(lambda: not page.others.reminders.visibleRegion().isEmpty(), "the reminders to be in sight")
    user.hub.activateWindow()
    user.until(lambda: not dot(user), "the dot to go once it is seen")
    user.click(page, "Done: call back")
    assert "Nothing to remember yet" in user.reads(page.others.reminders)


def test_said_once_more_when_they_come_back(user):
    ask(user, "call back", "In 10 minutes")
    pass_time(user, 601)
    told(user)
    ignore(user)
    sleep_laptop(user, 3600)
    assert told(user) == "You asked me: call back"
    ignore(user)
    sleep_laptop(user, 3600)
    assert silent(user) and dot(user)


def test_the_one_waiting_is_on_top(user):
    ask(user, "later", "Tomorrow, 9:00")
    ask(user, "now", "In 10 minutes")
    pass_time(user, 601)
    told(user)
    seen = user.reads(reminders(user))
    assert seen.index("now") < seen.index("later")


# ---------------------------------------------------------------- it waits its turn
def test_it_waits_for_the_end_of_a_focus(user):
    ask(user, "call", "In 10 minutes")
    user.choose(user.menu(user.shop.on_screen()[0]), "Focus")
    assert user.panel.focus.state == "focus"
    pass_time(user, 601)
    assert silent(user)
    user.panel.focus.stop()
    user.wait()
    user.stage.bubble.leave()  # the focus's own last word
    pass_time(user, 5)
    assert told(user) == "You asked me: call"


def test_even_while_they_focus(user):
    box = ask(user, "oven")
    user.click(box, "Every day, or even while I focus…")
    user.click(box.anyway, at=QPoint(8, box.anyway.height() // 2))  # the box: its words end before the middle
    user.click(box, "In 10 minutes")
    user.stage.bubble.leave()
    assert "even while you focus" in user.reads(reminders(user))
    user.panel.focus.start(time.time())
    pass_time(user, 601)
    assert told(user) == "You asked me: oven"
    assert user.panel.focus.state == "focus"


def test_it_waits_for_the_end_of_an_exercise(user):
    ask(user, "call", "In 10 minutes")
    user.choose(user.menu(user.shop.on_screen()[0]), "Take a break", "Breathe")
    pass_time(user, 601)
    assert silent(user)
    user.panel.exercises.stop()
    user.until(lambda: "counts" in user.bubble(), "the pet's kind word first")
    user.stage.bubble.leave()
    pass_time(user, 5)
    assert told(user) == "You asked me: call"


def test_it_waits_for_the_end_of_the_game(user):
    focus = user.panel.focus
    ask(user, "call", "In 1 hour")
    focus.start(time.time())
    focus.until = 0
    focus.tick(time.time())
    focus.speak()
    focus.play()
    user.wait()
    assert user.panel.game.isVisible()
    user.stage.bubble.leave()
    pass_time(user, 3601)
    assert silent(user)
    user.panel.game.close()
    user.wait()
    user.stage.bubble.leave()
    pass_time(user, 5)
    assert told(user) == "You asked me: call"


@pytest.mark.parametrize("what", ["Remember this…", "Pin a note…", "Remind me…"])
def test_it_waits_while_they_type(user, what):
    ask(user, "call", "In 10 minutes")
    user.choose(user.menu(user.shop.on_screen()[0]), "My list", what)
    pass_time(user, 601)
    assert silent(user)
    box = next(w for w in (user.panel.list_box, user.panel.remind_box, user.panel.board.editor) if w.isVisible())
    QTest.keyClick(box.edit, Qt.Key_Escape)
    assert not box.isVisible()
    user.stage.bubble.leave()
    pass_time(user, 5)
    assert told(user) == "You asked me: call"


def test_the_pet_that_was_coming_goes_home(user):
    """Another one, or a notification, instead of nothing at all."""
    ask(user, "call", "In 10 minutes")
    pass_time(user, 601)
    user.until(lambda: user.panel.teller.coming or user.bubble(), "a pet to set off")
    user.shop.set_all(False)
    pass_time(user, 5)
    assert ("Desktop Pets", "You asked me: call") in user.notices


def test_with_less_motion_it_is_told_from_where_the_pet_is(user):
    user.shop.set_reduced(True)
    ask(user, "call", "In 10 minutes")
    pet = user.shop.on_screen()[0]
    before = user.stage.life(pet).x
    pass_time(user, 601)
    assert user.bubble() == "You asked me: call" and user.stage.life(pet).x == before


# ---------------------------------------------------------------- away
def test_the_app_was_closed(user):
    ask(user, "call", "In 10 minutes")
    user.reopen()
    assert "call" in user.reads(reminders(user))
    user.hub.hide()
    user.reopen()
    pass_time(user, 3600)
    assert told(user) == "You asked me: call"


def test_waiting_still_waits_after_a_restart(user):
    ask(user, "call", "In 10 minutes")
    pass_time(user, 601)
    told(user)
    ignore(user)
    user.reopen()
    assert dot(user) and "Waiting" in user.reads(reminders(user))


def test_several_at_once_make_one_line(user):
    for words in ("call", "tea", "bins"):
        ask(user, words, "In 10 minutes")
    sleep_laptop(user, 8 * 3600)
    assert told(user, "things") == "3 things you asked me to remember"
    user.click(user.stage.bubble, "Show me")
    page = user.hub.page["list"].others.reminders
    assert page.isVisible() and user.reads(page).count("Waiting") == 3


def test_no_pet_out_a_notification(user):
    """Its click opens the list."""
    ask(user, "call", "In 10 minutes")
    user.shop.set_all(False)
    pass_time(user, 601)
    assert user.notices[-1] == ("Desktop Pets", "You asked me: call") and dot(user)
    user.tray.messageClicked.emit()
    user.wait()
    page = user.hub.page["list"].others.reminders
    assert page.isVisible() and "Waiting" in user.reads(page)


# ---------------------------------------------------------------- clocks
@pytest.fixture
def zone():
    if not hasattr(time, "tzset"):
        pytest.skip("Windows can't be put in a time zone by a test")

    def go(name):
        os.environ["TZ"] = name
        time.tzset()
    return go


def test_nine_is_nine_after_a_flight(user, zone):
    zone("Europe/Paris")
    ask(user, "call home", "Tomorrow, 9:00")
    nine = tomorrow_at(9, 1)
    zone("America/New_York")
    in_paris = nine - timedelta(hours=6)
    pass_time(user, to=in_paris)
    assert silent(user)
    pass_time(user, to=nine)
    assert told(user) == "You asked me: call home"


def test_nine_is_nine_when_summer_time_starts(user, zone):
    zone("Europe/Paris")
    last = datetime(datetime.now().year + 1, 3, 31, 12)
    sunday = last - timedelta(days=(last.weekday() + 1) % 7)
    pass_time(user, to=sunday - timedelta(days=1))
    ask(user, "call home", "Tomorrow, 9:00")
    pass_time(user, to=sunday.replace(hour=8, minute=58))
    assert silent(user)
    pass_time(user, to=sunday.replace(hour=9, minute=1))
    assert told(user) == "You asked me: call home"


# ---------------------------------------------------------------- in the list
def test_enter_after_new_words_moves_nothing(user):
    """Tomorrow stays tomorrow until they pick another moment."""
    ask(user, "call Bob", "Tomorrow, 9:00")
    page, box = reminders(user), user.panel.remind_box
    user.click(page, "Change: call Bob")
    user.type(box.edit, "by", enter=True)
    assert box.isVisible() and "Tomorrow at 9:00" in user.reads(page)


def test_change_the_words_and_the_moment(user):
    ask(user, "call Bob", "In 1 hour")
    page, box = reminders(user), user.panel.remind_box
    user.click(page, "Change: call Bob")
    assert box.edit.text() == "call Bob"
    box.edit.selectAll()
    user.type(box.edit, "call Ann")
    user.click(box, "Tomorrow, 9:00")
    seen = user.reads(page)
    assert "call Ann" in seen and "Tomorrow at 9:00" in seen and "Bob" not in seen


def test_other_words_leave_a_daily_one_at_its_time(user):
    """Heard again in ten minutes today, it is still for 9:00 every day, also once its words are changed."""
    every_day_at_nine(user, "pills for the cat")
    pass_time(user, to=tomorrow_at(9, 7))
    told(user)
    user.click(user.stage.bubble, "In 10 minutes")
    page, box = reminders(user), user.panel.remind_box
    user.click(page, "Change: pills for the cat")
    user.type(box.edit, "!")
    assert box.hour.time().toString("H:mm") == "9:00"
    if box.day.date().toPython() == datetime.fromtimestamp(time.time()).date():
        box.day.setDate(box.day.date().addDays(1))
    user.click(box, "Remind me on this day, at this time")
    assert "Every day at 9:00" in user.reads(page)


def test_change_their_mind_about_a_change(user):
    ask(user, "call Bob", "Tomorrow, 9:00")
    page, box = reminders(user), user.panel.remind_box
    user.click(page, "Change: call Bob")
    user.type(box.edit, " and Ann")
    QTest.keyClick(box.edit, Qt.Key_Escape)
    assert "call Bob" in user.reads(page) and "Ann" not in user.reads(page)
    user.click(page, "Remind me…")
    assert box.edit.text() == ""  # a new one, not that one


def test_remove_and_undo_until_they_leave(user):
    ask(user, "call", "Tomorrow, 9:00")
    page = reminders(user)
    user.click(page, "Remove: call")
    assert "Nothing to remember yet" in user.reads(page)
    user.click(page, "Undo")
    assert "Tomorrow at 9:00" in user.reads(page)
    user.click(page, "Remove: call")
    user.window("home")
    page = reminders(user)
    assert "Undo" not in user.reads(page) and "Nothing to remember yet" in user.reads(page)


def test_undo_a_done_then_changed_one(user):
    """Done today, then given other words: Undo must not bring a second one."""
    every_day_at_nine(user, "water")
    pass_time(user, to=tomorrow_at(9, 1))
    told(user)
    ignore(user)
    page, box = reminders(user), user.panel.remind_box
    user.click(page, "Done: water")
    user.click(page, "Change: water")
    user.type(box.edit, " the ferns")
    user.click(box, "Tomorrow, 9:00")
    if any(b.text() == "Undo" for b in user.buttons(page)):
        user.click(page, "Undo")
    assert len([b for b in user.buttons(page) if b.accessibleName().startswith("Remove: water")]) == 1


def test_removed_in_the_list_while_a_pet_says_it(user):
    """Then Done in the bubble has nothing left to do, and nothing breaks."""
    every_day_at_nine(user, "water")
    pass_time(user, to=tomorrow_at(9, 1))
    told(user)
    page = reminders(user)
    user.click(page, "Remove: water")
    user.click(user.stage.bubble, "Done")
    assert "Nothing to remember yet" in user.reads(page)


@pytest.mark.parametrize("what", ["Done", "In 10 minutes", "Remove"])
def test_a_double_click_in_the_list_is_for_one_reminder(user, what):
    for i in range(3):
        ask(user, f"thing {i}", "In 10 minutes")
    pass_time(user, 601)
    told(user, "3 things")
    page = reminders(user)
    double_click(user, page, f"{what}: thing 0")
    assert user.reads(page).count("Waiting") == 2
