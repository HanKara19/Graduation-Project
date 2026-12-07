"""Processing-speed measurements for live and uploaded sets.

Two different things are measured and kept apart:

* processing speed - how many frames per second this computer actually
  analyses (pose model + analysis + drawing) and how long one frame takes;
* analysis-time gaps - the largest time step between consecutive analysed
  frames on the analysis clock. For a webcam this is caused by slow
  processing; for an uploaded video by the video's own frame rate.

The repetition tracker treats a gap longer than ``max_gap_s`` (0.7 s) as lost
tracking. This module does not relax that rule; it reports when the computer is
too slow to meet it and suggests the lighter pose model.
"""

from __future__ import annotations

import math
from collections import deque
from statistics import median
from typing import Deque, Dict, List, Optional

# Below this processed rate a 2 s repetition has fewer than ~16 frames and the
# lowest point can be missed; lighter model recommended (prototype value).
SLOW_FPS = 8.0
ROLLING_WINDOW_S = 2.0
MIN_FRAMES_FOR_ADVICE = 30


def too_slow_fps(max_gap_s: float) -> float:
    """At least two frames must fall inside one tracking-gap limit."""
    return 2.0 / max_gap_s


class PerfMeter:
    def __init__(self, *, live: bool, model: str, max_gap_s: float):
        self.live = live
        self.model = model
        self.max_gap_s = max_gap_s
        self.frames = 0
        self.proc_ms: List[float] = []
        self._wall: Deque[float] = deque()
        self._first_wall: Optional[float] = None
        self._last_wall: Optional[float] = None
        self._last_t: Optional[float] = None
        self.max_analysis_gap_s = 0.0
        self.gaps_over_limit = 0

    def frame(self, wall_t: float, proc_s: float, analysis_t: Optional[float]) -> None:
        self.frames += 1
        if math.isfinite(proc_s) and proc_s >= 0:
            self.proc_ms.append(proc_s * 1000.0)
        if self._first_wall is None:
            self._first_wall = wall_t
        self._last_wall = wall_t
        self._wall.append(wall_t)
        while self._wall and wall_t - self._wall[0] > ROLLING_WINDOW_S:
            self._wall.popleft()
        if analysis_t is not None:
            if self._last_t is not None and analysis_t > self._last_t:
                gap = analysis_t - self._last_t
                self.max_analysis_gap_s = max(self.max_analysis_gap_s, gap)
                if gap > self.max_gap_s:
                    self.gaps_over_limit += 1
            self._last_t = analysis_t

    # ------------------------------------------------------------ live view
    def rolling_fps(self) -> Optional[float]:
        if len(self._wall) < 2:
            return None
        span = self._wall[-1] - self._wall[0]
        return (len(self._wall) - 1) / span if span > 0 else None

    def level(self, fps: Optional[float]) -> str:
        if fps is None or self.frames < MIN_FRAMES_FOR_ADVICE or not self.live:
            return "ok"
        if fps < too_slow_fps(self.max_gap_s):
            return "too_slow"
        if fps < SLOW_FPS:
            return "slow"
        return "ok"

    def status(self) -> Dict:
        fps = self.rolling_fps()
        level = self.level(fps)
        recent = self.proc_ms[-30:]
        return {"fps": None if fps is None else round(fps, 1),
                "frame_ms": round(median(recent), 1) if recent else None,
                "level": level,
                "suggest_lite": level != "ok" and self.model in ("full", "heavy")}

    # --------------------------------------------------------------- report
    def summary(self) -> Dict:
        wall = (self._last_wall - self._first_wall) if self.frames > 1 else None
        avg = (self.frames - 1) / wall if wall and wall > 0 else None
        ms = sorted(self.proc_ms)
        p95 = ms[min(len(ms) - 1, int(math.ceil(0.95 * len(ms))) - 1)] if ms else None
        return {
            "frames_processed": self.frames,
            "processing_time_s": None if wall is None else round(wall, 2),
            "average_processed_fps": None if avg is None else round(avg, 2),
            "median_frame_ms": round(median(ms), 1) if ms else None,
            "p95_frame_ms": None if p95 is None else round(p95, 1),
            "max_analysis_gap_s": round(self.max_analysis_gap_s, 3),
            "gaps_over_tracking_limit": self.gaps_over_limit,
            "tracking_gap_limit_s": self.max_gap_s,
            "slow_fps_threshold": SLOW_FPS,
            "too_slow_fps_threshold": round(too_slow_fps(self.max_gap_s), 2),
            "live": self.live,
            "model": self.model,
        }
