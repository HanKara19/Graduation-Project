"""Derived summaries: no new decision thresholds or clinical interpretation."""
from collections import Counter
from statistics import median


def dashboard(rows, change_attempt, confirmation_attempt):
    compared = [r for r in rows if r['role'] == 'compared' and r['status'] == 'counted']
    counts = Counter(d['metric'] for r in rows if r['role'] in ('compared','partial') for d in r['deviations'])
    rules = Counter(v for r in rows for v in r['rules'].values())
    n = len(rows)
    return {'attempts': n, 'assessed_complete': len(compared),
            'uncertain': sum(r['role']=='uncertain' for r in rows),
            'incomplete': sum(r['status']=='incomplete' for r in rows),
            'baseline': sum(r['role']=='baseline' for r in rows),
            'rules': {k: rules[k] for k in ('pass','fail','unknown')},
            'deviation_counts': dict(counts.most_common()),
            'confirmation_gap': confirmation_attempt-change_attempt if change_attempt is not None and confirmation_attempt is not None else None,
            'median_missing_ratio': round(median(r['missing_ratio'] for r in rows),3) if n else None}
