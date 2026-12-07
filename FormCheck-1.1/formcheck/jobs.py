"""Background analysis jobs used by the web app.

A job reads frames from one source - a webcam, an uploaded video file or the
synthetic demo - runs pose estimation and the analysis session on each frame,
keeps the latest annotated frame as JPEG for streaming, and writes the report
when the set ends.
"""

from __future__ import annotations

import datetime as dt
import math
import sys
from contextlib import closing
import threading
import time
import traceback
import uuid
from collections import deque
from pathlib import Path
from typing import Callable, Deque, Dict, Iterator, Optional, Tuple

import cv2

from .draw import blank_canvas, draw_skeleton
from .exercises import get_exercise
from .session import Session
from .calibration import CameraReadiness
from .details import build_details
from .recording import LocalReplay
from . import __version__
from .timing import VideoClock, valid_fps
from .performance import PerfMeter

Frame = Tuple[float, "object", Optional[Dict]]  # (time s, BGR image, landmarks)

# Tests can replace this with a stand-in (the real model needs a download).
POSE_FACTORY: Optional[Callable[..., object]] = None
# The demo plays at camera speed so the stream looks live; tests switch this off.
DEMO_REALTIME = True


def _make_pose(model: str):
    if POSE_FACTORY is not None:
        return POSE_FACTORY(model=model)
    from .pose import PoseEstimator
    return PoseEstimator(model=model)


def _open_webcam(index):
    """Try Windows camera backends independently, releasing failed handles."""
    backends = [("AUTO", None)]
    if sys.platform == "win32" and isinstance(index, int):
        backends += [("DirectShow", getattr(cv2, "CAP_DSHOW", None)),
                     ("Media Foundation", getattr(cv2, "CAP_MSMF", None))]
        backends = [item for item in backends if item[0] == "AUTO" or item[1] is not None]
    attempts = backends + backends if sys.platform == "win32" and isinstance(index, int) else backends
    failures = []
    for i, (name, backend) in enumerate(attempts):
        cap = None
        keep = False
        print(f"[camera] Opening index {index} via {name} (attempt {i + 1})", flush=True)
        try:
            cap = cv2.VideoCapture(index) if backend is None else cv2.VideoCapture(index, backend)
            if cap.isOpened():
                keep = True
                print(f"[camera] Opened index {index} via {name}", flush=True)
                return cap
            failures.append(f"{name}: not opened")
        except (cv2.error, OSError) as exc:
            failures.append(f"{name}: {exc}")
        finally:
            if cap is not None and not keep:
                cap.release()
        if i + 1 < len(attempts):
            time.sleep(0.4)
    raise RuntimeError(f"Could not open the webcam (index {index}). " + "; ".join(failures))


