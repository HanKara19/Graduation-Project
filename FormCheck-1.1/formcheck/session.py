"""Glue between frames, the repetition tracker, live feedback and the report."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .analysis import FeedbackEvent, LiveFeedback, SessionAnalysis, analyze_session
from .draw import PHASE_TEXT, draw_panel, draw_skeleton
from .exercises import ExerciseSpec
from .report import save_outputs
from .reps import RepRecord, RepTracker

VERTEX = {"knee_angle": "knee", "elbow_angle": "elbow"}


class Session:
    def __init__(self, spec: ExerciseSpec, baseline_reps: int = 3, side: Optional[str] = None,
                 persistence: int = 2):
        self.spec = spec
        self.baseline_reps = baseline_reps
        self.persistence = persistence
        self.tracker = RepTracker(spec, side=side)
        self.live = LiveFeedback(spec, baseline_reps, persistence)
        self.frame_log: List[Dict] = []
        self.message = ""
        self.short = ""
        self.level = "info"
        self.events: List[Tuple[RepRecord, FeedbackEvent]] = []

    def feed(self, t: float, landmarks: Optional[Dict]) -> List[Tuple[RepRecord, FeedbackEvent]]:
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
        analysis = analyze_session(self.spec, self.tracker.reps, self.baseline_reps, self.persistence)
        meta = dict(meta)
        meta.update({
            "side": self.tracker.side,
            "frames": self.tracker.frames_total,
            "frames_with_body": self.tracker.frames_valid,
            "baseline_size": self.baseline_reps,
            "persistence": self.persistence,
        })
        paths = save_outputs(out_dir, self.spec, self.tracker.reps, analysis, self.frame_log, meta)
        from .research.records import save_records
        paths["records"] = save_records(out_dir, self.tracker.reps)
        return analysis, paths
