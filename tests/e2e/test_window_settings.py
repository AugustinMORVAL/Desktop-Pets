"""The Desktop Pets window, Home and Settings, from the first launch on."""
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

SRC = Path(__file__).resolve().parents[2] / "src"


def settings(user, section="general"):
    """Settings, opened from the sidebar, at a section."""
    user.window("home")
    user.click(user.hub.main_side, "Settings")
    page = user.hub.page["settings"]
    title = dict(page.SECTIONS)[section]
    user.click(page.nav, title)
    return page


def shown(user):
    """The page they are on."""
    return next(key for key, page in user.hub.page.items() if page.isVisible())


def row(where, title):
    """What there is to use in a row, by the row's title: its switch, its box."""
    from PySide6.QtWidgets import QComboBox, QLineEdit
    from hub import Switch
    return next(w for kind in (Switch, QComboBox, QLineEdit) for w in where.findChildren(kind)
                if w.isVisible() and w.accessibleName() == title)


def paces(user):
    """How each pet that is out behaves."""
    return {w.life.pace for w, *_ in user.stage.windows.values()}


def store():
    from PySide6.QtCore import QSettings
    return QSettings()


# ---------------------------------------------------------------- the first launch, and an older version's settings
def test_someone_new_has_one_calm_pet(user):
    """One pet out is enough to begin with, and it doesn't run about."""
    assert len(user.shop.out()) == 1 and paces(user) == {"calm"}
    page = settings(user, "pets")
    assert user.button(page, "Calm").isChecked() and not user.button(page, "Playful").isChecked()
    user.reopen()
    assert paces(user) == {"calm"}, "still new the second time"


def test_someone_from_an_older_version_keeps_lively_pets(user):
    """There was no pace to choose then: nothing changes for them, and their pets are the ones that were out."""
    store().clear()
    store().setValue("active", "kuma,honey")
    user.reopen()
    assert set(user.stage.windows) == {"kuma", "honey"} and paces(user) == {"balanced"}
    assert user.button(settings(user, "pets"), "Balanced").isChecked()


# ---------------------------------------------------------------- the window
def test_back_returns_to_the_page_settings_was_opened_from(user):
    user.window("home")
    user.click(user.hub.main_side, "My list")
    assert shown(user) == "list"
    user.click(user.hub.main_side, "Settings")
    assert shown(user) == "settings" and not user.hub.main_side.isVisible()
    user.click(user.hub.page["settings"].nav, "About")
    user.click(user.hub.page["settings"].nav, "Back to app")
    assert shown(user) == "list" and user.button(user.hub.main_side, "My list").isChecked()


def test_closing_the_window_keeps_the_pets_and_says_so_once(user):
    settings(user)
    out = set(user.stage.windows)
    user.hub.close()
    user.wait()
    assert set(user.stage.windows) == out and [t for t, _ in user.notices] == ["Desktop Pets is still running"]
    user.panel.open_window()
    assert user.hub.isVisible() and shown(user) == "home", "it opens on Home, not where it was closed"
    user.hub.close()
    user.reopen()
    user.window()
    user.hub.close()
    user.wait()
    assert len(user.notices) == 1, "told again"


def test_quitting_does_not_say_that_the_app_is_still_running(user):
    """Someone who never closed the window clicks Quit. Next time, closing it does tell them where the app went."""
    from PySide6.QtCore import QTimer
    page = settings(user)
    QTimer.singleShot(0, lambda: user.click(page, "Quit"))
    user.app.exec()
    assert user.notices == []
    user.app.leaving = False  # the same process here, a new one for them
    user.reopen()
    user.window()
    user.hub.close()
    assert len(user.notices) == 1


