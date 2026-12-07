"""Regressions for the 1.1 reliability pass; no physical camera needed."""
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from formcheck import jobs
from formcheck.history import history_entries

ROOT = Path(__file__).resolve().parents[1]


def test_camera_disconnect_archives_partial_and_is_not_done(tmp_path, monkeypatch):
    class Capture:
        reads = 0
        released = False
        def isOpened(self): return True
        def get(self, *_): return 30.0
        def set(self, *_): return True
        def read(self):
            self.reads += 1
            return (True, np.zeros((100, 100, 3), dtype=np.uint8)) if self.reads == 1 else (False, None)
        def release(self): self.released = True
    class Pose:
        def process(self, *_): return None
        def close(self): pass
    cap = Capture()
    monkeypatch.setattr(jobs, '_open_webcam', lambda *_: cap)
    monkeypatch.setattr(jobs, '_make_pose', lambda *_: Pose())
    j = jobs.Job('live', 'curl', tmp_path, countdown=0)
    j._run()
    assert cap.released
    assert j.state == 'error' and j.error_code == 'camera_disconnected'
    assert j.result['interrupted'] is True
    row, = history_entries(tmp_path)
    assert row['interrupted'] is True and row['counted'] == 0
    assert 'summary.json' in row['available_files']
    assert 'reps.csv' not in row['available_files']
    assert 'partial results' in (j.out_dir/'report.html').read_text().lower()


def test_normal_stop_is_not_disconnection(tmp_path, monkeypatch):
    class Capture:
        def isOpened(self): return True
        def get(self, *_): return 30.0
        def set(self, *_): pass
        def read(self): return True, np.zeros((100, 100, 3), dtype=np.uint8)
        def release(self): pass
    class Pose:
        def process(self, *_): return None
        def close(self): pass
    monkeypatch.setattr(jobs, '_open_webcam', lambda *_: Capture())
    monkeypatch.setattr(jobs, '_make_pose', lambda *_: Pose())
    j = jobs.Job('live','curl',tmp_path,countdown=0)
    frames = j._frames()
    next(frames); j.stop()
    assert list(frames) == [] and not j.interrupted


def test_progress_profile_isolation_and_completed_totals():
    node = shutil.which('node')
    if not node: pytest.skip('Node.js is needed for the independent progress JS test')
    js = (ROOT/'formcheck/web/static/fc-progress.js').read_text()
    run = '''
const assert=require('node:assert/strict');
const row=(p,e,n,mode='live',interrupted=false)=>({group:{profile_id:p},exercise:e,counted:n,mode,interrupted,created:'2026-12-07'});
const rows=[row('a','curl',4),row('b','squat',5),row('a','squat',0),row('a','squat',8,'demo'),row('a','squat',3,'live',true)];
assert.equal(window.FP.achievements(rows,'a').find(x=>x.key==='both').done,false);
assert.equal(window.FP.achievements(rows,'b').find(x=>x.key==='both').done,false);
assert.equal(window.FP.stats(rows).sets,2);
assert.equal(window.FP.stats(rows).reps,9);
assert.equal(window.FP.stats(rows,true).sets,1);
assert.equal(window.FP.statusKey(rows[4]),'interrupted');
'''
    subprocess.run([node,'-e','global.window={};\n'+js+run],check=True)


def test_file_inventory_excludes_missing_and_symlinks(tmp_path):
    p=tmp_path/'20261207-010000_curl_live_0123456789';p.mkdir()
    (p/'summary.json').write_text(json.dumps({'meta':{},'analysis':{'counted_reps':0}}))
    (p/'report.html').write_text('report')
    assert history_entries(tmp_path)[0]['available_files']==['report.html','summary.json']
