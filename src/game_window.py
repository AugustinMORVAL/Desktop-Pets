"""The window of the little game of the break: a room going by, a pet that strolls or runs, and what is in its way.
The rules are jump_game.py's; when it may be played is focus.py's."""
import math

from PySide6.QtCore import QElapsedTimer, QEvent, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QAbstractButton, QWidget

from catalogue import title_of
from jump_game import HANGS, PET_X, SLOWEST, WIDTH, JumpGame, first_mode
from pet_life import SCREEN_FPS, card_frame
from pixel_art import (BED, BED_DARK, BED_LIGHT, DONE, FLEECE, FLEECE_DARK, HEART, LINE, PAW, PINK, PINK_LIGHT, PX, blow_up,
                       grid_image, outlined, oval, stamp, tag, words)

HEIGHT = 140
WAINSCOT, SKIRTING, FLOOR, FEET = 66, 97, 102, 121  # from the top: where each begins, and where things stand
PET_H = 104
FAR = 0.35      # how fast the wall goes by, against the floor
AGAIN = 0.6     # s after a bump before a press starts again: the last jump was often just too late
HINT = 6        # s the first words of a stroll stay
KIND = ("That was a lovely run.", "Nicely done.", "That was fun.", "What good company.")  # at the end of a run

WALL, WALL_STRIPE = QColor("#f6dfbd"), QColor("#f1d4ab")
WOOD, WOOD_LIGHT, WOOD_DARK = QColor("#c58a5a"), QColor("#d59d6c"), QColor("#a56f45")
SKY, SKY_LOW, SUN = QColor("#8fcbe0"), QColor("#c4e6e6"), QColor("#ffe3a1")
LEAF, LEAF_LIGHT, LEAF_DARK = QColor("#5f9e5a"), QColor("#8cc474"), QColor("#437a48")
CORAL, CORAL_LIGHT, CORAL_DARK = QColor("#e2765a"), QColor("#f7a585"), QColor("#b9543f")
CARD, CARD_LIGHT, CARD_DARK = QColor("#d8a367"), QColor("#ecc38b"), QColor("#b27f48")


def painted(w, h, draw):
    im = grid_image(w, h)
    qp = QPainter(im)
    draw(qp)
    qp.end()
    return im


def box(qp, x, y, w, h, color, light=None, dark=None):
    """A block with an outline, lit from above."""
    qp.fillRect(x, y, w, h, LINE)
    qp.fillRect(x + 1, y + 1, w - 2, h - 2, color)
    if light:
        qp.fillRect(x + 1, y + 1, w - 2, 1, light)
    if dark:
        qp.fillRect(x + 1, y + h - 2, w - 2, 1, dark)


# ---------------------------------------------------------------- what lies about (sizes: jump_game.THINGS)
def yarn(qp):
    qp.fillPath(oval(7.5, 7.5, 7.5, 7.5), LINE)
    qp.fillPath(oval(7.5, 7.5, 6.5, 6.5), CORAL)
    qp.setClipPath(oval(7.5, 7.5, 6.5, 6.5))
    for k in range(-1, 3):  # the thread, wound round
        for i in range(15):
            y = round(3 + k * 4 + 2.2 * math.sin(i / 4.5))
            qp.fillRect(i, y, 1, 1, CORAL_DARK)
            qp.fillRect(i, y + 1, 1, 1, CORAL_LIGHT)
    qp.setClipping(False)
    for x, y in ((14, 14), (15, 14), (16, 13), (17, 13), (18, 14), (19, 14)):
        qp.fillRect(x, y, 1, 1, CORAL_DARK)


def books(qp):
    box(qp, 1, 8, 20, 5, BED, BED_LIGHT, BED_DARK)
    box(qp, 0, 4, 18, 5, CORAL, CORAL_LIGHT, CORAL_DARK)
    box(qp, 3, 0, 17, 5, DONE, FLEECE, CARD_DARK)
    for x, y in ((17, 9), (14, 5), (5, 1)):  # a band on each spine
        qp.fillRect(x, y, 2, 3, FLEECE)


def carton(qp):
    box(qp, 1, 4, 18, 14, CARD, CARD_LIGHT, CARD_DARK)
    box(qp, 0, 1, 9, 4, CARD_LIGHT, None, CARD)
    box(qp, 11, 1, 9, 4, CARD_LIGHT, None, CARD)
    stamp(qp, PAW, 7, 8, CARD_DARK)


