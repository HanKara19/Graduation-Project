"""FormCheck 1.2 features (interface and helpers)."""
import pytest

from formcheck.calibration import CameraReadiness, missing_joints, orientation_label, orientation_ratio
from formcheck.exercises import get_exercise
from formcheck.synthetic import SyntheticConfig, generate

SQUAT = get_exercise('squat')


def body(shoulder_gap, hip_gap, ankle_vis=0.9):
    """A standing person; *_gap = horizontal distance between left and right points (px)."""
    return {
        'nose': (340, 120, .9),
        'left_shoulder': (340 - shoulder_gap / 2, 200, .9), 'right_shoulder': (340 + shoulder_gap / 2, 200, .9),
        'left_elbow': (330, 270, .9), 'right_elbow': (350, 270, .9),
        'left_wrist': (330, 330, .9), 'right_wrist': (350, 330, .9),
        'left_hip': (340 - hip_gap / 2, 300, .9), 'right_hip': (340 + hip_gap / 2, 300, .9),
        'left_knee': (340, 400, .9), 'right_knee': (342, 400, .9),
        'left_ankle': (340, 500, ankle_vis), 'right_ankle': (342, 500, ankle_vis),
    }


@pytest.mark.parametrize('gap,label', [(6, 'side'), (50, 'angled'), (90, 'front')])
def test_orientation_estimate_from_shoulder_and_hip_width(gap, label):
    r = orientation_ratio(body(gap, gap * 0.8))
    assert orientation_label(r) == label


def test_orientation_needs_shoulders_and_hips():
    lm = body(6, 6)
    del lm['left_hip']
    assert orientation_ratio(lm) is None and orientation_label(None) is None


def test_missing_joints_names_the_joint_outside_the_frame():
    assert missing_joints(body(6, 6, ankle_vis=0.1), SQUAT.required_joints) == ['ankle']
    assert missing_joints(body(6, 6), SQUAT.required_joints) == []
    assert missing_joints(None, SQUAT.required_joints) == list(SQUAT.required_joints)


def test_readiness_reports_orientation_and_missing_joints_without_changing_readiness():
    frames, _ = generate(SyntheticConfig(exercise='squat'))
    r = CameraReadiness(SQUAT)
    ready = [r.update(t, lm) for t, lm in frames[:120]]
    st = r.status()
    assert st['orientation'] == 'side' and st['missing'] == [] and st['person'] is True
    assert any(ready)
    # facing the camera is guidance only: readiness still follows visibility + starting pose
    r2 = CameraReadiness(SQUAT)
    for i in range(30):
        r2.update(i / 30, body(90, 70))
    st2 = r2.status()
    assert st2['orientation'] == 'front' and st2['ready'] is True
    r3 = CameraReadiness(SQUAT)
    for i in range(30):
        r3.update(i / 30, body(6, 6, ankle_vis=0.1))
    assert r3.status()['missing'] == ['ankle'] and r3.status()['ready'] is False
    r4 = CameraReadiness(SQUAT)
    r4.update(0.0, None)
    assert r4.status()['person'] is False and r4.status()['orientation'] is None


def test_guide_check_limits_match_the_exercise_rules():
    import re
    from pathlib import Path
    js = (Path(__file__).resolve().parent.parent / "formcheck/web/static/fc-guide.js").read_text(encoding="utf-8")
    m = re.search(r"const RULES = \{([^}]*)\}", js)
    shown = {k: float(v) for k, v in re.findall(r"(\w+):\s*([\d.]+)", m.group(1))}
    real = {r.key: r.threshold for ex in ("squat", "curl", "pushup") for r in get_exercise(ex).rules}
    assert shown == real


def test_status_counts_reps_passing_every_technique_check(tmp_path, monkeypatch):
    import json
    import formcheck.jobs as jobs
    monkeypatch.setattr(jobs, "DEMO_REALTIME", False)
    j = jobs.Job("demo", "squat", tmp_path, warmup=1).start()
    j._thread.join(60)
    s = j.status()
    rc = s["rule_checks"]
    assert rc["passed"] + rc["failed"] + rc["unknown"] == s["result"]["counted"] == 12
    failing = {k for k, reps in s["result"]["rule_summary"].items() if reps}
    assert (rc["top_rule"] in failing) if failing else rc["top_rule"] is None
    assert s["warmup_n"] == 1 and s["warmup_count"] == 1 and s["result"]["warmup_reps"] == [1]
    json.dumps(s, allow_nan=False)


