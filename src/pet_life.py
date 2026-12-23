"""A pet's life on screen, without Qt (see docs/adr/0001-qt-free-core-behind-qt-adapters.md)."""
import math
from dataclasses import dataclass, replace
from typing import Callable, Literal

Posture = Literal["stand", "sit", "lie"]

REF_H = 200  # sheets differ in resolution; sizes are relative to a frame this tall
# Speeds are in source-sprite pixels per second; multiplied by the display scale.
WALK = 120
RUN = 430
GRAVITY = 2600


# ---------------------------------------------------------------- steps: what a pet can be doing
@dataclass(frozen=True)
class Pose:
    """Frames of `anim` played once, or looped for `hold` seconds. A firm pose is never cut by curiosity."""
    anim: str
    frames: tuple[int, ...]
    fps: float
    hold: float | None = None
    posture: Posture | None = None  # set once played
    firm: bool = False


@dataclass(frozen=True)
class Move:
    """Walk or run until x reaches `to`, or for `for_` seconds."""
    gait: Literal["walk", "run"]
    fps: float
    speed: float
    to: float | None = None
    for_: float | None = None
    face: Literal["target", "random", "away"] = "target"  # away: from the cursor
    at_wall: Literal["stop", "turn"] = "stop"


@dataclass(frozen=True)
class Airborne:
    """In the air until landing; launched with velocity (vx, vy) if given."""
    launch: tuple[float, float] | None = None


@dataclass(frozen=True)
class Chase:
    """Run after the cursor until within reach, at a wall, or after max_time."""
    max_time: float = 9.0


@dataclass(frozen=True)
class Sleep:
    """Sleep `length` seconds, restoring energy, z's floating up."""
    length: float


@dataclass(frozen=True)
class Breathe:
    """Sit, swelling and shrinking for `length` seconds, for the user to breathe along with."""
    length: float


# Breathing: a full breath in, a little more on top, a long breath out (cyclic sighing), 6 breaths a minute.
BREATH_IN, BREATH_TOP, BREATH_OUT = 3.0, 1.0, 6.0
BREATH = BREATH_IN + BREATH_TOP + BREATH_OUT
SETTLE, THANKS = 4.0, 3.0  # s before the first breath and after the last one
EMPTY, NEARLY = 0.84, 0.96  # the pet's size with its lungs empty, and before the little more; full is 1


def breathing_time(seconds):
    """How long a Breathe lasts: whole breaths filling about `seconds`, with its start and end."""
    return SETTLE + max(1, round(seconds / BREATH)) * BREATH + THANKS


def breath(t, length):
    """(how big the pet is drawn, what it says) `t` seconds into a Breathe of `length`."""
    def ease(a, b, k):
        return a + (b - a) * (1 - math.cos(math.pi * min(1.0, max(0.0, k)))) / 2
    if t < SETTLE:
        return ease(1.0, EMPTY, t / SETTLE), "Breathe out…"
    if t >= length - THANKS:
        return ease(EMPTY, 1.0, (t - length + THANKS) / (THANKS / 2)), "Well done"
    t = (t - SETTLE) % BREATH
    if t < BREATH_IN:
        return ease(EMPTY, NEARLY, t / BREATH_IN), "Breathe in…"
    if t < BREATH_IN + BREATH_TOP:
        return ease(NEARLY, 1.0, (t - BREATH_IN) / BREATH_TOP), "…a little more"
    return ease(1.0, EMPTY, (t - BREATH_IN - BREATH_TOP) / BREATH_OUT), "…and slowly out"


# How lively pets are: what each thing they may choose weighs, against "balanced". The user picks one of the
# first three; "still" (less motion) keeps a pet in its place, "asleep" is for focus and quiet time.
PACES = {
    "calm": {"wander": 0.6, "dash": 0, "zoomies": 0, "hop": 0, "play": 0.4, "sit": 2, "nap": 4},
    "balanced": {},
    "playful": {"idle": 0.6, "dash": 2.5, "zoomies": 3, "hop": 2.5, "play": 2, "nap": 0.4},
    "still": {},
    "asleep": {},
}
RESTFUL = ("still", "asleep")  # paces at which a pet never walks about on its own
CALM_STEP = 0.65  # a calm pet's walk, against its usual one

MAX_STEP = 20.0  # safety net: no step lasts longer


