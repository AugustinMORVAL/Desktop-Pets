"""A new version of the app: finding it, being told, installing it. GitHub, the download, the installer and the app that
closes are all pretend; nothing is run or replaced."""
import hashlib
import json
import subprocess
import sys
import tempfile
import threading
from functools import partial
from types import SimpleNamespace

import pytest

BODY = b"a new version of the app" * 10_000


class Reply:
    """What GitHub sends: the body in pieces, half of it held back until go() if asked."""

    def __init__(self, body=BODY, dies=False, hold=None):
        self.body, self.dies, self.hold = body, dies, hold
        self.pieces = [body[:len(body) // 2], body[len(body) // 2:]]
        self.headers = {"Content-Length": str(len(body))}

    __enter__, __exit__ = lambda self: self, lambda self, *e: None

    def read(self, n):
        if len(self.pieces) == 1:
            if self.hold:
                self.hold.wait(30)
            if self.dies:
                raise ConnectionResetError("the Wi-Fi went away")
        return self.pieces.pop(0) if self.pieces else b""


def release(version="99.0.0", asset="DesktopPets-Setup.exe", body=BODY, sha=None):
    """GitHub's answer about the newest version."""
    return json.dumps({"tag_name": f"v{version}", "html_url": f"https://example.invalid/v{version}", "assets": [{
        "name": asset, "browser_download_url": "https://example.invalid/get", "size": len(body),
        "digest": "sha256:" + (sha or hashlib.sha256(body).hexdigest())}]}).encode()


@pytest.fixture
def world(user, monkeypatch):
    """The computer around the app: built and installed on `system`, with what it started, opened and quit."""
    if not user:
        yield None
        return
    it = SimpleNamespace(started=[], opened=[], quits=[], ran=[], app=user.work / "Applications" / "DesktopPets.app")
    it.app.mkdir(parents=True)
    monkeypatch.setattr(tempfile, "tempdir", str(user.work))
    updater = user.pets.updater
    real = {name: getattr(updater, name) for name in ("latest_release", "can_self_install", "prepare", "launch_installer")}
    monkeypatch.setattr(user.pets, "QDesktopServices", SimpleNamespace(openUrl=lambda url: it.opened.append(url.toString())))

    def run(cmd, **options):
        it.ran.append(cmd[0].rsplit("/", 1)[-1])
        if it.ran[-1] == it.fails:
            raise subprocess.CalledProcessError(1, cmd)
        if it.ran[-1] == "ditto":
            (user.work / "Applications" / ".DesktopPets-new.app").mkdir()
    it.fails = None

    def start(cmd, **options):
        if it.refuses:
            raise OSError("they said no")
        it.started.append(cmd)
    it.refuses = False

    def on(system, frozen=True):
        monkeypatch.setattr(updater, "latest_release", partial(real["latest_release"], platform=system))
        monkeypatch.setattr(updater, "can_self_install", partial(real["can_self_install"], platform=system, frozen=frozen, app=it.app))
        monkeypatch.setattr(updater, "prepare", partial(real["prepare"], platform=system, app=it.app, run=run))
        monkeypatch.setattr(updater, "launch_installer", partial(real["launch_installer"], platform=system, app=it.app, popen=start))
    it.on = on

    def github(answer):
        """What the app gets when it asks: bytes, or an error."""
        def fetch(url):
            if isinstance(answer, Exception):
                raise answer
            return answer
        user.hub.updates.fetch = fetch
        user.hub.updates.quit = lambda: it.quits.append(1)
    it.github = github
    on("win32")
    yield it


def general(user):
    user.window("settings")
    user.hub.page["settings"].show_section("general")
    user.wait()
    return user.hub.page["settings"]


def look(user):
    """They click Check now, and wait for the answer."""
    page = general(user)
    user.until(user.button(page, "Check now").isEnabled, "the first look to be over")
    user.click(page, "Check now")
    user.until(user.button(page, "Check now").isEnabled, "the answer")
    return page


def has(page, user, words):
    return words in [b.text() for b in user.buttons(page)]


def update(user):
    page = look(user)
    user.click(page, "Update now")
    return page


def test_already_the_newest(user, world):
    from version import __version__
    world.github(release(__version__))
    page = look(user)
    assert "You have the newest version" in user.reads(page) and not has(page, user, "Update now")
    assert user.notices == []


def test_no_network(user, world):
    world.github(OSError("no network"))
    page = look(user)
    assert "Couldn't reach GitHub" in user.reads(page) and not has(page, user, "Update now")


def test_no_network_after_a_version_was_found(user, world):
    """It is still there to install."""
    world.github(release())
    look(user)
    world.github(OSError("no network"))
    page = look(user)
    assert "Couldn't reach GitHub" in user.reads(page) and has(page, user, "Update now")


def test_a_new_version_is_told_once_and_its_notification_opens_settings(user, world, monkeypatch):
    """Found by itself after the start. A click on the notification shows Update now; it installs nothing by itself. The
    next launches keep quiet, until there is another version."""
    monkeypatch.setattr(user.pets.Updates, "FIRST", 400)
    user.reopen()
    world.github(release())
    user.until(lambda: user.notices, "the notification")
    assert "99.0.0" in user.notices[0][1] and not user.hub.isVisible()
    user.tray.messageClicked.emit()
    user.wait()
    page = user.hub.page["settings"]
    assert page.isVisible() and has(page, user, "Update now") and "Version 99.0.0 is out" in user.reads(page)
    assert not world.started and not world.opened

    user.reopen()
    world.github(release())
    user.until(lambda: user.hub.updates.release, "the version to be found again")
    assert len(user.notices) == 1 and has(general(user), user, "Update now")
    world.github(release("99.1.0"))
    look(user)
    assert len(user.notices) == 2 and "99.1.0" in user.notices[1][1]


def test_no_look_by_itself_once_turned_off(user, world, monkeypatch):
    user.click(next(b for b in user.buttons(general(user)) if b.accessibleName() == "Check for updates automatically"))
    monkeypatch.setattr(user.pets.Updates, "FIRST", 100)
    user.reopen()
    asked = []
    user.hub.updates.fetch = lambda url: asked.append(url) or b"{}"
    user.wait(400)
    assert not asked and "Press Check now" in user.reads(general(user))
    look(user)
    assert len(asked) == 1, "by hand, it still looks"


def test_update_now_on_windows(user, world):
    """The download shows how far it is and can't be started twice; then the installer starts and the app leaves."""
    world.github(release())
    go = threading.Event()
    user.hub.updates.opener = lambda url: Reply(hold=go)
    page = update(user)
    user.until(lambda: "Downloading version 99.0.0… 50%" in user.reads(page), "half of it")
    assert not user.button(page, "Update now").isEnabled() and not user.button(page, "Check now").isEnabled()
    go.set()
    user.until(lambda: world.quits, "the app to leave")
    (setup, *options), = world.started
    assert setup.endswith("DesktopPets-Setup.exe") and "/SILENT" in options and open(setup, "rb").read() == BODY
    assert "closes now and reopens by itself" in user.reads(page)


def test_update_now_on_a_mac(user, world):
    """The new app is taken out of the disk image and checked while the old one still runs, then they are swapped."""
    world.on("darwin")
    world.github(release(asset="DesktopPets-mac.dmg"))
    user.hub.updates.opener = lambda url: Reply()
    update(user)
    user.until(lambda: world.quits, "the app to leave")
    assert world.ran == ["hdiutil", "ditto", "hdiutil", "codesign"]
    cmd, = world.started
    assert str(world.app) in cmd and str(world.app.with_name(".DesktopPets-new.app")) in cmd
    assert world.app.is_dir(), "nothing is replaced while the app runs"


@pytest.mark.parametrize("fails", ["hdiutil", "ditto", "codesign"])
def test_a_mac_update_that_cannot_be_prepared(user, world, fails):
    """A damaged image, a full disk, a wrong signature: the app they have stays, with nothing left beside it."""
    world.on("darwin")
    world.fails = fails
    world.github(release(asset="DesktopPets-mac.dmg"))
    user.hub.updates.opener = lambda url: Reply()
    page = update(user)
    user.until(lambda: "Couldn't install the update" in user.reads(page), "the bad news")
    assert not world.started and not world.quits and [p.name for p in world.app.parent.iterdir()] == ["DesktopPets.app"]


@pytest.mark.parametrize("what", ["no answer", "dies", "cut", "altered"])
def test_a_download_that_goes_wrong(user, world, what):
    """Nothing is installed, no file is left, the app goes on, and they can try again."""
    world.github(release())

    def opener(url):
        if what == "no answer":
            raise OSError("no network")
        return Reply(BODY[:1000] if what == "cut" else BODY[::-1] if what == "altered" else BODY, dies=what == "dies")
    user.hub.updates.opener = opener
    page = update(user)
    user.until(lambda: "Couldn't install the update" in user.reads(page), "the bad news")
    assert not world.started and not world.quits and not list(user.work.rglob("DesktopPets-Setup.exe"))
    user.hub.updates.opener = lambda url: Reply()
    user.click(page, "Update now")
    user.until(lambda: world.quits, "the second try")
    assert len(world.started) == 1


def test_an_installer_that_will_not_start(user, world):
    """Windows asks, they say no: the app stays."""
    world.github(release())
    world.refuses = True
    user.hub.updates.opener = lambda url: Reply()
    page = update(user)
    user.until(lambda: "Couldn't install the update" in user.reads(page), "the bad news")
    user.wait(600)
    assert not world.quits and user.button(page, "Update now").isEnabled()


@pytest.mark.parametrize("why", ["run from source", "no installer for this computer"])
def test_where_it_cannot_install_itself_the_page_opens(user, world, why):
    world.on("win32", frozen=why != "run from source")
    world.github(release(asset="DesktopPets-Setup.exe" if why == "run from source" else "DesktopPets-other.zip"))
    page = look(user)
    assert "opens its download page" in user.reads(page)
    user.click(page, "Update now")
    assert world.opened == ["https://example.invalid/v99.0.0"] and not world.started and not world.quits


def test_the_windows_tray_menu_offers_the_update(user, world, monkeypatch):
    monkeypatch.setattr(user.pets, "IS_WIN", True)
    monkeypatch.setitem(sys.modules, "winreg", None)  # never the real registry
    user.reopen()
    words = lambda: [a.text() for a in user.hub.tray_menu.actions() if a.isVisible() and not a.isSeparator()]  # noqa: E731
    assert not [w for w in words() if "Update" in w] and words()[0] == "Open Desktop Pets" and words()[-1] == "Quit"
    world.github(release())
    user.hub.updates.opener = lambda url: Reply()
    look(user)
    assert words()[0] == "Update to v99.0.0"
    user.hub.tray_menu.actions()[0].trigger()
    user.until(lambda: world.quits, "the app to leave")
    assert len(world.started) == 1
