"""Processing-speed measurement and the shared tracking-gap limit."""

from formcheck.calibration import CameraReadiness
from formcheck.exercises import get_exercise
from formcheck.performance import SLOW_FPS, PerfMeter, too_slow_fps
from formcheck.synthetic import SyntheticConfig, generate

SPEC = get_exercise("squat")


def feed(meter, fps, seconds, proc_ms=10.0):
    n = int(fps * seconds)
    for i in range(n):
        meter.frame(i / fps, proc_ms / 1000, i / fps)


def test_fast_live_processing_is_ok():
    m = PerfMeter(live=True, model="full", max_gap_s=0.7)
    feed(m, 25, 4)
    st = m.status()
    assert 24 <= st["fps"] <= 26 and st["level"] == "ok" and st["suggest_lite"] is False


def test_slow_live_processing_suggests_lite():
    m = PerfMeter(live=True, model="full", max_gap_s=0.7)
    feed(m, 5, 8)
    st = m.status()
    assert st["level"] == "slow" and st["suggest_lite"] is True
    assert too_slow_fps(0.7) < 5 < SLOW_FPS


def test_too_slow_is_reported_and_gaps_counted():
    m = PerfMeter(live=True, model="lite", max_gap_s=0.7)
    feed(m, 1.0, 40)
    st, sm = m.status(), m.summary()
    assert st["level"] == "too_slow" and st["suggest_lite"] is False  # already lite
    assert sm["gaps_over_tracking_limit"] > 0 and sm["max_analysis_gap_s"] >= 0.99


def test_uploads_never_get_live_speed_advice():
    m = PerfMeter(live=False, model="full", max_gap_s=0.7)
    feed(m, 3, 20)
    assert m.status()["level"] == "ok"


def test_summary_values():
    m = PerfMeter(live=True, model="full", max_gap_s=0.7)
    for i in range(11):
        m.frame(i * 0.1, 0.02 if i < 10 else 0.5, i * 0.1)
    s = m.summary()
    assert s["frames_processed"] == 11 and abs(s["average_processed_fps"] - 10) < 0.01
    assert s["median_frame_ms"] == 20.0 and s["p95_frame_ms"] == 500.0
    assert abs(s["processing_time_s"] - 1.0) < 1e-9


def test_readiness_uses_the_tracker_gap_limit():
    frames, _ = generate(SyntheticConfig(n_reps=1, onset_rep=None))
    r = CameraReadiness(SPEC)
    assert r.max_gap_s == SPEC.thresholds.max_gap_s == 0.7
    lm = frames[0][1]
    for i in range(20):
        r.update(i * 0.3, lm)
    assert r.status()["ready"]
    assert not r.update(19 * 0.3 + 0.8, lm)   # 0.8 s gap > 0.7 s: start again
