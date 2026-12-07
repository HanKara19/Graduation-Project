"""System check:  python -m formcheck doctor

Checks, in order, everything the app needs and says what to do when something
is missing. Nothing is changed on the computer except, if allowed, downloading
the pose model into ``models/``.
"""

from __future__ import annotations

import importlib
import importlib.metadata as md
import platform
import sys
import tempfile
import time
from pathlib import Path
from typing import List, Tuple

# Versions the release was tested with (see requirements-lock.txt).
TESTED = {"mediapipe": "0.10.32", "opencv-python": "5.0.0.93", "numpy": "2.5.3", "matplotlib": "3.11.2",
          "flask": "3.1.3", "reportlab": "5.0.1"}
IMPORTS = {"mediapipe": "mediapipe", "opencv-python": "cv2", "numpy": "numpy", "matplotlib": "matplotlib",
           "flask": "flask", "reportlab": "reportlab"}

Result = Tuple[str, str, str]  # level, check, message


class Report:
    def __init__(self):
        self.items: List[Result] = []

    def add(self, level: str, check: str, msg: str) -> None:
        self.items.append((level, check, msg))
        print(f"[{level:<4}] {check:<28} {msg}", flush=True)

    @property
    def failed(self) -> bool:
        return any(level == "FAIL" for level, _, _ in self.items)


def _version(dist: str):
    for name in (dist, dist.replace("-python", "-python-headless"), "opencv-contrib-python") if dist == "opencv-python" else (dist,):
        try:
            return md.version(name)
        except md.PackageNotFoundError:
            continue
    return None


def run_doctor(camera: int = 0, skip_camera: bool = False, model: str = "full", download: bool = True) -> int:
    r = Report()
    print("FormCheck - system check\n")

    v = sys.version_info
    if (3, 10) <= (v.major, v.minor) <= (3, 12):
        r.add("OK", "Python", f"{platform.python_version()} ({platform.system()} {platform.machine()})")
    elif (v.major, v.minor) >= (3, 13):
        r.add("WARN", "Python", f"{platform.python_version()}: works if MediaPipe installs; 3.11 or 3.12 is the safest choice on Windows.")
    else:
        r.add("FAIL", "Python", f"{platform.python_version()} is too old. Install Python 3.11 or 3.12 from python.org.")

    ok_imports = {}
    for dist, mod in IMPORTS.items():
        try:
            importlib.import_module(mod)
            ver = _version(dist) or "?"
            ok_imports[dist] = True
            note = "" if ver == TESTED[dist] else f" (tested with {TESTED[dist]})"
            r.add("OK" if not note else "WARN", f"package {dist}", ver + note)
        except Exception as exc:  # noqa: BLE001 - report any import problem
            ok_imports[dist] = False
            r.add("FAIL", f"package {dist}", f"cannot import ({exc.__class__.__name__}). Run: python -m pip install -r requirements.txt")

    results = Path("results")
    try:
        results.mkdir(exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=results, delete=True):
            pass
        r.add("OK", "results folder", f"writable: {results.resolve()}")
    except OSError as exc:
        r.add("FAIL", "results folder", f"not writable ({exc}). Run the app from a folder you can write to.")

    model_path = None
    if ok_imports.get("mediapipe"):
        from .pose import DEFAULT_MODEL_DIR, ensure_model
        path = DEFAULT_MODEL_DIR / f"pose_landmarker_{model}.task"
        if path.exists() and path.stat().st_size > 1000:
            model_path = path
            r.add("OK", f"pose model ({model})", f"{path} ({path.stat().st_size // 1024} KB)")
        elif download:
            try:
                model_path = ensure_model(model)
                r.add("OK", f"pose model ({model})", f"downloaded to {model_path}")
            except Exception as exc:  # noqa: BLE001
                r.add("FAIL", f"pose model ({model})", f"{exc}")
        else:
            r.add("WARN", f"pose model ({model})", f"not downloaded yet ({path}); the app downloads it on first use (~9 MB, internet needed).")

    pose = None
    if model_path is not None and ok_imports.get("opencv-python"):
        try:
            import numpy as np
            from .pose import PoseEstimator
            pose = PoseEstimator(model_path=str(model_path))
            t0 = time.perf_counter()
            for i in range(5):
                pose.process(np.zeros((480, 640, 3), np.uint8), i * 33)
            ms = (time.perf_counter() - t0) / 5 * 1000
            r.add("OK", "MediaPipe runtime", f"pose model runs ({ms:.0f} ms per frame on an empty image)")
        except Exception as exc:  # noqa: BLE001
            r.add("FAIL", "MediaPipe runtime", f"{exc.__class__.__name__}: {exc}")
            pose = None

    if ok_imports.get("opencv-python"):
        import cv2
        import numpy as np
        with tempfile.TemporaryDirectory() as tmp:
            for name, fourcc, ext, level in (("MP4 (mp4v)", "mp4v", ".mp4", "FAIL"), ("WebM (VP8, replay)", "VP80", ".webm", "WARN")):
                path = str(Path(tmp) / f"t{ext}")
                w = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*fourcc), 15, (160, 120))
                for _ in range(10):
                    w.write(np.full((120, 160, 3), 128, np.uint8))
                w.release()
                cap = cv2.VideoCapture(path)
                n = 0
                while cap.read()[0]:
                    n += 1
                cap.release()
                if n >= 5:
                    r.add("OK", f"video codec {name}", "write + read works")
                else:
                    msg = ("cannot read MP4 videos; reinstall opencv-python" if level == "FAIL"
                           else "optional webcam replay recording will be unavailable; analysis still works")
                    r.add(level, f"video codec {name}", msg)

        if skip_camera:
            r.add("SKIP", "camera", "skipped (--skip-camera)")
        else:
            _check_camera(r, camera, pose)
    if pose is not None:
        pose.close()

    print()
    if r.failed:
        print("Some checks FAILED. Fix them in the order shown, then run the check again.")
        return 1
    print("All required checks passed." + (" Warnings are listed above." if any(i[0] == "WARN" for i in r.items) else ""))
    return 0


