"""Desktop Pets: little animals that live on your screen.

Each pet walks, runs, jumps, sits, plays, stretches, naps on the taskbar and chases
your mouse. Click it, pet it (hover), or pick it up and drop it.
Click the menu-bar (tray) icon for the pet shop: let pets out, add, rename or remove them.
To add a pet by hand, put a 6x8 sprite sheet at assets/pets/<family>/<name>/sheet.webp (see extract_frames.py).

Run:  pythonw src/pets.py      (Windows, no console)
      python  src/pets.py      (any OS)
"""
import os
import random
import sys
import threading
from pathlib import Path

from PySide6.QtCore import (QElapsedTimer, QEvent, QFile, QPoint, QPointF, QRectF, QSettings, QSize, QStandardPaths,
                            Qt, QTimer)
from PySide6.QtGui import (QColor, QCursor, QFont, QFontMetrics, QGuiApplication, QIcon, QPainter,
                           QPainterPath, QPen, QPixmap, QRadialGradient, QTransform)
from PySide6.QtWidgets import (QAbstractButton, QApplication, QButtonGroup, QComboBox, QFileDialog, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMenu, QSystemTrayIcon, QToolButton, QToolTip,
                               QVBoxLayout, QWidget)

import catalogue
from catalogue import BadSheet, Catalogue, CatalogueError, clean_name, say, title_of
from hub import Hub, remove_pet, rename_pet
from pet_life import Command, Configure, PetLife, PointerDown, PointerMove, PointerUp, Rect, World
from shop import Shop

FROZEN = getattr(sys, "frozen", False)
BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))  # repo root, or bundled files (read-only when frozen)
ASSETS = BASE / "assets"
IS_WIN = sys.platform.startswith("win")

SIZES = {"Tiny": 0.35, "Small": 0.45, "Medium": 0.6, "Large": 0.8}


def qt_rect(g):
    return Rect(g.left(), g.top(), g.right(), g.bottom() + 1)


class Ticker:
    """One clock for every pet window. One World snapshot per tick; full rate while the cursor or any
    pet moves, a slow rate otherwise. Pets repaint only when their Frame changes."""

    FAST_MS, SLOW_MS = 16, 66
    CURSOR_GRACE = 1.0  # s at full rate after the cursor stops: curiosity's speed estimate settles

    def __init__(self):
        self.pets = []
        self.timer = QTimer()
        self.timer.timeout.connect(self.tick)
        self.clock = QElapsedTimer()
        self.screens = None  # cached; dropped when screens come, go or change
        self.cursor = None
        self.still = 0.0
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
            self.timer.start(self.FAST_MS)

    def remove(self, pet):
        self.pets.remove(pet)
        if not self.pets:
            self.timer.stop()

    def tick(self):
        dt = self.clock.restart() / 1000.0
        w = self.world()
        self.still = 0.0 if w.cursor != self.cursor else self.still + dt
        self.cursor = w.cursor
        fast = self.still < self.CURSOR_GRACE
        for p in list(self.pets):
            fast = p.tick(dt, w) or fast
        self.timer.setInterval(self.FAST_MS if fast else self.SLOW_MS)


TICKER = None


def ticker():
    global TICKER
    if TICKER is None:
        TICKER = Ticker()
    return TICKER