def puddle(qp):
    qp.fillPath(oval(16, 3.5, 16, 3.5), LINE)
    qp.fillPath(oval(16, 3.5, 15, 2.6), SKY)
    qp.fillRect(8, 2, 8, 1, SKY_LOW)
    qp.fillRect(18, 2, 3, 1, FLEECE)


def plant(qp):
    for x, y, rx, ry in ((8, 9, 4, 8), (4, 11, 4, 6), (12, 11, 4, 6)):
        qp.fillPath(oval(x, y, rx, ry), LINE)
    for x, y, rx, ry, c in ((4, 11, 3, 5, LEAF_DARK), (12, 11, 3, 5, LEAF), (8, 9, 3, 7, LEAF_LIGHT)):
        qp.fillPath(oval(x, y, rx, ry), c)
    qp.fillRect(8, 4, 1, 11, LEAF_DARK)
    box(qp, 1, 15, 14, 4, CORAL_LIGHT, None, CORAL)
    box(qp, 2, 18, 12, 8, CORAL, None, CORAL_DARK)


def tower(qp):
    for x, y in ((1, 38), (3, 19), (0, 0)):
        im = painted(20, 18, carton)
        qp.drawImage(x, y, im)


def pair(qp):
    qp.drawImage(0, 8, painted(20, 18, carton))
    qp.drawImage(24, 0, painted(16, 26, plant))


def lamp(qp):
    """Hangs from the ceiling, its cord included."""
    qp.fillRect(13, 0, 2, LAMP_H - 17, LINE)
    y = LAMP_H - 17
    qp.fillPath(oval(14, LAMP_H - 4, 5, 4), LINE)
    qp.fillPath(oval(14, LAMP_H - 4.5, 4, 3), FLEECE)
    for i in range(12):  # the shade, wider and wider
        half = 4 + i * 0.8
        qp.fillRect(round(14 - half) - 1, y + i, round(2 * half) + 2, 2, LINE)
    for i in range(11):
        half = 4 + i * 0.8
        qp.fillRect(round(14 - half), y + 1 + i, round(2 * half), 1, DONE if i < 8 else CORAL)
        qp.fillRect(round(14 - half), y + 1 + i, 2, 1, SUN)


LAMP_H = 65  # how low it hangs: over a pet that runs, in the way of one that jumps
LOOKS = {"tower": (23, 56, tower), "pair": (40, 26, pair), "lamp": (28, LAMP_H, lamp), "yarn": (20, 15, yarn), "books": (21, 13, books), "box": (20, 18, carton), "puddle": (32, 7, puddle),
         "plant": (16, 26, plant)}


# ---------------------------------------------------------------- the room
FAR_W, NEAR_W = 260, 96  # how long the wall and the floor are before they come round again


