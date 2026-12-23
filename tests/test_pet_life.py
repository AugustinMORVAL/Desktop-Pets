import random

from pet_life import (Command, Configure, PetLife, PointerDown, PointerMove, PointerUp, Rect, World,
                      breathing_time)

LEFT = Rect(0, 0, 1919, 1040)       # floor at y = 1040
RIGHT = Rect(1920, 0, 3839, 1400)   # a lower monitor to its right
FAR = (-5000, -5000)
DT = 1 / 60
RED, ORANGE, PINK = (230, 80, 60), (240, 170, 40), (240, 90, 130)


def world(cursor=FAR, screens=(LEFT,)):
    return World(cursor, screens, screens[0])


def make(seed=1, chase=True, w=None):
    return PetLife((200, 200), w or world(), size=0.45, chase=chase, rng=random.Random(seed))


def run(life, seconds, w=None, every=None):
    w = w or world()
    frames = []
    for i in range(round(seconds / DT)):
        frames.append(life.advance(DT, w(i) if callable(w) else w))
        if every:
            every(life)
    return frames


def settle(life, w=None):
    run(life, 3, w)
    assert not life.airborne


def has(frames, text, rgb):
    return any(p.text == text and p.rgb == rgb for f in frames for p in f.particles)


def pick_up(life, w):
    life.handle(PointerDown(life.x, life.y - 20), w)
    life.handle(PointerMove(life.x + 10, life.y - 20), w)
    assert life.held


def click(life, w):
    life.handle(PointerDown(life.x, life.y - 20), w)
    life.handle(PointerUp(life.x, life.y - 20), w)


def test_dropped_pet_lands_on_floor_of_screen_under_it():
    screens = (LEFT, RIGHT)
    life = make(w=world(screens=screens))
    settle(life, world(screens=screens))
    pick_up(life, world(screens=screens))
    held = world((2500, 300), screens)
    run(life, 1, held)
    life.handle(PointerUp(2500, 300), held)
    w = world((2500, 300), screens)
    while life.airborne:
        life.advance(DT, w)
    assert life.y == RIGHT.bottom and RIGHT.left <= life.x <= RIGHT.right
    x, y, wd, h = life.frame().window
    assert y + h > RIGHT.bottom - 10


def test_walks_off_ledge_onto_lower_monitor():
    screens = (LEFT, RIGHT)
    w = world((3000, 1300), screens)
    life = make(w=w)
    settle(life, w)
    life.x = 1850
    life.handle(Command("call"), w)
    ys = []
    run(life, 4, w, every=lambda life: ys.append(life.y))
    assert life.x > RIGHT.left and life.y == RIGHT.bottom
    assert any(LEFT.bottom < y < RIGHT.bottom for y in ys)  # it fell, it didn't teleport