def limit_of(kind):
    """Safety net: the longest a step may run (a nap runs its full length)."""
    if isinstance(kind, Chase):
        return kind.max_time
    if isinstance(kind, (Sleep, Breathe)):
        return kind.length + 1
    return MAX_STEP


def posture_of(kind):
    match kind:
        case Pose():
            return kind.posture
        case Sleep():
            return "lie"
        case Breathe():
            return "sit"
        case Move() | Airborne() | Chase():
            return "stand"


def distractible(kind) -> bool:
    """Whether curiosity may cut this step short to chase the cursor."""
    match kind:
        case Pose():
            return not kind.firm
        case Move():
            return True
        case Airborne() | Chase() | Sleep() | Breathe():
            return False


# How fast each animation runs through its frames on screen (frames a second), as the behaviours below play them:
# for previews that should look like the real thing. Keep in step with the fps passed to Pose and Move.
SCREEN_FPS = {"idle": 7, "walk": 10, "run": 14, "sit": 9, "sleep": 4, "jump": 10, "play": 9, "stretch": 6}

# (from, to) -> the transition's (anim, frames, fps); only its last step sets the target posture
TRANSITIONS = {
    ("sit", "stand"): [("sit", (5, 4, 3, 2, 1, 0), 11)],
    ("lie", "stand"): [("sleep", (5, 4, 3, 2, 1, 0), 8), ("sit", (2, 1, 0), 9)],
    ("stand", "sit"): [("sit", (0, 1, 2, 3, 4, 5), 9)],
    ("lie", "sit"): [("sleep", (3, 2, 1, 0), 7), ("sit", (3, 4, 5), 8)],
    ("stand", "lie"): [("sit", (0, 1, 2), 8), ("sleep", (0, 1, 2, 3, 4, 5), 4)],
    ("sit", "lie"): [("sit", (5, 4, 3), 8), ("sleep", (0, 1, 2, 3, 4, 5), 4)],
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
            self._steps.append(Pose(anim, frames, fps, posture=p if i == len(seq) - 1 else None))
        self._end = p
        return self

    def do(self, p: Posture, *steps) -> "Routine":
        """Go to posture p, then perform the steps in it."""
        self.to(p)
        for s in steps:
            if isinstance(s, Pose) and s.posture is None:
                s = replace(s, posture=p)
            elif posture_of(s) != p:
                raise ValueError(f"{s} planned while {p!r}")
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
    kind: Literal["call", "treat", "play", "nap", "breathe", "stretch", "notice"]
    seconds: float = 60  # breathe: for about how long


@dataclass(frozen=True)
class Configure:
    size: float | None = None
    chase: bool | None = None
    pace: str | None = None  # a PACES key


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
    swell: float = 1.0                 # the sprite's size, around its feet: breathing
    says: str = ""                     # breathing's cue


RANGE6 = (0, 1, 2, 3, 4, 5)
RED, ORANGE, PINK, PURPLE, BLUE = (230, 80, 60), (240, 170, 40), (240, 90, 130), (160, 110, 220), (120, 150, 230)


# ---------------------------------------------------------------- a pet's life
class PetLife:
    """Everything a pet does on screen. Time only moves through advance(dt); every draw goes through rng."""

    def __init__(self, frame_size, world, *, size, chase, rng, pace="balanced"):
        if not frame_size[0] or not frame_size[1]:
            raise ValueError(f"empty frame size {frame_size}")
        self.src_w, self.src_h = frame_size
        self.rng = rng
        self.world = world
        self.chase_enabled = chase
        self.pace = pace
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
        self.step_t = 0.0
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
        if pace == "still":  # no dropping in: already there
            self.y, self.airborne, self.queue, self.cur = self.ground_at(self.x), False, [], ("idle", 0)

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
            case Command(kind, seconds):
                {"call": self.come_here, "treat": self.treat, "play": self.play, "nap": self.force_nap,
                 "breathe": lambda: self.breathe(seconds), "stretch": self.stretch, "notice": self.notice}[kind]()
            case Configure(size, chase, pace):
                if size is not None:
                    self.set_size(size)
                if chase is not None:
                    self.chase_enabled = chase
                if pace is not None and pace != self.pace:
                    self.set_pace(pace)
        return self.frame()

    def frame(self):
        x, y = self.window_pos()
        s = self.step
        swell, says = breath(self.step_t, s.length) if isinstance(s, Breathe) and not self.held else (1.0, "")
        return Frame(self.override or self.cur, self.facing, (x, y, self.sw, self.sh + self.margin),
                     tuple(Particle(p["text"], p["rgb"], max(0.0, 1 - p["age"] / p["life"]), p["size"],
                                    self.sw / 2 + p["x"], self.margin + self.sh + p["y"])
                           for p in self.particles), swell, says)

    def wants_fast(self):
        """Whether the next ticks need the full rate: the pet moves, is in the air or held, or animates
        quickly. Drifting particles (a sleeper's z's) look fine at the slow rate."""
        s = self.step
        return (self.held or self.airborne or s is None or isinstance(s, (Move, Chase))
                or (isinstance(s, Pose) and s.fps >= 8))

    def set_frame_size(self, frame_size):
        """The frames were cut anew: same height on screen, new shape."""
        size = self.scale * self.src_h / REF_H
        self.src_w, self.src_h = frame_size
        self.set_size(size)

    def set_pace(self, pace):
        """Falling asleep, waking up and keeping still show at once; the rest from the pet's next choice on."""
        was, self.pace = self.pace, pace
        if self.airborne or self.held or self.breathing():
            return
        if pace in RESTFUL:
            self.interrupt(self.choose())
        elif was == "asleep":
            self.stretch()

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
        return r.do("stand", Pose("idle", tuple(seq), 7))

    def wander_steps(self, r, fast=False):
        lo, hi = self.x_bounds()
        dist = self.rng.uniform(self.k(250), self.k(1100)) * (1.8 if fast else 1)
        direction = self.rng.choice((-1, 1))
        if self.x + direction * dist > hi or self.x + direction * dist < lo:
            direction = -direction
        target = min(hi, max(lo, self.x + direction * dist))
        calm = CALM_STEP if self.pace == "calm" else 1
        r.do("stand", Move("run", 14, RUN, to=target) if fast
             else Move("walk", 10 * calm, WALK * calm, to=target))
        if fast and self.rng.random() < 0.5:
            r = self.jump_steps(r, self.facing * self.k(260), -self.k(900))
        return r

    def zoomies_steps(self, r):
        return r.do("stand", Move("run", 15, RUN * 1.15, for_=self.rng.uniform(2.0, 4.5), face="random",
                                  at_wall="turn"),
                    Pose("idle", (0,) * 6, 7))

    def sit_steps(self, r):
        r.do("sit", Pose("sit", (5,), 2, hold=self.rng.uniform(3, 9)))
        if self.rng.random() < 0.45:
            self.play_steps(r).do("sit", Pose("sit", (5,), 2, hold=self.rng.uniform(1.5, 4)))
        return r

    def play_steps(self, r, rounds=None):
        for _ in range(rounds or self.rng.randint(1, 3)):
            r.do("sit", Pose("play", (0, 1, 2, 3, 4, 3, 4, 5), 9),
                 Pose("play", (5,), 2, hold=self.rng.uniform(0.2, 0.9)))
        return r

    def stretch_steps(self, r):
        return r.do("stand", Pose("stretch", (0, 1, 2, 3, 3, 4, 4, 4, 3, 3, 4, 4, 2, 5, 5, 0), 6))

    def nap_steps(self, r, length=None):
        r.do("lie", Sleep(length or self.rng.uniform(25, 70))).to("stand")
        if self.rng.random() < 0.7:
            self.stretch_steps(r)
        return r

    def rest_steps(self, r):
        """Keeping its place: mostly sitting, sometimes lying down."""
        if self.rng.random() < 0.7:
            return r.do("sit", Pose("sit", (5,), 2, hold=self.rng.uniform(12, 19)))
        return r.do("lie", Sleep(self.rng.uniform(40, 90)))

    def hop_steps(self, r):
        return self.jump_steps(r, self.facing * self.k(self.rng.uniform(0, 260)),
                               -self.k(self.rng.uniform(650, 950)))

    def jump_steps(self, r, vx, vy):
        r.do("stand", Pose("jump", (0, 1), 10), Airborne(launch=(vx, vy)))
        return self.land_steps(r, air=False)

    def land_steps(self, r, air=True):
        if air:
            r.do("stand", Airborne())
        return r.do("stand", Pose("jump", (4, 5), 10, firm=True))

    def chase_steps(self, r):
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
        return r.do("stand", Chase()).defer(after)

    def run_away_steps(self, r):
        r.do("stand", Move("run", 16, RUN * 1.3, for_=self.rng.uniform(1.2, 2.2), face="away", at_wall="turn"),
             Pose("idle", (0,) * 8, 7))
        return self.sit_steps(r)

    # ------------------------------------------------------------ brain
    def choose(self):
        if self.pace == "asleep":
            return lambda r: r.do("lie", Sleep(self.rng.uniform(120, 300)))
        if self.pace == "still":
            return self.rest_steps
        if self.energy < 25 and self.rng.random() < 0.75:
            return self.nap_steps
        options = [
            ("idle", self.idle_steps, 22),
            ("wander", self.wander_steps, 30),
            ("dash", lambda r: self.wander_steps(r, fast=True), 7 if self.energy > 40 else 2),
            ("zoomies", self.zoomies_steps, 4 if self.energy > 60 else 0),
            ("sit", self.sit_steps, 16),
            ("play", lambda r: self.sit_steps(self.play_steps(r)), 7),
            ("stretch", self.stretch_steps, 6),
            ("hop", self.hop_steps, 5 if self.energy > 30 else 1),
            ("nap", self.nap_steps, 3 if self.energy < 70 else 0),
        ]
        likes = PACES[self.pace]
        options = [(fn, w * likes.get(name, 1)) for name, fn, w in options]
        x = self.rng.uniform(0, sum(w for _, w in options))
        for fn, w in options:
            x -= w
            if x <= 0:
                return fn
        return self.idle_steps

    def interrupt(self, builder):
        s = self.step
        if isinstance(s, Pose) and s.firm:  # a landing: let it finish, the rest waits for it
            self.queue = builder(Routine(s.posture)).steps
            return
        self.step = None
        if isinstance(s, Pose) and s.posture is None:
            # halfway through a posture change (only its last step sets a posture): finish it from here
            # rather than guess the posture from the frame and play the change again
            last = self.queue[0]
            self.queue = [replace(s, frames=s.frames[self.fi:]), last] + builder(Routine(last.posture)).steps
            return
        self.posture = self.infer_posture()
        self.queue = builder(Routine(self.posture)).steps

    # ------------------------------------------------------------ performing steps
    def start_next(self):
        while True:
            if not self.queue:
                self.queue = self.choose()(Routine(self.posture)).steps
            s = self.queue.pop(0)
            if not isinstance(s, Deferred):
                break
            self.queue[0:0] = s.fn(Routine(self.posture)).steps
        self.step = s
        self.step_t = 0.0
        self.fi = 0
        self.frame_t = 0.0
        self.hit_wall = False
        match s:
            case Move(face="target", to=to) if to is not None:
                self.facing = 1 if to > self.x else -1
            case Move(face="random"):
                self.facing = self.rng.choice((-1, 1))
            case Move(face="away"):
                self.facing = -1 if self.world.cursor[0] > self.x else 1
            case Airborne(launch=(vx, vy)):
                self.vx, self.vy = vx, vy
                if vx:
                    self.facing = 1 if vx > 0 else -1
                self.airborne = True
                self.posture = "stand"

    def look(self, s):
        """The step's (anim, frames, fps, speed) right now."""
        match s:
            case Pose():
                return s.anim, s.frames, s.fps, 0.0
            case Move():
                return s.gait, RANGE6, s.fps, s.speed
            case Chase():
                if self.pace != "calm" and abs(self.world.cursor[0] - self.x) > self.k(320):
                    return "run", RANGE6, 15, RUN
                return "walk", RANGE6, 11, WALK * 1.3
            case Sleep():
                return "sleep", (3, 4, 5, 4), 0.9, 0.0
            case Breathe():
                return "sit", (5,), 2, 0.0
            case Airborne():
                if self.vy < -self.k(150):
                    return "jump", (2,), 10, 0.0
                near = self.ground_at(self.x) - self.y < self.k(45)
                return "jump", (4 if self.vy > 0 and near else 3,), 10, 0.0

    def ended(self, s):
        """Whether a looping step is over."""
        match s:
            case Pose():
                return self.step_t >= s.hold
            case Move():
                return ((s.to is not None and abs(self.x - s.to) < self.k(6)) or self.hit_wall
                        or (s.for_ is not None and self.step_t >= s.for_))
            case Airborne():
                return not self.airborne
            case Chase():
                return abs(self.world.cursor[0] - self.x) < self.k(30) or self.hit_wall
            case Sleep() | Breathe():
                return self.step_t >= s.length

    def run_step(self, dt):
        if self.step is None:
            self.start_next()
        s = self.step
        self.step_t += dt
        match s:
            case Sleep():
                self.energy = min(100, self.energy + dt * 100 / max(20, s.length))
                self.zzz_t += dt
                if self.zzz_t > 1.6 and self.pace not in RESTFUL:  # nothing drifting up while you work
                    self.zzz_t = 0
                    self.emit(self.rng.choice("zZ"), BLUE, size=0.11)
            case Chase():
                self.facing = 1 if self.world.cursor[0] - self.x > 0 else -1
        anim, frames, fps, speed = self.look(s)

        if speed and not self.airborne:
            lo, hi = self.x_bounds()
            nx = self.x + self.facing * self.k(speed) * dt
            if nx <= lo or nx >= hi:
                nx = min(hi, max(lo, nx))
                if isinstance(s, Move) and s.at_wall == "turn":
                    self.facing = -self.facing
                else:
                    self.hit_wall = True
            self.x = nx

        self.frame_t += dt
        period = 1.0 / fps
        while self.frame_t >= period:
            self.frame_t -= period
            self.fi += 1
        n = len(frames)
        if isinstance(s, Pose) and s.hold is None:  # played once
            done = self.fi >= n
            idx = n - 1 if done else self.fi % n
        else:
            idx = self.fi % n
            done = self.ended(s)
        done = done or self.step_t > limit_of(s)
        self.cur = (anim, frames[idx])

        if done:
            self.posture = posture_of(s) or self.posture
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
        if not self.chase_enabled or self.chase_cooldown > 0 or self.pace in ("calm", *RESTFUL):
            self.interest = 0
            return
        dist = math.hypot(c[0] - self.x, c[1] - (self.y - self.k(80)))
        if self.cursor_speed > 700 and dist < self.k(900):
            self.interest += dt * (2.0 if dist < self.k(400) else 1.0)
        else:
            self.interest = max(0.0, self.interest - dt * 0.6)
        busy = self.step is not None and not distractible(self.step)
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
            self.emit("!", RED, size=0.16)
            self.interrupt(self.run_away_steps)
        elif self.cur[0] == "sleep":
            self.emit("!", RED, size=0.16)
            self.energy = max(self.energy, 45)
            self.interrupt(lambda r: self.idle_steps(self.stretch_steps(r)))
        else:
            self.emit("♥", PINK, size=0.14)
            choice = self.rng.random()
            if self.pace in RESTFUL:
                self.interrupt(self.rest_steps)
            elif choice < 0.4:
                self.interrupt(lambda r: self.idle_steps(self.hop_steps(r)))
            elif choice < 0.75:
                self.interrupt(lambda r: self.sit_steps(self.play_steps(r, rounds=1)))
            else:
                self.emit("♪", PURPLE, size=0.12)
                self.interrupt(self.idle_steps)

    def treat(self):
        """Happy: hearts, a little energy and a hop. Never annoying, so it doesn't count as a click."""
        if not self.airborne and not self.held:
            self.emit("♥", PINK, size=0.14)
            self.emit("♪", PURPLE, size=0.12)
            self.energy = min(100, self.energy + 5)
            self.interrupt(self.rest_steps if self.pace in RESTFUL else lambda r: self.idle_steps(self.hop_steps(r)))

    def force_nap(self):
        if not self.airborne and not self.held:
            self.interrupt(lambda r: self.nap_steps(r, self.rng.uniform(40, 90)))

    def play(self):
        if not self.airborne and not self.held:
            self.interrupt(lambda r: self.sit_steps(self.play_steps(r, rounds=2)))

    def come_here(self):
        if not self.airborne and not self.held:
            self.interrupt(self.chase_steps)

    def breathing(self):
        """Breathing with the user, or about to."""
        return any(isinstance(s, Breathe) for s in (self.step, *self.queue))

    def breathe(self, seconds):
        """Breathe with the user; a click ends it early, like anything else a pet does."""
        if not self.airborne and not self.held:
            self.interrupt(lambda r: r.do("sit", Breathe(breathing_time(seconds)), Pose("sit", (5,), 2, hold=3)))

    def stretch(self):
        if not self.airborne and not self.held:
            self.interrupt(lambda r: self.idle_steps(self.stretch_steps(r)))

    def notice(self):
        """Sit up beside something it has to say, without startling anyone."""
        if not self.airborne and not self.held:
            self.interrupt(lambda r: r.do("sit", Pose("sit", (5,), 2, hold=15)))
