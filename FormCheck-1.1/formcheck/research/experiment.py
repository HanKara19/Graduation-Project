"""Experiment folder workflow: split -> run -> evaluate -> compare -> select -> test.

    EXP/
      videos/            recordings (not part of the code; keep private)
      labels/            one manual label JSON per set (blind annotation)
      results/<label>/   system output for each labelled video
      reports/           evaluation tables, CSV, JSON and charts
      split.json         participant -> calibration | test
      frozen_config.json configuration chosen on the calibration split

Rules enforced here (see EXPERIMENT_PROTOCOL.md):
* splits are made per participant, so one person's sets never appear in both;
* the decision configuration is chosen on the calibration split only and is
  frozen (with a fingerprint of the calibration labels) before the test split
  is evaluated; ``test`` refuses to run without a frozen configuration;
* nothing here tunes thresholds automatically - the grid only compares the
  predefined methods and settings.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import random
from pathlib import Path
from typing import Callable, Dict, List, Optional

from ..exercises import get_exercise
from .evaluate import SystemSet, evaluate_set, export, summarize_groups, system_from_result, table, markdown, fmt
from .labels import LabelError, load_labels, save_label
from .methods import METHODS, Config, config_grid, decide
from .records import load_records

DEFAULT_CONFIG = Config("M5", 3, 2)   # the app's current settings


class ExperimentError(RuntimeError):
    pass


def init(exp: Path) -> Path:
    exp = Path(exp)
    for sub in ("videos", "labels", "results", "reports"):
        (exp / sub).mkdir(parents=True, exist_ok=True)
    readme = exp / "README.txt"
    if not readme.exists():
        readme.write_text(
            "Experiment folder created by formcheck.\n"
            "videos/  put recordings here (anonymous file names, e.g. P01_squat_S8_1.mp4)\n"
            "labels/  created by the annotation tool: python -m formcheck lab --dir <this folder>\n"
            "Then: python -m formcheck experiment split|run|evaluate|compare|select|test <this folder>\n",
            encoding="utf-8")
    return exp


# ----------------------------------------------------------------- split
def check_no_leakage(labels: List[Dict]) -> None:
    where: Dict[str, set] = {}
    for lab in labels:
        if lab.get("split"):
            where.setdefault(lab["participant_id"], set()).add(lab["split"])
    mixed = sorted(p for p, s in where.items() if len(s) > 1)
    if mixed:
        raise ExperimentError(f"Participants in both calibration and test: {', '.join(mixed)}")


def assign_split(exp: Path, test_share: float = 0.4, seed: int = 2026) -> Dict[str, str]:
    """Randomly assign whole participants to calibration or test (reproducible with the seed)."""
    if not 0 < test_share < 1:
        raise ExperimentError("test_share must be between 0 and 1")
    if (Path(exp) / "frozen_config.json").exists():
        raise ExperimentError("Cannot change the split after freezing.")
    labels = load_labels(Path(exp) / "labels")
    people = sorted({lab["participant_id"] for lab in labels})
    if len(people) < 2:
        raise ExperimentError("At least two participants are needed for a participant-level split.")
    split_file = Path(exp) / "split.json"
    if split_file.exists():
        mapping = json.loads(split_file.read_text(encoding="utf-8"))["participants"]
        new = [p for p in people if p not in mapping]
        for p in new:  # late participants go to the test split; existing assignments never move
            mapping[p] = "test"
    else:
        rnd = random.Random(seed)
        order = people[:]
        rnd.shuffle(order)
        n_test = max(1, min(len(people) - 1, math.ceil(test_share * len(people))))
        mapping = {p: ("test" if i < n_test else "calibration") for i, p in enumerate(order)}
    for lab in labels:
        lab["split"] = mapping[lab["participant_id"]]
        save_label(Path(exp) / "labels", lab)
    check_no_leakage(labels)
    split_file.write_text(json.dumps({"seed": seed, "test_share": test_share, "participants": mapping,
                                      "created": dt.datetime.now().isoformat(timespec="seconds")}, indent=2),
                          encoding="utf-8")
    return mapping


def _labels(exp: Path, split: str) -> List[Dict]:
    labels = load_labels(Path(exp) / "labels")
    check_no_leakage(labels)
    sf = Path(exp) / "split.json"
    if sf.exists():
        mapping = json.loads(sf.read_text(encoding="utf-8"))["participants"]
        if any(mapping.get(lab["participant_id"]) != lab.get("split") or not lab.get("split") for lab in labels):
            raise ExperimentError("Labels do not match the participant split.")
    if split in ("calibration", "test"):
        labels = [lab for lab in labels if lab.get("split") == split]
    return labels


# ------------------------------------------------------------------- run
def run_system(exp: Path, model: str = "full", baseline: int = 3, persistence: int = 2,
               analyze: Optional[Callable] = None, force: bool = False) -> List[str]:
    """Run the app's analysis on every labelled video (needs MediaPipe)."""
    from .runner import analyze_video
    analyze = analyze or analyze_video
    exp = Path(exp)
    if (exp / "frozen_config.json").exists():
        raise ExperimentError("Cannot regenerate results after freezing.")
    done = []
    for lab in load_labels(exp / "labels"):
        out = exp / "results" / lab["label_id"]
        if (out / "summary.json").exists() and not force:
            continue
        video = exp / "videos" / lab["video_file"]
        if not lab["video_file"] or not video.is_file():
            raise ExperimentError(f"{lab['label_id']}: video not found: {video}")
        analyze(video, lab["exercise"], out, model=model, baseline=baseline, persistence=persistence)
        done.append(lab["label_id"])
    return done


