"""Data-based threshold suggestions for the basic technique checks (FormCheck 1.4).

Uses sets labelled good / bad (e.g. the Mendeley dataset, see research/ml.py for the
labels.csv workflow). For every check (RuleSpec) the set's typical value is the median of
its counted reps; a threshold is searched that separates good sets (pass) from bad sets
(fail) with the best *balanced accuracy* (mean of the pass rate of good sets and the fail
rate of bad sets). The search keeps the check's direction (<= or >=).

A suggestion is only made when it is clearly useful and stable:
* balanced accuracy >= MIN_BALANCED and at least MIN_GAIN better than the current threshold;
* leave-one-subject-out: the threshold chosen without each person, tested on that person,
  keeps a held-out balanced accuracy >= MIN_BALANCED (no person is in their own test data).

Labels describe a whole video, and a "bad" video may be bad for a reason a given check does
not measure; a check that does not separate the labels is reported as such, not tuned.

    python -m formcheck calibrate --results results --labels labels.csv -e squat
    python -m formcheck calibrate ... --apply      # writes models/calibration_squat.json
"""
from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import numpy as np

from ..analysis import metric_reliable
from ..exercises import get_exercise
from .ml import read_labels, sessions
from .records import load_records

MIN_BALANCED = 0.65
MIN_GAIN = 0.05
MIN_SETS_PER_CLASS = 3


def set_values(results: Path, labels_csv: Path, exercise: str):
    """[(set label 0 good / 1 bad, subject, {rule key: median rep value})]"""
    spec = get_exercise(exercise)
    labels = read_labels(labels_csv)
    out = []
    for r in sessions(results, exercise):
        lab = labels.get(r["folder"]) or labels.get(r["source"])
        if lab is None:
            continue
        reps = [x for x in load_records(r["dir"]) if x.counted and x.quality_ok]
        vals = {}
        for rule in spec.rules:
            v = [x.metrics[rule.metric] for x in reps if metric_reliable(x, rule.metric)]
            v = [a for a in v if math.isfinite(a)]
            if v:
                vals[rule.key] = float(np.median(v))
        if vals:
            out.append((1 if lab["label"] == "bad" else 0, lab["subject"], vals))
    return out


def balanced(passes: Sequence[bool], labels: Sequence[int]) -> Optional[float]:
    good = [p for p, y in zip(passes, labels) if y == 0]
    bad = [p for p, y in zip(passes, labels) if y == 1]
    if not good or not bad:
        return None
    return 0.5 * (sum(good) / len(good) + sum(not p for p in bad) / len(bad))


def _passes(values, op, thr):
    return [v <= thr if op == "<=" else v >= thr for v in values]


def best_threshold(values, labels, op) -> Optional[Dict]:
    """Threshold (midpoint between neighbouring values) with the best balanced accuracy."""
    xs = sorted(set(values))
    if len(xs) < 2:
        return None
    cands = [(a + b) / 2 for a, b in zip(xs, xs[1:])]
    best = None
    for thr in cands:
        b = balanced(_passes(values, op, thr), labels)
        if b is not None and (best is None or b > best["balanced"] + 1e-12):
            best = {"threshold": round(thr, 1), "balanced": round(b, 3)}
    return best


def calibrate(results: Path, labels_csv: Path, exercise: str) -> Dict:
    spec = get_exercise(exercise)
    data = set_values(results, labels_csv, exercise)
    report = {"exercise": exercise, "created": dt.datetime.now().isoformat(timespec="seconds"),
              "sets": len(data), "good": sum(1 for y, _, _ in data if y == 0), "bad": sum(1 for y, _, _ in data if y == 1),
              "subjects": len({s for _, s, _ in data if s}), "rules": []}
    for rule in spec.rules:
        rows = [(y, s, v[rule.key]) for y, s, v in data if rule.key in v]
        ys, subs, vals = [r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows]
        entry = {"rule": rule.key, "metric": rule.metric, "op": rule.op, "current": rule.threshold,
                 "sets": len(rows), "good_median": None, "bad_median": None, "current_balanced": None,
                 "suggested": None, "suggested_balanced": None, "loso_balanced": None, "decision": "too_few_sets"}
        good_v = [v for v, y in zip(vals, ys) if y == 0]
        bad_v = [v for v, y in zip(vals, ys) if y == 1]
        if good_v:
            entry["good_median"] = round(float(np.median(good_v)), 1)
        if bad_v:
            entry["bad_median"] = round(float(np.median(bad_v)), 1)
        if len(good_v) < MIN_SETS_PER_CLASS or len(bad_v) < MIN_SETS_PER_CLASS:
            report["rules"].append(entry)
            continue
        cur = balanced(_passes(vals, rule.op, rule.threshold), ys)
        entry["current_balanced"] = None if cur is None else round(cur, 3)
        best = best_threshold(vals, ys, rule.op)
        if best is None:
            entry["decision"] = "no_separation"
            report["rules"].append(entry)
            continue
        entry["suggested"], entry["suggested_balanced"] = best["threshold"], best["balanced"]
        # leave-one-subject-out: choose without the person, test on the person
        people = sorted({s for s in subs if s})
        if len(people) >= 3 and all(subs):
            held_pass, held_y = [], []
            for p in people:
                tr = [i for i, s in enumerate(subs) if s != p]
                te = [i for i, s in enumerate(subs) if s == p]
                b = best_threshold([vals[i] for i in tr], [ys[i] for i in tr], rule.op)
                if b is None:
                    continue
                held_pass += _passes([vals[i] for i in te], rule.op, b["threshold"])
                held_y += [ys[i] for i in te]
            loso = balanced(held_pass, held_y)
            entry["loso_balanced"] = None if loso is None else round(loso, 3)
        else:
            loso = None
        useful = best["balanced"] >= MIN_BALANCED and (cur is None or best["balanced"] >= cur + MIN_GAIN)
        stable = loso is not None and loso >= MIN_BALANCED
        entry["decision"] = ("suggest" if useful and stable else
                             "keep_current" if cur is not None and cur >= best["balanced"] - MIN_GAIN else
                             "unstable" if useful and not stable else "no_separation")
        report["rules"].append(entry)
    return report


