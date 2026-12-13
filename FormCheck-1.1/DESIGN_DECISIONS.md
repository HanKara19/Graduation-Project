# FormCheck — design decisions

This file records the product and interface decisions of FormCheck 1.0–1.2 that are
not obvious from the code, with the reason for each and where it lives. It is
meant for the project report, for reviewers and for whoever changes these
values later. Sections 1–7 are the 1.0/1.1 decisions (analysis 0.9.1). Section 8
lists the 1.2 decisions, including the two analysis changes of 0.9.2; where a 1.2
decision replaces an earlier row, the earlier row says so.

## 1. Analysis stays as in v0.9.1

| Decision | Value | Why | Where |
|---|---|---|---|
| Analysis version | 0.9.1 (reports and summary say "analysis 0.9.1") — *0.9.2 since 1.2 (§8)* | The academic evaluation was done with this version; the 1.0 work is the interface only. | `formcheck/__init__.py`, report footer |
| Starting-form reps (default) | 3 (UI allows 2–6) | Unchanged v0.9.1 default. | `webapp.py` `/api/start`, `__main__.py` |
| Confirmation length (default) | 2 | Unchanged v0.9.1 default. | same |
| Interface never edits defaults | — | Advanced settings only send per-session values; the server defaults are shown read-only on the Research page. | `index.html` `#advDialog`, `research.html` |

## 2. Workout flow

| Decision | Value | Why | Where |
|---|---|---|---|
| Camera preview before "I'm ready" | Camera opens when the live workout is chosen; state `preview` | Setup checks can only be honest if they come from the real camera, and people need to see themselves to take their place. | `jobs.py` (`preview`, `release`), `index.html` |
| Nothing is analysed during the preview | Frames only update the setup checks and the skeleton | The starting form must not be built from someone walking into place. | `jobs.py` run loop |
| "I'm ready" only starts the countdown | `POST /api/release/<id>` | The analysis start is an explicit user action, as in v0.9.1. | `webapp.py` |
| Countdown and recording consent editable until release | Locked after "I'm ready" | People decide on recording after seeing what the camera shows. | `index.html` `renderReady` |
| Preview time limit | 600 s, then the camera closes (`preview_timeout`) | A forgotten tab must not keep the webcam on indefinitely. | `jobs.py` `PREVIEW_LIMIT_S` |
| A cancelled preview leaves no session | Output folder is removed | History and achievements must contain real sets only. | `jobs.py` |
| Leaving the Workout view during preview | Closes the camera | Same reason as the time limit. | `index.html` `route` |
| No "side view: ready" check | Not shown | *Replaced in 1.2 (§8): an orientation estimate is now measured and labelled "(estimate)".* Side view was not measured in 1.1; showing a green tick for it would have been an unverified success state. | `index.html` checks |
| Countdown options | 3 / 5 / 10 s (default 5) | 5 s is enough to step back from the computer; 10 s for people who need more time. | `index.html` |

## 3. Live feedback

| Decision | Value | Why | Where |
|---|---|---|---|
| Gauge shows the **last counted rep's deepest point** | Marker = `last_rep_primary`; band = starting-form median ± its threshold (`baseline_primary`) | A marker that follows the live angle moves all the time and compares mid-rep angles with a deepest-point range, which is meaningless. The deepest point is what the main metric measures. | `jobs.py`, `index.html` `gaugeHtml` |
| Live angle | Shown as text only ("Elbow angle now: …") | Useful for setup, but not compared with the range. | `gaugeHtml` |
| Gauge is not the verdict | — | The rep's colour (bead) comes from the full analysis (all metrics, curve, confirmation). A marker inside the band can still belong to a rep that differed in another metric; the gauge text says "starting-form range", not "good". | `train.*` texts |
| Voice coach | Off by default; speaks only on state changes (starting form ready/unstable, deviation, change, unclear) | Speaking every rep becomes noise and rewards rep counting. | `index.html` `speak` |
| No missing-voice failure | If no voice is installed for the language, a notice says so and visual feedback continues | Honest fallback; the browser decides which voices exist. | `index.html` |
| Stream shows the skeleton only | `session.render(..., panel=False)` | The old server-side English text panel ignored the chosen language. | `jobs.py`, `session.py` |

## 4. Results and drawings

| Decision | Value | Why | Where |
|---|---|---|---|
| Default selected movement | The first confirmed change, otherwise the last compared counted rep | Show the most informative comparison first; never an uncounted movement. | `index.html` |
| Pose drawings use observed landmarks only | Points at the deepest moment, aligned at the ankle (squat) or hip (curl), same scale | No invented body parts. | `fc-analysis.js` `poseFrames` |
| Drawing aids | Thicker torso; floor line under the squat; disc at the curl wrist | Easier to read; both aids are labelled as drawing aids in the note under the drawing, the dumbbell itself is not detected. | same, `compare.aidSquat/aidCurl` |
| Joint labels | Name at every point, measured joint with its angle; placed where they cross the fewest segments | Readability without hiding the lines. | `placeLabel` |
| Every colour has a symbol and text | B ✓ ~ ! — ? plus a word | Colour-blind users and printouts. | `fc-core.js`, `fc.css` |

