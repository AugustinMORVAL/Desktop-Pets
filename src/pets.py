"""Desktop Pets: little animals that live on your screen.

Each pet walks, runs, jumps, sits, plays, stretches, naps on the taskbar and chases
your mouse. Click it, pet it (hover), or pick it up and drop it.
Click the menu-bar (tray) icon for the pet shop: let pets or whole families out, add, rename or remove pets.
Your pets live in your app-data folder (Settings > Pets folder), seeded once from assets/pets/.
To add a pet by hand, put a 6x8 sprite sheet at <pets folder>/<species>/<name>/sheet.webp (see extract_frames.py).

Run:  pythonw src/pets.py      (Windows, no console)
      python  src/pets.py      (any OS)
"""
import math
import os
import random
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import (QDateTime, QElapsedTimer, QEvent, QFile, QObject, QPoint, QPointF, QRect, QRectF, QSettings,
                            QSize, QStandardPaths, Qt, QTimer, QUrl)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtGui import (QColor, QCursor, QDesktopServices, QFont, QFontMetrics, QGuiApplication, QIcon,
                           QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap, QRadialGradient, QRegion, QTransform)
from PySide6.QtWidgets import (QAbstractButton, QApplication, QButtonGroup, QComboBox, QFileDialog, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMenu, QScrollArea, QSystemTrayIcon, QToolButton, QVBoxLayout, QWidget)

import autostart
import catalogue
import pet_file
import updater
from ball import BallWindow
from bubble import Bubble
from catalogue import BadSheet, Catalogue, CatalogueError, clean_name, say, title_of
from exercises import EXERCISES, Exercises
from fetch import Fetch, mouth
from focus import FIVE, Focus
from focus_timer import Cushion
from game_window import GameWindow
from hub import PET_IMAGES, Hub, chosen_species, remove_pet, rename_pet, ring_focus, unpack_any, why_not
from last_word import LastWord
from list_pet import GOT_IT, ListPet
from market import Market, MarketError, origin
from note_window import Board
from notes import FULL, FULL_LIST, HIDDEN, Notes, beside
from pet_life import QUICK, SLOW, Command, Configure, PetLife, PointerDown, PointerMove, PointerUp, Rect, World
from remind_box import RemindBox
from reminders import Reminders, Teller, moment_words
from rough_day import HEAVY, IDEA, RoughDay
from shop import Shop
from thought_box import RememberBox, ThoughtBox
from thoughts import Thoughts, n_thoughts
from todo import Todo
from treasures import Treasures

BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))  # repo root, or bundled files (read-only when frozen)
ASSETS = BASE / "assets"
APP_ICON = ASSETS / "icon.ico"  # drawn by make_icon.py; also the .exe's icon
IS_WIN = sys.platform.startswith("win")

SIZES = {"Tiny": 0.35, "Small": 0.45, "Medium": 0.6, "Large": 0.8}


def qt_rect(g):
    # Qt's right() and bottom() are the last pixel inside: one past it, so neighbouring screens touch
    return Rect(g.left(), g.top(), g.right() + 1, g.bottom() + 1)


def screen_hidden():
    """True when nobody can see the pets: the screen is locked, or (macOS) the display is asleep.
    Any doubt means False, so pets never freeze in front of someone."""
    try:
        import ctypes
        if IS_WIN:
            user32 = ctypes.windll.user32
            user32.OpenInputDesktop.restype = ctypes.c_void_p
            user32.CloseDesktop.argtypes = [ctypes.c_void_p]
            desktop = user32.OpenInputDesktop(0, False, 0x0100)  # DESKTOP_SWITCHDESKTOP: refused while locked
            if desktop:
                user32.CloseDesktop(desktop)
            return not desktop
        if sys.platform != "darwin":
            return False
        frameworks = "/System/Library/Frameworks/{0}.framework/{0}"
        cg = ctypes.CDLL(frameworks.format("CoreGraphics"))
        cf = ctypes.CDLL(frameworks.format("CoreFoundation"))
        if cg.CGDisplayIsAsleep(cg.CGMainDisplayID()):
            return True
        cg.CGSessionCopyCurrentDictionary.restype = ctypes.c_void_p
        cf.CFStringCreateWithCString.restype = ctypes.c_void_p
        cf.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
        cf.CFDictionaryGetValue.restype = ctypes.c_void_p
        cf.CFDictionaryGetValue.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        cf.CFBooleanGetValue.argtypes = cf.CFRelease.argtypes = [ctypes.c_void_p]
        session = cg.CGSessionCopyCurrentDictionary()
        if not session:
            return False
        key = cf.CFStringCreateWithCString(None, b"CGSSessionScreenIsLocked", 0x08000100)  # UTF-8
        value = cf.CFDictionaryGetValue(session, key)  # only there while locked
        locked = bool(value and cf.CFBooleanGetValue(value))
        cf.CFRelease(key)
        cf.CFRelease(session)
        return locked
    except Exception:
        return False


def follow_time_zone():
    """The user may be in another time zone since the last look; Python only looks when it starts."""
    try:
        if IS_WIN:
            import ctypes
            ctypes.cdll.ucrtbase._tzset()
        else:
            time.tzset()
    except (OSError, AttributeError):
        pass


