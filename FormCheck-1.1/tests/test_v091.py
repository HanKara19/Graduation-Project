"""Regression checks for v0.9.1 research validity fixes."""
import pytest
from formcheck.analysis import analyze_session, build_baseline
from formcheck.research.evaluate import evaluate_set, summarize, map_attempt_to_label, match_intervals
from formcheck.research import experiment as X
from formcheck.research.methods import Config, decide
from formcheck.reps import RepRecord
from test_v09_research import lab, sysset
from test_regressions import SPEC, rec, base


def test_onset_never_maps_to_distant_or_duplicate_movement():
    label = lab('x', 'P01', 'squat', [(0, 2), (3, 5)], onset=2)
    system = sysset([(0, 2), (3, 5), (100, 102)], change=True, onset=3, confirm=3)
    row = evaluate_set(label, system)
    assert row['system_onset'] is None and row['onset_unmatched']
    assert row['onset_error'] is None and row['confirmation_latency'] is None
    assert summarize([row])['change_onset']['overall_onset_within_1_accuracy'] == 0
    duplicate = sysset([(0, 2), (3, 5), (3.1, 4.9)], change=True, onset=3)
    assert map_attempt_to_label(label, duplicate, 3) is None
    assert match_intervals([(0, 2)], [(0, 100)]) == {}


def test_abstention_penalized_in_overall_metrics():
    rows = []
    for i in range(4):
        l = lab('x'+str(i), 'P01', 'squat', [(0, 2), (3, 5)], onset=2 if i<3 else None)
        s = sysset([(0, 2), (3, 5)], change=True, onset=2, confirm=2) if i==0 else sysset([(0, 2), (3, 5)], status='abstain')
        rows.append(evaluate_set(l,s))
    g = summarize(rows); c = g['change_set_level']
    assert c['selective_recall'] == 1 and c['overall_detection_recall'] == pytest.approx(1/3)
    assert c['overall_detection_f1'] == .5 and c['decision_coverage'] == .25
    assert c['negative_abstentions'] == 1 and c['tn'] == 0
    assert g['change_onset']['overall_onset_within_1_accuracy'] == pytest.approx(1/3)


def test_last_deviation_is_uncertain():
    reps = base() + [rec(4), rec(5,depth=110)]
    a = analyze_session(SPEC,reps)
    assert a.status == 'uncertain' and a.possible_change_attempt == 5
    assert decide(SPEC,reps,Config('M5',3,2)).status == 'abstain'


def test_fixed_tolerance_and_method_specific_coverage():
    reps = [rec(i,duration=6) for i in range(1,4)]
    b = build_baseline(SPEC,reps,k=0,fixed_tolerance=True)
    assert b['duration_s'].threshold == SPEC.metric('duration_s').min_tolerance
    r = base() + [rec(4), rec(5)]
    assert decide(SPEC,r,Config('M5',3,2)).coverage == 1
    assert decide(SPEC,r,Config('M5',5,2)).coverage == 1 # baseline observations count as assessed
    assert decide(SPEC,r,Config('M5',6,2)).coverage == 0


def test_m1_not_initial_violation_and_gap_breaks_persistence():
    bad = [rec(i,depth=130) for i in range(1,4)]
    assert decide(SPEC,bad,Config('M1',None,2)).change is False
    gap = RepRecord(None,'incomplete',0,1,{},20,0)
    r = base()+[rec(4,depth=130),gap,rec(5,depth=130)]
    d = decide(SPEC,r,Config('M1',None,2))
    assert d.change is None and d.coverage == pytest.approx(5/6)


def test_test_grid_is_blocked(tmp_path):
    with pytest.raises(X.ExperimentError,match='calibration'):
        X.compare(tmp_path,'test')
    with pytest.raises(X.ExperimentError,match='frozen'):
        X.test(tmp_path)


def test_selection_penalizes_low_coverage():
    def g(f1,coverage):
        return {'all':{'change_set_level':{'overall_detection_f1':f1,'decision_coverage':coverage,'overall_false_alarm_rate':0},'change_onset':{'overall_onset_within_1_accuracy':1}}}
    assert X._score(g(.95,1)) > X._score(g(1,.3))