class Pet(QWidget):
    """A pet's window on screen: draws what its PetLife decides. Interface used by the shop: Pet(name, size,
    chase, frame) where frame(anim, i) gives a frame's path, set_size, set_chase, perform(action) with an
    INTERACTIONS action, place, dispose.
    Preferences are saved by the shop, never here."""

    def __init__(self, name, size, chase, frame):
        super().__init__(None)
        flags = (Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                 | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setFocusPolicy(Qt.NoFocus)
        self.setWindowTitle(f"Desktop Pet - {name}")

        self.raw = {(a, i): QPixmap(str(frame(a, i)))  # frame(anim, i) -> path, from the catalogue
                    for a in catalogue.ANIMS for i in range(catalogue.FRAMES)}
        self.cache = {}
        self.cache_key = None  # (size, pixel density) the cached sprites were scaled for
        self.pfont = QFont("Segoe UI Symbol" if IS_WIN else "Helvetica", -1, QFont.Bold)  # particle glyphs
        idle = self.raw[("idle", 0)]
        w = ticker().world()
        self.life = PetLife((idle.width(), idle.height()), w, size=size, chase=chase, rng=random.Random())
        self.frame = None
        self.apply(self.life.advance(0.0, w))
        self.topmost_t = 0.0
        ticker().add(self)

    # ------------------------------------------------------------ the shop's interface
    def set_size(self, scale):
        self.apply(self.life.handle(Configure(size=scale), ticker().world()))

    def set_chase(self, on):
        self.life.handle(Configure(chase=on), ticker().world())

    def perform(self, action):
        """One of the shop's interactions: "call", "treat", "play" or "nap"."""
        self.apply(self.life.handle(Command(action), ticker().world()))

    def place(self):
        self.move(*self.frame.window[:2])

    def dispose(self):
        ticker().remove(self)
        self.close()
        self.deleteLater()

    # ------------------------------------------------------------ loop
    def tick(self, dt, world):
        """Called by the ticker; returns whether this pet wants the full rate."""
        if not self.isVisible():
            return False
        self.apply(self.life.advance(dt, world))
        self.keep_on_top(dt)
        return self.life.wants_fast()

    def apply(self, frame):
        old, self.frame = self.frame, frame
        if frame == old:
            return
        x, y, w, h = frame.window
        if old is None or old.window[2:] != (w, h):
            self.setFixedSize(w, h)
        if old is None or old.window[:2] != (x, y):
            self.move(x, y)
        if old is None or (old.sprite, old.facing, old.particles, old.window[2:]) != \
                (frame.sprite, frame.facing, frame.particles, (w, h)):
            self.update()

    def keep_on_top(self, dt):
        # Windows sometimes drops a topmost tool window behind the taskbar; re-assert it.
        self.topmost_t += dt
        if not IS_WIN or self.topmost_t < 2.0:
            return
        self.topmost_t = 0
        try:
            import ctypes
            ctypes.windll.user32.SetWindowPos(int(self.winId()), -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
        except Exception:
            pass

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
        qp.drawPixmap(0, self.life.margin, self.pixmap(f.sprite, f.facing))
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


# ---------------------------------------------------------------- Windows autostart
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def autostart_command():
    if FROZEN:
        return f'"{sys.executable}"'
    exe = sys.executable
    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    if os.path.exists(pyw):
        exe = pyw
    return f'"{exe}" "{os.path.abspath(__file__)}"'


def autostart_enabled():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, "DesktopPets")
            return True
    except OSError:
        return False


def set_autostart(on):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, "DesktopPets", 0, winreg.REG_SZ, autostart_command())
        else:
            try:
                winreg.DeleteValue(k, "DesktopPets")
            except OSError:
                pass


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
    """A pet family's spot on the shelf (or the empty new-pet box), price tag below.
    A family with several variants gets a small arrow in the corner of its tag that opens the variant picker."""

    def __init__(self, family=None):
        super().__init__(title_of(family) if family else "New pet", CARD_W, CARD_H,
                         tip="Click: let out / bring home · Right-click: rename or remove" if family
                         else "Add a pet from a sprite sheet (6 columns x 8 rows)")
        self.family = family
        self.variants = 0  # how many pets the family has
        self.out = 0       # how many of them are on screen
        self.on_open = None
        self.frame = QPixmap()

    def lit(self):
        return 190 if self.out else 150 if self.isDown() else 90 if self.underMouse() else 0

    def tag_rect(self):
        return QRectF((self.width() - TAG_W) / 2, PET_H + SHELF + 6, TAG_W, TAG_H)

    def arrow(self):
        """Hit area of the variants arrow in the tag's right corner (a little larger than it looks)."""
        if self.variants < 2:
            return None
        t = self.tag_rect()
        return QRectF(t.right() - 16, t.top() - 3, 20, t.height() + 6)

    def on_arrow(self, pos):
        r = self.arrow()
        return r is not None and r.contains(QPointF(pos))

    def hitButton(self, pos):
        return super().hitButton(pos) and not self.on_arrow(pos)  # the arrow opens the picker instead

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.on_arrow(e.position()) and self.on_open:
            self.on_open()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        self.update()  # arrow hover
        super().mouseMoveEvent(e)

    def event(self, e):
        if e.type() == QEvent.ToolTip and self.on_arrow(e.pos()):
            QToolTip.showText(e.globalPos(), f"{self.variants} variants", self)
            return True
        return super().event(e)

    def paintEvent(self, _):
        qp = self.painter()
        w = self.width()
        draw_glow(qp, QRectF(0, 0, w, PET_H + 4), self.lit())
        if self.family is None:  # an open "new arrival" box waiting for a pet
            cx, top = w / 2, PET_H - 24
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
            qp.setBrush(QColor(224, 116, 72) if self.underMouse() or self.isDown() else QColor(232, 136, 84))
            qp.setPen(QPen(QColor(255, 250, 240), 2))
            qp.drawEllipse(badge, 9, 9)
            qp.setPen(QPen(QColor(255, 250, 240), 2.4, Qt.SolidLine, Qt.RoundCap))
            qp.drawLine(QPointF(badge.x() - 4.5, badge.y()), QPointF(badge.x() + 4.5, badge.y()))
            qp.drawLine(QPointF(badge.x(), badge.y() - 4.5), QPointF(badge.x(), badge.y() + 4.5))
        elif not self.frame.isNull():
            pm = self.frame
            dpr = pm.devicePixelRatio()
            pw, ph = pm.width() / dpr, pm.height() / dpr
            qp.drawPixmap(QRectF((w - pw) / 2, PET_H - ph + 2, pw, ph), pm, QRectF(pm.rect()))
        tag = self.tag_rect()
        qp.setPen(QPen(QColor(150, 110, 70), 1))
        qp.drawLine(QPointF(w / 2, PET_H + SHELF - 1), QPointF(w / 2, tag.top()))
        hot = self.underMouse() and self.on_arrow(self.mapFromGlobal(QCursor.pos()))
        draw_tag(qp, tag, self.text(), self.out > 0, hover=self.underMouse() and not hot)
        if self.arrow() is not None:  # small chevron in the tag's corner: this pet has variants
            cx, cy = tag.right() - 8, tag.center().y() + 0.5
            qp.setPen(QPen(INK if hot else INK_SOFT, 1.6 if hot else 1.3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            qp.setBrush(Qt.NoBrush)
            qp.drawPolyline([QPointF(cx - 3, cy - 1.5), QPointF(cx, cy + 1.5), QPointF(cx + 3, cy - 1.5)])


class PegItem(ShopButton):
    """A toy on the pegboard, with its tag."""

    def __init__(self, emoji, label, checkable=False, tip=""):
        super().__init__(label, CARD_W, 72, checkable, tip)
        self.emoji = emoji

    def paintEvent(self, _):
        qp = self.painter()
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


def nsapp_send(selector, arg, argtype, restype=None):
    """[NSApp selector arg] through libobjc (macOS only); argtype/restype are the ctypes of the arg and result."""
    import ctypes
    import ctypes.util
    objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
    objc.objc_getClass.restype = objc.sel_registerName.restype = ctypes.c_void_p
    objc.objc_getClass.argtypes = objc.sel_registerName.argtypes = [ctypes.c_char_p]
    send = objc.objc_msgSend
    send.restype = ctypes.c_void_p
    send.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    nsapp = send(objc.objc_getClass(b"NSApplication"), objc.sel_registerName(b"sharedApplication"))
    send.restype = restype
    send.argtypes = [ctypes.c_void_p, ctypes.c_void_p, argtype]
    return send(nsapp, objc.sel_registerName(selector), arg)


def activate_app():
    """A click on the menu-bar icon doesn't make the app active on macOS, so typing and Esc would go to
    whatever app was in front. Make it active (NSApp activateIgnoringOtherApps:YES)."""
    if sys.platform != "darwin":
        return
    import ctypes
    nsapp_send(b"activateIgnoringOtherApps:", True, ctypes.c_bool)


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
            col.addWidget(QLabel(sub, objectName="cardSub"))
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

    def __init__(self, panel, family, variant=None):
        super().__init__(panel)
        fam = panel.shop.family(family)
        self.panel, self.variant = panel, variant or fam.lead
        name = title_of(self.variant)
        self.header(panel.sprites(self.variant)[0][0], name,
                    f"{title_of(family)} family" if len(fam.variants) > 1 else None)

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
        err = self.panel.rename_pet(self.variant, self.edit.text())
        if err:
            self.error.setText(err)
            self.error.show()
            self.adjustSize()
        else:
            self.close()

    def remove_clicked(self):
        if not self.remove.property("armed"):  # first click only arms it
            self.remove.setProperty("armed", True)
            self.remove.setText(f"Click again to remove {title_of(self.variant)}")
            self.remove.style().unpolish(self.remove)
            self.remove.style().polish(self.remove)
            self.adjustSize()
            return
        self.close()
        self.panel.remove_pet(self.variant)


class VariantTile(ShopButton):
    """One variant in the picker: walking while out, sitting faded while home."""

    def __init__(self, name):
        super().__init__(title_of(name), 70, 78, tip="Click: let out / bring home · Right-click: rename or remove")
        self.pet_name = name
        self.out = False
        self.frame = QPixmap()

    def lit(self):
        return 190 if self.out else 150 if self.isDown() else 90 if self.underMouse() else 0

    def paintEvent(self, _):
        qp = self.painter()
        w = self.width()
        draw_glow(qp, QRectF(2, 0, w - 4, 50), self.lit())
        pm = self.frame
        if not pm.isNull():
            dpr = pm.devicePixelRatio()
            pw, ph = pm.width() / dpr, pm.height() / dpr
            qp.drawPixmap(QRectF((w - pw) / 2, 50 - ph, pw, ph), pm, QRectF(pm.rect()))
        draw_tag(qp, QRectF((w - 64) / 2, 56, 64, TAG_H), self.text(), self.out, hover=self.underMouse())


class VariantPicker(ShopCard):
    """Opens from a family's "variants" pill: every variant can be let out or brought home on its own."""

    PER_ROW = 4

    def __init__(self, panel, family):
        super().__init__(panel)
        self.shop, self.family = panel.shop, family
        variants = self.shop.family(family).variants
        self.header(None, f"{title_of(family)} family", f"{len(variants)} variants · let out as many as you like")
        grid = QGridLayout()
        grid.setSpacing(4)
        self.tiles = []
        for i, name in enumerate(variants):
            t = VariantTile(name)
            t.frames = ([panel.sprite(name, "walk", k, height=40) for k in range(6)],
                        panel.sprite(name, "sit", 5, faded=True, height=40))
            t.clicked.connect(lambda _=False, name=name: self.shop.toggle(family, name))
            t.setContextMenuPolicy(Qt.CustomContextMenu)
            t.customContextMenuRequested.connect(
                lambda pos, t=t: (self.close(), panel.pet_menu(family, t.mapToGlobal(pos), t.pet_name)))
            grid.addWidget(t, i // self.PER_ROW, i % self.PER_ROW)
            self.tiles.append(t)
        self.lay.addLayout(grid)
        row = QHBoxLayout()
        row.addStretch()
        for i, (text, on) in enumerate((("All out", True), ("All home", False))):
            if i:
                row.addWidget(QLabel("·", objectName="dot"))
            link = QToolButton(objectName="link", text=text)
            link.setCursor(Qt.PointingHandCursor)
            link.clicked.connect(lambda _=False, on=on: self.shop.set_family(family, on))
            row.addWidget(link)
        self.lay.addLayout(row)
        self.i = 0
        self.unsubscribe = self.shop.subscribe(self.restock)
        self.restock()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.animate)
        self.timer.start(110)

    def restock(self):
        fam = self.shop.family(self.family)
        if fam is None or {t.pet_name for t in self.tiles} != set(fam.variants):
            self.close()  # the family changed under it
            return
        for t in self.tiles:
            t.out = t.pet_name in fam.out
        self.animate(advance=False)

    def animate(self, advance=True):
        if advance:
            self.i = (self.i + 1) % 6
        for t in self.tiles:
            walk, still = t.frames
            t.frame = walk[self.i] if t.out else still
            t.update()

    def closeEvent(self, e):
        self.timer.stop()
        self.unsubscribe()
        super().closeEvent(e)


class NewPetCard(ShopCard):
    """After choosing a sheet: watch the new pet walk, name it, maybe group it with a family."""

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
        self.lay.addWidget(QLabel("FAMILY  ·  optional", objectName="field"))
        self.family = QComboBox(editable=True)  # pick one you have, or type a new one
        self.family.setInsertPolicy(QComboBox.NoInsert)
        self.families = {title_of(f.name).lower(): f.name for f in panel.shop.families()}
        for f in panel.shop.families():
            self.family.addItem(title_of(f.name), f.name)
        self.family.setCurrentIndex(-1)
        self.family.setEditText("")
        self.family.lineEdit().setPlaceholderText("e.g. Dog, Pokémon…")
        self.family.lineEdit().returnPressed.connect(self.add)
        self.lay.addWidget(self.family)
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
            self.draft = self.catalogue.unpack(sheet)
        except BadSheet as e:
            self.failure = e

    def step(self):
        if not self.walk:
            if self.worker.is_alive():
                return
            if self.failure is not None:
                where = self.geometry().center()
                self.close()
                notice("That sheet didn't work", f"Couldn't cut frames from it: {self.failure.reason}\n\n"
                       "A sheet needs 6 columns x 8 rows: idle, walk, run, sit, sleep, jump, play, stretch.",
                       where, self.panel)
                return
            self.walk = [self.panel.sprite(self.draft, "walk", k) for k in range(6)]
            if not self.edit.isModified():
                self.edit.setText(title_of(self.draft.suggested_name))
                self.edit.selectAll()
            self.sub.setText("Give it a name")
            self.add_btn.setEnabled(True)
        self.i = (self.i + 1) % len(self.walk)
        self.pic.setPixmap(self.walk[self.i])

    def add(self):
        if not self.walk:
            return  # still unpacking
        typed = self.family.currentText().strip()
        family = self.families.get(typed.lower()) or clean_name(typed) or None  # existing, new, or none
        try:
            entry = self.catalogue.adopt(self.draft, self.edit.text(), family)
        except CatalogueError as e:
            self.error.setText(say(e))
            self.error.show()
            self.adjustSize()
            return
        self.draft = None
        self.close()
        self.panel.shop.add(entry.name, entry.family)

    def closeEvent(self, e):
        self.timer.stop()
        self.worker.join()
        if self.draft:  # cancelled: drop the new arrival
            self.catalogue.discard(self.draft)
            self.draft = None
        super().closeEvent(e)


class PetsPanel(QWidget):
    """Pet-shop panel under the menu-bar icon. Stays open until Esc or a click outside.
    Shows the Shop; every click is a Shop command, and the shelf re-reads the Shop when it changes."""

    def __init__(self, shop, catalogue):
        super().__init__(None, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(PANEL_CSS)
        self.shop, self.catalogue = shop, catalogue
        self.closed_at = -1e9
        self.clock = QElapsedTimer()
        self.clock.start()

        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, AWNING + 16, 14, 14)
        lay.setSpacing(6)

        self.sign = QLabel("🐾 Pet Shop", objectName="sign")
        lay.addWidget(self.sign, alignment=Qt.AlignHCenter)
        lay.addSpacing(6)

        # pets on shelves: walking while out on screen, sitting faded while home
        self.cards = {}    # family -> its spot on the shelf
        self.looks = {}    # pet -> (walk frames, faded still), loaded on first use
        self.frame_i = 0
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(4)
        self.grid.setVerticalSpacing(2)
        self.new_slot = PetCard()
        self.new_slot.clicked.connect(self.new_pet)
        lay.addLayout(self.grid)
        row = QHBoxLayout()
        row.setSpacing(4)
        row.addStretch()
        self.open_window = None  # set by build_tray: shows the Desktop Pets window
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
        lay.addWidget(QLabel("INTERACTIONS", objectName="section"))
        self.pegs = QGridLayout()
        self.pegs.setContentsMargins(0, 4, 0, 4)
        self.pegs.setHorizontalSpacing(4)
        for i, (emoji, label, action) in enumerate(INTERACTIONS):
            if action == "chase":
                b = PegItem(emoji, label, checkable=True, tip="Pets run after your mouse when you wave it")
                b.setChecked(shop.chase)
                b.toggled.connect(shop.set_chase)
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
            b.setChecked(abs(shop.size - sc) < 1e-3)
            b.clicked.connect(lambda _=False, sc=sc: shop.set_size(sc))
            self.sizes.addButton(b)
            row.addStretch()
            row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)

        if IS_WIN:
            auto = QToolButton(objectName="small", text="Start with Windows", checkable=True)
            auto.setChecked(autostart_enabled())
            auto.toggled.connect(set_autostart)
            lay.addWidget(auto)

        self.restock()
        shop.subscribe(self.restock)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.animate)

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

    def restock(self):
        """The Shop changed: add or drop spots if its families did, then redraw."""
        self.families = self.shop.families()
        self.looks = {p: v for p, v in self.looks.items() if p in self.shop.names()}
        names = [f.name for f in self.families]
        if names != list(self.cards):
            for fam in set(self.cards) - set(names):
                card = self.cards.pop(fam)
                self.grid.removeWidget(card)
                card.deleteLater()
            self.cards = {fam: self.cards.get(fam) or self.make_card(fam) for fam in names}
            items = list(self.cards.values()) + [self.new_slot]
            for w in items:
                self.grid.removeWidget(w)
            for i, w in enumerate(items):
                self.grid.addWidget(w, i // PER_ROW, i % PER_ROW, Qt.AlignTop)
            self.adjustSize()
            self.update()
        self.animate(advance=False)

    def make_card(self, fam):
        card = PetCard(fam)
        card.clicked.connect(lambda: self.shop.toggle(fam))
        card.on_open = lambda: self.open_variants(fam)
        card.setContextMenuPolicy(Qt.CustomContextMenu)
        card.customContextMenuRequested.connect(lambda pos: self.pet_menu(fam, card.mapToGlobal(pos)))
        return card

    def open_variants(self, fam):
        card = self.cards[fam]
        VariantPicker(self, fam).show_at(card.mapToGlobal(QPoint(card.width() // 2, card.height() + 4))
                                         - QPoint(150, 0))

    def to_window(self):
        self.hide()
        if self.open_window:
            self.open_window()

    # managing pets
    def pet_menu(self, fam, pos, variant=None):
        self.menu = PetMenu(self, fam, variant)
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
        path, _ = QFileDialog.getOpenFileName(None, "Choose a sprite sheet (6 columns x 8 rows)", str(Path.home()),
                                              "Images (*.png *.webp *.jpg *.jpeg)")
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
        for f in self.families:
            card = self.cards[f.name]
            card.variants, card.out = len(f.variants), len(f.out)
            walk, still = self.sprites(f.shown)
            card.frame = walk[self.frame_i] if f.out else still
            card.update()

    def paintEvent(self, _):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.Antialiasing)
        body = QPainterPath()
        body.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 16, 16)
        qp.fillPath(body, QColor(255, 244, 222, 250))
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
        left = self.layout().contentsMargins().left() - 4
        right = self.width() - left
        qp.setPen(Qt.NoPen)
        # wooden shelves under the pets
        for y in sorted({c.geometry().top() + PET_H for c in self.findChildren(PetCard)}):
            qp.setBrush(WOOD_DARK)
            qp.drawRoundedRect(QRectF(left, y, right - left, SHELF), 2, 2)
            qp.setBrush(WOOD)
            qp.drawRoundedRect(QRectF(left, y, right - left, SHELF - 2), 2, 2)
            for bx in (left + 10, right - 16):  # brackets
                qp.setBrush(WOOD_DARK)
                qp.drawPolygon([QPointF(bx, y + SHELF), QPointF(bx + 6, y + SHELF), QPointF(bx, y + SHELF + 7)])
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
        self.adjustSize()
        scr = QGuiApplication.screenAt(anchor.center()) or QGuiApplication.primaryScreen()
        g = scr.availableGeometry()
        x = min(max(g.left() + 8, anchor.center().x() - self.width() // 2), g.right() - self.width() - 8)
        y = anchor.bottom() + 6 if anchor.center().y() < g.center().y() else anchor.top() - self.height() - 6
        self.move(x, max(g.top() + 4, y))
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
        self.closed_at = self.clock.elapsed()
        super().hideEvent(e)


def pets_root():
    """The repo's assets/pets/ from source. Frozen, the bundle is read-only and replaced by every rebuild, so pets live
    in the user's app-data folder, seeded from the bundle (needs the app's organization/application names)."""
    if not FROZEN:
        return ASSETS / "pets"
    root = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)) / "pets"
    catalogue.seed(ASSETS / "pets", root)
    return root


class QtStage:
    """The Shop's Stage: a Pet window for each pet that is out."""

    def __init__(self, stock):
        self.stock = stock
        self.windows = {}  # pet -> (window, size, chase)

    def let_out(self, pet, size, chase):
        w = Pet(pet, size, chase, lambda a, i: self.stock.frame(pet, a, i))
        w.place()
        w.show()
        self.windows[pet] = (w, size, chase)

    def bring_home(self, pet):
        self.windows.pop(pet)[0].dispose()

    def configure(self, pet, size, chase):
        w, was_size, was_chase = self.windows[pet]
        if size != was_size:
            w.set_size(size)
        if chase != was_chase:
            w.set_chase(chase)
        self.windows[pet] = (w, size, chase)

    def perform(self, pet, action):
        self.windows[pet][0].perform(action)

    def rename(self, old, new):
        self.windows[new] = self.windows.pop(old)


def build_tray(app, root=None):
    stock = Catalogue(root or pets_root(), lambda p: QFile.moveToTrash(str(p)))
    # QSettings: scope from the app's organization/application names (set in main)
    shop = Shop([(e.name, e.family) for e in stock.pets()], QSettings(), QtStage(stock))
    panel = PetsPanel(shop, stock)

    face = (shop.out() or shop.names())[:1]  # an empty shop still gets an icon
    icon = QIcon(str(stock.frame(face[0], "sit", 5))) if face else QIcon(emoji_pixmap("🐾", 64, 48))
    tray = QSystemTrayIcon(icon, app)
    tray.setToolTip("Desktop Pets")
    hub = Hub(shop, stock, SIZES, quit=app.quit, icon=icon,
              autostart=(autostart_enabled, set_autostart) if IS_WIN else None)
    panel.hub = hub
    panel.open_window = hub.present

    def open_panel(reason):
        if IS_WIN:  # Windows: the window, steadier than a pop-up; right-click gets the tray menu
            if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
                hub.present()
            return
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.Context):
            r = tray.geometry()
            if r.isEmpty():
                r = QRectF(QCursor.pos(), QSize(1, 1)).toRect()
            panel.popup_at(r)
    tray.activated.connect(open_panel)
    if IS_WIN:
        menu = QMenu()
        menu.addAction("Open Desktop Pets", hub.present)
        menu.addSeparator()
        menu.addAction("Everyone out", lambda: shop.set_all(True))
        menu.addAction("All home", lambda: shop.set_all(False))
        menu.addSeparator()
        menu.addAction("Quit", app.quit)
        tray.setContextMenu(menu)
        hub.tray_menu = menu  # keep it alive
    tray.show()

    def app_state(state):  # clicking another app (or Cmd-Tab) closes the shop like any menu
        if state != Qt.ApplicationActive:
            for w in QApplication.topLevelWidgets():
                if isinstance(w, ShopCard) and w.isVisible():
                    w.close()
            panel.hide()
    app.applicationStateChanged.connect(app_state)
    return tray, panel


def main():
    if IS_WIN:
        try:  # crisp on high-DPI screens, own taskbar identity
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("DesktopPets")
        except Exception:
            pass
        if autostart_enabled():
            set_autostart(True)  # keep the login entry pointing at this copy, wherever it now lives
    QApplication.setOrganizationName("DesktopPets")
    QApplication.setApplicationName("DesktopPets")
    app = QApplication(sys.argv)
    hide_dock_icon()
    app.setQuitOnLastWindowClosed(False)
    keep = build_tray(app)  # keep references alive
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