def put_on_top(w):
    """Windows sometimes drops a topmost tool window behind the taskbar; re-assert it."""
    if not IS_WIN:
        return
    try:
        import ctypes
        ctypes.windll.user32.SetWindowPos(int(w.winId()), -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
    except Exception:
        pass


class Ticker:
    """One clock for every pet window. One World snapshot per tick, as often as the busiest pet needs.
    Pets repaint only when their Frame changes. While nobody can see them, they pause."""

    LOOK_S, HIDDEN_MS = 1.0, 1000  # how often to ask whether the screen is locked, seen or not

    def __init__(self):
        self.pets = []
        self.timer = QTimer()
        self.timer.timeout.connect(self.tick)
        self.clock = QElapsedTimer()
        self.screens = None  # cached; dropped when screens come, go or change
        self.hidden, self.since_look = False, 0.0
        app = QGuiApplication.instance()
        app.screenAdded.connect(self.watch)
        app.screenRemoved.connect(self.forget_screens)
        app.primaryScreenChanged.connect(self.forget_screens)
        for screen in app.screens():
            self.watch(screen, forget=False)

    def watch(self, screen, forget=True):
        screen.availableGeometryChanged.connect(self.forget_screens)
        if forget:
            self.forget_screens()

    def forget_screens(self, *_):
        self.screens = None

    def world(self):
        if self.screens is None:
            self.screens = (tuple(qt_rect(s.availableGeometry()) for s in QGuiApplication.screens()),
                            qt_rect(QGuiApplication.primaryScreen().availableGeometry()))
        c = QCursor.pos()
        return World((c.x(), c.y()), *self.screens)

    def add(self, pet):
        self.pets.append(pet)
        if not self.timer.isActive():
            self.clock.start()
            self.timer.start(QUICK)

    def remove(self, pet):
        self.pets.remove(pet)
        if not self.pets:
            self.timer.stop()

    def tick(self):
        dt = self.clock.restart() / 1000.0
        self.since_look += dt
        if self.hidden or self.since_look >= self.LOOK_S:
            self.hidden, self.since_look = screen_hidden(), 0.0
        if self.hidden:
            self.timer.setInterval(self.HIDDEN_MS)
            return
        w = self.world()
        self.timer.setInterval(min([p.tick(dt, w) for p in list(self.pets)], default=SLOW))


TICKER = None


def ticker():
    global TICKER
    if TICKER is None:
        TICKER = Ticker()
    return TICKER


class Pet(QWidget):
    """A pet's window on screen: draws what its PetLife decides. Interface used by the shop: Pet(name, size,
    chase, pace, frame) where frame(anim, i) gives a frame's path, set_size, set_chase, set_pace, perform(action)
    with a pet_life.Command, exercise(kind, ended), redraw(frame), place, dispose. The stage's `bubble` says what to do
    during an exercise; on_menu(global point) is called for a right-click.
    Preferences are saved by the shop, never here."""
    bubble = ended = None
    on_menu = staticmethod(lambda point: None)

    def __init__(self, name, size, chase, pace, frame):
        super().__init__(None)
        flags = (Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                 | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setFocusPolicy(Qt.NoFocus)
        self.setWindowTitle(f"Desktop Pet - {name}")

        self.load(frame)
        self.cache_key = None  # (size, pixel density) the cached sprites were scaled for
        self.pfont = QFont("Segoe UI Symbol" if IS_WIN else "Helvetica", -1, QFont.Bold)  # particle glyphs
        idle = self.raw[("idle", 0)]
        w = ticker().world()
        self.life = PetLife((idle.width(), idle.height()), w, size=size, chase=chase, pace=pace,
                            rng=random.Random())
        self.frame = None
        self.apply(self.life.advance(0.0, w))
        self.topmost_t = 0.0
        ticker().add(self)

    def load(self, frame):
        self.raw = {(a, i): QPixmap(str(frame(a, i)))  # frame(anim, i) -> path, from the catalogue
                    for a in catalogue.ANIMS for i in range(catalogue.FRAMES)}
        self.cache = {}
        self.mouths = {}  # frame -> where its mouth is, as a part of its size; found when it carries something
        stand = self.raw[("idle", 0)]  # how far down a frame its head is, for the bubble: 0 top, 1 feet
        self.head_at = QRegion(stand.mask()).boundingRect().top() / max(1, stand.height())

    # ------------------------------------------------------------ the shop's interface
    def redraw(self, frame):
        """Its frames changed: draw the new ones from now on, wherever it is and whatever it is doing."""
        self.load(frame)
        idle = self.raw[("idle", 0)]
        self.life.set_frame_size((idle.width(), idle.height()))  # moved cuts change the canvas
        self.cache_key = None
        self.apply(self.life.advance(0.0, ticker().world()))
        self.update()

    def set_size(self, scale):
        self.apply(self.life.handle(Configure(size=scale), ticker().world()))

    def set_chase(self, on):
        self.life.handle(Configure(chase=on), ticker().world())

    def set_pace(self, pace):
        self.life.handle(Configure(pace=pace), ticker().world())

    def perform(self, action, to=None):
        """A pet_life.Command: one of the shop's interactions, an exercise, "sit", "fetch"…"""
        self.apply(self.life.handle(Command(action, to), ticker().world()))

    def exercise(self, kind, ended):
        """ended(whole) is called once it is over, whatever ended it."""
        self.perform(kind)
        self.ended = ended

    def head(self):
        """(x, y) of the top of its head on the screen, and the y of its feet: where a bubble goes."""
        x, y, w, h = self.frame.window
        top = y + self.life.margin
        return x + w // 2, round(top + self.head_at * self.life.sh), y + h

    def mouth(self):
        """(x, y) on the screen of the mouth in the frame it shows, whatever its sheet and the way it faces."""
        key, (x, y, w, _) = self.frame.sprite, self.frame.window
        if key not in self.mouths:
            pm = self.raw[key]
            spans = [r.getRect() for r in QRegion(pm.mask())] or [(0, 0, pm.width(), pm.height())]
            mx, my = mouth(spans)
            self.mouths[key] = mx / pm.width(), my / pm.height()
        mx, my = self.mouths[key]
        return x + w * (mx if self.frame.facing > 0 else 1 - mx), y + self.life.margin + my * self.life.sh

    def place(self):
        self.move(*self.frame.window[:2])

    def dispose(self):
        ticker().remove(self)
        self.close()
        self.deleteLater()

    # ------------------------------------------------------------ loop
    def tick(self, dt, world):
        """Called by the ticker; returns how soon this pet needs the next tick, in ms."""
        if not self.isVisible():
            return SLOW
        self.apply(self.life.advance(dt, world))
        self.keep_on_top(dt)
        return self.life.tick_ms()

    def apply(self, frame):
        old, self.frame = self.frame, frame
        if self.ended and not self.life.exercising():
            ended, self.ended = self.ended, None
            ended(self.life.whole)
        if frame == old:
            return
        x, y, w, h = frame.window
        if old is None or old.window[2:] != (w, h):
            self.setFixedSize(w, h)
        if old is None or old.window[:2] != (x, y):
            self.move(x, y)
        if old is None or (old.sprite, old.facing, old.particles, old.swell, old.window[2:]) != \
                (frame.sprite, frame.facing, frame.particles, frame.swell, (w, h)):
            self.update()
        if frame.says and frame.says != old.says:
            self.bubble.say(self, frame.says, lasts=12)  # as long as the longest step of an exercise
        elif self.bubble and self.bubble.over is self and old.window != frame.window:
            self.bubble.follow()

    def hideEvent(self, e):  # home, or on the cushion
        if self.bubble:
            self.bubble.leave(self)
        super().hideEvent(e)

    def keep_on_top(self, dt):
        self.topmost_t += dt
        if self.topmost_t >= 2.0:
            self.topmost_t = 0
            put_on_top(self)

    # ------------------------------------------------------------ painting
    def pixmap(self, key, facing):
        sw, sh = self.life.sw, self.life.sh
        ck = (sw, sh, self.devicePixelRatioF() or 1.0)
        if ck != self.cache_key:  # resized, or moved to a screen of another density: re-scale from the sources
            self.cache.clear()
            self.cache_key = ck
        dpr = ck[2]
        pm = self.cache.get((key, facing))
        if pm is None:
            pm = self.raw[key].scaled(round(sw * dpr), round(sh * dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            if facing < 0:
                pm = pm.transformed(QTransform().scale(-1, 1))
            pm.setDevicePixelRatio(dpr)
            self.cache[(key, facing)] = pm
        return pm

    def paintEvent(self, _):
        f = self.frame
        qp = QPainter(self)
        qp.setRenderHint(QPainter.SmoothPixmapTransform)
        pm = self.pixmap(f.sprite, f.facing)
        if f.swell == 1.0:
            qp.drawPixmap(0, self.life.margin, pm)
        else:  # breathing: its size changes around its feet
            w, h = pm.width() / pm.devicePixelRatio(), pm.height() / pm.devicePixelRatio()
            k = f.swell
            qp.drawPixmap(QRectF(w * (1 - k) / 2, self.life.margin + h * (1 - k), w * k, h * k), pm, QRectF(pm.rect()))
        if f.particles:
            qp.setRenderHint(QPainter.Antialiasing)
            for p in f.particles:
                col = QColor(*p.rgb)
                col.setAlphaF(p.alpha)
                self.pfont.setPixelSize(p.px)
                qp.setFont(self.pfont)
                qp.setPen(col)
                qp.drawText(QRectF(p.x - 20, p.y - 20, 40, 40), Qt.AlignCenter, p.text)
        qp.end()

    # ------------------------------------------------------------ mouse
    def mouse(self, event):
        self.apply(self.life.handle(event, ticker().world()))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            g = e.globalPosition().toPoint()
            self.mouse(PointerDown(g.x(), g.y()))

    def mouseMoveEvent(self, e):
        g = e.globalPosition().toPoint()
        self.mouse(PointerMove(g.x(), g.y()))

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            g = e.globalPosition().toPoint()
            self.mouse(PointerUp(g.x(), g.y()))

    def contextMenuEvent(self, e):
        self.on_menu(e.globalPos())


# ---------------------------------------------------------------- tray
PANEL_CSS = """
* { font-family: "Arial Rounded MT Bold", "Chalkboard SE"; }
QLabel#sign {
    color: #fff4de; font-size: 14px; padding: 3px 14px;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #b9794a, stop:1 #93582f);
    border: 2px solid #6e3f1f; border-radius: 8px;
}
QLabel#section { color: #b5835a; font-size: 10px; letter-spacing: 1.5px; }
QToolButton#link { color: #b08058; background: transparent; border: none; font-size: 11px; padding: 0 2px; }
QToolButton#link:hover { color: #6b4226; text-decoration: underline; }
QLabel#dot { color: #d0a880; font-size: 11px; }
QToolButton#small {
    color: #6b4226; background: #fffaf0; border: 2px solid #ecd6b3;
    padding: 2px 9px; font-size: 11px; border-radius: 10px;
}
QScrollArea, QWidget#shelves { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 2px 2px 2px 0; }
QScrollBar::handle:vertical { background: #d9b48a; border-radius: 3px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: #b9794a; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
"""
# (emoji, label, Pet.perform action or "chase" toggle)
INTERACTIONS = (("🔔", "Call", "call"), ("🍪", "Treat", "treat"), ("🧶", "Play", "play"),
                ("🛏️", "Nap", "nap"), ("🐭", "Chase", "chase"))
SIZE_PAWS = ("🐾", "🐾🐾", "🐾🐾🐾", "🐾🐾🐾🐾")
PER_ROW = 5
PET_PX = 50   # pet sprite height on the shelf
CARD_W, PET_H, CARD_H = 74, 56, 88  # PET_H: where the shelf runs; the price tag hangs below it
TAG_W, TAG_H = 62, 18
SHELF = 7
AWNING = 24
PANEL_W = 414
SHELVES_H = 350  # the most the shelves take, whatever the number of pets: a cut-off row says there is more
PAPER = QColor(255, 244, 222)  # the pop-up's background
WOOD, WOOD_DARK = QColor(196, 138, 88), QColor(140, 92, 52)
INK, INK_SOFT = QColor(90, 52, 25), QColor(160, 120, 85)
TAG_ON, TAG_OFF, TAG_EDGE = QColor(255, 214, 110), QColor(255, 250, 238), QColor(200, 150, 90)


def tag_font(px=11):
    f = QFont("Arial Rounded MT Bold")
    f.setPixelSize(px)
    return f


def emoji_pixmap(text, size, px):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    qp = QPainter(pm)
    f = QFont()
    f.setPixelSize(px)
    qp.setFont(f)
    qp.drawText(pm.rect(), Qt.AlignCenter, text)
    qp.end()
    return pm


def draw_tag(qp, rect, text, on, px=11, hover=False):
    """A paper price tag; the string ties to an eyelet on its top edge."""
    qp.setPen(QPen(TAG_EDGE.darker(115) if hover else TAG_EDGE, 1.2))
    qp.setBrush(TAG_ON if on else QColor(255, 244, 220) if hover else TAG_OFF)
    qp.drawRoundedRect(rect, 4, 4)
    qp.setPen(QPen(TAG_EDGE, 1))
    qp.setBrush(QColor(255, 244, 222))
    qp.drawEllipse(QPointF(rect.center().x(), rect.top()), 2.2, 2.2)
    qp.setFont(tag_font(px))
    qp.setPen(INK if on else INK_SOFT)
    shown = qp.fontMetrics().elidedText(text, Qt.ElideRight, round(rect.width()) - 8)
    qp.drawText(rect.adjusted(0, 1, 0, 0), Qt.AlignCenter, shown)


def draw_glow(qp, rect, strength):
    if strength:
        glow = QRadialGradient(rect.center(), rect.width() * 0.55)
        glow.setColorAt(0, QColor(255, 205, 120, strength))
        glow.setColorAt(1, QColor(255, 205, 120, 0))
        qp.setPen(Qt.NoPen)
        qp.setBrush(glow)
        qp.drawEllipse(rect)


class ShopButton(QAbstractButton):
    """Base for painted shop objects: repaint on hover, warm glow when lit."""

    def __init__(self, text, w, h, checkable=False, tip=""):
        super().__init__(checkable=checkable, text=text)
        self.setFixedSize(w, h)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tip)

    def lit(self):
        return 190 if self.isChecked() else 150 if self.isDown() else 90 if self.underMouse() else 0

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)

    def painter(self):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        qp.setRenderHint(QPainter.SmoothPixmapTransform)
        return qp




class PetCard(ShopButton):
    """A pet's spot on the shelf (or, with no pet, the empty new-pet box), price tag below."""

    def __init__(self, pet=None):
        super().__init__(title_of(pet) if pet else "New pet", CARD_W, CARD_H,
                         tip="Click: let out / bring home · Right-click: rename or remove" if pet
                         else "Add a pet from a sprite sheet (6 columns x 8 rows)")
        self.pet = pet
        self.out = False
        self.frame = QPixmap()

    def lit(self):
        return 190 if self.out else 150 if self.isDown() else 90 if self.underMouse() else 0

    def tag_rect(self):
        return QRectF((self.width() - TAG_W) / 2, PET_H + SHELF + 6, TAG_W, TAG_H)

    def paint_tag(self, qp):
        w, tag = self.width(), self.tag_rect()
        qp.setPen(QPen(QColor(150, 110, 70), 1))
        qp.drawLine(QPointF(w / 2, PET_H + SHELF - 1), QPointF(w / 2, tag.top()))
        draw_tag(qp, tag, self.text(), self.out, hover=self.underMouse())

    def paintEvent(self, _):
        qp = self.painter()
        w = self.width()
        draw_glow(qp, QRectF(0, 0, w, PET_H + 4), self.lit())
        if self.pet is None:  # an open "new arrival" box waiting for a pet
            draw_box(qp, w / 2, PET_H - 24, self.underMouse() or self.isDown())
        elif not self.frame.isNull():
            pm = self.frame
            dpr = pm.devicePixelRatio()
            pw, ph = pm.width() / dpr, pm.height() / dpr
            qp.drawPixmap(QRectF((w - pw) / 2, PET_H - ph + 2, pw, ph), pm, QRectF(pm.rect()))
        self.paint_tag(qp)


class FamilyCard(PetCard):
    """A family's spot on the shelf: its pets huddled together. With no family, a "new family" sign."""

    def __init__(self, family=None):
        super().__init__(family)
        self.setText(family or "+ Family")
        self.setToolTip("Click: let this family out (the others go home), or bring it home · "
                        "Right-click: pick its pets in the window" if family
                        else "Build a family from any pets, in the window")
        self.frames = []  # its pets' current frames, small

    def paintEvent(self, _):
        qp = self.painter()
        w = self.width()
        draw_glow(qp, QRectF(0, 0, w, PET_H + 4), self.lit())
        if self.pet is None or not self.frames:
            qp.setOpacity(1.0 if self.pet is None or self.underMouse() else 0.5)
            pm = emoji_pixmap("🏡" if self.pet is None else "🏠", 40, 30)
            qp.drawPixmap(QRectF((w - 40) / 2, PET_H - 38, 40, 40), pm, QRectF(pm.rect()))
            qp.setOpacity(1.0)
        else:  # up to three pets side by side, a little overlapped
            sizes = [(pm.width() / pm.devicePixelRatio(), pm.height() / pm.devicePixelRatio()) for pm in self.frames]
            total = sum(pw for pw, _ in sizes)
            step = 0 if len(sizes) == 1 else min(1.0, (w - 4 - sizes[-1][0]) / max(1.0, total - sizes[-1][0]))
            x = (w - (total - sizes[-1][0]) * step - sizes[-1][0]) / 2
            for pm, (pw, ph) in zip(self.frames, sizes):
                qp.drawPixmap(QRectF(x, PET_H - ph + 2, pw, ph), pm, QRectF(pm.rect()))
                x += pw * step
        self.paint_tag(qp)


def draw_box(qp, cx, top, hot):
    """The open cardboard box of a new arrival, with a round "+" badge."""
    body = QRectF(cx - 19, top, 38, 26)
    qp.setPen(QPen(QColor(168, 116, 63), 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    qp.setBrush(QColor(196, 146, 92))  # inside of the box
    qp.drawPolygon([QPointF(body.left(), top), QPointF(cx - 14, top - 7),
                    QPointF(cx + 14, top - 7), QPointF(body.right(), top)])
    qp.setBrush(QColor(226, 184, 128))  # flaps folded open
    qp.drawPolygon([QPointF(body.left(), top), QPointF(body.left() - 8, top - 9),
                    QPointF(cx - 6, top - 12), QPointF(cx - 3, top)])
    qp.drawPolygon([QPointF(body.right(), top), QPointF(body.right() + 8, top - 9),
                    QPointF(cx + 6, top - 12), QPointF(cx + 3, top)])
    qp.setBrush(QColor(217, 168, 108))
    qp.drawRoundedRect(body, 2, 2)
    qp.setPen(Qt.NoPen)
    qp.setBrush(QColor(240, 214, 170, 200))  # tape
    qp.drawRect(QRectF(cx - 4, top + 1, 8, 25))
    badge = QPointF(cx + 15, top + 16)  # round "+" badge
    qp.setBrush(QColor(224, 116, 72) if hot else QColor(232, 136, 84))
    qp.setPen(QPen(QColor(255, 250, 240), 2))
    qp.drawEllipse(badge, 9, 9)
    qp.setPen(QPen(QColor(255, 250, 240), 2.4, Qt.SolidLine, Qt.RoundCap))
    qp.drawLine(QPointF(badge.x() - 4.5, badge.y()), QPointF(badge.x() + 4.5, badge.y()))
    qp.drawLine(QPointF(badge.x(), badge.y() - 4.5), QPointF(badge.x(), badge.y() + 4.5))


class PegItem(ShopButton):
    """A toy on the pegboard, with its tag."""

    def __init__(self, emoji, label, checkable=False, tip=""):
        super().__init__(label, CARD_W, 72, checkable, tip)
        self.emoji = emoji

    def paintEvent(self, _):
        qp = self.painter()
        qp.setOpacity(1.0 if self.isEnabled() else 0.4)
        w = self.width()
        draw_glow(qp, QRectF(4, 2, w - 8, 46), self.lit())
        f = QFont()
        f.setPixelSize(30)
        qp.setFont(f)
        qp.setPen(INK)
        qp.drawText(QRectF(0, 6, w, 38), Qt.AlignCenter, self.emoji)
        draw_tag(qp, QRectF((w - TAG_W) / 2, 50, TAG_W, TAG_H), self.text(), self.isChecked(),
                 hover=self.underMouse())


class SizePaws(ShopButton):
    """Paw prints on the display card, size name underneath. Bright when chosen."""

    def __init__(self, paws, label):
        f = QFont()
        f.setPixelSize(16)
        w = max(QFontMetrics(f).horizontalAdvance(paws), QFontMetrics(tag_font(11)).horizontalAdvance(label))
        super().__init__(label, w + 22, 48, checkable=True, tip=f"{label} pets")  # as wide as its paws
        self.paws = paws

    def paintEvent(self, _):
        qp = self.painter()
        w = self.width()
        on = self.isChecked() or self.isDown()
        draw_glow(qp, QRectF(4, -6, w - 8, 44), 170 if self.isChecked() else self.lit() // 2)
        f = QFont()
        f.setPixelSize(16)
        qp.setFont(f)
        qp.setPen(INK)
        qp.setOpacity(1.0 if on else 0.6 if self.underMouse() else 0.3)
        qp.drawText(QRectF(0, 2, w, 26), Qt.AlignCenter, self.paws)
        qp.setOpacity(1.0)
        qp.setFont(tag_font(11))
        qp.setPen(INK if on else INK_SOFT)
        qp.drawText(QRectF(0, 29, w, 16), Qt.AlignCenter, self.text())


CARD_CSS = PANEL_CSS + """
QLabel#cardTitle { color: #6b4226; font-size: 15px; }
QLabel#cardSub { color: #b5835a; font-size: 11px; }
QLabel#cardText { color: #7a5030; font-size: 12px; }
QLabel#cardError { color: #c0503c; font-size: 11px; }
QLabel#field { color: #b5835a; font-size: 10px; letter-spacing: 1px; }
QLineEdit, QComboBox {
    color: #5a3519; background: #fffaf0; border: 2px solid #ecd6b3; border-radius: 9px;
    padding: 4px 8px; font-size: 12px; selection-background-color: #ffdca6; selection-color: #5a3519;
}
QLineEdit:focus, QComboBox:focus { border-color: #e0b67c; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox::down-arrow { image: url("CHEVRON"); width: 10px; height: 6px; }
QComboBox QAbstractItemView {
    background: #fffaf0; color: #5a3519; border: 1px solid #e0b67c; outline: none;
    selection-background-color: #ffdca6; selection-color: #5a3519;
}
QToolButton#cardBtn {
    color: #6b4226; background: #ffdca6; border: 2px solid #d9924a; border-radius: 9px;
    padding: 4px 12px; font-size: 12px;
}
QToolButton#cardBtn:hover { background: #ffd08a; }
QToolButton#danger { color: #b0483a; background: transparent; border: none; font-size: 11px; padding: 3px 2px; }
QToolButton#danger:hover { text-decoration: underline; }
QToolButton#danger[armed="true"] {
    color: white; background: #d0604c; border-radius: 9px; padding: 4px 10px; text-decoration: none;
}
"""


CARD_CSS = CARD_CSS.replace("CHEVRON", (ASSETS / "chevron.svg").as_posix())


def objc_send(target, selector, *args, argtypes=(), restype=None):
    """[target selector args] through libobjc (macOS only); target is an object's address, or a class's name."""
    import ctypes
    import ctypes.util
    objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
    objc.objc_getClass.restype = objc.sel_registerName.restype = ctypes.c_void_p
    objc.objc_getClass.argtypes = objc.sel_registerName.argtypes = [ctypes.c_char_p]
    send = objc.objc_msgSend
    send.restype = restype
    send.argtypes = [ctypes.c_void_p, ctypes.c_void_p, *argtypes]
    return send(objc.objc_getClass(target) if isinstance(target, bytes) else target,
                objc.sel_registerName(selector), *args)


def nsapp_send(selector, arg, argtype, restype=None):
    """[NSApp selector arg]; argtype/restype are the ctypes of the arg and result."""
    import ctypes
    nsapp = objc_send(b"NSApplication", b"sharedApplication", restype=ctypes.c_void_p)
    return objc_send(nsapp, selector, arg, argtypes=[argtype], restype=restype)


def on_every_desktop(widget, on):
    """macOS: show a window on every desktop (Space) and over full-screen apps, or only on the desktop it is on.
    Windows needs nothing: it shows tool windows, which pets are, on all its virtual desktops."""
    if QGuiApplication.platformName() != "cocoa":
        return
    import ctypes
    window = objc_send(int(widget.winId()), b"window", restype=ctypes.c_void_p)
    # NSWindowCollectionBehavior: CanJoinAllSpaces 1, MoveToActiveSpace 2 (Qt's choice), FullScreenAuxiliary 256
    objc_send(window, b"setCollectionBehavior:", 256 | (1 if on else 2), argtypes=[ctypes.c_ulong])


def activate_app():
    """A click on the menu-bar icon doesn't make the app active on macOS, so typing and Esc would go to
    whatever app was in front. Make it active (NSApp activateIgnoringOtherApps:YES)."""
    if sys.platform != "darwin":
        return
    import ctypes
    BORROWED.clear()  # something opened to stay: the keyboard is ours now
    nsapp_send(b"activateIgnoringOtherApps:", True, ctypes.c_bool)


BORROWED = []  # (the process id of the app that was in front, what opened over it) (macOS)


def app_in_front():
    """The process id of the app the user is in, or None if it is this one (macOS)."""
    if QGuiApplication.platformName() != "cocoa":
        return None
    import ctypes
    ptr = ctypes.c_void_p
    front = objc_send(objc_send(b"NSWorkspace", b"sharedWorkspace", restype=ptr), b"frontmostApplication", restype=ptr)
    pid = front and objc_send(front, b"processIdentifier", restype=ctypes.c_int)
    return pid if pid and pid != os.getpid() else None


def borrow_keyboard(menu, pid=None):
    """For the arrow keys and Esc, and so that a click elsewhere closes the menu, the app must be in front. Once the menu
    is closed, the keyboard goes back to the app the user was in, unless what they picked called activate_app(). What
    they picked may borrow it in turn, as the thought box does. pid: the app they were in, if this one is in front."""
    if QGuiApplication.platformName() == "windows":  # it gives the keyboard back by itself
        import ctypes
        front = lambda: ctypes.windll.user32.SetForegroundWindow(ctypes.c_void_p(int(menu.winId())))  # noqa: E731
        QTimer.singleShot(0, menu, lambda: menu.isVisible() and front())
    if QGuiApplication.platformName() != "cocoa":
        return
    import ctypes
    pid = app_in_front() or pid or (BORROWED[0][0] if BORROWED else None)
    activate_app()
    if pid:
        BORROWED.append((pid, menu))

    def give_back():
        if not BORROWED or BORROWED[0][1] is not menu:  # ours now, or what they picked still needs it
            return
        pid, _ = BORROWED.pop()
        if QGuiApplication.applicationState() == Qt.ApplicationActive:  # else they went to another app
            app = objc_send(b"NSRunningApplication", b"runningApplicationWithProcessIdentifier:", pid,
                            argtypes=[ctypes.c_int], restype=ctypes.c_void_p)
            if app:  # not quit meanwhile
                objc_send(app, b"activateWithOptions:", 0, argtypes=[ctypes.c_ulong], restype=ctypes.c_bool)
    # after what they picked has run; once: the thought box opens again
    menu.aboutToHide.connect(lambda: QTimer.singleShot(150, give_back), Qt.SingleShotConnection)


def hide_dock_icon():
    """Menu-bar app: no Dock icon or Cmd-Tab entry on macOS (NSApplicationActivationPolicyAccessory = 1)."""
    if sys.platform != "darwin":
        return
    try:
        import ctypes
        nsapp_send(b"setActivationPolicy:", 1, ctypes.c_long, ctypes.c_bool)
    except Exception:
        pass


class ShopCard(QWidget):
    """A small cream card in the shop style that pops up for a quick task; Esc or a click outside closes it."""

    def __init__(self, parent=None):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setStyleSheet(CARD_CSS)
        self.setMinimumWidth(250)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(16, 14, 16, 14)
        self.lay.setSpacing(8)

    def header(self, picture, title, sub=None):
        row = QHBoxLayout()
        row.setSpacing(10)
        if picture is not None:
            self.pic = QLabel()
            self.pic.setPixmap(picture)
            row.addWidget(self.pic)
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(QLabel(title, objectName="cardTitle"))
        if sub:
            col.addWidget(QLabel(sub, objectName="cardSub", textFormat=Qt.PlainText))  # may name a family
        row.addLayout(col)
        row.addStretch()
        self.lay.addLayout(row)

    def show_at(self, point, centered=False):
        self.adjustSize()
        if centered:
            point = point - QPoint(self.width() // 2, self.height() // 2)
        g = (QGuiApplication.screenAt(point) or QGuiApplication.primaryScreen()).availableGeometry()
        self.move(min(max(g.left() + 8, point.x()), g.right() - self.width() - 8),
                  min(max(g.top() + 8, point.y()), g.bottom() - self.height() - 8))
        activate_app()
        self.show()
        self.raise_()
        self.activateWindow()

    # A click outside must close the card. Qt alone doesn't always: on Windows, a click on the shop
    # under the card drops the card from Qt's popups but leaves it on screen, deaf to Esc and clicks.
    def showEvent(self, e):
        QApplication.instance().installEventFilter(self)
        super().showEvent(e)

    def hideEvent(self, e):
        QApplication.instance().removeEventFilter(self)
        super().hideEvent(e)

    def eventFilter(self, obj, e):
        if (e.type() == QEvent.MouseButtonPress and isinstance(obj, QWidget)
                and not isinstance(obj.window(), ShopCard)  # this card, or one opened on top of it
                and not self.frameGeometry().contains(e.globalPosition().toPoint())):
            self.close()
        return False

    def paintEvent(self, _):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        card = QPainterPath()
        card.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 12, 12)
        qp.fillPath(card, QColor(255, 248, 232, 252))
        qp.setPen(QPen(QColor(205, 160, 110), 2))
        qp.drawPath(card)


def notice(title, text, where, owner):
    """A shop-style message card with an OK button. `owner` keeps it alive while it is shown."""
    c = ShopCard(owner)
    c.header(None, title)
    msg = QLabel(text, objectName="cardText", wordWrap=True)
    c.lay.addWidget(msg)
    ok = QToolButton(objectName="cardBtn", text="OK")
    ok.setCursor(Qt.PointingHandCursor)
    ok.clicked.connect(c.close)
    c.lay.addWidget(ok, alignment=Qt.AlignRight)
    c.show_at(where, centered=True)
    return c


class PetMenu(ShopCard):
    """Pops up when you right-click a pet: rename it or remove it."""

    def __init__(self, panel, pet):
        super().__init__(panel)
        self.panel, self.pet = panel, pet
        name = title_of(pet)
        species, fams = panel.shop.species_of(pet), panel.shop.families_of(pet)
        sub = ([title_of(species)] if species != pet else []) + [f"in {', '.join(fams)}"] * bool(fams)
        self.header(panel.sprites(pet)[0][0], name, "  ·  ".join(sub) or None)

        self.lay.addWidget(QLabel("NAME", objectName="field"))
        row = QHBoxLayout()
        row.setSpacing(6)
        self.edit = QLineEdit(name)
        self.edit.selectAll()
        self.edit.returnPressed.connect(self.rename)
        save = QToolButton(objectName="cardBtn", text="Rename")
        save.setCursor(Qt.PointingHandCursor)
        save.clicked.connect(self.rename)
        row.addWidget(self.edit)
        row.addWidget(save)
        self.lay.addLayout(row)
        self.error = QLabel(objectName="cardError")
        self.error.hide()
        self.lay.addWidget(self.error)

        self.remove = QToolButton(objectName="danger", text="🗑  Remove from shop")
        self.remove.setCursor(Qt.PointingHandCursor)
        self.remove.clicked.connect(self.remove_clicked)
        self.lay.addWidget(self.remove, alignment=Qt.AlignLeft)

    def rename(self):
        err = self.panel.rename_pet(self.pet, self.edit.text())
        if err:
            self.error.setText(err)
            self.error.show()
            self.adjustSize()
        else:
            self.close()

    def remove_clicked(self):
        if not self.remove.property("armed"):  # first click only arms it
            self.remove.setProperty("armed", True)
            self.remove.setText(f"Click again to remove {title_of(self.pet)}")
            self.remove.style().unpolish(self.remove)
            self.remove.style().polish(self.remove)
            self.adjustSize()
            return
        self.close()
        self.panel.remove_pet(self.pet)


class NewPetCard(ShopCard):
    """After choosing a sheet: watch the new pet walk, name it, maybe give it a species."""

    def __init__(self, panel, sheet):
        super().__init__(panel)
        self.panel, self.catalogue = panel, panel.catalogue
        self.draft, self.failure, self.walk = None, None, []
        self.header(emoji_pixmap("📦", 56, 36), "New arrival!", "Unpacking…")
        self.sub = self.findChildren(QLabel, "cardSub")[0]
        self.worker = threading.Thread(target=self.unpack, args=(sheet,), daemon=True)
        self.worker.start()

        self.lay.addWidget(QLabel("NAME", objectName="field"))
        self.edit = QLineEdit(title_of(clean_name(Path(sheet).stem) or "pet"))
        self.edit.selectAll()
        self.edit.returnPressed.connect(self.add)
        self.lay.addWidget(self.edit)
        self.lay.addWidget(QLabel("SPECIES  ·  optional", objectName="field"))
        self.species = QComboBox(editable=True)  # pick one you have, or type a new one
        self.species.setInsertPolicy(QComboBox.NoInsert)
        for sp in panel.shop.species():
            self.species.addItem(title_of(sp.name), sp.name)
        self.species.setCurrentIndex(-1)
        self.species.setEditText("")
        self.species.lineEdit().setPlaceholderText("e.g. Dog, Pokémon…")
        self.species.lineEdit().returnPressed.connect(self.add)
        self.lay.addWidget(self.species)
        self.frames_btn = QToolButton(objectName="link", text="Edit frames ↗", enabled=False)
        self.frames_btn.setToolTip("Mirror, swap or crop its frames, in the Desktop Pets window")
        self.frames_btn.setCursor(Qt.PointingHandCursor)
        self.frames_btn.clicked.connect(self.edit_frames)
        self.lay.addWidget(self.frames_btn, alignment=Qt.AlignLeft)
        self.error = QLabel(objectName="cardError")
        self.error.hide()
        self.lay.addWidget(self.error)

        row = QHBoxLayout()
        cancel = QToolButton(objectName="link", text="Cancel")
        cancel.setCursor(Qt.PointingHandCursor)
        cancel.clicked.connect(self.close)
        self.add_btn = QToolButton(objectName="cardBtn", text="Add to shop", enabled=False)
        self.add_btn.setCursor(Qt.PointingHandCursor)
        self.add_btn.clicked.connect(self.add)
        row.addWidget(cancel)
        row.addStretch()
        row.addWidget(self.add_btn)
        self.lay.addLayout(row)

        self.i = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.timer.start(110)

    def unpack(self, sheet):  # background thread: the catalogue copies the sheet in and cuts its frames
        try:
            self.draft = unpack_any(self.catalogue, self.panel.hub.market, sheet)
        except (BadSheet, MarketError) as e:
            self.failure = e

    def step(self):
        if not self.walk:
            if self.worker.is_alive():
                return
            if self.failure is not None:
                where = self.geometry().center()
                self.close()
                notice("That didn't work", why_not(self.failure) + ("\n\nA sheet needs 6 columns x 8 rows: idle, walk, "
                       "run, sit, sleep, jump, play, stretch." if isinstance(self.failure, BadSheet) else ""),
                       where, self.panel)
                return
            self.walk = [self.panel.sprite(self.draft, "walk", k) for k in range(6)]
            if not self.edit.isModified():
                self.edit.setText(title_of(self.draft.suggested_name))
                self.edit.selectAll()
            if self.draft.species and not self.species.currentText():
                self.species.setEditText(title_of(self.draft.species))
            came = origin(self.draft.folder)
            self.sub.setTextFormat(Qt.PlainText)  # a name typed by someone else
            self.sub.setText(f"By {came['by']}. Give it a name" if came else "Give it a name")
            self.add_btn.setEnabled(True)
            self.frames_btn.setEnabled(True)
        self.i = (self.i + 1) % len(self.walk)
        self.pic.setPixmap(self.walk[self.i])

    def add(self):
        if not self.walk:
            return  # still unpacking
        species = chosen_species(self.panel.shop, self.species.currentText())
        try:
            entry = self.catalogue.adopt(self.draft, self.edit.text(), species)
        except CatalogueError as e:
            self.error.setText(say(e))
            self.error.show()
            self.adjustSize()
            return
        self.draft = None
        self.close()
        self.panel.shop.add(entry.name, entry.species)

    def edit_frames(self):
        """Carry on in the window: this card closes at a click outside, which would drop the new arrival."""
        draft, name, species = self.draft, self.edit.text(), self.species.currentText()
        self.draft = None  # the window's now
        self.close()
        self.panel.to_window("add")
        page = self.panel.hub.page["add"]
        page.take(draft, name, species)
        page.edit_frames()

    def closeEvent(self, e):
        self.timer.stop()
        self.worker.join()
        if self.draft:  # cancelled: drop the new arrival
            self.catalogue.discard(self.draft)
            self.draft = None
        super().closeEvent(e)


def focus_words(focus):
    """What the pop-up's button and the tray menu's entry say."""
    if focus.state == "focus":
        return f"Stop focusing ({focus.minutes_left()} min left)"
    return f"Focus for {focus.minutes} min"


def aside_words(focus):
    """Beside it: a smaller start or, during a focus, something for what comes to mind."""
    return "Hold this thought" if focus.state == "focus" else f"Just {FIVE} minutes"


def aside(panel, pid=None):
    """What that one does; pid as in borrow_keyboard."""
    panel.hold(pid) if panel.focus.state == "focus" else panel.focus.start(time.time(), FIVE)


def thoughts_words(panel):
    """The way back to the thoughts that were kept; None during a focus, or if there are none."""
    n = len(panel.thoughts.kept)
    return f"Your thoughts ({n})" if n and panel.focus.state != "focus" else None


def toggle_focus(focus):
    focus.stop() if focus.state == "focus" else focus.start(time.time())


STOP_WORDS = "Stop the exercise"


def break_choices(panel, pet=None):
    """[(emoji, short name, name, what it does)]: the exercises, with this pet if any, and in the break the game too."""
    focus, exercises = panel.focus, panel.exercises

    def play():
        exercises.stop()
        focus.play()
    out = [(e.emoji, e.short, e.name, lambda kind=kind: exercises.start(kind, pet)) for kind, e in EXERCISES.items()]
    return out + [("🧶", "Play", "Play a game", play)] if focus.offers() else out


def offer_break(panel, words="Time for a break. What would you like?", show=None):
    """The pet on the cushion asks what they would like, once a focus is finished. show: a treasure, as in Bubble.say."""
    focus = panel.focus
    if focus.offers():
        panel.shop.stage.bubble.say(panel.cushion, words, show=show, choices=[
            (f"{emoji} {short}", act) for emoji, short, _, act in break_choices(panel)])


def fill_fetch(menu, fetch, pet=None):
    menu.addAction("Throw the ball" if fetch.ball else "Throw a ball", lambda: fetch.start(pet)).setEnabled(fetch.available())
    if fetch.ball:
        menu.addAction("Put the ball away", fetch.stop)


def fill_rough_day(menu, rough, pet=None):
    """One entry on an ordinary day. The others, and the words for when it is too much, are for whoever picked it."""
    if rough.on:
        menu.addAction(IDEA, rough.idea).setEnabled(bool(rough.shop.on_screen()))
        menu.addAction(HEAVY, rough.heavy)
        menu.addAction("Back to usual", rough.stop)
    else:
        menu.addAction("Rough day", lambda: rough.start(time.time(), pet)).setEnabled(rough.available())


def waiting_words(panel):
    n = len(panel.reminders.waiting())
    return f"{n} reminder{'s' * (n != 1)} waiting" if n else None


def notes_words(notes):
    """What takes every note off the screen, or puts them back; None if there is none."""
    return ("Show notes" if notes.hidden else "Hide notes") if notes.up() else None


MENU_CSS = """
QMenu { background: #fff8e8; border: 2px solid #cda06e; border-radius: 11px; padding: 6px; }
QMenu::item { color: #5a3519; font-family: "Arial Rounded MT Bold", "Chalkboard SE"; font-size: 13px;
              padding: 6px 22px 6px 14px; border-radius: 7px; }
QMenu::item:selected { background: #ffdca6; }
QMenu::item:disabled { color: #b89a7c; }
QMenu::separator { height: 1px; background: #ecd6b3; margin: 5px 10px; }
"""


def dressed(menu):
    """A menu in the look of the pet shop."""
    menu.setWindowFlags(menu.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
    menu.setAttribute(Qt.WA_TranslucentBackground)
    menu.setStyleSheet(MENU_CSS)
    return menu


def fill_break_menu(menu, panel, pet=None):
    for _, _, name, act in break_choices(panel, pet):
        menu.addAction(name, act)


def fill_list(menu, panel, pet=None, pid=None):
    """My list, and what a pet can do with it as things are now; pid as in borrow_keyboard."""
    helper = panel.list_pet
    menu.addAction("Remember this…", lambda: (panel.hide(), panel.remember(pet, pid)))
    if helper.can_pick():
        menu.addAction("Pick one for me", lambda: helper.pick(pet))
    menu.addAction("Open my list", lambda: (activate_app(), panel.hub.show_list()))
    if helper.free():
        menu.addAction("Enough for today", lambda: (activate_app(), panel.hub.show_list(), helper.enough(pet)))
    menu.addSeparator()
    if words := waiting_words(panel):
        menu.addAction(words, panel.show_waiting)
    menu.addAction("Remind me…", lambda: (panel.hide(), panel.remind(pid=pid, pet=pet)))
    menu.addAction("Pin a note…", lambda: (panel.hide(), panel.pin(pid=pid)))


def fill_menu(menu, panel, pet=None):
    """What can be asked at any moment, for a right-click on a pet and for the tray's menu (then pet is None: whoever is
    out). What needs the keyboard, such as a window, calls activate_app() first."""
    shop, focus, exercises = panel.shop, panel.focus, panel.exercises
    menu.addAction(focus_words(focus), lambda: toggle_focus(focus))
    menu.addAction(aside_words(focus), lambda: aside(panel))
    if words := thoughts_words(panel):
        menu.addAction(words, lambda: (activate_app(), panel.hub.show_thoughts()))
    listed = menu.addMenu("My list")
    if pet:
        dressed(listed)
    fill_list(listed, panel, pet)
    if words := notes_words(panel.notes):  # not in a submenu: it may be needed at once, in a call
        menu.addAction(words, lambda: panel.notes.hide(not panel.notes.hidden))
    if exercises.pet:
        menu.addAction(STOP_WORDS, exercises.stop)
    else:
        breaks = menu.addMenu("Take a break")
        if pet:
            dressed(breaks)
        fill_break_menu(breaks, panel, pet)
        breaks.setEnabled(exercises.available())
    games = menu
    if panel.fetch.available():
        games = menu.addMenu("Play")
        if pet:
            dressed(games)
    games.addAction("Play", lambda: shop.stage.perform(pet, "play") if pet else shop.interact("play")) \
        .setEnabled(bool(shop.on_screen()))
    if games is not menu:
        fill_fetch(games, panel.fetch, pet)
    fill_rough_day(menu, panel.rough, pet)


def show_pet_menu(panel, pet, point):
    """The menu of a pet on the screen."""
    menu = panel.on_pet = dressed(QMenu())  # kept alive while it is shown
    fill_menu(menu, panel, pet)
    menu.addSeparator()
    menu.addAction("Open Desktop Pets", lambda: (activate_app(), panel.hub.present()))
    menu.addAction(f"{title_of(pet)} goes home", lambda: panel.shop.set_pets([pet], False))
    borrow_keyboard(menu)
    menu.popup(point)


def show_note_menu(panel, board, note, point):
    """The menu of a note on the screen."""
    notes = panel.notes
    menu = panel.on_pet = dressed(QMenu())
    if not note.folded:
        menu.addAction("Edit", lambda: board.edit(note))
    menu.addAction("Unfold" if note.folded else "Fold", lambda: notes.fold(note))
    menu.addAction("Take down", lambda: notes.take_down(note))
    menu.addSeparator()
    menu.addAction("Hide all notes", lambda: notes.hide(True))
    menu.addAction("See them all", panel.show_waiting)
    borrow_keyboard(menu)
    menu.popup(point)


class Shelves(QWidget):
    """The shelves of the pop-up: a grid of cards, a wooden board drawn under each row."""

    def __init__(self):
        super().__init__(objectName="shelves")
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(14, 0, 6, 4)  # the scroll bar goes in the right margin
        self.grid.setHorizontalSpacing(4)
        self.grid.setVerticalSpacing(2)
        self.grid.setAlignment(Qt.AlignLeft | Qt.AlignTop)

    def paintEvent(self, _):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        qp.setPen(Qt.NoPen)
        left, right = 10, PANEL_W - 10
        cards = [self.grid.itemAt(i).widget() for i in range(self.grid.count())]
        for y in sorted({c.geometry().top() + PET_H for c in cards if isinstance(c, PetCard)}):
            qp.setBrush(WOOD_DARK)
            qp.drawRoundedRect(QRectF(left, y, right - left, SHELF), 2, 2)
            qp.setBrush(WOOD)
            qp.drawRoundedRect(QRectF(left, y, right - left, SHELF - 2), 2, 2)
            for bx in (left + 10, right - 16):  # brackets
                qp.setBrush(WOOD_DARK)
                qp.drawPolygon([QPointF(bx, y + SHELF), QPointF(bx + 6, y + SHELF), QPointF(bx, y + SHELF + 7)])


class ShelfScroll(QScrollArea):
    """Shows some of the shelves; those above and below fade out at its edges."""
    FADE = 16

    def __init__(self, shelves):
        super().__init__(widgetResizable=True)
        self.setWidget(shelves)
        self.setFixedWidth(PANEL_W)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.viewport().setAutoFillBackground(False)
        self.edges = QWidget(self)
        self.edges.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.edges.paintEvent = self.paint_edges
        bar = self.verticalScrollBar()
        bar.valueChanged.connect(self.edges.update)
        bar.rangeChanged.connect(self.edges.update)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.edges.setGeometry(4, 0, PANEL_W - 14, self.height())
        self.edges.raise_()

    def paint_edges(self, _):
        qp, bar = QPainter(self.edges), self.verticalScrollBar()
        clear = QColor(PAPER)
        clear.setAlpha(0)
        w, h = self.edges.width(), self.edges.height()
        for more, edge, inside in ((bar.value() > 0, 0, self.FADE), (bar.value() < bar.maximum(), h, h - self.FADE)):
            if more:
                g = QLinearGradient(0, edge, 0, inside)
                g.setColorAt(0, PAPER)
                g.setColorAt(1, clear)
                qp.fillRect(0, min(edge, inside), w, self.FADE, g)
        qp.end()


class PetsPanel(QWidget):
    """Pet-shop panel under the menu-bar icon. Stays open until Esc or a click outside.
    Shows the Shop; every click is a Shop command, and the shelf re-reads the Shop when it changes."""

    def __init__(self, shop, catalogue, focus, exercises, thoughts, fetch, rough, reminders, notes):
        super().__init__(None, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(PANEL_CSS)
        self.shop, self.catalogue, self.focus, self.exercises, self.thoughts = shop, catalogue, focus, exercises, thoughts
        self.fetch, self.rough, self.reminders, self.notes = fetch, rough, reminders, notes
        self.hold = lambda pid=None: None  # opens the thought box; set by build_tray, as is hub
        self.came_from = None  # the app the user was in when this opened (macOS)
        self.closed_at = -1e9
        self.clock = QElapsedTimer()
        self.clock.start()

        top = QVBoxLayout(self)
        top.setContentsMargins(0, AWNING + 16, 0, 14)
        top.setSpacing(6)

        self.sign = QLabel("🐾 Pet Shop", objectName="sign")
        top.addWidget(self.sign, alignment=Qt.AlignHCenter)
        top.addSpacing(6)

        # shelves: the user's families first, then the pets by species;
        # a pet walks while out on screen and sits faded while home
        self.cards = {}         # pet -> its spot on the shelf
        self.family_cards = {}  # family -> its spot
        self.looks = {}         # pet -> (walk frames, faded still), loaded on first use
        self.small_looks = {}   # the same, smaller, for family spots
        self.frame_i = 0
        self.shape = None
        self.shelves = Shelves()
        self.grid = self.shelves.grid
        self.new_slot = PetCard()
        self.new_slot.clicked.connect(self.new_pet)
        self.new_family = FamilyCard()
        self.new_family.clicked.connect(lambda: self.to_window("families"))
        self.scroll = ShelfScroll(self.shelves)
        top.addWidget(self.scroll)
        lay = QVBoxLayout()  # always in sight, however many pets there are
        lay.setContentsMargins(14, 0, 14, 0)
        lay.setSpacing(6)
        top.addLayout(lay)
        row = QHBoxLayout()
        row.setSpacing(4)
        row.addStretch()
        self.open_window = None  # set by build_tray: shows the Desktop Pets window at a page
        links = (("Everyone out", lambda: shop.set_all(True)), ("All home", lambda: shop.set_all(False)),
                 ("Window ↗", self.to_window))
        for i, (text, act) in enumerate(links):
            if i:
                row.addWidget(QLabel("·", objectName="dot"))
            link = QToolButton(objectName="link", text=text)
            link.setCursor(Qt.PointingHandCursor)
            link.clicked.connect(act)
            row.addWidget(link)
        lay.addLayout(row)

        lay.addSpacing(4)
        self.pegs_title = QLabel(objectName="section")
        lay.addWidget(self.pegs_title)
        self.pegs = QGridLayout()
        self.pegs.setContentsMargins(0, 4, 0, 4)
        self.pegs.setHorizontalSpacing(4)
        for i, (emoji, label, action) in enumerate(INTERACTIONS):
            if action == "chase":
                b = self.chase = PegItem(emoji, label, checkable=True)
                b.clicked.connect(shop.set_chase)
            else:
                b = PegItem(emoji, label, tip=f"{label} everyone")
                b.clicked.connect(lambda _=False, a=action: shop.interact(a))
            self.pegs.addWidget(b, 0, i)
        lay.addLayout(self.pegs)

        lay.addSpacing(4)
        lay.addWidget(QLabel("SIZE", objectName="section"))
        row = QHBoxLayout()
        row.setContentsMargins(0, 4, 0, 4)
        self.sizes = QButtonGroup(self)
        for paws, (label, sc) in zip(SIZE_PAWS, SIZES.items()):
            b = SizePaws(paws, label)
            b.scale = sc
            b.clicked.connect(lambda _=False, sc=sc: shop.set_size(sc))
            self.sizes.addButton(b)
            row.addStretch()
            row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)

        self.focus_btn = QToolButton(objectName="small", toolTip="Your pets sleep while you focus")
        self.focus_btn.setCursor(Qt.PointingHandCursor)
        self.focus_btn.clicked.connect(lambda: toggle_focus(focus))
        self.aside_btn = QToolButton(objectName="small")
        self.aside_btn.setCursor(Qt.PointingHandCursor)
        self.aside_btn.clicked.connect(lambda: (self.hide(), aside(self, self.came_from)))
        self.thoughts_btn = QToolButton(objectName="small", toolTip="What you handed over while you were focusing")
        self.thoughts_btn.setCursor(Qt.PointingHandCursor)
        self.thoughts_btn.clicked.connect(lambda: (self.hide(), self.hub.show_thoughts()))
        self.break_btn = QToolButton(objectName="small", toolTip="Breathe, stretch or look away with a pet")
        self.break_btn.setCursor(Qt.PointingHandCursor)
        self.break_btn.clicked.connect(self.take_break)
        self.breaks = dressed(QMenu(self))
        self.breaks.triggered.connect(self.hide)  # out of the way: see the pet
        self.list_btn = QToolButton(objectName="small", toolTip="A pet keeps in mind what you want to do, and tells you when it is time")
        self.list_btn.setCursor(Qt.PointingHandCursor)
        self.list_btn.clicked.connect(lambda: self.ask(self.list_btn, lambda m: fill_list(m, self, pid=self.came_from)))
        self.notes_btn = QToolButton(objectName="small", toolTip="For a call or a shared screen")
        self.notes_btn.setCursor(Qt.PointingHandCursor)
        self.notes_btn.clicked.connect(lambda: notes.hide(not notes.hidden))
        for buttons in ((self.focus_btn, self.aside_btn), (self.break_btn, *self.company()), (self.list_btn, self.notes_btn),
                        (self.thoughts_btn,)):
            row = QHBoxLayout()
            row.addStretch()
            for b in buttons:
                row.addWidget(b)
            row.addStretch()
            lay.addLayout(row)
        focus.subscribe(self.say_focus)
        thoughts.subscribe(self.say_focus)
        for told in (reminders, notes):
            told.subscribe(self.say_list)
        self.say_list()
        self.say_focus()
        exercises.subscribe(self.say_break)
        self.say_break()

        if IS_WIN:
            auto = QToolButton(objectName="small", text="Start with Windows", checkable=True)
            auto.setChecked(autostart.enabled())
            auto.toggled.connect(autostart.turn)
            lay.addWidget(auto)

        self.restock()
        shop.subscribe(self.restock)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.animate)

    def say_focus(self):
        on, words = self.focus.state == "focus", thoughts_words(self)
        self.focus_btn.setText(f"🌙 {focus_words(self.focus)}")
        self.aside_btn.setText(f"{'💭' if on else '🌱'} {aside_words(self.focus)}")
        self.aside_btn.setToolTip("Something on your mind? A pet keeps it for later" if on
                                  else "For when starting is the hard part")
        self.thoughts_btn.setText(f"💭 {words}")
        self.thoughts_btn.setVisible(bool(words))

    def say_list(self):
        n, words = len(self.reminders.waiting()), notes_words(self.notes)
        self.list_btn.setText(f"📝 My list ({n} waiting)" if n else "📝 My list")
        self.notes_btn.setText(f"📌 {words}")
        self.notes_btn.setVisible(bool(words))

    def say_break(self):
        self.break_btn.setText(f"🍃 {STOP_WORDS if self.exercises.pet else 'Take a break'}")
        self.break_btn.setEnabled(self.exercises.available())

    def take_break(self):
        if self.exercises.pet:
            self.exercises.stop()
            return
        self.breaks.clear()
        fill_break_menu(self.breaks, self)
        self.breaks.popup(self.break_btn.mapToGlobal(QPoint(0, self.break_btn.height() + 2)))

    def company(self):
        """The buttons of Fetch and Rough day. While one is on, its button opens the same entries as a pet's menu."""
        self.asking = dressed(QMenu(self))
        self.asking.triggered.connect(self.hide)  # out of the way: see the pets
        fetch, rough, buttons = self.fetch, self.rough, []
        for on, start, fill, tip in (
                (lambda: fetch.ball, fetch.start, lambda m: fill_fetch(m, fetch), "Throw a ball: a pet runs after it and brings it back"),
                (lambda: rough.on, lambda: rough.start(time.time()), lambda m: fill_rough_day(m, rough),
                 "Your pets come and lie down close to you, and stay quiet for a while")):
            b = QToolButton(objectName="small", toolTip=tip)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, on=on, start=start, fill=fill, b=b:
                              self.ask(b, fill) if on() else (self.hide(), start()))
            buttons.append(b)
        self.fetch_btn, self.rough_btn = buttons

        def say():
            self.fetch_btn.setText("🎾 Ball…" if fetch.ball else "🎾 Ball")
            self.fetch_btn.setEnabled(fetch.available())
            self.rough_btn.setText("☁️ Rough day…" if rough.on else "☁️ Rough day")
            self.rough_btn.setEnabled(rough.on or rough.available())
        for told in (fetch, rough, self.shop):
            told.subscribe(say)
        say()
        return buttons

    def ask(self, b, fill):
        """A menu under a button."""
        self.asking.clear()
        fill(self.asking)
        self.asking.popup(b.mapToGlobal(QPoint(0, b.height() + 2)))

    # shelf
    def sprite(self, pet, anim, i, faded=False, height=PET_PX):
        """A pet's (or a new arrival's) frame, sized for the shop."""
        src = QPixmap(str(self.catalogue.frame(pet, anim, i)))
        dpr = self.devicePixelRatioF() or 2.0
        scaled = src.scaled(round((CARD_W - 6) * dpr), round(height * dpr), Qt.KeepAspectRatio,
                            Qt.SmoothTransformation)
        if faded:
            pm = QPixmap(scaled.size())
            pm.fill(Qt.transparent)
            qp = QPainter(pm)
            qp.setOpacity(0.4)
            qp.drawPixmap(0, 0, scaled)
            qp.end()
            scaled = pm
        scaled.setDevicePixelRatio(dpr)
        return scaled

    def sprites(self, name):
        if name not in self.looks:
            self.looks[name] = ([self.sprite(name, "walk", k) for k in range(6)], self.sprite(name, "sit", 5, faded=True))
        return self.looks[name]

    def small_sprites(self, name):
        if name not in self.small_looks:
            self.small_looks[name] = ([self.sprite(name, "walk", k, height=36) for k in range(6)],
                                      self.sprite(name, "sit", 5, faded=True, height=36))
        return self.small_looks[name]

    def sections(self):
        """(title, pets) per shelf section: a species with several pets gets its own, the others share one."""
        species = self.shop.species()
        lone = [p for sp in species if len(sp.pets) == 1 for p in sp.pets]
        out = [(title_of(sp.name), list(sp.pets)) for sp in species if len(sp.pets) > 1]
        if lone or not out:
            out.append(("More pets" if out else "Pets", lone))
        return out

    def restock(self):
        """The Shop changed: rebuild the shelves if pets or families came or went, then redraw."""
        names = set(self.shop.names()) - {self.shop.redrawn}
        self.looks = {p: v for p, v in self.looks.items() if p in names}
        self.small_looks = {p: v for p, v in self.small_looks.items() if p in names}
        sections = self.sections()
        shape = ([f.name for f in self.shop.families()], sections)
        if shape != self.shape:
            self.shape = shape
            self.rebuild(shape[0], sections)
        still, calm = self.shop.less_motion, self.shop.pace == "calm"
        self.pegs_title.setText("INTERACTIONS · LESS MOTION: NO CHASE" if still
                                else "INTERACTIONS · CALM PETS DON'T CHASE" if calm else "INTERACTIONS")
        self.chase.setChecked(self.shop.chase)
        self.chase.setEnabled(not (calm or still))
        self.chase.setToolTip("Your computer asks for less motion. See the window's Settings → Your pets." if still
                              else "Calm pets don't chase. Change their pace in the window's Settings → Your pets." if calm
                              else "Pets run after your mouse when you wave it")
        for b in self.sizes.buttons():  # Settings has it too
            b.setChecked(abs(b.scale - self.shop.size) < 1e-3)
        self.say_break()
        self.animate(advance=False)

    def rebuild(self, families, sections):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w not in (self.new_slot, self.new_family):
                w.hide()  # deleted a little later: not drawn over the new ones meanwhile
                w.deleteLater()
        self.family_cards = {f: self.make_family_card(f) for f in families}
        before, self.cards = self.cards, {}
        row = 0

        def shelf(title, cards):
            nonlocal row
            self.grid.addWidget(QLabel(title.upper(), objectName="section"), row, 0, 1, PER_ROW)
            row += 1
            for i, w in enumerate(cards):
                self.grid.addWidget(w, row + i // PER_ROW, i % PER_ROW, Qt.AlignTop)
            row += (len(cards) + PER_ROW - 1) // PER_ROW

        shelf("Families", list(self.family_cards.values()) + [self.new_family])
        for i, (title, pets) in enumerate(sections):
            for p in pets:
                self.cards[p] = self.make_card(p)
            shelf(title, [self.cards[p] for p in pets] + [self.new_slot] * (i == len(sections) - 1))
        for i in range(self.grid.count()):
            self.grid.itemAt(i).widget().show()  # now, or the grid would leave them out of its height
        self.fit()
        self.shelves.update()
        self.update()
        added = [p for p in self.cards if p not in before]
        if before and added:  # bring a new pet into sight, once it has its place
            QTimer.singleShot(0, self, lambda: added[-1] in self.cards and self.scroll.ensureWidgetVisible(self.cards[added[-1]]))

    def fit(self, screen=None):
        """As tall as its shelves need, up to SHELVES_H, or less on a small screen: then they scroll."""
        self.grid.activate()
        need = self.grid.sizeHint().height()
        self.scroll.setFixedHeight(min(need, SHELVES_H))
        self.adjustSize()
        if screen:
            over = self.height() - (screen.height() - 16)
            if over > 0:
                self.scroll.setFixedHeight(max(CARD_H, self.scroll.height() - over))
                self.adjustSize()

    def make_card(self, pet):
        card = PetCard(pet)
        card.clicked.connect(lambda: self.shop.toggle(pet))
        card.setContextMenuPolicy(Qt.CustomContextMenu)
        card.customContextMenuRequested.connect(lambda pos: self.pet_menu(pet, card.mapToGlobal(pos)))
        return card

    def make_family_card(self, name):
        card = FamilyCard(name)
        card.clicked.connect(lambda: self.shop.let_out_family(name) if self.shop.family(name).pets
                             else self.to_window("families"))
        card.setContextMenuPolicy(Qt.CustomContextMenu)
        card.customContextMenuRequested.connect(lambda _: self.to_window("families"))
        return card

    def to_window(self, page="pets"):
        self.hide()
        if self.open_window:
            self.open_window(page)

    # managing pets
    def pet_menu(self, pet, pos):
        self.menu = PetMenu(self, pet)
        self.menu.show_at(pos)
        self.menu.edit.setFocus()

    def rename_pet(self, old, text):
        """Returns an error message, or None when done."""
        return rename_pet(self.shop, self.catalogue, old, text)

    def remove_pet(self, name):
        err = remove_pet(self.shop, self.catalogue, name)
        if err:
            notice("Remove pet", err, self.geometry().center(), self)

    def new_pet(self):
        self.hide()
        path, _ = QFileDialog.getOpenFileName(None, "Choose a sprite sheet (6 columns x 8 rows) or a pet file",
                                              str(Path.home()), f"Sprite sheets and pets ({PET_IMAGES} *.deskpet)")
        if not path:
            return
        self.reopen()  # back to the shop; the card opens over it at once and unpacks the sheet meanwhile
        self.arrival = NewPetCard(self, path)  # keep a reference, or Python frees the card
        self.arrival.show_at(self.geometry().center(), centered=True)
        self.arrival.edit.setFocus()

    # look & feel
    def animate(self, advance=True):
        if advance:
            self.frame_i = (self.frame_i + 1) % 6
        for pet, card in self.cards.items():
            card.out = self.shop.is_out(pet)
            walk, still = self.sprites(pet)
            card.frame = walk[self.frame_i] if card.out else still
            card.update()
        for name, card in self.family_cards.items():
            fam = self.shop.family(name)
            card.out = self.shop.family_is_out(name)
            card.frames = [self.small_sprites(p)[0][self.frame_i] if self.shop.is_out(p) else self.small_sprites(p)[1]
                           for p in fam.pets[:3]]
            card.update()

    def paintEvent(self, _):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        body = QPainterPath()
        body.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 16, 16)
        qp.fillPath(body, PAPER)
        qp.setClipPath(body)
        qp.setPen(Qt.NoPen)
        # shop awning: red and cream stripes with a scalloped edge
        stripe = 22
        for i, x in enumerate(range(0, self.width() + stripe, stripe)):
            qp.setBrush(QColor(214, 84, 76) if i % 2 == 0 else QColor(255, 250, 240))
            qp.drawRect(QRectF(x, 0, stripe, AWNING - stripe / 4))
            qp.drawEllipse(QRectF(x, AWNING - stripe / 2, stripe, stripe / 2))
        qp.setClipping(False)
        # strings holding the sign
        sg = self.sign.geometry()
        qp.setPen(QPen(QColor(120, 80, 45), 1.5))
        for x in (sg.left() + 14, sg.right() - 14):
            qp.drawLine(QPointF(x, AWNING - 4), QPointF(x, sg.top() + 3))
        left, right = 10, self.width() - 10
        qp.setPen(Qt.NoPen)
        # pegboard behind the toys
        pegs = self.findChildren(PegItem)
        if pegs:
            top = min(p.geometry().top() for p in pegs) - 4
            bottom = max(p.geometry().bottom() for p in pegs) + 4
            board = QRectF(left, top, right - left, bottom - top)
            qp.setBrush(QColor(222, 190, 148))
            qp.setPen(QPen(QColor(190, 150, 105), 1.5))
            qp.drawRoundedRect(board, 6, 6)
            qp.setPen(Qt.NoPen)
            qp.setBrush(QColor(176, 136, 95))
            for yy in range(int(top) + 9, int(bottom) - 4, 13):
                for xx in range(int(left) + 9, int(right) - 4, 13):
                    qp.drawEllipse(QPointF(xx, yy), 1.4, 1.4)
        # kraft display card behind the collars
        collars = self.sizes.buttons()
        if collars:
            top = min(c.geometry().top() for c in collars) - 4
            bottom = max(c.geometry().bottom() for c in collars) + 4
            qp.setBrush(QColor(236, 214, 178))
            qp.setPen(QPen(QColor(205, 170, 125), 1.5, Qt.DashLine))
            qp.drawRoundedRect(QRectF(left, top, right - left, bottom - top), 8, 8)
        qp.setPen(QPen(QColor(205, 160, 110), 2))
        qp.setBrush(Qt.NoBrush)
        qp.drawPath(body)

    def popup_at(self, anchor):
        if self.clock.elapsed() - self.closed_at < 300:
            return  # this click is the one that just closed the panel
        scr = QGuiApplication.screenAt(anchor.center()) or QGuiApplication.primaryScreen()
        g = scr.availableGeometry()
        self.fit(g)
        x = min(max(g.left() + 8, anchor.center().x() - self.width() // 2), g.right() - self.width() - 8)
        y = anchor.bottom() + 6 if anchor.center().y() < g.center().y() else anchor.top() - self.height() - 6
        self.move(x, max(g.top() + 4, y))
        self.came_from = app_in_front()
        self.reopen()

    def reopen(self):
        activate_app()
        self.show()
        self.raise_()
        self.activateWindow()

    def showEvent(self, e):
        self.timer.start(110)
        super().showEvent(e)

    def hideEvent(self, e):
        self.timer.stop()
        self.breaks.close()
        self.asking.close()
        self.closed_at = self.clock.elapsed()
        super().hideEvent(e)


def pets_root():
    """The user's pets live in their app-data folder, never among the app's files: assets/pets/ holds the pets that
    come with the app, read-only (a git checkout, or the .exe's bundle that every rebuild replaces). Each one is
    copied over once (catalogue.seed); what the user adds, renames or removes stays theirs.
    Needs the app's organization/application names. PETS_DIR names another folder, used as it is: point it at
    assets/pets to work on the bundled pets themselves."""
    own = os.environ.get("PETS_DIR")
    if own:
        return Path(own).expanduser().resolve()
    root = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)) / "pets"
    catalogue.seed(ASSETS / "pets", root)
    return root


class QtStage:
    """The Shop's Stage: a Pet window for each pet that is out."""

    def __init__(self, stock):
        self.stock = stock
        self.windows = {}  # pet -> (window, size, chase, pace)
        self.prefs = QSettings()
        self.bubble = Bubble(lambda w: on_every_desktop(w, self.every_desktop()))
        self.on_menu = lambda pet, point: None  # a right-click on a pet; set by build_tray
        self.cushion = None  # its pet speaks from there; set by build_tray, as is
        self.others = lambda: ()  # what else follows the pets from desktop to desktop: the notes

    def every_desktop(self):
        return self.prefs.value("every_desktop", True, type=bool)

    def set_every_desktop(self, on):
        self.prefs.setValue("every_desktop", bool(on))
        for w in (self.bubble, *(w for w, *_ in self.windows.values()), *self.others()):
            on_every_desktop(w, on)

    def let_out(self, pet, size, chase, pace):
        w = Pet(pet, size, chase, pace, lambda a, i: self.stock.frame(pet, a, i))
        w.bubble = self.bubble
        self.listen(pet, w)
        w.place()
        on_every_desktop(w, self.every_desktop())
        w.show()
        self.windows[pet] = (w, size, chase, pace)

    def listen(self, pet, w):
        w.on_menu = lambda point: self.on_menu(pet, point)

    def bring_home(self, pet):
        self.windows.pop(pet)[0].dispose()

    def configure(self, pet, size, chase, pace):
        w, was_size, was_chase, was_pace = self.windows[pet]
        if size != was_size:
            w.set_size(size)
        if chase != was_chase:
            w.set_chase(chase)
        if pace != was_pace:
            w.set_pace(pace)
        self.windows[pet] = (w, size, chase, pace)

    def tuck(self, pet):
        """It is on the cushion (focus_timer.py), so not on the screen as well."""
        for name, (w, *_) in self.windows.items():
            if w.isHidden() == (name != pet):
                w.setVisible(name != pet)
                if name != pet:
                    on_every_desktop(w, self.every_desktop())

    def perform(self, pet, action, to=None):
        self.windows[pet][0].perform(action, to)

    def life(self, pet):
        return self.windows[pet][0].life

    def mouth(self, pet):
        return self.windows[pet][0].mouth()

    def exercise(self, pet, kind, ended):
        self.windows[pet][0].exercise(kind, ended)

    def say(self, pet, text, choices=(), lasts=None, show=None):
        w = self.windows[pet][0] if pet in self.windows else None
        if self.cushion and self.cushion.focus.pet == pet and not self.cushion.focus.stepped_down:
            w = self.cushion
        if w and w.isVisible():
            self.bubble.say(w, text, choices, lasts, show)

    def rename(self, old, new):
        w = self.windows[new] = self.windows.pop(old)
        self.listen(new, w[0])
        if w[0].life.exercising():
            w[0].perform("sit")
        self.bubble.leave(w[0])  # it spoke under its old name

    def redraw(self, pet):
        self.windows[pet][0].redraw(lambda a, i: self.stock.frame(pet, a, i))


class Updates(QObject):
    """Looks for a newer release in a background thread, a few seconds after launch and then once a day (unless
    the user turned that off), and installs it when asked: the built app downloads the new version and
    puts it in its place, which closes and reopens the app; from source the release page opens in the browser.
    Its listeners (subscribe) run on the Qt thread whenever what it knows changes; announce(release) runs once
    per new version, for the tray's notification."""
    FIRST, EVERY = 5_000, 24 * 3600 * 1000  # ms

    def __init__(self, prefs, quit, fetch=updater.http_get, opener=updater.open_download):
        super().__init__()
        self.prefs, self.quit, self.fetch, self.opener = prefs, quit, fetch, opener
        self.release = None  # the newer release, once one is found
        self.busy = False
        self.status = "Desktop Pets looks for a new version once a day." if self.auto() else \
            "Press Check now to look for a new version."
        self.listeners = []
        self.announce = None
        self.daily = QTimer(self, interval=self.EVERY)
        self.daily.timeout.connect(self.tick)
        self.poll = QTimer(self, interval=150)  # the worker's answer is picked up here, on the Qt thread
        self.poll.timeout.connect(self.collect)
        self.answer, self.got = [], None

    def start(self):
        QTimer.singleShot(self.FIRST, self, self.tick)
        self.daily.start()

    def subscribe(self, listener):
        self.listeners.append(listener)

    def changed(self, status=None):
        if status is not None:
            self.status = status
        for listener in self.listeners:
            listener()

    def auto(self):
        return self.prefs.value("updates/auto", True, type=bool)

    def set_auto(self, on):
        self.prefs.setValue("updates/auto", bool(on))
        if on:
            self.check()

    def tick(self):
        if self.auto():
            self.check()

    # the background work
    def run(self, job, done):
        self.busy, self.answer, self.got, self.done = True, [], None, done

        def work():
            try:
                self.answer.append(job())
            except Exception:
                self.answer.append(None)
        threading.Thread(target=work, daemon=True).start()
        self.poll.start()
        self.changed()

    def collect(self):
        if self.got:  # a download's progress
            done, total = self.got
            self.got = None
            self.changed(f"Downloading version {self.release.version}… "
                         + (f"{done * 100 // total}%" if total else f"{done // 1_000_000} MB"))
        if not self.answer:
            return
        self.poll.stop()
        self.busy = False
        self.done(self.answer[0])

    # looking for a new version
    def check(self, by_hand=False):
        if self.busy:
            return
        if by_hand:
            self.status = "Looking for a new version…"
        self.run(lambda: updater.latest_release(fetch=self.fetch), lambda latest: self.checked(latest, by_hand))

    def checked(self, latest, by_hand):
        if latest is None:
            self.changed("Couldn't reach GitHub to look for a new version. Check your connection, then try again."
                         if by_hand or not self.release else None)
            return
        if not updater.is_newer(latest.version):
            self.release = None
            when = QDateTime.currentDateTime().toString("d MMM, hh:mm")
            self.changed(f"You have the newest version (looked {when}).")
            return
        self.release = latest
        self.changed(f"Version {latest.version} is out. "
                     + ("Update now installs it; Desktop Pets reopens by itself." if updater.can_self_install(latest)
                        else "Update now opens its download page."))
        if self.prefs.value("updates/announced") != latest.version:
            self.prefs.setValue("updates/announced", latest.version)
            if self.announce:
                self.announce(latest)

    # installing it
    def install(self):
        r = self.release
        if not r or self.busy:
            return
        if not updater.can_self_install(r):
            QDesktopServices.openUrl(QUrl(r.page))
            return

        def progress(done, total):
            self.got = (done, total)
        self.run(lambda: updater.prepare(updater.download(r, progress, self.opener)), self.downloaded)
        self.changed(f"Downloading version {r.version}…")

    def downloaded(self, path):
        if path and updater.launch_installer(path):
            self.changed("Installing… Desktop Pets closes now and reopens by itself in a moment.")
            QTimer.singleShot(500, self, self.quit)
        else:
            self.changed("Couldn't install the update. Try again later, or get it from the website.")


NEWS, WAITS = "#ff5c5c", "#ffc35c"  # the dot on the tray's icon: something new from friends; else a reminder waits, calmly


def with_dot(icon, color):
    """The tray's icon, with a dot of this colour, if any."""
    if not color:
        return icon
    pm = icon.pixmap(64, 64)
    qp = QPainter(pm)
    qp.setRenderHint(QPainter.Antialiasing)
    side = min(pm.width(), pm.height()) / pm.devicePixelRatio()
    qp.setPen(QPen(QColor("#221c17"), side / 20))
    qp.setBrush(QColor(color))
    qp.drawEllipse(QRectF(side * 0.6, side * 0.03, side * 0.37, side * 0.37))
    qp.end()
    return QIcon(pm)


BY_A_NOTE = 20 * 60  # s at least between two pets that sit down by a note


def motion_hints():
    """What tells whether the system asks for less motion (Qt 6.12+), else None. Both objects are to be kept: Python
    drops the hints along with the style they came from."""
    style = QGuiApplication.styleHints()
    hints = style.accessibility() if hasattr(style, "accessibility") else None
    return (style, hints) if hasattr(hints, "motionPreference") else None


def reduced(motion):
    return bool(motion) and motion[1].motionPreference() == Qt.MotionPreference.ReducedMotion


def build_tray(app, root=None):
    stock = Catalogue(root or pets_root(), lambda p: QFile.moveToTrash(str(p)))
    stage = QtStage(stock)
    # QSettings: scope from the app's organization/application names (set in main)
    motion = motion_hints()
    shop = Shop([(e.name, e.species) for e in stock.pets()], QSettings(), stage, reduced(motion))
    if motion:
        motion[1].motionPreferenceChanged.connect(lambda *_: shop.set_reduced(reduced(motion)))
    focus = Focus(shop, QSettings())
    exercises = Exercises(shop, focus)
    treasures, thoughts = Treasures(shop, QSettings()), Thoughts(QSettings())
    exercises.done = lambda pet, kind: treasures.bring(pet, kind, EXERCISES[kind].whole,
                                                         math.inf if kind == "look_away" else None)  # until it is seen
    last_word = LastWord(focus, exercises, treasures, thoughts)
    fetch, rough = Fetch(shop), RoughDay(shop, exercises)
    beat = QTimer(app, interval=1000)  # only during a rough day, for its end
    beat.timeout.connect(lambda: rough.tick(time.time()))
    rough.subscribe(lambda: beat.start() if rough.on else beat.stop())
    last_word.hush = lambda: rough.on and stage.bubble.isVisible()
    reminders, notes = Reminders(QSettings()), Notes(QSettings())
    panel = PetsPanel(shop, stock, focus, exercises, thoughts, fetch, rough, reminders, notes)
    panel.ball = BallWindow(fetch, stage, ticker, lambda w: on_every_desktop(w, stage.every_desktop()))
    rough.aside = lambda text: setattr(panel, "card", notice("Someone to talk to", text, QCursor.pos(), panel))
    panel.treasures, panel.last_word = treasures, last_word
    todo = Todo(QSettings())
    panel.list_pet = ListPet(todo, shop, focus, exercises, rough)
    panel.list_pet.hush = last_word.hush
    stage.on_menu = lambda pet, point: show_pet_menu(panel, pet, point)

    icon = QIcon(str(APP_ICON))
    tray = QSystemTrayIcon(icon, app)
    tray.setToolTip("Desktop Pets")
    updates = Updates(QSettings(), app.quit)
    hub = Hub(shop, stock, SIZES, quit=app.quit, icon=icon,
              desktops=(stage.every_desktop, stage.set_every_desktop) if sys.platform == "darwin" else None,
              autostart=autostart if autostart.AVAILABLE else None, updates=updates,
              market=Market(QSettings(), bundle=ASSETS / "pets"), focus=focus, exercises=exercises,
              thoughts=thoughts, treasures=treasures, hold=lambda: panel.hold(),
              fetch=fetch, rough=rough, todo=todo, list_pet=panel.list_pet, reminders=reminders, notes=notes,
              remind=lambda **kw: panel.remind(**kw), pin=lambda note=None: panel.pin(note))
    panel.hub = hub
    app.focusChanged.connect(ring_focus)
    panel.cushion = Cushion(focus, hub.look, QSettings(), lambda w: on_every_desktop(w, stage.every_desktop()))
    cushion = stage.cushion = panel.cushion
    cushion.bubble, cushion.offer = stage.bubble, lambda: focus.speak() or offer_break(panel)
    cushion.notes, cushion.show_notes = lambda: thoughts.fresh, lambda: show_thoughts()
    thoughts.subscribe(cushion.refresh)
    cushion.todo = todo
    todo.subscribe(cushion.refresh)

    def kept():
        """The cushion says "Got it."; if the focus was stopped while they typed, the thought is given back at once."""
        cushion.got.start() if focus.state else last_word.give_back()
    panel.box = ThoughtBox(thoughts, cushion, kept=kept)
    panel.board = board = Board(notes, lambda w: on_every_desktop(w, stage.every_desktop()))
    stage.others = lambda: board.windows.values()
    board.on_menu = lambda note, point: show_note_menu(panel, board, note, point)
    panel.remind_box = RemindBox(reminders)
    focus.busy = lambda: (bool(exercises.pet) or stage.bubble.isVisible()
                          or any(w.isVisible() for w in (panel.box, panel.list_box, panel.remind_box, board.editor)))

    panel.list_box = RememberBox(todo, GOT_IT.get, lambda: panel.list_pet.kept(pet=panel.listens))

    panel.listens = None  # the pet a box was opened over; none yet, or the window opened it

    def listener(pet=None):
        """Has this pet, else one in sight, sit and listen. Returns it, and where on the screen a box opens for it."""
        here = shop.on_screen()
        pet = pet if pet in here else here[0] if here else None
        if not pet:
            return None, panel.cushion.frameGeometry() if focus.state else QRect(QCursor.pos(), QSize(1, 1))
        if not exercises.pet:
            stage.perform(pet, "listen")
            stage.bubble.leave()
        x, top, feet = stage.windows[pet][0].head()
        return pet, QRect(x, top, 1, feet - top)

    def remember(pet=None, pid=None):
        """The box of My list, over this pet, else over one in sight; pid as in borrow_keyboard."""
        panel.listens, by = listener(pet)
        panel.list_box.opened = lambda box: borrow_keyboard(box, pid)
        panel.list_box.open(by)
        on_every_desktop(panel.list_box, stage.every_desktop())
    panel.remember = remember

    def hold(pid=None):
        """The thought box, by the cushion; pid as in borrow_keyboard."""
        panel.box.opened = lambda box: borrow_keyboard(box, pid)
        panel.box.open()
        on_every_desktop(panel.box, stage.every_desktop())
    panel.hold = cushion.hold = hold

    def show_list():
        activate_app()
        hub.show_list()

    def show_waiting():
        """The list, at the reminders; in a moment, once the page has its size."""
        show_list()
        QTimer.singleShot(0, hub.page["list"].show_reminders)

    def remind(pid=None, pet=None, by=None, text=None, change=None):
        """The box of a new reminder: by this place on the screen, else over this pet or one in sight."""
        box = panel.remind_box
        if not by:
            panel.listens, by = listener(pet)
        box.opened = lambda b: borrow_keyboard(b, pid)
        box.open(by, text, change)
        on_every_desktop(box, stage.every_desktop())

    def reminded(r):
        """A word that it is set, from the cushion or from a pet."""
        if focus.state == "focus":
            cushion.got.start()
        elif here := shop.on_screen() if not focus.busy() else ():
            stage.say(panel.listens if panel.listens in here else random.choice(here),
                      f"Got it: {moment_words(r.due(), time.time())}.", lasts=5)

    def pin(note=None, pid=None):
        """The paper to write a note on. False if there is no room for a new one; a pet says so, if one is there."""
        board.editor.opened = lambda e: borrow_keyboard(e, pid)
        done = board.edit(note)
        if done:
            on_every_desktop(board.editor, stage.every_desktop())
        elif shop.on_screen() and not hub.isActiveWindow():
            stage.say(random.choice(shop.on_screen()), FULL_LIST if notes.full() else FULL, (("Show me", show_waiting),))
        elif not hub.isActiveWindow():
            show_waiting()
        return done

    def written():
        if notes.hidden and board.editor.wrote and shop.on_screen() and not focus.busy():
            stage.say(random.choice(shop.on_screen()), HIDDEN, (("Show notes", lambda: notes.hide(False)),))
    board.editor.aboutToHide.connect(written)
    panel.show_list, panel.show_waiting, panel.remind, panel.pin, panel.remind_box.kept = show_list, show_waiting, remind, pin, reminded
    panel.game = GameWindow(focus, hub.look, QSettings(), icon, lambda w: activate_app())

    def open_window(page="home"):
        hub.go(page)
        hub.present()
    panel.open_window = open_window
    news = {"n": 0}  # how many things from friends the tray's dot stands for

    def sign():
        """The tray's one dot: news from friends, or a reminder that waits."""
        n, waits = news["n"], reminders.unseen()
        look = NEWS if n else WAITS if waits else None
        if look != news.get("dot"):
            news["dot"] = look
            tray.setIcon(with_dot(icon, look))
        what = [f"{n} new from friends"] * bool(n) + [waiting_words(panel)] * bool(waits)
        tray.setToolTip(": ".join(["Desktop Pets", *[", ".join(what)] * bool(what)]))
    reminders.subscribe(sign)
    sign()

    def open_panel(reason):
        if news["n"] and reason == QSystemTrayIcon.Trigger:  # once: seeing the page takes the dot away
            open_window("friends")
            return
        if IS_WIN:  # Windows: the window, steadier than a pop-up; right-click gets the tray menu
            if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
                show_waiting() if reminders.unseen() else hub.present()
            return
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.Context):
            r = tray.geometry()
            if r.isEmpty():
                r = QRectF(QCursor.pos(), QSize(1, 1)).toRect()
            panel.popup_at(r)
    tray.activated.connect(open_panel)
    if IS_WIN:
        menu = QMenu()
        update_action = menu.addAction("", updates.install)  # shown once a newer version is out
        update_line = menu.addSeparator()

        def show_update():
            r = updates.release
            update_action.setText(f"Update to v{r.version}" if r else "")
            update_action.setEnabled(not updates.busy)
            update_action.setVisible(r is not None)
            update_line.setVisible(r is not None)
        updates.subscribe(show_update)
        show_update()
        menu.addAction("Open Desktop Pets", hub.present)
        menu.addSeparator()
        menu.addAction("Everyone out", lambda: shop.set_all(True))
        menu.addAction("All home", lambda: shop.set_all(False))
        families = menu.addMenu("Let a family out")

        def list_families():
            families.clear()
            for f in shop.families():
                a = families.addAction(f.name, lambda name=f.name: shop.let_out_family(name))
                a.setCheckable(True)
                a.setChecked(shop.family_is_out(f.name))
                a.setEnabled(bool(f.pets))
            if families.isEmpty():
                families.addAction("Build one…", lambda: open_window("families"))
        families.aboutToShow.connect(list_families)
        menu.addSeparator()
        now, end = QMenu(menu), menu.addSeparator()  # the entries it shares with a pet's menu, as things are now

        def list_now():
            for a in now.actions():
                menu.removeAction(a)
            for sub in now.findChildren(QMenu):
                sub.deleteLater()
            now.clear()
            fill_menu(now, panel)
            menu.insertActions(end, now.actions())
        menu.aboutToShow.connect(list_now)
        list_now()
        menu.addAction("Quit", app.quit)
        tray.setContextMenu(menu)
        hub.tray_menu = menu  # keep it alive
    tray.show()

    def announce(release):  # once per version; clicking it opens Settings, where Update now is
        tray.showMessage("A new Desktop Pets is out", f"Version {release.version} is ready. Click here to update.",
                         icon, 10_000)

    def to_updates():
        open_window("settings")
        hub.page["settings"].show_section("general")
    said = {"what": None}  # the last tray message: only the update one opens Settings when clicked

    def say_once_closed():  # the first time the window is closed: where the app went
        if tray.isVisible() and not app.leaving and not QSettings().value("tips/closed_to_tray", False, type=bool):
            QSettings().setValue("tips/closed_to_tray", True)
            said["what"] = "tip"
            where = "the menu bar" if sys.platform == "darwin" else "the tray, by the clock"
            tray.showMessage("Desktop Pets is still running",
                             f"Your pets stay out. Open the window again from {where}, or quit from there.", icon, 8_000)
    hub.on_close = say_once_closed

    def announce_update(release):
        said["what"] = "update"
        announce(release)

    def clicked():
        if said["what"] == "update":
            to_updates()
        elif said["what"] == "focus":
            focus.speak() or offer_break(panel)
        elif said["what"] == "thoughts":
            show_thoughts()
        elif said["what"] == "list":
            show_list()
        elif said["what"] == "reminder":
            show_waiting()
        elif said["what"] == "friends":
            open_window("friends")
            friends.open_news()

    def announce_focus(minutes):
        said["what"] = "focus"
        tray.showMessage("Time's up, well done!", f"You focused for {minutes} minutes."
                         + (f" {title_of(focus.pet)} has something for you." if focus.pet else ""), icon, 10_000)

    def show_thoughts():
        activate_app()
        hub.show_thoughts()

    def note_thoughts(n):
        said["what"] = "thoughts"
        tray.showMessage("Desktop Pets", f"I kept {n_thoughts(n)} for you. Click here to see.", icon, 10_000)
    last_word.notify, last_word.show, last_word.note = announce_focus, show_thoughts, note_thoughts

    def note_list(words):
        said["what"] = "list"
        tray.showMessage("Desktop Pets", words, icon, 10_000)
    panel.list_pet.note = note_list
    last_word.offer = lambda *words_and_treasure: offer_break(panel, *words_and_treasure)

    def note_reminder(text):
        note_list(text)
        said["what"] = "reminder"
    panel.teller = teller = Teller(reminders, shop, focus, exercises, rough)
    teller.busy = lambda: focus.busy() or app.activePopupWidget() is not None
    teller.show, teller.note = show_waiting, note_reminder
    sat = {"at": time.monotonic()}  # when a pet last sat down by a note

    def company():
        """Now and then, a pet that passes by a note sits down beside it for a moment."""
        if time.monotonic() - sat["at"] < BY_A_NOTE or shop.quiet or shop.less_motion or teller.busy():
            return
        for pet in shop.on_screen():
            life = stage.life(pet)
            if not (life.held or life.airborne or life.exercising() or life.ball) and beside(
                    (life.x - life.sw / 2, life.y - life.sh, life.sw, life.sh), board.boxes()):
                sat["at"] = time.monotonic()
                stage.perform(pet, "listen")
                return

    def look_around():
        if screen_hidden():
            return  # nobody to tell: the time without a tick says that they were away
        follow_time_zone()
        if not focus.state and not teller.busy():  # left behind by a quit during a focus, or by a break that ended in an exercise
            last_word.give_back()
        teller.tick(time.time())
        company()
        for w in board.windows.values():
            put_on_top(w)
    panel.look_around = QTimer(app, interval=5000)
    panel.look_around.timeout.connect(look_around)
    panel.look_around.start()
    updates.announce = announce_update
    tray.messageClicked.connect(clicked)
    updates.start()

    if friends := hub.page.get("friends"):  # what friends share, and who asks to be one
        def announce_friends(title, text):
            said["what"] = "friends"
            tray.showMessage(title, text, icon, 10_000)

        def waiting(n, new):
            news["n"] = new
            sign()
            hub.nav_button("friends").set_count(n)
        friends.announce, friends.on_waiting = announce_friends, waiting
        friends.start_watching()

    def app_state(state):  # clicking another app (or Cmd-Tab) closes the shop like any menu
        if state != Qt.ApplicationActive:
            for w in QApplication.topLevelWidgets():
                if (isinstance(w, ShopCard) or w is getattr(panel, "on_pet", None)) and w.isVisible():
                    w.close()
            panel.hide()
    app.applicationStateChanged.connect(app_state)
    return tray, panel


class App(QApplication):
    """Holds what the user asked for from outside (a pet file, or just the window) until the window exists."""

    def __init__(self, args):
        super().__init__(args)
        self.hub = None
        self.leaving = False
        self.path = pet_file.in_args(args[1:])
        self.was = None
        self.applicationStateChanged.connect(self.state_changed)

    def state_changed(self, state):
        """macOS: opening the app while it runs starts no second copy (listen_for_copies hears nothing). Qt tells only
        by saying "active" again when the app already is; a click on the menu-bar icon says it once."""
        if state == self.was == Qt.ApplicationActive:
            self.show_window()
        self.was = state

    def event(self, e):
        if e.type() == QEvent.Quit:  # Qt now closes every window by itself, which isn't the user closing one
            self.leaving = True
        if e.type() == QEvent.FileOpen:  # macOS: a file double-clicked in the Finder, whether the app was running or not
            if pet_file.is_pet_file(e.file()):
                self.show_window(e.file())
            return True
        return super().event(e)

    def show_window(self, path=""):
        if not self.hub:
            self.path = path or self.path
            return
        activate_app()  # or a menu-bar app's window may open behind the others
        self.hub.present()
        if path:
            self.hub.open_file(path)


def main():
    if IS_WIN:
        try:  # crisp on high-DPI screens, own taskbar identity
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("DesktopPets")
        except Exception:
            pass
    autostart.keep_up()
    QApplication.setOrganizationName("DesktopPets")
    QApplication.setApplicationName("DesktopPets")
    app = App(sys.argv)
    app.setWindowIcon(QIcon(str(APP_ICON)))  # every window and the taskbar
    hide_dock_icon()
    app.setQuitOnLastWindowClosed(False)
    if tell_running_copy(path=app.path):  # already running: that copy shows its window, this one leaves
        sys.exit(0)
    # before the slow part: several files opened at once start several copies
    server = listen_for_copies(app.show_window)  # noqa: F841 (kept alive until exit)
    tray, panel = build_tray(app)
    app.hub = panel.hub
    if app.path or autostart.BACKGROUND not in sys.argv:  # opened by hand (Start menu, search, double-click)
        app.show_window(app.path)
    sys.exit(app.exec())


INSTANCE = "DesktopPets-" + (os.environ.get("USERNAME") or os.environ.get("USER") or "user")


def tell_running_copy(name=INSTANCE, path=""):
    """True if a copy is already running: it has been asked to show its window, and to open the pet file at `path`."""
    sock = QLocalSocket()
    sock.connectToServer(name)
    if not sock.waitForConnected(500):
        return False
    sock.write(pet_file.ask(path))
    sock.flush()
    sock.waitForBytesWritten(5000)  # Windows: until the other copy, maybe still starting, reads it
    sock.disconnectFromServer()
    return True


def listen_for_copies(show, name=INSTANCE):
    """Opening the app again while it runs calls show(pet file or "") here, like any normal app."""
    QLocalServer.removeServer(name)  # a crashed copy's leftover socket file (macOS)
    server = QLocalServer()

    def hear(conn):
        said = bytearray()

        def read():
            said.extend(conn.readAll().data())
            if len(said) > pet_file.MAX_ASK:
                conn.abort()

        def done():  # a copy says one thing, then leaves
            if conn.bytesAvailable():
                said.extend(conn.readAll().data())
            conn.deleteLater()
            show(pet_file.asked(bytes(said)))
        conn.readyRead.connect(read)
        conn.disconnected.connect(done)

    def accept():
        while server.hasPendingConnections():
            hear(server.nextPendingConnection())
    server.newConnection.connect(accept)
    server.listen(name)
    return server


if __name__ == "__main__":
    main()
