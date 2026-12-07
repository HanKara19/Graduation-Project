"""Focused v0.5 development checks; full integration suite remains separate."""
import pytest
from formcheck.dashboard import dashboard
from formcheck.history import compare_entries
from formcheck.recording import LocalReplay


def test_dashboard_excludes_uncertain_from_deviation_counts():
    rows=[dict(role='compared', status='counted', deviations=[{'metric':'duration_s'}], rules={'x':'fail'}, missing_ratio=.1),
          dict(role='uncertain', status='counted', deviations=[], rules={'x':'unknown'}, missing_ratio=.4),
          dict(role='partial', status='incomplete', deviations=[{'metric':'depth_knee_min'}], rules={'x':'pass'}, missing_ratio=0.)]
    d=dashboard(rows,1,3)
    assert d['attempts']==3 and d['assessed_complete']==1 and d['uncertain']==1
    assert d['incomplete']==1 and d['confirmation_gap']==2
    assert d['rules']=={'pass':1,'fail':1,'unknown':1}
    assert d['deviation_counts']=={'duration_s':1,'depth_knee_min':1}


def test_compare_same_exercise_only():
    a={'id':'a','exercise':'squat','mode':'demo','counted':12,'baseline_size':3,'version':'0.5','model':'synthetic'}
    b=dict(a,id='b',counted=10)
    assert compare_entries([a,b],'a','b')['differences']==['counted']
    with pytest.raises(ValueError): compare_entries([a,dict(b,mode='upload')],'a','b')
    with pytest.raises(ValueError): compare_entries([a,dict(b,exercise='curl')],'a','b')
    with pytest.raises(ValueError): compare_entries([a,b],'a','a')


def test_replay_mapping_uses_encoded_frame_index(tmp_path):
    r=LocalReplay(tmp_path,True);r.times=[0.,.12,.25,.51,.7]
    assert r.interval(.12,.51)==pytest.approx([1/15,4/15],abs=.001)
    assert r.interval(.12,.8) is None


def test_replay_disabled_by_default_does_not_write(tmp_path):
    r=LocalReplay(tmp_path,False);r.add(0,None)
    assert r.finish()['available'] is False
    assert not r.path.exists()
