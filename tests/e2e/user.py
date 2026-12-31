"""Someone at their computer, with the whole app running: what they see, click and type. One per process (conftest.py)."""
import io
import os
import shutil
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class User:
    """.hub is the Desktop Pets window, .panel the pet shop, .shop, .stage and .tray what is behind them.
    .notices: the notifications shown, as (title, text). .errors: what the app raised; any fails the test."""

    def __init__(self, work):
        self.work, self.errors, self.notices = work, [], []
        os.environ["PETS_MARKET_URL"] = "https://market.invalid"  # never the real one
        sys.excepthook = lambda *e: self.errors.append("".join(traceback.format_exception(*e)))
        from PySide6.QtCore import QCoreApplication, QSettings
        QSettings.setDefaultFormat(QSettings.IniFormat)
        QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(work))
        QCoreApplication.setOrganizationName("DesktopPetsE2E")
        import autostart
        import pets
        self.pets = pets
        self.app = pets.App(["e2e"])
        self.app.setQuitOnLastWindowClosed(False)
        autostart.AGENT = work / "LaunchAgents" / "pets.plist"  # never their own login items
        # not what this computer is like (locked, asks for less motion), and nothing that touches its screen
        pets.screen_hidden, pets.reduced, pets.activate_app = lambda: False, lambda motion: False, lambda: None
        self.folder = work / "pets"
        shutil.copytree(ROOT / "assets" / "pets", self.folder)
        self.start()

    def start(self):
        self.tray, self.panel = self.pets.build_tray(self.app, self.folder)
        self.hub, self.shop, self.stage = self.panel.hub, self.panel.shop, self.panel.shop.stage
        self.panel.catalogue.trash = lambda p: shutil.rmtree(p) or True  # never the real Trash
        self.tray.showMessage = lambda *words: self.notices.append(words[:2])
        self.hub.updates.fetch = lambda url: b"{}"
        self.hub.market.opener = self.offline

    def reopen(self):
        """They quit the app and open it again: same settings, same pets folder. Old widgets are of no use after that."""
        import gc
        from PySide6.QtCore import QTimer
        from shiboken6 import isValid
        for timer in [o for o in gc.get_objects() if isinstance(o, QTimer) and isValid(o)]:
            timer.stop()
        for w in self.app.topLevelWidgets():
            w.hide()
        self.tray.hide()
        self.pets.TICKER = None
        self.start()
        self.wait()

    @staticmethod
    def offline(request, timeout):
        return io.BytesIO(b'{"pets": [], "families": []}')

    # time
    def wait(self, ms=50):
        """Lets the app go on for a moment. Not with QTest.qWait: it keeps Python's lock, so the app's threads crawl."""
        from PySide6.QtCore import QEventLoop, QTimer
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def until(self, ready, what="", seconds=10):
        """Waits for ready() to be true, and gives what it gave."""
        end = time.monotonic() + seconds
        while not (got := ready()):
            assert time.monotonic() < end, f"waited {seconds} s for {what or 'something that never came'}"
            self.wait(20)
        return got

    # what they see
    def window(self, page="home"):
        """The Desktop Pets window at a page."""
        self.hub.show()
        self.hub.go(page)
        self.wait()
        return self.hub.page[page]

    def buttons(self, where):
        """The buttons they can see in there."""
        from PySide6.QtWidgets import QAbstractButton
        return [b for b in where.findChildren(QAbstractButton) if b.isVisible()]

    def button(self, where, words):
        """The one button in sight with these words, else with them in its words or its name for screen readers."""
        seen = self.buttons(where)
        hits = ([b for b in seen if b.text() == words or b.accessibleName() == words]
                or [b for b in seen if words in b.text() or words in b.accessibleName()])
        assert len(hits) == 1, f"{len(hits)} buttons {words!r} among {[b.text() or b.accessibleName() for b in seen]}"
        return hits[0]

    def reads(self, where):
        """All the words in sight there: labels, buttons, fields."""
        from PySide6.QtWidgets import QAbstractButton, QLabel, QLineEdit
        return "\n".join(w.text() for kind in (QLabel, QAbstractButton, QLineEdit)
                         for w in where.findChildren(kind) if w.isVisible())

    def bubble(self):
        """What a pet is saying, or ""."""
        b = self.stage.bubble
        return b.text.text() if b.isVisible() else ""

    # what they do
    def click(self, widget, words=None, at=None, button=None):
        """A real click of the mouse: on a widget, or on the button with these words in it."""
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        target = self.button(widget, words) if words else widget
        assert target.isVisible() and target.isEnabled(), f"can't click {words or target}"
        QTest.mouseClick(target, button or Qt.LeftButton, pos=at or target.rect().center())
        self.wait()

    def type(self, field, words, enter=False):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        QTest.keyClicks(field, words)
        if enter:
            QTest.keyClick(field, Qt.Key_Return)
        self.wait()

    def menu(self, pet):
        """A right-click on a pet that is out. Its menu; choose() picks from it."""
        from PySide6.QtCore import QPoint
        w = self.stage.windows[pet][0]
        self.pets.show_pet_menu(self.panel, pet, w.mapToGlobal(QPoint(w.width() // 2, w.height() // 2)))
        self.wait()
        return self.panel.on_pet

    def choose(self, menu, *path):
        """Picks an entry by its words, through its submenus: choose(menu, "Play", "Throw a ball")."""
        for i, words in enumerate(path):
            menu.aboutToShow.emit()  # some are filled as they open
            hits = [a for a in menu.actions() if a.isVisible() and words in a.text().replace("&", "")]
            assert hits, f"no {words!r} among {[a.text() for a in menu.actions()]}"
            if i < len(path) - 1:
                menu = hits[0].menu()
        assert hits[0].isEnabled(), f"{path} is greyed out"
        self.panel.on_pet.close()
        hits[0].trigger()
        self.wait()

    def leave(self):
        self.wait()
        assert not self.errors, "the app raised:\n" + "\n".join(self.errors)