def _pairs(exp: Path, labels: List[Dict]):
    out, missing = [], []
    for lab in labels:
        rd = Path(exp) / "results" / lab["label_id"]
        if (rd / "summary.json").exists():
            out.append((lab, rd))
        else:
            missing.append(lab["label_id"])
    return out, missing


# --------------------------------------------------------------- evaluate
def evaluate(exp: Path, split: str = "all", out_name: Optional[str] = None) -> Dict[str, Path]:
    labels = _labels(exp, split)
    if split == "test" or any(lab.get("split") == "test" for lab in labels):
        raise ExperimentError("Independent results require experiment test with a frozen configuration.")
    pairs, missing = _pairs(exp, labels)
    if split == "all" and any(system_from_result(rd).meta.get("source") != "synthetic" for _, rd in pairs):
        raise ExperimentError("Assign participant splits and evaluate calibration only.")
    if not pairs:
        raise ExperimentError("No labelled set has a system result yet (run `experiment run` first).")
    rows = [evaluate_set(lab, system_from_result(rd)) for lab, rd in pairs]
    groups = summarize_groups(rows)
    note = (f"Split: {split}. Sets evaluated: {len(rows)}. Sets without a system result: {len(missing)}"
            + (f" ({', '.join(missing)})" if missing else "") + ". System settings as saved in each result.")
    return export(rows, groups, Path(exp) / "reports" / (out_name or f"evaluation_{split}"),
                  "System evaluation", note)


# ----------------------------------------------------------- method grid
def _method_rows(exp: Path, pairs, cfg: Config) -> List[Dict]:
    rows = []
    for lab, rd in pairs:
        spec = get_exercise(lab["exercise"])
        base = system_from_result(rd)
        dec = decide(spec, load_records(rd), cfg)
        sysset = SystemSet(base.attempts, dec.status, dec.change, dec.change_attempt, dec.confirmation_attempt,
                           base.meta, dec.coverage)
        rows.append(evaluate_set(lab, sysset))
    return rows


def compare(exp: Path, split: str = "calibration", grid: Optional[List[Config]] = None) -> Dict:
    if split != "calibration":
        raise ExperimentError("Method comparison is restricted to calibration; use experiment test for the frozen configuration.")
    labels = _labels(exp, split)
    pairs, missing = _pairs(exp, labels)
    pairs = [(lab, rd) for lab, rd in pairs if (rd / "records.json").exists()]
    if not pairs or len(pairs) != len(labels):
        raise ExperimentError("All calibration sets need saved results and records.json before comparison.")
    results = {}
    for cfg in grid or config_grid():
        rows = _method_rows(exp, pairs, cfg)
        results[cfg.key] = {"config": cfg.to_dict(), "groups": summarize_groups(rows), "per_set": rows}
    out = Path(exp) / "reports" / f"methods_{split}"
    out.mkdir(parents=True, exist_ok=True)
    _write_comparison(results, out, split, len(pairs))
    return results