def test_start_accepts_warmup_and_rejects_bad_values(tmp_path, monkeypatch):
    import formcheck.jobs as jobs
    from formcheck.webapp import create_app
    monkeypatch.setattr(jobs, "DEMO_REALTIME", False)
    c = create_app(str(tmp_path)).test_client()
    assert c.post("/api/start", data={"kind": "demo", "exercise": "curl", "warmup": "3"}).status_code == 400
    r = c.post("/api/start", data={"kind": "demo", "exercise": "curl", "warmup": "0"})
    assert r.status_code == 200


# ------------------------------------------------------------------ phone camera, both arms, recognition
def test_camera_is_an_index_or_a_phone_stream_address():
    from formcheck.webapp import parse_camera
    assert parse_camera("3") == 3
    assert parse_camera("0", "http://192.168.1.20:8080/video") == "http://192.168.1.20:8080/video"
    assert parse_camera("0", " rtsp://10.0.0.5:8554/live ") == "rtsp://10.0.0.5:8554/live"
    for bad in ("file:///etc/passwd", "javascript:alert(1)", "http://a b", "ftp://x"):
        with pytest.raises(ValueError):
            parse_camera("0", bad)
    with pytest.raises(ValueError):
        parse_camera("12")


def test_saved_metadata_keeps_no_stream_credentials():
    from formcheck.jobs import _stream_host
    assert _stream_host("http://user:secret@192.168.1.20:8080/video?token=x") == "http://192.168.1.20:8080"


def test_both_arms_curl_gives_one_session_per_arm(tmp_path, monkeypatch):
    import json, os
    import formcheck.jobs as jobs
    monkeypatch.setattr(jobs, "DEMO_REALTIME", False)
    j = jobs.Job("demo", "curl", tmp_path, warmup=1, arms="both").start()
    j._thread.join(60)
    s = j.status()
    assert s["state"] == "done" and s["arms"] == "both"
    R = s["results_by_arm"]
    assert set(R) == {"left", "right"} and R["right"]["job_ref"] == j.id and R["left"]["job_ref"] == j.id2
    assert sorted(os.listdir(tmp_path)) == sorted([j.out_dir.name, j.out_dir2.name])
    m1 = json.loads((j.out_dir / "summary.json").read_text(encoding="utf-8"))["meta"]
    m2 = json.loads((j.out_dir2 / "summary.json").read_text(encoding="utf-8"))["meta"]
    assert (m1["arm"], m2["arm"]) == ("right", "left") and m1["pair"] == j.out_dir2.name and m2["pair"] == j.out_dir.name
    from formcheck.history import history_entries
    assert sorted(r["arm"] for r in history_entries(tmp_path)) == ["left", "right"]
    json.dumps(s, allow_nan=False)


def test_squat_ignores_the_both_arms_option(tmp_path, monkeypatch):
    import formcheck.jobs as jobs
    j = jobs.Job("demo", "squat", tmp_path, arms="both")
    assert j.arms == "one" and j.session2 is None and j.id2 is None


@pytest.mark.parametrize("exercise", ["squat", "curl"])
def test_recognition_on_synthetic_sets(exercise):
    from formcheck.recognize import classify
    frames, _ = generate(SyntheticConfig(exercise=exercise))
    assert classify(frames)["exercise"] == exercise
    assert classify(frames[:20])["exercise"] is None      # too little movement seen yet


def test_recognition_stays_undecided_without_movement():
    from formcheck.recognize import classify
    still = [(i / 30, body(6, 6)) for i in range(90)]
    assert classify(still)["exercise"] is None


def _upload(client, path, exercise):
    import io
    data = {"kind": "upload", "exercise": exercise, "video": (io.BytesIO(path.read_bytes()), "set.mp4")}
    return client.post("/api/start", data=data, content_type="multipart/form-data")


def _wait(client, job_id):
    import time
    t0 = time.time()
    while time.time() - t0 < 60:
        s = client.get(f"/api/status/{job_id}").get_json()
        if s["state"] in ("done", "error"):
            return s
        time.sleep(0.1)
    raise AssertionError("job did not finish")


