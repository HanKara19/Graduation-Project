# v0.9 — measurement reliability, evaluation tools and Windows setup (based on v0.8)

v0.9 keeps every v0.8 feature and the simplified interface. The decision method
(personal baseline, MAD tolerance, persistence 2, movement-curve RMSE) and all
thresholds are unchanged. What changed is how reliably the inputs are handled,
how results are expressed, and the new tools needed to evaluate the system with
real participants.

> **Not tested in v0.9:** a physical webcam, real MediaPipe inference on a real
> person, Windows and the `.bat` scripts, Python 3.11/3.12. All numbers below
> come from **synthetic (generated) data** and test the program logic only.
> They are not human performance results.

---

## 1. MediaPipe visibility — decided per model, not guessed per frame

**Research.** MediaPipe's `NormalizedLandmark` documentation says visibility is
"either a sigmoid or an argument of sigmoid, depending on the model". For the
Tasks API `PoseLandmarker` the answer is in the graph source
(`pose_landmarks_detector_graph.cc`): `TensorsToLandmarksCalculator` is
configured with `visibility_activation = SIGMOID` for the **image landmarks**
(`result.pose_landmarks`, which this project uses). World landmarks are not
activated, but they are not used here. So the values used here are already
probabilities.

**Problem in v0.8.** v0.8 decided the scale per frame: if any value in a frame was
outside [0, 1], every value in that frame went through the logistic function. A
single bad value therefore turned a hidden joint with probability 0.01 into
σ(0.01) = 0.5025, which counts as "visible".

**v0.9 (`pose.normalize_visibility`).**
- The scale is fixed per model (`VISIBILITY_SCALE = "probability"`).
- Values within 0.001 of [0, 1] are clamped.
- Any other finite out-of-range value, NaN, ±inf or non-numeric value means
  "not visible" (0) and is counted.
- `VisibilityStats` records how many values there were, how many were
  non-finite or out of range, and the min/max. They are stored in
  `summary.json → meta.visibility`, and the reports show a warning above 5 %.
- `formcheck doctor` prints the observed visibility range while a person is in
  front of the camera.

A wrong assumption about the scale would therefore show up in the diagnostics
rather than silently making hidden joints visible.

Regression tests: `tests/test_v09_visibility.py`. They cover a low probability
next to an out-of-range value, the rounding margin, NaN/inf/garbage, and the
warning thresholds.

## 2. Consistency shown as counts everywhere

The UI result card, dashboard, insight panel, history, HTML (EN/TR) and PDF (EN/TR)
all show the same four groups for the movements after the baseline:

> Consistent movements **6/9** · Deviating **3** · Uncertain **0** · Not counted **1**

The four groups do not overlap, and together they add up to the number of
movements after the baseline. An incomplete movement counts only as "not
counted"; v0.8 could count it as "uncertain" as well. Each display has a
disclaimer: the counts compare the person with their own baseline and do not
measure correct technique or safety. The last remaining percentage, in the
insight panel, has been removed.

## 3. Processing speed (FPS)

- **`performance.PerfMeter`** measures the processed frames per second over a
  rolling 2 s window. It also records the pose time per frame and the gaps
  between analysed frames.
- **Live screen:** the status pill shows e.g. "Recording · 24 FPS". Speed
  warnings appear only for live recording; uploaded videos are not
  time-critical.
  - Below **8 FPS**, a "slow" warning appears.
  - Below **2.9 FPS**, a "too slow" warning appears. This limit is fewer than
    two frames per 0.7 s tracking-gap limit, so movements would be split.
  - Both warnings suggest the **Lite** model.
- **Reports** (HTML, PDF, `summary.json`) give:
  - average processed FPS
  - median and p95 frame time
  - total processing time
  - the largest analysis gap and the number of gaps above the tracking limit
  - the share of frames with the body visible

  For synthetic demos, where nothing is processed, the reports say "not
  measured".
- **One gap rule.** Camera readiness, rep segmentation and the FPS warnings now
  all use the same tracking-gap limit (`spec.thresholds.max_gap_s`, 0.7 s).
  v0.8 used 1.0 s in one place and 0.7 s in another. The tracking criteria
  were not loosened.

## 4. Rep number vs. movement number — one rule in every output

`numbering.movement_ref` is used for text everywhere. The rep number is always
shown. The movement number is added only when the two differ:

| situation | English | Turkish |
|---|---|---|
| no uncounted movement before | rep 10 | 10. tekrar |
| an uncounted movement before | rep 10 (movement 11) | 10. tekrar (11. hareket) |
| uncounted movement | movement 6 (not counted) | 6. hareket (sayılmayan) |

