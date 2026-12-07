# Experiment protocol — Personalized Exercise Technique Consistency Analysis

ESOF433 Graduation Project · Group 10 · İstanbul Nişantaşı University
Protocol version 1.0 (software v0.9). This protocol has **not yet been carried
out**: no real-person results exist at the time of writing.

---

## 1. Research question and what is evaluated

> At which repetition does the first meaningful, lasting change in a user's
> exercise technique occur, and can a camera-based system find it?

Three things are evaluated **separately**, because they can fail independently:

| Part | Question | Unit |
|---|---|---|
| A. Repetition detection | Are complete repetitions counted, and partial ones left out? | each movement |
| B. Set-level change classification | Did the technique change in this set — yes or no? | each set |
| C. Change onset | If it changed, at which movement did it start? | each set with a change |

Recording quality and processing speed are reported alongside (valid frame
ratio, analysis coverage, processed FPS, processing time) so results can be
interpreted, not to rank systems.

## 2. Participants

* Target: **at least 8 participants** (more is better; 10–12 makes the
  calibration/test split more reliable). Healthy adults who can do bodyweight
  squats and light biceps curls without pain.
* **Exclusion:** current injury or pain in knees, hips, back, shoulders or
  elbows; medical advice not to exercise.
* **Consent:** written informed consent before recording (purpose, what is
  filmed, how long it is stored, right to withdraw and have recordings deleted).
  Ask the course advisor whether a formal ethics approval is required.
* **Anonymity:** each person gets a code `P01`, `P02`, … The list that links
  codes to names is kept on paper or offline by one team member only, never in
  the experiment folder, labels or file names. Faces may be visible in the
  videos; videos stay on the team's computers and are deleted after the project.
* Safety: participants may stop at any time; no added weight for squats; curls
  with a light dumbbell or water bottle (record the weight in the notes).

## 3. Equipment and recording setup

| Item | Setting |
|---|---|
| Camera | Laptop webcam or phone, fixed on a tripod/stand (no hand-held) |
| View | **Side view** (90° to the movement), camera at about hip height |
| Distance | 2–3 m, whole body visible from head to feet (squat); shoulder–hip–elbow–wrist visible (curl, working arm towards the camera) |
| Light | Even room light, no strong backlight (window behind the person) |
| Background | Plain if possible, only the participant in the picture |
| Video | 30 fps or more, 720p or 1080p, MP4 |
| Software check | Before the first session: `python -m formcheck doctor --camera 0` |

Keep the same setup for all participants except in the scenarios that change it
on purpose (S2, S3, S5). Write any deviation in the label notes.

## 4. Scenarios

S1–S6 are the scenarios of the midterm report; S7–S12 add controlled technique
conditions. Each set is about **10–14 movements**. The person always starts
with at least **3 normal, complete repetitions** (the personal baseline), except
in S12.

| ID | Name | Instruction to the participant | Expected label |
|---|---|---|---|
| S1 | Ordinary side view | Normal set with the standard setup. | usually no change |
| S2 | Reduced lighting | Same as S1 with the main light dimmed (note lux or "lamp off"). | as performed |
| S3 | Perspective change | Camera moved ~30–45° from the side view (note the angle). | as performed |
| S4 | Partial cycle | Normal set; at movements **5 and 9** do a clearly shallow, incomplete movement, then continue normally. | partials marked, no change |
| S5 | Briefly hidden body parts | Normal set; a helper walks between camera and person once (~1 s) around movement 7. | gap marked as tracking interruption |
| S6 | Repeated input | No new recording: the same S1 video is analysed twice (consistency check). | identical system output expected |
| S7 | Stable technique | 12 normal repetitions, same depth/range and tempo. | no change |
| S8 | Gradual technique change | 4 normal reps, then from movement 7 (planned) make each rep slightly shallower / smaller range (curl: stop a bit earlier) until the end. | change at the observed movement |
| S9 | Abrupt technique change | 6 normal reps, then from movement 7 clearly shallower (curl: half range or strong body swing) for the rest of the set. | change at movement 7 (observed) |
| S10 | Isolated deviation | Normal set; **only movement 6** clearly shallower (or with swing), all others normal. | no change; movement 6 = isolated deviation |
| S11 | Consistent incorrect technique | Whole set with the same incorrect form (squat: shallow, knee angle clearly above parallel; curl: elbow drifting forward). | no change; incorrect form noted |
| S12 | Insufficient baseline | Only 3 complete repetitions in total. | system should not decide (abstain) |

**Planned vs. observed onset.** The instruction gives a *planned* onset (S8,
S9); people do not follow instructions exactly, so the annotator labels the
*observed* onset independently. Evaluation uses the **observed** onset. The
difference between planned and observed is reported as a description of how
well the scenarios were performed.

Recommended minimum per participant: S1, S4, S7, S8, S9, S10, S11, S12 for
**both** exercises (16 sets ≈ 30–40 minutes including rests). S2, S3 and S5
can be recorded for a subset of participants. S6 needs no recording.

