"""The window for someone who uses only the keyboard, a screen reader, or large text in a small window."""
import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

PLACES = ("home", "list", "pets", "market", "friends", "families", "add", "treasures",
          "settings general", "settings pets", "settings appearance", "settings market", "settings about")


def go(user, place):
    """Shows a page of the window, or a section of Settings."""
    page, _, section = place.partition(" ")
    user.window(page)
    if section:
        user.hub.page[page].show_section(section)
    user.wait()
    return user.hub.page[page]


def press(user, key, *with_):
    """A key, where the keyboard is. Gives where it is afterwards."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    QTest.keyClick(user.hub.focusWidget() or user.hub, key, *(with_ or (Qt.NoModifier,)))
    user.wait(1)
    return user.hub.focusWidget()


def tour(user):
    """Everything Tab stops at on the page, once around."""
    from PySide6.QtCore import Qt
    user.hub.activateWindow()
    stops = []
    while (w := press(user, Qt.Key_Tab)) not in stops:
        stops.append(w)
    return stops


def controls(user):
    """All there is to use on the page: what can be clicked, typed in or picked from."""
    from PySide6.QtWidgets import QAbstractButton, QComboBox, QLineEdit
    from hub import Opens
    return [w for kind in (QAbstractButton, QComboBox, QLineEdit, Opens) for w in _all(user.hub, kind)
            if w.isVisible() and w.isEnabled() and not isinstance(w.parentWidget(), (QLineEdit, QComboBox))]


def _all(root, kind):
    from PySide6.QtWidgets import QWidget
    return [w for w in root.findChildren(QWidget) if isinstance(w, kind)]


def friends(request, timeout):
    """A server where they have a friend, a request, and long names."""
    who = lambda c: {"id": c * 32, "name": "Maximilien-Alexandre du Bois"}  # noqa: E731
    known = {"code": "ABCDEFGHJK", "friends": [who("7")], "requests": [who("8")], "asked": 2, "pets": []}
    return io.BytesIO(json.dumps(known if request.full_url.endswith("/friends") else {"pets": [], "families": []}).encode())


@pytest.mark.parametrize("place", PLACES)
def test_everything_is_reached_with_tab(user, place):
    """Tab goes around the page and stops at every control; in a group (the sidebar, Calm / Balanced / Playful) at one of them,
    and the arrows do the rest. Whatever has the focus is in sight, also in a small window."""
    from PySide6.QtWidgets import QAbstractButton
    user.hub.resize(user.hub.minimumSize())
    go(user, place)
    user.wait(200)
    stops = tour(user)
    assert len(stops) > 1  # without a treasure yet, its page has nothing but the sidebar and what scrolls
    reached = set(stops)
    for w in stops:
        if isinstance(w, QAbstractButton) and w.group():
            reached |= set(w.group().buttons())
    missed = [(type(w).__name__, w.accessibleName() or getattr(w, "text", str)()) for w in controls(user) if w not in reached]
    assert not missed


@pytest.mark.parametrize("place", PLACES)
def test_everything_has_a_name_for_a_screen_reader(user, place):
    go(user, place)
    nameless = [(type(w).__name__, w.objectName(), w.parentWidget()) for w in controls(user)
                if not (w.accessibleName() or (not hasattr(w, "placeholderText") and getattr(w, "text", str)()))]
    assert not nameless


def test_a_ring_shows_where_the_keyboard_is(user):
    """Around buttons, switches and the rows that open something. None after a click: they know where they are."""
    from PySide6.QtCore import Qt
    from hub import FocusRing
    ringed = lambda: [r.parentWidget() for r in _all(user.hub, FocusRing) if r.isVisible()]  # noqa: E731
    for place in ("settings about", "settings pets", "pets"):
        go(user, place)
        user.hub.activateWindow()
        seen = []
        while (w := press(user, Qt.Key_Tab)) not in seen:
            seen.append(w)
            assert ringed() == [w] or type(w).__name__ == "QScrollArea", (place, w)
    home = go(user, "home")
    press(user, Qt.Key_Tab)
    user.click(home, "Play")
    assert ringed() == []


def test_a_focused_control_scrolls_into_sight(user):
    """Quit is at the bottom of General, below the edge of a small window with large text."""
    user.hub.resize(user.hub.minimumSize())
    user.hub.set_zoom(1.25)
    page = go(user, "settings general")
    quit = user.button(page, "Quit")
    assert quit.visibleRegion().isEmpty()
    from PySide6.QtCore import Qt
    for _ in range(20):
        if press(user, Qt.Key_Tab) is quit:
            break
    assert quit.hasFocus() and quit.visibleRegion().boundingRect() == quit.rect()


def test_through_the_window_without_a_mouse(user):
    """Down the sidebar to Settings, on to Your pets, a livelier pace, and back to where they were."""
    from PySide6.QtCore import Qt
    user.window("home")
    user.hub.nav_button("home").setFocus()
    while not user.hub.page["settings"].isVisible():
        press(user, Qt.Key_Down)
    page = user.hub.page["settings"]
    while user.hub.focusWidget() is not user.button(page.nav, "General"):
        press(user, Qt.Key_Tab)
    press(user, Qt.Key_Down)
    while user.hub.focusWidget() is not user.button(page, "Calm"):
        press(user, Qt.Key_Tab)
    press(user, Qt.Key_Right)
    assert user.shop.pace == "balanced" and user.button(page, "Balanced").hasFocus()
    press(user, Qt.Key_Tab)
    assert user.hub.focusWidget().accessibleName() == "Chase the mouse"
    press(user, Qt.Key_Space)
    assert not user.shop.chase
    while user.hub.focusWidget() is not user.button(page.nav, "Back to app"):
        press(user, Qt.Key_Tab)
    press(user, Qt.Key_Space)
    assert user.hub.main_side.isVisible() and press(user, Qt.Key_Tab).isVisible()


def test_a_link_opens_with_enter_or_space(user, monkeypatch):
    from PySide6.QtCore import Qt
    opened = []
    monkeypatch.setattr(sys.modules["hub"], "QDesktopServices", SimpleNamespace(openUrl=lambda url: opened.append(url.toString())))
    go(user, "settings about")
    link = next(w for w in tour(user) if w.accessibleName() == "Changelog")
    link.setFocus()
    press(user, Qt.Key_Return)
    press(user, Qt.Key_Space)
    assert len(opened) == 2 and opened[0].endswith("/releases")


def test_home_without_a_mouse(user):
    """Open Focus with Space, start, and the keyboard is on the button that stops it."""
    from PySide6.QtCore import Qt
    home = user.window("home")
    user.button(home, "Focus").setFocus()
    press(user, Qt.Key_Space)
    user.button(home, "Start focusing").setFocus()
    press(user, Qt.Key_Space)
    assert user.hub.focus.state == "focus" and user.hub.focusWidget().text() == "Stop"
    press(user, Qt.Key_Space)
    assert user.hub.focus.state != "focus"


def test_zoom_from_the_keyboard(user):
    """Larger, smaller and back, from any page, no further than there is, and it stays."""
    from PySide6.QtCore import Qt
    user.window("list")
    box = user.hub.page["settings"].zoom_box
    for key, zoom in ((Qt.Key_Plus, "110%"), (Qt.Key_Equal, "125%"), (Qt.Key_Plus, "125%"), (Qt.Key_0, "100%"),
                      (Qt.Key_Minus, "90%"), (Qt.Key_Minus, "90%"), (Qt.Key_0, "100%"), (Qt.Key_Plus, "110%")):
        press(user, key, Qt.ControlModifier)
        assert box.currentText() == zoom
    user.reopen()
    assert user.hub.page["settings"].zoom_box.currentText() == "110%"


def test_the_keys_for_zoom_are_this_computers(user):
    """On a Mac, they are with Command: Control does nothing there."""
    words = user.reads(go(user, "settings appearance"))
    assert ("⌘ +" in words and "Ctrl" not in words) if sys.platform == "darwin" else "Ctrl +" in words


def too_big(root):
    """Words that don't fit in their place, and things that lie over each other or stick out."""
    from PySide6.QtWidgets import QAbstractButton, QComboBox, QLabel, QPushButton, QScrollArea, QStackedWidget, QToolButton, QWidget
    bad = []
    for w in root.findChildren(QWidget):
        if not w.isVisible() or (type(w) is QWidget and w.size().isEmpty()):
            continue
        words, size, need = w.text() if isinstance(w, (QLabel, QAbstractButton)) else "", w.size(), w.sizeHint()
        if isinstance(w, QLabel) and words:
            wide = w.minimumSizeHint().width()
            tall = w.heightForWidth(size.width()) if w.wordWrap() else need.height()
            if wide > size.width() + 1 or tall > size.height() + 1:
                bad.append(("cut", words, (wide, tall), size.toTuple()))
        elif isinstance(w, (QPushButton, QToolButton, QComboBox)) and w.objectName() != "play":  # a tile wraps its words
            if need.width() > size.width() + 1 or need.height() > size.height() + 1:
                bad.append(("cut", words or w.accessibleName(), need.toTuple(), size.toTuple()))
        if isinstance(w, QScrollArea) and w.widget().width() > w.viewport().width():
            bad.append(("wider than the page", w.widget().width(), w.viewport().width()))
        around = w.parentWidget()
        if isinstance(around, (QStackedWidget, QScrollArea, QComboBox)) or around.objectName() == "qt_scrollarea_viewport":
            continue
        place = w.geometry()
        if not around.rect().contains(place):
            bad.append(("sticks out", type(w).__name__, words, place.getRect(), around.size().toTuple()))
        bad += [("over each other", type(w).__name__, words, type(o).__name__) for o in around.children()
                if isinstance(o, QWidget) and o is not w and o.isVisible() and o.geometry().adjusted(1, 1, -1, -1).intersects(place)]
    return bad


