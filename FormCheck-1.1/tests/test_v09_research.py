"""Research tools: labels, evaluation metrics (known answers), method replay, split, workflow."""

import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from formcheck.exercises import get_exercise
from formcheck.research import experiment as X
from formcheck.research.evaluate import SystemSet, evaluate_set, summarize, summarize_groups, match_intervals
from formcheck.research.labels import (LabelError, derived, export_csv, import_csv, load_labels, new_label,
                                       save_label, validate)
from formcheck.research.methods import Config, config_grid, decide
from formcheck.research.records import load_records
from formcheck.session import Session
from formcheck.synthetic import SyntheticConfig, generate


def lab(label_id, pid, ex, intervals, kinds=None, onset=None, uncertain=False, scenario="S8"):
    L = new_label(label_id, pid, ex, scenario, f"{label_id}.mp4")
    kinds = kinds or ["complete"] * len(intervals)
    L["movements"] = [{"start_s": a, "end_s": b, "kind": k} for (a, b), k in zip(intervals, kinds)]
    L["observed_change_movement"] = onset
    L["uncertain"] = uncertain
    return validate(L)


def sysset(intervals, statuses=None, change=None, onset=None, confirm=None, status="decided"):
    statuses = statuses or ["counted"] * len(intervals)
    atts, n = [], 0
    for i, ((a, b), st) in enumerate(zip(intervals, statuses), 1):
        n += st == "counted"
        atts.append({"attempt_id": i, "number": n if st == "counted" else None, "status": st,
                     "t_start": a, "t_end": b, "role": "compared"})
    return SystemSet(atts, status, change, onset, confirm, {"frames": 100, "frames_with_body": 90,
                     "performance": {"average_processed_fps": 20.0, "processing_time_s": 10.0}}, 1.0)


FIVE = [(0, 2), (3, 5), (6, 8), (9, 11), (12, 14)]


# ------------------------------------------------------------- labels
def test_label_validation_messages():
    with pytest.raises(LabelError, match="anonymous"):
        validate(new_label("a1", "Ayse", "squat", "S1"))
    L = new_label("a1", "P01", "squat", "S1")
    L["movements"] = [{"start_s": 3, "end_s": 2, "kind": "complete"}]
    with pytest.raises(LabelError, match="start must be before end"):
        validate(L)
    L["movements"] = [{"start_s": 0, "end_s": 2, "kind": "complete"}]
    L["observed_change_movement"] = 4
    with pytest.raises(LabelError, match="movement number"):
        validate(L)


def test_derived_counts_and_rep_numbers():
    L = lab("x", "P01", "squat", [(0, 1), (2, 3), (4, 5)], ["complete", "partial", "complete"], onset=3)
    d = derived(L)
    assert d["attempts"] == 3 and d["completed_reps"] == 2 and d["partial_movements"] == [2]
    assert d["rep_number_of_movement"] == {1: 1, 3: 2} and d["change_present"] is True


def test_json_and_csv_round_trip(tmp_path):
    L = lab("set1", "P07", "curl", [(0, 1.5), (2, 3.25)], ["complete", "partial"], onset=2)
    L["changed_metrics"] = ["peak_flexion"]
    L["isolated_deviations"] = [1]
    L["tracking_interruptions"] = [{"start_s": 1.6, "end_s": 1.9}]
    L["notes"] = "elbow drift, comma, and ; semicolon"
    save_label(tmp_path / "labels", L)
    loaded = load_labels(tmp_path / "labels")
    assert loaded[0]["movements"] == L["movements"]
    paths = export_csv(loaded, tmp_path / "csv")
    back = import_csv(paths["sets"], paths["movements"])[0]
    for k in ("movements", "observed_change_movement", "changed_metrics", "isolated_deviations",
              "tracking_interruptions", "notes", "participant_id", "scenario"):
        assert back[k] == L[k], k


# -------------------------------------------------- metrics, known answers
def test_matching_is_one_to_one():
    assert match_intervals([(0, 2), (3, 5)], [(0.2, 1.8), (0.5, 1.5), (3.1, 4.9)]) == {0: 0, 1: 2}


