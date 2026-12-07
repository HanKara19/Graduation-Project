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
        "trunk_lean_max": _nanmax(f["trunk_lean"]),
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
                   phrase_up="{v} s slower", phrase_down="{v} s faster"),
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
    setup_hint="Side view, whole body visible (shoulder, hip, knee, ankle).",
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
        "upper_arm_drift_max": _nanmax(f["upper_arm_drift"]),
        "trunk_swing": _nanrange(f["trunk_signed"]),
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
                   phrase_up="{v} s slower", phrase_down="{v} s faster"),
    ),
    rules=(
        RuleSpec("curl_top", "peak_flexion", "<=", 60.0, "full curl", "curl not completed (elbow above 60° at the top)"),
        RuleSpec("curl_extend", "extension", ">=", 150.0, "full extension", "arm not fully straightened (below 150°)"),
        RuleSpec("curl_drift", "upper_arm_drift_max", "<=", 30.0, "elbow stable", "upper-arm angle exceeds 30°"),
        RuleSpec("curl_swing", "trunk_swing", "<=", 15.0, "no body swing", "body swing / momentum (over 15°)"),
    ),
    frame_features=_curl_frame,
    rep_metrics=_curl_rep,
    setup_hint="Side view, working arm towards the camera (shoulder, elbow, wrist, hip).",
)


EXERCISES: Dict[str, ExerciseSpec] = {"squat": SQUAT, "curl": BICEPS_CURL}


def get_exercise(name: str) -> ExerciseSpec:
    key = name.lower().replace("-", "_").replace(" ", "_")
    aliases = {"biceps_curl": "curl", "bicep_curl": "curl", "curls": "curl", "squats": "squat"}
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
