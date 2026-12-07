"""Synthetic live/final consistency regression, without report-generation overhead."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from formcheck.analysis import analyze_session
from formcheck.exercises import get_exercise
from formcheck.session import Session
from formcheck.synthetic import SyntheticConfig, generate


def main():
    n = 0
    for exercise in ('squat', 'curl'):
        for seed in range(15):
            for onset in (None, 6, 8):
                for persistence in (1, 2, 3):
                    cfg = SyntheticConfig(exercise=exercise, seed=seed, onset_rep=onset,
                                          partial_before_rep=4 if seed % 2 else None,
                                          dropout_prob=.03 if seed % 3 else 0.0)
                    frames, _ = generate(cfg)
                    session = Session(get_exercise(exercise), persistence=persistence)
                    for t, lm in frames:
                        session.feed(t,lm)
                    for r in session.tracker.finish():
                        ev = session.live.on_rep(r)
                        ev.attempt = session._attempt_number(r)
                        session.events.append((r,ev))
                    a = analyze_session(session.spec, session.tracker.reps, persistence=persistence)
                    first = next((e.attempt for _,e in session.events if e.kind in ('change','partial_change')), None)
                    assert first == a.confirmation_attempt, (cfg,persistence,first,a.confirmation_attempt)
                    assert session.live.change_attempt == a.change_attempt, (cfg,persistence)
                    n += 1
    print(f'{n}/{n} synthetic scenarios: live and final onset/confirmation agree.')

if __name__ == '__main__':
    main()
