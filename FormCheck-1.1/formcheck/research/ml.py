"""Experimental machine-learning form classifier (FormCheck 1.2).

Learns "good" vs "bad" form for a whole set from the measurements FormCheck already
makes (per-rep metrics and basic checks), using labelled videos such as the
Mendeley "Multi-View Raw Video Dataset of Seven Fitness Exercises with Good/Bad Form
Labels" (CC BY 4.0). It is a research add-on: it never changes the consistency
decision, and its result is shown only on the Research page, marked experimental.

Steps (see README, section 7):
    python -m formcheck batch --input-dir videos/curl_side -e curl --out results
    python -m formcheck ml labels --results results --out labels.csv     # review the guesses!
    python -m formcheck ml train  --results results --labels labels.csv -e curl
    python -m formcheck ml predict --model models/ml_curl.json --session results/<folder>

Model: standardised features + L2-regularised logistic regression (numpy only).
Evaluation: leave-one-subject-out when the labels give at least 3 subjects (no
person in both training and test data), otherwise stratified 5-fold. The report
always shows the majority-class accuracy next to the model, because a small,
unbalanced dataset can look good by always predicting the larger class.
"""
from __future__ import annotations

import csv
import json
import math
import re
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..analysis import metric_reliable
from ..exercises import get_exercise
from .records import RECORDS_FILE, load_records

LABEL_WORDS = {"good": ("good", "correct", "proper", "right"), "bad": ("bad", "incorrect", "wrong", "improper", "error")}
SUBJECT_RE = re.compile(r"(?:^|[^a-z])(?:s|sub|subject|p|participant|person|user|id)[ _-]?(\d{1,4})(?=$|[^0-9])", re.I)
MIN_REPS = 2


# ------------------------------------------------------------------ features
def feature_names(exercise: str) -> List[str]:
    spec = get_exercise(exercise)
    names = []
    for m in spec.metrics:
        names += [f"{m.key}_median", f"{m.key}_iqr"]
    names += [f"fail_{r.key}" for r in spec.rules]
    names += ["missing_ratio"]
    return names


def session_features(result_dir: Path, exercise: str) -> Optional[List[float]]:
    """One feature vector per set, or None when fewer than MIN_REPS counted reps were measured."""
    spec = get_exercise(exercise)
    reps = [r for r in load_records(Path(result_dir)) if r.counted and r.quality_ok]
    if len(reps) < MIN_REPS:
        return None
    out: List[float] = []
    for m in spec.metrics:
        vals = np.array([r.metrics.get(m.key, math.nan) for r in reps if metric_reliable(r, m.key)], float)
        vals = vals[np.isfinite(vals)]
        if vals.size == 0:
            out += [math.nan, math.nan]
        else:
            out += [float(np.median(vals)), float(np.percentile(vals, 75) - np.percentile(vals, 25))]
    for rule in spec.rules:
        checked = [rule.check(r.metrics.get(rule.metric, math.nan)) for r in reps if metric_reliable(r, rule.metric)]
        checked = [c for c in checked if c is not None]
        out.append(sum(1 for c in checked if c is False) / len(checked) if checked else math.nan)
    out.append(float(np.mean([r.missing_ratio for r in reps])))
    return out


# ------------------------------------------------------------------ sessions and labels
def sessions(results: Path, exercise: Optional[str] = None) -> List[Dict]:
    rows = []
    for d in sorted(Path(results).iterdir()) if Path(results).is_dir() else []:
        try:
            if not (d / RECORDS_FILE).is_file():
                continue
            meta = json.loads((d / "summary.json").read_text(encoding="utf-8"))["meta"]
        except (OSError, ValueError, KeyError):
            continue
        parts = d.name.split("_")
        ex = parts[1] if len(parts) > 1 and parts[1] in ("squat", "curl", "pushup") else None
        if exercise and ex != exercise:
            continue
        rows.append({"dir": d, "folder": d.name, "exercise": ex, "source": str(meta.get("source", "")),
                     "source_path": str(meta.get("source_path", meta.get("source", "")))})
    return rows


def guess_label(text: str) -> Tuple[Optional[str], Optional[str]]:
    """(good|bad|None, subject id|None) from a file name or path; to be reviewed by a person."""
    low = text.lower()
    tokens = re.split(r"[^a-z]+", low)
    label = None
    for lab, words in LABEL_WORDS.items():
        if any(w in tokens for w in words):
            label = lab if label is None else None   # both words present: ambiguous
            if label is None:
                break
    m = SUBJECT_RE.search(low)
    return label, (m.group(1).lstrip("0") or "0") if m else None


