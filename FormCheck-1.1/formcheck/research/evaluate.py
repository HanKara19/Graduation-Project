"""Compare system results with manual labels and compute evaluation metrics.

Design rules (see EXPERIMENT_PROTOCOL.md):

* Repetition detection and change detection are evaluated separately.
* Set-level change classification ("did the technique change in this set?")
  is evaluated separately from the onset ("at which movement?").
* A set the system did not decide (too few reps, unstable baseline, unclear
  tracking) is an *abstention*: it is reported, never counted as a true
  negative. Sets labelled "uncertain" by the annotator are excluded from the
  change metrics and reported.
* A metric whose denominator is zero is ``None`` (shown as N/A), never 0.
"""

from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from statistics import mean
from typing import Dict, List, Optional, Sequence, Tuple

from .labels import derived

MIN_OVERLAP = 0.5  # overlap must cover at least half of BOTH intervals


@dataclass
class SystemSet:
    """What the system produced for one set (from its saved result folder)."""
    attempts: List[Dict]                 # {attempt_id, number, status, t_start, t_end}
    status: str                          # decided | abstain
    change: Optional[bool]
    change_attempt: Optional[int]
    confirmation_attempt: Optional[int]
    meta: Dict = field(default_factory=dict)
    coverage: Optional[float] = None     # share of movements the analysis could assess


def system_from_result(result_dir: Path) -> SystemSet:
    result_dir = Path(result_dir)
    summary = json.loads((result_dir / "summary.json").read_text(encoding="utf-8"))
    details = json.loads((result_dir / "details.json").read_text(encoding="utf-8"))
    a = summary["analysis"]
    attempts = [{"attempt_id": x["attempt_id"], "number": x["number"], "status": x["status"],
                 "t_start": x["t_start"], "t_end": x["t_end"], "role": x.get("role")}
                for x in details["attempts"]]
    if a.get("first_change_attempt") is not None:
        status, change = "decided", True
    elif a.get("status") != "ok" or a.get("possible_change_attempt") is not None:
        status, change = "abstain", None
    else:
        status, change = "decided", False
    assessed = [x for x in attempts if x.get("role") not in (None, "uncertain")]
    cov = len(assessed) / len(attempts) if attempts else None
    return SystemSet(attempts, status, change, a.get("first_change_attempt"), a.get("confirmation_attempt"),
                     summary.get("meta", {}), cov)


