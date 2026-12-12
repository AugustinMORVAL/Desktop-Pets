"""Desktop Pets: little animals that live on your screen.

Each pet walks, runs, jumps, sits, plays, stretches, naps on the taskbar and chases
your mouse. Click it, pet it (hover), or pick it up and drop it.
Right-click the tray icon to add or remove pets and for options.
To add a pet, put a 6x8 sprite sheet at pets/<name>/sheet.webp (see extract_frames.py).

Run:  pythonw pets.py      (Windows, no console)
      python  pets.py      (any OS)
"""
import json
import math
import os
import random
import re
import shutil
import sys
import threading
import unicodedata
from pathlib import Path

from PySide6.QtCore import (QElapsedTimer, QEvent, QFile, QPoint, QPointF, QRectF, QSettings, QSize, QStandardPaths,
                            Qt, QTimer)
from PySide6.QtGui import (QColor, QCursor, QFont, QFontMetrics, QGuiApplication, QIcon, QPainter,
                           QPainterPath, QPen, QPixmap, QRadialGradient, QTransform)
from PySide6.QtWidgets import (QAbstractButton, QApplication, QButtonGroup, QComboBox, QFileDialog, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QSizePolicy, QSystemTrayIcon, QToolButton, QToolTip,
                               QVBoxLayout, QWidget)

import catalogue

FROZEN = getattr(sys, "frozen", False)
BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))  # bundled files (read-only when frozen)
PETS_DIR = BASE / "pets"  # the pets root in use: build_tray moves it to app data in the frozen build
ANIMS = ["idle", "walk", "run", "sit", "sleep", "jump", "play", "stretch"]
IS_WIN = sys.platform.startswith("win")

SIZES = {"Tiny": 0.35, "Small": 0.45, "Medium": 0.6, "Large": 0.8}
REF_H = 200  # sheets differ in resolution; sizes are relative to a frame this tall

# Speeds are in source-sprite pixels per second; multiplied by the display scale.
WALK = 120
RUN = 430
GRAVITY = 2600
TICK_MS = 16


class Step:
    """One piece of animation: a frame sequence, optionally moving the cat.

    frames: ints (indexes into `anim`) or (anim, index) tuples to mix rows.
    Without duration/until the sequence plays `loops` times; otherwise it loops
    until the duration passes or `until()` is true.
    """

    def __init__(self, anim, frames, fps=8, loops=1, duration=None, speed=0.0,
                 until=None, on_start=None, on_tick=None, on_end=None,
                 posture=None, interruptible=True, on_wall="stop", max_time=20.0):
        self.anim = anim
        self.frames = list(frames)
        self.fps = fps
        self.loops = loops
        self.duration = duration
        self.speed = speed
        self.until = until
        self.on_start = on_start
        self.on_tick = on_tick
        self.on_end = on_end
        self.posture = posture
        self.interruptible = interruptible
        self.on_wall = on_wall
        self.max_time = max_time
        self.elapsed = 0.0


