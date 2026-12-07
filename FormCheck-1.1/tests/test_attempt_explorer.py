import json
import math
from pathlib import Path

import pytest

from formcheck.analysis import LiveFeedback, analyze_session
from formcheck.calibration import CameraReadiness
from formcheck.details import build_details
from formcheck.exercises import get_exercise
from formcheck.reps import RepRecord, RepTracker
from formcheck.synthetic import SyntheticConfig, generate
from formcheck.session import Session

SPEC = get_exercise('squat')


def record(n, depth=90, status='counted', missing=0):
    return RepRecord(n, status, 0, 1, {'depth_knee_min': depth, 'knee_rom': 80,
        'hip_min': 85, 'trunk_lean_max': 25, 'duration_s': 1, 'knee_top': 170}, 20, missing)


def test_consecutive_incomplete_movements_confirm_change_without_increasing_count():
    rows = [record(i) for i in range(1,4)] + [record(None, 137, 'incomplete'), record(None, 140, 'incomplete')]
    a = analyze_session(SPEC, rows)
    assert a.counted_reps == 3 and a.left_out == 2
    assert a.change_attempt == 4 and a.confirmation_attempt == 5
    assert a.change_rep is None and a.confirmation_rep is None
    assert a.attempt_verdict(4).confirmed_change
    assert a.change_details[0]['metric'] == 'depth_knee_min'
    live = LiveFeedback(SPEC)
    events = [live.on_rep(r) for r in rows]
    assert events[-1].kind == 'partial_change' and live.change_attempt == 4


def test_partial_does_not_create_baseline_or_confirm_on_its_own():
    rows = [record(None, 140, 'incomplete')] + [record(i) for i in range(1,4)] + [record(None, 140, 'incomplete')]
    a = analyze_session(SPEC, rows)
    assert a.baseline_reps == [1,2,3]
    assert a.attempt_verdict(1).role == 'uncertain'
    assert a.change_attempt is None and a.possible_change_attempt == 5


def test_partial_with_poor_coverage_is_uncertain():
    rows = [record(i) for i in range(1,4)] + [record(None, 140, 'incomplete', 9), record(None, 145, 'incomplete')]
    a = analyze_session(SPEC, rows)
    assert a.change_attempt is None and a.attempt_verdict(4).role == 'uncertain'


def test_partial_and_counted_can_confirm_same_depth_direction():
    rows = [record(i) for i in range(1,4)] + [record(4, 110), record(None, 140, 'incomplete')]
    a = analyze_session(SPEC, rows)
    assert (a.change_attempt,a.confirmation_attempt)==(4,5)
    assert a.change_rep==4 and a.confirmation_rep is None


def test_metric_coverage_controls_eligibility():
    r = record(4)
    r.metric_coverage['trunk_lean_max'] = .3
    a = analyze_session(SPEC, [record(i) for i in range(1,4)] + [r,record(5)])
    assert a.verdict(4).role=='uncertain'
    assert a.rule_unknown['squat_lean']==[4]


@pytest.mark.parametrize('exercise',['squat','curl'])
def test_actual_synthetic_pose_and_normalized_curve(exercise):
    spec=get_exercise(exercise)
    tr=RepTracker(spec)
    frames,_=generate(SyntheticConfig(exercise=exercise,partial_before_rep=4))
    for t,lm in frames: tr.update(t,lm)
    tr.finish()
    a=analyze_session(spec,tr.reps)
    d=build_details(spec,tr.reps,a)
    assert len(d['attempts']) == 13 and d['attempts'][3]['status']=='incomplete'
    assert d['attempts'][3]['number'] is None
    assert d['reference_attempt'] in [1,2,3]
    assert len(d['baseline_curve'])==101
    assert all(len(r.curve)==101 for r in tr.reps)
    assert all(set(r.peak_pose['points'])==set(spec.required_joints) for r in tr.reps)
    json.dumps(d,allow_nan=False)


def test_curve_keeps_tracking_gaps():
    frames,_=generate(SyntheticConfig(n_reps=1,onset_rep=None))
    tr=RepTracker(SPEC)
    for t,lm in frames:
        tr.update(t,None if 1.9<t<2.05 else lm)
    tr.finish()
    r=tr.reps[0]
    assert r.counted and r.quality_ok and len(r.curve)==101
    assert None in r.curve and any(v is not None for v in r.curve)


def test_camera_requires_continuous_visible_start_pose():
    frames,_=generate(SyntheticConfig(n_reps=1,onset_rep=None))
    ready=CameraReadiness(SPEC)
    for t,lm in frames[:12]: assert not ready.update(t,lm)
    assert not ready.update(.4,None)
    for i in range(15): assert not ready.update(.5+i/30,frames[0][1])
    assert ready.update(1.02,frames[0][1])
    assert ready.status()['ready']
    assert not ready.update(2.1,frames[0][1])  # gap > 1 s: tracking really lost


def test_report_exports_attempts_and_details(tmp_path):
    s=Session(SPEC)
    frames,_=generate(SyntheticConfig(partial_before_rep=4))
    for t,lm in frames: s.feed(t,lm)
    a,paths=s.finish(tmp_path,{'source':'synthetic test'})
    d=json.loads(paths['details'].read_text())
    assert d['change_attempt']==a.change_attempt
    assert 'attempt_id' in paths['reps'].read_text().splitlines()[0]
    assert '>first change<' in paths['html'].read_text()
    assert len(d['attempts'])==13


def test_job_demo_result_contains_explorer(tmp_path, monkeypatch):
    from formcheck import jobs
    monkeypatch.setattr(jobs, 'DEMO_REALTIME', False)
    job=jobs.Job('demo','curl',tmp_path).start()
    job._thread.join(30)
    assert job.state=='done',job.error
    result=job.status()['result']
    assert result['counted']==12 and len(result['details']['attempts'])==12
    assert result['change_attempt'] is not None
    assert result['files']['details']=='details.json'
    json.dumps(job.status(),allow_nan=False)


def test_camera_reservation_is_atomic(tmp_path):
    from formcheck.jobs import Job, JobRegistry
    registry=JobRegistry()
    a,b=Job('live','squat',tmp_path),Job('live','curl',tmp_path)
    assert registry.reserve(a)
    assert not registry.reserve(b)
    a.state='done'
    assert registry.reserve(b)