def test_never_leaves_union_of_screens():
    screens = (LEFT, RIGHT)
    rng = random.Random(7)
    cursor = [1000.0, 900.0]

    def w(i):
        if (i // 300) % 4 == 0:  # waves the mouse every few seconds
            cursor[0] = min(3800, max(0, cursor[0] + rng.uniform(-300, 300)))
            cursor[1] = min(1390, max(0, cursor[1] + rng.uniform(-100, 100)))
        return world(tuple(cursor), screens)
    life = make(seed=3, w=w(0))

    def check(life):
        assert 0 <= life.x <= 3839 and life.y <= 1400

    run(life, 600, w, every=check)


def wave_near(life):
    def w(i):
        return world((life.x + (150 if i % 2 else -150), life.y - 40))
    return w


def test_waving_cursor_fast_makes_pet_chase():
    life = make(seed=2)
    settle(life)  # also lets the start-up chase cool-down pass
    frames = run(life, 3, wave_near(life))
    assert has(frames, "!", ORANGE)
    assert any(f.sprite[0] in ("run", "walk") for f in frames)


def test_chase_off_ignores_waving_cursor():
    life = make(seed=2, chase=False)
    settle(life)
    assert not has(run(life, 5, wave_near(life)), "!", ORANGE)


def test_four_quick_clicks_make_pet_run_away():
    life = make(seed=4)
    w = world()
    settle(life, w)
    for _ in range(4):
        click(life, w)
        life.advance(0.05, w)
    frames = run(life, 3, w)
    assert has(frames, "!", RED)
    assert any(f.sprite[0] == "run" for f in frames)


def test_click_while_sleeping_wakes_and_stretches():
    life = make(seed=5)
    w = world()
    settle(life, w)
    life.handle(Command("nap"), w)
    run(life, 5, w)
    assert life.cur[0] == "sleep"
    click(life, w)
    frames = run(life, 5, w)
    assert has(frames, "!", RED)
    assert any(f.sprite[0] == "stretch" for f in frames)
    assert life.energy >= 45 - 5 * 0.5


def test_resting_cursor_on_idle_pet_purrs():
    life = make(seed=6)
    w = world()
    settle(life, w)
    pick_up(life, w)
    life.handle(PointerUp(life.x, life.y), w)  # dropped in place: lands, then idles
    run(life, 0.5, w)
    x, y, wd, h = life.frame().window
    on_pet = world((x + wd / 2, y + h - 0.4 * life.sh))
    frames = run(life, 2, on_pet)
    assert has(frames, "♥", PINK)
    assert frames[-1].sprite == ("idle", 3)  # eyes closed


def test_throw_velocity_is_capped():
    life = make()
    w = world()
    settle(life, w)
    pick_up(life, w)
    run(life, 0.2, lambda i: world((500 + 400 * i, 100 + 300 * (i % 2))))
    life.handle(PointerUp(0, 0), w)
    cap = life.k(1800)
    assert abs(life.vx) <= cap and abs(life.vy) <= cap and life.airborne


def test_same_seed_same_frames():
    def play(seed):
        life = make(seed=seed)
        w = wave_near(life)
        frames = run(life, 20, lambda i: w(i) if (i // 200) % 3 == 0 else world())
        click(life, world())
        return frames + run(life, 10)
    assert play(9) == play(9)
    assert play(9) != play(10)


def test_frame_is_equal_across_ticks_while_holding_a_pose():
    life = make(seed=6)
    w = world()
    settle(life, w)
    pick_up(life, w)
    life.handle(PointerUp(life.x, life.y), w)  # dropped in place: lands, then idles
    while life.cur != ("idle", 0):
        life.advance(DT, w)
    frames = run(life, 0.5, w)
    assert all(f == frames[0] for f in frames)


def test_sleeping_pet_does_not_need_the_fast_rate_but_a_walking_one_does():
    life = make(seed=5)
    w = world()
    settle(life, w)
    life.handle(Command("nap"), w)
    run(life, 5, w)
    assert life.cur[0] == "sleep" and not life.wants_fast()
    life.handle(Command("call"), world((life.x + 600, life.y)))  # come here: runs to the cursor
    run(life, 2.5, world((life.x + 600, life.y)))
    assert life.cur[0] in ("walk", "run") and life.wants_fast()


def test_treats_make_a_pet_happy_and_never_run_away():
    life = make(seed=4)
    w = world()
    settle(life, w)
    frames = []
    for _ in range(4):
        life.handle(Command("treat"), w)
        frames += run(life, 0.05, w)
    frames += run(life, 3, w)
    assert has(frames, "♥", PINK) and not has(frames, "!", RED)
    for _ in range(3):  # treats don't count toward the four quick clicks either
        click(life, w)
        life.advance(0.05, w)
    life.handle(Command("treat"), w)
    assert not has(run(life, 3, w), "!", RED)


def test_interrupting_the_stand_up_does_not_replay_it():
    life = make(seed=5)
    w = world()
    settle(life, w)
    life.handle(Command("nap"), w)
    run(life, 5, w)
    click(life, w)  # wakes: stands up from lying
    while life.cur != ("sleep", 0):
        life.advance(DT, w)
    click(life, w)
    shown = [f.sprite for f in run(life, 3, w)]
    assert ("sleep", 5) not in shown and ("sit", 0) in shown


def test_click_waits_for_the_landing_to_finish():
    life = make(seed=6)
    w = world()
    settle(life, w)
    pick_up(life, w)
    life.handle(PointerUp(life.x, life.y), w)
    while life.cur != ("jump", 4):  # touched down: the landing pose
        life.advance(DT, w)
    click(life, w)
    life.handle(Command("play"), w)
    frames = run(life, 2, w)
    shown = [f.sprite for f in frames]
    assert shown[0] == ("jump", 4) and ("jump", 5) in shown
    assert all(s[0] == "jump" for s in shown[:shown.index(("jump", 5))])
    assert any(s[0] == "play" for s in shown)  # then it plays, as asked


def test_run_away_alarm_shows_at_once_even_when_sitting():
    life = make(seed=4)
    w = world()
    settle(life, w)
    life.handle(Command("play"), w)
    run(life, 2, w)
    assert life.posture == "sit"
    for _ in range(3):
        click(life, w)
        life.advance(0.05, w)
    life.handle(PointerDown(life.x, life.y - 20), w)
    frame = life.handle(PointerUp(life.x, life.y - 20), w)
    assert any(p.text == "!" and p.rgb == RED for p in frame.particles)


# ---------------------------------------------------------------- paces and breathing
def test_calm_pet_never_runs_hops_or_chases():
    life = make(seed=6)
    life.handle(Configure(pace="calm"), world())
    settle(life)
    frames = run(life, 400) + run(life, 5, wave_near(life))
    assert not any(f.sprite[0] in ("run", "jump") for f in frames) and not has(frames, "!", ORANGE)
    assert any(f.sprite[0] == "walk" for f in frames)  # but it does get about


def test_still_pet_keeps_its_place_from_the_start():
    life = PetLife((200, 200), world(), size=0.45, chase=True, rng=random.Random(3), pace="still")
    at = life.x, life.y
    frames = run(life, 200) + run(life, 5, wave_near(life))
    assert (life.x, life.y) == at and life.y == LEFT.bottom
    assert not any(f.particles for f in frames)


def test_asleep_pet_sleeps_on_and_goes_back_to_sleep_after_a_click():
    life = make(seed=8)
    settle(life)
    life.handle(Configure(pace="asleep"), world())
    run(life, 10)
    assert all(f.sprite[0] == "sleep" and not f.particles for f in run(life, 600))
    click(life, world())
    assert any(f.sprite[0] == "stretch" for f in run(life, 20))
    run(life, 20)
    assert life.cur[0] == "sleep"
    life.handle(Configure(pace="balanced"), world())
    assert any(f.sprite[0] == "stretch" for f in run(life, 8))


def test_breathing_follows_the_breath_then_ends():
    life = make(seed=9)
    settle(life)
    life.handle(Command("breathe", 60), world())
    assert life.breathing()
    run(life, 3)  # sits down first
    frames = run(life, breathing_time(60) - 3)
    says = [f.says for f in frames if f.says]
    assert sum(a != b and b == "Breathe in…" for a, b in zip(says, says[1:])) == 6  # six breaths a minute
    sizes = [f.swell for f in frames]
    assert min(sizes) < 0.85 and max(sizes) <= 1.0
    assert max(abs(a - b) for a, b in zip(sizes, sizes[1:])) < 0.01  # never jerks
    run(life, 5)
    assert not life.breathing() and life.frame().swell == 1.0 and life.frame().says == ""


def test_a_click_ends_breathing():
    life = make(seed=9)
    settle(life)
    life.handle(Command("breathe", 60), world())
    run(life, 8)
    click(life, world())
    life.advance(DT, world())
    assert not life.breathing() and life.frame().says == ""