def _check_camera(r: Report, index: int, pose) -> None:
    import cv2
    cap = cv2.VideoCapture(index)
    if not cap.isOpened():
        r.add("FAIL", f"camera {index}", "cannot open. Close Zoom/Teams/other camera apps, allow camera access "
              "(Windows Settings > Privacy > Camera), or try --camera 1.")
        return
    try:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        frames, t0, last = 0, time.monotonic(), None
        while time.monotonic() - t0 < 2.0:
            ok, frame = cap.read()
            if not ok:
                break
            frames += 1
            last = frame
        if last is None:
            r.add("FAIL", f"camera {index}", "opens but returns no frames. Try another index or USB port.")
            return
        fps = frames / max(1e-6, time.monotonic() - t0)
        h, w = last.shape[:2]
        r.add("OK", f"camera {index}", f"{w}x{h}, about {fps:.0f} frames/s delivered")
        if pose is None:
            return
        from .performance import SLOW_FPS
        n, t1 = 0, time.perf_counter()
        seen = 0
        while n < 30:
            ok, frame = cap.read()
            if not ok:
                break
            if pose.process(frame, int(n * 33.3) + 10_000) is not None:
                seen += 1
            n += 1
        pfps = n / max(1e-6, time.perf_counter() - t1)
        stats = pose.visibility_stats.to_dict()
        level = "OK" if pfps >= SLOW_FPS else "WARN"
        advice = "" if level == "OK" else " - slow: use the Lite model (Advanced settings or --model lite)"
        r.add(level, "pose speed on camera", f"{pfps:.1f} frames/s analysed{advice}")
        if seen:
            vis = (f"person found in {seen}/{n} frames; visibility range {stats['min']}–{stats['max']}, "
                   f"out-of-range values: {stats['out_of_range']}")
            r.add("WARN" if stats["warning"] else "OK", "pose visibility scale", vis)
        else:
            r.add("INFO", "pose visibility scale", "no person in view - stand in front of the camera to check it")
    finally:
        cap.release()
