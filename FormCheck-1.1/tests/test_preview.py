"""Live preview before "I'm ready": camera + setup checks run, nothing is analysed or saved
until release; cancelling a preview leaves no session behind."""
import time

import cv2
import numpy as np
import pytest

import formcheck.jobs as jobs
from formcheck.synthetic import SyntheticConfig, generate
from formcheck.webapp import create_app


class FakePose:
    def __init__(self, **kw):
        self.frames, _ = generate(SyntheticConfig(exercise="squat"))
        self.i = 0

    def process(self, frame, ts):
        lm = self.frames[min(self.i, len(self.frames) - 1)][1]
        self.i += 1
        return lm

    def close(self):
        pass


class SlowCapture:
    """A video file read at camera pace, looping (the job only ends when stopped)."""

    def __init__(self, path):
        self.path = str(path)
        self.cap = cv2.VideoCapture(self.path)

    def isOpened(self):
        return self.cap.isOpened()

    def read(self):
        time.sleep(1 / 60)
        ok, f = self.cap.read()
        if not ok:
            self.cap.release(); self.cap = cv2.VideoCapture(self.path); ok, f = self.cap.read()
        return ok, f

    def set(self, *a):
        return True

    def get(self, prop):
        return 30.0 if prop == cv2.CAP_PROP_FPS else self.cap.get(prop)

    def release(self):
        self.cap.release()


@pytest.fixture
def client(tmp_path, monkeypatch):
    video = tmp_path / "cam.mp4"
    w = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), 30, (320, 240))
    for _ in range(60):
        w.write(np.full((240, 320, 3), 90, np.uint8))
    w.release()
    monkeypatch.setattr(jobs, "POSE_FACTORY", lambda **kw: FakePose())
    monkeypatch.setattr(jobs, "_open_webcam", lambda index: SlowCapture(video))
    app = create_app(out_base=str(tmp_path / "results"))
    app.config["TESTING"] = True
    c = app.test_client()
    c.results = tmp_path / "results"
    return c


def wait_for(client, job_id, cond, timeout=30):
    t0 = time.time()
    while time.time() - t0 < timeout:
        s = client.get(f"/api/status/{job_id}").get_json()
        if cond(s):
            return s
        time.sleep(0.05)
    raise AssertionError(f"condition not reached; last state {s['state']}")


def test_preview_holds_until_release_then_counts(client):
    r = client.post("/api/start", data={"kind": "live", "exercise": "squat", "preview": "1", "countdown": "10"})
    job_id = r.get_json()["id"]
    s = wait_for(client, job_id, lambda s: s["state"] == "preview" and s["actual_resolution"])
    assert s["preview"] is True and s["countdown"] is None
    time.sleep(1.0)
    s = client.get(f"/api/status/{job_id}").get_json()
    assert s["state"] == "preview" and s["reps"] == 0 and s["events"] == []   # nothing analysed yet
    assert "visible" in s["setup"]                                              # checks are live
    # a second live job is still refused while the preview holds the camera
    assert client.post("/api/start", data={"kind": "live", "exercise": "squat"}).status_code == 409
    # release with settings chosen during the preview
    assert client.post(f"/api/release/{job_id}", data={"countdown": "0.5", "save_replay": "0"}).status_code == 200
    assert client.post(f"/api/release/{job_id}").status_code == 409             # only once
    s = wait_for(client, job_id, lambda s: s["state"] == "running")
    assert s["preview"] is False
    wait_for(client, job_id, lambda s: s["reps"] >= 2, timeout=60)
    client.post(f"/api/stop/{job_id}")
    s = wait_for(client, job_id, lambda s: s["state"] in ("done", "error"), timeout=60)
    assert s["state"] == "done", s["error"]
    assert client.get("/api/history").get_json()["sessions"][0]["id"].endswith(job_id)


def test_cancelled_preview_saves_nothing_and_frees_camera(client):
    r = client.post("/api/start", data={"kind": "live", "exercise": "squat", "preview": "1"})
    job_id = r.get_json()["id"]
    wait_for(client, job_id, lambda s: s["state"] == "preview")
    client.post(f"/api/stop/{job_id}")
    s = wait_for(client, job_id, lambda s: s["state"] not in ("preview", "starting", "loading"))
    assert s["state"] == "cancelled" and s["result"] is None and s["error"] is None
    assert client.get("/api/history").get_json()["sessions"] == []
    assert not any(p.name.endswith(job_id) for p in client.results.iterdir() if p.is_dir())
    # the camera is free again
    r2 = client.post("/api/start", data={"kind": "live", "exercise": "squat", "preview": "1"})
    assert r2.status_code == 200
    client.post(f"/api/stop/{r2.get_json()['id']}")


def test_release_is_refused_for_jobs_without_preview(client, monkeypatch):
    monkeypatch.setattr(jobs, "DEMO_REALTIME", False)
    job_id = client.post("/api/start", data={"kind": "demo", "exercise": "squat"}).get_json()["id"]
    assert client.post(f"/api/release/{job_id}").status_code == 409
    assert client.post("/api/release/unknown").status_code == 404


def test_release_rejects_bad_countdown(client):
    job_id = client.post("/api/start", data={"kind": "live", "exercise": "squat", "preview": "1"}).get_json()["id"]
    wait_for(client, job_id, lambda s: s["state"] == "preview")
    assert client.post(f"/api/release/{job_id}", data={"countdown": "nan"}).status_code == 400
    assert client.post(f"/api/release/{job_id}", data={"countdown": "abc"}).status_code == 400
    client.post(f"/api/stop/{job_id}")
    wait_for(client, job_id, lambda s: s["state"] == "cancelled")


def test_preview_times_out(client, monkeypatch):
    monkeypatch.setattr(jobs, "PREVIEW_LIMIT_S", 0.5)
    job_id = client.post("/api/start", data={"kind": "live", "exercise": "squat", "preview": "1"}).get_json()["id"]
    s = wait_for(client, job_id, lambda s: s["state"] == "cancelled", timeout=20)
    assert s["detail"] == "preview_timeout"


def test_live_without_preview_is_unchanged(client):
    job_id = client.post("/api/start", data={"kind": "live", "exercise": "squat", "countdown": "0.5"}).get_json()["id"]
    s = wait_for(client, job_id, lambda s: s["state"] == "running")
    assert s["preview"] is False
    client.post(f"/api/stop/{job_id}")
    assert wait_for(client, job_id, lambda s: s["state"] in ("done", "error"), timeout=60)["state"] == "done"