def write_label_template(results: Path, out_csv: Path, exercise: Optional[str] = None) -> int:
    rows = sessions(results, exercise)
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["folder", "source", "exercise", "label", "subject"])
        for r in rows:
            label, subject = guess_label(r["source_path"] or r["source"])
            w.writerow([r["folder"], r["source"], r["exercise"] or "", label or "", subject or ""])
    return len(rows)


def read_labels(path: Path) -> Dict[str, Dict]:
    out = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            label = (row.get("label") or "").strip().lower()
            if label not in ("good", "bad"):
                continue
            key = (row.get("folder") or "").strip() or (row.get("source") or "").strip()
            out[key] = {"label": label, "subject": (row.get("subject") or "").strip() or None,
                        "source": (row.get("source") or "").strip()}
    return out


def dataset(results: Path, labels_csv: Path, exercise: str):
    labels = read_labels(labels_csv)
    X, y, groups, names, skipped = [], [], [], [], []
    for r in sessions(results, exercise):
        lab = labels.get(r["folder"]) or labels.get(r["source"])
        if lab is None:
            continue
        f = session_features(r["dir"], exercise)
        if f is None:
            skipped.append(r["folder"])
            continue
        X.append(f)
        y.append(1 if lab["label"] == "bad" else 0)
        groups.append(lab["subject"])
        names.append(r["folder"])
    return np.array(X, float), np.array(y, int), groups, names, skipped


# ------------------------------------------------------------------ model
class Logistic:
    """Standardised features + L2 logistic regression. Missing values -> training mean."""

    def __init__(self, l2: float = 1.0, steps: int = 3000, lr: float = 0.1):
        self.l2, self.steps, self.lr = l2, steps, lr

    def fit(self, X, y):
        X = np.asarray(X, float)
        self.mean = np.nanmean(np.where(np.isfinite(X), X, np.nan), axis=0)
        self.mean = np.where(np.isfinite(self.mean), self.mean, 0.0)
        Z = self._fill(X)
        self.std = Z.std(axis=0)
        self.std[self.std < 1e-9] = 1.0
        Z = (Z - self.mean) / self.std
        n, d = Z.shape
        self.w, self.b = np.zeros(d), 0.0
        pos = max(1, int(y.sum()))
        neg = max(1, n - pos)
        weights = np.where(y == 1, n / (2 * pos), n / (2 * neg))   # balanced classes
        for _ in range(self.steps):
            p = 1 / (1 + np.exp(-(Z @ self.w + self.b)))
            g = weights * (p - y)
            self.w -= self.lr * (Z.T @ g / n + self.l2 * self.w / n)
            self.b -= self.lr * g.mean()
        return self

    def _fill(self, X):
        X = np.asarray(X, float).copy()
        bad = ~np.isfinite(X)
        X[bad] = np.take(self.mean, np.nonzero(bad)[1])
        return X

    def proba(self, X):
        Z = (self._fill(X) - self.mean) / self.std
        return 1 / (1 + np.exp(-(Z @ self.w + self.b)))

    def to_dict(self, names):
        return {"features": names, "mean": self.mean.tolist(), "std": self.std.tolist(),
                "weights": self.w.tolist(), "bias": float(self.b), "l2": self.l2}

    @classmethod
    def from_dict(cls, d):
        m = cls(l2=d.get("l2", 1.0))
        m.mean, m.std = np.array(d["mean"], float), np.array(d["std"], float)
        m.w, m.b = np.array(d["weights"], float), float(d["bias"])
        return m


def _folds(y, groups, k=5, seed=2026):
    subjects = sorted({g for g in groups if g})
    if len(subjects) >= 3 and all(groups):
        return "leave-one-subject-out", [[i for i, g in enumerate(groups) if g == s] for s in subjects]
    rng = np.random.default_rng(seed)
    folds = [[] for _ in range(k)]
    for cls in (0, 1):
        idx = [i for i, v in enumerate(y) if v == cls]
        rng.shuffle(idx)
        for j, i in enumerate(idx):
            folds[j % k].append(i)
    return f"stratified {k}-fold (no subject ids)", [f for f in folds if f]


