"""The cushion that keeps the time while you focus: a small window where one of your pets sleeps.
What happens and when is focus.py's; this draws it and passes clicks on."""
import math
import time

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from pet_life import RESTS, card_frame

PX = 2  # the cushion is pixel art, like the pets: everything of its own is drawn on a grid of squares this big
GW, GH = 92, 100
W, H = GW * PX, GH * PX
PET_H = 124
PET_FEET = 65 * PX  # inside the bed: its front hides the pet's paws
CROSS = QRectF(W - 32, 34, 26, 26)

LINE = QColor("#3d2620")  # the outline, as dark and warm as the pets' own
BED, BED_LIGHT, BED_DARK = QColor("#5f97a3"), QColor("#86bcc2"), QColor("#437582")
FLEECE, FLEECE_DARK, FLEECE_DEEP = QColor("#fff1d8"), QColor("#ecd3b0"), QColor("#cfae8b")
TODO, DONE = QColor("#3a6875"), QColor("#ffc35c")
PINK, PINK_LIGHT = QColor("#f0648c"), QColor("#ffb3c7")

PAW = (".XX.XX.",
       ".XX.XX.",
       "X.....X",
       "X.XXX.X",
       ".XXXXX.",
       ".XXXXX.")
HEART = (".XX.XX.",
         "XooXXXX",
         "XoXXXXX",
         ".XXXXX.",
         "..XXX..",
         "...X...")
ZED = ("XXXXXX",
       "XXXXXX",
       "...XX.",
       "..XX..",
       ".XX...",
       "XXXXXX",
       "XXXXXX")
PAWS = 5  # stitched on the bed's front, filled one after the other as time goes by


def stamp(qp, art, x, y, color, light=None, columns=99):
    """Pixel art given as rows of text: X in color, o in light. Only its first columns."""
    for j, row in enumerate(art):
        for i, c in enumerate(row[:columns]):
            if c != ".":
                qp.fillRect(x + i, y + j, 1, 1, light if c == "o" and light else color)


def outlined(qp, art, x, y, color, light=None):
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        stamp(qp, art, x + dx, y + dy, LINE)
    stamp(qp, art, x, y, color, light)


def oval(cx, cy, rx, ry):
    p = QPainterPath()
    p.addEllipse(QPointF(cx, cy), rx, ry)
    return p


def bed_shape(grow=0.0):
    """The whole bed from the front: a round, puffy rim, bulging a little below."""
    return oval(46, 57, 39 + grow, 17 + grow).united(oval(46, 65, 41 + grow, 18 + grow))


def hollow(grow=0.0):
    """Where the pet lies."""
    return oval(46, 54, 29 + grow, 10 + grow)


def grid_image():
    im = QImage(GW, GH, QImage.Format_ARGB32_Premultiplied)
    im.fill(Qt.transparent)
    return im


def bed_back():
    """What is behind the pet: the whole bed, and the fleece it lies on."""
    im = grid_image()
    qp = QPainter(im)
    qp.fillPath(oval(46, 83, 36, 3), QColor(0, 0, 0, 50))
    qp.fillPath(bed_shape(1), LINE)
    qp.fillPath(bed_shape(), BED)
    qp.setClipPath(bed_shape())
    qp.fillPath(oval(46, 57, 39, 17), BED_LIGHT)  # the rim catches the light
    qp.fillPath(oval(46, 59.5, 38, 17), BED)
    qp.setClipping(False)
    qp.fillPath(hollow(3), FLEECE_DARK)  # fleece all around the hollow
    qp.fillPath(hollow(2), FLEECE)
    qp.fillPath(hollow(), FLEECE_DEEP)
    qp.setClipPath(hollow())
    qp.fillPath(oval(46, 58, 29, 10), FLEECE_DARK)
    qp.end()
    return im


