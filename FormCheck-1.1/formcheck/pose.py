"""MediaPipe Pose Landmarker wrapper.

Turns a BGR video frame into ``{"left_knee": (x_px, y_px, visibility), ...}``
using pixel coordinates (so angles are not distorted by the frame's aspect
ratio). The model file is downloaded once into ``models/``.
"""

from __future__ import annotations

import math
import os
import sys
import threading
import tempfile
import shutil
import urllib.request
from pathlib import Path
from typing import Dict, Optional, Tuple

MODEL_URLS = {
    "lite": "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task",
    "full": "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/latest/pose_landmarker_full.task",
    "heavy": "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_heavy/float16/latest/pose_landmarker_heavy.task",
}

# BlazePose 33-landmark indices used by this project.
LANDMARK_INDEX = {
    "nose": 0,
    "left_shoulder": 11, "right_shoulder": 12,
    "left_elbow": 13, "right_elbow": 14,
    "left_wrist": 15, "right_wrist": 16,
    "left_hip": 23, "right_hip": 24,
    "left_knee": 25, "right_knee": 26,
    "left_ankle": 27, "right_ankle": 28,
}

# --------------------------------------------------------------------------
# Visibility scale
# --------------------------------------------------------------------------
# MediaPipe's NormalizedLandmark docs say visibility is "either a sigmoid or
# an argument of sigmoid, depending on the model". For the Tasks API
# PoseLandmarker the graph decides it: pose_landmarks_detector_graph.cc
# configures TensorsToLandmarksCalculator with visibility_activation = SIGMOID
# for the image landmarks (result.pose_landmarks, used here) and without
# activation for the world landmarks (not used). So the values used here are
# probabilities. The scale is therefore fixed per model, not guessed per frame.
# Values that still fall outside [0, 1] are treated as invalid (not visible)
# and counted, so a wrong assumption shows up in the session diagnostics
# instead of silently turning low values into "visible".
VISIBILITY_SCALE = "probability"
VISIBILITY_EPS = 1e-3            # float rounding margin around [0, 1]
VISIBILITY_ANOMALY_WARN = 0.05   # warn if more than 5% of values are out of range


class VisibilityStats:
    """Counts what the pose model actually returned (for diagnostics)."""

    def __init__(self):
        self.values = 0
        self.nonfinite = 0
        self.out_of_range = 0
        self.min = None
        self.max = None

    def to_dict(self) -> dict:
        share = (self.out_of_range / self.values) if self.values else None
        return {"scale": VISIBILITY_SCALE, "values": self.values, "nonfinite": self.nonfinite,
                "out_of_range": self.out_of_range,
                "min": None if self.min is None else round(self.min, 4),
                "max": None if self.max is None else round(self.max, 4),
                "warning": bool(share is not None and share > VISIBILITY_ANOMALY_WARN)}


def normalize_visibility(values, stats: Optional[VisibilityStats] = None) -> list:
    """Return one frame's visibility values as probabilities in [0, 1].

    * finite value in [0, 1]           -> kept
    * within VISIBILITY_EPS of [0, 1]  -> clamped (float rounding)
    * other finite value               -> 0 (invalid, counted as out of range)
    * None / NaN / inf / not a number  -> 0 (counted as non-finite)

    Low probabilities such as 0.01 stay low; nothing is converted with a
    logistic function, because the model already outputs probabilities.
    """
    out = []
    for v in values:
        try:
            f = float(v)
        except (TypeError, ValueError):
            f = math.nan
        if stats is not None:
            stats.values += 1
        if not math.isfinite(f):
            if stats is not None:
                stats.nonfinite += 1
            out.append(0.0)
            continue
        if stats is not None:
            stats.min = f if stats.min is None else min(stats.min, f)
            stats.max = f if stats.max is None else max(stats.max, f)
        if 0.0 <= f <= 1.0:
            out.append(f)
        elif -VISIBILITY_EPS <= f < 0.0:
            out.append(0.0)
        elif 1.0 < f <= 1.0 + VISIBILITY_EPS:
            out.append(1.0)
        else:
            if stats is not None:
                stats.out_of_range += 1
            out.append(0.0)
    return out


DEFAULT_MODEL_DIR = Path(__file__).resolve().parent.parent / "models"


_MODEL_LOCK = threading.Lock()

def ensure_model(variant: str = "full", model_dir: Path = DEFAULT_MODEL_DIR) -> Path:
    with _MODEL_LOCK:
        return _ensure_model(variant, model_dir)

