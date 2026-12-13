# FormCheck 1.5: tested on 120 real gym videos

1.4 had been validated only on generated data. 1.5 is the first version checked on real
recordings: 120 side-view videos from the Mendeley exercise-quality dataset (squat, biceps
curl, push-up, good and bad). Full results: `REAL_DATA_EVALUATION.md`.

## Fixes (all found with the real videos)

1. **Glitch-proof form-error angles.** Trunk lean, upper-arm drift, body-line bend and trunk
   swing ignore landmark spikes of 1–2 frames, using a 5-frame running median. Example: a squat
   with 25–40° lean was reported at 102° because of a single glitch frame.
2. **Impossible poses are discarded.** Examples are a squat trunk past horizontal, a standing
   curl with the trunk tilted beyond 45°, or a push-up body bent beyond 70°. Such frames are
   treated as frames without a body, never as a technique error.
3. **Wrong side corrected once.** If the automatically chosen side is hardly visible while the
   other side is clearly visible, the side is switched once before the first counted rep.

Effect on good videos (false alarms of the technique checks): squat trunk lean 42 % → 6 %,
curl upper-arm drift 35 % → 12 %, curl trunk swing 35 % → 5 %, push-up body line 23 % → 10 %.
The number of sets with a starting form went from 10 to 23 (of 52 good sets).

## Also new

* `tools/real_data_eval.py`: caches the pose model's output per video, then replays it through
  the analysis in seconds. It also compares with another FormCheck folder (before/after) and
  finds duplicate dataset files.
* 9 new tests (`tests/test_v15.py`), 208 in total.

## Unchanged

* All check thresholds: the calibration tool found no change that holds across people.
* The synthetic benchmark (`tools/benchmark.py`, with and without warm-up) is identical to 1.4.
* The web interface.