This rule applies to:
- live messages (CLI and browser)
- the video overlay ("Rep 10 (mov. 11)")
- result headline, dashboard, timeline, explorer, charts
- HTML, PDF, CSV and JSON

The first change, the confirmation and a possible change all use the same rule.
Data files always carry both `attempt_id` (movement number) and `number` (rep
number). Every feedback event now has an `attempt` field.

Verification:
- **Live vs. final:** the live confirmation and the final report agree in 270
  synthetic scenarios (partial reps and tracking interruptions included).
- **Across outputs:** `tests/test_v09_numbering.py` checks that JSON, CSV,
  HTML, PDF and the live text agree.

## 5. Blind manual labelling tool (`formcheck lab`)

A separate local web tool (port 5001, Windows: `start_annotation_tool.bat`) for
labelling the experiment videos without seeing any system output.

- **Video controls:** 0.25×–1× speed and frame stepping.
- **Keys:** `S` start, `E` end, `P` partial end, `G` tracking interruption.
- **Fields:**
  - anonymous participant ID, exercise, scenario (S1–S12)
  - completed reps and attempts, derived automatically from the movement list
  - rep start/end times, partial reps, tracking interruptions
  - planned onset, observed onset, changed metric(s), isolated deviations
  - uncertain + reason, annotator, notes
- **Saving:** labels are validated with clear messages and saved as JSON. They
  can be exported to and re-imported from CSV (`sets.csv`, `movements.csv`).
- **Blinding:** the tool cannot open the `results/` folder; this is tested.
  Cross-origin writes are refused.

## 6. Automatic evaluation (`formcheck experiment evaluate`)

**Matching.** System and labelled movements are matched one-to-one in time by
overlap, with IoU as the tie-break. From the matches:
- **Counting:** count MAE, exact count accuracy, missed reps, extra reps.
- **Set-level change classification**, kept separate from the onset:
  precision, recall, F1, false alarm rate.
- **Onset:** onset MAE in movements, onset ±1 accuracy, confirmation latency.
- **Recording/processing:** valid frame ratio, analysis coverage, average
  processed FPS, processing time.

**Rules.**
- An uncertain or undecided set is **never** a true negative. It is counted
  separately as reduced decision coverage.
- A metric that has no data is **N/A**, never 0.
- Results are reported for squat, curl and both combined.

**Export.** Markdown table, CSV, JSON and charts (`reports/`).

Known-answer tests (`tests/test_v09_research.py`) check every metric against
hand-computed values, the all-N/A case and a full workflow on synthetic videos.

## 7. Calibration/test split and method comparison

- **`split`:** the split is made per participant, with a fixed seed, and is
  stable when participants are added later. A leakage check runs before
  `compare`, `select` and `test`.
- **`run`:** stores `records.json`, the exact per-movement measurements, for
  each video.
- **`compare`** re-runs the decision rules offline on the same measurements:
  - **M1** fixed population thresholds
  - **M2** personal median + fixed minimum tolerance
  - **M3** personal median + MAD
  - **M4** M3 + persistence
  - **M5** M4 + curve RMSE (the current system)

  Each method is run with baseline 3 or 5 and persistence 1, 2 or 3. M5 with
  baseline 3 and persistence 2 reproduces the app's own decision on 72/72
  synthetic sets, which is tested.
- **`select`:** uses calibration data only and a fixed priority order. There is
  no threshold search. It freezes the configuration together with a
  fingerprint of the calibration labels.
- **`test`:** evaluates on the test split once. It refuses to run if the
  calibration labels have changed since the configuration was frozen.

No accuracy numbers are reported in this release, because no real recordings
exist yet.

## 8. Scenarios and experiment protocol

S1–S6 are unchanged. New scenarios:
- S7 stable
- S8 gradual change
- S9 abrupt change
- S10 isolated deviation
- S11 consistent but incorrect
- S12 insufficient baseline

`EXPERIMENT_PROTOCOL.md` describes:
- participants, consent and anonymity
- recording setup
- each scenario, with instructions and the expected outcome
- neutral file naming, so the annotator cannot see the scenario
- blind labelling and inter-rater agreement
- the split, running, comparison, freezing and the single final test
- metric definitions, reporting rules and a session checklist

## 9. Decision coverage — three fixes found with the new evaluation tool

Running the evaluation on synthetic stable sets showed that the system often
gave **no decision** on sets where nothing changed. There were three causes:

