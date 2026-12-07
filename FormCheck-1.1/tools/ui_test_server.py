"""Local FormCheck server for browser tests - simulated camera and pose model.

The real Flask app, job, analysis, report and history code run unchanged. Only two
inputs are replaced:
  * the webcam: a synthetic video read at ~30 FPS and looped (camera index 9 = a
    camera that cannot be opened, to exercise error recovery);
  * the MediaPipe model: synthetic landmarks for the selected exercise.

This proves the user-interface flows and data wiring, NOT real-camera or
real-person accuracy (that needs the manual test on the target computer).

    python tools/ui_test_server.py --port 5055 --out /tmp/fc_results
"""
from __future__ import annotations

import argparse
import sys
import tempfile
import threading
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import formcheck.jobs as jobs  # noqa: E402
from formcheck.synthetic import SyntheticConfig, generate  # noqa: E402
from formcheck.webapp import create_app  # noqa: E402

_current = {"exercise": "squat"}


class FakePose:
    def __init__(self, **kw):
        self.frames, _ = generate(SyntheticConfig(exercise=_current["exercise"]))
        self.i = 0

    def process(self, frame, ts):
        lm = self.frames[min(self.i, len(self.frames) - 1)][1]
        self.i += 1
        return lm

    def close(self):
        pass


class ThrottledCapture:
    """Reads a video file like a webcam: real-time pace, loops forever."""

    def __init__(self, path, fps=30.0):
        self.path, self.dt = str(path), 1.0 / fps
        self.cap = cv2.VideoCapture(self.path)
        self.next = time.monotonic()

    def isOpened(self):
        return self.cap.isOpened()

    def read(self):
        wait = self.next - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self.next = max(self.next + self.dt, time.monotonic())
        ok, frame = self.cap.read()
        if not ok:
            self.cap.release()
            self.cap = cv2.VideoCapture(self.path)
            ok, frame = self.cap.read()
        return ok, frame

    def set(self, *a):
        return True

    def get(self, prop):
        return 30.0 if prop == cv2.CAP_PROP_FPS else self.cap.get(prop)

    def release(self):
        self.cap.release()


def make_video(path: Path, n=420):
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 30, (640, 400))
    for i in range(n):
        img = np.full((400, 640, 3), 28, np.uint8)
        cv2.putText(img, "SIMULATED CAMERA (test)", (20, 380), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (160, 160, 160), 1, cv2.LINE_AA)
        cv2.circle(img, (320 + int(80 * np.sin(i / 15)), 200), 18, (90, 120, 200), -1)
        w.write(img)
    w.release()
    return path


def install_fakes(video: Path):
    jobs.POSE_FACTORY = lambda **kw: FakePose(**kw)
    orig_init = jobs.Job.__init__

    def init(self, kind, exercise, out_base, **kw):
        _current["exercise"] = exercise
        orig_init(self, kind, exercise, out_base, **kw)

    jobs.Job.__init__ = init

    def open_cam(index):
        if index == 9:   # simulated unavailable camera
            return cv2.VideoCapture("/nonexistent/device")
        return ThrottledCapture(video)

    jobs._open_webcam = open_cam


def serve(port: int, out: Path):
    tmp = Path(tempfile.mkdtemp(prefix="fc_cam_"))
    install_fakes(make_video(tmp / "camera.mp4"))
    app = create_app(out_base=str(out))
    from werkzeug.serving import make_server
    srv = make_server("127.0.0.1", port, app, threaded=True)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=5055)
    ap.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "fc_ui_results"))
    a = ap.parse_args()
    s = serve(a.port, Path(a.out))
    print(f"serving http://127.0.0.1:{a.port} (simulated camera/model)", flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        s.shutdown()
