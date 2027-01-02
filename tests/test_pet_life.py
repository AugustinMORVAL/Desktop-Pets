import random

import pytest

from pet_life import (BREATH, EMPTY, FIRST_OUT, LOOK_AWAY, LOOK_FAR, QUICK, SLOW, SMOOTH, STRETCH_FIRST, STRETCHES, WALK, Airborne,
                      Breathe, Chase, Command, Configure, Move, PetLife, PointerDown, PointerMove, PointerUp, Rect, Routine, Sleep,
                      World)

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


def test_sleeping_pet_ticks_slowly_and_a_moving_one_faster():
    life = make(seed=5)
    w = world()
    settle(life, w)
    life.handle(Command("nap"), w)
    run(life, 5, w)
    assert life.cur[0] == "sleep" and life.tick_ms() == SLOW
    life.handle(Command("call"), world((life.x + 600, life.y)))  # come here: runs to the cursor
    run(life, 2.5, world((life.x + 600, life.y)))
    assert life.cur[0] in ("walk", "run") and life.tick_ms() == QUICK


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


# ---------------------------------------------------------------- crossing from screen to screen
TALL = Rect(0, 0, 1920, 1080)
SHORT = Rect(1920, 0, 3840, 1010)  # a taskbar or Dock: its floor is 70px higher


def walking(screens, x, to, gait="walk", speed=120, w=None):
    """A pet standing at x, about to walk to `to`."""
    w = w or world(screens=screens)
    life = make(w=w, chase=False)
    settle(life, w)
    life.x, life.y = x, max(s.bottom for s in screens if s.left <= x <= s.right)
    life.step = None
    life.queue = Routine("stand").do("stand", Move(gait, 10, speed, to=to)).steps
    return life


def cross(life, screens, seconds=8):
    """(x, y, airborne, anim) after each tick, until the walk is over."""
    w, path = world(screens=screens), []
    for _ in range(round(seconds / DT)):
        life.advance(DT, w)
        path.append((life.x, life.y, life.airborne, life.cur[0]))
        if life.step is None and not life.airborne:
            break
    return path


def biggest_step(path):
    return max(abs(b[1] - a[1]) for a, b in zip(path, path[1:]))


def test_hops_up_onto_a_higher_floor_instead_of_teleporting():
    screens = (TALL, SHORT)
    path = cross(walking(screens, 1800, 2100), screens)
    assert path[-1][1] == SHORT.bottom and path[-1][0] > 2090
    assert biggest_step(path) < 20
    assert all(anim == "jump" for _, _, air, anim in path if air) and any(air for _, _, air, _ in path)
    assert all(y <= SHORT.bottom for x, y, _, _ in path if x > SHORT.left)  # never below the screen it is on


def test_steps_down_moving_forward_in_a_jump():
    screens = (TALL, SHORT)
    path = cross(walking(screens, 2040, 1750), screens)
    assert path[-1][1] == TALL.bottom and path[-1][0] < 1760
    falling = [p for p in path if p[2]]
    assert falling and all(p[3] == "jump" for p in falling) and falling[-1][0] < falling[0][0] - 5


def test_skips_the_gap_between_screens_scaled_differently():
    screens = (Rect(0, 0, 1280, 680), Rect(1920, 0, 3840, 1040))  # 150% and 100% on Windows
    for start, to in ((1150, 2100), (2100, 1150)):
        path = cross(walking(screens, start, to), screens)
        assert abs(path[-1][0] - to) < 10
        assert all(not 1280 < x < 1920 for x, _, _, _ in path)
        assert biggest_step(path) < 20


def test_target_past_the_edge_of_a_gap_still_ends_the_walk():
    screens = (Rect(0, 0, 1280, 1040), Rect(1920, 0, 3840, 1040))
    path = cross(walking(screens, 1200, 1925, gait="run", speed=430), screens, seconds=4)
    assert 1920 <= path[-1][0] < 1960


def test_stacked_screens_floor_does_not_depend_on_their_order():
    upper, lower = Rect(0, -1080, 1920, 0), Rect(0, 0, 1920, 1080)
    for screens in ((upper, lower), (lower, upper)):
        life = make(w=world(screens=screens))
        life.y = 0
        assert life.ground_at(500) == 0
        life.y = 300
        assert life.ground_at(500) == 1080


