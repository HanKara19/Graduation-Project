"""Conservative live-camera readiness: visibility + starting pose over time.

v1.2 adds two pieces of guidance that do NOT change when the analysis starts:
* which required joints are not visible (e.g. the ankles are outside the frame);
* an orientation estimate (side / angled / facing the camera) from how far apart
  the left and right shoulders and hips appear, relative to the torso length.
  In a side view they nearly overlap. It is a 2-D estimate, not a measured angle.

This is not lighting or multi-person validation.
"""
import math
from collections import deque
from statistics import median

from .exercises import side_visibility
from .reps import MIN_VISIBILITY, SIDE_LOCK_FRAMES

# Width of the shoulder/hip line relative to the torso length.
# Prototype values from body proportions (shoulder width ~0.8 x torso length facing
# the camera, ~0 in a true side view); not validated on recordings.
SIDE_MAX_RATIO = 0.35
ANGLED_MAX_RATIO = 0.65
ORIENTATION_WINDOW = 15   # frames


def orientation_ratio(landmarks):
    """Horizontal shoulder and hip separation divided by the torso length, or None."""
    if not landmarks:
        return None
    pts = {}
    for name in ("left_shoulder", "right_shoulder", "left_hip", "right_hip"):
        p = landmarks.get(name)
        if p is None or len(p) < 2 or not all(math.isfinite(v) for v in p[:2]):
            return None
        pts[name] = p
    torso = [math.dist(pts[f"{s}_shoulder"][:2], pts[f"{s}_hip"][:2]) for s in ("left", "right")]
    t = max(torso)
    if not math.isfinite(t) or t < 1e-6:
        return None
    width = (abs(pts["left_shoulder"][0] - pts["right_shoulder"][0]) + abs(pts["left_hip"][0] - pts["right_hip"][0])) / 2
    return float(width / t)


def orientation_label(ratio):
    if ratio is None:
        return None
    return "side" if ratio <= SIDE_MAX_RATIO else "angled" if ratio <= ANGLED_MAX_RATIO else "front"


def missing_joints(landmarks, joints):
    """Required joints that are not visible on the better-visible body side."""
    if not landmarks:
        return list(joints)
    best = max(("left", "right"), key=lambda s: side_visibility(landmarks, s, joints))
    out = []
    for j in joints:
        p = landmarks.get(f"{best}_{j}")
        if p is None or len(p) < 3 or not all(math.isfinite(v) for v in p[:3]) or p[2] < MIN_VISIBILITY:
            out.append(j)
    return out


class CameraReadiness:
    def __init__(self, spec, hold_seconds=0.5):
        self.spec, self.hold_seconds = spec, hold_seconds
        # Same gap limit as the repetition tracker: readiness and analysis must
        # agree on when tracking counts as lost (v0.8 used 1.0 s here, 0.7 s there).
        self.max_gap_s = spec.thresholds.max_gap_s
        self.side = None
        self._since = None
        self._last_t = None
        self._frames = 0
        self._ratios = deque(maxlen=ORIENTATION_WINDOW)
        self._status = {"visible": False, "start_pose": False, "stable": False, "ready": False,
                        "person": False, "missing": list(spec.required_joints), "orientation": None,
                        "orientation_ratio": None}

    def update(self, t, landmarks):
        candidates = []
        visible = False
        for side in ('left', 'right'):
            visibility = side_visibility(landmarks, side, self.spec.required_joints)
            if visibility >= MIN_VISIBILITY:
                visible = True
                f = self.spec.frame_features(landmarks, side)
                angle = f.get(self.spec.primary_angle, math.nan)
                if math.isfinite(angle) and angle >= self.spec.thresholds.top and all(math.isfinite(v) for v in f.values()):
                    candidates.append((visibility, side))
        side = self.side if any(s == self.side for _, s in candidates) else (max(candidates)[1] if candidates else None)
        # A gap longer than the tracker's limit means tracking was really lost.
        # (v0.7 used 0.25 s, which failed on laptops running the model at 3-5 FPS.)
        if side is None or side != self.side or self._last_t is None or t-self._last_t > self.max_gap_s or t < self._last_t:
            self._since, self._frames = t, 0
        self.side, self._last_t = side, t
        self._frames = self._frames + 1 if side else 0
        stable = bool(side and self._frames >= SIDE_LOCK_FRAMES and t-self._since >= self.hold_seconds)
        ratio = orientation_ratio(landmarks)
        if ratio is not None:
            self._ratios.append(ratio)
        elif not landmarks:
            self._ratios.clear()
        smooth = median(self._ratios) if self._ratios else None
        self._status = {"visible": visible, "start_pose": bool(candidates), "stable": stable, "ready": stable,
                        "person": bool(landmarks), "missing": missing_joints(landmarks, self.spec.required_joints),
                        "orientation": orientation_label(smooth),
                        "orientation_ratio": None if smooth is None else round(float(smooth), 2)}
        return stable

    def status(self):
        return dict(self._status)
