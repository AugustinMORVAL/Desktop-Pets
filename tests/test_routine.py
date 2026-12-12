import pytest

from pet_life import Pose, Routine, RoutineClosed, Sleep

POSTURES = ("stand", "sit", "lie")


def anims(r):
    return [(s.anim, s.posture) for s in r.steps]


def test_stand_to_lie_goes_through_sit():
    r = Routine("stand").to("lie")
    assert anims(r) == [("sit", None), ("sleep", "lie")]
    assert r.end == "lie"


@pytest.mark.parametrize("p", POSTURES)
def test_same_posture_adds_nothing(p):
    r = Routine(p).to(p)
    assert r.steps == [] and r.end == p


def test_do_transitions_once():
    r = Routine("stand").do("sit", Pose("play", (0,), 9), Pose("play", (1,), 9))
    assert [s.anim for s in r.steps] == ["sit", "play", "play"]


@pytest.mark.parametrize("a", POSTURES)
@pytest.mark.parametrize("b", POSTURES)
def test_only_last_transition_step_sets_posture(a, b):
    steps = Routine(a).to(b).steps
    if steps:
        assert [s.posture for s in steps] == [None] * (len(steps) - 1) + [b]


def test_do_stamps_body_posture():
    r = Routine("stand").do("stand", Pose("idle", (0,), 7))
    assert r.steps == [Pose("idle", (0,), 7, posture="stand")]


def test_chained_plan_uses_previous_end():
    r = Routine("lie").do("sit", Pose("play", (0,), 9)).to("stand")
    assert r.end == "stand"
    assert r.steps[-1].anim == "sit" and r.steps[-1].frames == (5, 4, 3, 2, 1, 0)


def test_defer_closes_routine():
    r = Routine("stand").defer(lambda r: r)
    with pytest.raises(RoutineClosed):
        r.to("sit")
    with pytest.raises(RoutineClosed):
        r.do("stand", Pose("idle", (0,), 7))


def test_conflicting_explicit_posture_raises():
    with pytest.raises(ValueError):
        Routine("stand").do("stand", Pose("sleep", (0,), 4, posture="lie"))
    with pytest.raises(ValueError):
        Routine("stand").do("stand", Sleep(30))