def wall(qp):
    qp.fillRect(0, 0, FAR_W, WAINSCOT, WALL)
    for x in range(0, FAR_W, 20):
        qp.fillRect(x, 0, 10, WAINSCOT, WALL_STRIPE)
    # a window, the sky and a hill behind it
    box(qp, 26, 8, 54, 46, FLEECE)
    qp.fillRect(30, 12, 46, 38, SKY)
    qp.fillRect(30, 32, 46, 18, SKY_LOW)
    qp.setClipRect(30, 12, 46, 38)
    qp.fillPath(oval(64, 22, 5, 5), SUN)
    for x, y in ((38, 20), (43, 18), (48, 20)):
        qp.fillPath(oval(x, y, 5, 3), FLEECE)
    qp.fillPath(oval(42, 54, 24, 14), LEAF_LIGHT)
    qp.fillPath(oval(74, 54, 20, 11), LEAF)
    qp.setClipping(False)
    qp.fillRect(52, 12, 2, 38, FLEECE)
    qp.fillRect(30, 30, 46, 2, FLEECE)
    box(qp, 22, 52, 62, 5, FLEECE, None, FLEECE_DARK)
    # a picture of a paw
    box(qp, 112, 16, 30, 28, WOOD, WOOD_LIGHT, WOOD_DARK)
    qp.fillRect(115, 19, 24, 22, FLEECE)
    paw = painted(9, 8, lambda q: stamp(q, PAW, 1, 1, CORAL))
    qp.drawImage(QRectF(118, 21, 18, 16), paw, QRectF(paw.rect()))
    # a shelf with books and a plant
    x = 176
    for w, h, c in ((5, 15, BED), (6, 18, CORAL), (4, 13, DONE), (6, 16, LEAF)):
        box(qp, x, 40 - h, w + 1, h, c)
        x += w
    box(qp, 206, 32, 11, 8, CORAL_LIGHT, None, CORAL)
    for x, y in ((207, 27), (211, 24), (215, 27)):
        qp.fillPath(oval(x, y, 3.5, 5.5), LINE)
        qp.fillPath(oval(x, y, 2.5, 4.5), LEAF)
    box(qp, 170, 39, 54, 5, WOOD, WOOD_LIGHT, WOOD_DARK)
    # panelling
    qp.fillRect(0, WAINSCOT, FAR_W, SKIRTING - WAINSCOT, BED)
    qp.fillRect(0, WAINSCOT, FAR_W, 1, LINE)
    qp.fillRect(0, WAINSCOT + 1, FAR_W, 2, BED_LIGHT)
    qp.fillRect(0, WAINSCOT + 3, FAR_W, 1, BED_DARK)
    for x in range(0, FAR_W, 26):
        qp.fillRect(x + 4, WAINSCOT + 8, 18, 18, BED_DARK)
        qp.fillRect(x + 5, WAINSCOT + 9, 17, 17, BED_LIGHT)
        qp.fillRect(x + 5, WAINSCOT + 9, 16, 16, BED)
    qp.fillRect(0, SKIRTING, FAR_W, FLOOR - SKIRTING, FLEECE)
    qp.fillRect(0, FLOOR - 1, FAR_W, 1, LINE)
    qp.fillRect(0, SKIRTING, FAR_W, 1, BED_DARK)


def floor(qp):
    qp.fillRect(0, 0, NEAR_W, HEIGHT - FLOOR, WOOD)
    for row, y in enumerate((0, 8, 18, 29)):
        qp.fillRect(0, y, NEAR_W, 1, WOOD_DARK if row else WOOD_LIGHT)
        qp.fillRect(0, y + 1, NEAR_W, 1, WOOD_LIGHT)
        x = (row * 41 + 10) % NEAR_W
        qp.fillRect(x, y, 1, 11, WOOD_DARK)
        for k in (17, 58):  # the grain
            qp.fillRect((x + k) % (NEAR_W - 14), y + 5, 12, 1, WOOD_LIGHT)


# ---------------------------------------------------------------- the window
class ModeButton(QAbstractButton):
    """Stroll or Run, on a shop tag. The arrow keys pick one; Space, Enter or a click starts it."""
    W, H = 70, 20

    def __init__(self, game, mode, x):
        super().__init__(game, text=mode.capitalize(), checkable=True, autoExclusive=True)
        self.mode = mode
        self.setGeometry(x * PX, 50 * PX, self.W * PX, self.H * PX)
        self.setCursor(Qt.PointingHandCursor)

    def focusInEvent(self, e):
        self.setChecked(True)
        super().focusInEvent(e)

    def enterEvent(self, _):
        self.update()

    def leaveEvent(self, _):
        self.update()

    def paintEvent(self, _):
        im = grid_image(self.W, self.H)
        art = QPainter(im)
        tag(art, 0, 0, self.W, self.H)
        if self.isChecked() or self.underMouse():
            art.fillRect(2, 2, self.W - 4, self.H - 4, DONE if self.isChecked() else FLEECE_DARK)
        if self.isChecked():
            stamp(art, PAW, 7, 7, LINE)
        art.end()
        qp = QPainter(self)
        blow_up(qp, im)
        words(qp, 0, 0, self.W, self.H, self.text(), 16)
        qp.end()


