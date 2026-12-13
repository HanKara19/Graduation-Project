"""Read completed local web sessions from disk, including after app restart."""
from __future__ import annotations

import json
import re
from pathlib import Path

# Only directories created by the web Job class, never arbitrary user paths.
SESSION_RE = re.compile(r"\d{8}-\d{6}_(squat|curl|pushup)_(demo|live|upload)_[0-9a-f]{10}")
ARCHIVE_FILES = {"report.html", "summary.json", "details.json", "reps.csv", "report_tr.html", "trend_tr.png", "angle_timeline_tr.png", "replay.webm", "frames.csv", "report.pdf", "report_tr.pdf", "trend.png", "angle_timeline.png"}


def archived_directory(base: Path, name: str):
    if not SESSION_RE.fullmatch(name):
        return None
    path = base / name
    if path.is_symlink() or not path.is_dir() or path.resolve().parent != base.resolve():
        return None
    if not all((path / f).is_file() and not (path / f).is_symlink() for f in ('summary.json','report.html')):
        return None
    return path


def _ratio(part, total):
    try:
        return round(float(part) / float(total), 3) if total else None
    except (TypeError, ValueError):
        return None


def history_entries(base: Path):
    if not base.is_dir():
        return []
    rows = []
    for candidate in sorted(base.iterdir(), key=lambda p:p.name, reverse=True):
        path = archived_directory(base, candidate.name)
        if path is None:
            continue
        try:
            data = json.loads((path / 'summary.json').read_text(encoding='utf-8'))
            a, m = data['analysis'], data['meta']
            if not isinstance(a, dict) or not isinstance(m, dict):
                continue
            match = SESSION_RE.fullmatch(path.name)
            info = data.get('insights') or {}
            rows.append({'id': path.name, 'exercise': match[1], 'mode': match[2],
                         'created': m.get('created', ''), 'status': a.get('status'),
                         'counted': a.get('counted_reps'), 'left_out': a.get('left_out_movements'),
                         'change_attempt': a.get('first_change_attempt'),
                         'possible_change_attempt': a.get('possible_change_attempt'),
                         'confirmation_attempt': a.get('confirmation_attempt'),
                         'consistency': info.get('consistency'),
                         'group': m.get('group') or {}, 'arm': m.get('arm') if m.get('arms') == 'both' else None, 'persistence':m.get('persistence'),
                         'baseline_reps': a.get('baseline_reps'), 'warmup_reps': a.get('warmup_reps') or [],
                         'baseline': {k: {'median': (v or {}).get('median'), 'threshold': (v or {}).get('threshold')}
                                      for k, v in (a.get('baseline') or {}).items()},
                         'confirmation_metrics': a.get('first_change_metrics') or [], 'source': m.get('source'), 'has_pdf':(path/'report.pdf').is_file() and not (path/'report.pdf').is_symlink(), 'has_pdf_tr':(path/'report_tr.pdf').is_file() and not (path/'report_tr.pdf').is_symlink(), 'baseline_size': m.get('baseline_size'), 'version': m.get('version'),
                         'model': m.get('model'), 'dashboard': info.get('dashboard'),
                         'has_replay': (path/'replay.webm').is_file() and not (path/'replay.webm').is_symlink(),
                         'has_tr': (path/'report_tr.html').is_file() and not (path/'report_tr.html').is_symlink(),
                         'has_details': (path/'details.json').is_file() and not (path/'details.json').is_symlink(),
                         # Read-only recording-quality fields for the Progress page (Clear Capture).
                         'valid_frame_ratio': _ratio(m.get('frames_with_body'), m.get('frames')),
                         'tracking_gaps': (m.get('performance') or {}).get('gaps_over_tracking_limit')})
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return rows


def compare_entries(rows, left, right):
    by_id = {r['id']: r for r in rows}
    a,b = by_id.get(left),by_id.get(right)
    if not a or not b or left == right:
        raise ValueError('Choose two different completed sessions.')
    if a['exercise'] != b['exercise'] or (a['mode']=='demo') != (b['mode']=='demo'):
        raise ValueError('Choose the same exercise; do not mix demo and real sessions.')
    if (a.get('group') or {}).get('profile_id','guest') != (b.get('group') or {}).get('profile_id','guest'):
        raise ValueError('Choose sessions from the same profile.')
    warnings = []
    unknown = []
    for k in ('mode','baseline_size','version','model','counted','persistence'):
        if a.get(k) is None or b.get(k) is None:
            unknown.append(k)
        elif a.get(k)!=b.get(k):
            warnings.append(k)
    return {'left':a,'right':b,'differences':warnings, 'unknown':unknown}


