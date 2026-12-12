"""A pet's life on screen, without Qt (see docs/adr/0001-qt-free-core-behind-qt-adapters.md)."""
import math
from dataclasses import dataclass
from typing import Callable, Literal

Posture = Literal["stand", "sit", "lie"]

REF_H = 200  # sheets differ in resolution; sizes are relative to a frame this tall
# Speeds are in source-sprite pixels per second; multiplied by the display scale.
WALK = 120
RUN = 430
GRAVITY = 2600


class Step:
    """One piece of animation: a frame sequence of `anim`, optionally moving the pet.

    Without duration/until the frames play once; otherwise they loop until the
    duration passes or `until()` is true.
    """

    def __init__(self, anim, frames, fps=8, duration=None, speed=0.0,
                 until=None, on_start=None, on_tick=None,
                 posture=None, interruptible=True, on_wall="stop", max_time=20.0):
        self.anim = anim
        self.frames = list(frames)
        self.fps = fps
        self.duration = duration
        self.speed = speed
        self.until = until
        self.on_start = on_start
        self.on_tick = on_tick
        self.posture = posture
        self.interruptible = interruptible
        self.on_wall = on_wall
        self.max_time = max_time
        self.elapsed = 0.0


# (from, to) -> the transition's (anim, frames, fps); only its last step sets the target posture
TRANSITIONS = {
    ("sit", "stand"): [("sit", [5, 4, 3, 2, 1, 0], 11)],
    ("lie", "stand"): [("sleep", [5, 4, 3, 2, 1, 0], 8), ("sit", [2, 1, 0], 9)],
    ("stand", "sit"): [("sit", [0, 1, 2, 3, 4, 5], 9)],
    ("lie", "sit"): [("sleep", [3, 2, 1, 0], 7), ("sit", [3, 4, 5], 8)],
    ("stand", "lie"): [("sit", [0, 1, 2], 8), ("sleep", [0, 1, 2, 3, 4, 5], 4)],
    ("sit", "lie"): [("sit", [5, 4, 3], 8), ("sleep", [0, 1, 2, 3, 4, 5], 4)],
}


class RoutineClosed(Exception):
    """A deferred decision ends a routine: nothing can be planned after it."""


class Deferred:
    """Queue marker: when reached, fn(Routine(current posture)) decides what comes next."""

    def __init__(self, fn):
        self.fn = fn


class Routine:
    """The planned steps of a pet, with the posture transitions between them."""

    def __init__(self, start: Posture):
        self._end = start
        self._steps = []
        self._closed = False

    @property
    def end(self) -> Posture:
        """Posture once the steps so far have run."""
        return self._end

    @property
    def steps(self) -> list:
        return list(self._steps)

    def to(self, p: Posture) -> "Routine":
        if self._closed:
            raise RoutineClosed
        seq = TRANSITIONS.get((self._end, p), [])
        for i, (anim, frames, fps) in enumerate(seq):
            self._steps.append(Step(anim, frames, fps=fps, posture=p if i == len(seq) - 1 else None))
        self._end = p
        return self

    def do(self, p: Posture, *steps) -> "Routine":
        """Go to posture p, then perform the steps in it."""
        self.to(p)
        for s in steps:
            if s.posture is None:
                s.posture = p
            elif s.posture != p:
                raise ValueError(f"step in posture {s.posture!r} planned while {p!r}")
            self._steps.append(s)
        return self

    def defer(self, fn: Callable[["Routine"], "Routine"]) -> "Routine":
        """Let fn plan the rest when the pet gets there; closes the routine."""
        if self._closed:
            raise RoutineClosed
        self._steps.append(Deferred(fn))
        self._closed = True
        return self


# ---------------------------------------------------------------- the world and what it tells a pet
@dataclass(frozen=True)
class Rect:
    left: float
    top: float
    right: float
    bottom: float  # floor y: the first pixel row below the rect (Qt bottom() + 1)


@dataclass(frozen=True)
class World:
    cursor: tuple[float, float]
    screens: tuple[Rect, ...]  # available area of every screen, logical px
    primary: Rect


@dataclass(frozen=True)
class PointerDown:
    x: float
    y: float


@dataclass(frozen=True)
class PointerMove:
    x: float
    y: float


@dataclass(frozen=True)
class PointerUp:
    x: float
    y: float