def test_opening_the_app_again_shows_the_window_of_the_one_that_runs(user):
    """A second launch says so to the first, and leaves."""
    import os
    name = f"DesktopPetsE2E-{os.getpid()}"
    user.app.hub = user.hub
    server = user.pets.listen_for_copies(user.app.show_window, name)  # noqa: F841 (kept alive)
    assert not user.hub.isVisible()
    code = "import sys; sys.path.insert(0, sys.argv[1]); import pets; sys.exit(not pets.tell_running_copy(sys.argv[2]))"
    second = subprocess.Popen([sys.executable, "-c", code, str(SRC), name], cwd=user.work)
    user.until(lambda: second.poll() is not None, "the second one to leave", 60)
    assert second.returncode == 0
    user.until(user.hub.isVisible, "the window")
    assert shown(user) == "home"


# ---------------------------------------------------------------- Home
def test_home_greets_by_the_time_of_day(user, monkeypatch):
    import home_page
    from PySide6.QtCore import QTime
    for hour, words in ((3, "Good night"), (8, "Good morning"), (14, "Good afternoon"), (21, "Good evening")):
        monkeypatch.setattr(home_page, "QTime", SimpleNamespace(currentTime=lambda h=hour: QTime(h, 0)))
        user.hub.close()
        assert words in user.reads(user.window("home"))


def test_a_tile_opens_its_choice_and_closes_it(user):
    """One choice at a time; the same tile again puts it away, and so does coming back to the page."""
    home = user.window("home")
    user.click(home, "Focus")
    assert "25 min" in user.reads(home)
    user.click(home, "Take a break")
    assert "Breathe" in [b.accessibleName() for b in user.buttons(home)] and "25 min" not in user.reads(home)
    user.click(home, "Take a break")
    assert "Breathe" not in [b.accessibleName() for b in user.buttons(home)]
    user.click(home, "Play")
    assert "Throw a ball" in user.reads(home)
    user.click(user.hub.main_side, "My list")
    user.click(user.hub.main_side, "Home")
    assert "Throw a ball" not in user.reads(home)


def test_what_is_going_on_comes_first_on_home(user):
    """A focus, then an exercise during it: both above the question, each with its Stop, and nothing to start twice."""
    home = user.window("home")
    top = lambda w: w.mapTo(home, w.rect().topLeft()).y()  # noqa: E731
    user.click(home, "Focus")
    user.click(home, "Start focusing")
    user.click(home, "Take a break")
    user.click(home, "Breathe")
    stops = [b for b in user.buttons(home) if b.text() == "Stop"]
    question = next(w for w in home.findChildren(type(home.focus_line)) if w.text().startswith("What do you need"))
    assert len(stops) == 2 and all(top(b) < top(question) for b in stops)
    assert not user.button(home, "Focus").isEnabled() and not user.button(home, "Take a break").isEnabled()
    for b in stops:
        user.click(b)
    assert not [b for b in user.buttons(home) if b.text() == "Stop"]
    assert user.button(home, "Focus").isEnabled() and user.button(home, "Take a break").isEnabled()


def test_everyone_out_then_all_home(user):
    home = user.window("home")
    user.click(home, "Everyone out")
    assert set(user.stage.windows) == set(user.shop.names()) and f"{len(user.shop.names())} out on screen" in user.reads(home)
    user.click(home, "Everyone out")  # twice: nothing more
    user.click(home, "All home")
    assert not user.stage.windows and "all at home" in user.reads(home)
    assert "Everyone's home" in user.reads(user.hub.main_side)
    user.reopen()
    assert not user.stage.windows, "nobody comes out by itself at the next launch"


def test_with_nobody_out_asking_to_play_brings_one_out(user):
    home = user.window("home")
    user.click(home, "All home")
    user.click(home, "Play")
    user.click(home, "Nap")
    assert len(user.stage.windows) == 1


# ---------------------------------------------------------------- Settings
def test_start_with_the_mac(user, monkeypatch):
    """The switch is as they left it, a restart later too; when it can't be, it goes back and says why."""
    auto = user.pets.autostart
    monkeypatch.setattr(auto, "IS_MAC", True)
    monkeypatch.setattr(auto, "IS_WIN", False)
    monkeypatch.setattr(auto, "AVAILABLE", True)
    user.reopen()
    user.click(row(settings(user), "Start with your Mac"))
    assert auto.AGENT.is_file()
    user.reopen()
    switch = row(settings(user), "Start with your Mac")
    assert switch.isChecked()
    user.click(switch)
    assert not auto.AGENT.exists() and not switch.isChecked()
    monkeypatch.setattr(auto, "FROZEN", True)
    monkeypatch.setattr(sys, "executable", "/Volumes/Desktop Pets/DesktopPets.app/Contents/MacOS/DesktopPets")
    user.click(switch)
    assert not switch.isChecked() and "into Applications first" in user.reads(user.hub.page["settings"])


