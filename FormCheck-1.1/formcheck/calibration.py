"""Conservative live-camera readiness: visibility + starting pose over time.

This is not camera-angle, lighting, or multi-person validation.
"""
import math
from .exercises import side_visibility
from .reps import MIN_VISIBILITY, SIDE_LOCK_FRAMES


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
        self._status = {"visible": False, "start_pose": False, "stable": False, "ready": False}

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
        self._status = {"visible": visible, "start_pose": bool(candidates), "stable": stable, "ready": stable}
        return stable

    def status(self):
        return dict(self._status)