def test_thrown_too_low_at_a_higher_floor_bounces_off_it():
    screens = (TALL, SHORT)
    life = walking(screens, 1900, 1900)
    life.step, life.queue = None, []
    life.airborne, life.vx, life.vy, life.y = True, 900.0, 0.0, 1075.0
    w = world(screens=screens)
    while life.airborne:
        life.advance(DT, w)
    assert life.x < SHORT.left and life.y == TALL.bottom


def test_comes_back_when_its_screen_is_unplugged():
    life = walking((TALL, SHORT), 3000, 3000)
    run(life, 2, world(screens=(TALL,)))
    assert TALL.left <= life.x <= TALL.right and life.y == TALL.bottom


# ---------------------------------------------------------------- tick rate
def test_a_moving_pet_ticks_at_the_full_rate():
    for gait in ("walk", "run"):
        life = walking((TALL,), 500, 1500, gait=gait)
        life.advance(DT, world(screens=(TALL,)))
        assert life.tick_ms() == QUICK


def test_a_sleepers_zs_are_redrawn_about_8_times_a_second():
    life = make(chase=False)
    settle(life)
    life.handle(Command("nap"), world())
    run(life, 8)
    assert life.cur[0] == "sleep"
    frames = [life.advance(SLOW / 1000, world()) for _ in range(150)]  # 10 s at the sleeper's tick rate
    redraws = sum(a.particles != b.particles for a, b in zip(frames, frames[1:]))
    assert 50 <= redraws <= 90 and any(f.particles for f in frames), redraws


def test_only_a_cursor_moving_nearby_wakes_a_sleeping_pet_up():
    life = make()
    settle(life)
    life.handle(Command("nap"), world())
    run(life, 6)
    assert life.cur[0] == "sleep"
    for x, ms in ((life.x + 3000, SLOW), (life.x + 100, SMOOTH)):
        for i in range(30):
            life.advance(DT, world((x + i % 2 * 20, life.y)))
        assert life.tick_ms() == ms


def test_cursor_speed_does_not_depend_on_the_tick_rate():
    speeds = []
    for ms in (QUICK, SMOOTH, SLOW):
        life, dt = make(chase=False), ms / 1000
        for i in range(round(2 / dt)):
            life.advance(dt, world((i * dt * 1000, 0)))  # 1000 px/s
        speeds.append(life.cursor_speed)
    assert all(abs(s - 1000) < 20 for s in speeds), speeds


# ---------------------------------------------------------------- pace
def at_pace(pace, seed=1):
    life = make(seed)
    settle(life)
    life.handle(Configure(pace=pace), world())
    return life


@pytest.mark.parametrize("seed", range(5))
def test_calm_pet_never_runs_hops_or_chases_on_its_own(seed):
    life = at_pace("calm", seed)
    run(life, 2)  # a hop it was in the middle of
    frames = run(life, 300) + run(life, 10, wave_near(life))
    assert not any(f.sprite[0] in ("run", "jump") for f in frames) and not has(frames, "!", ORANGE)
    assert any(f.sprite[0] == "walk" for f in frames)  # but it does get about


def test_chase_works_again_after_calm():
    life = at_pace("calm")
    assert not has(run(life, 3, wave_near(life)), "!", ORANGE)
    life.handle(Configure(pace="balanced"), world())
    assert has(run(life, 5, wave_near(life)), "!", ORANGE)


def choices(pace, energy=65):
    """How often each behaviour is chosen, by the first things it plans."""
    life = at_pace(pace)
    life.energy = energy
    count = {"run": 0, "hop": 0, "nap": 0, "sit": 0}
    for _ in range(3000):
        steps = life.choose()(Routine("stand")).steps
        count["run"] += any(isinstance(s, Move) and s.gait == "run" for s in steps)
        count["hop"] += any(isinstance(s, Airborne) for s in steps)
        count["nap"] += any(isinstance(s, Sleep) for s in steps)
        count["sit"] += any(getattr(s, "anim", None) == "sit" for s in steps)
    return count