Rest at least 60 s between sets; S8/S9 are not meant to cause real fatigue —
the change is performed deliberately.

## 5. File naming and folder

```
experiment/
  videos/      R0001.mp4, R0002.mp4, ...   (neutral codes, see below)
  labels/      created by the annotation tool
  results/     created by `experiment run`
  reports/     evaluation tables, CSV, JSON, charts
```

Use **neutral video names** (`R0001.mp4`) and keep the list "R0001 → P03, curl,
S9" in a separate sheet that the annotator does not see. Otherwise the file
name reveals the scenario and therefore the planned onset. The annotator fills
participant, exercise and scenario from that sheet only **after** labelling the
movements and the observed onset.

## 6. Manual labelling (blind)

Tool: `python -m formcheck lab --dir experiment` (Windows:
`start_annotation_tool.bat`). The tool never reads system results; do not run
the app on a video before it has been labelled, and do not open `results/`
while labelling.

For each video:

1. **Movements.** Play at 0.5× or step frame by frame (`←`/`→`). For every
   movement the person makes, press `S` at its start (leaving the start
   position) and `E` when they are back in the start position. If the movement
   was not a full repetition, press `P` instead of `E`. Every movement is
   listed, complete or not; its position in the list is the **movement
   number**, the same numbering the app uses.
2. **Tracking interruptions.** Press `G` at the start and end of any period
   where required body parts are hidden or leave the picture.
3. **Observed change onset.** The first movement where the technique changes
   clearly *and stays changed* for the following movements. "No change" if it
   never does. Tick the metric(s) that changed (depth, range of motion, trunk
   lean, tempo; curl: peak flexion, extension, elbow drift, body swing).
4. **Isolated deviations.** Single movements that differ and are followed by
   normal ones.
5. **Uncertain.** Tick when the recording cannot be labelled reliably
   (e.g. person mostly out of frame) and give the reason. Uncertain sets are
   excluded from change metrics and reported.
6. Annotator ID and notes (deviations from the protocol, weights, lighting).

Definition of a complete repetition — squat: from standing, down to at least
parallel-like depth as instructed, back to standing; curl: from extended arm to
full flexion and back. Agree on the definition with a few practice videos
before labelling (these practice videos are not used in the evaluation).

**Inter-rater check (recommended).** A second team member labels at least 20 %
of the sets independently. Report agreement on repetition counts and on the
observed onset (exact and ±1 movement). Disagreements are resolved by
discussion; the resolved label is used, and the number of disagreements is
reported.

Labels are saved as JSON; `Export all labels to CSV` (or
`python -m formcheck experiment export-labels experiment`) writes `sets.csv`
and `movements.csv`, which can be re-imported.

## 7. Calibration and test split

```
python -m formcheck experiment split experiment --test-share 0.4 --seed 2026
```

* The split is made **per participant**: all sets of one person go to either
  *calibration* or *test*, never both (checked automatically).
* With 8 participants: 4 calibration, 4 test (40% rounded up). Assignments never
  change once made; late participants go to test only before freezing.
* Write the seed in the report.

## 8. Running the system

```
python -m formcheck experiment run experiment            # all labelled videos
```

Analyses every labelled video with the app's default settings (personal
baseline = 3 reps, persistence = 2, MediaPipe Full) and stores the output
(including `records.json`, the exact per-movement measurements) in
`results/<label_id>/`. For S6, run the same video twice into two result folders
(copy the label under a second ID) and compare the outputs; the decision and measured features should agree within documented numerical tolerances; timing and metadata need not be identical.

## 9. Method comparison (calibration split only)

```
python -m formcheck experiment compare experiment --split calibration
```

All methods are re-run **offline on the same saved measurements**, so
differences come only from the decision rule:

| | Method | What it tests |
|---|---|---|
| M1 | New fixed-rule violation after a measured pass (no personal baseline) | Non-personal proxy; not eligible for configuration selection |
| M2 | Personal median + fixed minimum tolerance | value of MAD scaling |
| M3 | Personal median + MAD (decision on one movement) | |
| M4 | M3 + persistence (same metric on P consecutive movements) | value of persistence |
| M5 | M4 + movement-curve RMSE (current system) | value of the curve detector |

Settings compared: baseline **3 or 5** repetitions (M2–M5) and persistence
**1, 2 or 3** movements. M5 with baseline 3 and persistence 2 reproduces the
app's own decision exactly (verified by an automated test).

No threshold is optimised: the grid only contains predefined settings.

## 10. Choosing and freezing one configuration

```
python -m formcheck experiment select experiment
```

Selection (M2–M5 only) is predefined: maximize **overall detection F1 × decision coverage** on calibration, then overall F1, overall onset accuracy within ±1 movement, decision coverage, lowest overall false alarm rate, then earlier grid order. This is a pragmatic ranking criterion, not a scientifically validated score. Both positive and negative calibration examples should be included. All recordings and result records must be available before freezing. The frozen configuration contains a fingerprint of labels, participant split, video files, summary/details/records and Python source/dependency specification files. Synthetic fixtures may have no video. It detects subsequent edits, not deliberate tampering. Do not inspect test records, predictions or scores during calibration.