# ------------------------------------------------------------- matching
def _overlap(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    inter = max(0.0, min(a[1], b[1]) - max(a[0], b[0]))
    longer = max(a[1] - a[0], b[1] - b[0])
    return inter / longer if a[1] > a[0] and b[1] > b[0] else 0.0


def match_intervals(label_iv: Sequence[Tuple[float, float]], system_iv: Sequence[Tuple[float, float]]) -> Dict[int, int]:
    """One-to-one greedy matching (largest overlap first). Returns {label_idx: system_idx} (0-based)."""
    pairs = []
    for i, li in enumerate(label_iv):
        for j, si in enumerate(system_iv):
            o = _overlap(li, si)
            if o >= MIN_OVERLAP:
                inter = max(0.0, min(li[1], si[1]) - max(li[0], si[0]))
                union = max(li[1], si[1]) - min(li[0], si[0])
                pairs.append((o, inter / union if union > 0 else 0.0, i, j))  # tie-break: IoU
    pairs.sort(reverse=True)
    used_l, used_s, out = set(), set(), {}
    for o, iou, i, j in pairs:
        if i not in used_l and j not in used_s:
            out[i] = j
            used_l.add(i)
            used_s.add(j)
    return out


def map_attempt_to_label(label: Dict, system: SystemSet, attempt_id: Optional[int]) -> Optional[int]:
    """Movement number in the label that corresponds to a system movement."""
    if attempt_id is None:
        return None
    mv = label["movements"]
    sys_att = next((x for x in system.attempts if x["attempt_id"] == attempt_id), None)
    if sys_att is None or not mv:
        return None
    m = match_intervals([(x["start_s"], x["end_s"]) for x in mv],
                        [(x["t_start"], x["t_end"]) for x in system.attempts])
    inv = {j: i for i, j in m.items()}
    j = system.attempts.index(sys_att)
    if j in inv:
        return inv[j] + 1
    return None  # never substitute an unrelated labelled movement


# --------------------------------------------------------------- per set
def evaluate_set(label: Dict, system: SystemSet) -> Dict:
    d = derived(label)
    mv = label["movements"]
    complete_l = [(m["start_s"], m["end_s"]) for m in mv if m["kind"] == "complete"]
    counted_s = [x for x in system.attempts if x["status"] == "counted"]
    m = match_intervals(complete_l, [(x["t_start"], x["t_end"]) for x in counted_s])
    tp = len(m)
    row = {
        "label_id": label["label_id"], "participant_id": label["participant_id"],
        "exercise": label["exercise"], "scenario": label["scenario"], "split": label.get("split"),
        "label_reps": d["completed_reps"], "system_reps": len(counted_s),
        "count_error": len(counted_s) - d["completed_reps"],
        "rep_tp": tp, "missed_reps": d["completed_reps"] - tp, "extra_reps": len(counted_s) - tp,
        "label_change": d["change_present"], "label_uncertain": bool(label.get("uncertain")),
        "label_onset": label.get("observed_change_movement"),
        "system_status": system.status, "system_change": system.change,
        "system_onset": map_attempt_to_label(label, system, system.change_attempt),
        "system_confirmation": map_attempt_to_label(label, system, system.confirmation_attempt),
        "system_onset_attempt": system.change_attempt, "system_confirmation_attempt": system.confirmation_attempt,
    }
    row["onset_unmatched"] = system.change_attempt is not None and row["system_onset"] is None
    row["confirmation_unmatched"] = system.confirmation_attempt is not None and row["system_confirmation"] is None
    if row["label_change"] is True and system.change is True:
        row["onset_error"] = row["system_onset"] - row["label_onset"] if row["system_onset"] is not None and row["label_onset"] is not None else None
        row["confirmation_latency"] = (row["system_confirmation"] - row["label_onset"]
                                       if row["system_confirmation"] is not None and row["label_onset"] is not None else None)
    else:
        row["onset_error"] = row["confirmation_latency"] = None
    meta = system.meta or {}
    perf = meta.get("performance") or {}
    frames, valid = meta.get("frames"), meta.get("frames_with_body")
    row["valid_frame_ratio"] = (valid / frames) if frames else None
    row["analysis_coverage"] = system.coverage
    row["processed_fps"] = perf.get("average_processed_fps")
    row["processing_time_s"] = perf.get("processing_time_s")
    return row


# -------------------------------------------------------------- aggregate
def _ratio(num, den):
    return num / den if den else None


def _mean(vals):
    vals = [v for v in vals if v is not None and not (isinstance(v, float) and math.isnan(v))]
    return mean(vals) if vals else None


def summarize(rows: List[Dict]) -> Dict:
    n = len(rows)
    tp = sum(r["rep_tp"] for r in rows)
    fp = sum(r["extra_reps"] for r in rows)
    fn = sum(r["missed_reps"] for r in rows)
    prec, rec = _ratio(tp, tp + fp), _ratio(tp, tp + fn)
    f1 = _ratio(2 * tp, 2 * tp + fp + fn)
    eligible = [r for r in rows if not r["label_uncertain"]]
    decided = [r for r in eligible if r["system_status"] == "decided"]
    ctp = sum(r["label_change"] is True and r["system_change"] is True for r in decided)
    cfp = sum(r["label_change"] is False and r["system_change"] is True for r in decided)
    ctn = sum(r["label_change"] is False and r["system_change"] is False for r in decided)
    cfn = sum(r["label_change"] is True and r["system_change"] is False for r in decided)
    cprec, crec = _ratio(ctp, ctp + cfp), _ratio(ctp, ctp + cfn)
    cf1 = _ratio(2 * ctp, 2 * ctp + cfp + cfn) if cprec is not None and crec is not None else None
    positives = sum(r["label_change"] is True for r in eligible)
    negatives = sum(r["label_change"] is False for r in eligible)
    ap = positives - ctp - cfn
    an = negatives - cfp - ctn
    # Positive abstentions are missed detections for overall recall/F1;
    # negative abstentions are not TNs. Precision uses actual positive predictions.
    overall_recall = _ratio(ctp, positives)
    overall_f1 = _ratio(2 * ctp, 2 * ctp + cfp + cfn + ap)
    onset = [r["onset_error"] for r in eligible if r["onset_error"] is not None]
    return {
        "sets": n,
        "repetition": {
            "count_mae": _mean([abs(r["count_error"]) for r in rows]),
            "exact_count_accuracy": _ratio(sum(r["count_error"] == 0 for r in rows), n),
            "missed_reps": fn, "extra_reps": fp, "matched_reps": tp,
            "precision": prec, "recall": rec, "f1": f1,
        },
        "change_set_level": {
            "eligible_sets": len(eligible), "label_uncertain_sets": n - len(eligible),
            "decided_sets": len(decided), "abstained_sets": len(eligible) - len(decided),
            "decision_coverage": _ratio(len(decided), len(eligible)),
            "tp": ctp, "fp": cfp, "tn": ctn, "fn": cfn,
            "precision": cprec, "recall": crec, "f1": cf1,  # legacy selective aliases
            "selective_precision": cprec, "selective_recall": crec, "selective_f1": cf1,
            "overall_detection_precision": cprec, "overall_detection_recall": overall_recall,
            "overall_detection_f1": overall_f1, "positive_abstentions": ap, "negative_abstentions": an,
            "overall_false_alarm_rate": _ratio(cfp, negatives),
            "positive_sets": positives, "negative_sets": negatives,
            "false_alarm_rate": _ratio(cfp, cfp + ctn),
        },
        "change_onset": {
            "sets_with_onset": len(onset),
            "unmatched_onset_predictions": sum(bool(r.get("onset_unmatched")) for r in eligible),
            "unmatched_confirmation_predictions": sum(bool(r.get("confirmation_unmatched")) for r in eligible),
            "overall_onset_exact_accuracy": _ratio(sum(e == 0 for e in onset), positives),
            "overall_onset_within_1_accuracy": _ratio(sum(abs(e) <= 1 for e in onset), positives),
            "onset_mae_movements": _mean([abs(e) for e in onset]),
            "onset_exact_accuracy": _ratio(sum(e == 0 for e in onset), len(onset)),
            "onset_within_1_accuracy": _ratio(sum(abs(e) <= 1 for e in onset), len(onset)),
            "mean_confirmation_latency_movements": _mean([r["confirmation_latency"] for r in rows]),
        },
        "recording": {
            "valid_frame_ratio": _mean([r["valid_frame_ratio"] for r in rows]),
            "analysis_coverage": _mean([r["analysis_coverage"] for r in rows]),
            "average_processed_fps": _mean([r["processed_fps"] for r in rows]),
            "mean_processing_time_s": _mean([r["processing_time_s"] for r in rows]),
        },
    }


def summarize_groups(rows: List[Dict]) -> Dict[str, Dict]:
    out = {"all": summarize(rows)}
    for ex in ("squat", "curl"):
        out[ex] = summarize([r for r in rows if r["exercise"] == ex])
    return out


# ----------------------------------------------------------------- export
def fmt(v, pct=False, d=2) -> str:
    if v is None:
        return "N/A"
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, int):
        return str(v)
    return f"{100 * v:.1f}%" if pct else f"{v:.{d}f}"