@dataclass(frozen=True)
class Command:
    kind: Literal["call", "treat", "play", "nap"]


@dataclass(frozen=True)
class Configure:
    size: float | None = None
    chase: bool | None = None


@dataclass(frozen=True)
class Particle:
    text: str
    rgb: tuple[int, int, int]
    alpha: float
    px: int    # glyph height
    x: float   # centre, in window coordinates
    y: float


@dataclass(frozen=True)
class Frame:
    sprite: tuple[str, int]            # (anim, index)
    facing: int                        # -1 | 1
    window: tuple[int, int, int, int]  # x, y, w, h in logical px
    particles: tuple[Particle, ...]


RED, ORANGE, PINK, PURPLE, BLUE = (230, 80, 60), (240, 170, 40), (240, 90, 130), (160, 110, 220), (120, 150, 230)


# ---------------------------------------------------------------- a pet's life
class PetLife:
    """Everything a pet does on screen. Time only moves through advance(dt); every draw goes through rng."""

    def __init__(self, frame_size, world, *, size, chase, rng):
        if not frame_size[0] or not frame_size[1]:
            raise ValueError(f"empty frame size {frame_size}")
        self.src_w, self.src_h = frame_size
        self.rng = rng
        self.world = world
        self.chase_enabled = chase
        self.set_size(size)
        self.t = 0.0

        # x = centre of the pet, y = where its feet touch
        geo = world.primary
        self.x = rng.uniform(geo.left + 200, geo.right - 200)
        self.y = geo.top + self.sh + self.margin
        self.vx = self.vy = 0.0
        self.airborne = True  # drops in from the top on launch
        self.facing = rng.choice((-1, 1))
        self.posture = "stand"
        self.energy = rng.uniform(70, 100)
        self.hit_wall = False

        self.step = None
        self.frame_t = 0.0
        self.fi = 0
        self.cur = ("jump", 3)
        self.override = None

        self.held = False
        self.press_pos = None
        self.grab_offset = (0, 0)
        self.drag_v = [0.0, 0.0]
        self.clicks = []

        self.last_cursor = world.cursor
        self.cursor_speed = 0.0
        self.interest = 0.0
        self.chase_cooldown = 3.0
        self.pet_t = 0.0
        self.pet_emit = 0.0
        self.particles = []
        self.zzz_t = 0.0

        self.queue = self.land_steps(Routine("stand")).steps

    # ------------------------------------------------------------ interface
    def advance(self, dt, world):
        dt = min(0.1, max(0.0, dt))
        self.t += dt
        self.world = world
        c = world.cursor
        d = math.hypot(c[0] - self.last_cursor[0], c[1] - self.last_cursor[1])
        self.cursor_speed = self.cursor_speed * 0.8 + (d / max(dt, 1e-3)) * 0.2
        self.last_cursor = c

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
        return self.frame()

    def handle(self, event, world):
        self.world = world
        match event:
            case PointerDown(x, y):
                self.press_pos = (x, y)
                self.grab_offset = (round(x - self.x), round(y - self.y))
            case PointerMove(x, y):
                if self.press_pos is not None and not self.held \
                        and abs(x - self.press_pos[0]) + abs(y - self.press_pos[1]) > 6:
                    self.pick_up()
            case PointerUp():
                if self.held:
                    self.drop()
                elif self.press_pos is not None:
                    self.on_click()
                self.press_pos = None
            case Command(kind):
                {"call": self.come_here, "treat": self.on_click, "play": self.play, "nap": self.force_nap}[kind]()
            case Configure(size, chase):
                if size is not None:
                    self.set_size(size)
                if chase is not None:
                    self.chase_enabled = chase
        return self.frame()

    def frame(self):
        x, y = self.window_pos()
        return Frame(self.override or self.cur, self.facing, (x, y, self.sw, self.sh + self.margin),
                     tuple(Particle(p["text"], p["rgb"], max(0.0, 1 - p["age"] / p["life"]), p["size"],
                                    self.sw / 2 + p["x"], self.margin + self.sh + p["y"])
                           for p in self.particles))

    def wants_fast(self):
        """Whether the next ticks need the full rate: the pet moves, is in the air or held, or animates
        quickly. Drifting particles (a sleeper's z's) look fine at the slow rate."""
        s = self.step
        return self.held or self.airborne or s is None or bool(s.speed) or s.fps >= 8

    def set_size(self, size):
        self.scale = size * REF_H / self.src_h
        self.sw = max(1, round(self.src_w * self.scale))
        self.sh = max(1, round(self.src_h * self.scale))
        self.margin = round(self.sh * 0.45)  # room above the head for hearts and z's

    # ------------------------------------------------------------ geometry
    def screens(self):
        return self.world.screens or (self.world.primary,)

    def x_bounds(self):
        rects = self.screens()
        half = self.sw * 0.35
        return min(r.left for r in rects) + half, max(r.right for r in rects) - half

    def ground_at(self, x):
        best = None
        for g in self.screens():
            if g.left <= x <= g.right:
                if g.top <= self.y <= g.bottom + 5:
                    return g.bottom
                if best is None:
                    best = g.bottom
        return self.world.primary.bottom if best is None else best

    def window_pos(self):
        pad = round(2 * self.scale)
        return round(self.x - self.sw / 2), round(self.y - self.sh - self.margin + pad)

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

    # ------------------------------------------------------------ behaviours
    def idle_steps(self, r):
        seq = [0] * self.rng.randint(10, 26)
        if self.rng.random() < 0.8:
            seq += [2, 3, 3, 2] + [0] * self.rng.randint(4, 12)
        if self.rng.random() < 0.4:
            seq += [4, 5, 5, 5, 4] + [0] * self.rng.randint(3, 8)
        return r.do("stand", Step("idle", seq, fps=7))

    def wander_steps(self, r, fast=False):
        lo, hi = self.x_bounds()
        dist = self.rng.uniform(self.k(250), self.k(1100)) * (1.8 if fast else 1)
        direction = self.rng.choice((-1, 1))
        if self.x + direction * dist > hi or self.x + direction * dist < lo:
            direction = -direction
        target = min(hi, max(lo, self.x + direction * dist))

        def start():
            self.facing = 1 if target > self.x else -1
        anim, fps, speed = ("run", 14, RUN) if fast else ("walk", 10, WALK)
        r.do("stand", Step(anim, range(6), fps=fps, speed=speed, on_start=start,
                           until=lambda: abs(self.x - target) < self.k(6) or self.hit_wall))
        if fast and self.rng.random() < 0.5:
            r = self.jump_steps(r, self.facing * self.k(260), -self.k(900))
        return r

    def zoomies_steps(self, r):
        def start():
            self.facing = self.rng.choice((-1, 1))
        return r.do("stand",
                    Step("run", range(6), fps=15, speed=RUN * 1.15, on_start=start,
                         duration=self.rng.uniform(2.0, 4.5), on_wall="turn"),
                    Step("idle", [0] * 6, fps=7))

    def sit_steps(self, r):
        r.do("sit", Step("sit", [5], fps=2, duration=self.rng.uniform(3, 9)))
        if self.rng.random() < 0.45:
            self.play_steps(r).do("sit", Step("sit", [5], fps=2, duration=self.rng.uniform(1.5, 4)))
        return r

    def play_steps(self, r, rounds=None):
        for _ in range(rounds or self.rng.randint(1, 3)):
            r.do("sit", Step("play", [0, 1, 2, 3, 4, 3, 4, 5], fps=9),
                 Step("play", [5], fps=2, duration=self.rng.uniform(0.2, 0.9)))
        return r

    def stretch_steps(self, r):
        seq = [0, 1, 2, 3, 3, 4, 4, 4, 3, 3, 4, 4, 2, 5, 5, 0]
        return r.do("stand", Step("stretch", seq, fps=6))

    def nap_steps(self, r, length=None):
        length = length or self.rng.uniform(25, 70)

        def snooze(dt):
            self.energy = min(100, self.energy + dt * 100 / max(20, length))
            self.zzz_t += dt
            if self.zzz_t > 1.6:
                self.zzz_t = 0
                self.emit(self.rng.choice("zZ"), BLUE, size=0.11)
        sleep = Step("sleep", [3, 4, 5, 4], fps=0.9, duration=length, on_tick=snooze, interruptible=False)
        r.do("lie", sleep).to("stand")
        if self.rng.random() < 0.7:
            self.stretch_steps(r)
        return r

    def hop_steps(self, r):
        return self.jump_steps(r, self.facing * self.k(self.rng.uniform(0, 260)),
                               -self.k(self.rng.uniform(650, 950)))

    def jump_steps(self, r, vx, vy):
        def launch():
            self.vx, self.vy = vx, vy
            if vx:
                self.facing = 1 if vx > 0 else -1
            self.airborne = True
            self.posture = "stand"
        r.do("stand", Step("jump", [0, 1], fps=10),
             Step("jump", [2], fps=10, on_start=launch, on_tick=self.air_frame,
                  until=lambda: not self.airborne, interruptible=False))
        return self.land_steps(r, air=False)

    def land_steps(self, r, air=True):
        if air:
            r.do("stand", Step("jump", [3], fps=10, on_tick=self.air_frame,
                               until=lambda: not self.airborne, interruptible=False))
        return r.do("stand", Step("jump", [4, 5], fps=10, interruptible=False))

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
    def chase_steps(self, r):
        def tick(dt):
            c = self.world.cursor
            dx = c[0] - self.x
            self.facing = 1 if dx > 0 else -1
            s = self.step
            if abs(dx) > self.k(320):
                s.anim, s.fps, s.speed = "run", 15, RUN
            else:
                s.anim, s.fps, s.speed = "walk", 11, WALK * 1.3

        def reached():
            return abs(self.world.cursor[0] - self.x) < self.k(30) or self.hit_wall

        def after(r):
            self.chase_cooldown = self.rng.uniform(5, 12)
            self.energy -= 4
            c = self.world.cursor
            above = self.ground_at(self.x) - c[1]
            if self.k(90) < above < self.k(900) and abs(c[0] - self.x) < self.k(200):
                vy = -math.sqrt(2 * GRAVITY * self.scale * min(above, self.k(700)))
                t_up = -vy / (GRAVITY * self.scale)
                vx = (c[0] - self.x) / max(0.25, t_up)
                return self.idle_steps(self.jump_steps(r, vx, vy))
            return self.sit_steps(self.play_steps(r, rounds=self.rng.randint(1, 2)))
        # not interruptible: curiosity must not restart a chase that is under way
        return r.do("stand", Step("run", range(6), fps=15, speed=RUN, on_tick=tick, until=reached,
                                  max_time=9, interruptible=False)).defer(after)

    def run_away_steps(self, r):
        def start():
            self.facing = -1 if self.world.cursor[0] > self.x else 1
            self.emit("!", RED, size=0.16)
        r.do("stand",
             Step("run", range(6), fps=16, speed=RUN * 1.3, on_start=start,
                  duration=self.rng.uniform(1.2, 2.2), on_wall="turn"),
             Step("idle", [0] * 8, fps=7))
        return self.sit_steps(r)

    # ------------------------------------------------------------ brain
    def choose(self):
        if self.energy < 25 and self.rng.random() < 0.75:
            return self.nap_steps
        options = [
            (self.idle_steps, 22),
            (self.wander_steps, 30),
            (lambda r: self.wander_steps(r, fast=True), 7 if self.energy > 40 else 2),
            (self.zoomies_steps, 4 if self.energy > 60 else 0),
            (self.sit_steps, 16),
            (lambda r: self.sit_steps(self.play_steps(r)), 7),
            (self.stretch_steps, 6),
            (self.hop_steps, 5 if self.energy > 30 else 1),
            (self.nap_steps, 3 if self.energy < 70 else 0),
        ]
        x = self.rng.uniform(0, sum(w for _, w in options))
        for fn, w in options:
            x -= w
            if x <= 0:
                return fn
        return self.idle_steps

    def interrupt(self, builder):
        self.posture = self.infer_posture()
        self.step = None
        self.queue = builder(Routine(self.posture)).steps

    def start_next(self):
        while True:
            if not self.queue:
                self.queue = self.choose()(Routine(self.posture)).steps
            s = self.queue.pop(0)
            if not isinstance(s, Deferred):
                break
            self.queue[0:0] = s.fn(Routine(self.posture)).steps
        self.step = s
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
        if s.duration is not None or s.until is not None:
            idx = self.fi % n
            done = ((s.duration is not None and s.elapsed >= s.duration)
                    or (s.until is not None and s.until()))
        else:
            done = self.fi >= n
            idx = n - 1 if done else self.fi % n
        done = done or s.elapsed > s.max_time
        self.cur = (s.anim, s.frames[idx])

        if done:
            if s.posture:
                self.posture = s.posture
            self.step = None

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
        dist = math.hypot(c[0] - self.x, c[1] - (self.y - self.k(80)))
        if self.cursor_speed > 700 and dist < self.k(900):
            self.interest += dt * (2.0 if dist < self.k(400) else 1.0)
        else:
            self.interest = max(0.0, self.interest - dt * 0.6)
        s = self.step
        busy = s is not None and not s.interruptible
        if self.interest > 0.9 and not busy and not self.airborne and self.posture != "lie":
            self.interest = 0
            self.emit("!", ORANGE, size=0.14)
            self.interrupt(self.chase_steps)

    def petting(self, c, dt):
        wx, wy = self.window_pos()
        on = (wx + self.sw * 0.2 <= c[0] <= wx + self.sw * 0.8
              and wy + self.margin + self.sh * 0.3 <= c[1] <= wy + self.margin + self.sh)
        still = self.cursor_speed < 400
        if on and not self.airborne and self.cur[0] in ("idle", "sit", "sleep", "play") and still:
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
                self.emit("♥", PINK, size=0.13)
                self.energy = min(100, self.energy + 1)

    def update_held(self, c, dt):
        nx = c[0] - self.grab_offset[0]
        ny = c[1] - self.grab_offset[1]
        if dt > 0:
            self.drag_v[0] = self.drag_v[0] * 0.6 + ((nx - self.x) / dt) * 0.4
            self.drag_v[1] = self.drag_v[1] * 0.6 + ((ny - self.y) / dt) * 0.4
        self.x, self.y = nx, ny
        self.cur = ("jump", 2)

    # ------------------------------------------------------------ particles
    def emit(self, text, rgb, size=0.12):
        hx = self.facing * self.sw * 0.18
        self.particles.append({
            "text": text, "rgb": rgb, "size": max(9, round(self.sh * size)),
            "x": hx + self.rng.uniform(-6, 6), "y": -self.sh * 0.78,
            "vx": self.rng.uniform(-8, 8), "vy": -self.rng.uniform(18, 30), "life": 1.8, "age": 0.0,
        })

    def update_particles(self, dt):
        for p in self.particles:
            p["age"] += dt
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
        self.particles = [p for p in self.particles if p["age"] < p["life"]]

    # ------------------------------------------------------------ the user
    def pick_up(self):
        self.held = True
        self.step = None
        self.queue = []
        self.airborne = False
        self.drag_v = [0.0, 0.0]
        self.grab_offset = (0, -round(self.sh * 0.75))  # by the scruff, not by whichever pixel was clicked

    def drop(self):
        self.held = False
        self.posture = "stand"
        self.airborne = True
        cap = self.k(1800)
        self.vx = max(-cap, min(cap, self.drag_v[0]))
        self.vy = max(-cap, min(cap, self.drag_v[1]))
        if abs(self.vx) > 30:
            self.facing = 1 if self.vx > 0 else -1
        self.step = None
        self.queue = self.idle_steps(self.land_steps(Routine("stand"))).steps

    def on_click(self):
        now = self.t
        self.clicks = [t for t in self.clicks if now - t < 1.6] + [now]
        if self.airborne:
            return
        if len(self.clicks) >= 4:
            self.clicks = []
            self.interrupt(self.run_away_steps)
        elif self.cur[0] == "sleep":
            self.emit("!", RED, size=0.16)
            self.energy = max(self.energy, 45)
            self.interrupt(lambda r: self.idle_steps(self.stretch_steps(r)))
        else:
            self.emit("♥", PINK, size=0.14)
            choice = self.rng.random()
            if choice < 0.4:
                self.interrupt(lambda r: self.idle_steps(self.hop_steps(r)))
            elif choice < 0.75:
                self.interrupt(lambda r: self.sit_steps(self.play_steps(r, rounds=1)))
            else:
                self.emit("♪", PURPLE, size=0.12)
                self.interrupt(self.idle_steps)

    def force_nap(self):
        if not self.airborne and not self.held:
            self.interrupt(lambda r: self.nap_steps(r, self.rng.uniform(40, 90)))

    def play(self):
        if not self.airborne and not self.held:
            self.interrupt(lambda r: self.sit_steps(self.play_steps(r, rounds=2)))

    def come_here(self):
        if not self.airborne and not self.held:
            self.interrupt(self.chase_steps)