@pytest.fixture
def blank_video(tmp_path):
    import cv2
    import numpy as np
    frames, _ = generate(SyntheticConfig(exercise="curl"))
    path = tmp_path / "set.mp4"
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 30, (320, 240))
    for _ in frames:
        w.write(np.full((240, 320, 3), 200, np.uint8))
    w.release()
    return path


class _Pose:
    def __init__(self, frames):
        self.frames, self.i = frames, 0

    def process(self, frame, ts):
        lm = self.frames[min(self.i, len(self.frames) - 1)]
        self.i += 1
        return lm

    def close(self):
        pass


def test_upload_with_automatic_recognition_analyses_a_curl(tmp_path, monkeypatch, blank_video):
    import formcheck.jobs as jobs
    from formcheck.webapp import create_app
    frames = [lm for _, lm in generate(SyntheticConfig(exercise="curl"))[0]]
    monkeypatch.setattr(jobs, "POSE_FACTORY", lambda **kw: _Pose(frames))
    c = create_app(str(tmp_path / "results")).test_client()
    assert c.post("/api/start", data={"kind": "live", "exercise": "auto"}).get_json()["code"] == "auto_live"
    r = _upload(c, blank_video, "auto")
    assert r.status_code == 200, r.get_json()
    s = _wait(c, r.get_json()["id"])
    assert s["state"] == "done", s["error"]
    assert s["exercise"] == "curl" and s["recognition"]["exercise"] == "curl"
    assert s["result"]["counted"] == 12 and s["result"]["recognition"]["exercise"] == "curl"
    assert c.get(f"/results/{s['id']}/reps.csv").status_code == 200
    import os
    assert [n for n in os.listdir(tmp_path / "results") if "_curl_upload_" in n]


def test_upload_without_movement_reports_that_the_exercise_was_not_recognised(tmp_path, monkeypatch, blank_video):
    import formcheck.jobs as jobs
    from formcheck.webapp import create_app
    monkeypatch.setattr(jobs, "POSE_FACTORY", lambda **kw: _Pose([body(6, 6)]))
    c = create_app(str(tmp_path / "results")).test_client()
    s = _wait(c, _upload(c, blank_video, "auto").get_json()["id"])
    assert s["state"] == "error" and s["error_code"] == "recognize"


# ------------------------------------------------------------------ 3-D angles and DTW (descriptive)
def test_3d_angle_is_recorded_next_to_2d_and_never_changes_the_decision(tmp_path):
    import json
    from formcheck.session import Session
    frames, _ = generate(SyntheticConfig(exercise="squat"))
    flat = Session(SQUAT, warmup=1)
    world = Session(SQUAT, warmup=1)
    for t, lm in frames:
        flat.feed(t, lm)
        # world landmarks = image points on a plane (z = 0), metres scale: 3-D angle equals 2-D angle
        w = {k: (v[0] / 400, v[1] / 400, 0.0) for k, v in lm.items()} if lm else None
        world.feed(t, lm, w)
    a1, _ = flat.finish(tmp_path / "a", {"mode": "demo"})
    a2, p2 = world.finish(tmp_path / "b", {"mode": "demo"})
    assert a1.to_dict() == a2.to_dict()
    meta = json.loads(p2["summary"].read_text(encoding="utf-8"))["meta"]["angles_3d"]
    assert meta["available"] and meta["pairs"] == 12 and meta["mean_abs_diff"] < 3.0
    details = json.loads(p2["details"].read_text(encoding="utf-8"))
    assert all(a["primary_3d"] is not None for a in details["attempts"] if a["number"] is not None)
    from formcheck.research.records import load_records
    assert load_records(tmp_path / "b")[1].extra["primary_3d"] is not None
    assert json.loads((tmp_path / "a" / "summary.json").read_text(encoding="utf-8"))["meta"]["angles_3d"] == {"available": False}