TABLE_ROWS = [
    ("Sets", ("sets",), False),
    ("Repetition count MAE", ("repetition", "count_mae"), False),
    ("Exact count accuracy", ("repetition", "exact_count_accuracy"), True),
    ("Missed repetitions", ("repetition", "missed_reps"), False),
    ("Extra repetitions", ("repetition", "extra_reps"), False),
    ("Repetition precision", ("repetition", "precision"), True),
    ("Repetition recall", ("repetition", "recall"), True),
    ("Repetition F1", ("repetition", "f1"), True),
    ("Change: decided / eligible sets", None, False),
    ("Selective change precision", ("change_set_level", "precision"), True),
    ("Selective change recall", ("change_set_level", "recall"), True),
    ("Selective change F1", ("change_set_level", "f1"), True),
    ("Selective false alarm rate", ("change_set_level", "false_alarm_rate"), True),
    ("Overall detection recall", ("change_set_level", "overall_detection_recall"), True),
    ("Overall detection F1", ("change_set_level", "overall_detection_f1"), True),
    ("Decision coverage", ("change_set_level", "decision_coverage"), True),
    ("Positive abstentions", ("change_set_level", "positive_abstentions"), False),
    ("Negative abstentions", ("change_set_level", "negative_abstentions"), False),
    ("Overall onset accuracy (±1 movement)", ("change_onset", "overall_onset_within_1_accuracy"), True),
    ("Unmatched onset predictions", ("change_onset", "unmatched_onset_predictions"), False),
    ("Onset MAE (movements)", ("change_onset", "onset_mae_movements"), False),
    ("Onset accuracy (±1 movement)", ("change_onset", "onset_within_1_accuracy"), True),
    ("Confirmation latency (movements)", ("change_onset", "mean_confirmation_latency_movements"), False),
    ("Valid frame ratio", ("recording", "valid_frame_ratio"), True),
    ("Analysis coverage", ("recording", "analysis_coverage"), True),
    ("Average processed FPS", ("recording", "average_processed_fps"), False),
    ("Mean processing time (s)", ("recording", "mean_processing_time_s"), False),
]


def _get(d, path):
    for k in path:
        d = d.get(k) if isinstance(d, dict) else None
    return d


