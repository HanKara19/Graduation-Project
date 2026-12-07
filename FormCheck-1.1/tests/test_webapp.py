"""Web-app flows (upload, live, demo) with a stand-in pose model.

The real MediaPipe model is replaced by synthetic landmarks so the tests run
without a camera or a model download; the video reading, streaming, job and
report code paths are the real ones.
"""

import io
import time

import cv2
import numpy as np
import pytest

import formcheck.jobs as jobs
from formcheck.synthetic import SyntheticConfig, generate
from formcheck.webapp import create_app


class FakePose:
    def __init__(self, exercise="squat", **kw):
        self.frames, _ = generate(SyntheticConfig(exercise=exercise))
        self.i = 0

    def process(self, frame, ts):
        lm = self.frames[min(self.i, len(self.frames) - 1)][1]
        self.i += 1
        return lm

    def close(self):
        pass


@pytest.fixture
def video_file(tmp_path):
    frames, _ = generate(SyntheticConfig(exercise="squat"))
    path = tmp_path / "set.mp4"
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 30, (320, 240))
    for _ in frames:
        w.write(np.full((240, 320, 3), 200, np.uint8))
    w.release()
    return path


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "POSE_FACTORY", lambda **kw: FakePose("squat"))
    app = create_app(out_base=str(tmp_path / "results"))
    app.config["TESTING"] = True
    return app.test_client()


def wait_done(client, job_id, timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        s = client.get(f"/api/status/{job_id}").get_json()
        if s["state"] in ("done", "error"):
            return s
        time.sleep(0.1)
    raise AssertionError("job did not finish")


def test_upload_video_is_analysed(client, video_file):
    data = {"kind": "upload", "exercise": "squat", "baseline": "3",
            "video": (io.BytesIO(video_file.read_bytes()), "my set.mp4")}
    r = client.post("/api/start", data=data, content_type="multipart/form-data")
    assert r.status_code == 200, r.get_json()
    s = wait_done(client, r.get_json()["id"])
    assert s["state"] == "done", s["error"]
    assert s["result"]["counted"] == 12
    assert s["result"]["change_rep"] is not None
    assert s["source"] == "my set.mp4"
    assert client.get(f"/report/{s['id']}", follow_redirects=True).status_code == 200
    assert client.get(f"/results/{s['id']}/reps.csv").status_code == 200


def test_upload_rejects_non_video(client):
    data = {"kind": "upload", "exercise": "squat", "video": (io.BytesIO(b"x"), "notes.txt")}
    r = client.post("/api/start", data=data, content_type="multipart/form-data")
    assert r.status_code == 400


def test_live_camera_can_be_finished_early(client, video_file, monkeypatch):
    # a video file stands in for the webcam device
    orig = jobs.Job.__init__

    def init(self, kind, exercise, out_base, **kw):
        if kind == "live":
            kw["camera"] = str(video_file)
            kw["countdown"] = 0.5
        orig(self, kind, exercise, out_base, **kw)

    monkeypatch.setattr(jobs.Job, "__init__", init)
    r = client.post("/api/start", data={"kind": "live", "exercise": "squat"})
    job_id = r.get_json()["id"]
    # only one camera job at a time
    assert client.post("/api/start", data={"kind": "live", "exercise": "squat"}).status_code == 409
    time.sleep(0.5)
    client.post(f"/api/stop/{job_id}")
    s = wait_done(client, job_id)
    assert s["state"] == "done", s["error"]
    assert s["kind"] == "live"


def test_demo_runs_without_camera(client, monkeypatch):
    monkeypatch.setattr(jobs, "DEMO_REALTIME", False)  # no real-time playback in tests
    r = client.post("/api/start", data={"kind": "demo", "exercise": "curl"})
    s = wait_done(client, r.get_json()["id"])
    assert s["state"] == "done"
    assert s["result"]["counted"] == 12


def test_missing_camera_reports_error(client, monkeypatch):
    orig = jobs.Job.__init__

    def init(self, kind, exercise, out_base, **kw):
        kw["camera"] = "/nonexistent/device"
        orig(self, kind, exercise, out_base, **kw)

    monkeypatch.setattr(jobs.Job, "__init__", init)
    r = client.post("/api/start", data={"kind": "live", "exercise": "squat", "countdown": "0"})
    s = wait_done(client, r.get_json()["id"])
    assert s["state"] == "error"
    assert "webcam" in s["error"]


def test_page_and_stream(client, monkeypatch):
    monkeypatch.setattr(jobs, "DEMO_REALTIME", False)
    page = client.get("/").data
    # v1.0: visible text comes from static/i18n/*.json; the page carries the keys.
    assert b'data-kind="live"' in page and b'data-kind="upload"' in page and b'data-kind="demo"' in page
    assert b'data-i18n="src.live"' in page and b"FormCheck" in page
    r = client.post("/api/start", data={"kind": "demo", "exercise": "squat"})
    job_id = r.get_json()["id"]
    wait_done(client, job_id)
    body = client.get(f"/stream/{job_id}").data
    assert body.startswith(b"--frame") and b"image/jpeg" in body
