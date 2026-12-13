"""FormCheck 1.3: lighting and people checks, all-sessions CSV, previous-set comparison."""
import json
from types import SimpleNamespace

import numpy as np
import pytest

from formcheck.lighting import LightingMeter, assess
from formcheck.synthetic import SyntheticConfig, generate


def test_lighting_levels():
    assert assess(np.full((480, 640, 3), 25, np.uint8))["level"] == "dark"
    assert assess(np.full((480, 640, 3), 140, np.uint8))["level"] == "ok"
    img = np.full((480, 640, 3), 255, np.uint8)
    img[100:400, 250:390] = 40                       # dark person in front of a bright window
    lm = {"a": (260, 110, .9), "b": (380, 390, .9), "c": (300, 250, .9), "d": (330, 200, .9)}
    assert assess(img, lm)["level"] == "backlit"
    img2 = np.full((480, 640, 3), 150, np.uint8)
    img2[:, 480:] = 255                              # a bright area beside an evenly lit person
    lm2 = {"a": (40, 40, .9), "b": (300, 440, .9), "c": (100, 200, .9), "d": (200, 300, .9)}
    assert assess(img2, lm2)["level"] == "ok"


def test_lighting_meter_uses_the_most_frequent_recent_level():
    m = LightingMeter(every=1, window=5)
    assert m.status() is None
    dark, ok = np.full((48, 64, 3), 20, np.uint8), np.full((48, 64, 3), 140, np.uint8)
    for img in (dark, dark, dark, ok):
        m.update(img)
    assert m.status()["level"] == "dark"
    for _ in range(4):
        m.update(ok)
    assert m.status()["level"] == "ok"
    s = m.summary()
    assert s["checks"] == 8 and s["dark_share"] == 0.375


def _pose(cx, w):
    """33 fake landmarks of a person centred at cx (normalised), width w."""
    pts = [SimpleNamespace(x=cx + w * (i % 3 - 1) / 2, y=0.2 + 0.6 * i / 32) for i in range(33)]
    pts[23] = SimpleNamespace(x=cx - 0.02, y=0.55)
    pts[24] = SimpleNamespace(x=cx + 0.02, y=0.55)
    return pts


def test_the_analysed_person_is_the_one_that_continues_not_the_first_listed():
    from formcheck.pose import PoseEstimator
    est = SimpleNamespace(_center=None)
    choose = lambda poses: PoseEstimator._choose(est, poses)
    me, other = _pose(0.3, 0.2), _pose(0.75, 0.1)
    assert choose([other, me]) == 1                  # first frame: the larger person
    assert choose([me, other]) == 0                  # order changes, the same person is kept
    near = _pose(0.33, 0.05)                         # I moved a little and look smaller
    assert choose([other, near]) == 1
    assert choose([]) is None and est._center is None


def test_live_status_reports_lighting_and_people(tmp_path, monkeypatch):
    import formcheck.jobs as jobs
    frames, _ = generate(SyntheticConfig(exercise="squat"))

    class Pose:
        def __init__(self, **kw):
            self.i, self.people = 0, 0

        def process(self, frame, ts):
            lm = frames[min(self.i, len(frames) - 1)][1]
            self.i += 1
            self.people = 2 if 30 <= self.i < 40 else 1
            return lm

        def close(self):
            pass

    class Cap:
        def __init__(self):
            self.n = 0

        def isOpened(self):
            return True

        def read(self):
            self.n += 1
            if self.n > 160:
                return False, None
            return True, np.full((240, 320, 3), 25, np.uint8)

        def get(self, prop):
            return 30.0

        def set(self, *a):
            return True

        def release(self):
            pass

    monkeypatch.setattr(jobs, "POSE_FACTORY", lambda **kw: Pose())
    monkeypatch.setattr(jobs, "_open_webcam", lambda index: Cap())
    j = jobs.Job("live", "squat", tmp_path, countdown=0.0).start()
    j._thread.join(60)
    s = j.status()
    assert s["state"] == "done", s["error"]
    assert s["lighting"]["level"] == "dark" and j.people_max == 2
    meta = json.loads((j.out_dir / "summary.json").read_text(encoding="utf-8"))["meta"]
    assert meta["people_max"] == 2 and meta["lighting"]["dark_share"] == 1.0