1. **Reference curve.** It needed *all* baseline curves to have a value at a
   point. One short tracking gap in one baseline rep removed that part of the
   reference. It now uses the majority pointwise median.
2. **Abstention rule.** The set abstained whenever *any* movement was left
   out, including movements before the baseline. Now only unassessable
   movements **after** the baseline make a "no change" decision uncertain.
3. **Curve interpolation.** Interpolation skipped over a dropped frame and left
   holes. It now interpolates between valid samples only, up to a 0.15 s gap.

Result on synthetic data; changes are still found in every changed set, and
there are still no false changes:

| | v0.8 | v0.9 |
|---|---|---|
| stable sets with 2 % frame dropout, decided | 13/30 | 26/30 |
| benchmark "no change" sets decided — squat | 0/30 | 21/30 |
| benchmark "no change" sets decided — curl | 0/30 | 16/30 |
| benchmark counts correct | 180/180 | 180/180 |
| benchmark false changes | 0/60 | 0/60 |
| benchmark changes detected | 120/120 | 120/120 |

The remaining undecided benchmark sets each contain a generated partial
movement shorter than about 0.4 s after the baseline. That movement has too
few frames to be assessed, so the system correctly says it cannot rule out a
change. This is by design, not an error.

## 10. Windows installation and system check

- `requirements.txt` lists the minimum versions. `requirements-lock.txt` lists
  the exact tested versions (mediapipe 0.10.32, opencv-python 5.0.0.93,
  numpy 2.5.3, matplotlib 3.11.2, flask 3.1.3, reportlab 5.0.1, pytest 9.1.1;
  Linux, Python 3.13).
- **`install_windows.bat`** finds Python 3.12, 3.11, 3.13 or 3.10 through `py`,
  creates `.venv`, installs the packages, downloads the model and runs
  `doctor`. Every failure gives a clear message.
- **`start_windows.bat`** starts the app, **`check_system.bat`** tests the
  camera, and **`start_annotation_tool.bat`** opens the labelling tool.
- **`python -m formcheck doctor`** checks:
  - Python version and packages
  - the results folder is writable
  - the pose model file (download or exact path)
  - that the MediaPipe runtime loads and runs
  - video codecs (write and read)
  - the camera (frames delivered, resolution, analysed FPS, visibility range)

  Each check prints OK, WARN, FAIL or SKIP, with the next step to take.

## 11. Interface polish

- **Removed technical detail:** recording quality and speed moved into the
  collapsed *Detailed analysis* section.
- **Separate academic tools:** they live only in `formcheck lab` and
  `formcheck experiment`, not in the user app.
- **Turkish:**
  - Turkish percent format (%98)
  - "Misafir" instead of "Guest"
  - "hareket" instead of "girişim" in all reports
  - translated history header
- **Dark theme:** movement selector, timeline list and timeline track are
  readable now. They were white on white in v0.8.
- **Text fixes:**
  - "Select a movement" (was "an movement")
  - the history header shows the current version
  - the PDF rounds metric values to one decimal and keeps the metric table on
    one page

## 12. Verified here (Linux, Python 3.13)

- `python -m pytest -q`: **127 passed**. This includes the new v0.9 tests for
  visibility, numbering, performance, decisions, research metrics and the
  labelling tool.
- `python tools/benchmark.py`: 180/180 sets processed (`benchmark_v09.txt`,
  table in §9).
- Flask app in Chromium (Playwright):
  - TR and EN, light and dark
  - upload, demo and live flows, the live flow with a **simulated** camera and
    **simulated** pose output
  - the slow-processing warning
  - live numbering after an uncounted movement
  - history page
  - no JavaScript errors
- Synthetic demos of squat and curl, including a partial movement and frame
  dropout. HTML and PDF reports were checked in both languages.
- Labelling tool in Chromium: loading, saving, validation messages.

## 13. Known limits

- **Not tested:** real webcam, real MediaPipe inference on people, Windows,
  Python 3.11/3.12, macOS.
  - The visibility handling follows the MediaPipe source code. Its diagnostics
    must be checked once on a real camera with `formcheck doctor`.
- The video overlay text is English only: OpenCV's built-in font cannot draw
  Turkish characters. All other texts are bilingual.
- All thresholds (rules, tolerances, FPS limits, 0.4 s minimum movement) are
  initial values. They must be checked with the calibration split, without
  optimising them on the test split.
- Synthetic benchmark results say nothing about accuracy on real people.
