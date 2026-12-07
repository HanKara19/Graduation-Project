"""Automated tests. Run with:  python -m pytest -q"""

import math

import pytest

from formcheck.analysis import analyze_session
from formcheck.exercises import choose_side, get_exercise
from formcheck.geometry import EmaSmoother, angle_from_vertical, joint_angle
from formcheck.reps import RepTracker
from formcheck.synthetic import SyntheticConfig, generate


def run(exercise, **kw):
    frames, truth = generate(SyntheticConfig(exercise=exercise, **kw))
    spec = get_exercise(exercise)
    tr = RepTracker(spec)
    for t, lm in frames:
        tr.update(t, lm)
    tr.finish()
    return spec, tr, truth


# ---------------------------------------------------------------- geometry
@pytest.mark.parametrize("c,expected", [((1, 0), 90.0), ((0, -1), 180.0), ((1, 1), 45.0), ((0, 1), 0.0)])
def test_joint_angle_known_values(c, expected):
    # vertex at origin, first arm pointing down (0, 1)
    assert joint_angle((0, 1), (0, 0), c) == pytest.approx(expected, abs=1e-6)


def test_joint_angle_missing_or_degenerate_returns_nan():
    assert math.isnan(joint_angle(None, (0, 0), (1, 0)))
    assert math.isnan(joint_angle((0, 0), (0, 0), (1, 0)))  # zero-length segment
    assert math.isnan(joint_angle((float("nan"), 1), (0, 0), (1, 0)))


def test_trunk_angle_from_vertical():
    assert angle_from_vertical((0, -10), (0, 0)) == pytest.approx(0.0)
    assert angle_from_vertical((10, -10), (0, 0)) == pytest.approx(45.0)


def test_smoother_keeps_gaps_visible_and_resets():
    s = EmaSmoother(alpha=0.5, reset_after=2)
    assert s.update(10) == 10
    assert s.update(20) == 15
    assert math.isnan(s.update(float("nan")))
    for _ in range(3):
        s.update(float("nan"))
    assert s.update(100) == 100  # restarted, old value not blended in


# ------------------------------------------------------------ segmentation
@pytest.mark.parametrize("exercise", ["squat", "curl"])
def test_counts_all_complete_reps(exercise):
    _, tr, _ = run(exercise, onset_rep=None)
    assert tr.counted == 12
    assert all(r.counted for r in tr.reps)


@pytest.mark.parametrize("exercise", ["squat", "curl"])
def test_incomplete_movement_is_not_counted(exercise):
    _, tr, _ = run(exercise, onset_rep=None, partial_before_rep=5)
    assert tr.counted == 12
    left_out = [r for r in tr.reps if not r.counted]
    assert len(left_out) == 1 and left_out[0].status == "incomplete"
    assert left_out[0].reason  # a reason is always recorded


@pytest.mark.parametrize("exercise", ["squat", "curl"])
def test_counting_survives_tracking_dropouts(exercise):
    _, tr, _ = run(exercise, onset_rep=None, dropout_prob=0.05, seed=3)
    assert tr.counted == 12


def test_side_is_locked_to_most_visible_side():
    _, tr, _ = run("squat", onset_rep=None)
    assert tr.side == "right"
    frames, _ = generate(SyntheticConfig(n_reps=1))
    assert choose_side([lm for _, lm in frames[:20]], ("hip", "knee", "ankle")) == "right"


def test_lost_body_points_interrupt_a_rep():
    frames, _ = generate(SyntheticConfig(exercise="squat", n_reps=3, onset_rep=None))
    spec = get_exercise("squat")
    tr = RepTracker(spec)
    # hide the body for 1.5 s in the middle of rep 2
    for t, lm in frames:
        if 4.6 < t < 6.1:
            lm = {k: (v[0], v[1], 0.0) for k, v in lm.items()}
        tr.update(t, lm)
    tr.finish()
    assert any(r.status == "interrupted" for r in tr.reps)
    assert tr.counted == 2


# ------------------------------------------------------- baseline & change
@pytest.mark.parametrize("exercise", ["squat", "curl"])
def test_no_change_when_movement_is_stable(exercise):
    spec, tr, _ = run(exercise, onset_rep=None)
    a = analyze_session(spec, tr.reps)
    assert a.status == "ok"
    assert a.change_rep is None


@pytest.mark.parametrize("exercise", ["squat", "curl"])
@pytest.mark.parametrize("onset", [6, 8])
def test_detects_gradual_change_shortly_after_onset(exercise, onset):
    spec, tr, _ = run(exercise, onset_rep=onset)
    a = analyze_session(spec, tr.reps)
    assert a.change_rep is not None
    assert onset <= a.change_rep <= onset + 3


@pytest.mark.parametrize("exercise", ["squat", "curl"])
def test_single_outlier_is_not_reported_as_change(exercise):
    spec, tr, _ = run(exercise, onset_rep=None, outlier_rep=6)
    a = analyze_session(spec, tr.reps)
    assert a.change_rep is None
    assert 6 in a.isolated_reps


def test_too_few_reps_means_no_decision():
    spec, tr, _ = run("squat", n_reps=3, onset_rep=None)
    a = analyze_session(spec, tr.reps, baseline_reps=3)
    assert a.status == "no_baseline"
    assert a.change_rep is None


def test_consistent_but_incorrect_baseline_is_flagged():
    # every rep is equally shallow: consistent, but fails the depth check
    spec, tr, _ = run("squat", onset_rep=None)
    for r in tr.reps:
        r.metrics["depth_knee_min"] = 128.0
    a = analyze_session(spec, tr.reps)
    assert a.change_rep is None
    assert any("shallow" in w for w in a.baseline_rule_warnings)


def test_results_are_repeatable():
    spec, tr1, _ = run("curl", seed=11)
    _, tr2, _ = run("curl", seed=11)
    a1, a2 = analyze_session(spec, tr1.reps), analyze_session(spec, tr2.reps)
    assert a1.to_dict() == a2.to_dict()