def table(groups: Dict[str, Dict]) -> List[List[str]]:
    cols = ["Metric"] + list(groups)
    rows = [cols]
    for name, path, pct in TABLE_ROWS:
        if path is None:
            rows.append([name] + [f"{g['change_set_level']['decided_sets']} / {g['change_set_level']['eligible_sets']}"
                                  for g in groups.values()])
        else:
            rows.append([name] + [fmt(_get(g, path), pct) for g in groups.values()])
    return rows


def markdown(rows: List[List[str]]) -> str:
    head = "| " + " | ".join(rows[0]) + " |\n|" + "|".join(["---"] * len(rows[0])) + "|\n"
    return head + "".join("| " + " | ".join(r) + " |\n" for r in rows[1:])


PER_SET_FIELDS = ["label_id", "participant_id", "exercise", "scenario", "split", "label_reps", "system_reps",
                  "count_error", "rep_tp", "missed_reps", "extra_reps", "label_uncertain", "label_change",
                  "system_status", "system_change", "label_onset", "system_onset", "onset_error",
                  "system_confirmation", "system_onset_attempt", "system_confirmation_attempt", "onset_unmatched", "confirmation_unmatched", "confirmation_latency", "valid_frame_ratio", "analysis_coverage",
                  "processed_fps", "processing_time_s"]


def export(rows: List[Dict], groups: Dict[str, Dict], out_dir: Path, title: str, note: str = "") -> Dict[str, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {}
    p = out_dir / "per_set.csv"
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=PER_SET_FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: ("N/A" if r.get(k) is None else r.get(k)) for k in PER_SET_FIELDS})
    paths["per_set"] = p
    t = table(groups)
    p = out_dir / "summary.csv"
    with p.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(t)
    paths["summary_csv"] = p
    p = out_dir / "metrics.json"
    p.write_text(json.dumps({"title": title, "note": note, "groups": groups, "per_set": rows}, indent=2,
                            default=lambda o: None), encoding="utf-8")
    paths["json"] = p
    p = out_dir / "summary.md"
    p.write_text(f"# {title}\n\n{note}\n\n" + markdown(t) +
                 "\nN/A = not computable (no eligible sets for this metric). Abstentions are never counted as "
                 "true negatives.\n", encoding="utf-8")
    paths["markdown"] = p
    paths.update(_charts(rows, groups, out_dir, title))
    return paths


def _charts(rows, groups, out_dir, title) -> Dict[str, Path]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    paths = {}
    # confusion matrices for set-level change classification
    fig, axes = plt.subplots(1, 3, figsize=(10, 3.3))
    for ax, (name, g) in zip(axes, groups.items()):
        c = g["change_set_level"]
        m = [[c["tp"], c["fn"]], [c["fp"], c["tn"]]]
        ax.imshow([[1, 0], [0, 1]], cmap="Greys", alpha=0.08)
        for i in range(2):
            for j in range(2):
                ax.text(j, i, str(m[i][j]), ha="center", va="center", fontsize=14)
        ax.set_xticks([0, 1], ["system: change", "system: no change"], fontsize=8)
        ax.set_yticks([0, 1], ["label: change", "label: no change"], fontsize=8)
        ax.set_title(f"{name} (abstained: {c['abstained_sets']})", fontsize=9)
    fig.suptitle(title + " - set-level change", fontsize=10)
    fig.tight_layout()
    p = out_dir / "change_confusion.png"
    fig.savefig(p, dpi=150)
    plt.close(fig)
    paths["confusion"] = p
    # onset error distribution
    errs = {ex: [r["onset_error"] for r in rows if r["exercise"] == ex and r["onset_error"] is not None]
            for ex in ("squat", "curl")}
    fig, ax = plt.subplots(figsize=(6, 3.2))
    if any(errs.values()):
        lo = min(min(v) for v in errs.values() if v)
        hi = max(max(v) for v in errs.values() if v)
        bins = [b - 0.5 for b in range(lo, hi + 2)]
        ax.hist([errs["squat"], errs["curl"]], bins=bins, label=["squat", "curl"], color=["#257de0", "#f47230"])
        ax.axvspan(-1.5, 1.5, color="#e7e7e7", zorder=0)
        ax.legend(frameon=False)
    else:
        ax.text(0.5, 0.5, "N/A - no correctly detected change onsets", ha="center", va="center",
                transform=ax.transAxes)
    ax.set_xlabel("onset error (system - label), movements")
    ax.set_ylabel("sets")
    ax.set_title("Change onset error (shaded: within ±1)", fontsize=10)
    fig.tight_layout()
    p = out_dir / "onset_error.png"
    fig.savefig(p, dpi=150)
    plt.close(fig)
    paths["onset"] = p
    return paths
