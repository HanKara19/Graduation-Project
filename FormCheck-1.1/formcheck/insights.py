"""Descriptive movement insights; never used to diagnose or alter change decisions."""
from __future__ import annotations

import math
from statistics import median

PEAK_BAND_DEG = 5.0
MIN_PATTERN_COVERAGE = 0.85


def phase_estimate(curve, duration):
    """Split the measured interval at the contiguous near-peak region.

    Uses the normalized 101-point curve, not physical motion start/stop.
    A near-peak interval is not necessarily a stationary hold. Missing samples
    or multiple separate near-peak regions make the split ambiguous.
    """
    if (len(curve) != 101 or not isinstance(duration, (float, int))
            or not math.isfinite(duration) or duration <= 0
            or any(v is None or not math.isfinite(v) for v in curve)):
        return None
    peak = min(curve)
    indices = [i for i, v in enumerate(curve) if v <= peak + PEAK_BAND_DEG]
    first, last = indices[0], indices[-1]
    if first == 0 or last == 100 or len(indices) != last-first+1:
        return None
    return {"toward_peak_s": round(duration * first / 100, 3),
            "near_peak_s": round(duration * (last-first) / 100, 3),
            "return_s": round(duration * (100-last) / 100, 3)}


def pattern_difference(curve, reference):
    """RMSE in degrees over matching valid normalized samples; no imputation."""
    if len(curve) != 101 or len(reference) != 101:
        return {"rmse_deg": None, "coverage": 0.0}
    pairs = [(a,b) for a,b in zip(curve, reference) if a is not None and b is not None
             and math.isfinite(a) and math.isfinite(b)]
    coverage = len(pairs)/101
    rmse = math.sqrt(sum((a-b)**2 for a,b in pairs)/len(pairs)) if coverage >= MIN_PATTERN_COVERAGE else None
    return {"rmse_deg": round(rmse, 2) if rmse is not None else None, "coverage": round(coverage, 3)}


def consistency_summary(rows):
    """Counts of post-baseline movements by outcome - deliberately not a percentage.

    * consistent: complete, compared rep with no directional deviation
    * deviating:  complete, compared rep with at least one deviation
    * uncertain:  complete rep, but tracking too unreliable to compare
    * not_counted: incomplete / interrupted / too fast / too slow movements
    The four groups do not overlap and add up to ``post_baseline``.
    ``assessed`` = consistent + deviating. The counts use the existing decision
    criteria; they are not a measure of correct technique or of safety.
    """
    bases = [r['attempt_id'] for r in rows if r['role'] == 'baseline']
    later = [r for r in rows if bases and r['attempt_id'] > max(bases)]
    assessed = [r for r in later if r['role'] == 'compared' and r['status'] == 'counted']
    consistent = sum(not r['deviations'] for r in assessed)
    not_counted = sum(r['status'] != 'counted' for r in later)
    uncertain = len(later) - len(assessed) - not_counted   # complete reps that could not be compared
    return {"consistent": consistent, "deviating": len(assessed) - consistent, "uncertain": uncertain,
            "not_counted": not_counted, "assessed": len(assessed), "post_baseline": len(later),
            "excluded": len(later) - len(assessed)}


def enrich_details(rows, baseline_curve):
    for row in rows:
        row['phases'] = phase_estimate(row['curve'], row['metrics'].get('duration_s'))
        row['pattern_difference'] = pattern_difference(row['curve'], baseline_curve)
    bases = [r['phases'] for r in rows if r['role'] == 'baseline']
    phase_reference = ({k: round(median(b[k] for b in bases), 3) for k in bases[0]}
                       if bases and all(b is not None for b in bases) else None)
    return {"consistency": consistency_summary(rows), "baseline_phases": phase_reference,
            "peak_band_deg": PEAK_BAND_DEG, "min_pattern_coverage": MIN_PATTERN_COVERAGE}

# Prototype parameters, not validated clinical or statistical limits.
BASELINE_RANGE_FACTOR = 2.0
PATTERN_MIN_TOLERANCE_DEG = 12.0


def baseline_quality(spec, reps, requested):
    """Freeze the first usable candidate group; never silently move the reference."""
    rows = []
    for m in spec.metrics:
        if not m.primary or not reps:
            continue
        vals = [r.metrics[m.key] for r in reps]
        center = median(vals)
        limit = BASELINE_RANGE_FACTOR * max(m.min_tolerance, m.rel_tolerance * abs(center))
        spread = max(vals) - min(vals)
        rows.append({'metric': m.key, 'label': m.label, 'unit': m.unit,
                     'range': round(spread, 3), 'limit': round(limit, 3), 'stable': spread <= limit})
    status = ('building' if len(reps) < requested else
              'unstable' if any(not r['stable'] for r in rows) else 'ready')
    return {'status': status, 'candidate_reps': [r.number for r in reps],
            'requested': requested, 'metrics': rows, 'range_factor': BASELINE_RANGE_FACTOR}


def reference_curve(curves):
    """Pointwise median of the baseline curves.

    A point is defined when more than half of the baseline curves have a valid
    value there (majority). v0.8 required *every* curve, so a short tracking gap
    in one baseline rep removed that part of the reference for the whole set;
    later reps then failed the 85 % coverage rule and the set became
    "uncertain" (found with the v0.9 evaluation tool). Per-rep coverage rules
    are unchanged.
    """
    if not curves or any(len(c) != 101 for c in curves):
        return []
    need = len(curves) // 2 + 1
    out = []
    for values in zip(*curves):
        ok = [v for v in values if v is not None and math.isfinite(v)]
        out.append(median(ok) if len(ok) >= need else None)
    return out


def pattern_reference(reps, k=3.0):
    """Leave-one-out baseline RMSE; at least 3 usable curves needed."""
    curves = [r.curve for r in reps]
    if len(curves) < 3:
        return None
    center = reference_curve(curves)
    if pattern_difference(center, center)["rmse_deg"] is None:
        return None
    errors = [pattern_difference(c, reference_curve(curves[:i]+curves[i+1:]))['rmse_deg']
              for i,c in enumerate(curves)]
    if any(e is None for e in errors):
        return None
    med = median(errors)
    spread = 1.4826 * median(abs(e-med) for e in errors)
    return {'curve': center, 'median': med, 'tolerance': max(PATTERN_MIN_TOLERANCE_DEG, k*spread),
            'loo_errors': errors, 'min_coverage': MIN_PATTERN_COVERAGE}
