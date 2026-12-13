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
                  persistence: int = 2, pose_factory: Optional[Callable] = None, warmup: int = 0,
                  mode: str = "experiment", extra_meta: Optional[dict] = None):
    """``exercise="auto"`` (1.2) recognises squat or curl from the whole recording first."""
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
    frames = []
    # speed is measured while reading (both exercises use the same tracking-gap limit)
    perf = PerfMeter(live=False, model=model, max_gap_s=get_exercise("squat" if exercise == "auto" else exercise).thresholds.max_gap_s)
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            t = clock.update(cap.get(cv2.CAP_PROP_POS_MSEC))
            it0 = time.perf_counter()
            lm = pose.process(frame, int(t * 1000))
            frames.append((t, lm, getattr(pose, "last_world", None)))
            perf.frame(time.monotonic(), time.perf_counter() - it0, t)
    finally:
        cap.release()
        stats = getattr(pose, "visibility_stats", None)
        close = getattr(pose, "close", None)
        if close:
            close()
    recognition = None
    if exercise == "auto":
        from ..recognize import classify
        recognition = classify([(t, lm) for t, lm, _ in frames])
        if recognition["exercise"] is None:
            raise RuntimeError(f"Could not recognise the exercise in {video}")
        exercise = recognition["exercise"]
    spec = get_exercise(exercise)
    session = Session(spec, baseline_reps=baseline, persistence=persistence, warmup=warmup)
    for t, lm, world in frames:
        session.feed(t, lm, world)
    meta = {"source": Path(video).name, "exercise": spec.display_name, "mode": mode, "recognition": recognition,
            "model": model, "version": __version__, "fps": round(fps, 2),
            "video_timestamp_fallback_frames": clock.fallback_frames,
            "created": dt.datetime.now().isoformat(timespec="seconds"),
            "performance": perf.summary(), "visibility": stats.to_dict() if stats is not None else None}
    meta.update(extra_meta or {})
    return session.finish(Path(out_dir), meta)


VIDEO_EXT = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"}


def batch(input_dir: Path, exercise: str, out_base: Path, *, model: str = "full", baseline: int = 3,
          persistence: int = 2, warmup: int = 1, pose_factory: Optional[Callable] = None, log=print):
    """Analyse every video below ``input_dir``; each becomes a normal session (shown in Progress and Research)."""
    import uuid
    input_dir, out_base = Path(input_dir), Path(out_base)
    out_base.mkdir(parents=True, exist_ok=True)
    videos = sorted(p for p in input_dir.rglob("*") if p.suffix.lower() in VIDEO_EXT and p.is_file())
    done, failed = [], []
    for i, video in enumerate(videos, 1):
        rel = str(video.relative_to(input_dir))
        tmp = out_base / f".batch_{uuid.uuid4().hex[:8]}"
        try:
            analysis, paths = analyze_video(video, exercise, tmp, model=model, baseline=baseline, persistence=persistence,
                                            pose_factory=pose_factory, warmup=warmup, mode="upload",
                                            extra_meta={"batch": True, "source_path": rel})
            stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
            final = out_base / f"{stamp}_{analysis.exercise}_upload_{uuid.uuid4().hex[:10]}"
            tmp.rename(final)
            done.append({"video": rel, "folder": final.name, "exercise": analysis.exercise,
                         "counted": analysis.counted_reps, "status": analysis.status})
            log(f"[{i}/{len(videos)}] {rel}: {analysis.exercise}, {analysis.counted_reps} reps, {analysis.status}")
        except Exception as exc:   # one bad file must not stop the batch
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)
            failed.append({"video": rel, "error": str(exc)})
            log(f"[{i}/{len(videos)}] {rel}: FAILED - {exc}")
    return done, failed
