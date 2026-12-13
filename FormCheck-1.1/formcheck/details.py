"""Structured, privacy-minimising attempt explorer (no camera images retained here)."""
from __future__ import annotations

import math
import statistics

from .analysis import metric_reliable
from .insights import enrich_details
from .dashboard import dashboard


def build_details(spec, reps, analysis):
    """Expose measured values, roles, actual pose samples and normalized curves.

    The representative baseline pose belongs to a real observed repetition;
    the reference curve is a pointwise median over all baseline curves only.
    Missing intervals remain null, not zero or interpolated through occlusions.
    """
    metrics = [{"key": m.key, "label": m.label, "unit": m.unit,
                "direction": m.direction, "primary": m.primary} for m in spec.metrics]
    baseline = {k: v.to_dict() for k, v in analysis.baseline.items()}
    rows = []
    for attempt, r in enumerate(reps, 1):
        v = analysis.attempt_verdict(attempt)
        values = {m.key: round(float(r.metrics[m.key]), 2) if r.quality_ok and metric_reliable(r, m.key)
                  and r.status in ("counted", "incomplete") else None for m in spec.metrics}
        role = v.role if v else "uncertain"
        rules = {rule.key: ("unknown" if values[rule.metric] is None else
                            "pass" if rule.check(values[rule.metric]) else "fail") for rule in spec.rules}
        rows.append({"attempt_id": attempt, "number": r.number, "status": r.status,
                     "role": role, "confirmed": bool(v and v.confirmed_change),
                     "confirmed_metrics": sorted({k for k, _ in v.confirmed_signatures}) if v else [],
                     "deviations": [d.to_dict() for d in v.deviations] if v else [],
                     "metrics": values, "rules": rules, "missing_ratio": round(r.missing_ratio, 3),
                     "coverage": {k: round(v, 3) for k, v in r.metric_coverage.items()},
                     "peak_pose": r.peak_pose if role != "uncertain" else {},
                     "curve": r.curve if role != "uncertain" else [],
                     "reason": r.reason, "t_start": round(r.t_start, 3), "t_end": round(r.t_end, 3),
                     "primary_3d": r.extra.get("primary_3d") if r.status in ("counted", "incomplete") else None})
    bases = [r for r in rows if r["role"] == "baseline"]
    primary = spec.primary_metric
    med = baseline.get(primary, {}).get("median")
    candidates = [r for r in bases if r["peak_pose"] and r["metrics"][primary] is not None]
    reference = min(candidates, key=lambda r: abs(r["metrics"][primary] - med)) if candidates and med is not None else None
    base_curve = []
    if bases and all(len(r["curve"]) == 101 for r in bases):
        for i in range(101):
            vals = [r["curve"][i] for r in bases]
            base_curve.append(round(statistics.median(vals), 2) if all(v is not None for v in vals) else None)
    # Display the same reference used by the decision engine, where available.
    if analysis.pattern_model:
        base_curve = analysis.pattern_model['curve']
    insights = enrich_details(rows, base_curve)
    insights['baseline_quality'] = analysis.baseline_quality
    insights['pattern_model'] = analysis.pattern_model
    if analysis.pattern_model:
        for row in rows:
            row['metrics']['pattern_rmse_deg'] = row['pattern_difference']['rmse_deg'] if row['role'] == 'compared' else None
        metrics.append({'key':'pattern_rmse_deg','label':'Movement pattern RMSE','unit':'deg','direction':'higher_worse','primary':True})
        baseline['pattern_rmse_deg'] = {'median':analysis.pattern_model['median'],'threshold':analysis.pattern_model['tolerance']}

    insights["dashboard"] = dashboard(rows, analysis.change_attempt, analysis.confirmation_attempt)
    return {"insights": insights, "exercise": spec.name, "metrics": metrics, "baseline": baseline, "attempts": rows,
            "reference_attempt": reference["attempt_id"] if reference else None,
            "baseline_curve": base_curve, "primary_angle": spec.primary_angle,
            "rule_specs": [{"key": r.key, "metric": r.metric, "op": r.op, "threshold": r.threshold} for r in spec.rules],
            "change_attempt": analysis.change_attempt, "confirmation_attempt": analysis.confirmation_attempt,
            "possible_change_attempt": analysis.possible_change_attempt}
