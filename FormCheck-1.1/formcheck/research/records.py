"""Exact per-movement records, saved with every analysis, so decision methods
can be re-run offline on the same measurements (no new video processing)."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, List

from ..reps import RepRecord

RECORDS_FILE = "records.json"


def _num(v):
    if v is None:
        return None
    v = float(v)
    return v if math.isfinite(v) else None


def records_to_json(reps) -> List[Dict]:
    out = []
    for i, r in enumerate(reps, 1):
        out.append({
            "attempt_id": i, "number": r.number, "status": r.status,
            "t_start": _num(r.t_start), "t_end": _num(r.t_end),
            "frames": r.frames, "missing_frames": r.missing_frames, "reason": r.reason,
            "metrics": {k: _num(v) for k, v in r.metrics.items()},
            "metric_coverage": {k: float(v) for k, v in r.metric_coverage.items()},
            "curve": [None if c is None or not math.isfinite(c) else float(c) for c in r.curve],
            "extra": {k: _num(v) for k, v in (r.extra or {}).items()},
        })
    return out


def save_records(out_dir: Path, reps) -> Path:
    path = Path(out_dir) / RECORDS_FILE
    path.write_text(json.dumps({"version": 1, "attempts": records_to_json(reps)}, allow_nan=False), encoding="utf-8")
    return path


def load_records(result_dir: Path) -> List[RepRecord]:
    """Rebuild RepRecord objects exactly as the analysis saw them."""
    data = json.loads((Path(result_dir) / RECORDS_FILE).read_text(encoding="utf-8"))
    reps = []
    for a in data["attempts"]:
        r = RepRecord(number=a["number"], status=a["status"], t_start=a["t_start"], t_end=a["t_end"],
                      metrics={k: (math.nan if v is None else v) for k, v in a["metrics"].items()},
                      frames=a["frames"], missing_frames=a["missing_frames"], reason=a.get("reason", ""),
                      attempt_id=a["attempt_id"], curve=list(a.get("curve") or []),
                      metric_coverage=dict(a.get("metric_coverage") or {}), extra=dict(a.get("extra") or {}))
        reps.append(r)
    return reps
