"""The cushion that keeps the time while you focus: a small window where one of your pets sleeps.
What happens and when is focus.py's; this draws it and passes clicks on."""
import time

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QWidget

from hub import ACCENT, paw
from pet_life import RESTS, card_frame

PAWS = 5  # filled one after the other as time goes by
W, H = 168, 190
PET_H = 96
PET_FEET = 112  # where the pet lies on the cushion
CUSHION = QRectF(12, 92, W - 24, 44)
PILL = QRectF(18, 142, W - 36, 44)
CROSS = QRectF(W - 30, 4, 24, 24)
INK, CREAM = QColor("#221c17"), QColor("#fff4de")


class Cushion(QWidget):
    """Shows itself while there is a session, and once time is up until it is clicked. Drag it anywhere.
    look(pet, anim, i, height) gives a pixmap; shown(widget) is called each time it appears."""

    def __init__(self, focus, look, prefs, shown=lambda w: None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        for a in (Qt.WA_TranslucentBackground, Qt.WA_ShowWithoutActivating, Qt.WA_MacAlwaysShowToolWindow):
            self.setAttribute(a)
        self.setWindowTitle("Focus")
        self.setFixedSize(W, H)
        self.focus, self.look, self.prefs, self.shown = focus, look, prefs, shown
        self.press = None  # (where the mouse went down, where the window was); a drag once it moved
        self.dragged = self.hover = False
        self.drawn = self.cheer_from = None
        self.sure = QTimer(self, singleShot=True, interval=4000)  # the cross asks once before it stops
        self.sure.timeout.connect(self.update)
        self.seconds = QTimer(self, interval=1000)
        self.seconds.timeout.connect(lambda: focus.tick(time.time()))
        self.frames = QTimer(self, interval=100)
        self.frames.timeout.connect(self.animate)
        focus.subscribe(self.refresh)

    def refresh(self):
        state = self.focus.state
        if not state:
            for t in (self.seconds, self.frames, self.sure):
                t.stop()
            self.cheer_from = None
            self.hide()
            return
        if state == "done" and self.cheer_from is None:
            self.cheer_from = time.monotonic()
            self.sure.stop()
        if state == "focus":
            self.cheer_from = None
        if not self.isVisible():
            self.place()
            self.show()
            self.shown(self)
            self.seconds.start()
            self.frames.start()
        self.update_if_changed()

    def place(self):
        """Where it was left, if that is still on a screen; else the bottom right corner."""
        at = self.prefs.value("focus/pos")
        if not isinstance(at, QPoint) or not QGuiApplication.screenAt(at + self.rect().center()):
            g = QGuiApplication.primaryScreen().availableGeometry()
            at = QPoint(g.right() - W - 24, g.bottom() - H - 24)
        self.move(at)

    # ------------------------------------------------------------ what it shows
    def cheering(self):
        return 0.0 if self.cheer_from is None else time.monotonic() - self.cheer_from

    def sprite(self):
        if self.focus.state == "done":  # a good stretch, then it sits and waits for you
            t = self.cheering()
            return ("stretch", min(5, int(t * 4))) if t < 2 else ("sit", card_frame("sit", t - 2))
        frames, fps = RESTS["sleep"]
        return "sleep", frames[int(time.monotonic() * fps) % len(frames)]

    def words(self):
        f = self.focus
        if f.state == "done":
            return "Well done!"
        if self.sure.isActive():
            return "Stop? Click again"
        return f"{f.minutes_left()} min left"

    def animate(self):
        if self.focus.state == "done":  # hearts are drifting up
            self.update()
        else:
            self.update_if_changed()

    def update_if_changed(self):
        """Repaints only when something looks different: most of the time, nothing does."""
        now = (self.focus.pet, self.sprite(), self.words(), round(self.focus.progress() * 200))
        if now != self.drawn:
            self.drawn = now
            self.update()

    def paintEvent(self, _):
        qp = QPainter(self)
        qp.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        qp.setPen(Qt.NoPen)
        self.paint_cushion(qp)
        if self.focus.pet:
            pm = self.look(self.focus.pet, *self.sprite(), PET_H)
            w, h = pm.width() / pm.devicePixelRatio(), pm.height() / pm.devicePixelRatio()
            k = min(1.0, (W - 8) / max(1, w))
            qp.drawPixmap(QRectF(W / 2 - w * k / 2, PET_FEET - h * k, w * k, h * k), pm, QRectF(pm.rect()))
        if self.focus.state == "done":
            self.paint_hearts(qp)
        self.paint_pill(qp)
        if self.hover and self.focus.state == "focus":
            self.paint_cross(qp)
        qp.end()

    def paint_cushion(self, qp):
        qp.setBrush(QColor(0, 0, 0, 45))
        qp.drawEllipse(CUSHION.adjusted(6, 14, -6, 5))
        for box, top, bottom in ((CUSHION, "#e58f6d", "#b85f4a"), (CUSHION.adjusted(12, 3, -12, -13), "#f7c3a0", "#eda582")):
            g = QLinearGradient(box.topLeft(), box.bottomLeft())
            g.setColorAt(0, QColor(top))
            g.setColorAt(1, QColor(bottom))
            qp.setBrush(g)
            qp.drawRoundedRect(box, box.height() / 2, box.height() / 2)

    def paint_pill(self, qp):
        qp.setPen(Qt.NoPen)
        qp.setBrush(QColor(34, 28, 23, 225))
        qp.drawRoundedRect(PILL, 14, 14)
        font = QFont(self.font())
        font.setPixelSize(13)
        font.setBold(True)
        qp.setFont(font)
        qp.setPen(CREAM)
        qp.drawText(QRectF(PILL.x(), PILL.y() + 4, PILL.width(), 18), Qt.AlignCenter, self.words())
        qp.setPen(Qt.NoPen)
        step, done = 19, self.focus.progress() * PAWS
        for i in range(PAWS):
            c = QPointF(PILL.center().x() + (i - (PAWS - 1) / 2) * step, PILL.y() + 32)
            paw(qp, c, 10, 0, QColor(255, 244, 222, 60))
            if done > i:  # filled from the left
                qp.save()
                qp.setClipRect(QRectF(c.x() - 8, c.y() - 10, 16 * min(1.0, done - i), 20))
                paw(qp, c, 10, 0, QColor(ACCENT))
                qp.restore()

    def paint_hearts(self, qp):
        font = QFont(self.font())
        t = self.cheering()
        for i, x in enumerate((38, 128, 62, 112)):
            age = (t - i * 0.6) % 2.4 / 2.4 if t > i * 0.6 else 1.0
            font.setPixelSize(15 + 3 * (i % 2))
            qp.setFont(font)
            qp.setPen(QColor(240, 90, 130, round(255 * (1 - age))))
            qp.drawText(QRectF(x - 15, 60 - 50 * age, 30, 30), Qt.AlignCenter, "♥")

    def paint_cross(self, qp):
        qp.setPen(Qt.NoPen)
        qp.setBrush(QColor("#c42b1c") if self.sure.isActive() else INK)
        qp.drawEllipse(CROSS)
        qp.setPen(QPen(CREAM, 2, Qt.SolidLine, Qt.RoundCap))
        c = CROSS.center()
        for k in (-1, 1):
            qp.drawLine(c + QPointF(-4, -4 * k), c + QPointF(4, 4 * k))

    # ------------------------------------------------------------ mouse
    def enterEvent(self, _):
        self.hover = True
        self.update()

    def leaveEvent(self, _):
        self.hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.press, self.dragged = (e.globalPosition().toPoint(), self.pos()), False

    def mouseMoveEvent(self, e):
        if self.press:
            by = e.globalPosition().toPoint() - self.press[0]
            self.dragged = self.dragged or by.manhattanLength() > 6
            if self.dragged:
                self.move(self.press[1] + by)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or not self.press:
            return
        self.press = None
        if self.dragged:
            self.prefs.setValue("focus/pos", self.pos())
        elif self.focus.state == "done":
            self.focus.stop()
        elif CROSS.contains(e.position()):
            if self.sure.isActive():
                self.focus.stop()
            else:
                self.sure.start()
                self.update()