def real_fonts():
    """Loads Windows' fonts, which Qt leaves out without a display. Whether the window has the font people see it in: with
    another one, such as a Linux machine's, wider or narrower words prove nothing."""
    from PySide6.QtGui import QFontDatabase
    for file in Path("C:/Windows/Fonts").glob("seg*.ttf"):
        QFontDatabase.addApplicationFont(str(file))
    return bool({"Segoe UI", "Helvetica Neue"} & set(QFontDatabase.families()))


@pytest.mark.parametrize("zoom", [0.9, 1.0, 1.1, 1.25])
def test_nothing_is_cut_in_the_smallest_window(user, zoom):
    """Every page and what opens on it, at each zoom."""
    known = real_fonts()
    sys.modules["hub"]._icon_font.clear()  # looked for again, now that they are there
    user.reopen()
    user.hub.updates.fetch = lambda url: b'{"tag_name": "v99.0.0", "html_url": "https://example.invalid/r", "assets": []}'
    user.until(lambda: not user.hub.updates.busy)
    user.hub.updates.check(by_hand=True)
    user.until(lambda: user.hub.updates.release)
    user.hub.resize(user.hub.minimumSize())
    user.hub.set_zoom(zoom)
    bad = {}

    def check(what):
        user.wait()
        if found := too_big(user.hub):
            bad[what] = found
    for place in PLACES:
        go(user, place)
        check(place)
    home = go(user, "home")
    for tile in ("Focus", "Take a break", "Play"):
        user.button(home, tile).click()
        check(f"home, {tile}")
    user.hub.focus.start(1e12)
    user.hub.exercises.start("breathe")
    check("home, busy")
    user.hub.market.key()
    user.hub.market.opener = friends
    page = go(user, "friends")
    user.until(lambda: "Accept" in user.reads(page), "the request")
    check("friends, with some")
    assert not bad or not known, bad
