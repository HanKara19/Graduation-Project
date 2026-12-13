# FormCheck 1.2 (analysis engine 0.9.2)

1.2 adds the features planned after the comparison with similar projects
(Pose Trainer, the LearnOpenCV AI fitness trainer, the 2026 "markerless pose
estimation for resistance training" study, Formulift, commercial camera
coaches) and fixes what the first real webcam tests on 7 December 2026 showed.
Nothing here claims accuracy on real people; that still needs the experiment
protocol or the public dataset steps below.

## 1. Analysis 0.9.2 (two changes, both visible in every report)

| Change | Why | Default |
|---|---|---|
| **Warm-up reps.** The first N usable reps are counted and checked but are neither part of the starting form nor compared. | The first repetitions of a set vary most (start-up effects; also reported by the 2026 markerless study). In the real 7 Dec live curl the starting form failed because of the first reps. | App and CLI: 1 (setting 0–2). `analyze_session` default stays 0, so research runs and `benchmark_v091.txt` are unchanged. |
| **Repetition time no longer makes the starting form "unstable".** It is still measured, compared and reported; its spread is shown as "information only". | Real 7 Dec live curl: all angle metrics were stable, but rep times of 2.1 / 2.1 / 6.7 s (a pause at the top) rejected the whole set. | Always on. |

* `tools/benchmark.py` (no warm-up) output is **identical** to `benchmark_v091.txt` (`benchmark_v092.txt`).
* `tools/benchmark.py 30 --warmup 1` → `benchmark_v092_warmup1.txt`: same counts, onsets and
  false-change rate; "no change" sets are decided 30/30 instead of 21/30 and 16/30. This is
  mostly because the generated partial movement (before rep 4) now falls inside the
  starting-form window, not because detection improved. Do not report it as an accuracy gain.
* New role `warmup` in CSV/JSON/HTML/PDF ("Isınma" in Turkish), a "W" bead, its own legend entry.

## 2. Get Ready: why the analysis waits

The 7 Dec live squat recorded 0 reps: the analysis waited the whole time for a
visible starting position (frames analysed: 0). The page now says why:

* **Missing joints by name** ("Not visible: ankle") instead of only "not visible".
* **Side-view estimate** (new check row): shoulder and hip separation relative to the torso
  length; side ≤ 0.35, angled ≤ 0.65, otherwise facing the camera. Guidance only: it does not
  change when the analysis starts. (In 1.1 side view was not measured at all.)
* **Waiting reason under the countdown**: step into the picture / joints not visible / stand
  up straight / let the arm hang straight.
* **First press of "I'm ready" only warns** when a check is not green and lists which;
  the second press ("Start anyway") starts the countdown.

## 3. Train and Results

* **Technique checks, live**: "5 of 7 counted reps passed every check · most often missed: …".
  A check that could not be measured counts as "not measured", never as passed.
* **Tempo** of the selected rep (descent / near bottom / ascent, or flexion / near peak /
  extension) next to the starting form, on the Results page (was Research only).
* **Rest timer** after a live set (60/90/120 s, sound at the end) and **Start next set** with the
  same exercise, profile and workout, so Progress can compare the sets.

## 4. Exercise guide

"Correct form guide" on Home and Get Ready: an animated side-view figure (same geometry
as the synthetic demo), a "typical mistake" view, the checks with the **same limits as
`exercises.py`** (a test keeps them in step) and the camera setup.

## 5. Phone camera, both arms, automatic recognition

* **Phone as camera**: Advanced settings → phone camera address (IP Webcam / DroidCam,
  `http://`, `https://` or `rtsp://` only). DroidCam/Iriun can also appear as an ordinary camera
  number. Saved metadata keeps only scheme, host and port (no credentials, no path).
* **Both arms, alternating curl (experimental)**: a second session follows the other body side
  on the same frames; each arm gets its own starting form, result, report and session folder
  (`meta.arm`, `meta.pair`). Results has a left/right switch; Progress and Research show the arm.
  Recommended view ~45°; elbow angles seen at an angle are less reliable than from the side.
* **Automatic exercise recognition** (uploads and demo): squat if the knee angle range ≥ 40°,
  curl if the elbow range ≥ 50° while the knee range ≤ 20° (5th–95th percentile, the same
  decision on two checks in a row). Frames are held until then and analysed normally. Not
  for the live camera, whose starting-position check needs the exercise in advance. If nothing
  is recognised the upload ends with "Exercise not recognised".

## 6. Research additions (descriptive, never part of the decision)

* **2-D vs 3-D angle**: MediaPipe world landmarks give a 3-D primary angle per movement
  (`primary_3d` in details/records, `meta.angles_3d` summary). Shows how much the camera angle
  may distort the 2-D angles that the decision uses.
* **DTW curve distance** next to the RMSE (Sakoe-Chiba band 10 %): forgives a movement that is
  only faster or slower in one phase.
* **`python -m formcheck batch`**: analyses every video in a folder (e.g. the public dataset);
  each becomes a normal session in Progress/Research (`meta.batch`, `meta.source_path`).
* **Experimental ML classifier** (`formcheck/research/ml.py`, numpy only): set-level features
  (median and IQR of every metric, share of failed checks, missing ratio), balanced L2 logistic
  regression, **leave-one-subject-out** evaluation when subject ids exist, majority-class
  accuracy always reported next to it. `ml labels` guesses good/bad and subject ids from file
  names into a CSV that a person must review; `ml train`; `ml predict`. The Research page shows
  the estimate when `models/ml_<exercise>.json` exists. The synthetic test only proves the
  pipeline; it says nothing about real accuracy.

## Using the public dataset (Mendeley, CC BY 4.0)

"A Multi-View Raw Video Dataset of Seven Fitness Exercises with Good/Bad Form Labels"
(26 subjects; front, side and diagonal phone videos; includes bodyweight squat and
alternating dumbbell bicep curl): https://data.mendeley.com/datasets/kgbb3yn47p/3

```bash
python -m formcheck batch --input-dir data/side/squat -e squat --out results
python -m formcheck batch --input-dir data/side/curl  -e curl  --out results
python -m formcheck ml labels --results results --out labels.csv     # open and check it
python -m formcheck ml train  --results results --labels labels.csv -e squat
```

Use side-view videos for the consistency analysis. Labels are per video, not per rep.

## Verification of this version

| Check | Result |
|---|---|
| `python -m pytest -q` | 184 passed |
| `node --test tests/js/*.test.mjs` | 24 passed |
| `python tools/browser_e2e.py` | 16 flows passed (14 updated + 2 new 1.2 flows; simulated camera and pose model) |
| `python tools/benchmark.py` vs `benchmark_v091.txt` | identical |
| `python tools/check_live_final.py` | 270/270 live and final decisions agree |

## Still not verified

* Real webcam, real person, Windows, phone camera stream, real 3-D world landmarks: the
  MediaPipe model loads and runs here, but no recording of a person was available.
* Orientation and recognition thresholds, and the ML classifier, on real recordings.
* Native-speaker review of the new texts in de, es, fr, it, pt, pl (`TRANSLATION_REVIEW.*`, 655 keys).
