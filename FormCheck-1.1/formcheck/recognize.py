"""Automatic exercise recognition (FormCheck 1.2, push-up 1.4): squat, biceps curl or push-up.

Rule-based and explainable: a squat bends the knee a lot; a curl bends the elbow a lot
while the knees stay straight and the trunk is upright; a push-up bends the elbow a lot
while the body is close to horizontal. The ranges are robust (5th-95th percentile)
over the frames seen so far, on the body side where the joints are visible.

Prototype thresholds, chosen from the movement definitions (a counted squat needs
the knee below 125 deg from ~170 deg standing; a counted curl the elbow below 90 deg
from ~150 deg); not validated on recordings.
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from .geometry import joint_angle

SQUAT_KNEE_RANGE = 40.0     # deg
CURL_ELBOW_RANGE = 50.0     # deg
CURL_MAX_KNEE_RANGE = 20.0  # deg: knees stay nearly straight during curls
PUSHUP_ELBOW_RANGE = 40.0   # deg
HORIZONTAL_TRUNK = 50.0     # deg from vertical (median): the body is lying, not standing
MIN_SAMPLES = 15            # frames with a measurable angle
VIS = 0.5

Landmarks = Dict[str, Tuple[float, float, float]]


def _angle(lm: Landmarks, side: str, a: str, b: str, c: str) -> float:
    pts = []
    for j in (a, b, c):
        p = lm.get(f"{side}_{j}") if lm else None
        if p is None or len(p) < 3 or not all(math.isfinite(v) for v in p[:3]) or p[2] < VIS:
            return math.nan
        pts.append((p[0], p[1]))
    return joint_angle(*pts)


def _robust_range(values: List[float]) -> Optional[float]:
    v = np.array([x for x in values if math.isfinite(x)], float)
    if v.size < MIN_SAMPLES:
        return None
    return float(np.percentile(v, 95) - np.percentile(v, 5))


def _best_range(frames: Sequence[Tuple[float, Optional[Landmarks]]], joints: Tuple[str, str, str]) -> Optional[float]:
    best = None
    for side in ("left", "right"):
        r = _robust_range([_angle(lm, side, *joints) for _, lm in frames])
        if r is not None and (best is None or r > best):
            best = r
    return best


def _trunk_tilt(frames) -> Optional[float]:
    """Median angle of the shoulder-hip line from vertical over the visible frames."""
    from .geometry import angle_from_vertical
    vals = []
    for _, lm in frames:
        for side in ("left", "right"):
            s, h = (lm.get(f"{side}_shoulder") if lm else None), (lm.get(f"{side}_hip") if lm else None)
            if s and h and len(s) > 2 and len(h) > 2 and s[2] >= VIS and h[2] >= VIS:
                a = angle_from_vertical((s[0], s[1]), (h[0], h[1]))
                if math.isfinite(a):
                    vals.append(a)
                break
    return float(np.median(vals)) if len(vals) >= MIN_SAMPLES else None


def classify(frames: Sequence[Tuple[float, Optional[Landmarks]]]) -> Dict:
    """Return {"exercise": "squat" | "curl" | "pushup" | None, "knee_range", "elbow_range", "trunk_tilt"}."""
    knee = _best_range(frames, ("hip", "knee", "ankle"))
    elbow = _best_range(frames, ("shoulder", "elbow", "wrist"))
    tilt = _trunk_tilt(frames)
    lying = tilt is not None and tilt >= HORIZONTAL_TRUNK
    exercise = None
    if lying:
        if elbow is not None and elbow >= PUSHUP_ELBOW_RANGE:
            exercise = "pushup"
    elif knee is not None and knee >= SQUAT_KNEE_RANGE:
        exercise = "squat"
    elif elbow is not None and elbow >= CURL_ELBOW_RANGE and (knee is None or knee <= CURL_MAX_KNEE_RANGE):
        exercise = "curl"
    return {"exercise": exercise,
            "knee_range": None if knee is None else round(knee, 1),
            "elbow_range": None if elbow is None else round(elbow, 1),
            "trunk_tilt": None if tilt is None else round(tilt, 1)}