def format_report(r: Dict) -> str:
    pct = lambda v: "n/a" if v is None else f"{100 * v:.0f} %"
    lines = [f"FormCheck threshold calibration - {r['exercise']} ({r['created']})",
             f"Labelled sets: {r['sets']} (good {r['good']}, bad {r['bad']}), subjects with ids: {r['subjects']}",
             "Per check: current threshold -> suggestion (balanced accuracy; leave-one-subject-out)", ""]
    words = {"suggest": "SUGGEST", "keep_current": "keep current", "unstable": "not stable across people - keep current",
             "no_separation": "labels not separated by this check - keep current", "too_few_sets": f"fewer than {MIN_SETS_PER_CLASS} good and bad sets - keep current"}
    for e in r["rules"]:
        lines.append(f"{e['rule']:<14} {e['metric']} {e['op']} {e['current']:g} (balanced {pct(e['current_balanced'])})"
                     f" | median good {e['good_median']}, bad {e['bad_median']}"
                     + (f" | best {e['op']} {e['suggested']:g} ({pct(e['suggested_balanced'])}; held-out {pct(e['loso_balanced'])})" if e["suggested"] is not None else "")
                     + f" -> {words[e['decision']]}")
    lines += ["", "Suggestions are applied only with --apply; a check whose labels it cannot separate keeps its current value."]
    return "\n".join(lines) + "\n"


def plot(r: Dict, data, out_png: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    rules = r["rules"]
    fig, axes = plt.subplots(1, len(rules), figsize=(3.2 * len(rules), 3.0), squeeze=False)
    for ax, e in zip(axes[0], rules):
        good = [v[e["rule"]] for y, _, v in data if y == 0 and e["rule"] in v]
        bad = [v[e["rule"]] for y, _, v in data if y == 1 and e["rule"] in v]
        ax.scatter(good, [0] * len(good), color="#1a7f37", label="good", alpha=.8)
        ax.scatter(bad, [1] * len(bad), color="#c0362c", label="bad", alpha=.8)
        ax.axvline(e["current"], color="#555", linestyle="--", linewidth=1, label="current")
        if e["suggested"] is not None:
            ax.axvline(e["suggested"], color="#2f5fe3", linewidth=1.5, label="best")
        ax.set_yticks([0, 1]); ax.set_yticklabels(["good", "bad"]); ax.set_ylim(-0.6, 1.6)
        ax.set_title(f"{e['rule']} ({e['op']})", fontsize=9); ax.tick_params(labelsize=8)
    axes[0][0].legend(fontsize=7, loc="upper left")
    fig.tight_layout(); fig.savefig(out_png, dpi=120); plt.close(fig)


def run(results: Path, labels_csv: Path, exercise: str, out_dir: Path, apply: bool = False) -> Dict:
    r = calibrate(results, labels_csv, exercise)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"calibration_report_{exercise}.json").write_text(json.dumps(r, indent=2), encoding="utf-8")
    (out_dir / f"calibration_report_{exercise}.txt").write_text(format_report(r), encoding="utf-8")
    try:
        plot(r, set_values(results, labels_csv, exercise), out_dir / f"calibration_{exercise}.png")
    except Exception:   # a chart must never stop the calibration
        pass
    if apply:
        chosen = {e["rule"]: e["suggested"] for e in r["rules"] if e["decision"] == "suggest"}
        (out_dir / f"calibration_{exercise}.json").write_text(json.dumps(
            {"exercise": exercise, "created": r["created"], "sets": r["sets"], "thresholds": chosen}, indent=2), encoding="utf-8")
        r["applied"] = chosen
    return r
