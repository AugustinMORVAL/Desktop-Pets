"""Step kinds, performed by PetLife's interpreter."""
from pet_life import WALK, RUN, Airborne, Chase, Command, Move, Pose, Sleep, distractible
from test_pet_life import DT, LEFT, make, run, settle, world

BLUE = (120, 150, 230)
REST = Pose("idle", (0,), 7, hold=60)


def performing(life, build, seconds, w=None):
    """Interrupt with a routine (then a long rest), run it, and log (step, sprite, posture) every tick."""
    w = w or world()
    life.interrupt(lambda r: build(r).do("stand", REST))
    log = []
    for _ in range(round(seconds / DT)):
        step = life.step or life.queue[0]  # the step this tick performs
        life.advance(DT, w)
        log.append((step, life.cur, life.posture))
    return log


def steps(log, kind):
    return [i for i, (s, _, _) in enumerate(log) if isinstance(s, kind) and s != REST]


def test_pose_plays_once_then_sets_posture():
    life = make(seed=1)
    settle(life)
    log = performing(life, lambda r: r.do("sit", Pose("play", (0, 1, 2), 10)), 2)
    to_sit = [p for s, _, p in log if s.anim == "sit" and s.posture == "sit"]
    assert to_sit[-1] == "sit" and set(to_sit[:-1]) == {"stand"}  # set once the transition has played
    shown = [c[1] for s, c, _ in log if s.anim == "play"]
    assert [f for i, f in enumerate(shown) if i == 0 or shown[i - 1] != f] == [0, 1, 2]
    assert log[-1][1:] == (("idle", 0), "stand")


def test_move_to_stops_at_target_or_wall():
    life = make(seed=1)
    settle(life)
    target = life.x + 100
    log = performing(life, lambda r: r.do("stand", Move("walk", 10, WALK, to=target)), 2)
    assert steps(log, Move)[-1] < len(log) - 1 and abs(life.x - target) < life.k(6)
    lo, hi = life.x_bounds()
    life.x = hi - 50
    log = performing(life, lambda r: r.do("stand", Move("walk", 10, WALK, to=hi + 500)), 3)
    assert steps(log, Move)[-1] < len(log) - 1 and life.x == hi


def test_move_for_turns_at_wall():
    life = make(seed=1)
    settle(life)
    lo, hi = life.x_bounds()
    life.x, life.facing = hi - 30, 1
    log = performing(life, lambda r: r.do("stand", Move("run", 15, RUN, for_=1.5, at_wall="turn")), 2.5)
    assert abs(len(steps(log, Move)) * DT - 1.5) < 0.05  # lasted for_: the wall didn't end it
    assert life.facing == -1 and life.x < hi - 100


def test_airborne_frame_follows_velocity_and_ends_on_landing():
    life = make(seed=1)
    settle(life)
    log = performing(life, lambda r: life.jump_steps(r, 0, -life.k(900)), 2)
    air = steps(log, Airborne)
    shown = [log[i][1][1] for i in air]
    assert shown[0] == 2 and shown.index(2) < shown.index(3) < shown.index(4)  # rising, apex, about to land
    assert log[air[-1] + 1][0] == Pose("jump", (4, 5), 10, posture="stand", firm=True)
    assert not life.airborne


def test_chase_reports_caught_and_is_not_distractible():
    assert not distractible(Chase()) and not distractible(Sleep(30)) and not distractible(Airborne())
    assert distractible(Move("walk", 10, WALK)) and distractible(Pose("idle", (0,), 7))
    assert not distractible(Pose("jump", (4, 5), 10, firm=True))
    life = make(seed=1)
    settle(life)
    w = world((life.x + 300, LEFT.bottom - 5))  # on the floor: caught, then a swat at it
    energy = life.energy
    life.handle(Command("call"), w)
    log = []
    run(life, 4, w, every=lambda l: log.append((l.step, l.cur)))
    chased = [i for i, (s, _) in enumerate(log) if isinstance(s, Chase)]
    assert chased and abs(life.x - w.cursor[0]) < life.k(30)
    assert any(c[0] == "play" for _, c in log[chased[-1]:])
    assert life.chase_cooldown > 0 and life.energy < energy - 4 + 0.1


def test_sleep_restores_energy_and_emits_zzz():
    life = make(seed=1)
    settle(life)
    life.energy = 30
    life.handle(Command("nap"), world())
    frames = run(life, 10)
    assert isinstance(life.step, Sleep) and life.energy > 33
    assert any(p.text in "zZ" and p.rgb == BLUE for f in frames for p in f.particles)


def test_nap_lasts_its_whole_length_past_the_safety_net():
    life = make(seed=1)
    settle(life)
    log = performing(life, lambda r: r.do("lie", Sleep(40)), 45)
    assert len(steps(log, Sleep)) * DT > 39  # MAX_STEP (20 s) used to cut every nap short
