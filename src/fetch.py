"""Fetch: a ball the user throws, and one pet that brings it back.
No Qt here (docs/adr/0001): the pet does the running (pet_life.py), ball.py shows the ball and its mouth."""
import math

from pet_life import GRAVITY, PetLife

LEAVES = 60  # s untouched, and the ball goes away by itself
CELLS = 10   # the ball's drawing is this many squares wide


class Ball:
    """x = its centre, y = where it touches the floor. rest: waiting for the user; held: in the user's hand;
    thrown: for the pet to get; carried: in the pet's mouth."""
    # it falls, and meets walls, gaps and ledges, just as a pet does
    screens, x_bounds, clamp_x = PetLife.screens, PetLife.x_bounds, PetLife.clamp_x
    ground_at, across, k = PetLife.ground_at, PetLife.across, PetLife.k
    physics, update_held = PetLife.physics, PetLife.update_held
    step, facing = None, 1  # what physics() reads of a pet that walks

    def __init__(self, life):
        """In front of this pet, falling from the height of its head."""
        self.world = life.world
        self.set_size(life)
        self.gentle = False  # less motion: it rolls a little, and never flies or bounces
        self.state, self.idle = "rest", 0.0
        self.x, self.y = life.x + life.facing * life.sw * 0.7, life.y - life.sh
        self.vx = self.vy = 0.0
        self.airborne = True
        self.lag = None  # from the mouth to where it was picked up, shrinking
        self.origin = (self.x, self.y)  # where it was last thrown from, and the floor there
        self.grab_offset, self.drag_v = (0, 0), [0.0, 0.0]

    def set_size(self, life):
        self.scale = life.scale  # gravity and speeds as for this pet
        self.px = max(2, round(life.sh / 45))
        self.sw = CELLS * self.px

    # ------------------------------------------------------------ the user
    def hold(self, x, y):
        """In hand, by the point grabbed."""
        self.state, self.airborne = "held", False
        self.grab_offset, self.drag_v = (x - self.x, y - self.y), [0.0, 0.0]

    def release(self):
        """Thrown as the hand was moving, like a pet."""
        cap = self.k(200 if self.gentle else 1800)
        vx, vy = (max(-cap, min(cap, v)) for v in self.drag_v)
        self.throw(vx, 0.0 if self.gentle else vy)

    def toss(self):
        """A gentle throw by itself, to the side with more room."""
        self.x = self.inside(self.x)
        room = next(g for g in self.screens() if g.left <= self.x <= g.right)
        way = 1 if self.x < (room.left + room.right) / 2 else -1
        self.throw(way * self.k(200), 0.0) if self.gentle else self.throw(way * self.k(560), -self.k(800))

    def throw(self, vx, vy):
        self.x = self.clamp_x(self.inside(self.x))
        self.origin = (self.x, self.ground_at(self.x))
        self.state, self.vx, self.vy, self.airborne = "thrown", vx, vy, True

    # ------------------------------------------------------------ the pet
    def pick_up(self):
        self.state, self.airborne, self.lag = "carried", False, None

    def put_down(self, state="rest"):
        """Out of its mouth. "thrown": lost on the way, to be picked up again."""
        self.state, self.vx, self.vy, self.airborne = state, 0.0, 0.0, True

    # ------------------------------------------------------------ time
    def advance(self, dt, world, mouth=None):
        """mouth: where the pet carrying it has it, on the screen."""
        dt = min(0.1, max(0.0, dt))
        self.world = world
        self.idle = self.idle + dt if self.state == "rest" else 0.0
        if self.state == "held":
            self.update_held(world.cursor, dt)
        elif self.state == "carried":
            if mouth:
                x, y = mouth[0], mouth[1] + self.sw / 2
                lag = self.lag or (self.x - x, self.y - y)
                self.lag = [v * 0.75 ** (dt / 0.016) for v in lag]  # lifted, not jumping there
                self.x, self.y = x + self.lag[0], y + self.lag[1]
        else:
            self.tumble(dt)

    def moving(self):
        return self.state in ("held", "carried") or self.airborne or bool(self.vx)

    def inside(self, x):
        """x, or the nearest place on a screen: not behind a Dock between two of them, nor on one unplugged."""
        rects = self.screens()
        if any(g.left <= x <= g.right for g in rects):
            return x
        return min((e for g in rects for e in (g.left, g.right)), key=lambda e: abs(e - x))

    def tumble(self, dt):
        """Fall, bounce and roll."""
        self.x = self.inside(self.x)
        vx, vy, flying = self.vx, self.vy, self.airborne
        self.physics(dt)
        if self.airborne:
            if not flying:  # rolled off a ledge
                self.vx = vx
        elif flying:  # landed; physics() stops a pet there
            hit = vy + GRAVITY * self.scale * dt
            self.vx = 0.8 * vx
            if hit > self.k(250) and not self.gentle:
                self.airborne, self.vy = True, -0.55 * hit
        elif vx:
            self.vx = vx * 0.35 ** dt if abs(vx) > self.k(30) else 0.0
            x = self.across(self.x + self.vx * dt, vx)
            if x != self.clamp_x(x) or self.ground_at(x) < self.y - 2:  # a wall, or a higher floor
                self.vx *= -0.3
            else:
                self.x = x


