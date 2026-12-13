"""FormCheck 1.4: angle arc, reference set, threshold calibration, workout report, push-up."""
import json
from pathlib import Path

import numpy as np
import pytest

from formcheck.synthetic import SyntheticConfig, generate
from test_v12 import _Pose, _dataset
from test_v13 import _session


# ------------------------------------------------------------------ angle arc
def test_angle_arc_draws_the_measured_angle():
    from formcheck.draw import blank_canvas, draw_angle_arc
    from formcheck.exercises import get_exercise
    frames, _ = generate(SyntheticConfig(exercise="squat"))
    lm = frames[60][1]
    img = blank_canvas()
    before = img.copy()
    a = draw_angle_arc(img, lm, "right", "knee")
    feats = get_exercise("squat").frame_features(lm, "right")
    assert a is not None and abs(a - feats["knee_angle"]) < 0.5
    assert (img != before).any()
    hidden = dict(lm, right_ankle=(lm["right_ankle"][0], lm["right_ankle"][1], 0.1))
    assert draw_angle_arc(blank_canvas(), hidden, "right", "knee") is None


# ------------------------------------------------------------------ reference set
def test_reference_set_marking_and_comparison(tmp_path):
    from formcheck.history import reference_comparison, set_reference
    ref = _session(tmp_path, "20261210-100000_squat_live_aaaaaaaaaa", "2026-12-10T10:00:00", depth=90.0, threshold=8.0)
    cur = _session(tmp_path, "20261212-100000_squat_live_bbbbbbbbbb", "2026-12-12T10:00:00", depth=95.0)
    demo = _session(tmp_path, "20261211-100000_squat_demo_cccccccccc", "2026-12-11T10:00:00", mode="demo")
    # current set's counted reps: two outside the reference depth range (90 + 8 = 98)
    attempts = [{"number": i, "metrics": {"depth_knee_min": d, "knee_rom": 80, "trunk_lean_max": 25}}
                for i, d in enumerate([91, 93, 100, 104, 95], 1)]
    (tmp_path / cur / "details.json").write_text(json.dumps({"attempts": attempts}), encoding="utf-8")
    assert reference_comparison(tmp_path, cur)["reason"] == "none"
    with pytest.raises(ValueError):
        set_reference(tmp_path, demo)
    set_reference(tmp_path, ref)
    assert reference_comparison(tmp_path, ref) == {"available": False, "reason": "this", "is_reference": True}
    r = reference_comparison(tmp_path, cur)
    assert r["available"] and r["reference"]["id"] == ref
    depth = next(m for m in r["reps"]["per_metric"] if m["metric"] == "depth_knee_min")
    assert depth == {"metric": "depth_knee_min", "outside": 2, "measured": 5, "reps": [3, 4]}
    assert r["reps"]["outside_any"] == 2 and r["reps"]["counted"] == 5
    assert next(m for m in r["starting_form"] if m["metric"] == "depth_knee_min")["delta"] == 5.0
    # another profile has its own reference
    other = _session(tmp_path, "20261213-100000_squat_live_dddddddddd", "2026-12-13T10:00:00", profile="p2")
    assert reference_comparison(tmp_path, other)["reason"] == "none"
    set_reference(tmp_path, ref, on=False)
    assert reference_comparison(tmp_path, cur)["reason"] == "none"


def test_reference_api_and_history_flag(tmp_path):
    from formcheck.webapp import create_app
    ref = _session(tmp_path, "20261210-100000_squat_live_aaaaaaaaaa", "2026-12-10T10:00:00")
    c = create_app(str(tmp_path)).test_client()
    assert c.post(f"/api/reference/{ref}", data={"on": "1"}).get_json() == {"ok": True}
    assert c.get(f"/api/reference/{ref}").get_json()["is_reference"] is True
    rows = c.get("/api/history").get_json()["sessions"]
    assert rows[0]["is_reference"] is True
    assert c.post("/api/reference/nope", data={"on": "1"}).status_code == 404


# ------------------------------------------------------------------ calibration
def test_calibration_suggests_only_stable_separating_thresholds(tmp_path, monkeypatch):
    import csv
    import formcheck.research.runner as runner
    from formcheck.research import ml
    from formcheck.research.calibrate import run
    vids, store = _dataset(tmp_path, subjects=5)
    current = {}
    orig = runner.analyze_video

    def wrapped(video, *a, **kw):
        current["name"] = Path(video).name
        return orig(video, *a, **kw)

    monkeypatch.setattr(runner, "analyze_video", wrapped)
    results = tmp_path / "results"
    runner.batch(vids, "curl", results, pose_factory=lambda **kw: _Pose(store[current["name"]]), log=lambda m: None)
    labels = tmp_path / "labels.csv"
    ml.write_label_template(results, labels, "curl")
    r = run(results, labels, "curl", tmp_path / "models", apply=True)
    assert r["sets"] == 10 and r["subjects"] == 5
    by = {e["rule"]: e for e in r["rules"]}
    assert set(by) == {"curl_top", "curl_extend", "curl_drift", "curl_swing"}
    for e in r["rules"]:
        assert e["decision"] in ("suggest", "keep_current", "unstable", "no_separation", "too_few_sets")
        if e["decision"] == "suggest":
            assert e["suggested_balanced"] >= 0.65 and e["loso_balanced"] >= 0.65
    applied = json.loads((tmp_path / "models" / "calibration_curl.json").read_text(encoding="utf-8"))
    assert applied["thresholds"] == {k: e["suggested"] for k, e in by.items() if e["decision"] == "suggest"}
    assert (tmp_path / "models" / "calibration_report_curl.txt").is_file()