def _ensure_model(variant: str = "full", model_dir: Path = DEFAULT_MODEL_DIR) -> Path:
    if variant not in MODEL_URLS:
        raise ValueError(f"model must be one of {list(MODEL_URLS)}")
    model_dir.mkdir(parents=True, exist_ok=True)
    path = model_dir / f"pose_landmarker_{variant}.task"
    if path.exists() and path.stat().st_size > 1000:
        return path
    url = MODEL_URLS[variant]
    print(f"Downloading pose model ({variant}) ...\n  {url}")
    try:
        with tempfile.NamedTemporaryFile(dir=model_dir, suffix=".part", delete=False) as dest:
            tmp = Path(dest.name)
            try:
                with urllib.request.urlopen(url, timeout=30) as response:
                    shutil.copyfileobj(response, dest)
            except Exception:
                dest.close()
                tmp.unlink(missing_ok=True)
                raise
        try:
            if tmp.stat().st_size <= 1000:
                raise ValueError("Downloaded model is too small")
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
    except Exception as exc:  # pragma: no cover - network dependent
        raise RuntimeError(
            f"Could not download the pose model ({exc}). Check the internet connection, or download it "
            f"manually from {url} and save it as {path}"
        ) from exc
    return path


class PoseEstimator:
    """Synchronous single-person pose estimation in VIDEO mode."""

    def __init__(self, model: str = "full", model_path: Optional[str] = None,
                 min_detection: float = 0.5, min_tracking: float = 0.5, num_poses: int = 2):
        import mediapipe as mp
        from mediapipe.tasks import python as mp_tasks
        from mediapipe.tasks.python import vision

        self._mp = mp
        path = Path(model_path) if model_path else ensure_model(model)
        options = vision.PoseLandmarkerOptions(
            base_options=mp_tasks.BaseOptions(model_asset_buffer=path.read_bytes()),
            running_mode=vision.RunningMode.VIDEO,
            # 1.3: up to two people, so a second person in the picture can be reported. The analysed
            # person is the one that continues the previous frame's position (see _choose).
            num_poses=num_poses,
            min_pose_detection_confidence=min_detection,
            min_pose_presence_confidence=min_detection,
            min_tracking_confidence=min_tracking,
        )
        self._landmarker = vision.PoseLandmarker.create_from_options(options)
        self._last_ts = -1
        self.model = model if not model_path else str(model_path)
        self.visibility_stats = VisibilityStats()
        self.last_world = None
        self.people = 0
        self._center = None

    def process(self, frame_bgr, timestamp_ms: int) -> Optional[Dict[str, Tuple[float, float, float]]]:
        import cv2

        h, w = frame_bgr.shape[:2]
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        ts = int(timestamp_ms)
        if ts <= self._last_ts:  # MediaPipe requires strictly increasing timestamps
            ts = self._last_ts + 1
        self._last_ts = ts
        result = self._landmarker.detect_for_video(image, ts)
        poses = result.pose_landmarks or []
        self.people = len(poses)
        k = self._choose(poses)
        # 3-D world landmarks (metres, hip-centred) for the experimental 2-D vs 3-D comparison (1.2).
        # Kept apart from the image landmarks, which the analysis uses unchanged.
        self.last_world = None
        worlds = getattr(result, "pose_world_landmarks", None)
        if worlds and k is not None and k < len(worlds):
            w0 = worlds[k]
            self.last_world = {name: (float(w0[idx].x), float(w0[idx].y), float(w0[idx].z))
                               for name, idx in LANDMARK_INDEX.items()}
        if k is None:
            return None
        lms = poses[k]
        out: Dict[str, Tuple[float, float, float]] = {}
        probs = normalize_visibility([getattr(lms[idx], "visibility", None) for idx in LANDMARK_INDEX.values()],
                                     self.visibility_stats)
        for (name, idx), vis in zip(LANDMARK_INDEX.items(), probs):
            lm = lms[idx]
            # Points outside the frame are not trustworthy.
            if not (-0.05 <= lm.x <= 1.05 and -0.05 <= lm.y <= 1.05):
                vis = min(vis, 0.2)
            out[name] = (float(lm.x) * w, float(lm.y) * h, vis)
        return out

    def _choose(self, poses) -> Optional[int]:
        """Index of the person to analyse: the one nearest the previous hip centre,
        or (first frame / after a loss) the largest person in the picture."""
        if not poses:
            self._center = None
            return None

        def center(lms):
            return ((lms[23].x + lms[24].x) / 2, (lms[23].y + lms[24].y) / 2)

        def size(lms):
            xs, ys = [p.x for p in lms], [p.y for p in lms]
            return (max(xs) - min(xs)) * (max(ys) - min(ys))

        if len(poses) == 1:
            k = 0
        elif self._center is not None:
            k = min(range(len(poses)), key=lambda i: math.dist(center(poses[i]), self._center))
        else:
            k = max(range(len(poses)), key=lambda i: size(poses[i]))
        self._center = center(poses[k])
        return k

    def close(self) -> None:
        self._landmarker.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
