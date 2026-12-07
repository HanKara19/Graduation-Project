"""Regression checks for v0.7 without the physical camera or real pose model."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import io
import json
import math
import cv2
import numpy as np
import pytest
from formcheck import jobs
from formcheck.history import compare_entries
from formcheck.timing import VideoClock, valid_fps
from formcheck import pose
from formcheck.synthetic import SyntheticConfig, generate


def test_unknown_comparison_is_not_a_difference():
    a = dict(id='a', exercise='squat', mode='demo', counted=12, persistence=2)
    b = dict(a, id='b', counted=10, persistence=None)
    c = compare_entries([a,b], 'a','b')
    assert c['differences'] == ['counted']
    assert 'persistence' in c['unknown']


def test_video_clock_variable_and_missing_timestamps():
    clock = VideoClock(25)
    assert [clock.update(t) for t in (100,140,200)] == pytest.approx([0,.04,.1])
    assert clock.update(0) == pytest.approx(.14)
    assert clock.update(float('nan')) == pytest.approx(.18)
    assert clock.update(320) == pytest.approx(.22)
    assert clock.fallback_frames == 2
    assert valid_fps(float('nan')) == 30


def test_model_download_concurrent_and_cache(tmp_path, monkeypatch):
    calls=[]
    def open_url(url, timeout):
        calls.append(url)
        return io.BytesIO(b'x'*2048)
    monkeypatch.setattr(pose.urllib.request,'urlopen',open_url)
    with ThreadPoolExecutor(max_workers=4) as pool:
        paths=list(pool.map(lambda _:pose.ensure_model('lite',tmp_path),range(4)))
    assert len(set(paths))==1 and len(calls)==1
    assert paths[0].stat().st_size==2048
    assert not list(tmp_path.glob('*.part'))


def test_model_download_failure_cleanup(tmp_path, monkeypatch):
    monkeypatch.setattr(pose.urllib.request,'urlopen',lambda *a,**k:io.BytesIO(b'bad'))
    with pytest.raises(RuntimeError):pose.ensure_model('full',tmp_path)
    assert not list(tmp_path.iterdir())


def test_job_releases_capture_if_pose_fails(tmp_path, monkeypatch):
    class Capture:
        released=False
        def isOpened(self):return True
        def get(self,*a):return 30.
        def release(self):self.released=True
    cap=Capture()
    monkeypatch.setattr(jobs.cv2,'VideoCapture',lambda *a:cap)
    def bad(*a):raise RuntimeError('pose model failed')
    monkeypatch.setattr(jobs,'_make_pose',bad)
    j=jobs.Job('upload','squat',tmp_path,video_path=tmp_path/'test.mp4')
    with pytest.raises(RuntimeError):list(j._frames())
    assert cap.released


def test_empty_video_reports_error_and_removes_upload(tmp_path, monkeypatch):
    class Capture:
        released=False
        def isOpened(self):return True
        def get(self,*a):return 30.
        def read(self):return False,None
        def release(self):self.released=True
    class Pose:
        closed=False
        def close(self):self.closed=True
    cap,p=Capture(),Pose()
    monkeypatch.setattr(jobs.cv2,'VideoCapture',lambda *a:cap)
    monkeypatch.setattr(jobs,'_make_pose',lambda *a:p)
    path=tmp_path/'bad.mp4';path.write_bytes(b'bad')
    j=jobs.Job('upload','squat',tmp_path,video_path=path)
    j._run()
    assert j.state=='error' and j.error_code=='video'
    assert cap.released and p.closed and not path.exists()


def test_preview_size_preserves_aspect(tmp_path):
    j=jobs.Job('demo','squat',tmp_path)
    j._publish(np.zeros((1080,1920,3),np.uint8))
    _,data=j.latest_jpeg()
    image=cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR)
    assert image.shape[:2]==(540,960)


def test_real_file_job_with_synthetic_pose(tmp_path, monkeypatch):
    frames,_=generate(SyntheticConfig(exercise='squat'))
    path=tmp_path/'test.mp4'
    writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*'mp4v'),30,(320,240))
    assert writer.isOpened()
    for _ in frames:writer.write(np.zeros((240,320,3),np.uint8))
    writer.release()
    class FakePose:
        def __init__(self):self.i=0;self.closed=False
        def process(self,frame,ts):
            lm=frames[self.i][1];self.i+=1;return lm
        def close(self):self.closed=True
    p=FakePose();monkeypatch.setattr(jobs,'_make_pose',lambda *a:p)
    job=jobs.Job('upload','squat',tmp_path,video_path=path,original_name='test.mp4')
    job._run()
    assert job.state=='done',job.error
    assert job.result['counted']==12
    assert p.closed and not path.exists()
    assert (job.out_dir/'report.pdf').read_bytes().startswith(b'%PDF')
    assert (job.out_dir/'report_tr.pdf').read_bytes().startswith(b'%PDF')
    json.dumps(job.status(),allow_nan=False)


def test_registry_prevents_second_live_job(tmp_path):
    reg=jobs.JobRegistry()
    candidates=[jobs.Job('live','curl',tmp_path) for _ in range(8)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        result=list(pool.map(reg.reserve,candidates))
    assert sum(result)==1