class Fetch:
    """`ball`: the Ball out, or None; `pet`: who fetches it. Subscribers get a call when either changes."""

    def __init__(self, shop):
        self.shop = shop
        self.ball = self.pet = None
        self.asked = None  # the pet the user asked, which goes before the nearest
        self.subscribers = []
        shop.subscribe(self._shop_changed)

    # reading
    def subscribe(self, fn):
        self.subscribers.append(fn)

    def available(self) -> bool:
        """Not while pets are asked to be quiet: a focus, a rough day, an exercise."""
        return bool(self.shop.on_screen()) and not self.shop.quiet

    # commands
    def start(self, pet=None):
        """A ball appears near this pet, else near the one closest to the cursor. If it is there already: throw(), for
        this pet to fetch."""
        if self.ball:
            self.asked = pet or self.asked
            self.throw()
        elif self.available():
            self.asked = pet
            self.pet = self._who(*self.shop.stage.life(self.shop.on_screen()[0]).world.cursor)
            self.ball = Ball(self.shop.stage.life(self.pet))
            self.ball.gentle = self.shop.less_motion
            self._give()
            self.shop.stage.perform(self.pet, "fetch")
            self.shop.stage.say(self.pet, "Drag the ball and let go, or just click it.")
            self._changed()

    def throw(self):
        """By itself, without the mouse."""
        if self.ball.state != "carried":
            self.ball.toss()
            self._send()

    def release(self):
        """The user let go of it."""
        self.ball.release()
        self._send()

    def stop(self):
        """The ball goes away."""
        if self.ball:
            self.ball = self.pet = self.asked = None
            self._give()
            self._changed()

    def advance(self, dt, world, mouth=None):
        self.ball.advance(dt, world, mouth)
        if self.ball.idle > LEAVES:
            self.stop()

    # inside
    def _who(self, x, y):
        here, life = self.shop.on_screen(), self.shop.stage.life
        return self.asked if self.asked in here else min(here, key=lambda p: math.hypot(life(p).x - x, life(p).y - y))

    def _give(self):
        """The one that fetches knows about the ball, the others don't."""
        for p in self.shop.out():
            self.shop.stage.life(p).ball = self.ball if p == self.pet else None

    def _send(self):
        self.pet = self._who(self.ball.x, self.ball.y)
        self._give()
        self.shop.stage.perform(self.pet, "fetch")

    def _shop_changed(self):
        if not self.ball:
            return
        if not self.available():
            self.stop()
            return
        self.ball.gentle = self.shop.less_motion
        if self.pet not in self.shop.on_screen():  # gone home, on the cushion, renamed: another one goes on
            if self.ball.state == "carried":
                self.ball.put_down("thrown")
            self._send()
            self._changed()
        self.ball.set_size(self.shop.stage.life(self.pet))

    def _changed(self):
        for fn in list(self.subscribers):
            fn()


def mouth(spans):
    """(x, y) of a pet's mouth in a frame, given the rows it is drawn on as (x, y, w, h): a little under the foremost
    point of its upper half, wherever a sheet has it. Sheets face right."""
    top, bottom = min(s[1] for s in spans), max(s[1] + s[3] for s in spans)
    head = [s for s in spans if s[1] < top + 0.6 * (bottom - top)]
    front, back = max(s[0] + s[2] for s in head), min(s[0] for s in head)
    nose = [s for s in head if s[0] + s[2] >= front - 0.04 * (front - back)]
    return front, sum(s[1] + s[3] / 2 for s in nose) / len(nose) + 0.12 * (bottom - top)