def test_dtw_forgives_timing_but_not_shape():
    from formcheck.insights import dtw_difference, pattern_difference
    ref = [90 + 80 * abs(i - 50) / 50 for i in range(101)]
    later = [ref[min(100, max(0, i - 6))] for i in range(101)]          # same shape, phase shifted
    shallow = [v + 25 if 30 < i < 70 else v for i, v in enumerate(ref)]  # different depth
    assert dtw_difference(later, ref) < 1.0 < pattern_difference(later, ref)["rmse_deg"]
    assert dtw_difference(shallow, ref) > 3.0
    assert dtw_difference([None] * 101, ref) is None
    assert dtw_difference(ref, ref) == 0.0


# ------------------------------------------------------------------ batch analysis + experimental ML
def _dataset(tmp_path, subjects=4):
    import cv2
    import numpy as np
    store = {}
    vids = tmp_path / "videos"
    for subj in range(1, subjects + 1):
        for lab, onset in (("good", None), ("bad", 3)):
            name = f"S{subj:02d}_curl_{lab}.mp4"
            d = vids / lab
            d.mkdir(parents=True, exist_ok=True)
            frames, _ = generate(SyntheticConfig(exercise="curl", seed=subj + (50 if lab == "bad" else 0),
                                                 onset_rep=onset, drift_per_rep=2.0))
            w = cv2.VideoWriter(str(d / name), cv2.VideoWriter_fourcc(*"mp4v"), 30, (32, 24))
            for _ in frames:
                w.write(np.zeros((24, 32, 3), np.uint8))
            w.release()
            store[name] = [lm for _, lm in frames]
    return vids, store


def test_batch_labels_train_predict_and_research_endpoint(tmp_path, monkeypatch):
    import csv
    from pathlib import Path
    import formcheck.research.runner as runner
    from formcheck.research import ml
    from formcheck.webapp import create_app
    vids, store = _dataset(tmp_path)
    current = {}

    def factory(**kw):
        return _Pose(store[current["name"]])

    orig = runner.analyze_video

    def wrapped(video, *a, **kw):
        current["name"] = Path(video).name
        return orig(video, *a, **kw)

    monkeypatch.setattr(runner, "analyze_video", wrapped)
    results = tmp_path / "results"
    done, failed = runner.batch(vids, "auto", results, pose_factory=factory, log=lambda m: None)
    assert len(done) == 8 and not failed and all(d["exercise"] == "curl" for d in done)
    # every batch session is a normal app session (Progress / Research)
    from formcheck.history import history_entries
    assert len(history_entries(results)) == 8
    labels = tmp_path / "labels.csv"
    assert ml.write_label_template(results, labels, "curl") == 8
    rows = list(csv.DictReader(open(labels, encoding="utf-8")))
    assert {r["label"] for r in rows} == {"good", "bad"} and {r["subject"] for r in rows} == {"1", "2", "3", "4"}
    report = ml.train(results, labels, "curl", tmp_path / "models" / "ml_curl.json")
    assert report["evaluation"] == "leave-one-subject-out" and report["sets"] == 8
    assert report["majority_class_accuracy"] == 0.5
    assert (tmp_path / "models" / "ml_curl.txt").is_file()
    app = create_app(str(results))
    c = app.test_client()
    sid = done[0]["folder"]
    assert c.get(f"/api/ml/{sid}").get_json() == {"available": False, "reason": "no_model"}
    app.config["ML_MODEL_DIR"] = str(tmp_path / "models")
    j = c.get(f"/api/ml/{sid}").get_json()
    assert j["available"] and 0.0 <= j["p_bad"] <= 1.0 and j["sets"] == 8
    assert c.get("/api/ml/not-a-session").status_code == 404


def test_label_guess_from_file_names():
    from formcheck.research.ml import guess_label
    assert guess_label("subject_07/bicep_curl_good_side.mp4") == ("good", "7")
    assert guess_label("P3-squat-incorrect.MOV") == ("bad", "3")
    assert guess_label("video12.mp4") == (None, None)
    assert guess_label("good_vs_bad.mp4")[0] is None


def test_training_refuses_a_dataset_with_one_class(tmp_path):
    from formcheck.research import ml
    (tmp_path / "results").mkdir()
    (tmp_path / "labels.csv").write_text("folder,source,exercise,label,subject\n", encoding="utf-8")
    with pytest.raises(ValueError):
        ml.train(tmp_path / "results", tmp_path / "labels.csv", "curl", tmp_path / "m.json")
