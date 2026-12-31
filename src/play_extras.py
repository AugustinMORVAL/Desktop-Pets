"""Rows of the window for Fetch and Rough day, each a widget of its own to put on any page."""
import time

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from hub import add_row, button, group, label, setting
from rough_day import HELP, IDEA


class FetchRow(QWidget):
    """Throw a ball: takes it out, throws it by itself, puts it away."""

    def __init__(self, fetch, shop):
        super().__init__()
        self.fetch = fetch
        self.throw_btn = button("Throw", "primary", lambda: fetch.start())
        self.away_btn = button("Put away", "ghost", lambda: fetch.stop())
        row = setting("Throw a ball", "-", self.away_btn, self.throw_btn)
        self.line = row.findChild(QLabel, "rowSub")
        _boxed(self, row)
        fetch.subscribe(self.refresh)
        shop.subscribe(self.refresh)
        self.refresh()

    def refresh(self):
        fetch = self.fetch
        self.away_btn.setVisible(fetch.ball is not None)
        self.throw_btn.setEnabled(fetch.available())
        self.line.setText("Drag the ball and let go, or just click it. A pet brings it back." if fetch.available()
                          else "Not while your pets are resting." if fetch.shop.quiet else "Let a pet out first.")


class RoughDayRow(QWidget):
    """Rough day: starts and ends it; meanwhile, a tiny idea, and what to do if it is too much."""

    def __init__(self, rough, shop):
        super().__init__()
        self.rough = rough
        self.idea_btn = button(IDEA, "ghost", lambda: rough.idea())
        self.btn = button("Start", "primary", lambda: rough.stop() if rough.on else rough.start(time.time()))
        row = setting("Rough day", "-", self.idea_btn, self.btn)
        self.line = row.findChild(QLabel, "rowSub")
        self.help = QFrame(objectName="row")
        lay = QHBoxLayout(self.help)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.addWidget(label(HELP, "rowSub", wordWrap=True))
        _boxed(self, row)
        self.layout().itemAt(0).widget().layout().addWidget(self.help)
        rough.subscribe(self.refresh)
        shop.subscribe(self.refresh)
        self.refresh()

    def refresh(self):
        rough = self.rough
        self.btn.setText("Back to usual" if rough.on else "Start")
        self.btn.setEnabled(rough.on or rough.available())
        self.idea_btn.setVisible(rough.on)
        self.idea_btn.setEnabled(bool(rough.shop.on_screen()))
        self.help.setVisible(rough.on)
        self.line.setText("Your pets are staying close to you." if rough.on
                          else "Your pets come and lie down close to you, and stay quiet for half an hour." if rough.available()
                          else "Add a pet first.")


def _boxed(widget, row):
    lay, box = QVBoxLayout(widget), group()
    lay.setContentsMargins(0, 0, 0, 0)
    add_row(box, row)
    lay.addWidget(box)