def _scores(y, pred):
    tp = int(((pred == 1) & (y == 1)).sum()); tn = int(((pred == 0) & (y == 0)).sum())
    fp = int(((pred == 1) & (y == 0)).sum()); fn = int(((pred == 0) & (y == 1)).sum())
    prec = tp / (tp + fp) if tp + fp else None
    rec = tp / (tp + fn) if tp + fn else None
    f1 = 2 * prec * rec / (prec + rec) if prec and rec else (0.0 if prec is not None and rec is not None else None)
    return {"accuracy": (tp + tn) / len(y) if len(y) else None, "precision_bad": prec, "recall_bad": rec,
            "f1_bad": f1, "confusion": {"tp_bad": tp, "fn_bad": fn, "fp_bad": fp, "tn_good": tn}}


def train(results: Path, labels_csv: Path, exercise: str, out_model: Path) -> Dict:
    X, y, groups, names, skipped = dataset(results, labels_csv, exercise)
    fnames = feature_names(exercise)
    if len(y) < 6 or len(set(y.tolist())) < 2:
        raise ValueError(f"Need at least 6 labelled sets with both labels; found {len(y)} "
                         f"(good {int((y == 0).sum())}, bad {int((y == 1).sum())}).")
    scheme, folds = _folds(y, groups)
    pred = np.full(len(y), -1)
    for test in folds:
        train_idx = [i for i in range(len(y)) if i not in set(test)]
        if len(set(y[train_idx].tolist())) < 2:
            continue
        m = Logistic().fit(X[train_idx], y[train_idx])
        pred[test] = (m.proba(X[test]) >= 0.5).astype(int)
    ok = pred >= 0
    cv = _scores(y[ok], pred[ok])
    majority = max(int((y == 0).sum()), int((y == 1).sum())) / len(y)
    final = Logistic().fit(X, y)
    order = np.argsort(-np.abs(final.w))
    report = {"exercise": exercise, "sets": int(len(y)), "good": int((y == 0).sum()), "bad": int((y == 1).sum()),
              "subjects": len({g for g in groups if g}), "skipped_too_few_reps": skipped,
              "evaluation": scheme, "evaluated_sets": int(ok.sum()), "cv": cv, "majority_class_accuracy": majority,
              "top_features": [{"feature": fnames[i], "weight": round(float(final.w[i]), 3)} for i in order[:6]],
              "note": "Experimental. Labels are per video, not per repetition. Not used for the consistency decision."}
    out_model = Path(out_model)
    out_model.parent.mkdir(parents=True, exist_ok=True)
    out_model.write_text(json.dumps({"model": final.to_dict(fnames), "report": report}, indent=2), encoding="utf-8")
    out_model.with_suffix(".txt").write_text(format_report(report), encoding="utf-8")
    return report


def format_report(r: Dict) -> str:
    cv = r["cv"]
    pct = lambda v: "n/a" if v is None else f"{100 * v:.1f} %"
    lines = [f"FormCheck experimental ML classifier - {r['exercise']}",
             f"Sets: {r['sets']} (good {r['good']}, bad {r['bad']}), subjects with ids: {r['subjects']}",
             f"Evaluation: {r['evaluation']} on {r['evaluated_sets']} sets",
             f"Accuracy {pct(cv['accuracy'])} (always predicting the larger class: {pct(r['majority_class_accuracy'])})",
             f"'Bad form' precision {pct(cv['precision_bad'])}, recall {pct(cv['recall_bad'])}, F1 {pct(cv['f1_bad'])}",
             "Confusion: " + ", ".join(f"{k} {v}" for k, v in cv["confusion"].items()),
             "Most influential features: " + ", ".join(f"{x['feature']} ({x['weight']:+.2f})" for x in r["top_features"]),
             f"Skipped (fewer than {MIN_REPS} counted reps): {len(r['skipped_too_few_reps'])}",
             r["note"]]
    return "\n".join(lines) + "\n"


def predict(model_path: Path, session_dir: Path) -> Optional[Dict]:
    data = json.loads(Path(model_path).read_text(encoding="utf-8"))
    ex = data["report"]["exercise"]
    f = session_features(Path(session_dir), ex)
    if f is None:
        return None
    m = Logistic.from_dict(data["model"])
    return {"p_bad": round(float(m.proba(np.array([f]))[0]), 3), "exercise": ex,
            "sets": data["report"]["sets"], "cv_accuracy": data["report"]["cv"]["accuracy"],
            "majority_class_accuracy": data["report"]["majority_class_accuracy"],
            "evaluation": data["report"]["evaluation"]}
