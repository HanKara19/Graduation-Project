"""Run the app's analysis on one recorded video, without a window (for experiments)."""

from __future__ import annotations

import datetime as dt
import time
from pathlib import Path
from typing import Callable, Optional

import cv2

from .. import __version__
from ..exercises import get_exercise
from ..performance import PerfMeter
from ..session import Session
from ..timing import VideoClock, valid_fps


def analyze_video(video: Path, exercise: str, out_dir: Path, *, model: str = "full", baseline: int = 3,
                  persistence: int = 2, pose_factory: Optional[Callable] = None):
    spec = get_exercise(exercise)
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise RuntimeError(f"Could not read video: {video}")
    fps = valid_fps(cap.get(cv2.CAP_PROP_FPS))
    clock = VideoClock(fps)
    if pose_factory is None:
        from ..pose import PoseEstimator
        pose = PoseEstimator(model=model)
    else:
        pose = pose_factory(model=model)
    session = Session(spec, baseline_reps=baseline, persistence=persistence)
    perf = PerfMeter(live=False, model=model, max_gap_s=spec.thresholds.max_gap_s)
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            t = clock.update(cap.get(cv2.CAP_PROP_POS_MSEC))
            it0 = time.perf_counter()
            lm = pose.process(frame, int(t * 1000))
            session.feed(t, lm)
            perf.frame(time.monotonic(), time.perf_counter() - it0, t)
    finally:
        cap.release()
        stats = getattr(pose, "visibility_stats", None)
        close = getattr(pose, "close", None)
        if close:
            close()
    meta = {"source": Path(video).name, "exercise": spec.display_name, "mode": "experiment",
            "model": model, "version": __version__, "fps": round(fps, 2),
            "video_timestamp_fallback_frames": clock.fallback_frames,
            "created": dt.datetime.now().isoformat(timespec="seconds"),
            "performance": perf.summary(), "visibility": stats.to_dict() if stats is not None else None}
    return session.finish(Path(out_dir), meta)
