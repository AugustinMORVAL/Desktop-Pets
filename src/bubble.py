"""What a pet says: a small cream bubble over its head, with a choice or two at most (four at the end of a focus)."""
import math
import re
import time

from PySide6.QtCore import QPoint, QPointF, QPropertyAnimation, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from pixel_art import treasure

LASTS = 10     # s at most before it fades, without choices
HOVER = 4      # s more when the mouse comes over it
UNSEEN = 60    # s at most that one waits for the mouse to move
MAX_W = 260  # a longer line wraps
TAIL = 8
CSS = """
* { font-family: "Arial Rounded MT Bold", "Chalkboard SE"; font-size: 13px; color: #5a3519; }
QPushButton { background: #ffdca6; border: 2px solid #d9924a; border-radius: 9px; padding: 3px 11px; font-size: 12px; }
QPushButton:hover { background: #ffd08a; }
QPushButton:pressed { background: #f5c074; }
"""


def reading_time(text, asking=False):
    """Seconds before a bubble fades: enough to read it, and a little more to choose."""
    return min(LASTS, max(4, 2.5 + 0.06 * len(text))) + (6 if asking else 0)


class Bubble(QWidget):
    """The one bubble on the screen. It follows the window it belongs to (`over`: a pet, or the cushion, with a head()),
    and never takes the keyboard. shown(widget) is called each time it appears."""

    def __init__(self, shown=lambda w: None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        for a in (Qt.WA_TranslucentBackground, Qt.WA_ShowWithoutActivating, Qt.WA_MacAlwaysShowToolWindow):
            self.setAttribute(a)
        self.setWindowTitle("Desktop Pet says")
        self.setStyleSheet(CSS)
        self.shown, self.over, self.tail = shown, None, 20
        self.unseen = None  # where the mouse was, while this waits for it to move; until when at most
        self.mouse = None   # where it was at the last look
        self.text = QLabel(textFormat=Qt.PlainText, alignment=Qt.AlignCenter, wordWrap=True)  # may hold what the user typed
        self.row = QGridLayout()  # two by two
        self.row.setSpacing(6)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(13, 9, 13, 9 + TAIL)
        lay.setSpacing(8)
        self.art = QLabel()
        line = QHBoxLayout()
        line.setSpacing(10)
        line.addWidget(self.art)
        line.addWidget(self.text)
        lay.addLayout(line)
        lay.setAlignment(line, Qt.AlignHCenter)
        lay.addLayout(self.row)
        self.wait = QTimer(self, singleShot=True)
        self.wait.timeout.connect(self.fade)
        self.fading = QPropertyAnimation(self, b"windowOpacity", self, duration=600, endValue=0.0)
        self.fading.finished.connect(self.leave)

    def say(self, pet, text, choices=(), lasts=None, show=None):
        """pet: its window. choices: (label, callback)s; clicking one closes the bubble, then calls back.
        lasts: seconds; else as long as it takes to read. math.inf: until the mouse has moved (UNSEEN at most), and
        then as long as usual. show: a treasure to draw beside the words."""
        self.fading.stop()
        self.setWindowOpacity(1.0)
        self.over = pet
        while self.row.count():
            old = self.row.takeAt(0).widget()
            old.hide()
            old.deleteLater()  # later: it may be the one just clicked
        text = re.sub(r"(\S{24})(?=\S)", "\\1\u200b", text)  # a long link wraps too
        self.text.setText(text)
        self.text.ensurePolished()  # the style sheet's font, to measure with
        size = self.text.fontMetrics().boundingRect(QRect(0, 0, MAX_W, 1000), Qt.TextWordWrap, text).size()
        self.text.setFixedSize(size.width() + 2, size.height())
        if show:
            im = treasure(show)
            pm = QPixmap.fromImage(im.scaled(im.size() * 6))  # squares of 3, sharp on dense screens too
            pm.setDevicePixelRatio(2)
            self.art.setPixmap(pm)
        self.art.setVisible(bool(show))
        self.setAccessibleName(text)
        for i, (label, act) in enumerate(choices):
            b = QPushButton(label)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, act=act: (self.leave(), act()))
            self.row.addWidget(b, i // 2, i % 2)
            b.show()  # or the layout would leave it out of the bubble's size
        self.layout().activate()
        self.setFixedSize(self.layout().sizeHint())
        self.follow()
        if not self.isVisible():
            self.show()
            self.shown(self)
        self.update()
        self.mouse, self.usual = QCursor.pos(), round(1000 * reading_time(text, bool(choices)))
        self.unseen = (self.mouse, time.monotonic() + UNSEEN) if lasts == math.inf else None
        self.wait.start(500 if self.unseen else round(1000 * lasts) if lasts else self.usual)

    def leave(self, pet=None):
        """Away at once; given a pet, only if the bubble is its."""
        if pet in (None, self.over):
            self.wait.stop()
            self.fading.stop()
            self.over = None
            self.hide()

    def fade(self):
        at, was = QCursor.pos(), self.mouse
        self.mouse = at
        if self.unseen is not None:
            back = self.unseen[0] != at or time.monotonic() > self.unseen[1]
            if back:
                self.unseen = None
            self.wait.start(self.usual if back else 500)
        elif at != was and self.geometry().contains(at):  # being read, or about to be answered; not a mouse left there
            self.wait.start(1000 * HOVER)
        else:
            self.fading.start()

    def follow(self):
        """Over its pet's head, whole on the pet's screen, the tail pointing at the pet."""
        x, top, feet = self.over.head()
        screen = QGuiApplication.screenAt(QPoint(x, feet - 10)) or QGuiApplication.primaryScreen()
        g = screen.availableGeometry()
        left = min(max(g.left() + 4, x - self.width() // 2), g.right() - self.width() - 4)
        tail = min(max(18, x - left), self.width() - 18)
        if tail != self.tail:
            self.tail = tail
            self.update()
        self.move(left, max(g.top() + 4, top - self.height()))

    def paintEvent(self, _):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        card = QRectF(self.rect()).adjusted(1, 1, -1, -1 - TAIL)
        shape, tail = QPainterPath(), QPainterPath(QPointF(self.tail - 7, card.bottom() - 1))
        shape.addRoundedRect(card, 11, 11)
        tail.lineTo(self.tail, card.bottom() + TAIL)
        tail.lineTo(self.tail + 7, card.bottom() - 1)
        tail.closeSubpath()
        shape = shape.united(tail)
        qp.fillPath(shape, QColor(255, 248, 232))
        qp.setPen(QPen(QColor(205, 160, 110), 2))
        qp.drawPath(shape)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and not self.row.count():  # with choices, a click beside a button must not lose them
            self.leave()
