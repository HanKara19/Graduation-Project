"""Endpoint regression checks for the later Flask integration stage."""
import json
import pytest
pytest.importorskip('flask')
from formcheck.webapp import create_app


def make_session(root, ident, exercise='squat', mode='demo'):
    name=f'20261203-010000_{exercise}_{mode}_{ident}'
    p=root/name;p.mkdir(parents=True)
    (p/'summary.json').write_text(json.dumps({'meta':{'created':'2026-12-03T01:00:00'},'analysis':{'status':'ok','counted_reps':12}}))
    (p/'report.html').write_text('report')
    (p/'replay.webm').write_bytes(b'video')
    return name,p


def test_compare_and_delete_completed_session(tmp_path):
    a,p=make_session(tmp_path,'0123456789')
    b,q=make_session(tmp_path,'012345678a')
    client=create_app(out_base=str(tmp_path)).test_client()
    assert client.get('/api/compare',query_string={'left':a,'right':b}).status_code==200
    url=f'/api/history/{a}/delete'
    assert client.post(url,json={'confirm':b}).status_code==400
    assert client.post(url,json={'confirm':a},headers={'Origin':'https://example.com'}).status_code==403
    assert client.post(url,json={'confirm':a}).status_code==200
    assert not p.exists() and q.exists()
    assert client.get(f'/archive/{a}/replay.webm').status_code==404
