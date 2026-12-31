"""The ball of Fetch on the screen: draws the Ball of fetch.py, and hands it the mouse. On the pets' clock, never its own."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QTransform
from PySide6.QtWidgets import QWidget

from fetch import CELLS
from pet_life import QUICK, SLOW
from pixel_art import blow_up, grid_image, outlined

GREEN, SEAM = QColor("#c9dc4a"), QColor("#fffbe6")
BALL = ("..XXXo..",
        ".XXXoXX.",
        "XXXXoXXX",
        "XXXXXooo",
        "oooXXXXX",
        "XXXoXXXX",
        ".XXoXXX.",
        "..oXXX..")


class BallWindow(QWidget):
    """There while there is a ball. Drag it and let go to throw it, click it to throw it gently, right-click it to put it
    away. It never takes the keyboard. ticker: the pets' clock; shown(widget) is called each time it appears."""

    def __init__(self, fetch, stage, ticker, shown=lambda w: None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        for a in (Qt.WA_TranslucentBackground, Qt.WA_ShowWithoutActivating, Qt.WA_MacAlwaysShowToolWindow):
            self.setAttribute(a)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.OpenHandCursor)
        self.setWindowTitle("Desktop Pet's ball")
        self.setAccessibleName("Ball")
        self.fetch, self.stage, self.ticker, self.shown = fetch, stage, ticker, shown
        self.press = self.drawn = None
        self.art = grid_image(CELLS, CELLS)
        qp = QPainter(self.art)
        outlined(qp, BALL, 1, 1, GREEN, SEAM)
        qp.end()
        fetch.subscribe(self.refresh)

    def refresh(self):
        there = self.fetch.ball is not None
        if there == self.isVisible():
            return
        self.press = None
        if there:
            self.ticker().add(self)
            self.place()
            self.show()
            self.shown(self)
        else:
            self.ticker().remove(self)
            self.hide()

    def tick(self, dt, world):
        """Called by the ticker, as for a pet; returns how soon it needs the next tick, in ms."""
        ball, was = self.fetch.ball, self.fetch.ball.state
        self.fetch.advance(dt, world, self.stage.mouth(self.fetch.pet) if was == "carried" else None)
        if not self.fetch.ball:
            return SLOW
        self.place()
        return QUICK if ball.moving() else SLOW

    def place(self):
        ball = self.fetch.ball
        turn = int(ball.x // (ball.sw * 0.8)) % 4  # it rolls, a quarter at a time: the squares stay square
        now = (ball.state, ball.sw, turn)
        if self.drawn != now:
            if self.drawn is None or self.drawn[0] != ball.state:
                self.raise_()  # over the pet that carries it
            self.drawn = now
            self.setFixedSize(ball.sw, ball.sw)
            self.update()
        self.move(round(ball.x - ball.sw / 2), round(ball.y - ball.sw))

    def paintEvent(self, _):
        if self.drawn:
            qp = QPainter(self)
            blow_up(qp, self.art.transformed(QTransform().rotate(90 * self.drawn[2])), self.drawn[1] // CELLS)
            qp.end()

    # ------------------------------------------------------------ mouse
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.press = e.globalPosition().toPoint()

    def mouseMoveEvent(self, e):
        ball = self.fetch.ball
        if ball and self.press and ball.state != "held" \
                and (e.globalPosition().toPoint() - self.press).manhattanLength() > 6:
            ball.hold(self.press.x(), self.press.y())

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.press and self.fetch.ball:
            self.press = None
            self.fetch.release() if self.fetch.ball.state == "held" else self.fetch.throw()

    def contextMenuEvent(self, _):
        self.fetch.stop()