COMPARE_COLS = [("Overall detection F1", ("change_set_level", "overall_detection_f1"), True),
                ("Overall detection recall", ("change_set_level", "overall_detection_recall"), True),
                ("Decision coverage", ("change_set_level", "decision_coverage"), True),
                ("Analysis coverage", ("recording", "analysis_coverage"), True),
                ("Selective F1", ("change_set_level", "selective_f1"), True),
                ("Selective precision", ("change_set_level", "precision"), True),
                ("Selective recall", ("change_set_level", "recall"), True),
                ("Selective false alarm rate", ("change_set_level", "false_alarm_rate"), True),
                ("Decided / eligible", None, False),
                ("Overall onset ±1", ("change_onset", "overall_onset_within_1_accuracy"), True),
                ("Onset MAE", ("change_onset", "onset_mae_movements"), False),
                ("Confirm. latency", ("change_onset", "mean_confirmation_latency_movements"), False)]


def _get(d, path):
    for k in path:
        d = d.get(k) if isinstance(d, dict) else None
    return d


def _write_comparison(results: Dict, out: Path, split: str, n_sets: int) -> None:
    import csv
    head = ["Config", "Method", "Baseline", "Persistence", "Exercise"] + [c[0] for c in COMPARE_COLS]
    rows = [head]
    for key, r in results.items():
        c = r["config"]
        for ex in ("all", "squat", "curl"):
            g = r["groups"][ex]
            vals = []
            for name, path, pct in COMPARE_COLS:
                if path is None:
                    cs = g["change_set_level"]
                    vals.append(f"{cs['decided_sets']} / {cs['eligible_sets']}")
                else:
                    vals.append(fmt(_get(g, path), pct))
            rows.append([key, c["method"], "-" if c["baseline"] is None else str(c["baseline"]),
                         str(c["persistence"]), ex] + vals)
    with (out / "comparison.csv").open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)
    (out / "comparison.json").write_text(json.dumps(results, indent=2, default=lambda o: None), encoding="utf-8")
    legend = "\n".join(f"- **{k}**: {v}" for k, v in METHODS.items())
    (out / "comparison.md").write_text(
        f"# Method comparison - {split} split ({n_sets} sets)\n\n{legend}\n\n" + markdown(rows) +
        "\nN/A = not computable. Abstentions are not counted as true negatives.\n", encoding="utf-8")
    _comparison_chart(results, out / "comparison.png", split)


