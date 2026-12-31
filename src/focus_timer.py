"""The cushion that keeps the time while you focus: a small window where one of your pets sleeps.
What happens and when is focus.py's; this draws it and passes clicks on."""
import html
import math
import time

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetrics, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from focus import CHEER
from pet_life import RESTS, card_frame
from pixel_art import (BED, BED_DARK, BED_LIGHT, DONE, FLEECE, FLEECE_DARK, FLEECE_DEEP, HEART, LINE, PAW, PINK,
                       PINK_LIGHT, TODO, blow_up, grid_image, outlined, oval, stamp, tag, words, words_font)

PX = 1.5  # squares smaller than the game's: it stays in a corner while you work
GW, GH = 92, 100
W, H = round(GW * PX), round(GH * PX)
PET_H = round(62 * PX)
PET_FEET = 65 * PX  # inside the bed: its front hides the pet's paws
UNDER = (0, 102, GW, 15)  # a second tag, hanging from the time's; the window is that much taller then
CROSS = QRectF(W - 27, 22, 22, 22)

ZED = ("XXXXXX",
       "XXXXXX",
       "...XX.",
       "..XX..",
       ".XX...",
       "XXXXXX",
       "XXXXXX")
PAWS = 5  # stitched on the bed's front, filled one after the other as time goes by


def bed_shape(grow=0.0):
    """The whole bed from the front: a round, puffy rim, bulging a little below."""
    return oval(46, 57, 39 + grow, 17 + grow).united(oval(46, 65, 41 + grow, 18 + grow))


def hollow(grow=0.0):
    """Where the pet lies."""
    return oval(46, 54, 29 + grow, 10 + grow)


