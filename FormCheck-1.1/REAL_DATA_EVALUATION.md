# FormCheck on real videos: Mendeley exercise-quality dataset (12 Dec 2026)

## Data

* Side views only (the angle FormCheck is designed for): squat, biceps curl, push-up,
  20 "good" and 20 "bad" videos each, **120 videos**, about 30 s, 810×1440, 15 fps.
  Real gyms: dim light, windows behind the person, mirrors, blurred faces.
* **10 pairs of byte-identical files** were found. 6 pairs carry *both* labels, for example
  `subject_023_squat_good_side.mp4` and `subject_023_squat_bad_side.mp4` are the same video.
  Copies with conflicting labels are all left out; same-label copies are kept once
  (`tools/real_data_eval.py` finds them automatically). **104 videos remain.**
* Labels describe a whole video ("good"/"bad"). They do not say which error a bad video
  shows or in which repetition.

## Method

`tools/real_data_eval.py` runs the pose model (MediaPipe full) once per video and caches the
landmarks. It then replays the cached frames through the app's tracker and analysis.
This takes seconds per run, so a code change can be measured on every video. The same tool
replays the cache with the 1.4 code for the comparison below. App settings: 1 warm-up
rep, 3 starting-form reps, a change confirmed after 2 reps.

## What the real videos showed, and the fixes in 1.5

| Problem seen in real videos | Example | Fix |
|---|---|---|
| Single-frame landmark glitches set the *maximum* of an angle | max trunk lean 102° in a squat whose frames are 25–40° | Form-error angles (trunk lean, upper-arm drift, body-line bend, trunk swing) use a 5-frame running median before the peak or range is taken. A glitch of 1–2 frames is ignored; a real lean that lasts longer is kept |
| The tracker sometimes returns a physically impossible skeleton | standing curl with the trunk at −77° for 20 frames | A plausibility check per exercise: squat trunk beyond horizontal (>90°), curl trunk >45° or upper arm >120° from the torso, or push-up body bend >70°. Such frames count as frames without a body |
| The side was chosen from the first frames and kept for the whole set | curl subject 002: the left arm was visible in 96 % of frames, but the hidden right arm was locked, so only 7 % of frames were usable | Before the first counted rep, a side that is hardly visible for 30 frames (<30 %) while the other side is clearly visible (≥80 %) is switched once. After a rep has been counted, or when the user chose the side, it is never switched |

## Results, 1.4 → 1.5 (104 videos, duplicates removed)

Good videos show the same technique throughout. A failed check on a good rep is therefore
a false alarm.

| | 1.4 | 1.5 |
|---|---|---|
| **Squat good (17):** reps failing "trunk lean" | 74/176 (42 %) | **10/163 (6 %)** |
| Squat good: sets with a starting form | 3 | **8** |
| **Curl good (16):** reps failing "upper-arm drift" | 34/98 (35 %) | **11/92 (12 %)** |
| Curl good: reps failing "trunk swing" | 34/98 (35 %) | **5/92 (5 %)** |
| Curl good: sets with a starting form | 2 | **7** |
| **Push-up good (19):** reps failing "body line" | 36/155 (23 %) | **16/153 (10 %)** |
| Push-up bad (18): reps failing "body line" | 41/75 (55 %) | 35/75 (47 %) |
| Push-up good: sets with a starting form | 5 | **8** |
| Counted reps, all sets | 800 | 762 (−5 %: impossible frames now count as missing) |

The synthetic benchmark (`tools/benchmark.py`, with and without warm-up) is **identical** to
1.4, and all 208 tests pass.

## Checks against the good/bad labels (`formcheck calibrate`)

| Check | Good sets (median) | Bad sets (median) | Balanced accuracy, current threshold |
|---|---|---|---|
| Curl: peak flexion ≤ 60° | 50.7° | 65.9° | **69 %** |
| Push-up: body line ≤ 20° | 10.2° | 16.7° | **71 %** |
| Curl: extension ≥ 150° | 166° | 164° | 53 % |
| Squat: depth, lean, stand | ≈ equal | ≈ equal | 50 % |

No threshold change passed the tool's leave-one-subject-out test, so **all thresholds stay
as they are**. Two checks separate good from bad clearly: curl "not curled high enough" and
push-up "body line". No squat check separates the labels. The bad squats in this dataset
are probably errors that cannot be seen from the side, such as knees caving in or heels
lifting.

## Experimental ML classifier (leave-one-subject-out)

| Exercise | Accuracy | Majority class |
|---|---|---|
| Curl | 69 % | 52 % |
| Push-up | 64 % | 61 % |
| Squat | 32 % | 54 % |

The classifier is better than guessing only for curls. It stays experimental and does not
affect the consistency decision.

## Limits (to state in the presentation)

* **Short clips.** A starting form needs 1 warm-up rep and 3 starting reps, and then at least
  1 more rep to compare. Many 30-second clips have fewer usable reps. FormCheck then
  correctly reports that there is no starting form. The method is built for normal-length sets.
* **Video quality.** In the darkest squat videos the pose model finds no person in up to
  42 % of frames (subject 001). The camera checks in the app (light, framing, side) exist
  for this reason.
* **Push-up depth in 2-D.** For 19 % of good push-up reps the 2-D elbow angle stays above
  110°, so these reps count as partial. The 2-D angle depends on the camera angle. Lowering
  the count threshold would also count the shallow reps in bad sets (43 % of their reps stay
  above 110°), so it was not changed.
* **Video-level labels.** A bad label does not say which check should fail. The table above
  therefore measures separation, not error-by-error correctness.

Reproduce with `python tools/real_data_eval.py --videos <dataset folder> --cache .pose_cache`,
then add `--code <FormCheck-1.4 folder>` for the comparison.