def _comparison_chart(results: Dict, path: Path, split: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    keys = list(results)
    f1 = [results[k]["groups"]["all"]["change_set_level"]["overall_detection_f1"] for k in keys]
    on = [results[k]["groups"]["all"]["change_onset"]["overall_onset_within_1_accuracy"] for k in keys]
    fig, ax = plt.subplots(figsize=(max(7, 0.42 * len(keys)), 3.6))
    x = range(len(keys))
    ax.bar([i - 0.2 for i in x], [v if v is not None else 0 for v in f1], 0.4, label="overall detection F1", color="#257de0")
    ax.bar([i + 0.2 for i in x], [v if v is not None else 0 for v in on], 0.4, label="overall onset ±1 accuracy", color="#f47230")
    for i, (a, b) in enumerate(zip(f1, on)):
        if a is None:
            ax.text(i - 0.2, 0.02, "N/A", rotation=90, ha="center", fontsize=7)
        if b is None:
            ax.text(i + 0.2, 0.02, "N/A", rotation=90, ha="center", fontsize=7)
    ax.set_xticks(list(x), keys, rotation=60, fontsize=7)
    ax.set_ylim(0, 1)
    ax.legend(frameon=False, fontsize=8)
    ax.set_title(f"Method comparison ({split} split, all exercises)", fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


# --------------------------------------------------------- select / test
def _fingerprint(labels: List[Dict]) -> str:
    h = hashlib.sha256()
    for lab in sorted(labels, key=lambda x: x["label_id"]):
        h.update(json.dumps(lab, sort_keys=True, default=str).encode())
    return h.hexdigest()[:16]


def _sha(path: Path) -> Optional[str]:
    if not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _integrity(exp: Path, labels: List[Dict]) -> Dict:
    exp = Path(exp)
    files = {"split.json": _sha(exp / "split.json")}
    for lab in labels:
        rd = exp / "results" / lab["label_id"]
        for name in ("summary.json", "details.json", "records.json"):
            path = rd / name
            digest = _sha(path)
            if digest is None:
                raise ExperimentError(f"Missing required result: {path}")
            files[str(path.relative_to(exp))] = digest
        video = exp / "videos" / lab["video_file"]
        digest = _sha(video)
        if digest is None and system_from_result(rd).meta.get("source") != "synthetic":
            raise ExperimentError(f"Missing recording: {video}")
        files[str(video.relative_to(exp))] = digest
    package = Path(__file__).resolve().parents[1]
    source = {str(p.relative_to(package)): _sha(p) for p in sorted(package.rglob("*.py"))}
    for name in ("requirements.txt", "requirements-lock.txt"):
        source[name] = _sha(package.parent / name)
    return {"labels": _fingerprint(labels), "inputs": files, "source": source}


def _score(groups: Dict) -> tuple:
    g = groups["all"]
    c = g["change_set_level"]
    def v(x):
        return -1.0 if x is None else x
    f1, coverage = c["overall_detection_f1"], c["decision_coverage"]
    joint = f1 * coverage if f1 is not None and coverage is not None else -1.0
    return (joint, v(f1), v(g["change_onset"]["overall_onset_within_1_accuracy"]),
            v(coverage), -c["overall_false_alarm_rate"] if c["overall_false_alarm_rate"] is not None else -2.0)


def select(exp: Path) -> Dict:
    """Choose one configuration on the calibration split and freeze it."""
    exp = Path(exp)
    frozen = exp / "frozen_config.json"
    if frozen.exists():
        raise ExperimentError("frozen_config.json already exists. Delete it deliberately to re-select "
                              "(only before the test split has been evaluated).")
    cal = _labels(exp, "calibration")
    if not cal:
        raise ExperimentError("No calibration labels. Run `experiment split` first.")
    all_labels = _labels(exp, "all")
    if any(lab.get("split") not in ("calibration", "test") for lab in all_labels) or not any(lab.get("split") == "test" for lab in all_labels):
        raise ExperimentError("Assign both participant splits before selection.")
    manifest = _integrity(exp, all_labels)
    results = compare(exp, "calibration")
    order = [k for k in results if results[k]["config"]["method"] != "M1"]
    if not order:
        raise ExperimentError("No personal decision configuration available.")
    best = max(order, key=lambda k: (_score(results[k]["groups"]), -order.index(k)))
    data = {"chosen": results[best]["config"], "criteria": [
                "1. highest overall detection F1 × decision coverage (calibration only; M1 excluded)",
                "2. highest overall detection F1", "3. highest overall onset accuracy within ±1 movement",
                "4. highest decision coverage", "5. lowest overall false alarm rate",
                "6. earlier configuration in the predefined grid"],
            "calibration_sets": len(cal), "calibration_fingerprint": _fingerprint(cal), "integrity": manifest,
            "calibration_scores": results[best]["groups"]["all"],
            "frozen": dt.datetime.now().isoformat(timespec="seconds")}
    frozen.write_text(json.dumps(data, indent=2, default=lambda o: None), encoding="utf-8")
    return data


def test(exp: Path) -> Dict[str, Path]:
    """Evaluate the frozen configuration (and the default system) on the test split."""
    exp = Path(exp)
    frozen = exp / "frozen_config.json"
    if not frozen.exists():
        raise ExperimentError("No frozen configuration. Run `experiment select` on the calibration split first.")
    data = json.loads(frozen.read_text(encoding="utf-8"))
    cal = _labels(exp, "calibration")
    if _fingerprint(cal) != data["calibration_fingerprint"]:
        raise ExperimentError("Calibration labels changed after the configuration was frozen.")
    if data.get("integrity") != _integrity(exp, _labels(exp, "all")):
        raise ExperimentError("Experiment inputs or software changed after freezing.")
    test_labels = _labels(exp, "test")
    if not test_labels:
        raise ExperimentError("No test labels.")
    pairs, missing = _pairs(exp, test_labels)
    pairs = [(lab, rd) for lab, rd in pairs if (rd / "records.json").exists()]
    if len(pairs) != len(test_labels):
        raise ExperimentError("All independent test records are required.")
    c = data["chosen"]
    chosen = Config(c["method"], c["baseline"], c["persistence"])
    out = {}
    for cfg, name in ((chosen, "frozen"), (DEFAULT_CONFIG, "default_system")):
        rows = _method_rows(exp, pairs, cfg)
        out[name] = export(rows, summarize_groups(rows), exp / "reports" / f"test_{name}",
                           f"Test split - {name.replace('_', ' ')} ({cfg.key})",
                           f"Configuration frozen on {data['frozen']} from {data['calibration_sets']} calibration sets. "
                           f"Test sets: {len(rows)}; missing results: {len(missing)}.")
    return out
