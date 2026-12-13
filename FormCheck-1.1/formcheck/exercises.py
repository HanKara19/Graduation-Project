"""Exercise definitions: which joints are used, how a repetition is detected,
which per-repetition metrics are computed and which basic technique rules
are checked.

All numeric thresholds below are INITIAL values chosen for a side-view
webcam. They are meant to be tuned with annotated test videos (midterm report,
sections 4.1.5 and 5.2) and are kept in one place for that reason.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from .geometry import (
    angle_between_segments,
    angle_from_vertical,
    joint_angle,
    signed_angle_from_vertical,
)

Landmarks = Mapping[str, Tuple[float, float, float]]  # name -> (x_px, y_px, visibility)

SIDES = ("left", "right")


@dataclass(frozen=True)
class MetricSpec:
    key: str
    label: str
    unit: str
    # "higher_worse", "lower_worse" or "both": which direction counts as a
    # change worth reporting.
    direction: str
    # Smallest change that is ever reported (absolute, in `unit`), so that
    # tiny natural variation or tracking jitter is not flagged.
    min_tolerance: float
    # Optional relative tolerance (fraction of baseline), e.g. for timing.
    rel_tolerance: float = 0.0
    # Shown in plots / used for the change decision.
    primary: bool = True
    # Plain-language phrases for an increase / decrease; {v} = size of change.
    phrase_up: str = ""
    phrase_down: str = ""
    # Whether a large spread of this metric across the starting-form reps makes
    # the starting form "unstable" (v0.9.2: repetition time no longer does - a
    # short pause at the top is normal and is not a technique difference).
    gates_baseline: bool = True

    def phrase(self, delta: float) -> str:
        tmpl = self.phrase_up if delta >= 0 else self.phrase_down
        v = abs(delta)
        num = f"{v:.1f}" if self.unit == "s" else f"{v:.0f}"
        if not tmpl:
            return f"{self.label} {'+' if delta >= 0 else '-'}{num} {self.unit}"
        return tmpl.format(v=num)


@dataclass(frozen=True)
class RuleSpec:
    key: str
    metric: str
    op: str  # "<=" or ">="
    threshold: float
    ok_text: str
    fail_text: str

    def check(self, value: float) -> Optional[bool]:
        if value is None or not math.isfinite(value):
            return None
        return value <= self.threshold if self.op == "<=" else value >= self.threshold


@dataclass(frozen=True)
class RepThresholds:
    """Hysteresis thresholds on the primary angle (degrees).

    A repetition goes: above ``top`` (start position) -> below ``start``
    (movement began) -> minimum -> back above ``top`` (finished).
    It is counted only if the minimum went below ``count``; otherwise it is
    recorded as an incomplete movement.
    """

    top: float
    start: float
    count: float
    min_duration_s: float = 0.4
    max_duration_s: float = 8.0
    max_gap_s: float = 0.7


@dataclass(frozen=True)
class ExerciseSpec:
    name: str
    display_name: str
    primary_angle: str
    primary_label: str
    required_joints: Tuple[str, ...]
    thresholds: RepThresholds
    metrics: Tuple[MetricSpec, ...]
    rules: Tuple[RuleSpec, ...]
    frame_features: Callable[[Landmarks, str], Dict[str, float]]
    rep_metrics: Callable[[Dict[str, np.ndarray], float], Dict[str, float]]
    setup_hint: str = ""
    # The metric that measures how deep / far one repetition went (gauge, partial movements, 3-D view).
    primary_metric: str = ""
    # 1.5: physically possible pose for this exercise (checked on the raw frame features). Real gym
    # videos showed frames where the tracker returned an impossible skeleton (e.g. a standing curl
    # with the trunk tilted -77 deg); such frames are treated like frames without a body.
    plausible: Optional[Callable[[Dict[str, float]], bool]] = None

    def rule(self, key: str) -> "RuleSpec":
        for r in self.rules:
            if r.key == key:
                return r
        raise KeyError(key)

    def metric(self, key: str) -> MetricSpec:
        for m in self.metrics:
            if m.key == key:
                return m
        raise KeyError(key)


def _pt(lm: Landmarks, side: str, joint: str):
    p = lm.get(f"{side}_{joint}") if lm else None
    if p is None:
        return None
    return p[0], p[1]


def _nanmin(a: np.ndarray) -> float:
    a = a[np.isfinite(a)]
    return float(a.min()) if a.size else math.nan


def _nanmax(a: np.ndarray) -> float:
    a = a[np.isfinite(a)]
    return float(a.max()) if a.size else math.nan


def _peak(a: np.ndarray, window: int = 5) -> float:
    """Robust peak for form-error angles (1.5).

    Real gym videos (Mendeley test set) showed single-frame landmark glitches
    that pushed e.g. the max trunk lean from ~45 deg to ~100 deg and made the
    starting form look unstable. A running median over ``window`` frames
    removes spikes of up to two frames but keeps any lean that lasts longer,
    so a real form error is still measured."""
    a = a[np.isfinite(a)]
    if a.size == 0:
        return math.nan
    if a.size < window:
        return float(np.median(a)) if a.size >= 3 else float(a.max())
    h = window // 2
    padded = np.pad(a, h, mode="edge")
    smooth = np.median(np.lib.stride_tricks.sliding_window_view(padded, window), axis=1)
    return float(smooth.max())


def _robust_range(a: np.ndarray, window: int = 5) -> float:
    """Range after the same running median as :func:`_peak` (1.5): ignores 1-2 frame glitches."""
    a = a[np.isfinite(a)]
    if a.size < window:
        return float(a.max() - a.min()) if a.size else math.nan
    h = window // 2
    smooth = np.median(np.lib.stride_tricks.sliding_window_view(np.pad(a, h, mode="edge"), window), axis=1)
    return float(smooth.max() - smooth.min())


def _fine(v: float, limit: float) -> bool:
    return not math.isfinite(v) or abs(v) <= limit


def _squat_plausible(f: Dict[str, float]) -> bool:
    return _fine(f.get("trunk_lean", math.nan), 90.0)


def _curl_plausible(f: Dict[str, float]) -> bool:
    return _fine(f.get("trunk_signed", math.nan), 45.0) and _fine(f.get("upper_arm_drift", math.nan), 120.0)


def _pushup_plausible(f: Dict[str, float]) -> bool:
    return _fine(f.get("body_line_dev", math.nan), 70.0)


def _nanrange(a: np.ndarray) -> float:
    a = a[np.isfinite(a)]
    return float(a.max() - a.min()) if a.size else math.nan


# --------------------------------------------------------------------------
# Squat (side view): knee angle = hip-knee-ankle, hip angle = shoulder-hip-knee
# --------------------------------------------------------------------------

def _squat_frame(lm: Landmarks, side: str) -> Dict[str, float]:
    sh, hip, knee, ank = (_pt(lm, side, j) for j in ("shoulder", "hip", "knee", "ankle"))
    return {
        "knee_angle": joint_angle(hip, knee, ank),
        "hip_angle": joint_angle(sh, hip, knee),
        "trunk_lean": angle_from_vertical(sh, hip),
    }


def _squat_rep(f: Dict[str, np.ndarray], duration: float) -> Dict[str, float]:
    knee = f["knee_angle"]
    return {
        "depth_knee_min": _nanmin(knee),
        "knee_top": _nanmax(knee),
        "knee_rom": _nanrange(knee),
        "hip_min": _nanmin(f["hip_angle"]),
        "trunk_lean_max": _peak(f["trunk_lean"]),
        "duration_s": duration,
    }


SQUAT = ExerciseSpec(
    name="squat",
    display_name="Bodyweight squat",
    primary_angle="knee_angle",
    primary_label="Knee angle",
    required_joints=("shoulder", "hip", "knee", "ankle"),
    thresholds=RepThresholds(top=155.0, start=145.0, count=125.0),
    metrics=(
        MetricSpec("depth_knee_min", "Squat depth (min knee angle)", "deg", "higher_worse", 8.0,
                   phrase_up="squat {v}° shallower", phrase_down="squat {v}° deeper"),
        MetricSpec("knee_rom", "Knee range of motion", "deg", "lower_worse", 10.0,
                   phrase_up="{v}° more knee movement", phrase_down="{v}° less knee movement"),
        MetricSpec("hip_min", "Min hip angle", "deg", "higher_worse", 10.0, primary=False,
                   phrase_up="hips bend {v}° less", phrase_down="hips bend {v}° more"),
        MetricSpec("trunk_lean_max", "Max trunk lean", "deg", "higher_worse", 8.0,
                   phrase_up="{v}° more forward lean", phrase_down="{v}° less forward lean"),
        MetricSpec("duration_s", "Repetition time", "s", "both", 0.3, rel_tolerance=0.35,
                   phrase_up="{v} s slower", phrase_down="{v} s faster", gates_baseline=False),
        MetricSpec("knee_top", "Knee angle at top", "deg", "lower_worse", 8.0, primary=False,
                   phrase_up="stands {v}° straighter", phrase_down="stands up {v}° less"),
    ),
    rules=(
        RuleSpec("squat_depth", "depth_knee_min", "<=", 110.0, "depth reached", "shallow squat (knee angle above 110°)"),
        RuleSpec("squat_lean", "trunk_lean_max", "<=", 50.0, "trunk controlled", "strong forward lean (over 50°)"),
        RuleSpec("squat_stand", "knee_top", ">=", 160.0, "full stand", "did not fully stand up (knee below 160°)"),
    ),
    frame_features=_squat_frame,
    rep_metrics=_squat_rep,
    plausible=_squat_plausible,
    setup_hint="Side view, whole body visible (shoulder, hip, knee, ankle).",
    primary_metric="depth_knee_min",
)


# --------------------------------------------------------------------------
# Biceps curl (side view): elbow angle = shoulder-elbow-wrist
# --------------------------------------------------------------------------

def _curl_frame(lm: Landmarks, side: str) -> Dict[str, float]:
    sh, el, wr, hip = (_pt(lm, side, j) for j in ("shoulder", "elbow", "wrist", "hip"))
    return {
        "elbow_angle": joint_angle(sh, el, wr),
        # Upper arm vs torso line: grows when the elbow travels forward.
        "upper_arm_drift": angle_between_segments(sh, el, sh, hip),
        "trunk_signed": signed_angle_from_vertical(sh, hip),
    }


def _curl_rep(f: Dict[str, np.ndarray], duration: float) -> Dict[str, float]:
    elbow = f["elbow_angle"]
    return {
        "peak_flexion": _nanmin(elbow),
        "extension": _nanmax(elbow),
        "elbow_rom": _nanrange(elbow),
        "upper_arm_drift_max": _peak(f["upper_arm_drift"]),
        "trunk_swing": _robust_range(f["trunk_signed"]),
        "duration_s": duration,
    }


BICEPS_CURL = ExerciseSpec(
    name="curl",
    display_name="Biceps curl",
    primary_angle="elbow_angle",
    primary_label="Elbow angle",
    required_joints=("shoulder", "elbow", "wrist", "hip"),
    thresholds=RepThresholds(top=135.0, start=125.0, count=90.0),
    metrics=(
        MetricSpec("peak_flexion", "Peak flexion (min elbow angle)", "deg", "higher_worse", 10.0,
                   phrase_up="curl stops {v}° earlier", phrase_down="curl goes {v}° higher"),
        MetricSpec("elbow_rom", "Elbow range of motion", "deg", "lower_worse", 12.0,
                   phrase_up="{v}° more elbow movement", phrase_down="{v}° less elbow movement"),
        MetricSpec("extension", "Arm extension (max elbow angle)", "deg", "lower_worse", 10.0, primary=False,
                   phrase_up="arm {v}° straighter at the bottom", phrase_down="arm {v}° less straight at the bottom"),
        MetricSpec("upper_arm_drift_max", "Upper-arm angle relative to torso", "deg", "higher_worse", 8.0,
                   phrase_up="upper-arm angle increases {v}°", phrase_down="upper-arm angle decreases {v}°"),
        MetricSpec("trunk_swing", "Trunk swing", "deg", "higher_worse", 5.0,
                   phrase_up="{v}° more body swing", phrase_down="{v}° less body swing"),
        MetricSpec("duration_s", "Repetition time", "s", "both", 0.3, rel_tolerance=0.35,
                   phrase_up="{v} s slower", phrase_down="{v} s faster", gates_baseline=False),
    ),
    rules=(
        RuleSpec("curl_top", "peak_flexion", "<=", 60.0, "full curl", "curl not completed (elbow above 60° at the top)"),
        RuleSpec("curl_extend", "extension", ">=", 150.0, "full extension", "arm not fully straightened (below 150°)"),
        RuleSpec("curl_drift", "upper_arm_drift_max", "<=", 30.0, "elbow stable", "upper-arm angle exceeds 30°"),
        RuleSpec("curl_swing", "trunk_swing", "<=", 15.0, "no body swing", "body swing / momentum (over 15°)"),
    ),
    frame_features=_curl_frame,
    rep_metrics=_curl_rep,
    plausible=_curl_plausible,
    setup_hint="Side view, working arm towards the camera (shoulder, elbow, wrist, hip).",
    primary_metric="peak_flexion",
)


# --------------------------------------------------------------------------
# Push-up (side view, 1.4): elbow angle = shoulder-elbow-wrist,
# body line = shoulder-hip-ankle (180 deg = straight; a sagging or piking hip lowers it)
# --------------------------------------------------------------------------

def _pushup_frame(lm: Landmarks, side: str) -> Dict[str, float]:
    sh, el, wr, hip, ank = (_pt(lm, side, j) for j in ("shoulder", "elbow", "wrist", "hip", "ankle"))
    line = joint_angle(sh, hip, ank)
    return {
        "elbow_angle": joint_angle(sh, el, wr),
        "body_line_dev": 180.0 - line if math.isfinite(line) else math.nan,
    }


def _pushup_rep(f: Dict[str, np.ndarray], duration: float) -> Dict[str, float]:
    elbow = f["elbow_angle"]
    return {
        "depth_elbow_min": _nanmin(elbow),
        "lockout": _nanmax(elbow),
        "elbow_rom": _nanrange(elbow),
        "body_line_dev_max": _peak(f["body_line_dev"]),
        "duration_s": duration,
    }


PUSHUP = ExerciseSpec(
    name="pushup",
    display_name="Push-up",
    primary_angle="elbow_angle",
    primary_label="Elbow angle",
    required_joints=("shoulder", "elbow", "wrist", "hip", "ankle"),
    thresholds=RepThresholds(top=150.0, start=140.0, count=110.0),
    metrics=(
        MetricSpec("depth_elbow_min", "Push-up depth (min elbow angle)", "deg", "higher_worse", 8.0,
                   phrase_up="push-up {v}° shallower", phrase_down="push-up {v}° deeper"),
        MetricSpec("elbow_rom", "Elbow range of motion", "deg", "lower_worse", 12.0,
                   phrase_up="{v}° more elbow movement", phrase_down="{v}° less elbow movement"),
        MetricSpec("lockout", "Arm extension at the top (max elbow angle)", "deg", "lower_worse", 8.0, primary=False,
                   phrase_up="arms {v}° straighter at the top", phrase_down="arms {v}° less straight at the top"),
        MetricSpec("body_line_dev_max", "Body line bend (max)", "deg", "higher_worse", 6.0,
                   phrase_up="body line bends {v}° more", phrase_down="body line bends {v}° less"),
        MetricSpec("duration_s", "Repetition time", "s", "both", 0.3, rel_tolerance=0.35,
                   phrase_up="{v} s slower", phrase_down="{v} s faster", gates_baseline=False),
    ),
    rules=(
        RuleSpec("pushup_depth", "depth_elbow_min", "<=", 100.0, "depth reached", "shallow push-up (elbow above 100°)"),
        RuleSpec("pushup_lockout", "lockout", ">=", 155.0, "arms straightened", "arms not straightened at the top (below 155°)"),
        RuleSpec("pushup_body", "body_line_dev_max", "<=", 20.0, "body line kept", "hips sag or pike (body line bends over 20°)"),
    ),
    frame_features=_pushup_frame,
    rep_metrics=_pushup_rep,
    plausible=_pushup_plausible,
    setup_hint="Side view, whole body visible (shoulder, elbow, wrist, hip, ankle).",
    primary_metric="depth_elbow_min",
)


EXERCISES: Dict[str, ExerciseSpec] = {"squat": SQUAT, "curl": BICEPS_CURL, "pushup": PUSHUP}
_DEFAULT_SPECS: Dict[str, ExerciseSpec] = dict(EXERCISES)
# exercise -> {"file", "created", "sets", "thresholds"} when calibrated thresholds are active (1.4)
CALIBRATION: Dict[str, Dict] = {}


def apply_calibration(model_dir) -> Dict[str, Dict]:
    """Load ``calibration_<exercise>.json`` files written by ``formcheck calibrate --apply``.

    Always starts from the built-in thresholds, so removing a file restores them. Only the
    thresholds of existing checks change; the checks, metrics and decision method do not.
    """
    import dataclasses
    import json
    from pathlib import Path
    CALIBRATION.clear()
    EXERCISES.update(_DEFAULT_SPECS)
    for name, spec in _DEFAULT_SPECS.items():
        path = Path(model_dir) / f"calibration_{name}.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            chosen = {k: float(v) for k, v in (data.get("thresholds") or {}).items()
                      if any(r.key == k for r in spec.rules) and math.isfinite(float(v))}
        except (OSError, ValueError, TypeError, AttributeError):
            continue
        if not chosen:
            continue
        rules = tuple(dataclasses.replace(r, threshold=chosen.get(r.key, r.threshold)) for r in spec.rules)
        EXERCISES[name] = dataclasses.replace(spec, rules=rules)
        CALIBRATION[name] = {"file": path.name, "created": data.get("created"), "sets": data.get("sets"), "thresholds": chosen}
    return dict(CALIBRATION)


def rule_thresholds() -> Dict[str, Dict[str, float]]:
    return {name: {r.key: r.threshold for r in spec.rules} for name, spec in EXERCISES.items()}


def get_exercise(name: str) -> ExerciseSpec:
    key = name.lower().replace("-", "_").replace(" ", "_")
    aliases = {"biceps_curl": "curl", "bicep_curl": "curl", "curls": "curl", "squats": "squat",
               "push_up": "pushup", "push_ups": "pushup", "pushups": "pushup"}
    key = aliases.get(key, key)
    if key not in EXERCISES:
        raise ValueError(f"Unknown exercise '{name}'. Choose from: {', '.join(EXERCISES)}")
    return EXERCISES[key]


def side_visibility(lm: Landmarks, side: str, joints: Sequence[str]) -> float:
    vals = []
    for j in joints:
        p = lm.get(f"{side}_{j}") if lm else None
        vals.append(p[2] if p is not None and len(p) > 2 and all(math.isfinite(v) for v in p[:3]) else 0.0)
    return float(min(vals)) if vals else 0.0


def choose_side(frames: Sequence[Landmarks], joints: Sequence[str]) -> str:
    """Pick the body side whose required joints are most visible.

    The side is then locked for the whole set, because switching sides would
    create false differences (midterm report, 4.1.3).
    """
    scores = {s: [] for s in SIDES}
    for lm in frames:
        if not lm:
            continue
        for s in SIDES:
            scores[s].append(side_visibility(lm, s, joints))
    means = {s: (float(np.mean(v)) if v else 0.0) for s, v in scores.items()}
    return max(SIDES, key=lambda s: means[s])