class Pet(QWidget):
    """A pet's window on screen. Interface used by the shop: Pet(name, size, chase), set_size, set_chase,
    perform(action) with an INTERACTIONS action, dispose(). Preferences are saved by the shop, never here."""

    def __init__(self, name, size, chase):
        super().__init__(None)
        flags = (Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                 | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setFocusPolicy(Qt.NoFocus)
        self.setWindowTitle(f"Desktop Pet - {name}")

        self.size_scale = size  # not `size`: that would hide QWidget.size()
        self.chase_enabled = chase

        self.raw = {}
        for a in ANIMS:
            for i in range(6):
                self.raw[(a, i)] = QPixmap(str(PETS_DIR / name / "frames" / f"{a}_{i}.png"))
        self.src_w = self.raw[("idle", 0)].width()
        self.src_h = self.raw[("idle", 0)].height()
        self.cache = {}
        self.cache_dpr = None  # pixel density the cached sprites were scaled for
        self.pfont = QFont("Segoe UI Symbol" if IS_WIN else "Helvetica", -1, QFont.Bold)  # particle glyphs
        self.build_sizes()

        # world state (x = centre of the cat, y = where its feet touch)
        geo = QGuiApplication.primaryScreen().availableGeometry()
        self.x = random.uniform(geo.left() + 200, geo.right() - 200)
        self.y = geo.top() + self.sh + self.margin
        self.vx = self.vy = 0.0
        self.airborne = True  # drops in from the top on launch
        self.facing = random.choice((-1, 1))
        self.posture = "stand"
        self.plan = "stand"  # posture the cat will be in once the steps planned so far have run
        self.energy = random.uniform(70, 100)
        self.hit_wall = False

        self.queue = []
        self.step = None
        self.frame_t = 0.0
        self.fi = 0
        self.cur = ("jump", 3)
        self.override = None

        self.held = False
        self.press_pos = None
        self.grab_offset = QPoint()
        self.drag_v = [0.0, 0.0]
        self.clicks = []

        self.last_cursor = QCursor.pos()
        self.cursor_speed = 0.0
        self.interest = 0.0
        self.chase_cooldown = 3.0
        self.pet_t = 0.0
        self.pet_emit = 0.0
        self.particles = []
        self.zzz_t = 0.0
        self.topmost_t = 0.0

        self.queue = self.land_steps()
        self.clock = QElapsedTimer()
        self.clock.start()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(TICK_MS)

    # ------------------------------------------------------------ sprites
    def build_sizes(self):
        self.scale = self.size_scale * REF_H / self.src_h
        self.sw = max(1, round(self.src_w * self.scale))
        self.sh = max(1, round(self.src_h * self.scale))
        self.margin = round(self.sh * 0.45)  # room above the head for hearts and z's
        self.cache.clear()
        self.setFixedSize(self.sw, self.sh + self.margin)

    def pixmap(self, key, facing):
        dpr = self.devicePixelRatioF() or 1.0
        if dpr != self.cache_dpr:  # moved to a screen of another density: re-scale from the sources
            self.cache.clear()
            self.cache_dpr = dpr
        ck = (key, facing)
        pm = self.cache.get(ck)
        if pm is None:
            pm = self.raw[key].scaled(round(self.sw * dpr), round(self.sh * dpr),
                                      Qt.KeepAspectRatio, Qt.SmoothTransformation)
            if facing < 0:
                pm = pm.transformed(QTransform().scale(-1, 1))
            pm.setDevicePixelRatio(dpr)
            self.cache[ck] = pm
        return pm

    # ------------------------------------------------------------ geometry
    def x_bounds(self):
        rects = [s.availableGeometry() for s in QGuiApplication.screens()]
        half = self.sw * 0.35
        return min(r.left() for r in rects) + half, max(r.right() for r in rects) - half

    def ground_at(self, x):
        best = None
        for s in QGuiApplication.screens():
            g = s.availableGeometry()
            if g.left() <= x <= g.right():
                bottom = g.bottom() + 1
                if g.top() <= self.y <= bottom + 5:
                    return bottom
                if best is None:
                    best = bottom
        if best is None:
            best = QGuiApplication.primaryScreen().availableGeometry().bottom() + 1
        return best

    def sprite_rect_global(self):
        p = self.pos()
        return QRectF(p.x() + self.sw * 0.2, p.y() + self.margin + self.sh * 0.3,
                      self.sw * 0.6, self.sh * 0.7)

    def k(self, v):
        return v * self.scale

    # ------------------------------------------------------------ posture
    def infer_posture(self):
        a = self.cur[0]
        if a == "sleep":
            return "lie"
        if a in ("sit", "play"):
            return "sit" if self.cur[1] >= 3 or a == "play" else "stand"
        return "stand"

    def set_posture(self, p):
        def f():
            self.posture = p
        return f

    def begin_plan(self):
        self.plan = self.posture

    def to_stand(self):
        p, self.plan = self.plan, "stand"
        if p == "sit":
            return [Step("sit", [5, 4, 3, 2, 1, 0], fps=11, posture="stand")]
        if p == "lie":
            return [Step("sleep", [5, 4, 3, 2, 1, 0], fps=8),
                    Step("sit", [2, 1, 0], fps=9, posture="stand")]
        return []

    def to_sit(self):
        p, self.plan = self.plan, "sit"
        if p == "stand":
            return [Step("sit", [0, 1, 2, 3, 4, 5], fps=9, posture="sit")]
        if p == "lie":
            return [Step("sleep", [3, 2, 1, 0], fps=7),
                    Step("sit", [3, 4, 5], fps=8, posture="sit")]
        return []

    def to_lie(self):
        p, self.plan = self.plan, "lie"
        if p == "stand":
            return [Step("sit", [0, 1, 2], fps=8),
                    Step("sleep", [0, 1, 2, 3, 4, 5], fps=4, posture="lie")]
        if p == "sit":
            return [Step("sit", [5, 4, 3], fps=8),
                    Step("sleep", [0, 1, 2, 3, 4, 5], fps=4, posture="lie")]
        return []

    # ------------------------------------------------------------ behaviours
    def idle_steps(self):
        seq = [0] * random.randint(10, 26)
        if random.random() < 0.8:
            seq += [2, 3, 3, 2] + [0] * random.randint(4, 12)
        if random.random() < 0.4:
            seq += [4, 5, 5, 5, 4] + [0] * random.randint(3, 8)
        return self.to_stand() + [Step("idle", seq, fps=7)]

    def wander_steps(self, fast=False):
        lo, hi = self.x_bounds()
        dist = random.uniform(self.k(250), self.k(1100)) * (1.8 if fast else 1)
        direction = random.choice((-1, 1))
        if self.x + direction * dist > hi or self.x + direction * dist < lo:
            direction = -direction
        target = min(hi, max(lo, self.x + direction * dist))

        def start():
            self.facing = 1 if target > self.x else -1
        anim, fps, speed = ("run", 14, RUN) if fast else ("walk", 10, WALK)
        steps = self.to_stand()
        steps.append(Step(anim, range(6), fps=fps, speed=speed, on_start=start,
                          until=lambda: abs(self.x - target) < self.k(6) or self.hit_wall))
        if fast and random.random() < 0.5:
            steps += self.jump_steps(self.facing * self.k(260), -self.k(900))
        return steps

    def zoomies_steps(self):
        def start():
            self.facing = random.choice((-1, 1))
        return self.to_stand() + [
            Step("run", range(6), fps=15, speed=RUN * 1.15, on_start=start,
                 duration=random.uniform(2.0, 4.5), on_wall="turn"),
            Step("idle", [0] * 6, fps=7),
        ]

    def sit_steps(self):
        steps = self.to_sit() + [Step("sit", [5], fps=2, duration=random.uniform(3, 9), posture="sit")]
        if random.random() < 0.45:
            steps += self.play_steps()
            steps.append(Step("sit", [5], fps=2, duration=random.uniform(1.5, 4), posture="sit"))
        return steps

    def play_steps(self, rounds=None):
        steps = self.to_sit()
        for _ in range(rounds or random.randint(1, 3)):
            steps.append(Step("play", [0, 1, 2, 3, 4, 3, 4, 5], fps=9, posture="sit"))
            steps.append(Step("play", [5], fps=2, duration=random.uniform(0.2, 0.9), posture="sit"))
        return steps

    def stretch_steps(self):
        seq = [0, 1, 2, 3, 3, 4, 4, 4, 3, 3, 4, 4, 2, 5, 5, 0]
        return self.to_stand() + [Step("stretch", seq, fps=6, posture="stand")]

    def nap_steps(self, length=None):
        length = length or random.uniform(25, 70)

        def snooze(dt):
            self.energy = min(100, self.energy + dt * 100 / max(20, length))
            self.zzz_t += dt
            if self.zzz_t > 1.6:
                self.zzz_t = 0
                self.emit(random.choice("zZ"), QColor(120, 150, 230), size=0.11)
        sleep = Step("sleep", [3, 4, 5, 4], fps=0.9, duration=length, on_tick=snooze,
                     posture="lie", interruptible=False)
        steps = self.to_lie() + [sleep] + self.to_stand()
        if random.random() < 0.7:
            steps += self.stretch_steps()
        return steps

    def hop_steps(self):
        return self.to_stand() + self.jump_steps(self.facing * self.k(random.uniform(0, 260)),
                                                 -self.k(random.uniform(650, 950)))

    def jump_steps(self, vx, vy):
        def launch():
            self.vx, self.vy = vx, vy
            if vx:
                self.facing = 1 if vx > 0 else -1
            self.airborne = True
            self.posture = "stand"
        self.plan = "stand"
        return [Step("jump", [0, 1], fps=10),
                Step("jump", [2], fps=10, on_start=launch, on_tick=self.air_frame,
                     until=lambda: not self.airborne, interruptible=False)] + self.land_steps(air=False)

    def land_steps(self, air=True):
        steps = []
        if air:
            steps.append(Step("jump", [3], fps=10, on_tick=self.air_frame,
                              until=lambda: not self.airborne, interruptible=False))
        steps.append(Step("jump", [4, 5], fps=10, posture="stand", interruptible=False))
        return steps

    def air_frame(self, dt):
        s = self.step
        near = self.ground_at(self.x) - self.y < self.k(45)
        if self.vy < -self.k(150):
            s.frames = [2]
        elif self.vy > 0 and near:
            s.frames = [4]
        else:
            s.frames = [3]

    # chase ---------------------------------------------------------------
    def chase_steps(self):
        def tick(dt):
            c = QCursor.pos()
            dx = c.x() - self.x
            self.facing = 1 if dx > 0 else -1
            s = self.step
            if abs(dx) > self.k(320):
                s.anim, s.fps, s.speed = "run", 15, RUN
            else:
                s.anim, s.fps, s.speed = "walk", 11, WALK * 1.3

        def reached():
            return abs(QCursor.pos().x() - self.x) < self.k(30) or self.hit_wall

        def done():
            self.begin_plan()
            self.chase_cooldown = random.uniform(5, 12)
            self.energy -= 4
            c = QCursor.pos()
            above = self.ground_at(self.x) - c.y()
            if self.k(90) < above < self.k(900) and abs(c.x() - self.x) < self.k(200):
                vy = -math.sqrt(2 * GRAVITY * self.scale * min(above, self.k(700)))
                t_up = -vy / (GRAVITY * self.scale)
                vx = (c.x() - self.x) / max(0.25, t_up)
                self.push_front(self.jump_steps(vx, vy) + self.idle_steps())
            else:
                self.push_front(self.play_steps(rounds=random.randint(1, 2)) + self.sit_steps())
        return self.to_stand() + [Step("run", range(6), fps=15, speed=RUN, on_tick=tick,
                                       until=reached, on_end=done, max_time=9)]

    def run_away_steps(self):
        def start():
            self.facing = -1 if QCursor.pos().x() > self.x else 1
            self.emit("!", QColor(230, 80, 60), size=0.16)
        return self.to_stand() + [
            Step("run", range(6), fps=16, speed=RUN * 1.3, on_start=start,
                 duration=random.uniform(1.2, 2.2), on_wall="turn"),
            Step("idle", [0] * 8, fps=7),
        ] + self.sit_steps()

    # ------------------------------------------------------------ brain
    def decide(self):
        self.begin_plan()
        if self.energy < 25 and random.random() < 0.75:
            self.queue = self.nap_steps()
            return
        options = [
            (self.idle_steps, 22),
            (lambda: self.wander_steps(), 30),
            (lambda: self.wander_steps(fast=True), 7 if self.energy > 40 else 2),
            (self.zoomies_steps, 4 if self.energy > 60 else 0),
            (self.sit_steps, 16),
            (lambda: self.play_steps() + self.sit_steps(), 7),
            (self.stretch_steps, 6),
            (self.hop_steps, 5 if self.energy > 30 else 1),
            (self.nap_steps, 3 if self.energy < 70 else 0),
        ]
        total = sum(w for _, w in options)
        r = random.uniform(0, total)
        for fn, w in options:
            r -= w
            if r <= 0:
                self.queue = fn()
                return
        self.queue = self.idle_steps()

    def push_front(self, steps):
        self.queue[0:0] = steps

    def interrupt(self, builder):
        self.posture = self.infer_posture()
        self.begin_plan()
        self.step = None
        self.queue = builder()

    def start_next(self):
        if not self.queue:
            self.decide()
        self.step = self.queue.pop(0)
        self.step.elapsed = 0.0
        self.fi = 0
        self.frame_t = 0.0
        self.hit_wall = False
        if self.step.on_start:
            self.step.on_start()

    def run_step(self, dt):
        if self.step is None:
            self.start_next()
        s = self.step
        s.elapsed += dt
        if s.on_tick:
            s.on_tick(dt)

        if s.speed and not self.airborne:
            lo, hi = self.x_bounds()
            nx = self.x + self.facing * self.k(s.speed) * dt
            if nx <= lo or nx >= hi:
                nx = min(hi, max(lo, nx))
                if s.on_wall == "turn":
                    self.facing = -self.facing
                else:
                    self.hit_wall = True
            self.x = nx

        self.frame_t += dt
        period = 1.0 / s.fps
        while self.frame_t >= period:
            self.frame_t -= period
            self.fi += 1
        n = len(s.frames)
        looping = s.duration is not None or s.until is not None
        if looping:
            idx = self.fi % n
            done = ((s.duration is not None and s.elapsed >= s.duration)
                    or (s.until is not None and s.until()))
        else:
            done = self.fi >= n * s.loops
            idx = n - 1 if done else self.fi % n
        done = done or s.elapsed > s.max_time
        f = s.frames[idx]
        self.cur = f if isinstance(f, tuple) else (s.anim, f)

        if done:
            if s.posture:
                self.posture = s.posture
            self.step = None
            if s.on_end:
                s.on_end()

    # ------------------------------------------------------------ loop
    def tick(self):
        dt = min(0.1, self.clock.restart() / 1000.0)
        c = QCursor.pos()
        d = math.hypot(c.x() - self.last_cursor.x(), c.y() - self.last_cursor.y())
        self.cursor_speed = self.cursor_speed * 0.8 + (d / max(dt, 1e-3)) * 0.2
        self.last_cursor = c

        if self.isVisible():
            if self.held:
                self.update_held(c, dt)
            else:
                self.physics(dt)
                self.curiosity(c, dt)
                self.petting(c, dt)
                self.run_step(dt)
                drain = 1.6 if self.cur[0] == "run" else 0.5
                if self.posture != "lie":
                    self.energy = max(0, self.energy - drain * dt)
            self.update_particles(dt)
            self.place()
            self.update()
            self.keep_on_top(dt)

    def physics(self, dt):
        ground = self.ground_at(self.x)
        if not self.airborne and ground > self.y + 2:
            self.airborne = True  # walked off a ledge (e.g. onto a lower monitor)
            self.vx, self.vy = 0.0, 0.0
        if not self.airborne:
            self.y = ground
            return
        self.vy += GRAVITY * self.scale * dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        lo, hi = self.x_bounds()
        if self.x < lo or self.x > hi:
            self.x = min(hi, max(lo, self.x))
            self.vx = -self.vx * 0.3
        ground = self.ground_at(self.x)
        if self.y >= ground:
            self.y = ground
            self.airborne = False
            self.vx = self.vy = 0.0

    def curiosity(self, c, dt):
        self.chase_cooldown = max(0.0, self.chase_cooldown - dt)
        if not self.chase_enabled or self.chase_cooldown > 0:
            self.interest = 0
            return
        dist = math.hypot(c.x() - self.x, c.y() - (self.y - self.k(80)))
        if self.cursor_speed > 700 and dist < self.k(900):
            self.interest += dt * (2.0 if dist < self.k(400) else 1.0)
        else:
            self.interest = max(0.0, self.interest - dt * 0.6)
        s = self.step
        busy = s is not None and (not s.interruptible or s.on_end is not None)
        if self.interest > 0.9 and not busy and not self.airborne and self.posture != "lie":
            self.interest = 0
            self.emit("!", QColor(240, 170, 40), size=0.14)
            self.interrupt(self.chase_steps)

    def petting(self, c, dt):
        r = self.sprite_rect_global()
        still = self.cursor_speed < 400
        if r.contains(c.x(), c.y()) and not self.airborne and self.cur[0] in ("idle", "sit", "sleep", "play") and still:
            self.pet_t += dt
        else:
            self.pet_t = max(0.0, self.pet_t - dt * 2)
        self.override = None
        if self.pet_t > 0.8:
            if self.cur[0] == "idle":
                self.override = ("idle", 3)  # eyes closed, enjoying it
            self.pet_emit += dt
            if self.pet_emit > 0.7:
                self.pet_emit = 0
                self.emit("♥", QColor(240, 90, 130), size=0.13)
                self.energy = min(100, self.energy + 1)

    def update_held(self, c, dt):
        nx = c.x() - self.grab_offset.x()
        ny = c.y() - self.grab_offset.y()
        if dt > 0:
            self.drag_v[0] = self.drag_v[0] * 0.6 + ((nx - self.x) / dt) * 0.4
            self.drag_v[1] = self.drag_v[1] * 0.6 + ((ny - self.y) / dt) * 0.4
        self.x, self.y = nx, ny
        self.cur = ("jump", 2)

    def place(self):
        pad = round(2 * self.scale)
        self.move(round(self.x - self.sw / 2), round(self.y - self.sh - self.margin + pad))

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

    # ------------------------------------------------------------ particles
    def emit(self, text, color, size=0.12):
        hx = self.facing * self.sw * 0.18
        self.particles.append({
            "text": text, "color": color, "size": max(9, round(self.sh * size)),
            "x": hx + random.uniform(-6, 6), "y": -self.sh * 0.78,
            "vx": random.uniform(-8, 8), "vy": -random.uniform(18, 30), "life": 1.8, "age": 0.0,
        })

    def update_particles(self, dt):
        for p in self.particles:
            p["age"] += dt
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
        self.particles = [p for p in self.particles if p["age"] < p["life"]]

    # ------------------------------------------------------------ painting
    def paintEvent(self, _):
        qp = QPainter(self)
        qp.setRenderHint(QPainter.SmoothPixmapTransform)
        key = self.override or self.cur
        qp.drawPixmap(0, self.margin, self.pixmap(key, self.facing))
        if self.particles:
            qp.setRenderHint(QPainter.Antialiasing)
            for p in self.particles:
                a = max(0.0, 1 - p["age"] / p["life"])
                col = QColor(p["color"])
                col.setAlphaF(a)
                self.pfont.setPixelSize(p["size"])
                qp.setFont(self.pfont)
                qp.setPen(col)
                px = self.sw / 2 + p["x"]
                py = self.margin + self.sh + p["y"]
                qp.drawText(QRectF(px - 20, py - 20, 40, 40), Qt.AlignCenter, p["text"])
        qp.end()

    # ------------------------------------------------------------ mouse
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.press_pos = e.globalPosition().toPoint()
            self.grab_offset = QPoint(round(self.press_pos.x() - self.x), round(self.press_pos.y() - self.y))

    def mouseMoveEvent(self, e):
        if self.press_pos is None or self.held:
            return
        g = e.globalPosition().toPoint()
        if (g - self.press_pos).manhattanLength() > 6:
            self.held = True
            self.step = None
            self.queue = []
            self.airborne = False
            self.drag_v = [0.0, 0.0]
            # hold it by the scruff, not by whichever pixel was clicked
            self.grab_offset = QPoint(0, -round(self.sh * 0.75))

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        if self.held:
            self.held = False
            self.posture = "stand"
            self.airborne = True
            cap = self.k(1800)
            self.vx = max(-cap, min(cap, self.drag_v[0]))
            self.vy = max(-cap, min(cap, self.drag_v[1]))
            if abs(self.vx) > 30:
                self.facing = 1 if self.vx > 0 else -1
            self.step = None
            self.begin_plan()
            self.queue = self.land_steps() + self.idle_steps()
        elif self.press_pos is not None:
            self.on_click()
        self.press_pos = None

    def on_click(self):
        now = self.clock.msecsSinceReference() / 1000.0
        self.clicks = [t for t in self.clicks if now - t < 1.6] + [now]
        if self.airborne:
            return
        if len(self.clicks) >= 4:
            self.clicks = []
            self.interrupt(self.run_away_steps)
        elif self.cur[0] == "sleep":
            self.emit("!", QColor(230, 80, 60), size=0.16)
            self.energy = max(self.energy, 45)
            self.interrupt(lambda: self.to_stand() + self.stretch_steps() + self.idle_steps())
        else:
            self.emit("♥", QColor(240, 90, 130), size=0.14)
            choice = random.random()
            if choice < 0.4:
                self.interrupt(lambda: self.hop_steps() + self.idle_steps())
            elif choice < 0.75:
                self.interrupt(lambda: self.play_steps(rounds=1) + self.sit_steps())
            else:
                self.emit("♪", QColor(160, 110, 220), size=0.12)
                self.interrupt(self.idle_steps)

    # ------------------------------------------------------------ commands
    def set_size(self, scale):
        self.size_scale = scale
        self.build_sizes()

    def set_chase(self, on):
        self.chase_enabled = on

    def perform(self, action):
        """One of the shop's interactions: "call", "treat", "play" or "nap"."""
        {"call": self.come_here, "treat": self.on_click, "play": self.play, "nap": self.force_nap}[action]()

    def dispose(self):
        self.timer.stop()
        self.close()
        self.deleteLater()

    def force_nap(self):
        if not self.airborne and not self.held:
            self.interrupt(lambda: self.nap_steps(random.uniform(40, 90)))

    def wake(self):
        if self.cur[0] == "sleep":
            self.interrupt(lambda: self.to_stand() + self.stretch_steps())

    def play(self):
        if not self.airborne and not self.held:
            self.interrupt(lambda: self.play_steps(rounds=2) + self.sit_steps())

    def come_here(self):
        if not self.airborne and not self.held:
            self.interrupt(self.chase_steps)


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
def available_pets():
    import extract_frames
    names = []
    for d in sorted(PETS_DIR.iterdir()):
        if d.is_dir() and extract_frames.sheet_of(d):
            try:
                extract_frames.ensure(d)
            except Exception as e:  # a sheet that can't be cut shouldn't stop the others
                print(f"skipping {d.name}: {e}", file=sys.stderr)
                continue
            names.append(d.name)
    return names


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
GOLD = QColor(240, 190, 60)


def tag_font(px=11):
    f = QFont("Arial Rounded MT Bold")
    f.setPixelSize(px)
    return f


def title_of(name):
    return name.replace("_", " ").title()


def clean_name(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()  # Pokémon -> Pokemon
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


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




def read_conf(name):
    f = PETS_DIR / name / "pet.json"
    return json.loads(f.read_text()) if f.exists() else {}


def write_conf(name, **values):
    conf = read_conf(name)
    conf.update(values)
    (PETS_DIR / name / "pet.json").write_text(json.dumps(conf))


def family_of(name):
    """Pets sharing a family (pet.json "family") share one spot on the shelf, as variants."""
    return read_conf(name).get("family") or name


class PetCard(ShopButton):
    """A pet family's spot on the shelf (or the empty new-pet box), price tag below.
    A family with several variants gets a small arrow in the corner of its tag that opens the variant picker."""

    def __init__(self, family=None):
        super().__init__(title_of(family) if family else "New pet", CARD_W, CARD_H,
                         tip="Click: let out / bring home · Right-click: rename or remove" if family
                         else "Add a pet from a sprite sheet (6 columns x 8 rows)")
        self.family = family
        self.variants = []   # pet names in this family
        self.pet_name = None  # the variant shown and let out first
        self.out = 0         # how many of its variants are on screen
        self.on_open = None
        self.frame = QPixmap()

    def lit(self):
        return 190 if self.out else 150 if self.isDown() else 90 if self.underMouse() else 0

    def tag_rect(self):
        return QRectF((self.width() - TAG_W) / 2, PET_H + SHELF + 6, TAG_W, TAG_H)

    def arrow(self):
        """Hit area of the variants arrow in the tag's right corner (a little larger than it looks)."""
        if len(self.variants) < 2:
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
            QToolTip.showText(e.globalPos(), f"{len(self.variants)} variants", self)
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
QComboBox::down-arrow { image: url(CHEVRON); width: 10px; height: 6px; }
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


CARD_CSS = CARD_CSS.replace("CHEVRON", (BASE / "chevron.svg").as_posix())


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

    def __init__(self, panel, card, variant=None):
        super().__init__(panel)
        self.panel, self.card = panel, card
        self.variant = variant or card.pet_name
        name = title_of(self.variant)
        self.header(panel.anim[self.variant][0][0], name,
                    f"{card.text()} family" if len(card.variants) > 1 else None)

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
        err = self.panel.rename_pet(self.card, self.edit.text(), self.variant)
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
        self.panel.remove_pet(self.card, self.variant)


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

    def __init__(self, panel, card):
        super().__init__(panel)
        self.panel, self.card = panel, card
        n = len(card.variants)
        self.header(None, f"{card.text()} family", f"{n} variants · let out as many as you like")
        grid = QGridLayout()
        grid.setSpacing(4)
        self.tiles = []
        for i, name in enumerate(card.variants):
            t = VariantTile(name)
            walk = [panel.sprite(name, f"walk_{k}.png", height=40) for k in range(6)]
            t.frames = (walk, panel.sprite(name, "sit_5.png", faded=True, height=40))
            t.clicked.connect(lambda _=False, t=t: self.toggle(t))
            t.setContextMenuPolicy(Qt.CustomContextMenu)
            t.customContextMenuRequested.connect(
                lambda pos, t=t: (self.close(), panel.pet_menu(card, t.mapToGlobal(pos), t.pet_name)))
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
            link.clicked.connect(lambda _=False, on=on: self.all(on))
            row.addWidget(link)
        self.lay.addLayout(row)
        self.i = 0
        self.refresh()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(110)

    def toggle(self, t):
        on = t.pet_name not in self.panel.pets
        self.panel.set_pet(t.pet_name, on)
        if on:
            self.panel.lead(self.card, t.pet_name)

    def all(self, on):
        for t in self.tiles:
            self.panel.set_pet(t.pet_name, on)

    def refresh(self):
        self.i = (self.i + 1) % 6
        for t in self.tiles:
            walk, still = t.frames
            t.out = t.pet_name in self.panel.pets
            t.frame = walk[self.i] if t.out else still
            t.update()

    def closeEvent(self, e):
        self.timer.stop()
        super().closeEvent(e)


class NewPetCard(ShopCard):
    """After choosing a sheet: watch the new pet walk, name it, maybe group it with a family."""

    def __init__(self, panel, folder, sheet):
        super().__init__(panel)
        self.panel, self.folder, self.added = panel, folder, False
        self.walk, self.failure = [], None
        box = QPixmap(56, 56)
        box.fill(Qt.transparent)
        qp = QPainter(box)
        f = QFont()
        f.setPixelSize(36)
        qp.setFont(f)
        qp.drawText(box.rect(), Qt.AlignCenter, "📦")
        qp.end()
        self.header(box, "New arrival!", "Unpacking…")
        self.sub = self.findChildren(QLabel, "cardSub")[0]
        self.worker = threading.Thread(target=self.unpack, args=(sheet,), daemon=True)
        self.worker.start()

        self.lay.addWidget(QLabel("NAME", objectName="field"))
        self.edit = QLineEdit(title_of(folder.name))
        self.edit.selectAll()
        self.edit.returnPressed.connect(self.add)
        self.lay.addWidget(self.edit)
        self.lay.addWidget(QLabel("FAMILY  ·  optional", objectName="field"))
        self.family = QComboBox(editable=True)  # pick one you have, or type a new one
        self.family.setInsertPolicy(QComboBox.NoInsert)
        self.families = {card.text().lower(): fam for fam, card in panel.cards.items()}
        for fam, card in panel.cards.items():
            self.family.addItem(card.text(), fam)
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

    def unpack(self, sheet):  # background thread: copy the sheet in and cut its frames
        try:
            import extract_frames
            shutil.copy(sheet, self.folder / ("sheet" + Path(sheet).suffix.lower()))
            extract_frames.extract(self.folder)
        except Exception as e:
            self.failure = e

    def step(self):
        if not self.walk:
            if self.worker.is_alive():
                return
            if self.failure is not None:
                where = self.geometry().center()
                self.close()
                notice("That sheet didn't work", f"Couldn't cut frames from it: {self.failure}\n\n"
                       "A sheet needs 6 columns x 8 rows: idle, walk, run, sit, sleep, jump, play, stretch.",
                       where, self.panel)
                return
            self.walk = [self.panel.sprite(self.folder.name, f"walk_{k}.png") for k in range(6)]
            self.sub.setText("Give it a name")
            self.add_btn.setEnabled(True)
        self.i = (self.i + 1) % len(self.walk)
        self.pic.setPixmap(self.walk[self.i])

    def add(self):
        if not self.walk:
            return  # still unpacking
        typed = self.family.currentText().strip()
        family = self.families.get(typed.lower()) or clean_name(typed) or None  # existing, new, or none
        err = self.panel.adopt(self.folder, self.edit.text(), family)
        if err:
            self.error.setText(err)
            self.error.show()
            self.adjustSize()
            return
        self.added = True
        self.close()

    def closeEvent(self, e):
        self.timer.stop()
        if not self.added:  # cancelled: drop the copy made for the preview
            self.worker.join()
            shutil.rmtree(self.folder, ignore_errors=True)
        super().closeEvent(e)


class PetsPanel(QWidget):
    """Pet-shop panel under the menu-bar icon. Stays open until Esc or a click outside."""

    def __init__(self, names, active, settings):
        super().__init__(None, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(PANEL_CSS)
        self.settings = settings
        self.pets = {}  # name -> Pet on screen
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
        self.cards, self.anim, self.family = {}, {}, {}  # family -> card, pet -> frames, pet -> family
        self.frame_i = 0
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(4)
        self.grid.setVerticalSpacing(2)
        self.new_slot = PetCard()
        self.new_slot.clicked.connect(self.new_pet)
        for name in names:
            self.add_card(name)
        lay.addLayout(self.grid)
        row = QHBoxLayout()
        row.setSpacing(4)
        row.addStretch()
        for i, (text, on) in enumerate((("Everyone out", True), ("All home", False))):
            if i:
                row.addWidget(QLabel("·", objectName="dot"))
            link = QToolButton(objectName="link", text=text)
            link.setCursor(Qt.PointingHandCursor)
            link.clicked.connect(lambda _=False, on=on: self.set_all(on))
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
                b.setChecked(settings.value("chase", "true") in (True, "true"))
                b.toggled.connect(lambda on: (settings.setValue("chase", "true" if on else "false"),
                                              self.everyone(lambda p: p.set_chase(on))))
            else:
                b = PegItem(emoji, label, tip=f"{label} everyone")
                b.clicked.connect(lambda _=False, a=action: self.everyone(lambda p: p.perform(a)))
            self.pegs.addWidget(b, 0, i)
        lay.addLayout(self.pegs)

        lay.addSpacing(4)
        lay.addWidget(QLabel("SIZE", objectName="section"))
        row = QHBoxLayout()
        row.setContentsMargins(0, 4, 0, 4)
        self.sizes = QButtonGroup(self)
        current = float(settings.value("scale", SIZES["Small"]))
        for paws, (label, sc) in zip(SIZE_PAWS, SIZES.items()):
            b = SizePaws(paws, label)
            b.setChecked(abs(current - sc) < 1e-3)
            b.clicked.connect(lambda _=False, sc=sc: (settings.setValue("scale", sc),
                                                      self.everyone(lambda p: p.set_size(sc))))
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

        for fam, card in self.cards.items():  # remembered variant per family
            v = settings.value(f"variant/{fam}")
            if v in card.variants:
                card.pet_name = v
        for name in active:
            self.set_pet(name, True)
        self.save_active()
        self.animate(advance=False)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.animate)

    # shelf
    def sprite(self, name, file, faded=False, height=PET_PX):
        src = QPixmap(str(PETS_DIR / name / "frames" / file))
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

    def load_anim(self, name):
        self.anim[name] = ([self.sprite(name, f"walk_{k}.png") for k in range(6)],
                           self.sprite(name, "sit_5.png", faded=True))

    def add_card(self, name):
        self.load_anim(name)
        fam = self.family[name] = family_of(name)
        card = self.cards.get(fam)
        if card is None:
            card = PetCard(fam)
            card.pet_name = name
            card.clicked.connect(lambda: self.toggle_family(card))
            card.on_open = lambda: self.open_variants(card)
            card.setContextMenuPolicy(Qt.CustomContextMenu)
            card.customContextMenuRequested.connect(lambda pos: self.pet_menu(card, pos))
            self.cards[fam] = card
        card.variants.append(name)
        self.relayout()
        return card

    def relayout(self):
        items = list(self.cards.values()) + [self.new_slot]
        for w in items:
            self.grid.removeWidget(w)
        for i, w in enumerate(items):
            self.grid.addWidget(w, i // PER_ROW, i % PER_ROW, Qt.AlignTop)
        self.animate(advance=False)
        self.adjustSize()
        self.update()

    def save_active(self):
        self.settings.setValue("active", ",".join(n for n in self.anim if n in self.pets))

    def lead(self, card, name):
        """The variant the shelf shows, and the one a click on the spot lets out."""
        card.pet_name = name
        self.settings.setValue(f"variant/{card.family}", name)
        self.animate(advance=False)

    def toggle_family(self, card):
        out = [v for v in card.variants if v in self.pets]
        for v in out:
            self.set_pet(v, False)
        if not out:
            self.set_pet(card.pet_name, True)

    def open_variants(self, card):
        VariantPicker(self, card).show_at(card.mapToGlobal(QPoint(card.width() // 2, card.height() + 4))
                                          - QPoint(150, 0))

    # managing pets
    def pet_menu(self, card, pos, variant=None):
        self.menu = PetMenu(self, card, variant)
        self.menu.show_at(pos if variant else card.mapToGlobal(pos))
        self.menu.edit.setFocus()

    def rename_pet(self, card, text, variant=None):
        """Rename a variant's folder. Returns an error message, or None when done."""
        old, new = variant or card.pet_name, clean_name(text)
        if not new:
            return "Give your pet a name."
        if new == old:
            return None
        if (PETS_DIR / new).exists():
            return f"There is already a pet called {title_of(new)}."
        if self.family[old] == old and len(card.variants) > 1:
            write_conf(old, family=old)  # the family is named after this pet: keep the group together
        (PETS_DIR / old).rename(PETS_DIR / new)
        swap = lambda d: {(new if k == old else k): v for k, v in d.items()}
        self.anim, self.pets, self.family = swap(self.anim), swap(self.pets), swap(self.family)
        card.variants = [new if v == old else v for v in card.variants]
        if card.pet_name == old:
            card.pet_name = new
        if card.family == old:  # a pet on its own: the spot takes the new name
            self.cards = swap(self.cards)
            card.family = self.family[new] = new
            card.setText(title_of(new))
        self.settings.setValue(f"variant/{card.family}", card.pet_name)
        self.save_active()
        card.update()
        return None

    def remove_pet(self, card, variant=None):
        name = variant or card.pet_name
        self.set_pet(name, False)
        if not QFile.moveToTrash(str(PETS_DIR / name)):
            notice("Remove pet", f"Couldn't move {title_of(name)} to the Trash.", self.geometry().center(), self)
            return
        card.variants.remove(name)
        del self.anim[name], self.family[name]
        if card.variants:
            if card.pet_name == name:
                card.pet_name = card.variants[0]
        else:
            self.grid.removeWidget(card)
            card.deleteLater()
            del self.cards[card.family]
        self.relayout()
        self.save_active()

    def new_pet(self):
        self.hide()
        path, _ = QFileDialog.getOpenFileName(None, "Choose a sprite sheet (6 columns x 8 rows)", str(Path.home()),
                                              "Images (*.png *.webp *.jpg *.jpeg)")
        if not path:
            return
        name = clean_name(Path(path).stem) or "pet"
        while (PETS_DIR / name).exists():
            name += "_2"
        folder = PETS_DIR / name
        folder.mkdir(parents=True)
        self.reopen()  # back to the shop; the card opens over it at once and unpacks the sheet meanwhile
        self.arrival = NewPetCard(self, folder, path)  # keep a reference, or Python frees the card
        self.arrival.show_at(self.geometry().center(), centered=True)
        self.arrival.edit.setFocus()

    def adopt(self, folder, text, family):
        """Put a freshly cut pet in the shop. Returns an error message, or None when done."""
        name = clean_name(text)
        if not name:
            return "Give your pet a name."
        if name != folder.name:
            if (PETS_DIR / name).exists():
                return f"There is already a pet called {title_of(name)}."
            folder.rename(PETS_DIR / name)
        if family:
            write_conf(name, family=family)
        card = self.add_card(name)
        self.set_pet(name, True)
        self.lead(card, name)
        return None

    # pets on screen
    def set_pet(self, name, on):
        if on and name not in self.pets:
            p = Pet(name, float(self.settings.value("scale", SIZES["Small"])),
                    self.settings.value("chase", "true") in (True, "true"))
            p.place()
            p.show()
            self.pets[name] = p
        elif not on and name in self.pets:
            self.pets.pop(name).dispose()
        self.save_active()
        self.animate(advance=False)

    def set_all(self, on):
        for card in self.cards.values():
            if not on:
                for v in card.variants:
                    self.set_pet(v, False)
            elif not any(v in self.pets for v in card.variants):
                self.set_pet(card.pet_name, True)

    def everyone(self, fn):
        for p in list(self.pets.values()):
            fn(p)

    # look & feel
    def animate(self, advance=True):
        if advance:
            self.frame_i = (self.frame_i + 1) % 6
        for card in self.cards.values():
            out = [v for v in card.variants if v in self.pets]
            card.out = len(out)
            shown = card.pet_name if card.pet_name in self.pets or not out else out[0]
            frames, still = self.anim[shown]
            card.frame = frames[self.frame_i] if out else still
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
    """The repo's pets/ from source. Frozen, the bundle is read-only and replaced by every rebuild, so pets live
    in the user's app-data folder, seeded from the bundle (needs the app's organization/application names)."""
    if not FROZEN:
        return BASE / "pets"
    root = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)) / "pets"
    catalogue.seed(BASE / "pets", root)
    return root


def build_tray(app, root=None):
    global PETS_DIR
    PETS_DIR = root or pets_root()
    names = available_pets()
    settings = QSettings()  # scope from the app's organization/application names (set in main)
    active = [n for n in str(settings.value("active", names[0])).split(",") if n in names]
    panel = PetsPanel(names, active, settings)

    tray = QSystemTrayIcon(QIcon(str(PETS_DIR / (active or names)[0] / "frames" / "sit_5.png")), app)
    tray.setToolTip("Desktop Pets")

    def open_panel(reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.Context):
            r = tray.geometry()
            if r.isEmpty():
                r = QRectF(QCursor.pos(), QSize(1, 1)).toRect()
            panel.popup_at(r)
    tray.activated.connect(open_panel)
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
    QApplication.setOrganizationName("DesktopPets")
    QApplication.setApplicationName("DesktopPets")
    app = QApplication(sys.argv)
    hide_dock_icon()
    app.setQuitOnLastWindowClosed(False)
    keep = build_tray(app)  # keep references alive
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
