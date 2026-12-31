"""The ball's row in the window, under Play on Home."""
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout

from hub import button, setting


class FetchRow(QFrame):
    """Throw a ball: takes it out, throws it by itself, puts it away. With nobody out, a pet comes for it."""

    def __init__(self, fetch, shop):
        super().__init__(objectName="group")
        self.fetch = fetch
        self.throw_btn = button("Throw", "primary", lambda: (shop.somebody(), fetch.start()))
        self.away_btn = button("Put away", "ghost", lambda: fetch.stop())
        row = setting("Throw a ball", "-", self.away_btn, self.throw_btn)
        self.line = row.findChild(QLabel, "rowSub")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(row)
        fetch.subscribe(self.refresh)
        shop.subscribe(self.refresh)
        self.refresh()

    def refresh(self):
        fetch = self.fetch
        self.away_btn.setVisible(fetch.ball is not None)
        someone = any(p != fetch.shop.tucked for p in fetch.shop.names())
        self.throw_btn.setEnabled(someone and not fetch.shop.quiet)
        self.line.setText("Not while your pets are resting." if fetch.shop.quiet
                          else "Drag the ball and let go, or just click it. A pet brings it back." if someone
                          else "Add a pet first.")