def test_known_answer_metrics():
    A = lab("A", "P01", "squat", FIVE, onset=4)
    sA = sysset([(0.2, 1.8), (3.1, 4.9), (6.5, 7.5), (9, 10.8), (15, 16.5)], change=True, onset=3, confirm=4)
    B = lab("B", "P02", "squat", FIVE[:3])
    sB = sysset(FIVE[:3], change=False)
    C = lab("C", "P03", "squat", FIVE, onset=2)
    sC = sysset(FIVE, change=None, status="abstain")
    D = lab("D", "P04", "squat", FIVE, uncertain=True)
    sD = sysset(FIVE, change=True, onset=2, confirm=3)
    E = lab("E", "P05", "curl", FIVE[:4])
    sE = sysset(FIVE[:4], change=True, onset=3, confirm=4)
    rows = [evaluate_set(L, s) for L, s in ((A, sA), (B, sB), (C, sC), (D, sD), (E, sE))]

    a = rows[0]
    assert (a["count_error"], a["rep_tp"], a["missed_reps"], a["extra_reps"]) == (0, 4, 1, 1)
    assert a["system_onset"] == 3 and a["onset_error"] == -1 and a["confirmation_latency"] == 0

    g = summarize_groups(rows)
    allg = g["all"]
    c = allg["change_set_level"]
    assert (c["eligible_sets"], c["decided_sets"], c["abstained_sets"], c["label_uncertain_sets"]) == (4, 3, 1, 1)
    assert (c["tp"], c["fp"], c["tn"], c["fn"]) == (1, 1, 1, 0)   # abstention C is NOT a true negative
    assert c["precision"] == 0.5 and c["recall"] == 1.0 and abs(c["f1"] - 2 / 3) < 1e-9
    assert c["false_alarm_rate"] == 0.5 and c["decision_coverage"] == 0.75
    o = allg["change_onset"]
    assert o["onset_mae_movements"] == 1 and o["onset_within_1_accuracy"] == 1.0 and o["onset_exact_accuracy"] == 0
    r = allg["repetition"]
    assert r["matched_reps"] == 4 + 3 + 5 + 5 + 4 and r["missed_reps"] == 1 and r["extra_reps"] == 1
    assert r["exact_count_accuracy"] == 1.0 and r["count_mae"] == 0
    # N/A instead of zero when nothing can be computed
    curl = g["curl"]["change_set_level"]
    assert curl["precision"] == 0.0 and curl["recall"] is None and curl["f1"] is None
    assert g["curl"]["change_onset"]["onset_mae_movements"] is None
    assert allg["recording"]["valid_frame_ratio"] == 0.9


def test_empty_group_is_all_na():
    s = summarize([])
    assert s["repetition"]["precision"] is None and s["change_set_level"]["f1"] is None
    assert s["repetition"]["exact_count_accuracy"] is None


# ------------------------------------------------- synthetic experiment
def synthetic_set(exp: Path, label_id, pid, exercise, seed, onset, partial=None):
    """A labelled 'recording' whose ground truth is known from the generator."""
    frames, truth = generate(SyntheticConfig(exercise=exercise, seed=seed, onset_rep=onset,
                                             partial_before_rep=partial, dropout_prob=0.02))
    s = Session(get_exercise(exercise))
    for t, lm in frames:
        s.feed(t, lm)
    s.finish(exp / "results" / label_id, {"source": "synthetic", "mode": "experiment"})
    moves = [(a, b, "complete") for a, b in truth["rep_windows"]] + [(a, b, "partial") for a, b in truth["partial_windows"]]
    moves.sort()
    L = new_label(label_id, pid, exercise, "S8" if onset else "S7", f"{label_id}.mp4")
    L["movements"] = [{"start_s": round(a, 3), "end_s": round(b, 3), "kind": k} for a, b, k in moves]
    if onset:
        complete = [i for i, m in enumerate(L["movements"], 1) if m["kind"] == "complete"]
        L["observed_change_movement"] = L["planned_change_movement"] = complete[onset - 1]
    save_label(exp / "labels", L)


