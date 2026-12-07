"""Regression tests for v0.3; intended for the next full verification stage."""
import json

import pytest

from formcheck.insights import phase_estimate, pattern_difference, consistency_summary
from formcheck.history import history_entries, archived_directory


def test_phase_timing_and_missing_data():
    curve = [90 + 2*abs(i-50) for i in range(101)]
    assert phase_estimate(curve, 2) == {'toward_peak_s': .96, 'near_peak_s': .08, 'return_s': .96}
    curve[10] = None
    assert phase_estimate(curve, 2) is None


def test_pattern_rmse_and_coverage():
    a, b = [100]*101, [110]*101
    assert pattern_difference(a,b) == {'rmse_deg': 10., 'coverage': 1.}
    a[:20] = [None]*20
    assert pattern_difference(a,b)['rmse_deg'] is None


def test_consistency_excludes_baseline_partial_uncertain():
    rows = [{'attempt_id':i,'role':role,'status':status,'deviations':dev} for i,(role,status,dev) in enumerate([
        ('baseline','counted',[]), ('compared','counted',[]), ('compared','counted',[{}]),
        ('partial','incomplete',[{}]), ('uncertain','counted',[])],1)]
    assert consistency_summary(rows) == {'consistent':1,'deviating':1,'uncertain':1,'not_counted':1,
                                         'assessed':2,'post_baseline':4,'excluded':2}
    assert consistency_summary(rows[:1])['assessed'] == 0
    assert 'percent' not in consistency_summary(rows)


def test_history_only_completed_valid_directories(tmp_path):
    name='20261203-010000_squat_demo_0123456789'
    p=tmp_path/name;p.mkdir()
    (p/'summary.json').write_text(json.dumps({'meta':{'created':'2026-12-03T01:00:00'},'analysis':{'status':'ok','counted_reps':12}}))
    assert history_entries(tmp_path)==[]
    (p/'report.html').write_text('report')
    assert history_entries(tmp_path)[0]['counted']==12
    assert archived_directory(tmp_path,'../outside') is None
    assert history_entries(tmp_path)[0]['consistency'] is None


def test_consistency_groups_do_not_overlap():
    """An unassessable incomplete movement counts once, as not counted (v0.9 fix)."""
    rows = [{'attempt_id':i,'role':role,'status':status,'deviations':[]} for i,(role,status) in enumerate([
        ('baseline','counted'), ('compared','counted'), ('uncertain','incomplete'), ('uncertain','counted')],1)]
    c = consistency_summary(rows)
    assert (c['consistent'], c['deviating'], c['uncertain'], c['not_counted']) == (1, 0, 1, 1)
    assert c['consistent'] + c['deviating'] + c['uncertain'] + c['not_counted'] == c['post_baseline']
