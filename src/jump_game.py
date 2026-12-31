"""The little game of the break: a pet runs, you make it jump over what is in the way. Or it strolls: nothing speeds up,
nothing is counted, and it goes on until the user has had enough.
No Qt here (docs/adr/0001): time comes in through advance(dt). Lengths are squares of the scene's grid."""
import random
from dataclasses import dataclass

WIDTH = 320      # of the scene: things come in at its right edge
PET_X = 58       # the pet stays there, the room goes by
PET_HALF = 9     # half of what can bump into things: less than the drawing, so close calls are yours
JUMP_H = 48      # how high a jump goes
# How long it lasts, at the slowest and at the fastest. Speed alone would make the game easier: things pass under
# the pet sooner. Snappier jumps, as high as before, leave less and less room for error.
AIR, AIR_FAST = 0.64, 0.42
AGAIN = 0.8      # a second jump, taken in the air, against the first
SLOWEST, FASTEST, RAMP = 150, 380, 3.5  # squares a second, and how much faster each second: about a minute to the top
EARLY = 0.13     # s: a jump asked for just before landing still counts
STEP = 1 / 120

# what is in the way: name -> (width, height to clear, score from which it shows up)
THINGS = {"yarn": (13, 11, 0), "books": (20, 11, 0), "box": (18, 15, 50), "puddle": (30, 2, 100), "plant": (13, 22, 160),
          "tower": (18, 54, 260), "pair": (38, 22, 380), "lamp": (24, 0, 480)}
TWICE = {"tower"}      # too high for one jump
HANGS = {"lamp": 26}   # from the ceiling: how high a pet can be and still pass under it
UP = {True: 0.9, False: 0.5}     # from the ground to the top of a jump, taken twice or once, in AIRs
DOWN = {True: 0.65, False: 0.5}  # and back
SPARE = ((0.5, 1.2), (0.16, 0.55))   # s between landing and the next jump, at the slowest and at the fastest

# a stroll
STROLL, STROLL_SLOW = 45, 24  # squares a second; slow: with less motion, and no hop of its own
HOP = 1.2        # s: a slow, round jump, long enough to pass over any of these
GENTLE = ("yarn", "books", "box", "puddle", "plant")
APART = (260, 520)  # squares between two things


def first_mode(saved, best, less_motion):
    """"stroll" or "run", as the game opens: what was picked last; else a stroll, unless they already played to run."""
    return saved if saved in ("stroll", "run") else "run" if best and not less_motion else "stroll"


@dataclass
class Thing:
    kind: str
    x: float  # its left side

    @property
    def width(self):
        return THINGS[self.kind][0]

    @property
    def height(self):
        return THINGS[self.kind][1]


class JumpGame:
    def __init__(self, rng=random):
        self.rng = rng
        self.stroll = self.slow = False  # set before reset()
        self.reset()

    def reset(self):
        self.state = "ready"  # "ready" | "running" | "over"
        self.run = 0.0        # how far the pet has run
        self.speed = SLOWEST if not self.stroll else STROLL_SLOW if self.slow else STROLL
        self.up, self.vy = 0.0, 0.0  # the pet's height and speed upwards
        self.lasts = self.gravity = 0.0  # of the jump going on
        self.jumps = 0        # since it left the ground
        self.asked = 0.0      # s left for a jump asked for in the air
        self.things = []
        self.next, self.next_in = self._pick(), WIDTH * 0.7  # the next thing, and how far until it comes in
        self.left_over = 0.0

    @property
    def hard(self):
        """From 0, at the slowest, to 1."""
        return (self.speed - SLOWEST) / (FASTEST - SLOWEST)

    def air(self):
        """How long a jump lasts now."""
        return HOP if self.stroll else AIR + (AIR_FAST - AIR) * self.hard

    @property
    def score(self):
        return int(self.run / 10)

    def press(self):
        """The one button: starts, then jumps; again in the air, higher."""
        if self.state == "over":
            self.reset()
        if self.state == "ready":
            self.state = "running"
        elif self.jumps == 1 and not self._landing():
            self.vy, self.jumps = self.gravity * self.lasts / 2 * AGAIN, 2
        else:
            self.asked = EARLY

    def _landing(self):
        """About to touch the ground: a press now is for the next jump."""
        return self.vy < 0 and self.up < -self.vy * EARLY

    def advance(self, dt):
        """In small steps of the same length, so a slow computer plays the same game."""
        self.left_over += min(dt, 0.1)
        while self.left_over >= STEP:
            self.left_over -= STEP
            if self.state == "running":
                self._step()

    def _step(self):
        if not self.stroll:
            self.speed = min(FASTEST, self.speed + RAMP * STEP)
        by = self.speed * STEP
        self.run += by
        if self.stroll and not self.slow and any(0 < t.x + t.width / 2 - PET_X <= self.speed * HOP / 2 for t in self.things):
            self.asked = EARLY  # it hops over by itself; too late for one, it just brushes past
        if self.asked > 0 and self.up == 0:
            self.lasts = self.air()
            self.gravity = 8 * JUMP_H / self.lasts ** 2
            self.vy, self.asked, self.jumps = self.gravity * self.lasts / 2, 0.0, 1
        self.asked = max(0.0, self.asked - STEP)
        if self.vy or self.up:
            self.up += self.vy * STEP
            self.vy -= self.gravity * STEP
            if self.up <= 0:
                self.up, self.vy, self.jumps = 0.0, 0.0, 0
        for t in self.things:
            t.x -= by
        self.things = [t for t in self.things if t.x > -60]
        self.next_in -= by
        if self.next_in <= 0:
            kind, self.next = self.next, self._pick()
            self.things.append(Thing(kind, WIDTH))
            if self.stroll:
                self.next_in = THINGS[kind][0] + self.rng.uniform(*APART)
                return
            # always room to land and jump again, whatever the speed; less and less to spare
            low, high = (a + (b - a) * self.hard for a, b in zip(*SPARE))
            self.next_in = THINGS[kind][0] + self.speed * (
                (DOWN[kind in TWICE] + UP[self.next in TWICE]) * self.air() + self.rng.uniform(low, high))
        if not self.stroll and any(self._bumps(t) for t in self.things):
            self.state = "over"

    def _pick(self):
        if self.stroll:
            return self.rng.choice(GENTLE)
        return self.rng.choice([k for k, (_, _, since) in THINGS.items() if self.score >= since])

    def _bumps(self, t):
        beside = t.x < PET_X + PET_HALF and t.x + t.width > PET_X - PET_HALF
        return beside and (self.up > HANGS[t.kind] if t.kind in HANGS else self.up < t.height)
