"""Movement/rep numbering must agree across live feedback, JSON, CSV, HTML and PDF."""

import csv
import json
import shutil
import subprocess

import pytest

from formcheck.exercises import get_exercise
from formcheck.numbering import movement_ref
from formcheck.session import Session
from formcheck.synthetic import SyntheticConfig, generate


def test_movement_ref_rules():
    assert movement_ref(10, 10) == "rep 10"
    assert movement_ref(10, 11) == "rep 10 (movement 11)"
    assert movement_ref(None, 9) == "movement 9 (not counted)"
    assert movement_ref(10, 11, "tr") == "10. tekrar (11. hareket)"
    assert movement_ref(None, 9, "tr") == "9. hareket (sayılmayan)"


def run_set(tmp_path, exercise, seed, partials=(), hide=None):
    spec = get_exercise(exercise)
    s = Session(spec)
    frames, _ = generate(SyntheticConfig(exercise=exercise, seed=seed, onset_rep=8,
                                         partial_before_rep=partials[0] if partials else None,
                                         dropout_prob=0.03))
    events = []
    for t, lm in frames:
        if hide and hide[0] < t < hide[1]:
            lm = {k: (v[0], v[1], 0.0) for k, v in lm.items()}
        events += [ev for _, ev in s.feed(t, lm)]
    n_live = len(events)
    analysis, paths = s.finish(tmp_path, {"source": "synthetic test"})
    events += [ev for _, ev in s.events[n_live:]]
    return analysis, paths, events


SCENARIOS = [("squat", 3, (5,), None), ("squat", 7, (9,), None), ("curl", 2, (4,), None),
             ("squat", 5, (), (13.0, 14.5)), ("curl", 11, (6,), (20.0, 21.2))]


@pytest.mark.parametrize("exercise,seed,partials,hide", SCENARIOS)
def test_numbering_is_identical_everywhere(tmp_path, exercise, seed, partials, hide):
    a, paths, events = run_set(tmp_path, exercise, seed, partials, hide)
    details = json.loads(paths["details"].read_text())
    summary = json.loads(paths["summary"].read_text())["analysis"]
    rows = list(csv.DictReader(open(paths["reps"], encoding="utf-8")))
    attempts = details["attempts"]

    # one contiguous movement numbering, identical in JSON and CSV
    assert [x["attempt_id"] for x in attempts] == list(range(1, len(attempts) + 1))
    assert [int(r["attempt_id"]) for r in rows] == [x["attempt_id"] for x in attempts]
    for r, x in zip(rows, attempts):
        assert (int(r["number"]) if r["number"] else None) == x["number"]
    # rep numbers count only complete movements, in order
    reps = [x["number"] for x in attempts if x["number"] is not None]
    assert reps == list(range(1, len(reps) + 1))
    by_attempt = {x["attempt_id"]: x["number"] for x in attempts}

    # live feedback: exactly one message per movement, same numbers
    assert [e.attempt for e in events] == [x["attempt_id"] for x in attempts]
    for e in events:
        assert e.rep == by_attempt[e.attempt]

    # change onset / confirmation agree between summary, details, live feedback
    assert summary["first_change_attempt"] == details["change_attempt"] == a.change_attempt
    assert summary["confirmation_attempt"] == details["confirmation_attempt"]
    if a.change_attempt is not None:
        assert summary["first_change_rep"] == by_attempt[a.change_attempt]
        assert summary["confirmation_rep"] == by_attempt[a.confirmation_attempt]
        first_live = next(e.attempt for e in events if e.kind in ("change", "partial_change"))
        assert first_live == a.confirmation_attempt
        # the same wording in English and Turkish reports
        en = paths["html"].read_text(encoding="utf-8")
        tr = paths["html_tr"].read_text(encoding="utf-8")
        assert movement_ref(a.change_rep, a.change_attempt) in en
        assert movement_ref(a.change_rep, a.change_attempt, "tr") in tr
        if shutil.which("pdftotext") and "pdf" in paths:
            text = subprocess.run(["pdftotext", str(paths["pdf"]), "-"], capture_output=True, text=True).stdout
            assert movement_ref(a.change_rep, a.change_attempt) in " ".join(text.split())


def test_uncounted_movement_shifts_numbers_visibly(tmp_path):
    a, paths, events = run_set(tmp_path, "squat", 3, (5,))
    nc = [e for e in events if e.kind == "not_counted"]
    assert nc and nc[0].rep is None and nc[0].attempt is not None
    if a.change_attempt is not None and a.change_attempt != a.change_rep:
        assert "(movement" in a.message


def test_live_text_names_movement_after_uncounted_movement(tmp_path):
    """Live text (CLI and API event text) uses the same rule as the reports."""
    a, paths, events = run_set(tmp_path, "curl", 2, (4,))
    counted = [e for e in events if e.rep is not None]
    assert all(e.attempt is not None for e in events)
    shifted = [e for e in counted if e.attempt != e.rep]
    assert shifted, "the partial movement should shift later movement numbers"
    for e in shifted:
        assert e.text.startswith(movement_ref(e.rep, e.attempt).capitalize() + ":")
    for e in counted:
        if e.attempt == e.rep:
            assert e.text.startswith(f"Rep {e.rep}")
            assert "(movement" not in e.text.split(":")[0]
    nc = [e for e in events if e.kind == "not_counted"]
    assert nc and all(e.text.startswith(f"Movement {e.attempt} (not counted)") for e in nc)
