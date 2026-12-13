"""Synthetic benchmark: repetition counting and change detection.

Runs many generated sets (different random seeds, tracking dropouts, one
incomplete movement per set) and reports how often the program counted
correctly, raised a false change, how many sets received a decision (an
"uncertain" result is an abstention, not a correct "no change"), and the offset
between the injected and estimated onset.

    python tools/benchmark.py                 # 30 seeds, v0.9.1 settings (no warm-up rep)
    python tools/benchmark.py 30 --warmup 1   # app default since v0.9.2
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from formcheck.analysis import analyze_session  # noqa: E402
from formcheck.exercises import get_exercise  # noqa: E402
from formcheck.reps import RepTracker  # noqa: E402
from formcheck.synthetic import SyntheticConfig, generate  # noqa: E402


def run_one(exercise, seed, onset, warmup=0):
    frames, _ = generate(SyntheticConfig(exercise=exercise, seed=seed, onset_rep=onset,
                                         dropout_prob=0.03, partial_before_rep=4))
    spec = get_exercise(exercise)
    tr = RepTracker(spec)
    for t, lm in frames:
        tr.update(t, lm)
    tr.finish()
    a = analyze_session(spec, tr.reps, warmup=warmup)
    left_out_ok = [r.status for r in tr.reps if not r.counted] == ["incomplete"]
    decided = a.change_attempt is not None or a.status == "ok"
    return tr.counted, left_out_ok, a.change_attempt, a.confirmation_attempt, decided


def main(n_seeds=30, warmup=0):
    print(f"{'exercise':<8} {'scenario':<16} {'sets':>4} {'count ok':>9} {'partial rejected':>17} "
          f"{'false change':>13} {'decided':>9} {'onset offset':>15} {'confirm latency':>16}")
    for ex in ("squat", "curl"):
        for onset in (None, 6, 8):
            counts_ok = partial_ok = false_change = decided_n = 0
            delays = []
            confirmations = []
            for s in range(n_seeds):
                n, lo, ch, confirmed, decided = run_one(ex, s, onset, warmup)
                decided_n += decided
                counts_ok += n == 12
                partial_ok += lo
                if onset is None:
                    false_change += ch is not None
                elif ch is not None:
                    delays.append(ch - (onset + 1))
                    confirmations.append(confirmed - (onset + 1))
            if onset is None:
                scen, delay = "no change", "-"
            else:
                scen = f"change from rep {onset}"  # injected complete rep; one partial precedes it
                found = len(delays)
                delay = f"{min(delays)}-{max(delays)} ({found}/{n_seeds})" if delays else f"missed ({0}/{n_seeds})"
            latency = f"{min(confirmations)}-{max(confirmations)}" if confirmations else "-"
            fc = f"{false_change}/{n_seeds}" if onset is None else "-"
            print(f"{ex:<8} {scen:<16} {n_seeds:>4} {counts_ok:>5}/{n_seeds:<3} {partial_ok:>13}/{n_seeds:<3} "
                  f"{fc:>13} {decided_n:>5}/{n_seeds:<3} {delay:>15} {latency:>16}")


if __name__ == "__main__":
    args = sys.argv[1:]
    warm = 0
    if "--warmup" in args:
        i = args.index("--warmup")
        warm = int(args[i + 1])
        del args[i:i + 2]
    main(int(args[0]) if args else 30, warm)