def test_calibrated_thresholds_are_used_and_reset(tmp_path):
    from formcheck.exercises import CALIBRATION, apply_calibration, get_exercise, rule_thresholds
    (tmp_path / "calibration_squat.json").write_text(json.dumps({"thresholds": {"squat_depth": 100.0, "nope": 1}}), encoding="utf-8")
    try:
        apply_calibration(tmp_path)
        assert get_exercise("squat").rule("squat_depth").threshold == 100.0 if hasattr(get_exercise("squat"), "rule") else True
        assert rule_thresholds()["squat"]["squat_depth"] == 100.0
        assert CALIBRATION["squat"]["thresholds"] == {"squat_depth": 100.0}
        from formcheck.webapp import create_app
        j = create_app(str(tmp_path / "r"), calibration_dir=tmp_path).test_client().get("/api/rules").get_json()
        assert j["thresholds"]["squat"]["squat_depth"] == 100.0 and "squat" in j["calibration"]
    finally:
        apply_calibration(tmp_path / "none")
    assert rule_thresholds()["squat"]["squat_depth"] == 110.0 and CALIBRATION == {}


# ------------------------------------------------------------------ workout report
def test_workout_report_pdf(tmp_path):
    from formcheck.webapp import create_app
    _session(tmp_path, "20261212-100000_squat_live_aaaaaaaaaa", "2026-12-12T10:00:00", workout="w1", set_no=1, change=None)
    _session(tmp_path, "20261212-101000_squat_live_bbbbbbbbbb", "2026-12-12T10:10:00", workout="w1", set_no=2, change=6, depth=95.0)
    _session(tmp_path, "20261212-102000_squat_demo_cccccccccc", "2026-12-12T10:20:00", mode="demo", workout="w1", set_no=3)
    c = create_app(str(tmp_path)).test_client()
    for lang in ("en", "tr"):
        r = c.get(f"/api/workout_report/w1.pdf?lang={lang}")
        assert r.status_code == 200 and r.data.startswith(b"%PDF") and len(r.data) > 5000
    assert c.get("/api/workout_report/nope.pdf").status_code == 404
    assert c.get("/api/workout_report/..%2Fx.pdf").status_code == 404
    from formcheck.workout_report import workout_sets
    assert [r["group"]["set_number"] for r in workout_sets(tmp_path, "w1")] == [1, 2]   # demo excluded


# ------------------------------------------------------------------ push-up
def _run(exercise, **cfg):
    from formcheck.analysis import analyze_session
    from formcheck.exercises import get_exercise
    from formcheck.reps import RepTracker
    spec = get_exercise(exercise)
    frames, _ = generate(SyntheticConfig(exercise=exercise, **cfg))
    tr = RepTracker(spec)
    for t, lm in frames:
        tr.update(t, lm)
    tr.finish()
    return tr, analyze_session(spec, tr.reps, warmup=1)


def test_pushup_counts_and_detects_a_change():
    tr, a = _run("pushup", onset_rep=None, partial_before_rep=4, seed=3)
    assert tr.counted == 12 and [r.status for r in tr.reps if not r.counted] == ["incomplete"]
    assert a.status == "ok" and a.change_attempt is None and a.warmup_reps == [1]
    tr, a = _run("pushup", onset_rep=6, seed=3)
    assert a.change_attempt is not None and a.change_attempt >= 6
    assert {d["metric"] for d in a.change_details} <= {"depth_elbow_min", "elbow_rom", "body_line_dev_max", "pattern_rmse_deg"}


def test_pushup_metrics_from_geometry():
    from formcheck.exercises import get_exercise
    from formcheck.synthetic import _pushup_pose
    spec = get_exercise("pushup")
    lm = {f"right_{k}": (v[0], v[1], .95) for k, v in _pushup_pose(90.0, 1.0, 0.0).items()}
    f = spec.frame_features(lm, "right")
    assert abs(f["elbow_angle"] - 90.0) < 0.5 and abs(f["body_line_dev"]) < 0.5      # straight body line
    sag = {f"right_{k}": (v[0], v[1], .95) for k, v in _pushup_pose(90.0, 1.0, 40.0).items()}
    assert spec.frame_features(sag, "right")["body_line_dev"] > 10                   # sagging hips bend the line


def test_pushup_demo_job_reports_and_recognition(tmp_path, monkeypatch):
    import formcheck.jobs as jobs
    from formcheck.recognize import classify
    monkeypatch.setattr(jobs, "DEMO_REALTIME", False)
    j = jobs.Job("demo", "pushup", tmp_path, warmup=1).start()
    j._thread.join(60)
    s = j.status()
    assert s["state"] == "done", s["error"]
    assert s["result"]["counted"] == 12 and s["baseline_primary"]["metric"] == "depth_elbow_min"
    for f in ("report.html", "report_tr.html", "report.pdf", "report_tr.pdf", "reps.csv"):
        assert (j.out_dir / f).is_file(), f
    assert "Şınav" in (j.out_dir / "report_tr.html").read_text(encoding="utf-8")
    from formcheck.history import history_entries
    assert history_entries(tmp_path)[0]["exercise"] == "pushup"
    frames, _ = generate(SyntheticConfig(exercise="pushup"))
    assert classify(frames)["exercise"] == "pushup"
    for ex in ("squat", "curl"):
        assert classify(generate(SyntheticConfig(exercise=ex))[0])["exercise"] == ex