class Job:
    def __init__(self, kind: str, exercise: str, out_base: Path, *, camera: int = 0,
                 video_path: Optional[Path] = None, countdown: float = 5.0, baseline: int = 3,
                 model: str = "full", original_name: str = "", save_replay: bool = False,
                 persistence: int = 2, resolution: Tuple[int, int] = (1280, 720)):
        self.id = uuid.uuid4().hex[:10]
        self.kind = kind  # live | upload | demo
        self.spec = get_exercise(exercise)
        self.camera = camera
        self.video_path = video_path
        self.original_name = original_name
        self.countdown = countdown if kind == "live" else 0.0
        self.model = model
        self.resolution = resolution
        self.actual_resolution = None
        self.video_clock = None
        self._status_lock = threading.RLock()
        self.group = {}
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        self.out_dir = Path(out_base) / f"{stamp}_{self.spec.name}_{kind}_{self.id}"
        self.session = Session(self.spec, baseline_reps=baseline, persistence=persistence)
        self.replay = LocalReplay(self.out_dir, kind == "live" and save_replay)
        self.state = "starting"
        self.detail = ""
        self.progress: Optional[float] = None
        self.events: Deque[Dict] = deque(maxlen=40)
        self.countdown_left: Optional[float] = None
        self.result: Optional[Dict] = None
        self.error: Optional[str] = None
        self.error_code: Optional[str] = None
        self.interrupted = False
        self._compared_count = 0
        self._jpeg: Optional[bytes] = None
        self._frame_no = 0
        self._lock = threading.Lock()
        self._event_lock = threading.Lock()
        self.readiness = CameraReadiness(self.spec)
        self.perf = PerfMeter(live=kind == "live", model=model if kind != "demo" else "synthetic",
                              max_gap_s=self.spec.thresholds.max_gap_s)
        self._pose_s = 0.0
        self.visibility = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    # ------------------------------------------------------------ control
    def start(self) -> "Job":
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()

    @property
    def finished(self) -> bool:
        return self.state in ("done", "error")

    def latest_jpeg(self) -> Tuple[int, Optional[bytes]]:
        with self._lock:
            return self._frame_no, self._jpeg

    def status(self) -> Dict:
        with self._status_lock:
            return self._status_snapshot()

    def _status_snapshot(self) -> Dict:
        s = self.session
        tr = s.tracker
        angle = tr.last_features.get(self.spec.primary_angle)
        return {
            "id": self.id,
            "group": self.group,
            "persistence": s.persistence,
            "actual_resolution": self.actual_resolution,
            "kind": self.kind,
            "exercise": self.spec.name,
            "exercise_name": self.spec.display_name,
            "state": self.state,
            "detail": self.detail,
            "countdown": self.countdown_left,
            "progress": self.progress,
            "reps": tr.counted,
            "phase": tr.phase,
            "angle": None if angle is None or not math.isfinite(angle) else round(angle),
            "side": tr.side,
            "tracking_ok": bool(tr.last_valid),
            "baseline_count": len(s.live.base),
            "compared_count": self._compared_count,
            "interrupted": self.interrupted,
            "baseline_quality_status": s.live.baseline_quality["status"],
            "baseline_n": s.baseline_reps,
            "baseline_reps": [r.number for r in s.live.base],
            # Personal range of the main decision metric once the starting form exists (UI gauge only).
            "baseline_primary": self._baseline_primary(),
            "message": s.message,
            "level": s.level,
            "events": self._events_snapshot(),
            "setup": self.readiness.status(),
            "performance": self.perf.status(),
            "model": self.model if self.kind != "demo" else "synthetic",
            "attempts": len(tr.reps),
            "result": self.result,
            "error": self.error,
            "error_code": self.error_code,
            "hint": self.spec.setup_hint,
            "source": self.original_name or ("webcam" if self.kind == "live" else "synthetic demo"),
        }

    def _baseline_primary(self):
        key = "peak_flexion" if self.spec.name == "curl" else "depth_knee_min"
        stat = self.session.live.baseline.get(key)
        if stat is None or not math.isfinite(stat.median) or not math.isfinite(stat.threshold):
            return None
        return {"metric": key, "median": round(stat.median, 1), "threshold": round(stat.threshold, 1)}

    def _events_snapshot(self):
        with self._event_lock:
            return list(self.events)

    # ------------------------------------------------------------- frames
    def _frames(self) -> Iterator[Frame]:
        if self.kind == "demo":
            from .synthetic import SyntheticConfig, generate
            frames, _ = generate(SyntheticConfig(exercise=self.spec.name))
            t0 = time.monotonic()
            for t, lm in frames:
                # play at real speed so the stream looks like a camera
                wait = t - (time.monotonic() - t0)
                if DEMO_REALTIME and wait > 0:
                    time.sleep(wait)
                img = blank_canvas()
                cv2.putText(img, "SYNTHETIC TEST DATA", (14, img.shape[0] - 58), cv2.FONT_HERSHEY_SIMPLEX,
                            0.45, (150, 150, 150), 1, cv2.LINE_AA)
                yield t, img, lm
                if self._stop.is_set():
                    return
            return

        src = self.camera if self.kind == "live" else str(self.video_path)
        cap = _open_webcam(src) if self.kind == "live" else cv2.VideoCapture(src)
        if not cap.isOpened():
            cap.release()
            raise RuntimeError("Could not open the webcam." if self.kind == "live"
                               else "Could not read this video file.")
        if self.kind == "live":
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.resolution[0])
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.resolution[1])
        fps = valid_fps(cap.get(cv2.CAP_PROP_FPS))
        self.video_clock = VideoClock(fps) if self.kind == "upload" else None
        raw_total = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        total = int(raw_total) if math.isfinite(raw_total) and raw_total > 0 else 0
        self.state = "loading"
        pose = None
        try:
            pose = _make_pose(self.model)
            self.state = "countdown" if self.countdown > 0 else "running"
            t0 = time.monotonic()
            idx = 0
            while not self._stop.is_set():
                try:
                    ok, frame = cap.read()
                except (cv2.error, OSError):
                    if self.kind != "live" or idx == 0:
                        raise
                    ok, frame = False, None
                if not ok or frame is None:
                    if idx == 0 and not self._stop.is_set():
                        raise RuntimeError("Could not read frames from the webcam." if self.kind == "live" else "Could not read frames from this video file.")
                    if self.kind == "live" and not self._stop.is_set():
                        self.interrupted = True
                    break
                self.actual_resolution = [int(frame.shape[1]), int(frame.shape[0])]
                t = (time.monotonic() - t0) if self.kind == "live" else self.video_clock.update(cap.get(cv2.CAP_PROP_POS_MSEC))
                idx += 1
                if total > 0:
                    self.progress = min(1.0, idx / total)
                p0 = time.perf_counter()
                lm = pose.process(frame, int(t * 1000))
                self._pose_s = time.perf_counter() - p0
                yield t, frame, lm
        finally:
            cap.release()
            stats = getattr(pose, "visibility_stats", None)
            self.visibility = stats.to_dict() if stats is not None else None
            close = getattr(pose, "close", None)
            if close:
                close()

    # ---------------------------------------------------------------- run
    def _run(self) -> None:
        try:
            self.out_dir.mkdir(parents=True, exist_ok=True)
            self.state = "countdown" if self.countdown > 0 else "running"
            ready_at = None
            with closing(self._frames()) as frames:
                for t, img, lm in frames:
                    it0 = time.perf_counter()
                    draw = img.copy()
                    if self.kind == "live" and ready_at is None:
                        ready = self.readiness.update(t, lm)
                        if not ready or t < self.countdown:
                            self.state = "countdown"
                            self.countdown_left = max(0.0, self.countdown - t)
                            draw_skeleton(draw, lm, self.readiness.side)
                            # Readiness is shown (localised) by the web page's setup checks.
                            self._publish(draw)
                            self.perf.frame(time.monotonic(), self._pose_s + time.perf_counter() - it0, None)
                            continue
                        ready_at = t
                        self.session.tracker.side = self.readiness.side
                    if ready_at is None:
                        ready_at = 0.0
                    if self.state != "running":
                        self.state, self.countdown_left = "running", None
                    self.replay.add(t - ready_at, img)
                    with self._status_lock:
                        for rep, ev in self.session.feed(t - ready_at, lm):
                            if ev.kind in ("consistent", "deviation", "change"):
                                self._compared_count += 1
                            with self._event_lock:
                                self.events.appendleft({"t": round(t - ready_at, 1), **ev.to_dict()})
                    self.session.render(draw, lm, panel=False)
                    self._publish(draw)
                    self.perf.frame(time.monotonic(), self._pose_s + time.perf_counter() - it0, t)
            self.state = "finishing"
            replay_info = self.replay.finish()
            meta = {"source": self.status()["source"], "exercise": self.spec.display_name,
                    "mode": self.kind, "created": dt.datetime.now().isoformat(timespec="seconds"),
                    "version": __version__, "model": self.model if self.kind != "demo" else "synthetic",
                    "replay": replay_info, "group": self.group, "camera_index": self.camera if self.kind == "live" else None,
                    "requested_resolution": self.resolution if self.kind == "live" else None, "actual_resolution": self.actual_resolution,
                    "video_timestamp_fallback_frames": self.video_clock.fallback_frames if self.video_clock else None,
                    "performance": self.perf.summary(), "visibility": self.visibility,
                    "interrupted": self.interrupted,
                    "interruption_reason": "camera_disconnected" if self.interrupted else None}
            n_before = len(self.session.events)
            analysis, paths = self.session.finish(self.out_dir, meta)
            for rep, ev in self.session.events[n_before:]:
                if ev.kind in ("consistent", "deviation", "change"):
                    self._compared_count += 1
                with self._event_lock:
                    self.events.appendleft({"t": None, **ev.to_dict()})
            details = build_details(self.spec, self.session.tracker.reps, analysis)
            if replay_info["available"]:
                import json
                for row in details["attempts"]:
                    row["replay_interval"] = self.replay.interval(row["t_start"], row["t_end"])
                paths["details"].write_text(json.dumps(details, allow_nan=False), encoding="utf-8")
            self.result = {
                "replay": replay_info,
                "interrupted": self.interrupted,
                "status": analysis.status,
                "message": analysis.message,
                "counted": analysis.counted_reps,
                "left_out": analysis.left_out,
                "change_rep": analysis.change_rep,
                "change_attempt": analysis.change_attempt,
                "confirmation_attempt": analysis.confirmation_attempt,
                "possible_change_attempt": analysis.possible_change_attempt,
                "details": details,
                "change_details": analysis.change_details,
                "possible_change_rep": analysis.possible_change_rep,
                "baseline_reps": analysis.baseline_reps,
                "baseline_quality": analysis.baseline_quality,
                "baseline_rule_keys": analysis.baseline_rule_keys,
                "rule_summary": analysis.rule_summary,
                "rule_unknown": analysis.rule_unknown,
                "confirmation_rep": analysis.confirmation_rep,
                "uncertain_reps": [v.number for v in analysis.verdicts if v.role == "uncertain"],
                "performance": meta["performance"],
                "valid_frame_ratio": (round(self.session.tracker.frames_valid / self.session.tracker.frames_total, 3)
                                      if self.session.tracker.frames_total else None),
                "files": {k: p.name for k, p in paths.items()},
            }
            if self.interrupted:
                self.error = "Camera stopped responding; partial results are saved in Progress."
                self.error_code = "camera_disconnected"
        except Exception as exc:  # shown to the user in the page
            text = str(exc)
            self.error = text
            self.error_code = ("camera" if "webcam" in text else "video" if "video file" in text
                               else "model" if "pose model" in text or ".task" in text else "other")
            traceback.print_exc()
        finally:
            if self.error is not None and self.result is None:
                try:
                    self.replay.finish()
                    self.replay.path.unlink(missing_ok=True)
                except OSError:
                    traceback.print_exc()
            if self.kind == "upload" and self.video_path:
                try:
                    self.video_path.unlink(missing_ok=True)
                except OSError:
                    traceback.print_exc()
            with self._status_lock:
                self.state = "error" if self.error is not None else "done"

    def _publish(self, img) -> None:
        h, w = img.shape[:2]
        if w > 960:
            img = cv2.resize(img, (960, max(1, round(h * 960 / w))), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if ok:
            with self._lock:
                self._jpeg = buf.tobytes()
                self._frame_no += 1


class JobRegistry:
    def __init__(self):
        self._jobs: Dict[str, Job] = {}
        self._lock = threading.Lock()

    def add(self, job: Job) -> Job:
        with self._lock:
            self._jobs[job.id] = job
        return job

    def reserve(self, job: Job) -> bool:
        with self._lock:
            if job.kind == "live" and any(j.kind == "live" and not j.finished for j in self._jobs.values()):
                return False
            self._jobs[job.id] = job
            return True

    def get(self, job_id: str) -> Optional[Job]:
        with self._lock:
            return self._jobs.get(job_id)

    def remove(self, job_id: str):
        with self._lock:
            self._jobs.pop(job_id, None)

    def active_camera_job(self) -> Optional[Job]:
        with self._lock:
            for j in self._jobs.values():
                if j.kind == "live" and not j.finished:
                    return j
        return None
