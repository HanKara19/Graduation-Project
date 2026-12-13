"""FormCheck 1.5: fixes found with real gym videos (Mendeley test set)."""
import math

import numpy as np

from formcheck.analysis import analyze_session
from formcheck.exercises import _peak, _robust_range, get_exercise
from formcheck.reps import SIDE_RECHECK_FRAMES, RepTracker
from formcheck.synthetic import SyntheticConfig, generate


# ------------------------------------------------------------------ robust peak / range
def test_peak_ignores_a_one_or_two_frame_glitch():
    lean = np.array([25, 27, 29, 33, 102, 62, 36, 37, 35, 34, 36, 38, 34, 30], float)
    assert _peak(lean) < 50                        # plain max would be 102
    two = np.array([20, 22, 24, 95, 96, 25, 23, 22, 21], float)
    assert _peak(two) < 30


def test_peak_keeps_a_real_sustained_lean():
    lean = np.array([20, 25, 30, 45, 55, 60, 61, 60, 58, 50, 40, 30], float)
    assert _peak(lean) >= 58


def test_peak_handles_missing_and_short_series():
    assert math.isnan(_peak(np.array([np.nan, np.nan])))
    assert _peak(np.array([10.0, 12.0])) == 12.0
    assert _peak(np.array([10.0, np.nan, 40.0, 12.0, 11.0, np.nan, 13.0])) < 40


def test_robust_range_ignores_a_trunk_flip():
    trunk = np.array([2, 3, 2, 3, 5, -100, 6, 5, 4, 5, 4, 5, 4, 2], float)
    assert _robust_range(trunk) < 10                # plain range would be 106


# ------------------------------------------------------------------ plausibility
def test_impossible_skeletons_are_rejected_per_exercise():
    squat, curl, push = get_exercise("squat"), get_exercise("curl"), get_exercise("pushup")
    assert squat.plausible({"trunk_lean": 45.0, "knee_angle": 90.0})
    assert squat.plausible({"trunk_lean": 85.0})            # very deep forward lean is still possible
    assert not squat.plausible({"trunk_lean": 120.0})       # shoulder below and behind the hip
    assert curl.plausible({"trunk_signed": -8.0, "upper_arm_drift": 25.0})
    assert not curl.plausible({"trunk_signed": -77.0, "upper_arm_drift": 25.0})
    assert not curl.plausible({"trunk_signed": 3.0, "upper_arm_drift": 140.0})
    assert push.plausible({"body_line_dev": 15.0}) and not push.plausible({"body_line_dev": 90.0})
    assert squat.plausible({"trunk_lean": math.nan})        # missing values are handled elsewhere


def _flip_trunk(lm, side):
    """Return a copy with the shoulder below the hip (an impossible standing pose)."""
    out = dict(lm)
    sh, hip = lm[f"{side}_shoulder"], lm[f"{side}_hip"]
    out[f"{side}_shoulder"] = (sh[0], hip[1] + (hip[1] - sh[1]), sh[2])
    return out


def test_impossible_frames_count_as_missing_not_as_movement():
    frames, _ = generate(SyntheticConfig(exercise="curl"))
    clean = RepTracker(get_exercise("curl"))
    for t, lm in frames:
        clean.update(t, lm)
    clean.finish()
    side = clean.side
    noisy = RepTracker(get_exercise("curl"))
    for i, (t, lm) in enumerate(frames):
        noisy.update(t, _flip_trunk(lm, side) if lm and i % 37 == 0 else lm)
    noisy.finish()
    assert noisy.counted == clean.counted
    assert noisy.frames_valid < clean.frames_valid
    spec = get_exercise("curl")
    # isolated flips neither create nor move a change (the generated set has one built in)
    assert analyze_session(spec, noisy.reps, warmup=1).change_rep == analyze_session(spec, clean.reps, warmup=1).change_rep


# ------------------------------------------------------------------ side re-check
def _show(lm, side, src):
    """Make ``side`` clearly visible (positions copied from ``src``) - a body facing the other way."""
    out = dict(lm)
    for j in ("shoulder", "elbow", "wrist", "hip"):
        p = lm.get(f"{src}_{j}")
        if p is not None:
            out[f"{side}_{j}"] = (p[0], p[1], 0.95)
    return out


def _hide(lm, side):
    out = dict(lm)
    for j in ("shoulder", "elbow", "wrist", "hip"):
        p = out.get(f"{side}_{j}")
        if p is not None:
            out[f"{side}_{j}"] = (p[0], p[1], 0.05)
    return out


def test_wrong_initial_side_is_corrected_before_the_first_rep():
    frames, _ = generate(SyntheticConfig(exercise="curl"))
    probe = RepTracker(get_exercise("curl"))
    for t, lm in frames:
        probe.update(t, lm)
    good = probe.side
    bad = "left" if good == "right" else "right"
    tr = RepTracker(get_exercise("curl"))
    for i, (t, lm) in enumerate(frames):
        if not lm:
            tr.update(t, lm)
            continue
        if i < 15:
            lm = _hide(_show(lm, bad, good), good)   # the start shows only the other side ...
        else:
            lm = _hide(lm, bad)           # ... then only the analysed arm is visible
        tr.update(t, lm)
    tr.finish()
    assert tr.side == good and tr.side_switches == 1
    assert tr.counted == probe.counted


def test_a_side_set_by_the_user_is_never_switched():
    frames, _ = generate(SyntheticConfig(exercise="curl"))
    probe = RepTracker(get_exercise("curl"))
    for t, lm in frames:
        probe.update(t, lm)
    other = "left" if probe.side == "right" else "right"
    tr = RepTracker(get_exercise("curl"), side=other)
    for t, lm in frames[: SIDE_RECHECK_FRAMES * 3]:
        tr.update(t, _hide(lm, other) if lm else lm)
    assert tr.side == other and tr.side_switches == 0


def test_no_switch_after_a_counted_repetition():
    frames, _ = generate(SyntheticConfig(exercise="curl"))
    tr = RepTracker(get_exercise("curl"))
    side = None
    for t, lm in frames:
        if tr.counted and side is None:
            side = tr.side
        tr.update(t, _hide(lm, side) if (lm and side) else lm)
    tr.finish()
    assert tr.side == side and tr.side_switches == 0