## 11. Final test (once)

```
python -m formcheck experiment test experiment
```

Evaluates the frozen configuration **and** the default system on the test
split. It refuses to run without a frozen configuration or if the recorded inputs or source files changed. `compare` is calibration-only; raw `evaluate` cannot include assigned test labels. The local files are still accessible to the experimenter, so separation is procedural, not an access-control boundary. Run it **once**; if anything is changed
afterwards, say so in the report and treat the new test result as exploratory.

## 12. Metrics

Movements are matched in time: a system movement and a labelled movement match
when their overlap covers at least 50 % of **both** intervals (one-to-one, largest overlap first, IoU tie-break). This rejects distant, zero-overlap and extreme duration mismatches without guessing the nearest label. An unmatched onset or confirmation is N/A for timing error, and is counted as unsuccessful for overall onset accuracy. This matching threshold is predefined for the pilot and may be assessed on calibration only.

**A. Repetition detection** (complete repetitions only)

| Metric | Definition |
|---|---|
| Count MAE | mean of \|system count − label count\| per set |
| Exact count accuracy | share of sets with exactly the right count |
| Missed / extra repetitions | labelled reps not matched / system reps not matched (a partial counted as a rep is "extra") |
| Precision, recall, F1 | from matched (TP), extra (FP) and missed (FN) repetitions |

**B. Set-level change classification** (sets not labelled "uncertain")

* Positive = the label has an observed change onset.
* The system *abstains* when it reports no decision (too few reps, unstable
  baseline, a movement after the baseline that could not be assessed, or an unconfirmed deviation at the end of a set).
  **Abstentions are never counted as true negatives**; they are reported as
  *abstained sets* and as *decision coverage* = decided / eligible sets.
* TP, FP, TN, FN on decided sets → selective precision = TP/(TP+FP), selective recall = TP/(TP+FN), selective F1 = 2TP/(2TP+FP+FN) (N/A if either selective precision or recall has no denominator), selective false alarm rate = FP/(FP+TN). Legacy JSON keys precision/recall/f1 refer to selective metrics.
* Let AP and AN be positive and negative abstentions. Overall detection precision uses the same positive predictions, TP/(TP+FP); overall detection recall = TP/(TP+FN+AP); overall detection F1 = 2TP/(2TP+FP+FN+AP); overall false alarm rate = FP/(FP+TN+AN). Negative abstentions are not TNs. Report AP, AN and decision coverage beside these values.

**C. Change onset** (sets where label and system both say "change")

| Metric | Definition |
|---|---|
| Onset error | system onset − observed onset, in movements |
| Onset MAE | mean absolute onset error |
| Matched onset accuracy ±1 | share of matched positive onsets with \|error\| ≤ 1 movement |
| Overall onset accuracy ±1 | number of correct matched onsets within ±1 / all eligible positive sets (including misses, abstentions and unmatched) |
| Confirmation latency | system confirmation movement − observed onset |

**Recording / processing:** valid frame ratio (frames with all required joints
visible), analysis coverage (baseline and compared movements, including measured partials, divided by detected movements; recomputed for each method, M1 requires reliable fixed-rule measurements), average
processed FPS, processing time.

A metric with zero denominator is **N/A**; a defined metric with no successes is 0. Results are given for
squat, curl and both together.

Reports are written to `experiment/reports/…`: `summary.md` (table for the
report), `summary.csv`, `per_set.csv`, `metrics.json`, `change_confusion.png`,
`onset_error.png`, and for method comparison `comparison.md/.csv/.json/.png`.

## 13. Reporting rules

* Report the number of participants, sets per scenario, excluded/uncertain
  sets with reasons, the seed and the frozen configuration.
* Report test-split results as the main result; calibration results only as
  the basis for the choice.
* Report abstentions and decision coverage next to every F1 / false-alarm value.
* Do not generalise beyond the setup (side view, one person, bodyweight squat,
  light curl, the cameras used). With fewer than ~10 participants, present the
  numbers as a pilot study, not as accuracy of the method in general.
* Synthetic benchmark results (`tools/benchmark.py`) describe the software
  logic only and are never reported as human performance.
* The system describes changes relative to the person's own baseline; it does
  not judge correct technique, fatigue, pain or injury risk.

## 14. Session checklist

1. `doctor` passes on the recording computer; camera fixed; lighting noted.
2. Consent signed; participant code assigned (P..).
3. Practice: 2–3 movements, not recorded or recorded and discarded.
4. Record scenarios in a varied order; neutral file names; scenario sheet filled.
5. After the session: copy videos to `experiment/videos/`, back up, check
   every file plays.
6. Labelling (blind) → split → run → compare → select → test.
