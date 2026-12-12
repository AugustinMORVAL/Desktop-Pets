"""A pet's life on screen, without Qt (see docs/adr/0001-qt-free-core-behind-qt-adapters.md)."""
from typing import Callable, Literal

Posture = Literal["stand", "sit", "lie"]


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
