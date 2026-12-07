"""Read completed local web sessions from disk, including after app restart."""
from __future__ import annotations

import json
import re
from pathlib import Path

# Only directories created by the web Job class, never arbitrary user paths.
SESSION_RE = re.compile(r"\d{8}-\d{6}_(squat|curl)_(demo|live|upload)_[0-9a-f]{10}")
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
                         'interrupted': bool(m.get('interrupted')),
                         'available_files': sorted(f for f in ARCHIVE_FILES if (path/f).is_file() and not (path/f).is_symlink()),
                         'counted': a.get('counted_reps'), 'left_out': a.get('left_out_movements'),
                         'change_attempt': a.get('first_change_attempt'),
                         'possible_change_attempt': a.get('possible_change_attempt'),
                         'confirmation_attempt': a.get('confirmation_attempt'),
                         'consistency': info.get('consistency'),
                         'group': m.get('group') or {}, 'persistence':m.get('persistence'), 'has_pdf':(path/'report.pdf').is_file() and not (path/'report.pdf').is_symlink(), 'has_pdf_tr':(path/'report_tr.pdf').is_file() and not (path/'report_tr.pdf').is_symlink(), 'baseline_size': m.get('baseline_size'), 'version': m.get('version'),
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