def test_start_with_windows(user, monkeypatch):
    """The same switch on Windows, over a pretend registry."""
    values = {}

    class Key:
        __enter__, __exit__ = lambda self: self, lambda self, *e: None

    def read(key, name):
        if name not in values:
            raise FileNotFoundError(name)
        return values[name], 1
    monkeypatch.setitem(sys.modules, "winreg", SimpleNamespace(
        HKEY_CURRENT_USER=0, KEY_SET_VALUE=0, REG_SZ=1, OpenKey=lambda *a: Key(), QueryValueEx=read,
        SetValueEx=lambda key, name, _, kind, value: values.update({name: value}),
        DeleteValue=lambda key, name: values.pop(name)))
    auto = user.pets.autostart
    monkeypatch.setattr(auto, "IS_MAC", False)
    monkeypatch.setattr(auto, "IS_WIN", True)
    monkeypatch.setattr(auto, "AVAILABLE", True)
    user.reopen()
    user.click(row(settings(user), "Start with Windows"))
    assert values["DesktopPets"].endswith("--background")
    user.reopen()
    switch = row(settings(user), "Start with Windows")
    assert switch.isChecked()
    user.click(switch)
    assert not values and not switch.isChecked()


def test_the_pets_folder_opens(user, monkeypatch):
    opened = []
    monkeypatch.setattr(sys.modules["hub"], "QDesktopServices", SimpleNamespace(openUrl=lambda url: opened.append(url.toLocalFile())))
    page = settings(user)
    user.click(page, "Open folder")
    assert [Path(p) for p in opened] == [user.folder]


def test_pace_reaches_the_pets_and_chase_comes_back_as_it_was(user):
    page = settings(user, "pets")
    chase = row(page, "Chase the mouse")
    assert chase.isChecked() and not chase.isEnabled(), "greyed out while calm"
    user.click(page, "Playful")
    assert paces(user) == {"playful"} and chase.isEnabled()
    user.click(chase)
    user.click(page, "Calm")
    assert not chase.isEnabled() and not chase.isChecked()
    user.reopen()
    page = settings(user, "pets")
    user.click(page, "Balanced")
    chase = row(page, "Chase the mouse")
    assert chase.isEnabled() and not chase.isChecked(), "off, as they left it before Calm"


def test_less_motion_follows_the_computer_until_told_not_to(user):
    page = settings(user, "pets")
    user.click(page, "Playful")
    user.shop.set_reduced(True)  # they turn it on in their system
    assert paces(user) == {"still"} and not row(page, "Chase the mouse").isEnabled()
    assert "pets keep their place" in user.reads(page)
    user.click(row(page, "Less motion when your computer asks"))
    assert paces(user) == {"playful"} and row(page, "Chase the mouse").isEnabled()


def test_size_changes_the_pets_on_screen(user):
    page = settings(user, "pets")
    pet = next(iter(user.stage.windows.values()))[0]
    heights = []
    for size in ("Tiny", "Small", "Medium", "Large"):
        user.click(page, size)
        heights.append(pet.height())
    assert heights == sorted(set(heights))


def test_every_desktop_is_a_choice_on_a_mac_only(user):
    """Windows always shows the pets on every desktop, so there is nothing to choose."""
    page = settings(user, "pets")
    if sys.platform != "darwin":
        assert "every desktop" not in user.reads(page)
        return
    switch = row(page, "Follow me to every desktop")
    assert switch.isChecked()
    user.click(switch)
    user.reopen()
    assert not row(settings(user, "pets"), "Follow me to every desktop").isChecked()


