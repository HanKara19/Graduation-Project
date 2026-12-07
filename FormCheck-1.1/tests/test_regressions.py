"""Regression checks for conservative decision logic and tracking readiness."""
import math
from formcheck.analysis import LiveFeedback, analyze_session
from formcheck.exercises import get_exercise
from formcheck.reps import RepRecord, RepTracker
from formcheck.synthetic import SyntheticConfig, generate

SPEC = get_exercise('squat')

def rec(n, duration=1.0, depth=90, missing=0, **kw):
    metrics = dict(depth_knee_min=depth, knee_rom=80, hip_min=85,
                   trunk_lean_max=25, duration_s=duration, knee_top=170)
    metrics.update(kw)
    return RepRecord(n, 'counted', 0, duration, metrics, 20, missing)

def base():
    return [rec(i) for i in range(1, 4)]

def live(reps, persistence=2):
    f = LiveFeedback(SPEC, persistence=persistence)
    events = [f.on_rep(r) for r in reps]
    return f, events

def test_opposite_tempo_deviations_not_confirmed():
    reps = base() + [rec(4, 1.6), rec(5, .5)]
    a = analyze_session(SPEC, reps)
    f, events = live(reps)
    assert a.change_rep is None and f.change_rep is None
    assert events[-1].kind == 'deviation'

def test_onset_and_confirmation_match():
    reps = base() + [rec(4, 1.6), rec(5, 1.7)]
    a = analyze_session(SPEC, reps)
    f, events = live(reps)
    assert (a.change_rep, a.confirmation_rep, f.change_rep) == (4, 5, 4)
    assert events[-1].kind == 'change'

def test_persistence_setting_shared():
    reps = base() + [rec(4, 1.6), rec(5, 1.7), rec(6, 1.8)]
    a = analyze_session(SPEC, reps, persistence=3)
    f, events = live(reps, 3)
    assert (a.change_rep, a.confirmation_rep, f.change_rep) == (4, 6, 4)
    assert [e.kind for e in events[-3:]] == ['deviation', 'deviation', 'change']

def test_missing_primary_not_consistent():
    reps = base() + [rec(4), rec(5, trunk_lean_max=math.nan)]
    a = analyze_session(SPEC, reps)
    assert a.status == 'uncertain'
    assert a.verdict(5).role == 'uncertain'
    assert a.rule_unknown['squat_lean'] == [5]
    assert live(reps)[1][-1].kind == 'unclear'

def test_missing_baseline_metric_skips_rep():
    reps = [rec(1, trunk_lean_max=math.nan)] + [rec(i) for i in range(2,6)]
    a = analyze_session(SPEC, reps)
    assert a.baseline_reps == [2,3,4]
    assert live(reps)[0].base[0].number == 2

def test_unclear_rep_breaks_confirmation():
    reps = base() + [rec(4, depth=105), rec(5, missing=10), rec(6, depth=105)]
    a = analyze_session(SPEC, reps)
    assert a.change_rep is None and live(reps)[0].change_rep is None
    assert a.possible_change_rep == 6

def test_partial_movement_prevents_full_set_consistency_claim():
    partial = RepRecord(None, 'incomplete', 1, 2, {}, 20, 0)
    reps = base() + [rec(4), partial, partial]
    a = analyze_session(SPEC, reps)
    assert a.status == 'uncertain' and a.left_out == 2
    assert a.change_rep is None

def test_partial_breaks_confirmation():
    partial = RepRecord(None, 'incomplete', 1, 2, {}, 20, 0)
    reps = base() + [rec(4, depth=105), partial, rec(5, depth=105)]
    assert analyze_session(SPEC, reps).change_rep is None
    assert live(reps)[0].change_rep is None

def test_low_visibility_does_not_lock_side():
    tr = RepTracker(SPEC)
    frames, _ = generate(SyntheticConfig(n_reps=1))
    for t, lm in frames[:15]:
        tr.update(t, {k: (v[0], v[1], .01) for k,v in lm.items()})
    assert tr.side is None and not tr.last_valid
    for t,lm in frames[15:40]:
        tr.update(t,lm)
    assert tr.side == 'right'

def test_timestamp_gap_interrupts_movement():
    tr = RepTracker(SPEC)
    frames, _ = generate(SyntheticConfig(n_reps=3, onset_rep=None))
    for t,lm in frames:
        if 4.6 < t < 6.1:
            continue
        tr.update(t,lm)
    tr.finish()
    assert any(r.status == 'interrupted' for r in tr.reps)

def test_rule_results_available_without_baseline():
    a = analyze_session(SPEC, [rec(1, depth=120, knee_top=math.nan)])
    assert a.status == 'no_baseline'
    assert a.rule_summary['squat_depth'] == [1]
    assert a.rule_unknown['squat_stand'] == [1]

def test_live_reports_only_confirmed_metric():
    reps = base() + [rec(4, 1.6), rec(5, 1.7, depth=120)]
    f, events = live(reps)
    assert f.change_rep == 4
    assert events[-1].kind == 'change'
    assert {d['metric'] for d in events[-1].deviations} == {'duration_s'}
