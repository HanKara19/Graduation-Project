"""FormCheck 1.6: interface additions that need data from the server."""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "formcheck" / "web"


@pytest.mark.parametrize("exercise", ["squat", "curl", "pushup"])
def test_status_gives_the_live_meter_its_count_line(tmp_path, monkeypatch, exercise):
    import formcheck.jobs as jobs
    from formcheck.exercises import get_exercise
    monkeypatch.setattr(jobs, "DEMO_REALTIME", False)
    j = jobs.Job("demo", exercise, tmp_path).start()
    j._thread.join(60)
    s = j.status()
    th = get_exercise(exercise).thresholds
    assert s["count_angle"] == th.count and s["top_angle"] == th.top
    assert 0 < s["count_angle"] < s["top_angle"] <= 180
    json.dumps(s, allow_nan=False)


def test_result_page_order_and_new_blocks():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    # headline verdict before the tiles, rep chart after the rep strip, extra cards below the comparison
    assert html.index('id="resVerdict"') < html.index('id="resTiles"') < html.index('id="resBeads"') < html.index('id="repChart"') < html.index('id="cmpBody"')
    assert html.index('id="cmpBody"') < html.index('class="grid g3 resmore"') < html.index('id="resTempo"')
    # live: chips in the counter card, meter and standing outline on the video
    assert html.index('id="repNum"') < html.index('id="liveBeads"') < html.index('id="gaugeWrap"')
    for el in ('id="meterWrap"', 'id="ghost"', 'id="coachBox"'):
        assert el in html


def test_footer_is_the_same_on_every_page():
    feet = {p: next(l for l in (WEB / p).read_text(encoding="utf-8").splitlines() if "fc-foot" in l)
            for p in ("index.html", "history.html", "research.html")}
    assert len(set(feet.values())) == 1, feet
    assert "İstanbul Nişantaşı University" in feet["index.html"]


def test_no_css_class_shadows_a_button_style():
    css = (WEB / "static" / "fc.css").read_text(encoding="utf-8")
    # 1.6 bug found in the browser: a bare ".ghost{position:absolute...}" also matched ".btn.ghost"
    for name in ("ghost", "primary", "secondary", "danger", "big"):
        assert f"\n.{name}{{" not in css and not css.startswith(f".{name}{{"), name