def test_paces_change_how_often_pets_run_hop_sit_and_nap():
    calm, balanced, playful = choices("calm"), choices("balanced"), choices("playful")
    assert calm["run"] == calm["hop"] == 0
    assert playful["run"] > 1.5 * balanced["run"] and playful["hop"] > 1.5 * balanced["hop"]
    assert calm["nap"] > 2 * balanced["nap"] > 0 and calm["sit"] > balanced["sit"]


def test_balanced_is_the_default_and_weighs_what_it_always_did():
    life = make()
    assert life.pace == "balanced"
    life.energy = 65
    seen = []
    life.rng.uniform = lambda lo, hi: seen.append(hi) or hi
    life.choose()
    assert seen == [22 + 30 + 7 + 4 + 16 + 7 + 6 + 5 + 3]


def test_turning_calm_stops_a_chase_and_a_run_at_once():
    life = make(seed=3)
    settle(life)
    run(life, 3, wave_near(life), every=lambda life: isinstance(life.step, Chase) and setattr(life, "seen", True))
    assert life.seen
    for start in (life.chase_steps, life.zoomies_steps, lambda r: life.wander_steps(r, fast=True), life.hop_steps):
        life.handle(Configure(pace="balanced"), world())
        life.interrupt(start)
        life.handle(Configure(pace="calm"), world())
        assert not any(f.sprite[0] in ("run", "jump") for f in run(life, 5))


def test_turning_calm_in_mid_air_lands_first_then_stays_calm():
    screens = (Rect(0, 0, 1919, 1040), Rect(1920, 0, 3839, 900))
    life = walking(screens, 1800, 3000, gait="run", speed=430)
    while not life.airborne:
        life.advance(DT, world(screens=screens))
    life.handle(Configure(pace="calm"), world(screens=screens))
    run(life, 2, world(screens=screens))
    assert not life.airborne and not isinstance(life.step, Move)


def test_calm_walk_is_slower_from_the_moment_it_is_chosen():
    life = walking((LEFT,), 300, 1800, speed=WALK)
    life.advance(DT, world())
    speeds = []
    for pace in ("balanced", "calm"):
        life.handle(Configure(pace=pace), world())
        x = life.x
        run(life, 1)
        speeds.append(life.x - x)
    assert 0.6 < speeds[1] / speeds[0] < 0.9


def test_calm_pet_still_does_what_it_is_asked():
    for ask, anim in (("call", "run"), ("treat", "jump"), ("play", "play"), ("nap", "sleep")):
        life = at_pace("calm")
        run(life, 2)
        life.x = 300
        life.interrupt(life.idle_steps)
        there = world((800, LEFT.bottom - 5))
        life.handle(Command(ask), there)
        assert any(f.sprite[0] == anim for f in run(life, 6, there)), ask
        assert ask != "call" or abs(life.x - 800) < life.k(60)