def bed_front():
    """What is before the pet: the near half of the rim, with fluffy fleece folded over it."""
    im = grid_image()
    near = QPainterPath()
    near.addRect(QRectF(0, 56, GW, GH))
    cloth = bed_shape().intersected(near).subtracted(hollow())
    qp = QPainter(im)
    qp.fillPath(bed_shape(1).intersected(near).subtracted(hollow()), LINE)
    qp.fillPath(cloth, BED)
    qp.setClipPath(cloth)
    qp.fillPath(bed_shape().subtracted(oval(46, 61, 44, 18.5)), BED_DARK)  # its underside
    tufts = [(46 + 31.5 * math.cos(a), 54 + 12 * math.sin(a)) for a in (math.pi * k / 12 for k in range(13))]
    for size, down, color in ((4.4, 1.2, BED_DARK), (3.8, 0.4, FLEECE_DARK), (3.4, -0.6, FLEECE)):
        for x, y in tufts:
            qp.fillPath(oval(x, y + down, size, size * 0.85), color)
    qp.end()
    return im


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
        self.back, self.front = bed_back(), bed_front()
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
            return "Stop?"
        return f"{f.minutes_left()} min"

    def zeds(self):
        """How many z's float over the sleeper. In step with its breathing, so they cost no repaint of their own."""
        return int(time.monotonic() * RESTS["sleep"][1]) % 4

    def animate(self):
        if self.focus.state == "done":  # hearts are drifting up
            self.update()
        else:
            self.update_if_changed()

    def update_if_changed(self):
        """Repaints only when something looks different: most of the time, nothing does."""
        now = (self.focus.pet, self.sprite(), self.words(), self.zeds(), round(self.focus.progress() * PAWS * len(PAW[0])))
        if now != self.drawn:
            self.drawn = now
            self.update()

    def paintEvent(self, _):
        state = self.focus.state
        qp = QPainter(self)
        self.paint_grid(qp, self.back)
        if self.focus.pet:
            pm = self.look(self.focus.pet, *self.sprite(), PET_H)
            w, h = pm.width() / pm.devicePixelRatio(), pm.height() / pm.devicePixelRatio()
            k = min(1.0, W / max(1, w))
            qp.setRenderHint(QPainter.SmoothPixmapTransform)
            qp.drawPixmap(QRectF(W / 2 - w * k / 2, PET_FEET - h * k, w * k, h * k), pm, QRectF(pm.rect()))
            qp.setRenderHint(QPainter.SmoothPixmapTransform, False)
        self.paint_grid(qp, self.front)
        over = grid_image()
        art = QPainter(over)
        self.paint_paws(art)
        self.paint_tag(art)
        if state == "done":
            self.paint_hearts(art)
        elif self.focus.pet:
            for i in range(self.zeds()):
                outlined(art, ZED, 60 + 8 * i, 22 - 9 * i, FLEECE)
        art.end()
        self.paint_grid(qp, over)
        self.paint_words(qp)
        if self.hover and state == "focus":
            self.paint_cross(qp)
        qp.end()

    def paint_grid(self, qp, image):
        qp.drawImage(QRectF(0, 0, W, H), image, QRectF(image.rect()))  # not smoothed: the squares stay square

    def paint_paws(self, qp):
        wide, step = len(PAW[0]), 13
        done = round(self.focus.progress() * PAWS * wide)  # columns filled, over all the paws
        for i in range(PAWS):
            off = i - PAWS // 2
            x, y = 46 - wide // 2 + off * step, 72 - (off * off * 3 + 1) // 2  # along the bed's curve
            stamp(qp, PAW, x, y, TODO)
            stamp(qp, PAW, x, y, DONE, columns=max(0, done - i * wide))

    def tag(self):
        wide = 42 if self.focus.state == "done" else 32
        return 46 - wide // 2, 86, wide, 13

    def paint_tag(self, qp):
        """A shop tag, hanging from the bed."""
        x, y, w, h = self.tag()
        for sx in (x + 6, x + w - 7):
            qp.fillRect(sx, 83, 1, 3, LINE)
        for inset, color in ((0, LINE), (1, FLEECE)):  # corners cut by a square
            qp.fillRect(x + inset + 1, y + inset, w - 2 * inset - 2, h - 2 * inset, color)
            qp.fillRect(x + inset, y + inset + 1, w - 2 * inset, h - 2 * inset - 2, color)
        qp.fillRect(x + 2, y + h - 2, w - 4, 1, FLEECE_DARK)

    def paint_words(self, qp):
        x, y, w, h = self.tag()
        font = QFont(["Arial Rounded MT Bold", "Segoe UI"])
        font.setPixelSize(14)
        font.setBold(True)
        qp.setFont(font)
        qp.setPen(LINE)
        qp.drawText(QRectF(x * PX, y * PX, w * PX, h * PX), Qt.AlignCenter, self.words())

    def paint_hearts(self, qp):
        t = self.cheering()
        for i, x in enumerate((8, 76, 16, 68)):
            age = (t - i * 0.6) % 2.4 / 2.4 if t > i * 0.6 else 1.0
            if age < 1:
                qp.setOpacity(min(1.0, 3 * (1 - age)))
                outlined(qp, HEART, x, round(40 - 34 * age), PINK, PINK_LIGHT)
        qp.setOpacity(1)

    def paint_cross(self, qp):
        qp.setRenderHint(QPainter.Antialiasing)
        qp.setPen(QPen(LINE, 2))
        qp.setBrush(QColor("#e0523f") if self.sure.isActive() else FLEECE)
        qp.drawEllipse(CROSS.adjusted(1, 1, -1, -1))
        qp.setPen(QPen(FLEECE if self.sure.isActive() else LINE, 2.5, Qt.SolidLine, Qt.RoundCap))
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
