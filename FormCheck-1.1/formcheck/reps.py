"""Streaming repetition segmentation.

Feed one frame at a time (timestamp + landmarks). The tracker locks onto one
body side, smooths the joint angles, follows the movement phases and emits a
:class:`RepRecord` every time a repetition ends - whether it was counted or
left out (incomplete, interrupted, too fast). Left-out movements are kept
with a reason instead of being silently dropped (midterm report, 4.2.2).
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Dict, List, Optional, Tuple

import numpy as np

from .exercises import ExerciseSpec, Landmarks, choose_side, side_visibility
from .geometry import EmaSmoother

MIN_VISIBILITY = 0.5
SIDE_LOCK_FRAMES = 10
SIDE_RECHECK_FRAMES = 30
CURVE_MAX_GAP_S = 0.15  # longest gap bridged when resampling the movement curve
LOW_QUALITY_MISSING_RATIO = 0.25


@dataclass
class RepRecord:
    number: Optional[int]  # 1..n for counted reps, None for left-out movements
    status: str  # counted | incomplete | interrupted | too_fast | too_slow | unfinished
    t_start: float
    t_end: float
    metrics: Dict[str, float]
    frames: int
    missing_frames: int
    reason: str = ""
    info: Dict = field(default_factory=dict)
    attempt_id: Optional[int] = None
    peak_pose: Dict = field(default_factory=dict)
    curve: List[Optional[float]] = field(default_factory=list)
    metric_coverage: Dict[str, float] = field(default_factory=dict)
    # Descriptive extras that never enter the decision (1.2: 3-D primary angle).
    extra: Dict = field(default_factory=dict)

    @property
    def missing_ratio(self) -> float:
        return self.missing_frames / self.frames if self.frames else 1.0

    @property
    def quality_ok(self) -> bool:
        return self.missing_ratio <= LOW_QUALITY_MISSING_RATIO

    @property
    def counted(self) -> bool:
        return self.status == "counted"

    def to_dict(self) -> Dict:
        return {
            "number": self.number,
            "attempt_id": self.attempt_id,
            "status": self.status,
            "t_start": round(self.t_start, 3),
            "t_end": round(self.t_end, 3),
            "frames": self.frames,
            "missing_frames": self.missing_frames,
            "missing_ratio": round(self.missing_ratio, 3),
            "quality_ok": self.quality_ok,
            "reason": self.reason,
            **{k: (None if not math.isfinite(v) else round(float(v), 2)) for k, v in self.metrics.items()},
        }


@dataclass
class _Sample:
    t: float
    valid: bool
    features: Dict[str, float]
    pose: Dict = field(default_factory=dict)


class RepTracker:
    WAIT_TOP, TOP, IN_REP, FINISHING = "wait_top", "top", "in_rep", "finishing"

    def __init__(self, spec: ExerciseSpec, side: Optional[str] = None, smoothing_alpha: float = 0.6):
        self.spec = spec
        self.th = spec.thresholds
        self.side = side
        self._side_fixed = side is not None
        # 1.5: a side chosen automatically may be corrected once, before the first counted repetition,
        # when it is hardly visible while the other side is clearly visible (real videos: the set
        # started facing the other way, so the hidden arm was locked for the whole set).
        self._side_window: Deque[Tuple[bool, bool]] = deque(maxlen=SIDE_RECHECK_FRAMES)
        self.side_switches = 0
        self._pending: List[Tuple[float, Landmarks]] = []
        self._smoothers: Dict[str, EmaSmoother] = {}
        self._alpha = smoothing_alpha
        self.state = self.WAIT_TOP
        self._preroll: Deque[_Sample] = deque()
        self._buf: List[_Sample] = []
        self._t_leave_top: float = math.nan
        self._t_return_top: float = math.nan
        self._t_last_valid: float = math.nan
        self._finish_peak: float = -math.inf
        self.reps: List[RepRecord] = []
        self.counted = 0
        self.frames_total = 0
        self.frames_valid = 0
        self.last_features: Dict[str, float] = {}
        self.last_valid = False

    # ------------------------------------------------------------------ API
    def update(self, t: float, landmarks: Optional[Landmarks]) -> List[RepRecord]:
        """Process one frame. Returns the repetitions that ended on this frame."""
        if self.side is None:
            self._pending.append((t, landmarks))
            # Only lock to a side with enough genuinely visible frames.
            eligible = {side: [lm for _, lm in self._pending if lm and
                        side_visibility(lm, side, self.spec.required_joints) >= MIN_VISIBILITY]
                        for side in ("left", "right")}
            ready = [side for side, frames in eligible.items() if len(frames) >= SIDE_LOCK_FRAMES]
            if not ready:
                # Limit memory while a user is outside the frame.
                if len(self._pending) > 300:
                    self._pending.pop(0)
                    self.frames_total += 1
                return []
            self.side = max(ready, key=lambda side: sum(side_visibility(lm, side, self.spec.required_joints)
                           for lm in eligible[side]) / len(eligible[side]))
            pending, self._pending = self._pending, []
            out: List[RepRecord] = []
            for tt, lm in pending:
                out.extend(self._process(tt, lm))
            return out
        self._recheck_side(landmarks)
        return self._process(t, landmarks)

    def _recheck_side(self, landmarks: Optional[Landmarks]) -> None:
        if self._side_fixed or self.counted > 0 or self.state in (self.IN_REP, self.FINISHING):
            if self.counted > 0:
                self._side_window.clear()
            return
        other = "right" if self.side == "left" else "left"
        joints = self.spec.required_joints
        self._side_window.append((bool(landmarks) and side_visibility(landmarks, self.side, joints) >= MIN_VISIBILITY,
                                  bool(landmarks) and side_visibility(landmarks, other, joints) >= MIN_VISIBILITY))
        if len(self._side_window) < SIDE_RECHECK_FRAMES:
            return
        mine = sum(a for a, _ in self._side_window) / len(self._side_window)
        theirs = sum(b for _, b in self._side_window) / len(self._side_window)
        if mine < 0.3 and theirs >= 0.8:
            self.side = other
            self.side_switches += 1
            self._smoothers.clear()
            self._side_window.clear()
            self._reset_to_wait()

    def finish(self) -> List[RepRecord]:
        """Flush at the end of the set."""
        out: List[RepRecord] = []
        if self.side is None and self._pending:
            self.frames_total += len(self._pending)
            self._pending.clear()
        if self.state == self.FINISHING:
            out.append(self._close_rep())
        elif self.state == self.IN_REP and self._buf:
            out.append(self._make_record("unfinished", "set ended during a movement", self._buf[-1].t))
            self.state = self.WAIT_TOP
        return out

    @property
    def phase(self) -> str:
        return self.state

    # ------------------------------------------------------------ internals
    def _smooth(self, key: str, x: float) -> float:
        if key not in self._smoothers:
            self._smoothers[key] = EmaSmoother(self._alpha)
        return self._smoothers[key].update(x)

    def _process(self, t: float, lm: Optional[Landmarks]) -> List[RepRecord]:
        self.frames_total += 1
        out = []
        if (self.state in (self.IN_REP, self.FINISHING) and math.isfinite(self._t_last_valid)
                and t - self._t_last_valid > self.th.max_gap_s):
            out.append(self._make_record("interrupted", "body points lost for too long", t))
            self._reset_to_wait()
            self._smoothers.clear()
        valid = bool(lm) and side_visibility(lm, self.side, self.spec.required_joints) >= MIN_VISIBILITY
        if valid:
            raw = self.spec.frame_features(lm, self.side)
            if self.spec.plausible is not None and not self.spec.plausible(raw):
                raw = {k: math.nan for k in raw}   # impossible skeleton: same as no body (1.5)
            feats = {k: self._smooth(k, v) for k, v in raw.items()}
            valid = math.isfinite(feats.get(self.spec.primary_angle, math.nan))
        else:
            feats = {k: self._smooth(k, math.nan) for k in self._smoothers} or {self.spec.primary_angle: math.nan}
        if valid:
            self.frames_valid += 1
            self._t_last_valid = t
        self.last_features = feats
        self.last_valid = valid
        pose = {j: (float(p[0]), float(p[1])) for j in self.spec.required_joints
                if (p := lm.get(f"{self.side}_{j}")) is not None and len(p) >= 3
                and all(math.isfinite(v) for v in p[:3]) and p[2] >= MIN_VISIBILITY} if valid else {}
        sample = _Sample(t, valid, feats, pose)
        return out + self._step(sample)

    def _step(self, s: _Sample) -> List[RepRecord]:
        th = self.th
        a = s.features.get(self.spec.primary_angle, math.nan)
        out: List[RepRecord] = []

        if self.state in (self.IN_REP, self.FINISHING):
            self._buf.append(s)
            # A long tracking gap inside a movement makes it unreliable.
            if not s.valid and math.isfinite(self._t_last_valid) and s.t - self._t_last_valid > th.max_gap_s:
                out.append(self._make_record("interrupted", "body points lost for too long", s.t))
                self._reset_to_wait()
                return out

        if not math.isfinite(a):
            if self.state in (self.WAIT_TOP, self.TOP):
                self._push_preroll(s)
            return out

        if self.state == self.WAIT_TOP:
            if a >= th.top:
                self.state = self.TOP
            self._push_preroll(s)
        elif self.state == self.TOP:
            self._push_preroll(s)
            if a < th.start:
                self.state = self.IN_REP
                self._t_leave_top = s.t
                self._buf = list(self._preroll)
                self._preroll.clear()
        elif self.state == self.IN_REP:
            if s.t - self._t_leave_top > th.max_duration_s:
                out.append(self._make_record("too_slow", "movement took too long", s.t))
                self._reset_to_wait()
            elif a >= th.top:
                self.state = self.FINISHING
                self._t_return_top = s.t
                self._finish_peak = a
        elif self.state == self.FINISHING:
            # Keep collecting while the joint is still opening, so the top
            # position (e.g. full stand / full extension) is measured.
            self._finish_peak = max(self._finish_peak, a)
            post = s.t - self._t_return_top
            if a < th.start or a < self._finish_peak - 3.0 or post > 0.6:
                last = self._buf.pop() if a < th.start else None
                out.append(self._close_rep())
                if last is not None:
                    # The next repetition started straight away.
                    self.state = self.IN_REP
                    self._t_leave_top = last.t
                    self._buf = [last]
                else:
                    self.state = self.TOP
                    self._preroll.clear()
                    self._push_preroll(s)
        return out

    def _push_preroll(self, s: _Sample) -> None:
        self._preroll.append(s)
        while self._preroll and s.t - self._preroll[0].t > 0.5:
            self._preroll.popleft()

    def _reset_to_wait(self) -> None:
        self.state = self.WAIT_TOP
        self._buf = []
        self._preroll.clear()

    def _close_rep(self) -> RepRecord:
        th = self.th
        duration = self._t_return_top - self._t_leave_top
        prim = np.array([x.features.get(self.spec.primary_angle, math.nan) for x in self._buf], float)
        finite = prim[np.isfinite(prim)]
        min_angle = float(finite.min()) if finite.size else math.nan
        if not math.isfinite(min_angle):
            rec = self._make_record("interrupted", "no reliable angle", self._t_return_top)
        elif duration < 0.15:
            rec = self._make_record("too_fast", "movement too short - likely tracking jitter", self._t_return_top)
        elif not (min_angle < th.count):
            rec = self._make_record(
                "incomplete",
                f"{self.spec.primary_label.lower()} only reached {min_angle:.0f}° (needs below {th.count:.0f}°)",
                self._t_return_top,
            )
            rec.info = {"reached": round(min_angle), "needed": round(th.count)}
        elif duration < th.min_duration_s:
            rec = self._make_record("too_fast", f"full range in only {duration:.2f} s - likely tracking jitter",
                                    self._t_return_top)
        else:
            rec = self._make_record("counted", "", self._t_return_top)
        self._buf = []
        return rec

    def _make_record(self, status: str, reason: str, t_end: float) -> RepRecord:
        buf = self._buf
        keys = sorted({k for x in buf for k in x.features})
        arrays = {k: np.array([x.features.get(k, math.nan) if x.valid else math.nan for x in buf], float) for k in keys}
        for k in self._needed_keys():
            arrays.setdefault(k, np.array([], float))
        start = self._t_leave_top if math.isfinite(self._t_leave_top) else (buf[0].t if buf else t_end)
        end = self._t_return_top if status == "counted" or status in ("incomplete", "too_fast") else t_end
        duration = end - start if math.isfinite(end) and math.isfinite(start) else math.nan
        metrics = self.spec.rep_metrics(arrays, duration)
        missing = sum(1 for x in buf if not x.valid)
        number = None
        if status == "counted":
            self.counted += 1
            number = self.counted
        rec = RepRecord(number, status, start, t_end, metrics, len(buf), missing, reason)
        rec.attempt_id = len(self.reps) + 1
        # Explicit coverage for each metric; values from isolated valid samples
        # must not silently turn into confident comparisons.
        sources = {"depth_knee_min": "knee_angle", "knee_top": "knee_angle", "knee_rom": "knee_angle",
                   "hip_min": "hip_angle", "trunk_lean_max": "trunk_lean",
                   "peak_flexion": "elbow_angle", "extension": "elbow_angle", "elbow_rom": "elbow_angle",
                   "upper_arm_drift_max": "upper_arm_drift", "trunk_swing": "trunk_signed",
                   "depth_elbow_min": "elbow_angle", "lockout": "elbow_angle", "body_line_dev_max": "body_line_dev"}
        for k in metrics:
            a = arrays.get(sources.get(k, ""), np.array([]))
            rec.metric_coverage[k] = (float(np.isfinite(a).sum()) / len(buf) if len(buf) else 0.0) if k != "duration_s" else (1.0 - rec.missing_ratio)
        if status in ("counted", "incomplete") and rec.quality_ok:
            # Only the threshold-delimited movement interval; don't mix adjacent reps.
            motion = [x for x in buf if start <= x.t <= end]
            valid_motion = [x for x in motion if x.valid and math.isfinite(x.features.get(self.spec.primary_angle, math.nan))]
            if valid_motion:
                peak = min(valid_motion, key=lambda x: x.features[self.spec.primary_angle])
                rec.peak_pose = {"points": peak.pose, "time": round(peak.t, 3),
                                 "angle": round(peak.features[self.spec.primary_angle], 2)}
            if len(motion) >= 2 and end > start:
                ts_all = np.array([x.t for x in motion])
                ys_all = np.array([x.features.get(self.spec.primary_angle, math.nan) if x.valid else math.nan
                                   for x in motion])
                ok = np.isfinite(ys_all)
                ts, ys = ts_all[ok], ys_all[ok]
                # Interpolate between the nearest VALID samples when they are at most
                # CURVE_MAX_GAP_S apart; longer missing intervals stay missing.
                # (v0.8 interpolated between adjacent frames even when one of them was
                # invalid, so a single dropped frame removed ~10 % of the curve.)
                for t in np.linspace(start, end, 101):
                    i = int(np.searchsorted(ts, t, side="left"))
                    if i < len(ts) and abs(ts[i] - t) < 1e-8:
                        val = ys[i]
                    elif 0 < i < len(ts) and ts[i] > ts[i-1] and ts[i]-ts[i-1] <= CURVE_MAX_GAP_S:
                        val = ys[i-1] + (ys[i]-ys[i-1]) * (t-ts[i-1])/(ts[i]-ts[i-1])
                    else:
                        val = math.nan
                    rec.curve.append(round(float(val), 2) if math.isfinite(val) else None)
        self.reps.append(rec)
        return rec

    def _needed_keys(self):
        # Keys the rep_metrics function expects, derived from a dummy frame.
        dummy = {f"{s}_{j}": (0.0, 0.0, 1.0) for s in ("left", "right") for j in
                 ("shoulder", "elbow", "wrist", "hip", "knee", "ankle")}
        return self.spec.frame_features(dummy, "left").keys()