def bed_back():
    """What is behind the pet: the whole bed, and the fleece it lies on."""
    im = grid_image(GW, GH)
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
    im = grid_image(GW, GH)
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
    """Shows itself while there is a session, and once time is up until you play or put it away. Drag it anywhere.
    look(pet, anim, i, height) gives a pixmap; shown(widget) is called each time it appears. During a focus, hold() takes
    a thought; in the break, offer() asks in `bubble` what they would like, and a tag says how many notes() there are,
    which show_notes() opens."""
    bubble, hold, offer = None, staticmethod(lambda: None), staticmethod(lambda: None)  # set by build_tray, as are
    notes, show_notes = staticmethod(lambda: 0), staticmethod(lambda: None)

    def __init__(self, focus, look, prefs, shown=lambda w: None):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        for a in (Qt.WA_TranslucentBackground, Qt.WA_ShowWithoutActivating, Qt.WA_MacAlwaysShowToolWindow,
                  Qt.WA_AlwaysShowToolTips):
            self.setAttribute(a)
        self.setWindowTitle("Focus")
        self.focus, self.look, self.prefs, self.shown = focus, look, prefs, shown
        self.press = None  # (where the mouse went down, where the window was); a drag once it moved
        self.dragged = self.hover = False
        self.drawn = self.cheer_from = None
        self.back, self.front = bed_back(), bed_front()
        self.sure = QTimer(self, singleShot=True, interval=4000)  # the cross asks once before it stops
        self.sure.timeout.connect(self.update)
        self.got = QTimer(self, singleShot=True, interval=2500)  # "Got it.", once it holds a thought
        self.seconds = QTimer(self, interval=1000)
        self.seconds.timeout.connect(lambda: focus.tick(time.time()))
        self.frames = QTimer(self, interval=100)
        self.frames.timeout.connect(self.animate)
        focus.subscribe(self.refresh)

    def refresh(self):
        state = self.focus.state
        if not state or self.focus.playing:  # the pet is in the game meanwhile
            for t in (self.frames, self.sure, self.got):
                t.stop()
            if not state:
                self.seconds.stop()
                self.cheer_from = None
            self.hide()
            return
        if state == "done" and self.cheer_from is None:
            self.cheer_from = time.monotonic()
            self.sure.stop()
        if state == "focus":
            if self.cheer_from is not None and self.bubble:
                self.bubble.leave(self)  # its question about the break is answered, from elsewhere
            self.cheer_from = None
        self.fit()
        if not self.isVisible():
            self.place()
            self.show()
            self.shown(self)
            self.seconds.start()
            self.frames.start()
        self.update_if_changed()

    def under(self):
        """What the tag under the time's says: the one thing and, in the break, the thoughts that were kept."""
        if self.focus.state == "focus":
            return self.focus.thing
        n = self.notes()
        return f"{n} thought{'s' * (n != 1)}" if n else ""

    def fit(self):
        """Taller while it has that tag. The tooltip has the one thing whole."""
        tall = round(sum(UNDER[1::2]) * PX) + 1 if self.under() else H
        if tall != self.height():
            self.setFixedSize(W, tall)
            if self.isVisible():
                self.place(self.pos())
        focusing = self.focus.state == "focus"
        tip = [html.escape(self.under())] * bool(focusing and self.under())
        if focusing or self.under():
            tip.append("Something on your mind? Click, and I'll hold it for you." if focusing
                       else "What I kept for you is on the tag. Click it to see.")
        self.setToolTip("<br>".join(f"<span>{t}</span>" for t in tip))  # tags: the thing is shown as it was typed

    def place(self, at=None):
        """Where it was left, if that is still on a screen; else the bottom right corner. The second tag stays in sight."""
        at = self.prefs.value("focus/pos") if at is None else at
        if not isinstance(at, QPoint) or not QGuiApplication.screenAt(at + self.rect().center()):
            g = QGuiApplication.primaryScreen().availableGeometry()
            at = QPoint(g.right() - W - 24, g.bottom() - self.height() - 24)
        if self.under():
            g = QGuiApplication.screenAt(at + self.rect().center()).availableGeometry()
            at = QPoint(at.x(), min(at.y(), g.bottom() - self.height()))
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
            talking = self.bubble and self.bubble.over is self  # one thing at a time
            return "Well done!" if self.cheering() < CHEER or talking else "Take a break"
        if self.sure.isActive():
            return "Stop?"
        if self.got.isActive():
            return "Got it."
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
        now = (self.focus.pet, self.focus.stepped_down, self.sprite(), self.words(), self.under(), self.zeds(),
               round(self.focus.progress() * PAWS * len(PAW[0])))
        if now != self.drawn:
            self.drawn = now
            self.update()

    def paintEvent(self, _):
        state = self.focus.state
        qp = QPainter(self)
        blow_up(qp, self.back, PX)
        if self.focus.pet and not self.focus.stepped_down:
            pm = self.look(self.focus.pet, *self.sprite(), PET_H)
            w, h = pm.width() / pm.devicePixelRatio(), pm.height() / pm.devicePixelRatio()
            k = min(1.0, W / max(1, w))
            qp.setRenderHint(QPainter.SmoothPixmapTransform)
            qp.drawPixmap(QRectF(W / 2 - w * k / 2, PET_FEET - h * k, w * k, h * k), pm, QRectF(pm.rect()))
            qp.setRenderHint(QPainter.SmoothPixmapTransform, False)
        blow_up(qp, self.front, PX)
        over = grid_image(GW, sum(UNDER[1::2]))
        art = QPainter(over)
        self.paint_paws(art)
        tag(art, *self.tag(), strings=2)
        if self.under():
            tag(art, *UNDER)
            for x in (31, 60):  # it hangs from the time's
                art.fillRect(x, UNDER[1] - 2, 1, 2, LINE)
        if state == "done":
            if not self.focus.stepped_down:  # nothing drifting up beside an exercise
                self.paint_hearts(art)
        elif self.focus.pet:
            for i in range(self.zeds()):
                outlined(art, ZED, 60 + 8 * i, 22 - 9 * i, FLEECE)
        art.end()
        blow_up(qp, over, PX)
        words(qp, *self.tag(), self.words(), 13, size=PX)
        if self.under():
            letters = QFontMetrics(words_font(11))
            words(qp, *UNDER, letters.elidedText(self.under(), Qt.ElideRight, W - 12), 11, size=PX)
        if self.hover:
            self.paint_cross(qp)
        qp.end()

    def paint_paws(self, qp):
        wide, step = len(PAW[0]), 13
        done = round(self.focus.progress() * PAWS * wide)  # columns filled, over all the paws
        for i in range(PAWS):
            off = i - PAWS // 2
            x, y = 46 - wide // 2 + off * step, 72 - (off * off * 3 + 1) // 2  # along the bed's curve
            stamp(qp, PAW, x, y, TODO)
            stamp(qp, PAW, x, y, DONE, columns=max(0, done - i * wide))

    def tag(self):
        wide = 66 if self.focus.state == "done" else 42
        return 46 - wide // 2, 85, wide, 15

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
            qp.drawLine(c + QPointF(-3.5, -3.5 * k), c + QPointF(3.5, 3.5 * k))

    # ------------------------------------------------------------ its bubble
    def head(self):
        """Where the bubble goes, as Pet.head."""
        return self.x() + W // 2, self.y() + round(PET_FEET - PET_H * 0.92), self.y() + H

    def moveEvent(self, _):
        if self.bubble and self.bubble.over is self:
            self.bubble.follow()

    def hideEvent(self, _):
        if self.bubble:
            self.bubble.leave(self)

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
        elif CROSS.contains(e.position()):
            if self.sure.isActive() or self.focus.state == "done":
                self.focus.stop()
            else:
                self.sure.start()
                self.update()
        elif self.focus.state == "done":
            self.show_notes() if self.under() and e.position().y() >= UNDER[1] * PX else self.offer()
        else:
            self.hold()
