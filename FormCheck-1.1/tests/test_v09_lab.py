"""Blind annotation tool (Flask) and the system check."""

import io
import json

import pytest

from formcheck.research.labapp import create_lab_app


@pytest.fixture
def lab(tmp_path):
    exp = tmp_path / "exp"
    app = create_lab_app(str(exp))
    app.config["TESTING"] = True
    (exp / "videos" / "P01_squat_S8_1.mp4").write_bytes(b"\x00" * 2048)
    (exp / "results" / "P01_squat_S8_1").mkdir(parents=True)
    (exp / "results" / "P01_squat_S8_1" / "summary.json").write_text('{"secret": "system output"}')
    return app.test_client(), exp


def label(**kw):
    d = {"schema": 1, "label_id": "P01_squat_S8_1", "participant_id": "P01", "exercise": "squat", "scenario": "S8",
         "video_file": "P01_squat_S8_1.mp4", "split": None,
         "movements": [{"start_s": 0.5, "end_s": 2.0, "kind": "complete"}, {"start_s": 2.5, "end_s": 3.1, "kind": "partial"},
                       {"start_s": 3.5, "end_s": 5.0, "kind": "complete"}],
         "tracking_interruptions": [], "planned_change_movement": 3, "observed_change_movement": 3,
         "changed_metrics": ["depth"], "isolated_deviations": [], "uncertain": False, "uncertain_reason": "",
         "annotator_id": "A1", "notes": ""}
    d.update(kw)
    return d


def test_lists_videos_and_saves_label(lab):
    c, exp = lab
    v = c.get("/api/videos").get_json()["videos"]
    assert v[0]["file"] == "P01_squat_S8_1.mp4" and v[0]["labels"] == []
    r = c.post("/api/labels", json=label())
    assert r.status_code == 200, r.get_json()
    saved = json.loads((exp / "labels" / "P01_squat_S8_1.json").read_text())
    assert saved["observed_change_movement"] == 3 and saved["updated"]
    assert c.get("/api/videos").get_json()["videos"][0]["labels"][0]["label_id"] == "P01_squat_S8_1"


def test_invalid_label_is_explained(lab):
    c, _ = lab
    r = c.post("/api/labels", json=label(participant_id="Ahmet"))
    assert r.status_code == 400 and "anonymous" in r.get_json()["error"]


def test_annotator_cannot_reach_system_results(lab):
    c, _ = lab
    page = c.get("/").get_data(as_text=True)
    assert "results" not in page.lower() or "system results are not shown" in page.lower()
    for url in ("/results/P01_squat_S8_1/summary.json", "/video/../results/P01_squat_S8_1/summary.json",
                "/api/labels/..%2Fresults", "/download/labels/summary.json"):
        assert c.get(url).status_code == 404, url


def test_video_is_served_with_range_support(lab):
    c, _ = lab
    r = c.get("/video/P01_squat_S8_1.mp4", headers={"Range": "bytes=0-99"})
    assert r.status_code == 206 and len(r.data) == 100


def test_csv_export_and_import(lab):
    c, exp = lab
    c.post("/api/labels", json=label())
    r = c.post("/api/export")
    assert r.status_code == 200
    sets = c.get("/download/labels/sets.csv").data
    movs = c.get("/download/labels/movements.csv").data
    assert b"P01_squat_S8_1" in sets and movs.count(b"\n") == 4
    data = {"sets": (io.BytesIO(sets), "sets.csv"), "movements": (io.BytesIO(movs), "movements.csv")}
    assert c.post("/api/import", data=data, content_type="multipart/form-data").status_code == 409
    data = {"sets": (io.BytesIO(sets), "sets.csv"), "movements": (io.BytesIO(movs), "movements.csv"), "overwrite": "1"}
    r = c.post("/api/import", data=data, content_type="multipart/form-data")
    assert r.status_code == 200 and r.get_json()["imported"] == 1


def test_cross_origin_writes_are_refused(lab):
    c, _ = lab
    r = c.post("/api/labels", json=label(), headers={"Origin": "http://evil.example"})
    assert r.status_code == 403


def test_doctor_runs_without_camera_and_model(tmp_path, monkeypatch, capsys):
    from formcheck import doctor
    monkeypatch.chdir(tmp_path)
    code = doctor.run_doctor(skip_camera=True, download=False)
    out = capsys.readouterr().out
    assert "package flask" in out and "video codec MP4" in out and "camera" in out
    assert code in (0, 1)
