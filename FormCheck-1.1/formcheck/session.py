"""Glue between frames, the repetition tracker, live feedback and the report."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .analysis import FeedbackEvent, LiveFeedback, SessionAnalysis, analyze_session
from .draw import PHASE_TEXT, draw_panel, draw_skeleton
from .exercises import ExerciseSpec
from .geometry import joint_angle_3d
from .report import save_outputs
from .reps import RepRecord, RepTracker

VERTEX = {"knee_angle": "knee", "elbow_angle": "elbow"}
VERTEX_3D = {"knee_angle": ("hip", "knee", "ankle"), "elbow_angle": ("shoulder", "elbow", "wrist")}


class Session:
    def __init__(self, spec: ExerciseSpec, baseline_reps: int = 3, side: Optional[str] = None,
                 persistence: int = 2, warmup: int = 0):
        self.spec = spec
        self.baseline_reps = baseline_reps
        self.persistence = persistence
        self.warmup = warmup
        self.tracker = RepTracker(spec, side=side)
        self.live = LiveFeedback(spec, baseline_reps, persistence, warmup)
        self.frame_log: List[Dict] = []
        self.message = ""
        self.short = ""
        self.level = "info"
        self.events: List[Tuple[RepRecord, FeedbackEvent]] = []
        self.angles3d: List[Tuple[float, float]] = []   # (t, 3-D primary angle), experimental

    def feed(self, t: float, landmarks: Optional[Dict], world: Optional[Dict] = None) -> List[Tuple[RepRecord, FeedbackEvent]]:
        if world and self.tracker.side:
            joints = VERTEX_3D.get(self.spec.primary_angle)
            if joints:
                a3 = joint_angle_3d(*(world.get(f"{self.tracker.side}_{j}") for j in joints))
                if math.isfinite(a3):
                    self.angles3d.append((t, a3))
        ended = self.tracker.update(t, landmarks)
        if self.tracker.side is not None:
            row = {"t": round(t, 4), "valid": self.tracker.last_valid}
            row.update({k: (round(v, 2) if math.isfinite(v) else math.nan)
                        for k, v in self.tracker.last_features.items()})
            self.frame_log.append(row)
        out = []
        for rep in ended:
            ev = self.live.on_rep(rep)
            ev.attempt = self._attempt_number(rep)
            self.message, self.short, self.level = ev.text, ev.short, ev.level
            out.append((rep, ev))
        self.events.extend(out)
        return out

    def _attempt_number(self, rep: RepRecord) -> Optional[int]:
        """1-based movement number, identical to attempt_id in reports."""
        for i, r in enumerate(self.tracker.reps, 1):
            if r is rep:
                return i
        return None

    def _attach_3d(self) -> Dict:
        """Per movement: the deepest 3-D primary angle next to the 2-D one (descriptive only)."""
        key = self.spec.primary_metric
        if not self.angles3d:
            return {"available": False}
        diffs = []
        for rep in self.tracker.reps:
            vals = [a for t, a in self.angles3d if rep.t_start <= t <= rep.t_end]
            if not vals:
                continue
            a3 = min(vals)
            rep.extra["primary_3d"] = round(a3, 2)
            a2 = rep.metrics.get(key, math.nan)
            if rep.counted and math.isfinite(a2):
                diffs.append(a2 - a3)
        if not diffs:
            return {"available": True, "pairs": 0}
        return {"available": True, "pairs": len(diffs), "metric": key,
                "mean_diff_2d_minus_3d": round(sum(diffs) / len(diffs), 2),
                "mean_abs_diff": round(sum(abs(d) for d in diffs) / len(diffs), 2)}

    def baseline_text(self) -> str:
        n = len(self.live.base)
        if n < self.baseline_reps:
            return f"Baseline: building {n}/{self.baseline_reps}"
        if self.live.baseline_quality["status"] == "unstable":
            return "Baseline unstable: restart set"
        return "Baseline: reps " + ", ".join(str(r.number) for r in self.live.base)

    def render(self, img, landmarks: Optional[Dict], panel: bool = True) -> None:
        draw_skeleton(img, landmarks, self.tracker.side, VERTEX.get(self.spec.primary_angle))
        if not panel:  # the web page shows the same information, localised, next to the video
            return
        angle = self.tracker.last_features.get(self.spec.primary_angle, math.nan)
        draw_panel(
            img,
            exercise=self.spec.display_name,
            reps=self.tracker.counted,
            phase=PHASE_TEXT.get(self.tracker.phase, self.tracker.phase),
            angle_label=self.spec.primary_label,
            angle=angle,
            side=self.tracker.side,
            tracking_ok=self.tracker.last_valid,
            baseline_text=self.baseline_text(),
            message=self.short,
            message_level=self.level,
            hint=self.spec.setup_hint,
        )

    def finish(self, out_dir: Path, meta: Dict) -> Tuple[SessionAnalysis, Dict[str, Path]]:
        for rep in self.tracker.finish():
            ev = self.live.on_rep(rep)
            ev.attempt = self._attempt_number(rep)
            self.message, self.level = ev.text, ev.level
            self.events.append((rep, ev))
        angles3d = self._attach_3d()
        analysis = analyze_session(self.spec, self.tracker.reps, self.baseline_reps, self.persistence,
                                   warmup=self.warmup)
        meta = dict(meta)
        meta.update({
            "side": self.tracker.side,
            "frames": self.tracker.frames_total,
            "frames_with_body": self.tracker.frames_valid,
            "baseline_size": self.baseline_reps,
            "persistence": self.persistence,
            "warmup": self.warmup,
            "angles_3d": angles3d,
            "rule_thresholds": {r.key: r.threshold for r in self.spec.rules},
            "calibration": __import__("formcheck.exercises", fromlist=["CALIBRATION"]).CALIBRATION.get(self.spec.name),
        })
        paths = save_outputs(out_dir, self.spec, self.tracker.reps, analysis, self.frame_log, meta)
        from .research.records import save_records
        paths["records"] = save_records(out_dir, self.tracker.reps)
        return analysis, paths