# ---------------------------------------------------------------- asleep, while the user focuses
@pytest.mark.parametrize("seed", range(5))
def test_asleep_it_lies_down_and_nothing_drifts_up(seed):
    life = at_pace("asleep", seed)
    run(life, 5)
    shaking = lambda i: world((life.x + 200 * (-1) ** (i // 4), life.y - 40))  # noqa: E731
    frames = run(life, 400, shaking)
    assert {f.sprite[0] for f in frames} == {"sleep"}
    assert not any(p.text in "zZ" for f in frames for p in f.particles)


def test_woken_while_asleep_it_goes_back_to_sleep():
    for wake in (lambda life: click(life, world()), lambda life: life.handle(Command("treat"), world())):
        life = at_pace("asleep")
        run(life, 5)
        wake(life)
        assert {f.sprite[0] for f in run(life, 4)} != {"sleep"} and run(life, 20)[-1].sprite[0] == "sleep"


def test_it_stretches_when_the_user_is_done():
    life = at_pace("asleep")
    run(life, 5)
    life.handle(Configure(pace="balanced"), world())
    assert "stretch" in {f.sprite[0] for f in run(life, 3)}


def test_falling_asleep_in_mid_air_or_held():
    life = make()
    life.handle(Configure(pace="asleep"), world())
    run(life, 8)
    assert not life.airborne and life.cur[0] == "sleep"
    pick_up(life, world())
    life.handle(Configure(pace="balanced"), world())
    life.handle(Configure(pace="asleep"), world())
    assert life.held
    life.handle(PointerUp(life.x, life.y), world())
    run(life, 12)
    assert life.cur[0] == "sleep"


# ---------------------------------------------------------------- still, for less motion
@pytest.mark.parametrize("seed", range(5))
def test_still_it_keeps_its_place(seed):
    life = PetLife((200, 200), world(), size=0.45, chase=True, rng=random.Random(seed), pace="still")
    assert not life.airborne and life.y == LEFT.bottom  # no dropping in
    x = life.x
    frames = run(life, 300) + run(life, 10, wave_near(life))
    assert {f.sprite[0] for f in frames} <= {"idle", "sit", "sleep", "stretch"} and life.x == x
    assert len({f.sprite[0] for f in frames}) > 1 and not has(frames, "!", ORANGE)


def test_turning_still_stops_a_walk_at_once():
    life = walking((LEFT,), 300, 1800, speed=WALK)
    life.advance(DT, world())
    life.handle(Configure(pace="still"), world())
    x = life.x
    run(life, 5)
    assert life.x == x


def test_still_it_answers_without_running_or_hopping():
    for ask, anim in (("call", "walk"), ("treat", "sit"), ("play", "play"), ("nap", "sleep")):
        life = at_pace("still")
        run(life, 2)
        life.x = 300
        life.interrupt(life.idle_steps)
        there = world((500, LEFT.bottom - 5))
        life.handle(Command(ask), there)
        shown = {f.sprite[0] for f in run(life, 6, there)}
        assert anim in shown and not shown & {"run", "jump"}, ask
        assert ask != "call" or abs(life.x - 500) < life.k(60)
    for _ in range(5):
        click(life, world())
        assert not {f.sprite[0] for f in run(life, 0.2)} & {"run", "jump"}


# ---------------------------------------------------------------- exercises with the user
def test_the_words_match_the_swelling():
    life = at_pace("balanced")
    life.handle(Command("breathe"), world())
    frames = []
    while life.exercising():
        frames += run(life, DT)
    said = [(a, b) for a, b in zip(frames, frames[1:]) if a.says and a.says == b.says]
    assert all(b.swell <= a.swell for a, b in said if "out" in a.says)
    assert all(b.swell >= a.swell for a, b in said if "out" not in a.says)
    words = [f.says for f, before in zip(frames[1:], frames) if f.says and f.says != before.says]
    assert words == ["Breathe out…"] + ["Breathe in…", "…a little more", "…and slowly out"] * 6
    assert abs(len([f for f in frames if f.says]) * DT - FIRST_OUT - 6 * BREATH) < 0.1
    assert min(f.swell for f in frames) == pytest.approx(EMPTY, abs=0.001)
    assert life.whole and run(life, 1)[-1].swell == 1


def breathing_at(pace, seconds=8):
    life = at_pace(pace)
    run(life, 5)
    life.handle(Command("breathe"), world())
    run(life, seconds)
    assert isinstance(life.step, Breathe)
    return life


def test_a_click_ends_it_early_without_a_fuss():
    life = breathing_at("playful")
    click(life, world())
    assert not life.exercising() and not life.whole
    assert {f.sprite for f in run(life, 3)} == {("sit", 5)} and life.frame().swell == 1


def test_during_a_focus_it_goes_back_to_sleep_afterwards():
    life = breathing_at("asleep")
    run(life, 80)
    assert life.whole and life.cur[0] == "sleep"


def test_a_change_of_pace_or_a_waving_mouse_does_not_cut_it_short():
    life = breathing_at("asleep")
    life.handle(Configure(pace="balanced"), world())
    run(life, 5, wave_near(life))
    assert isinstance(life.step, Breathe) and life.pace == "balanced"


def test_asked_in_mid_air_or_in_hand_it_lands_then_breathes():
    life = make()
    life.handle(Command("breathe"), world())
    run(life, 6)
    assert not life.airborne and isinstance(life.step, Breathe)
    pick_up(life, world())
    assert not life.exercising() and life.frame().says == ""
    life.handle(Command("breathe"), world())
    run(life, 6)
    assert not life.held and isinstance(life.step, Breathe)


def exercise(life, kind, w=None):
    """Every frame until it is over."""
    life.handle(Command(kind), w or world())
    frames = []
    while life.exercising():
        frames += run(life, DT, w)
    return frames


def test_stretching_goes_slowly_from_one_line_to_the_next():
    life = at_pace("still")
    frames = exercise(life, "stretch")
    assert list(dict.fromkeys(f.says for f in frames if f.says)) == [STRETCH_FIRST, *STRETCHES]
    assert 45 <= len(frames) * DT <= 60 and life.whole
    held = [f.sprite for f in frames if f.says in STRETCHES]
    assert set(held) == {("stretch", i) for i in range(6)}
    assert sum(sprite in (("stretch", 2), ("stretch", 3)) for sprite in held) > 0.7 * len(held)


@pytest.mark.parametrize("kind", ("look_away", "turn_away"))
@pytest.mark.parametrize("x", (100, 700, 960, 1880))
def test_looking_away_is_quiet_for_20_seconds_wherever_the_pet_is(kind, x):
    life = at_pace("still")
    life.x = x
    frames = exercise(life, kind)
    quiet = [f for f in frames if not f.says]
    assert {f.says for f in frames} == {LOOK_FAR, ""} and frames[0].says == LOOK_FAR
    assert abs(len(quiet) * DT - LOOK_AWAY) < 1 and life.whole and not life.airborne
    xs = [f.window[0] + f.window[2] / 2 for f in frames]
    if kind == "turn_away":  # on the spot, its back turned, then as before
        assert len(set(xs)) == 1 and {f.facing for f in quiet} == {-1, 1} and frames[0].facing == frames[-1].facing
        assert not any(f.sprite[0] in ("walk", "run", "jump") for f in frames)
    else:
        assert min(min(xs), 1920 - max(xs)) < 40 and abs(xs[-1] - x) < 10
        assert min(f.window[1] for f in quiet[-60:]) < frames[0].window[1] - 20  # it hops, to be seen


def test_looking_away_stays_on_its_own_screen():
    life = at_pace("still")
    life.x = 1800
    frames = exercise(life, "look_away", world(screens=(LEFT, RIGHT)))
    assert max(f.window[0] + f.window[2] / 2 for f in frames) < 1920


@pytest.mark.parametrize("kind", ("stretch", "look_away", "turn_away"))
def test_a_click_ends_any_of_them(kind):
    life = at_pace("still")
    life.handle(Command(kind), world())
    run(life, 8)
    click(life, world())
    assert not life.exercising() and not life.whole and life.frame().says == ""


@pytest.mark.parametrize("pace", ("calm", "balanced", "playful"))
@pytest.mark.parametrize("x, mouse", ((100, 3700), (3700, 60), (900, 1000), (1000, 900)))
def test_comes_over_beside_the_mouse(pace, x, mouse):
    life, w = at_pace(pace), world(cursor=(mouse, 500), screens=(LEFT, RIGHT))
    life.x = x
    frames = exercise(life, "come_over", w)
    assert life.whole and len(frames) * DT < 15  # Teller.TRIP is 20 s
    assert life.sw * 0.3 < abs(life.x - mouse) < life.sw * 1.5  # near, and not under it


@pytest.mark.parametrize("asked, does", [("nap", "sleep"), ("play", "play"), ("treat", "jump"), ("call", "run")])
def test_asked_in_the_air_it_lands_then_does_it(asked, does):
    life = make()  # still dropping in
    assert life.airborne
    near = world((life.x + 600, 1000))
    life.handle(Command(asked), near)
    seen = run(life, 6, near)
    landed = next(i for i, f in enumerate(seen) if f.sprite[0] != "jump")
    assert not life.airborne or asked == "treat"
    assert does in [f.sprite[0] for f in (seen if asked == "treat" else seen[landed:])]
