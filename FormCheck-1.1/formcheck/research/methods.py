"""Decision methods compared in the experiment (offline, on saved records).

All methods read the same saved movement records (records.json), so any
difference in results comes only from the decision rule:

  M1  fixed      New fixed-rule violation after a measured pass.
                 Non-personal proxy, excluded from selection.
  M2  median_tol Personal median of the first N usable reps + the fixed minimum
                 tolerance of each metric (no MAD scaling).
  M3  median_mad Personal median + tolerance max(3 x 1.4826 x MAD, minimum),
                 decided on a single movement (persistence = 1).
  M4  mad_persist M3 + the same metric must deviate on P consecutive movements.
  M5  system     The current system: M4 + movement-curve (RMSE) detector.

M2-M5 call the app's own ``analyze_session``; M5 with the identical settings
reproduces the app's saved decision (verified by a test).
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

from ..analysis import analyze_session, metric_reliable
from ..exercises import ExerciseSpec

METHODS = {
    "M1": "Fixed-rule transition (non-personal proxy; not eligible for selection)",
    "M2": "Personal median + fixed tolerance",
    "M3": "Personal median + MAD",
    "M4": "Personal median + MAD + persistence",
    "M5": "Personal median + MAD + persistence + movement-curve RMSE (current system)",
}


@dataclass(frozen=True)
class Config:
    method: str
    baseline: Optional[int]  # None for M1 (no personal baseline)
    persistence: int

    @property
    def key(self) -> str:
        b = "-" if self.baseline is None else str(self.baseline)
        return f"{self.method}_b{b}_p{self.persistence}"

    def to_dict(self) -> Dict:
        return {"key": self.key, "method": self.method, "method_name": METHODS[self.method],
                "baseline": self.baseline, "persistence": self.persistence}


def config_grid(baselines=(3, 5), persistences=(1, 2, 3)) -> List[Config]:
    grid = [Config("M1", None, p) for p in persistences]
    for b in baselines:
        grid += [Config("M2", b, p) for p in persistences]
        grid.append(Config("M3", b, 1))
        grid += [Config("M4", b, p) for p in persistences if p > 1]
        grid += [Config("M5", b, p) for p in persistences]
    return grid


@dataclass
class Decision:
    status: str                     # decided | abstain
    change: Optional[bool]          # None when abstaining
    change_attempt: Optional[int]
    confirmation_attempt: Optional[int]
    reason: str = ""
    coverage: Optional[float] = None


def _without_curves(reps):
    out = copy.deepcopy(list(reps))
    for r in out:
        r.curve = []
    return out


def _from_analysis(a) -> Decision:
    vs = a.attempt_verdicts
    coverage = sum(v.role != "uncertain" for v in vs) / len(vs) if vs else None
    if a.change_attempt is not None:
        return Decision("decided", True, a.change_attempt, a.confirmation_attempt, coverage=coverage)
    if a.status != "ok" or a.possible_change_attempt is not None:
        return Decision("abstain", None, None, None, a.status, coverage)
    return Decision("decided", False, None, None, coverage=coverage)


def _fixed(spec: ExerciseSpec, reps, persistence: int) -> Decision:
    """M1 proxy: a new fixed-rule violation following a measured pass.

    Initial persistent violations are not personal change. Unknown/partial
    attempts break persistence; this proxy is excluded from model selection.
    """
    if persistence < 1:
        raise ValueError("persistence must be positive")
    passed = set()
    timeline = []
    for r in reps:
        checks = {rule.key: rule.check(r.metrics[rule.metric]) for rule in spec.rules
                  if r.counted and r.quality_ok and metric_reliable(r, rule.metric)}
        if len(checks) != len(spec.rules) or not checks:
            timeline.append(None)
            continue
        timeline.append({key for key, ok in checks.items() if ok is False and key in passed})
        passed.update(key for key, ok in checks.items() if ok is True)
    coverage = sum(v is not None for v in timeline) / len(timeline) if timeline else None
    for i, keys in enumerate(timeline):
        if not keys:
            continue
        window = timeline[i:i+persistence]
        common = set(keys)
        for w in window[1:]:
            common &= w if w is not None else set()
        if common and len(window) == persistence:
            return Decision("decided", True, i+1, i+persistence, coverage=coverage)
        if common:
            return Decision("abstain", None, None, None, "unconfirmed", coverage)
    if not any(v is not None for v in timeline) or any(v is None for v in timeline):
        return Decision("abstain", None, None, None, "uncertain", coverage)
    return Decision("decided", False, None, None, coverage=coverage)


def decide(spec: ExerciseSpec, reps: Sequence, cfg: Config) -> Decision:
    if cfg.method == "M1":
        return _fixed(spec, reps, cfg.persistence)
    if cfg.method == "M2":
        a = analyze_session(spec, _without_curves(reps), cfg.baseline, cfg.persistence, k=0.0, fixed_tolerance=True)
    elif cfg.method in ("M3", "M4"):
        a = analyze_session(spec, _without_curves(reps), cfg.baseline, cfg.persistence)
    elif cfg.method == "M5":
        a = analyze_session(spec, copy.deepcopy(list(reps)), cfg.baseline, cfg.persistence)
    else:
        raise ValueError(cfg.method)
    return _from_analysis(a)