def test_the_window_stays_as_they_like_it(user):
    """Palette, zoom, size, pace, motion and updates: all there after a restart."""
    page = settings(user, "appearance")
    user.click(page, "High contrast palette")
    user.click(page, "High contrast palette")  # twice: still the one
    row(page, "Zoom").setCurrentText("125%")
    user.click(page.nav, "Your pets")
    user.click(page, "Playful")
    user.click(page, "Large")
    user.click(row(page, "Less motion when your computer asks"))
    user.click(page.nav, "General")
    user.click(row(page, "Check for updates automatically"))
    user.reopen()
    page = settings(user, "appearance")
    assert user.button(page, "High contrast palette").isChecked() and not user.button(page, "Warm palette").isChecked()
    assert row(page, "Zoom").currentText() == "125%" and "#101010" in user.hub.styleSheet()
    user.click(page.nav, "Your pets")
    assert user.button(page, "Playful").isChecked() and user.button(page, "Large").isChecked()
    assert not row(page, "Less motion when your computer asks").isChecked()
    user.click(page.nav, "General")
    assert not row(page, "Check for updates automatically").isChecked()


def test_settings_that_cannot_be_read_are_ignored(user):
    """Another version, or a hand, wrote something odd: the app opens as if it were new."""
    for key, value in (("window/zoom", "huge"), ("window/palette", "pink"), ("scale", "big"), ("pace", "wild")):
        store().setValue(key, value)
    user.reopen()
    page = settings(user, "appearance")
    assert row(page, "Zoom").currentText() == "100%" and user.button(page, "Warm palette").isChecked()
    user.click(page.nav, "Your pets")
    assert user.button(page, "Small").isChecked() and user.button(page, "Balanced").isChecked()


def test_the_links_in_about(user, monkeypatch):
    """Each one opens its page, once, from anywhere on its row."""
    opened = []
    monkeypatch.setattr(sys.modules["hub"], "QDesktopServices", SimpleNamespace(openUrl=lambda url: opened.append(url.toString())))
    page = settings(user, "about")
    for title in ("Website", "GitHub", "Report an issue", "Changelog"):
        link = next(w for w in page.findChildren(sys.modules["hub"].LinkRow) if title in w.accessibleName())
        user.click(link)
    assert [u.split("/", 3)[2] for u in opened] == ["augustinmorval.github.io", "github.com", "github.com", "github.com"]
    assert opened[2].endswith("/issues/new") and opened[3].endswith("/releases")


def test_copied_system_information_has_no_names(user):
    """What goes in a public issue: versions and how many, never which pets, which families or whose computer."""
    user.shop.create_family("Secret crew", ["honey", "kuma"])
    page = settings(user, "about")
    user.click(page, "Copy")
    text = user.app.clipboard().text()
    assert "Copied" in user.reads(page)
    assert f"Pets: {len(user.shop.names())}, 1 out" in text and "families: 1" in text
    for private in (*user.shop.names(), "Secret", str(user.work), Path.home().name):
        assert private.lower() not in text.lower(), private


def test_a_long_day_in_the_window_leaves_the_greeting_right(user, monkeypatch):
    """Home is left open from the morning to the evening, behind other windows; they come back to it."""
    import home_page
    from PySide6.QtCore import QTime
    now = [8]
    monkeypatch.setattr(home_page, "QTime", SimpleNamespace(currentTime=lambda: QTime(now[0], 0)))
    home = user.window("home")
    assert "Good morning" in user.reads(home)
    now[0] = 21
    user.click(user.hub.main_side, "My list")
    user.click(user.hub.main_side, "Home")
    assert "Good evening" in user.reads(home)


def test_quit_during_a_focus_then_open_again(user):
    """The session is over, and Home is ready for another one."""
    home = user.window("home")
    user.click(home, "Focus")
    user.click(home, "Start focusing")
    assert "You are focusing" in user.reads(home) and user.hub.focus.until > time.time()
    user.reopen()
    home = user.window("home")
    assert "You are focusing" not in user.reads(home) and user.button(home, "Focus").isEnabled()
