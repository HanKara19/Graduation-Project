"""Regressions for decision-coverage problems found with the v0.9 evaluation tools."""

from formcheck.analysis import analyze_session
from formcheck.exercises import get_exercise
from formcheck.insights import reference_curve
from formcheck.reps import RepTracker
from formcheck.synthetic import SyntheticConfig, generate


def track(exercise, **kw):
    spec = get_exercise(exercise)
    tr = RepTracker(spec)
    frames, _ = generate(SyntheticConfig(exercise=exercise, **kw))
    for t, lm in frames:
        tr.update(t, lm)
    tr.finish()
    return spec, tr


def test_reference_curve_uses_the_majority_of_baseline_curves():
    a = [1.0] * 101
    b = [2.0] * 101
    c = [3.0] * 50 + [None] * 51           # short tracking gap in one baseline rep
    ref = reference_curve([a, b, c])
    assert None not in ref                  # v0.8: 51 points missing for the whole set
    assert ref[0] == 2.0 and ref[80] == 1.5
    assert reference_curve([a, [None] * 101, [None] * 101]) == [None] * 101  # no majority


def test_single_dropped_frame_does_not_punch_a_hole_in_the_curve():
    spec, tr = track("squat", seed=1, onset_rep=None, dropout_prob=0.03)
    holes = [sum(c is None for c in r.curve) for r in tr.reps if r.counted and r.missing_frames == 1]
    assert holes and all(h == 0 for h in holes)


def test_measured_partial_movement_does_not_block_a_no_change_decision():
    decided = 0
    for seed in range(10):
        spec, tr = track("squat", seed=seed, onset_rep=None, dropout_prob=0.0, partial_before_rep=6)
        a = analyze_session(spec, tr.reps)
        roles = {v.role for v in a.attempt_verdicts}
        assert a.change_attempt is None
        if "uncertain" not in roles:
            assert a.status == "ok"          # v0.8: "uncertain" because a movement was left out
            decided += 1
    assert decided >= 5


def test_stable_sets_with_dropouts_get_a_decision_more_often():
    ok = 0
    for seed in range(10):
        spec, tr = track("curl", seed=seed, onset_rep=None, dropout_prob=0.02)
        ok += analyze_session(spec, tr.reps).status == "ok"
    assert ok >= 8                           # v0.8 decided about half of these