CSV_COLUMNS = ["session", "created", "exercise", "arm", "mode", "source", "profile", "workout", "set",
               "counted_reps", "not_counted", "warmup_reps", "starting_form_reps", "status",
               "first_change_movement", "confirmed_at_movement", "possible_change_movement", "changed_metrics",
               "consistent", "deviating", "uncertain", "not_counted_after_start", "assessed",
               "valid_frame_ratio", "tracking_gaps", "baseline_size", "confirmation_length", "model", "version"]


def history_csv(rows) -> str:
    """All sessions as one CSV (1.3), UTF-8 with BOM so spreadsheet programs keep Turkish letters.

    Missing values stay empty, never 0. Demo sessions are included and marked in "mode".
    """
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_COLUMNS)
    join = lambda xs: " ".join(str(x) for x in xs) if xs else ""
    for r in sorted(rows, key=lambda r: str(r.get("created", ""))):
        g, c = r.get("group") or {}, r.get("consistency") or {}
        w.writerow([r["id"], r.get("created", ""), r.get("exercise", ""), r.get("arm") or "", r.get("mode", ""),
                    r.get("source") or "", g.get("profile_name") or "", g.get("workout_name") or "", g.get("set_number") or "",
                    r.get("counted", ""), r.get("left_out", ""), join(r.get("warmup_reps")), join(r.get("baseline_reps")),
                    r.get("status") or "", r.get("change_attempt") or "", r.get("confirmation_attempt") or "",
                    r.get("possible_change_attempt") or "", "; ".join(r.get("confirmation_metrics") or []),
                    c.get("consistent", ""), c.get("deviating", ""), c.get("uncertain", ""), c.get("not_counted", ""),
                    c.get("assessed", ""), "" if r.get("valid_frame_ratio") is None else r["valid_frame_ratio"],
                    "" if r.get("tracking_gaps") is None else r["tracking_gaps"], r.get("baseline_size") or "",
                    r.get("persistence") or "", r.get("model") or "", r.get("version") or ""])
    return "\ufeff" + buf.getvalue()


def compare_baselines(prev_row, cur_row, exercise):
    """Starting-form medians of the decision metrics (not repetition time), cur vs prev."""
    from .exercises import get_exercise
    spec = get_exercise(exercise)
    out = []
    for m in spec.metrics:
        if not m.primary or not m.gates_baseline:
            continue
        a, b = (prev_row["baseline"].get(m.key) or {}), (cur_row["baseline"].get(m.key) or {})
        if a.get("median") is None or b.get("median") is None:
            continue
        delta = b["median"] - a["median"]
        tol = a.get("threshold")
        out.append({"metric": m.key, "unit": m.unit, "previous": round(a["median"], 1), "current": round(b["median"], 1),
                    "delta": round(delta, 1), "tolerance": None if tol is None else round(tol, 1),
                    "notable": tol is not None and abs(delta) > tol})
    return out


def personal_comparison(base: Path, session_id: str):
    """Starting form of this set vs the same profile's previous real set of the same exercise (1.3).

    Compares the starting-form medians of the decision metrics (not repetition time). A
    difference is "notable" when it is larger than the previous starting form's own
    tolerance - the same yardstick the set analysis uses. Descriptive only.
    """
    from .exercises import get_exercise
    rows = history_entries(base)
    cur = next((r for r in rows if r["id"] == session_id), None)
    if cur is None:
        return None
    if cur["mode"] not in ("live", "upload"):
        return {"available": False, "reason": "demo"}
    if not cur.get("baseline"):
        return {"available": False, "reason": "no_baseline"}
    prof = (cur.get("group") or {}).get("profile_id") or "guest"
    same = lambda r: (r["mode"] in ("live", "upload") and r["exercise"] == cur["exercise"]
                      and (r.get("arm") or None) == (cur.get("arm") or None)
                      and ((r.get("group") or {}).get("profile_id") or "guest") == prof
                      and str(r.get("created", "")) < str(cur.get("created", "")) and r.get("baseline"))
    prev = [r for r in rows if same(r)]
    if not prev:
        return {"available": False, "reason": "first", "profile": (cur.get("group") or {}).get("profile_name")}
    p = max(prev, key=lambda r: str(r.get("created", "")))
    out = compare_baselines(p, cur, cur["exercise"])
    g = p.get("group") or {}
    return {"available": True, "previous": {"id": p["id"], "created": p.get("created"), "workout": g.get("workout_name"),
                                            "set": g.get("set_number")},
            "profile": (cur.get("group") or {}).get("profile_name"), "metrics": out}


