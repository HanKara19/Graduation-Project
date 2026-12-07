"""Manual (ground-truth) labels for one recorded set.

The canonical format is one JSON file per set (``labels/<label_id>.json``).
CSV export/import uses two tables so the data opens in Excel or SPSS:

* ``sets.csv``      - one row per labelled set
* ``movements.csv`` - one row per labelled movement (start/end time, kind)

Every movement the person makes is listed in time order, complete or not.
Its position in that list is the *movement number* (1, 2, 3 ...), the same
numbering the app uses (``attempt_id``). Complete movements are also numbered
as reps. Change onset is labelled as a movement number.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import re
from pathlib import Path
from typing import Dict, Iterable, List, Optional

EXERCISES = ("squat", "curl")
SCENARIOS = {
    "S1": "Ordinary side view",
    "S2": "Reduced lighting",
    "S3": "Perspective change",
    "S4": "Partial cycle",
    "S5": "Briefly hidden body parts",
    "S6": "Repeated input",
    "S7": "Stable technique",
    "S8": "Gradual technique change",
    "S9": "Abrupt technique change",
    "S10": "Isolated deviation",
    "S11": "Consistent incorrect technique",
    "S12": "Insufficient baseline",
}
MOVEMENT_KINDS = ("complete", "partial")
CHANGE_METRICS = {
    "squat": ("depth", "range_of_motion", "trunk_lean", "tempo", "other"),
    "curl": ("peak_flexion", "extension", "range_of_motion", "elbow_drift", "body_swing", "tempo", "other"),
}
SPLITS = ("calibration", "test")
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_PID = re.compile(r"^P[0-9]{2,4}$")


class LabelError(ValueError):
    pass


def new_label(label_id: str, participant_id: str, exercise: str, scenario: str, video_file: str = "") -> Dict:
    now = dt.datetime.now().isoformat(timespec="seconds")
    return {
        "schema": 1, "label_id": label_id, "participant_id": participant_id, "exercise": exercise,
        "scenario": scenario, "video_file": video_file, "split": None,
        "movements": [],                 # [{"start_s":, "end_s":, "kind": complete|partial}]
        "tracking_interruptions": [],    # [{"start_s":, "end_s":}]
        "planned_change_movement": None, # from the protocol (what the participant was asked to do)
        "observed_change_movement": None,# what the annotator saw; None = no change
        "changed_metrics": [],
        "isolated_deviations": [],       # movement numbers
        "uncertain": False, "uncertain_reason": "",
        "annotator_id": "", "notes": "", "created": now, "updated": now,
    }


def derived(label: Dict) -> Dict:
    """Counts that follow from the labelled movements (never typed by hand)."""
    mv = label.get("movements") or []
    complete = [i for i, m in enumerate(mv, 1) if m.get("kind") == "complete"]
    rep_of = {mid: n for n, mid in enumerate(complete, 1)}
    return {
        "attempts": len(mv),
        "completed_reps": len(complete),
        "partial_movements": [i for i, m in enumerate(mv, 1) if m.get("kind") == "partial"],
        "rep_number_of_movement": rep_of,
        "change_present": None if label.get("uncertain") else label.get("observed_change_movement") is not None,
    }


def validate(label: Dict) -> Dict:
    """Raise LabelError with a readable message; return the cleaned label."""
    def need(cond, msg):
        if not cond:
            raise LabelError(msg)
    need(isinstance(label, dict), "Label must be an object.")
    need(_ID.match(str(label.get("label_id", ""))), "label_id: letters, digits, _ . - only (max 64).")
    need(_PID.match(str(label.get("participant_id", ""))),
         "participant_id must be anonymous, e.g. P01 or P007 (no names).")
    need(label.get("exercise") in EXERCISES, f"exercise must be one of {EXERCISES}.")
    need(label.get("scenario") in SCENARIOS, f"scenario must be one of {list(SCENARIOS)}.")
    need(label.get("split") in (None,) + SPLITS, "split must be calibration, test or empty.")
    mv = label.get("movements") or []
    last_end = -1.0
    for i, m in enumerate(mv, 1):
        need(m.get("kind") in MOVEMENT_KINDS, f"movement {i}: kind must be complete or partial.")
        s, e = m.get("start_s"), m.get("end_s")
        need(isinstance(s, (int, float)) and isinstance(e, (int, float)) and 0 <= s < e,
             f"movement {i}: start must be before end (seconds).")
        need(s >= last_end - 1e-6, f"movement {i}: movements must be in time order and not overlap.")
        last_end = e
    for i, g in enumerate(label.get("tracking_interruptions") or [], 1):
        need(isinstance(g.get("start_s"), (int, float)) and isinstance(g.get("end_s"), (int, float))
             and g["start_s"] < g["end_s"], f"interruption {i}: start must be before end.")
    n = len(mv)
    for key in ("planned_change_movement", "observed_change_movement"):
        v = label.get(key)
        need(v is None or (isinstance(v, int) and 1 <= v <= n), f"{key} must be a movement number 1..{n} or empty.")
    for v in label.get("isolated_deviations") or []:
        need(isinstance(v, int) and 1 <= v <= n, f"isolated deviation {v} is not a movement number 1..{n}.")
    allowed = CHANGE_METRICS[label["exercise"]]
    for m in label.get("changed_metrics") or []:
        need(m in allowed, f"changed metric '{m}' not in {allowed}.")
    need(isinstance(label.get("uncertain", False), bool), "uncertain must be true/false.")
    return label


# ------------------------------------------------------------------ JSON I/O
def label_path(labels_dir: Path, label_id: str) -> Path:
    if not _ID.match(label_id):
        raise LabelError("invalid label_id")
    return Path(labels_dir) / f"{label_id}.json"


def save_label(labels_dir: Path, label: Dict) -> Path:
    validate(label)
    label["updated"] = dt.datetime.now().isoformat(timespec="seconds")
    Path(labels_dir).mkdir(parents=True, exist_ok=True)
    path = label_path(labels_dir, label["label_id"])
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(label, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
    return path


def load_labels(labels_dir: Path) -> List[Dict]:
    out = []
    for p in sorted(Path(labels_dir).glob("*.json")):
        out.append(validate(json.loads(p.read_text(encoding="utf-8"))))
    return out


# ------------------------------------------------------------------- CSV I/O
SET_FIELDS = ["label_id", "participant_id", "exercise", "scenario", "video_file", "split",
              "completed_reps", "attempts", "partial_movements", "planned_change_movement",
              "observed_change_movement", "changed_metrics", "isolated_deviations",
              "tracking_interruptions", "uncertain", "uncertain_reason", "annotator_id", "notes"]
MOVEMENT_FIELDS = ["label_id", "movement", "rep", "kind", "start_s", "end_s"]


def _join(values: Iterable) -> str:
    return ";".join(str(v) for v in values)


def export_csv(labels: List[Dict], out_dir: Path) -> Dict[str, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    sets_p, mov_p = out_dir / "sets.csv", out_dir / "movements.csv"
    with sets_p.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=SET_FIELDS)
        w.writeheader()
        for lab in labels:
            d = derived(lab)
            w.writerow({**{k: lab.get(k, "") for k in SET_FIELDS},
                        "completed_reps": d["completed_reps"], "attempts": d["attempts"],
                        "partial_movements": _join(d["partial_movements"]),
                        "changed_metrics": _join(lab.get("changed_metrics") or []),
                        "isolated_deviations": _join(lab.get("isolated_deviations") or []),
                        "tracking_interruptions": _join(f"{g['start_s']}-{g['end_s']}"
                                                        for g in lab.get("tracking_interruptions") or []),
                        "split": lab.get("split") or "",
                        "planned_change_movement": lab.get("planned_change_movement") or "",
                        "observed_change_movement": lab.get("observed_change_movement") or "",
                        "uncertain": "yes" if lab.get("uncertain") else "no"})
    with mov_p.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=MOVEMENT_FIELDS)
        w.writeheader()
        for lab in labels:
            reps = derived(lab)["rep_number_of_movement"]
            for i, m in enumerate(lab.get("movements") or [], 1):
                w.writerow({"label_id": lab["label_id"], "movement": i, "rep": reps.get(i, ""),
                            "kind": m["kind"], "start_s": m["start_s"], "end_s": m["end_s"]})
    return {"sets": sets_p, "movements": mov_p}


def import_csv(sets_csv: Path, movements_csv: Path) -> List[Dict]:
    def ints(s):
        return [int(x) for x in str(s).split(";") if x.strip()]
    movements: Dict[str, List[Dict]] = {}
    with Path(movements_csv).open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            movements.setdefault(row["label_id"], []).append(
                (int(row["movement"]), {"start_s": float(row["start_s"]), "end_s": float(row["end_s"]), "kind": row["kind"]}))
    labels = []
    with Path(sets_csv).open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            lab = new_label(row["label_id"], row["participant_id"], row["exercise"], row["scenario"], row.get("video_file", ""))
            lab["split"] = row.get("split") or None
            lab["movements"] = [m for _, m in sorted(movements.get(row["label_id"], []), key=lambda x: x[0])]
            lab["planned_change_movement"] = int(row["planned_change_movement"]) if row.get("planned_change_movement") else None
            lab["observed_change_movement"] = int(row["observed_change_movement"]) if row.get("observed_change_movement") else None
            lab["changed_metrics"] = [m for m in str(row.get("changed_metrics", "")).split(";") if m]
            lab["isolated_deviations"] = ints(row.get("isolated_deviations", ""))
            gaps = []
            for g in str(row.get("tracking_interruptions", "")).split(";"):
                if g.strip():
                    a, b = g.split("-")
                    gaps.append({"start_s": float(a), "end_s": float(b)})
            lab["tracking_interruptions"] = gaps
            lab["uncertain"] = str(row.get("uncertain", "")).strip().lower() in ("yes", "true", "1", "evet")
            lab["uncertain_reason"] = row.get("uncertain_reason", "")
            lab["annotator_id"] = row.get("annotator_id", "")
            lab["notes"] = row.get("notes", "")
            labels.append(validate(lab))
    return labels