class GameWindow(QWidget):
    """Shows itself while focus.playing. look(pet, anim, i, height) gives a pixmap; shown(widget) is called once
    it is up, to bring it in front. The only writer of the key `focus/game`: how they played last, "stroll" or "run"."""

    def __init__(self, focus, look, prefs, icon=None, shown=lambda w: None):
        super().__init__(None, Qt.Window | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)
        if icon:
            self.setWindowIcon(icon)
        self.setFixedSize(WIDTH * PX, HEIGHT * PX)
        self.setFocusPolicy(Qt.StrongFocus)
        self.focus, self.look, self.prefs, self.shown = focus, look, prefs, shown
        self.game = JumpGame()
        self.modes = [ModeButton(self, "stroll", 88), ModeButton(self, "run", 162)]
        for b in self.modes:
            b.toggled.connect(lambda on, mode=b.mode: on and self.choose(mode))
            b.clicked.connect(self.press)
        self.pet, self.paused, self.record = None, False, False
        self.puff = None  # (how far it had run, how high it was) at its second jump
        self.since = 0.0  # s since the game's state changed
        self.legs = 0.0   # frames of its run gone by
        self.wall, self.floor = painted(FAR_W, FLOOR, wall), painted(NEAR_W, HEIGHT - FLOOR, floor)
        self.things = {k: painted(w, h, draw) for k, (w, h, draw) in LOOKS.items()}
        self.clock = QElapsedTimer()
        self.timer = QTimer(self, interval=16, timerType=Qt.PreciseTimer)
        self.timer.timeout.connect(lambda: self.advance(self.clock.restart() / 1000))
        focus.subscribe(self.refresh)

    def refresh(self):
        if self.focus.playing and self.focus.pet != self.pet and self.isVisible():  # removed, or renamed: another goes on
            self.pet = self.focus.pet
            if self.pet is None:
                self.close()
                return
        if self.focus.playing and not self.isVisible():
            self.pet = self.focus.pet
            self.setWindowTitle(f"A break with {title_of(self.pet)}")
            self.game.slow = self.focus.shop.less_motion
            mode = first_mode(self.prefs.value("focus/game"), self.focus.best, self.game.slow)
            self.choose(mode)
            for b in self.modes:
                b.setChecked(b.mode == mode)
                b.show()
            self.since, self.paused = 0.0, False
            self.move(QGuiApplication.primaryScreen().availableGeometry().center() - self.rect().center())
            self.show()
            self.raise_()
            self.activateWindow()
            next(b for b in self.modes if b.isChecked()).setFocus()
            self.shown(self)
            self.clock.start()
            self.timer.start()
        elif not self.focus.playing and self.isVisible():
            self.close()

    def closeEvent(self, e):
        self.timer.stop()
        super().closeEvent(e)
        self.focus.leave_game()

    # ------------------------------------------------------------ playing
    def choose(self, mode):
        self.game.stroll = mode == "stroll"
        self.game.reset()
        self.update()

    def advance(self, dt):
        if self.paused:
            return
        was = self.game.state
        self.game.advance(dt)
        self.since += dt
        self.legs += dt * (self.game.speed / 4 if self.game.stroll else SCREEN_FPS["run"] * self.game.speed / SLOWEST * 0.9)
        if was == "running" and self.game.state == "over":
            self.since = 0.0
            self.record = self.focus.score(self.game.score, self.pet)
        self.update()

    def press(self):
        if self.paused:
            self.paused = False
            self.clock.restart()
            return
        if self.game.state == "over" and (self.since < AGAIN or not self.focus.can_play()):
            return
        if self.game.state == "ready":
            self.prefs.setValue("focus/game", "stroll" if self.game.stroll else "run")
            self.setFocus()
            for b in self.modes:
                b.hide()
        if self.game.state != "running":
            self.since, self.puff = 0.0, None
        jumps = self.game.jumps
        self.game.press()
        if jumps == 1 and self.game.jumps == 2:
            self.puff = (self.game.run, self.game.up)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()
        elif e.key() in (Qt.Key_Space, Qt.Key_Up, Qt.Key_Return, Qt.Key_Enter):
            if not e.isAutoRepeat():
                self.press()
        else:
            super().keyPressEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.press()

    def changeEvent(self, e):  # another window came in front: wait for them
        if e.type() == QEvent.ActivationChange and not self.isActiveWindow() and self.game.state == "running":
            self.paused = True
            self.update()
        super().changeEvent(e)

    # ------------------------------------------------------------ drawing
    def sprite(self):
        g = self.game
        if g.state == "ready":
            return "idle", card_frame("idle", self.since)
        if g.state == "over":  # it sits down and looks at you
            return "sit", card_frame("sit", self.since)
        if g.up:
            return "jump", 2 if g.vy > 60 else 3 if g.up > 16 or g.vy > 0 else 4
        return "walk" if g.stroll else "run", int(self.legs) % 6

    def message(self):
        """(what the big tag says, the line under it), or None while on the move."""
        g = self.game
        if self.paused:
            return "Paused", "Click to go on"
        if g.state == "ready":
            return "Stroll or run?", ("A quiet walk. No score, no hurry." if g.stroll
                                      else "Space or click to jump, twice to go higher.")
        if g.state == "over":
            more = "Space or click to go again" if self.focus.can_play() else "The break is over. No hurry."
            if self.record:
                return f"New best: {g.score}!", more
            return KIND[g.score % len(KIND)], f"{g.score}, best {self.focus.best}.  {more}"
        if g.stroll and self.since < HINT:
            return "Take your time", "Space or click to hop. Esc to stop."
        return None

    def paintEvent(self, _):
        g = self.game
        scene = grid_image(WIDTH, HEIGHT)
        qp = QPainter(scene)
        for strip, wide, y, speed in ((self.wall, FAR_W, 0, FAR), (self.floor, NEAR_W, FLOOR, 1)):
            x = -int(g.run * speed % wide)
            while x < WIDTH:
                qp.drawImage(x, y, strip)
                x += wide
        shade = QColor(61, 38, 32, 60)
        small = 1 - g.up / 90
        qp.fillPath(oval(PET_X, FEET, 19 * small, 3 * small), shade)
        for t in g.things:
            im = self.things[t.kind]
            x = round(t.x + t.width / 2 - im.width() / 2)
            if t.kind in HANGS:
                qp.drawImage(x, 0, im)
                continue
            if t.kind != "puddle":
                qp.fillPath(oval(x + im.width() / 2, FEET, im.width() * 0.55, 2.5), shade)
            qp.drawImage(x, FEET - im.height() + (3 if t.kind == "puddle" else 1), im)
        if self.puff and g.run - self.puff[0] < 70:  # what the second jump pushed off from
            gone = g.run - self.puff[0]
            for k in (-2, -1, 0, 1, 2):
                qp.fillRect(round(PET_X - gone + k * (4 + gone / 12)), round(FEET - self.puff[1] + abs(k) - gone / 20), 3, 2,
                            QColor(255, 241, 216, round(230 * (1 - gone / 70))))
        if g.state == "running" and not g.up and not g.stroll:  # dust behind its feet
            for k in range(3):
                age = (self.legs / 6 + k / 3) % 1
                qp.fillRect(round(PET_X - 16 - 14 * age), round(FEET - 1 - 4 * age), 2, 2,
                            QColor(255, 241, 216, round(170 * (1 - age))))
        qp.end()

        qp = QPainter(self)
        blow_up(qp, scene)
        pm = self.look(self.pet, *self.sprite(), PET_H)
        w, h = pm.width() / pm.devicePixelRatio(), pm.height() / pm.devicePixelRatio()
        qp.setRenderHint(QPainter.SmoothPixmapTransform)
        qp.drawPixmap(QRectF(PET_X * PX - w / 2, (FEET + 1 - g.up) * PX - h, w, h), pm, QRectF(pm.rect()))
        qp.setRenderHint(QPainter.SmoothPixmapTransform, False)
        self.paint_words(qp)
        qp.end()

    def paint_words(self, qp):
        over = grid_image(WIDTH, HEIGHT)
        art = QPainter(over)
        says = self.message()
        if says:
            wide, y = (144, 14) if self.game.state == "ready" else (160, 34)  # over Stroll and Run
            place = (WIDTH // 2 - wide // 2, y, wide, 32)
            tag(art, *place)
            if self.game.state == "over" and self.record:
                for k, x in enumerate((place[0] - 12, place[0] + wide + 5)):
                    outlined(art, HEART, x, round(46 + 2 * math.sin(self.since * 5 + k * 2)), PINK, PINK_LIGHT)
        if self.game.state == "running" and not self.game.stroll:
            tag(art, WIDTH - 46, 6, 40, 14)
        art.end()
        blow_up(qp, over)
        if says:
            x, y, w, _ = place
            words(qp, x, y + 3, w, 15, says[0], 18)
            words(qp, x, y + 17, w, 11, says[1], 13, WOOD_DARK)
        if self.game.state == "running" and not self.game.stroll:
            words(qp, WIDTH - 46, 6, 40, 14, str(self.game.score), 16)