# ------------------------------------------------------------------ history: CSV and previous set
def _session(base, name, created, *, mode="live", depth=90.0, threshold=8.0, profile="p1", workout=None, set_no=None,
             change=None, status="ok"):
    d = base / name
    d.mkdir(parents=True)
    a = {"status": status, "counted_reps": 10, "left_out_movements": 1, "first_change_attempt": change,
         "confirmation_attempt": change + 1 if change else None, "possible_change_attempt": None,
         "baseline_reps": [2, 3, 4], "warmup_reps": [1], "first_change_metrics": ["Squat depth (min knee angle)"] if change else [],
         "baseline": {"depth_knee_min": {"median": depth, "threshold": threshold},
                      "knee_rom": {"median": 80.0, "threshold": 10.0},
                      "duration_s": {"median": 2.0, "threshold": 0.7}}}
    m = {"created": created, "mode": mode, "source": "webcam", "group": {"profile_id": profile, "profile_name": "Ömer",
         "workout_id": workout, "workout_name": "Bacak günü" if workout else None, "set_number": set_no},
         "frames": 100, "frames_with_body": 97, "performance": {"gaps_over_tracking_limit": 0}, "version": "0.9.2"}
    (d / "summary.json").write_text(json.dumps({"analysis": a, "meta": m, "insights": {"consistency": {
        "consistent": 5, "deviating": 1, "uncertain": 0, "not_counted": 1, "assessed": 6}}}), encoding="utf-8")
    (d / "report.html").write_text("<html></html>", encoding="utf-8")
    return name


def test_all_sessions_csv(tmp_path):
    from formcheck.webapp import create_app
    _session(tmp_path, "20261210-100000_squat_live_aaaaaaaaaa", "2026-12-10T10:00:00", workout="w1", set_no=1, change=7)
    _session(tmp_path, "20261211-100000_squat_demo_bbbbbbbbbb", "2026-12-11T10:00:00", mode="demo")
    r = create_app(str(tmp_path)).test_client().get("/api/history.csv")
    assert r.status_code == 200 and "attachment" in r.headers["Content-Disposition"]
    text = r.get_data(as_text=True)
    assert text.startswith("﻿")
    import csv
    import io
    rows = list(csv.DictReader(io.StringIO(text.lstrip("﻿"))))
    assert [x["mode"] for x in rows] == ["live", "demo"]
    live = rows[0]
    assert live["profile"] == "Ömer" and live["workout"] == "Bacak günü" and live["set"] == "1"
    assert live["first_change_movement"] == "7" and live["confirmed_at_movement"] == "8"
    assert live["warmup_reps"] == "1" and live["starting_form_reps"] == "2 3 4" and live["valid_frame_ratio"] == "0.97"
    assert rows[1]["first_change_movement"] == ""   # nothing measured stays empty, never 0


def test_previous_set_comparison(tmp_path):
    from formcheck.history import personal_comparison
    first = _session(tmp_path, "20261210-100000_squat_live_aaaaaaaaaa", "2026-12-10T10:00:00", depth=92.0)
    _session(tmp_path, "20261210-110000_squat_live_cccccccccc", "2026-12-10T11:00:00", depth=91.0, profile="other")
    _session(tmp_path, "20261211-100000_squat_demo_dddddddddd", "2026-12-11T10:00:00", mode="demo", depth=50.0)
    second = _session(tmp_path, "20261212-100000_squat_live_bbbbbbbbbb", "2026-12-12T10:00:00", depth=80.0)
    assert personal_comparison(tmp_path, first) == {"available": False, "reason": "first", "profile": "Ömer"}
    res = personal_comparison(tmp_path, second)
    assert res["available"] and res["previous"]["id"] == first
    by = {m["metric"]: m for m in res["metrics"]}
    assert "duration_s" not in by                                  # repetition time is not compared
    assert by["depth_knee_min"]["delta"] == -12.0 and by["depth_knee_min"]["notable"] is True
    assert by["knee_rom"]["notable"] is False
    assert personal_comparison(tmp_path, "20261211-100000_squat_demo_dddddddddd")["reason"] == "demo"
    from formcheck.webapp import create_app
    c = create_app(str(tmp_path)).test_client()
    assert c.get(f"/api/personal/{second}").get_json()["available"] is True
    assert c.get("/api/personal/nope").status_code == 404