@pytest.fixture
def exp(tmp_path):
    e = X.init(tmp_path / "exp")
    k = 0
    for p in range(1, 7):
        for ex in ("squat", "curl"):
            k += 1
            onset = None if k % 3 == 0 else (6 if k % 2 else 8)
            synthetic_set(e, f"P{p:02d}_{ex}_{k}", f"P{p:02d}", ex, seed=k, onset=onset,
                          partial=4 if k % 4 == 0 else None)
    return e


def test_saved_records_replay_the_system_decision(exp):
    for rd in (exp / "results").iterdir():
        summary = json.loads((rd / "summary.json").read_text())["analysis"]
        ex = "squat" if "squat" in rd.name else "curl"
        d = decide(get_exercise(ex), load_records(rd), Config("M5", 3, 2))
        assert (d.change_attempt, d.confirmation_attempt) == (summary["first_change_attempt"],
                                                                summary["confirmation_attempt"])


def test_split_is_per_participant_and_stable(exp):
    m1 = X.assign_split(exp, 0.4, seed=7)
    labels = load_labels(exp / "labels")
    X.check_no_leakage(labels)
    assert set(m1.values()) == {"calibration", "test"}
    for L in labels:
        assert L["split"] == m1[L["participant_id"]]
    assert X.assign_split(exp, 0.4, seed=99) == m1        # existing assignment never moves
    L = labels[0]
    L["split"] = "test" if L["split"] == "calibration" else "calibration"
    save_label(exp / "labels", L)
    with pytest.raises(X.ExperimentError, match="both"):
        X.check_no_leakage(load_labels(exp / "labels"))


def test_full_workflow_on_synthetic_data(exp):
    paths = X.evaluate(exp, "all")
    m = json.loads(paths["json"].read_text())["groups"]["all"]
    assert m["repetition"]["exact_count_accuracy"] == 1.0 and m["repetition"]["f1"] == 1.0
    assert m["change_set_level"]["false_alarm_rate"] == 0.0 and m["change_set_level"]["recall"] == 1.0
    assert m["change_onset"]["onset_within_1_accuracy"] is not None
    for f in ("per_set", "summary_csv", "json", "markdown", "confusion", "onset"):
        assert paths[f].exists()

    with pytest.raises(X.ExperimentError, match="frozen"):
        X.test(exp)
    X.assign_split(exp, 0.4, seed=3)
    chosen = X.select(exp)
    assert chosen["chosen"]["key"] in {c.key for c in config_grid()}
    assert (exp / "reports" / "methods_calibration" / "comparison.csv").exists()
    with pytest.raises(X.ExperimentError, match="already exists"):
        X.select(exp)
    out = X.test(exp)
    assert out["frozen"]["json"].exists() and out["default_system"]["json"].exists()
    # changing calibration labels after freezing is detected
    cal = [L for L in load_labels(exp / "labels") if L["split"] == "calibration"][0]
    cal["notes"] = "edited later"
    save_label(exp / "labels", cal)
    with pytest.raises(X.ExperimentError, match="changed after"):
        X.test(exp)


def test_runner_analyses_a_video_file(tmp_path):
    from formcheck.research.runner import analyze_video
    frames, _ = generate(SyntheticConfig(exercise="squat"))
    video = tmp_path / "v.mp4"
    w = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), 30, (320, 240))
    for _ in frames:
        w.write(np.full((240, 320, 3), 200, np.uint8))
    w.release()

    class Fake:
        def __init__(self, **kw):
            self.i = 0
        def process(self, frame, ts):
            lm = frames[min(self.i, len(frames) - 1)][1]
            self.i += 1
            return lm
    a, paths = analyze_video(video, "squat", tmp_path / "out", pose_factory=lambda **kw: Fake())
    assert a.counted_reps == 12 and (tmp_path / "out" / "records.json").exists()
    meta = json.loads(paths["summary"].read_text())["meta"]
    assert meta["performance"]["frames_processed"] == len(frames)
