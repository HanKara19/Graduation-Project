"""Targeted regressions for reference stability and experimental curve detection."""
from formcheck.analysis import analyze_session, LiveFeedback
from formcheck.exercises import get_exercise
from formcheck.reps import RepRecord
from formcheck.details import build_details

SPEC = get_exercise('squat')

def rep(n, depth=90, curve=None):
    r = RepRecord(n,'counted',float(n),float(n+1),dict(depth_knee_min=depth,knee_rom=80,
        hip_min=85,trunk_lean_max=25,duration_s=1,knee_top=170),30,0)
    r.curve = curve if curve is not None else [90+1.6*abs(i-50) for i in range(101)]
    return r

def test_unstable_reference_is_rejected_not_moved():
    reps=[rep(1,80),rep(2,110),rep(3,90),rep(4),rep(5),rep(6)]
    a=analyze_session(SPEC,reps)
    assert a.baseline_quality['status']=='unstable' and a.baseline_reps==[]
    assert a.change_attempt is None and a.status=='no_baseline'
    live=LiveFeedback(SPEC)
    assert [live.on_rep(r) for r in reps][-1].kind=='baseline_unstable'

def test_pattern_detects_same_scalar_values_different_trajectory():
    base=[rep(i) for i in range(1,4)]
    changed=[90+80*(abs(i-50)/50)**5 for i in range(101)]
    reps=base+[rep(4,curve=changed),rep(5,curve=changed)]
    a=analyze_session(SPEC,reps)
    assert (a.change_attempt,a.confirmation_attempt)==(4,5)
    assert a.change_details[0]['metric']=='pattern_rmse_deg'
    live=LiveFeedback(SPEC)
    assert [live.on_rep(r) for r in reps][-1].kind=='change'
    d=build_details(SPEC,reps,a)
    assert d['attempts'][3]['metrics']['pattern_rmse_deg']>12
    assert d['attempts'][3]['t_start']==4

def test_missing_curve_breaks_pattern_confirmation():
    changed=[90+80*(abs(i-50)/50)**5 for i in range(101)]
    reps=[rep(i) for i in range(1,4)]+[rep(4,curve=changed),rep(5,curve=[None]*101),rep(6,curve=changed)]
    a=analyze_session(SPEC,reps)
    assert a.change_attempt is None and a.verdict(5).role=='uncertain'

def test_two_reference_reps_use_scalar_detector_only():
    a=analyze_session(SPEC,[rep(i) for i in range(1,5)],baseline_reps=2)
    assert a.pattern_model is None and a.status=='ok'
