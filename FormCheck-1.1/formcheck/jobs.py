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
import shutil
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
from .lighting import LightingMeter

Frame = Tuple[float, "object", Optional[Dict]]  # (time s, BGR image, landmarks)

# Tests can replace this with a stand-in (the real model needs a download).
POSE_FACTORY: Optional[Callable[..., object]] = None
# The demo plays at camera speed so the stream looks live; tests switch this off.
DEMO_REALTIME = True
# A preview that is never started is closed so the camera is not held open indefinitely.
PREVIEW_LIMIT_S = 600.0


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


def _stream_host(url: str) -> str:
    """Phone camera address without credentials or path, for the saved session metadata."""
    from urllib.parse import urlsplit
    try:
        parts = urlsplit(url)
        return f"{parts.scheme}://{parts.hostname or '?'}" + (f":{parts.port}" if parts.port else "")
    except ValueError:
        return "stream"


class Job:
    def __init__(self, kind: str, exercise: str, out_base: Path, *, camera: int = 0,
                 video_path: Optional[Path] = None, countdown: float = 5.0, baseline: int = 3,
                 model: str = "full", original_name: str = "", save_replay: bool = False,
                 persistence: int = 2, resolution: Tuple[int, int] = (1280, 720), preview: bool = False,
                 warmup: int = 0, arms: str = "one"):
        self.id = uuid.uuid4().hex[:10]
        # Preview (live only): camera, pose model and setup checks run, but no countdown and no
        # analysis until release(). Cancelling a preview saves nothing.
        self.preview = bool(preview) and kind == "live"
        self._released = threading.Event()
        self._release_t: Optional[float] = None
        self.cancelled = False
        self.kind = kind  # live | upload | demo
        # Automatic exercise recognition (1.2): uploads and the demo only. Frames are held
        # back until squat or curl is recognised, then analysed as usual.
        self.auto = exercise == "auto" and kind in ("upload", "demo")
        self.recognition: Optional[Dict] = None
        self._auto_buf = []
        self._auto_last = None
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
        self._stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        self._out_base = Path(out_base)
        self.warmup = warmup
        self._session_args = {"baseline": baseline, "persistence": persistence, "warmup": warmup, "arms": arms}
        self.id2 = None
        self._setup("squat" if self.auto else exercise)
        self.replay = LocalReplay(self.out_dir, kind == "live" and save_replay)
        self.state = "starting"
        self.detail = ""
        self.progress: Optional[float] = None
        self.events: Deque[Dict] = deque(maxlen=40)
        self.countdown_left: Optional[float] = None
        self.result: Optional[Dict] = None
        self.error: Optional[str] = None
        self.error_code: Optional[str] = None
        self._jpeg: Optional[bytes] = None
        self._frame_no = 0
        self._lock = threading.Lock()
        self._event_lock = threading.Lock()
        self.perf = PerfMeter(live=kind == "live", model=model if kind != "demo" else "synthetic",
                              max_gap_s=self.spec.thresholds.max_gap_s)
        self._pose_s = 0.0
        self._world = None
        # 1.3: environment checks for the live camera (guidance only)
        self.lighting = LightingMeter()
        self._people = deque(maxlen=15)
        self.people_max: Optional[int] = None
        self.visibility = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _setup(self, exercise: str) -> None:
        """Exercise-dependent parts: spec, output folder(s), session(s), readiness."""
        a = self._session_args
        self.spec = get_exercise(exercise)
        self.out_dir = self._out_base / f"{self._stamp}_{self.spec.name}_{self.kind}_{self.id}"
        self.session = Session(self.spec, baseline_reps=a["baseline"], persistence=a["persistence"], warmup=a["warmup"])
        # Both-arms curl (1.2, experimental): a second session follows the other body side.
        self.arms = "both" if a["arms"] == "both" and self.spec.name == "curl" else "one"
        if self.arms == "both" and self.id2 is None:
            self.id2 = uuid.uuid4().hex[:10]
        if self.arms != "both":
            self.id2 = None
        self.out_dir2 = self._out_base / f"{self._stamp}_{self.spec.name}_{self.kind}_{self.id2}" if self.id2 else None
        self.session2 = (Session(self.spec, baseline_reps=a["baseline"], persistence=a["persistence"], warmup=a["warmup"])
                         if self.arms == "both" else None)
        self._pending2 = []
        self.results_by_arm: Optional[Dict] = None
        self.readiness = CameraReadiness(self.spec)

    def _recognise(self, t: float, lm) -> bool:
        """Hold frames until the exercise is recognised. True once analysis may continue."""
        from .recognize import classify
        self._auto_buf.append((t, lm))
        if len(self._auto_buf) % 10:
            return False
        dec = classify(self._auto_buf)
        name, stable = dec["exercise"], dec["exercise"] is not None and dec["exercise"] == self._auto_last
        self._auto_last = name
        if not stable:
            return False
        with self._status_lock:
            self.recognition = dec
            if name != self.spec.name:
                old = self.out_dir
                self._setup(name)
                if old.is_dir():
                    old.rename(self.out_dir)
        return True

    # ------------------------------------------------------------ control
    def start(self) -> "Job":
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()

    def release(self, countdown: Optional[float] = None, save_replay: Optional[bool] = None) -> bool:
        """End the preview: the countdown starts now. Settings may still change until then."""
        with self._status_lock:
            if not self.preview or self._released.is_set() or self.finished or self._stop.is_set():
                return False
            if countdown is not None:
                self.countdown = countdown
            if save_replay is not None:
                self.replay.requested = bool(save_replay)
            self._released.set()
            return True

    @property
    def finished(self) -> bool:
        return self.state in ("done", "error", "cancelled")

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
            "exercise": "auto" if self.auto and self.recognition is None else self.spec.name,
            "exercise_name": self.spec.display_name,
            "auto": self.auto,
            "recognition": self.recognition,
            "state": self.state,
            "preview": self.preview and not self._released.is_set(),
            "detail": self.detail,
            "countdown": self.countdown_left,
            "progress": self.progress,
            "reps": tr.counted,
            "arms": self.arms,
            "reps_by_arm": ({tr.side or "first": tr.counted, self.session2.tracker.side or "second": self.session2.tracker.counted}
                            if self.session2 is not None else None),
            "results_by_arm": self.results_by_arm,
            "phase": tr.phase,
            "angle": None if angle is None or not math.isfinite(angle) else round(angle),
            # 1.6: live angle gauge - a movement is counted once the angle goes below count_angle
            "count_angle": self.spec.thresholds.count,
            "top_angle": self.spec.thresholds.top,
            "side": tr.side,
            "tracking_ok": bool(tr.last_valid),
            "baseline_count": len(s.live.base),
            "baseline_quality_status": s.live.baseline_quality["status"],
            "baseline_n": s.baseline_reps,
            "warmup_n": s.warmup,
            "warmup_count": len(s.live.warm),
            "baseline_reps": [r.number for r in s.live.base],
            # Personal range of the main decision metric once the starting form exists (UI gauge only).
            "baseline_primary": self._baseline_primary(),
            "last_rep_primary": self._last_rep_primary(),
            "rule_checks": self._rule_checks(),
            "message": s.message,
            "level": s.level,
            "events": self._events_snapshot(),
            "setup": self.readiness.status(),
            "lighting": self.lighting.status() if self.kind == "live" else None,
            "people": max(self._people) if self._people else None,
            "performance": self.perf.status(),
            "model": self.model if self.kind != "demo" else "synthetic",
            "attempts": len(tr.reps),
            "result": self.result,
            "error": self.error,
            "error_code": self.error_code,
            "hint": self.spec.setup_hint,
            "source": self.original_name or (("phone camera" if isinstance(self.camera, str) else "webcam") if self.kind == "live" else "synthetic demo"),
        }

    def _baseline_primary(self):
        key = self.spec.primary_metric
        stat = self.session.live.baseline.get(key)
        if stat is None or not math.isfinite(stat.median) or not math.isfinite(stat.threshold):
            return None
        return {"metric": key, "median": round(stat.median, 1), "threshold": round(stat.threshold, 1)}

    def _last_rep_primary(self):
        # Deepest point of the most recent counted rep (same metric as baseline_primary).
        key = self.spec.primary_metric
        for rep in reversed(self.session.tracker.reps):
            if rep.counted:
                v = rep.metrics.get(key)
                if v is None or not math.isfinite(v):
                    return None
                return {"metric": key, "rep": rep.number, "value": round(float(v), 1)}
        return None

    def _rule_checks(self):
        """Live count of counted reps that passed every basic technique check (v1.2).

        A rep with a failed check counts as "failed"; a rep where a check could not be
        measured reliably (and none failed) counts as "unknown", never as passed.
        """
        from .analysis import metric_reliable, rule_failures_keyed
        passed = failed = unknown = 0
        tally: Dict[str, int] = {}
        for rep in self.session.tracker.reps:
            if not rep.counted:
                continue
            fails = rule_failures_keyed(self.spec, rep) if rep.quality_ok else []
            if fails:
                failed += 1
                for key, _ in fails:
                    tally[key] = tally.get(key, 0) + 1
            elif rep.quality_ok and all(metric_reliable(rep, r.metric) for r in self.spec.rules):
                passed += 1
            else:
                unknown += 1
        top = max(tally.items(), key=lambda kv: kv[1]) if tally else None
        return {"passed": passed, "failed": failed, "unknown": unknown,
                "top_rule": top[0] if top else None, "top_count": top[1] if top else 0}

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
                ok, frame = cap.read()
                if not ok:
                    if idx == 0 and not self._stop.is_set():
                        raise RuntimeError("Could not read frames from the webcam." if self.kind == "live" else "Could not read frames from this video file.")
                    break
                self.actual_resolution = [int(frame.shape[1]), int(frame.shape[0])]
                t = (time.monotonic() - t0) if self.kind == "live" else self.video_clock.update(cap.get(cv2.CAP_PROP_POS_MSEC))
                idx += 1
                if total > 0:
                    self.progress = min(1.0, idx / total)
                p0 = time.perf_counter()
                lm = pose.process(frame, int(t * 1000))
                self._world = getattr(pose, "last_world", None)
                people = getattr(pose, "people", None)
                if people is not None:
                    self._people.append(int(people))
                    self.people_max = max(self.people_max or 0, int(people))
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
                    if self.kind == "live":
                        self.lighting.update(img, lm)
                    draw = img.copy()
                    if self.kind == "live" and ready_at is None:
                        ready = self.readiness.update(t, lm)
                        if self.preview and not self._released.is_set():
                            self.state, self.countdown_left = "preview", None
                            draw_skeleton(draw, lm, self.readiness.side)
                            self._publish(draw)
                            self.perf.frame(time.monotonic(), self._pose_s + time.perf_counter() - it0, None)
                            if t > PREVIEW_LIMIT_S:
                                self.detail = "preview_timeout"
                                self._stop.set()
                            continue
                        if self.preview and self._release_t is None:
                            self._release_t = t
                        left = self.countdown - (t - (self._release_t or 0.0))
                        if not ready or left > 0:
                            self.state = "countdown"
                            self.countdown_left = max(0.0, left)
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
                    if self.auto and self.recognition is None:
                        held = self._recognise(t, lm)
                        if not held:
                            draw_skeleton(draw, lm, None)
                            self._publish(draw)
                            self.perf.frame(time.monotonic(), self._pose_s + time.perf_counter() - it0, t)
                            continue
                        buffered, self._auto_buf = self._auto_buf[:-1], []
                        with self._status_lock:
                            for bt, blm in buffered:
                                for rep, ev in self.session.feed(bt - ready_at, blm):
                                    with self._event_lock:
                                        self.events.appendleft({"t": round(bt - ready_at, 1), **ev.to_dict()})
                                self._feed_second(bt - ready_at, blm)
                    self.replay.add(t - ready_at, img)
                    with self._status_lock:
                        for rep, ev in self.session.feed(t - ready_at, lm, self._world):
                            with self._event_lock:
                                self.events.appendleft({"t": round(t - ready_at, 1), **ev.to_dict()})
                        self._feed_second(t - ready_at, lm, self._world)
                    self.session.render(draw, lm, panel=False)
                    self._publish(draw)
                    self.perf.frame(time.monotonic(), self._pose_s + time.perf_counter() - it0, t)
            if self.auto and self.recognition is None:
                raise RuntimeError("Could not recognise the exercise (squat or curl) in this recording.")
            if self.preview and not self._released.is_set():
                # Stopped (or timed out) during the preview: no set was recorded, keep no files.
                self.cancelled = True
                self.replay.finish()
                shutil.rmtree(self.out_dir, ignore_errors=True)
                return
            self.state = "finishing"
            replay_info = self.replay.finish()
            meta = {"source": self.status()["source"], "exercise": self.spec.display_name,
                    "mode": self.kind, "created": dt.datetime.now().isoformat(timespec="seconds"),
                    "version": __version__, "model": self.model if self.kind != "demo" else "synthetic",
                    "replay": replay_info, "group": self.group,
                    "camera_index": self.camera if self.kind == "live" and isinstance(self.camera, int) else None,
                    "camera_stream": _stream_host(self.camera) if self.kind == "live" and isinstance(self.camera, str) else None,
                    "requested_resolution": self.resolution if self.kind == "live" else None, "actual_resolution": self.actual_resolution,
                    "video_timestamp_fallback_frames": self.video_clock.fallback_frames if self.video_clock else None,
                    "performance": self.perf.summary(), "visibility": self.visibility,
                    "recognition": self.recognition,
                    "lighting": self.lighting.summary() if self.kind == "live" else None,
                    "people_max": self.people_max}
            side2 = self._second_side()
            if side2 is not None:
                meta["arms"] = "both"
                meta["arm"] = self.session.tracker.side
                meta["pair"] = self.out_dir2.name
            n_before = len(self.session.events)
            analysis, paths = self.session.finish(self.out_dir, meta)
            for rep, ev in self.session.events[n_before:]:
                with self._event_lock:
                    self.events.appendleft({"t": None, **ev.to_dict()})
            result = self._build_result(self.session, analysis, paths, replay_info, meta)
            result.update(job_ref=self.id, arm=meta.get("arm"), recognition=self.recognition, session=self.out_dir.name)
            if side2 is not None:
                # Second arm (both-arms curl, 1.2): the same frames, the other body side, its own session folder.
                self.out_dir2.mkdir(parents=True, exist_ok=True)
                for tt, ll, ww in self._pending2:
                    self.session2.feed(tt, ll, ww)
                self._pending2 = []
                meta2 = dict(meta, arm=side2, pair=self.out_dir.name)
                if replay_info["available"] and self.replay.path.is_file():
                    shutil.copyfile(self.replay.path, self.out_dir2 / self.replay.path.name)
                analysis2, paths2 = self.session2.finish(self.out_dir2, meta2)
                result2 = self._build_result(self.session2, analysis2, paths2, replay_info, meta2)
                result2.update(job_ref=self.id2, arm=side2, recognition=self.recognition, session=self.out_dir2.name)
                self.results_by_arm = {meta["arm"]: result, side2: result2}
            self.result = result
        except Exception as exc:  # shown to the user in the page
            text = str(exc)
            self.error = text
            self.error_code = ("recognize" if "recognise" in text else "camera" if "webcam" in text else "video" if "video file" in text
                               else "model" if "pose model" in text or ".task" in text else "other")
            traceback.print_exc()
        finally:
            if self.error is not None:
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
                self.state = "error" if self.error is not None else "cancelled" if self.cancelled else "done"

    def _build_result(self, session, analysis, paths, replay_info, meta) -> Dict:
        details = build_details(self.spec, session.tracker.reps, analysis)
        if replay_info["available"]:
            import json
            for row in details["attempts"]:
                row["replay_interval"] = self.replay.interval(row["t_start"], row["t_end"])
            paths["details"].write_text(json.dumps(details, allow_nan=False), encoding="utf-8")
        tr = session.tracker
        return {
            "replay": replay_info,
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
            "warmup_reps": analysis.warmup_reps,
            "baseline_quality": analysis.baseline_quality,
            "baseline_rule_keys": analysis.baseline_rule_keys,
            "rule_summary": analysis.rule_summary,
            "rule_unknown": analysis.rule_unknown,
            "confirmation_rep": analysis.confirmation_rep,
            "uncertain_reps": [v.number for v in analysis.verdicts if v.role == "uncertain"],
            "performance": meta["performance"],
            "valid_frame_ratio": (round(tr.frames_valid / tr.frames_total, 3) if tr.frames_total else None),
            "files": {k: p.name for k, p in paths.items()},
        }

    # ---------------------------------------------------------- both arms
    def _second_side(self) -> Optional[str]:
        """Side of the second arm, once the first arm's side is known (both-arms curl only)."""
        if self.session2 is None:
            return None
        s1 = self.session.tracker.side
        if s1 is None:
            return None
        if self.session2.tracker.side is None:
            self.session2.tracker.side = "left" if s1 == "right" else "right"
        return self.session2.tracker.side

    def _feed_second(self, t: float, lm, world=None) -> None:
        if self.session2 is None:
            return
        if self._second_side() is None:
            self._pending2.append((t, lm, world))
            if len(self._pending2) > 3000:   # ~100 s at 30 FPS while nobody is visible
                self._pending2.pop(0)
            return
        if self._pending2:
            for tt, ll, ww in self._pending2:
                self.session2.feed(tt, ll, ww)
            self._pending2 = []
        self.session2.feed(t, lm, world)

    def dir_for(self, job_ref: str) -> Path:
        return self.out_dir2 if self.id2 is not None and job_ref == self.id2 else self.out_dir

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
            job = self._jobs.get(job_id)
            if job is None:   # the second arm of a both-arms curl has its own folder id
                job = next((j for j in self._jobs.values() if j.id2 is not None and j.id2 == job_id), None)
            return job

    def remove(self, job_id: str):
        with self._lock:
            self._jobs.pop(job_id, None)

    def active_camera_job(self) -> Optional[Job]:
        with self._lock:
            for j in self._jobs.values():
                if j.kind == "live" and not j.finished:
                    return j
        return None