# ------------------------------------------------------------------ reference set (1.4)
REFERENCES_FILE = "references.json"


def _ref_key(row) -> str:
    g = row.get("group") or {}
    return f"{g.get('profile_id') or 'guest'}|{row['exercise']}|{row.get('arm') or ''}"


def load_references(base: Path) -> dict:
    try:
        data = json.loads((Path(base) / REFERENCES_FILE).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def set_reference(base: Path, session_id: str, on: bool = True) -> dict:
    """Mark (or unmark) a real set as the profile's reference for that exercise (and arm)."""
    rows = {r["id"]: r for r in history_entries(base)}
    row = rows.get(session_id)
    if row is None:
        raise KeyError(session_id)
    if row["mode"] not in ("live", "upload"):
        raise ValueError("Only real sets (live camera or uploaded video) can be a reference.")
    if on and not row.get("baseline"):
        raise ValueError("This set has no starting form.")
    refs = load_references(base)
    key = _ref_key(row)
    if on:
        refs[key] = session_id
    elif refs.get(key) == session_id:
        refs.pop(key)
    tmp = Path(base) / (REFERENCES_FILE + ".tmp")
    tmp.write_text(json.dumps(refs, indent=2), encoding="utf-8")
    tmp.replace(Path(base) / REFERENCES_FILE)
    return refs


def _outside(value, stat, direction):
    if value is None or stat is None or stat.get("median") is None or stat.get("threshold") is None:
        return None
    d = value - stat["median"]
    if direction == "higher_worse":
        return d > stat["threshold"]
    if direction == "lower_worse":
        return d < -stat["threshold"]
    return abs(d) > stat["threshold"]


def reference_comparison(base: Path, session_id: str):
    """This set against the profile's reference set: starting forms, and how many counted reps
    fall outside the reference's range (median +- its tolerance, in the 'worse' direction)."""
    from .exercises import get_exercise
    rows = {r["id"]: r for r in history_entries(base)}
    cur = rows.get(session_id)
    if cur is None:
        return None
    if cur["mode"] not in ("live", "upload"):
        return {"available": False, "reason": "demo", "is_reference": False}
    ref_id = load_references(base).get(_ref_key(cur))
    if ref_id == session_id:
        return {"available": False, "reason": "this", "is_reference": True}
    ref = rows.get(ref_id) if ref_id else None
    if ref is None:
        return {"available": False, "reason": "none", "is_reference": False, "can_be_reference": bool(cur.get("baseline"))}
    spec = get_exercise(cur["exercise"])
    try:
        details = json.loads((Path(base) / session_id / "details.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        details = {"attempts": []}
    counted = [a for a in details.get("attempts", []) if a.get("number") is not None]
    per_metric, any_out = [], set()
    for m in spec.metrics:
        if not m.primary or not m.gates_baseline:
            continue
        stat = ref["baseline"].get(m.key)
        flags = [(a["number"], _outside((a.get("metrics") or {}).get(m.key), stat, m.direction)) for a in counted]
        measured = [(n, f) for n, f in flags if f is not None]
        if not measured:
            continue
        out = [n for n, f in measured if f]
        any_out.update(out)
        per_metric.append({"metric": m.key, "outside": len(out), "measured": len(measured), "reps": out})
    g = ref.get("group") or {}
    return {"available": True, "is_reference": False, "can_be_reference": bool(cur.get("baseline")),
            "reference": {"id": ref_id, "created": ref.get("created"), "workout": g.get("workout_name"), "set": g.get("set_number")},
            "starting_form": compare_baselines(ref, cur, cur["exercise"]) if cur.get("baseline") else [],
            "reps": {"counted": len(counted), "outside_any": len(any_out), "per_metric": per_metric}}