## 5. Progress and achievements

| Decision | Value | Why | Where |
|---|---|---|---|
| Demo never counts | Only `live` and `upload` sessions with ≥ 1 counted rep | Synthetic data is not the user's training. | `fc-progress.js` `isReal`, `tracked` |
| No rep-count rewards | Achievements: first set, both exercises, Clear Capture, practice routine | Rewarding rep counts encourages more reps instead of consistent technique. | `achievements()` |
| Clear Capture | Body visible in ≥ 95 % of frames **and** no tracking gaps | Rewards a good camera setup, which is what makes the analysis reliable. 95 % allows a few frames lost at the edges of the set. | `CLEAR_VISIBLE = 0.95` |
| Practice routine | Sets on 3 different calendar days | Encourages repeated practice without daily-streak pressure. | `achievements()` |
| Statistics show "—" when there is no real data | No zeroes for missing data | A zero would be a fake measurement. | `stats()` |

## 6. Languages and appearance

| Decision | Value | Why | Where |
|---|---|---|---|
| First open | English + Light Mode, always | Requested in the brief; no browser-language or location detection. | `fc-core.js` |
| Preferences | `fc_lang`, `fc_mode`, `fc_accent`, `fc_motion` stored separately in `localStorage` | Changing one never resets another. | `fc-core.js` |
| Reports | English and Turkish (other languages open the English report with a notice) | The report text is generated by the analysis code, which only has these two. | `FC.REPORT_LANGS` |
| Sentences are built from structured data | Event kind, metric key, rule key → translated templates | Grammar per language (plural forms, Turkish suffixes) instead of translating English sentences. | `fc-analysis.js` |
| Dark Mode is true black | `#000` background | From the brief; also saves power on OLED screens. | `tools/theme_tokens.py` |
| Contrast | ≥ 4.5 : 1 for text in all 12 combinations, tested | WCAG AA. | `tests/test_ui_assets.py` |
| Reduce motion | Setting plus the system preference | Turns off transitions and smooth scrolling. | `fc.css` |

## 7. Research page

| Decision | Value | Why | Where |
|---|---|---|---|
| "On this page" navigation | Built from the sections actually shown for the session | Every link has a target (replay appears only when a recording exists). | `research.html` `buildToc` |
| Blind annotation tool is not linked | `python -m formcheck lab`, port 5001 | It must never show system results, otherwise the annotation is no longer blind. | `rs.labNote` |

## 8. FormCheck 1.2 (analysis 0.9.2)

| Decision | Value | Why | Where |
|---|---|---|---|
| Warm-up reps | App/CLI default 1 (0–2); `analyze_session` default 0 | First reps vary most (start-up effects; seen in the 7 Dec live curl and in the literature). Default 0 in the engine keeps research runs and the v0.9.1 benchmark reproducible. | `analysis.py`, `webapp.py`, `__main__.py` |
| Warm-up reps are not compared | Role `warmup`, no deviation, not in the consistency counts | Comparing them with a starting form built after them would invent "changes" at rep 1. | `analysis.py`, `insights.py` |
| Repetition time does not gate the starting form | `MetricSpec.gates_baseline=False` for `duration_s` | A pause at the top is not a technique difference; it rejected a whole real set whose angles were stable. Still compared and reported. | `exercises.py`, `insights.py` |
| Orientation estimate | Shoulder + hip width / torso length: side ≤ 0.35, angled ≤ 0.65, else front; median of 15 frames | Cheap, explainable 2-D cue (cf. the LearnOpenCV side-view check). Guidance only: readiness rules are unchanged so the estimate cannot block a valid set. | `calibration.py` |
| Missing joints named | Better-visible side, visibility < 0.5 | "Not visible: ankle" tells the user what to fix (the 7 Dec squat never saw the ankles). | `calibration.py`, `index.html` |
| First "I'm ready" press only warns | Second press starts | Users can still start (e.g. when the estimate is wrong) but are told what is not green. | `index.html` |
| Live technique-check tally | Passed / failed / not measured | Not measured is never counted as passed. Separate from consistency. | `jobs.py` `_rule_checks` |
| Rest timer | 60/90/120 s, stored in the browser; "Start next set" keeps exercise, profile and workout | Sets of one workout can then be compared in Progress. No auto-start: the camera opens only on request. | `index.html` |
| Guide limits come from the rules | `FG.RULES` = `RuleSpec` thresholds, tested | The guide must never promise a different limit than the app checks. | `fc-guide.js`, `tests/test_v12.py` |
| Phone camera | `http`, `https`, `rtsp` only, ≤ 300 chars; metadata keeps scheme/host/port | No file paths or other schemes; no credentials or tokens in saved sessions. | `webapp.py` `parse_camera`, `jobs.py` `_stream_host` |
| Both arms = two sessions | Second session on the other body side, own folder, `meta.pair` | Each arm needs its own starting form; existing reports, history and research work unchanged per arm. Experimental: needs an angled view. | `jobs.py` |
| Automatic recognition only for uploads/demo | Knee range ≥ 40° → squat; elbow ≥ 50° with knee ≤ 20° → curl; same result twice | The live start check needs the exercise in advance. Rule-based so the decision can be explained ("knee range 84°"). | `recognize.py`, `webapp.py` |
| 3-D angle and DTW are descriptive | Shown in Research, never in the decision | The decision method stays the evaluated one; these answer "how much does the camera angle / timing matter?". | `session.py`, `insights.py`, `fc-analysis.js` |
| ML classifier is separate and experimental | Research page only; leave-one-subject-out; majority baseline always shown | Per-video labels are coarse; small datasets overstate accuracy unless people are kept out of their own test folds. | `research/ml.py` |

