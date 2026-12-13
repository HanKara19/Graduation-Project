"""Personal baseline, deviation detection and basic technique rules.

Two separate questions are answered for every counted repetition:

1. Consistency - is this repetition clearly different from the user's own
   first reliable repetitions (personal baseline)?
2. Basic technique checks - does it pass a few simple, camera-measurable
   rules? (A user can repeat an incorrect movement very consistently, so
   consistency alone does not mean correct technique.)

The first change is only *confirmed* when the same metric deviates on
``persistence`` consecutive usable repetitions, so a single tracking glitch
does not trigger a confirmed warning (midterm report, 4.1.7). Missing or excluded movements break the confirmation chain.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from .numbering import movement_ref
from .exercises import ExerciseSpec, MetricSpec
from .reps import RepRecord
from .insights import baseline_quality, pattern_reference, pattern_difference

MAD_TO_SD = 1.4826


@dataclass
class BaselineStat:
    metric: str
    median: float
    robust_sd: float
    threshold: float

    def to_dict(self):
        return {k: (round(v, 3) if isinstance(v, float) and math.isfinite(v) else v) for k, v in self.__dict__.items()}


@dataclass
class Deviation:
    metric: str
    label: str
    unit: str
    value: float
    baseline: float
    delta: float
    threshold: float
    phrase: str = ""

    def to_dict(self) -> Dict:
        return {"metric": self.metric, "label": self.label, "unit": self.unit, "phrase": self.phrase,
                "value": round(self.value, 2), "baseline": round(self.baseline, 2), "delta": round(self.delta, 2)}

    def text(self) -> str:
        sign = "+" if self.delta >= 0 else ""
        return (f"{self.label}: {self.value:.1f} {self.unit} vs baseline {self.baseline:.1f} {self.unit} "
                f"({sign}{self.delta:.1f})")


@dataclass
class RepVerdict:
    number: Optional[int]
    role: str  # baseline | compared | uncertain
    deviations: List[Deviation] = field(default_factory=list)
    rule_failures: List[str] = field(default_factory=list)
    confirmed_change: bool = False
    confirmed_signatures: set = field(default_factory=set)
    attempt_id: Optional[int] = None

    @property
    def deviating(self) -> bool:
        return bool(self.deviations)


@dataclass
class SessionAnalysis:
    exercise: str
    status: str  # ok | no_baseline | no_reps
    message: str
    counted_reps: int
    left_out: int
    baseline_reps: List[int]
    baseline: Dict[str, BaselineStat]
    verdicts: List[RepVerdict]
    change_rep: Optional[int]
    change_metrics: List[str]
    possible_change_rep: Optional[int]
    isolated_reps: List[int]
    baseline_rule_warnings: List[str]
    change_details: List[Dict] = field(default_factory=list)
    baseline_rule_keys: List[str] = field(default_factory=list)
    rule_summary: Dict[str, List[int]] = field(default_factory=dict)  # rule key -> reps failing it
    rule_unknown: Dict[str, List[int]] = field(default_factory=dict)
    confirmation_rep: Optional[int] = None
    change_attempt: Optional[int] = None
    confirmation_attempt: Optional[int] = None
    possible_change_attempt: Optional[int] = None
    attempt_verdicts: List[RepVerdict] = field(default_factory=list)

    baseline_quality: Dict = field(default_factory=dict)
    pattern_model: Optional[Dict] = None
    warmup_reps: List[int] = field(default_factory=list)

    def attempt_verdict(self, attempt_id: int):
        return next((v for v in self.attempt_verdicts if v.attempt_id == attempt_id), None)

    def verdict(self, number: int) -> Optional[RepVerdict]:
        for v in self.verdicts:
            if v.number == number:
                return v
        return None

    def to_dict(self) -> Dict:
        return {
            "exercise": self.exercise,
            "status": self.status,
            "message": self.message,
            "counted_reps": self.counted_reps,
            "left_out_movements": self.left_out,
            "baseline_reps": self.baseline_reps,
            "warmup_reps": self.warmup_reps,
            "baseline_quality": self.baseline_quality,
            "pattern_model": self.pattern_model,
            "baseline": {k: v.to_dict() for k, v in self.baseline.items()},
            "first_change_rep": self.change_rep,
            "confirmation_rep": self.confirmation_rep,
            "first_change_attempt": self.change_attempt,
            "confirmation_attempt": self.confirmation_attempt,
            "possible_change_attempt": self.possible_change_attempt,
            "rule_unknown": self.rule_unknown,
            "first_change_metrics": self.change_metrics,
            "possible_change_rep": self.possible_change_rep,
            "isolated_deviation_reps": self.isolated_reps,
            "baseline_rule_warnings": self.baseline_rule_warnings,
            "baseline_rule_keys": self.baseline_rule_keys,
            "change_details": self.change_details,
            "rule_summary": self.rule_summary,
            "reps": [
                {
                    "number": v.number,
                    "attempt_id": v.attempt_id,
                    "role": v.role,
                    "deviations": [d.text() for d in v.deviations],
                    "rule_failures": v.rule_failures,
                    "confirmed_change": v.confirmed_change,
                    "confirmed_metrics": sorted({k for k, _ in v.confirmed_signatures}),
                }
                for v in self.attempt_verdicts
            ],
        }


def build_baseline(spec: ExerciseSpec, reps: Sequence[RepRecord], k: float = 3.0, fixed_tolerance: bool = False) -> Dict[str, BaselineStat]:
    out: Dict[str, BaselineStat] = {}
    for m in spec.metrics:
        vals = np.array([r.metrics.get(m.key, math.nan) if metric_reliable(r, m.key) else math.nan for r in reps], float)
        vals = vals[np.isfinite(vals)]
        if vals.size != len(reps) or vals.size == 0:
            continue
        med = float(np.median(vals))
        rsd = float(np.median(np.abs(vals - med)) * MAD_TO_SD)
        thr = m.min_tolerance if fixed_tolerance else max(k * rsd, m.min_tolerance, m.rel_tolerance * abs(med))
        out[m.key] = BaselineStat(m.key, med, rsd, thr)
    return out


def deviations_for(spec: ExerciseSpec, rep: RepRecord, baseline: Dict[str, BaselineStat],
                   primary_only: bool = True) -> List[Deviation]:
    devs: List[Deviation] = []
    for m in spec.metrics:
        if primary_only and not m.primary:
            continue
        b = baseline.get(m.key)
        v = rep.metrics.get(m.key, math.nan)
        if b is None or not metric_reliable(rep, m.key):
            continue
        delta = v - b.median
        worse = (
            (m.direction == "higher_worse" and delta > 0)
            or (m.direction == "lower_worse" and delta < 0)
            or m.direction == "both"
        )
        if worse and abs(delta) > b.threshold:
            devs.append(Deviation(m.key, m.label, m.unit, v, b.median, delta, b.threshold, m.phrase(delta)))
    return devs


def rule_failures_keyed(spec: ExerciseSpec, rep: RepRecord) -> List[Tuple[str, str]]:
    fails = []
    for rule in spec.rules:
        ok = rule.check(rep.metrics.get(rule.metric, math.nan)) if metric_reliable(rep, rule.metric) else None
        if ok is False:
            fails.append((rule.key, rule.fail_text))
    return fails


def rule_failures_for(spec: ExerciseSpec, rep: RepRecord) -> List[str]:
    return [t for _, t in rule_failures_keyed(spec, rep)]


def metric_reliable(rep: RepRecord, key: str) -> bool:
    return (math.isfinite(rep.metrics.get(key, math.nan))
            and rep.metric_coverage.get(key, 1.0) >= 0.75)


def usable_partial(spec: ExerciseSpec, rep: RepRecord) -> bool:
    # A completed but shallow cycle is evidence about movement range, not a
    # counted repetition; do not infer tempo or other form changes from it.
    key = spec.primary_metric
    return (rep.status == "incomplete" and rep.quality_ok and metric_reliable(rep, key)
            and rep.metrics.get("duration_s", 0) >= spec.thresholds.min_duration_s)


def usable_rep(spec: ExerciseSpec, rep: RepRecord) -> bool:
    """Conservative eligibility: all primary per-rep metrics must be finite."""
    return rep.counted and rep.quality_ok and all(
        metric_reliable(rep, m.key) for m in spec.metrics if m.primary
    )


def signature(devs: Sequence[Deviation]) -> set:
    return {(d.metric, 1 if d.delta > 0 else -1) for d in devs}


def rule_results(spec, reps):
    failed, unknown = {}, {}
    for r in reps:
        for rule in spec.rules:
            result = rule.check(r.metrics.get(rule.metric, math.nan)) if r.quality_ok and metric_reliable(r, rule.metric) else None
            if result is False:
                failed.setdefault(rule.key, []).append(r.number)
            elif result is None:
                unknown.setdefault(rule.key, []).append(r.number)
    return failed, unknown


def analyze_session(spec: ExerciseSpec, reps: Sequence[RepRecord], baseline_reps: int = 3,
                    persistence: int = 2, k: float = 3.0, fixed_tolerance: bool = False,
                    warmup: int = 0) -> SessionAnalysis:
    """``warmup`` (v0.9.2): the first N usable reps are warm-up reps. They are
    measured and checked but neither form the starting form nor are compared,
    because the first repetitions of a set vary most (start-up effects). The
    default 0 keeps the v0.9.1 behaviour; the app and the CLI use 1."""
    if baseline_reps < 1 or persistence < 1 or warmup < 0:
        raise ValueError("baseline_reps and persistence must be positive, warmup must not be negative")
    counted = [r for r in reps if r.counted]
    left_out = len(reps) - len(counted)
    usable = [r for r in counted if usable_rep(spec, r)]
    failed, unknown = rule_results(spec, counted)
    warm = usable[:warmup]
    warm_ids = {id(r) for r in warm}
    base = usable[warmup:warmup + baseline_reps]
    quality = baseline_quality(spec, base, baseline_reps)
    baseline = build_baseline(spec, base, k=k, fixed_tolerance=fixed_tolerance) if quality["status"] == "ready" else {}
    pattern = pattern_reference(base, k) if baseline else None
    base_ids = {id(r) for r in base} if baseline else set()
    last_base_attempt = max((i for i, r in enumerate(reps, 1) if id(r) in base_ids), default=0)
    verdicts, attempts, timeline = [], [], []
    for attempt_id, r in enumerate(reps, 1):
        fails = rule_failures_for(spec, r) if r.quality_ok and (r.counted or usable_partial(spec, r)) else []
        if id(r) in warm_ids:
            v = RepVerdict(r.number, "warmup", rule_failures=fails)
        elif id(r) in base_ids:
            v = RepVerdict(r.number, "baseline", rule_failures=fails)
        elif baseline and usable_rep(spec, r):
            devs = deviations_for(spec, r, baseline)
            if pattern:
                rmse = pattern_difference(r.curve, pattern['curve'])['rmse_deg']
                if rmse is not None and rmse - pattern['median'] > pattern['tolerance']:
                    delta = rmse - pattern['median']
                    devs.append(Deviation('pattern_rmse_deg', 'Movement pattern RMSE', 'deg', rmse,
                                          pattern['median'], delta, pattern['tolerance'],
                                          f'movement pattern RMSE exceeds baseline by {delta:.1f} degrees'))
                elif rmse is None and not devs:
                    v = RepVerdict(r.number, 'uncertain', rule_failures=fails)
                    v.attempt_id = attempt_id
                    attempts.append(v)
                    verdicts.append(v)
                    timeline.append(None)
                    continue
            v = RepVerdict(r.number, "compared", devs, fails)
        elif baseline and base and attempt_id > last_base_attempt and usable_partial(spec, r):
            # Only the primary depth/flexion measurement is interpreted for partial cycles.
            key = spec.primary_metric
            v = RepVerdict(None, "partial", [d for d in deviations_for(spec, r, baseline) if d.metric == key], fails)
        else:
            v = RepVerdict(r.number, "uncertain", rule_failures=fails)
        v.attempt_id = attempt_id
        attempts.append(v)
        if r.counted:
            verdicts.append(v)
        timeline.append(v if v.role in ("compared", "partial") else None)
    change_rep = confirmation_rep = change_attempt = confirmation_attempt = possible = possible_attempt = None
    isolated = []
    change_metrics, change_details = [], []
    for i, v in enumerate(timeline):
        if v is None or not v.deviating:
            continue
        window = timeline[i:i+persistence]
        common = signature(v.deviations)
        for w in window[1:]:
            common &= signature(w.deviations) if w is not None else set()
        if len(window) == persistence and common:
            if change_attempt is None:
                change_rep, confirmation_rep = v.number, window[-1].number
                change_attempt, confirmation_attempt = v.attempt_id, window[-1].attempt_id
                matched = [d for d in v.deviations if (d.metric, 1 if d.delta > 0 else -1) in common]
                change_metrics = [d.label for d in matched]
                change_details = [d.to_dict() for d in matched]
            for w in window:
                w.confirmed_change = True
                w.confirmed_signatures.update(common)
        elif len(window) < persistence and common:
            if possible_attempt is None:
                possible, possible_attempt = v.number, v.attempt_id
        elif v.number is not None:
            isolated.append(v.number)
    isolated = [n for n in isolated if not any(v.number == n and v.confirmed_change for v in verdicts)]
    if change_attempt is not None:
        possible = possible_attempt = None
    base_rule_warn = sorted({f for v in verdicts if v.role == "baseline" for f in v.rule_failures})
    base_rule_keys = sorted({key for r in base if id(r) in base_ids for key, _ in rule_failures_keyed(spec, r)})
    # Abstain only when a movement AFTER the reference could not be assessed (it
    # might hide a change). v0.8 abstained whenever any movement was left out,
    # even a partial movement that was measured and compared, so a set with one
    # shallow attempt could never be called "no change" (found with the v0.9
    # benchmark's "decided" column).
    uncertain = any(v.role == "uncertain" for v in attempts if v.attempt_id > last_base_attempt)
    if not counted:
        status, msg = "no_reps", "No complete repetition was detected - unable to assess."
    elif quality["status"] == "unstable":
        status, msg = "no_baseline", "Initial reference movements vary too much. Start a new set; no change decision was made."
    elif not baseline or not any(v is not None for v in timeline):
        status = "no_baseline"
        msg = f"Only {len(usable)} usable repetitions; a baseline and at least one comparable movement are needed."
    elif change_attempt is not None:
        status = "ok"
        what = ", ".join(d["phrase"] for d in change_details)
        msg = (f"Clear change from {movement_ref(change_rep, change_attempt)}: {what} compared with your baseline; "
               f"confirmed at {movement_ref(confirmation_rep, confirmation_attempt)}.")
    elif possible_attempt is not None:
        status, msg = "uncertain", (f"{movement_ref(possible, possible_attempt).capitalize()} differs from your baseline, "
                             f"but the change could not be confirmed.")
    elif uncertain:
        status, msg = "uncertain", "No persistent change was confirmed in usable measurements; the whole set cannot be assessed because some movements were incomplete or unclear."
    else:
        status, msg = "ok", "Your technique stayed consistent with your baseline: no lasting change was found in this set."
    if uncertain and status == "ok":
        msg += " Some movements were incomplete or unclear; the result applies only to usable measurements."
    if base_rule_warn:
        msg += " Note: baseline repetitions miss some basic checks; consistency does not mean correct technique."
    return SessionAnalysis(spec.name, status, msg, len(counted), left_out,
                           [r.number for r in base if id(r) in base_ids], baseline, verdicts,
                           change_rep, change_metrics, possible, isolated, base_rule_warn,
                           change_details, base_rule_keys, failed, unknown, confirmation_rep,
                           change_attempt, confirmation_attempt, possible_attempt, attempts, quality, pattern,
                           [r.number for r in warm])


@dataclass
class FeedbackEvent:
    """One message per finished movement, in plain language.

    ``kind`` is one of: building, baseline_ready, consistent, deviation, change,
    not_counted, unclear. ``text`` is the English sentence; the structured
    fields let the web page show the same message in another language.
    """

    kind: str
    text: str
    level: str  # ok | info | warn | bad
    rep: Optional[int] = None
    deviations: List[Dict] = field(default_factory=list)
    rules: List[Tuple[str, str]] = field(default_factory=list)
    baseline_count: int = 0
    baseline_n: int = 0
    reason: str = ""
    info: Dict = field(default_factory=dict)
    attempt: Optional[int] = None  # movement number (1-based, every attempt incl. uncounted)

    def __str__(self) -> str:
        return self.text

    @property
    def short(self) -> str:
        """Compact version for the on-video overlay."""
        chk = f" | check: {RULE_SHORT.get(self.rules[0][0], self.rules[0][1])}" if self.rules else ""
        first = self.deviations[0]["phrase"] if self.deviations else ""
        r = f"Rep {self.rep}" + (f" (mov. {self.attempt})" if self.attempt not in (None, self.rep) else "")
        if self.kind == "warmup":
            return f"{r}: warm-up{chk}"
        if self.kind == "building":
            return f"{r}: building baseline {self.baseline_count}/{self.baseline_n}{chk}"
        if self.kind == "baseline_ready":
            return f"{r}: baseline ready{chk}"
        if self.kind == "consistent":
            return f"{r}: consistent{chk}"
        if self.kind == "deviation":
            return f"{r}: deviation - {first}"
        if self.kind == "change":
            return f"{r}: CHANGE - {first}"
        if self.kind == "unclear":
            return f"{r}: tracking unclear, not compared"
        if self.kind == "not_counted":
            return (f"Mov. {self.attempt} not counted:" if self.attempt else "Not counted:") + f" {NOT_COUNTED_SHORT.get(self.reason, self.reason)}"
        return self.text

    def to_dict(self) -> Dict:
        return {"kind": self.kind, "text": self.text, "level": self.level, "rep": self.rep,
                "deviations": self.deviations, "rules": [{"key": k, "text": t} for k, t in self.rules],
                "baseline_count": self.baseline_count, "baseline_n": self.baseline_n,
                "reason": self.reason, "info": self.info, "attempt": self.attempt}


RULE_SHORT = {
    "squat_depth": "too shallow", "squat_lean": "leaning forward", "squat_stand": "not standing up fully",
    "curl_top": "curl not completed", "curl_extend": "arm not straightened", "curl_drift": "elbow drifting",
    "curl_swing": "body swing",
}

NOT_COUNTED_SHORT = {
    "incomplete": "incomplete movement", "interrupted": "body points lost", "too_fast": "too fast",
    "too_slow": "too slow", "unfinished": "set ended mid-movement",
}

NOT_COUNTED_TEXT = {
    "incomplete": "movement not deep enough to count",
    "interrupted": "body points were lost during the movement",
    "too_fast": "movement too short, probably a tracking jump",
    "too_slow": "movement took too long",
    "unfinished": "the set ended during a movement",
}


class LiveFeedback:
    """Immediate per-repetition message for the screen."""

    def __init__(self, spec: ExerciseSpec, baseline_reps: int = 3, persistence: int = 2, warmup: int = 0):
        self.spec = spec
        self.n = baseline_reps
        self.warmup = warmup
        self.warm: List[RepRecord] = []
        self.base: List[RepRecord] = []
        self.baseline: Dict[str, BaselineStat] = {}
        self.persistence = persistence
        self.baseline_quality = {"status": "building"}
        self.history: List[RepRecord] = []
        self.change_rep: Optional[int] = None
        self.change_attempt: Optional[int] = None

    def on_rep(self, rep: RepRecord) -> FeedbackEvent:
        ev = self._on_rep(rep)
        if ev.attempt is None:
            ev.attempt = rep.attempt_id or len(self.history)
        return ev

    def _on_rep(self, rep: RepRecord) -> FeedbackEvent:
        self.history.append(rep)
        mid = rep.attempt_id or len(self.history)   # movement number, counts uncounted movements too
        ref = movement_ref(rep.number if rep.counted else None, mid).capitalize()
        if not rep.counted:
            decision = analyze_session(self.spec, self.history, self.n, self.persistence, warmup=self.warmup)
            self.change_rep, self.change_attempt = decision.change_rep, decision.change_attempt
            v = decision.attempt_verdict(len(self.history))
            if v and v.role == "partial" and v.deviations:
                devs = [d for d in v.deviations if not v.confirmed_change or (d.metric, 1 if d.delta > 0 else -1) in v.confirmed_signatures]
                return FeedbackEvent("partial_change" if v.confirmed_change else "partial_deviation",
                    f"Movement {v.attempt_id} (not counted): incomplete; " + ("change confirmed" if v.confirmed_change else "range deviation"),
                    "bad" if v.confirmed_change else "warn", deviations=[d.to_dict() for d in devs],
                    reason=rep.status, info={"attempt_id": v.attempt_id})
            what = NOT_COUNTED_TEXT.get(rep.status, rep.reason)
            if rep.status == "incomplete" and "reached" in rep.info and "needed" in rep.info:
                what += f" ({self.spec.primary_label.lower()} reached {rep.info['reached']}°, needs below {rep.info['needed']}°)"
            return FeedbackEvent("not_counted", f"{ref}: {what}", "warn", reason=rep.status, info=rep.info)
        if not usable_rep(self.spec, rep):
            return FeedbackEvent("unclear", f"{ref}: body points unclear, not compared", "warn",
                                 rep=rep.number)
        fails = rule_failures_keyed(self.spec, rep)
        check = f" Check: {fails[0][1]}." if fails else ""
        if len(self.warm) < self.warmup:
            self.warm.append(rep)
            return FeedbackEvent("warmup", f"{ref}: warm-up rep, not used for the starting form.{check}",
                                 "warn" if fails else "info", rep=rep.number, rules=fails,
                                 baseline_count=0, baseline_n=self.n,
                                 info={"warmup": len(self.warm), "of": self.warmup})
        if len(self.base) < self.n:
            self.base.append(rep)
            k = len(self.base)
            if k == self.n:
                self.baseline_quality = baseline_quality(self.spec, self.base, self.n)
                if self.baseline_quality['status'] == 'unstable':
                    return FeedbackEvent('baseline_unstable', 'Initial reference is unstable. Start a new set.', 'warn', rep=rep.number,
                                         baseline_count=k, baseline_n=self.n)
                self.baseline = build_baseline(self.spec, self.base)
                return FeedbackEvent("baseline_ready",
                                     f"{ref}: baseline ready, next reps are compared with reps "
                                     f"{', '.join(str(r.number) for r in self.base)}.{check}",
                                     "warn" if fails else "ok", rep=rep.number, rules=fails, baseline_count=k,
                                     baseline_n=self.n, info={"from": self.base[0].number, "to": self.base[-1].number, "reps": [r.number for r in self.base]})
            return FeedbackEvent("building", f"{ref}: counted, building your baseline ({k}/{self.n}).{check}",
                                 "warn" if fails else "info", rep=rep.number, rules=fails, baseline_count=k,
                                 baseline_n=self.n)
        if self.baseline_quality["status"] == "unstable":
            return FeedbackEvent("baseline_unstable", "Initial reference is unstable. Start a new set.", "warn", rep=rep.number)
        decision = analyze_session(self.spec, self.history, self.n, self.persistence, warmup=self.warmup)
        self.change_rep = decision.change_rep
        self.change_attempt = decision.change_attempt
        verdict = decision.verdict(rep.number)
        if verdict is None or verdict.role == "uncertain":
            return FeedbackEvent("unclear", f"{ref}: insufficient reliable measurements, not compared", "warn", rep=rep.number)
        devs = verdict.deviations
        confirmed = bool(verdict and verdict.confirmed_change)
        if devs:
            if confirmed:
                devs = [d for d in devs if (d.metric, 1 if d.delta > 0 else -1) in verdict.confirmed_signatures]
            devs = sorted(devs, key=lambda x: -abs(x.delta) / max(x.threshold, 1e-6))
            what = ", ".join(d.phrase for d in devs[:2])
            dd = [d.to_dict() for d in devs]
            if confirmed:
                return FeedbackEvent("change", f"{ref}: change confirmed, {what} than your baseline.{check}",
                                     "bad", rep=rep.number, deviations=dd, rules=fails)
            return FeedbackEvent("deviation",
                                 f"{ref}: {what} than your baseline (not confirmed yet).{check}",
                                 "warn", rep=rep.number, deviations=dd, rules=fails)
        if fails:
            return FeedbackEvent("consistent", f"{ref}: consistent with your baseline.{check}", "warn",
                                 rep=rep.number, rules=fails)
        return FeedbackEvent("consistent", f"{ref}: consistent with your baseline.", "ok", rep=rep.number)
