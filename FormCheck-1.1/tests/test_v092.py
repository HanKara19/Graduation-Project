"""v0.9.2 analysis changes: warm-up reps and repetition time no longer gating the starting form."""
from formcheck.analysis import LiveFeedback, analyze_session
from formcheck.details import build_details
from formcheck.exercises import get_exercise
from formcheck.reps import RepRecord
from formcheck.session import Session
from formcheck.synthetic import SyntheticConfig, generate

SQUAT = get_exercise('squat')
CURL = get_exercise('curl')


def squat_rep(n, depth=90, duration=1.0):
    r = RepRecord(n, 'counted', float(n), float(n + 1), dict(depth_knee_min=depth, knee_rom=80, hip_min=85,
                  trunk_lean_max=25, duration_s=duration, knee_top=170), 30, 0)
    r.curve = [90 + 1.6 * abs(i - 50) for i in range(101)]
    return r


def curl_rep(n, peak=48, duration=2.0):
    r = RepRecord(n, 'counted', float(n), float(n + 1), dict(peak_flexion=peak, extension=155, elbow_rom=105,
                  upper_arm_drift_max=17, trunk_swing=3, duration_s=duration), 30, 0)
    r.curve = [peak + 2.1 * abs(i - 50) for i in range(101)]
    return r


def test_pause_at_the_top_no_longer_makes_the_starting_form_unstable():
    # The real 7 December 2026 live curl: angles stable, times 2.1 / 2.1 / 6.7 s.
    reps = [curl_rep(1, 47, 2.11), curl_rep(2, 53, 2.12), curl_rep(3, 51, 6.69), curl_rep(4, 47), curl_rep(5, 52)]
    a = analyze_session(CURL, reps)
    assert a.baseline_quality['status'] == 'ready'
    dur = next(m for m in a.baseline_quality['metrics'] if m['metric'] == 'duration_s')
    assert dur['stable'] is False and dur['gates'] is False
    assert a.status != 'no_baseline'


def test_angle_spread_still_makes_the_starting_form_unstable():
    reps = [squat_rep(1, 80), squat_rep(2, 110), squat_rep(3, 90), squat_rep(4), squat_rep(5)]
    a = analyze_session(SQUAT, reps)
    assert a.baseline_quality['status'] == 'unstable' and a.status == 'no_baseline'


def test_default_has_no_warmup_and_keeps_v091_behaviour():
    a = analyze_session(SQUAT, [squat_rep(i) for i in range(1, 7)])
    assert a.baseline_reps == [1, 2, 3] and a.warmup_reps == []


def test_warmup_rep_is_measured_but_neither_reference_nor_compared():
    reps = [squat_rep(1, 120)] + [squat_rep(i) for i in range(2, 8)]   # an odd first rep
    a = analyze_session(SQUAT, reps, warmup=1)
    assert a.warmup_reps == [1] and a.baseline_reps == [2, 3, 4]
    assert a.attempt_verdict(1).role == 'warmup' and a.change_attempt is None and a.status == 'ok'
    # without the warm-up the odd first rep spoils the reference
    assert analyze_session(SQUAT, reps).baseline_quality['status'] == 'unstable'
    d = build_details(SQUAT, reps, a)
    assert d['attempts'][0]['role'] == 'warmup'
    assert d['insights']['consistency']['post_baseline'] == 3


def test_live_feedback_announces_warmup_and_agrees_with_final_analysis():
    reps = [squat_rep(1, 120)] + [squat_rep(i) for i in range(2, 6)] + [squat_rep(6, 112), squat_rep(7, 113)]
    live = LiveFeedback(SQUAT, warmup=1)
    kinds = [live.on_rep(r).kind for r in reps]
    assert kinds[:5] == ['warmup', 'building', 'building', 'baseline_ready', 'consistent']
    assert kinds[-1] == 'change'
    a = analyze_session(SQUAT, reps, warmup=1)
    assert (a.change_attempt, a.confirmation_attempt) == (6, 7) == (live.change_attempt, 7)


def test_session_records_warmup_in_meta(tmp_path):
    frames, _ = generate(SyntheticConfig(exercise='curl', seed=3))
    s = Session(CURL, warmup=1)
    for t, lm in frames:
        s.feed(t, lm)
    a, paths = s.finish(tmp_path, {'mode': 'demo', 'model': 'synthetic'})
    assert a.warmup_reps == [1] and a.baseline_reps == [2, 3, 4]
    import json
    summary = json.loads(paths['summary'].read_text(encoding='utf-8'))
    assert summary['meta']['warmup'] == 1
    assert summary['analysis']['warmup_reps'] == [1]
