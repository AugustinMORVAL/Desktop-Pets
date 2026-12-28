"""The little game a finished focus opens: a pet runs, you make it jump over what lies on the floor.
No Qt here (docs/adr/0001): time comes in through advance(dt). Lengths are squares of the scene's grid."""
import random
from dataclasses import dataclass

WIDTH = 320      # of the scene: things come in at its right edge
PET_X = 58       # the pet stays there, the room goes by
PET_HALF = 9     # half of what can bump into things: less than the drawing, so close calls are yours
JUMP_H, AIR = 48, 0.64  # how high a jump goes, and how long it lasts
GRAVITY = 8 * JUMP_H / AIR ** 2
SLOWEST, FASTEST, RAMP = 130, 255, 1.4  # squares a second, and how much faster each second
EARLY = 0.13     # s: a jump asked for just before landing still counts
STEP = 1 / 120

# what lies about: name -> (width, height to clear, score from which it shows up)
THINGS = {"yarn": (13, 11, 0), "books": (20, 11, 0), "box": (18, 15, 60), "puddle": (30, 2, 120), "plant": (13, 22, 220)}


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
        self.reset()

    def reset(self):
        self.state = "ready"  # "ready" | "running" | "over"
        self.run = 0.0        # how far the pet has run
        self.speed = SLOWEST
        self.up, self.vy = 0.0, 0.0  # the pet's height and speed upwards
        self.asked = 0.0      # s left for a jump asked for in the air
        self.things = []
        self.next_in = WIDTH * 0.9  # how far until the next thing comes in
        self.left_over = 0.0

    @property
    def score(self):
        return int(self.run / 10)

    def press(self):
        """The one button: starts, then jumps."""
        if self.state == "over":
            self.reset()
        if self.state == "ready":
            self.state = "running"
        else:
            self.asked = EARLY

    def advance(self, dt):
        """In small steps of the same length, so a slow computer plays the same game."""
        self.left_over += min(dt, 0.1)
        while self.left_over >= STEP:
            self.left_over -= STEP
            if self.state == "running":
                self._step()

    def _step(self):
        self.speed = min(FASTEST, self.speed + RAMP * STEP)
        by = self.speed * STEP
        self.run += by
        if self.asked > 0 and self.up == 0:
            self.vy, self.asked = GRAVITY * AIR / 2, 0.0
        self.asked = max(0.0, self.asked - STEP)
        if self.vy or self.up:
            self.up += self.vy * STEP
            self.vy -= GRAVITY * STEP
            if self.up <= 0:
                self.up = self.vy = 0.0
        for t in self.things:
            t.x -= by
        self.things = [t for t in self.things if t.x > -60]
        self.next_in -= by
        if self.next_in <= 0:
            kind = self.rng.choice([k for k, (_, _, since) in THINGS.items() if self.score >= since])
            self.things.append(Thing(kind, WIDTH))
            # room to land and see the next one coming, whatever the speed
            self.next_in = THINGS[kind][0] + self.speed * (AIR + self.rng.uniform(0.4, 1.3))
        if any(self._bumps(t) for t in self.things):
            self.state = "over"

    def _bumps(self, t):
        return t.x < PET_X + PET_HALF and t.x + t.width > PET_X - PET_HALF and self.up < t.height
