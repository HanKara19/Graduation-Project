# FormCheck 1.4 (analysis engine 0.9.2; new exercise: push-up)

The squat and curl decision is unchanged: `tools/benchmark.py` is still identical to
`benchmark_v091.txt`. Push-up is new and, like everything else, validated only on
generated data so far.

## 1. Angle arc on the video

The live and uploaded video now draws an arc between the two segments at the measured
joint (knee for squats, elbow for curls and push-ups) and writes the angle next to it.
It is the same 2-D image angle the analysis uses; it is drawn only when all three points
are visible. (`draw.py` `draw_angle_arc`)

## 2. Reference set

*Use this set as my reference* (Results and Research) marks a real set as the profile's
reference for that exercise (and arm). Later sets show, next to their own result:
* how many counted reps were outside the reference's range (median ± the reference's own
  tolerance, in the direction that counts as a change), per measurement;
* their starting form compared with the reference's starting form.
Stored in `results/references.json`; Progress tags the reference. Demo sets and sets
without a starting form cannot be a reference. `GET/POST /api/reference/<session>`.

## 3. Threshold calibration from labelled sets

`python -m formcheck calibrate --results results --labels labels.csv -e squat [--apply]`

For each basic check the set's typical value (median of its counted reps) is compared with
the good/bad label; the threshold with the best **balanced accuracy** is searched in the
check's direction. A suggestion is made only if it reaches 65 % balanced accuracy, is at
least 5 points better than the current threshold and stays ≥ 65 % in **leave-one-subject-out**
testing. Otherwise the report says why the current value is kept ("labels not separated by
this check", "not stable across people", "too few sets"). Writes a text report, JSON and a
chart to `models/`; `--apply` writes `models/calibration_<exercise>.json`, which the app and
CLI load at start (only thresholds change; deleting the file restores the built-in values).
Session metadata records the thresholds used (`meta.rule_thresholds`, `meta.calibration`).
Check names in the interface and the guide now show the threshold in use.

## 4. Workout report (PDF)

Progress → *Change across the sets of a workout* → *Workout report (PDF)*: all real sets of
one workout, per exercise a table of the sets, their starting forms side by side, and the
set-to-set chart; English or Turkish (report language setting). `GET /api/workout_report/<id>.pdf`.

## 5. New exercise: push-up (side view)

| | |
|---|---|
| Joints | shoulder, elbow, wrist, hip, ankle (side view, camera at floor-to-hip height) |
| Counting | elbow angle: start above 150°, counted when it goes below 110° |
| Metrics | depth (min elbow angle), elbow range, arm extension at the top, body line bend (shoulder–hip–ankle, 0° = straight), repetition time (information only) |
| Checks | depth ≤ 100°, arms straightened ≥ 155°, body line bend ≤ 20° |
| Recognition | body close to horizontal (trunk ≥ 50° from vertical) and elbow range ≥ 40° |

Synthetic push-ups (`synthetic.py`), the guide animation, Turkish reports, Progress filter and
the CLI/research tools support it. The research protocol and labelling tool stay squat/curl.
`benchmark_v14_pushup.txt`: 30/30 counts, 0/30 false changes, onset found 1–2 reps late — on
generated data whose drift was chosen so that the shallowest late reps still count; this says
nothing about real push-ups.

## Verification

| Check | Result |
|---|---|
| `python -m pytest -q` | 199 passed |
| `node --test tests/js/*.test.mjs` | 27 passed |
| `python tools/browser_e2e.py` | 17 flows passed (now also: push-up guide + demo, reference set, workout PDF) |
| `python tools/benchmark.py` vs `benchmark_v091.txt` | identical |
| `python tools/check_live_final.py` | 270/270 |

## Not verified

Push-up on real people, the calibration on the real dataset (it needs your labelled
videos), the arc on a real camera image.