## 9. FormCheck 1.3 (analysis unchanged)

| Decision | Value | Why | Where |
|---|---|---|---|
| Lighting levels | dark: mean grey < 55; back light: ≥ 15 % near-white and person ≥ 40 darker (or dark); most frequent of last 9 checks | Darkness and back light are the most common causes of lost tracking at home. Guidance only. | `lighting.py` |
| Two people | `num_poses=2`; analyse the person continuing the previous hip position, else the largest | Reporting a second person needs the model to see them; continuity keeps the analysis on the person who started. | `pose.py` `_choose` |
| Previous-set comparison | Same profile, exercise, arm; real sets; tolerance = previous starting form's own threshold | Uses the same yardstick as the set analysis; demo data is never mixed with training. | `history.py` `personal_comparison` |
| Set-to-set trend compares first and last set | "No decision" is its own outcome | An undecided set must not be read as "no change". Wording avoids "fatigue". | `fc-progress.js` `trendSummary` |
| CSV with BOM, empty for missing | UTF-8 BOM, comma separated | Turkish names stay readable in spreadsheet programs; missing values are not zeros. | `history.py` `history_csv` |

## 10. FormCheck 1.4

| Decision | Value | Why | Where |
|---|---|---|---|
| Angle arc | Same 2-D angle as the analysis; only when the three points are visible | What the video shows must be what is measured. | `draw.py` |
| Reference set per profile, exercise and arm | `results/references.json`; real sets with a starting form only | A reference must be the person's own measured form, never a demo. | `history.py` |
| "Outside the reference" | Beyond the reference's own tolerance in the change direction | The same yardstick as the set analysis, so the two views agree. | `history.py` `reference_comparison` |
| Calibration suggests, a person applies | 65 % balanced accuracy, +5 points, stable leave-one-subject-out; `--apply` | Per-video labels are coarse; a check must not be tuned to labels it cannot explain or to one person. | `research/calibrate.py` |
| Calibrated thresholds are visible | `meta.rule_thresholds`, `meta.calibration`; check names show the value in use | A report must say which limits produced it. | `session.py`, `fc-analysis.js` |
| Push-up body line | shoulder–hip–ankle, 0° = straight, check ≤ 20° | Sagging and piking both bend the line; one camera-measurable number. | `exercises.py` |
| Push-up counting | elbow 150° (top) → below 110° (counted) | Mirrors the squat/curl hysteresis; the 100° depth check is stricter than counting, so a shallow push-up is counted but fails the check. | `exercises.py` |
| Research protocol stays squat/curl | Labelling tool and experiment unchanged | The evaluation design was frozen before push-up existed. | `research/` |

## 11. FormCheck 1.5 (real videos)

| Decision | Value | Why | Where |
|---|---|---|---|
| Robust peak for form-error angles | 5-frame running median, then max (or range for trunk swing) | Real videos had 1–2 frame landmark glitches that set the max (102° trunk lean). Depth and range of motion keep plain min/max, so the movement is not shrunk. | `exercises.py` `_peak`, `_robust_range` |
| Plausibility per exercise | squat trunk ≤ 90°, curl trunk ≤ 45° and upper arm ≤ 120°, push-up body bend ≤ 70° | An impossible skeleton is a tracking error, not a form error, so it counts as a frame without a body. The limits are far outside correct and incorrect technique (checked on the dataset's angle distributions). | `exercises.py` `plausible`, `reps.py` |
| One automatic side correction | before the first counted rep; locked side < 30 % visible and other ≥ 80 % over 30 frames | A set may start facing the other way. Switching later would mix two sides, so it is not allowed. A side chosen by the user is never changed. | `reps.py` `_recheck_side` |
| Thresholds unchanged | calibration found no stable improvement | No threshold change passed leave-one-subject-out on 104 labelled videos. | `REAL_DATA_EVALUATION.md` |
| Duplicates out of evaluations | identical files with conflicting labels skipped | 6 dataset pairs are the same video labelled good and bad. | `tools/real_data_eval.py` |

