# v0.8 — fixes after review (based on v0.7)

Decision algorithm, thresholds and report formats are unchanged.

## Fixes
- **Pose visibility scale (real-camera risk):** MediaPipe documents visibility as either a
  probability or a logit depending on the model. v0.7 set out-of-range values to 0, which
  would make every joint "not visible" if the model returns logits. Now the scale is decided
  per frame: if any value lies outside [0, 1], all values of that frame are converted with the
  logistic function; otherwise they are used as probabilities (`pose.normalize_visibility`).
- **Live readiness on slow laptops:** the readiness check restarted whenever two frames were
  more than 0.25 s apart, so at 3–4 FPS (e.g. heavy model on a weak CPU) the live mode could
  stay on "Get ready" forever. The allowed gap is now 1.0 s (`calibration.MAX_GAP_S`).
- **Result page:** verdict, key numbers and basic checks stay on top; session overview,
  movement explorer, pose/curve comparison and the static charts are inside a collapsible
  "Detailed analysis" section.
- **One numbering in plain language:** headlines say "Technique changed from rep 9 …
  confirmed at rep 10"; an uncounted movement is named "movement N (not counted)".
  "Attempt" is shown as "Movement" in the UI (EN) and "girişim" as "hareket" (TR).
  Data files keep their identifiers (`attempt_id`, `change_attempt`).
- **"Consistency indicator %" removed from UI, history, HTML and PDF reports;** shown as a
  count instead ("5/9 compared reps without deviation"), so it is not read as a quality score.
- Demo label no longer overlaps the stick figure; profile/workout controls styled like the
  other fields; red change chips readable in dark theme.

## Verified here
- `python -m pytest -q`: 86 passed (incl. Flask tests and 4 new tests in `tests/test_v08.py`).
- `python tools/benchmark.py`: unchanged synthetic results.
- Browser check (Chromium): demo, result page collapsed/expanded, EN/TR, dark theme, history.

## Still not verified
Real MediaPipe model, physical webcam, Windows install, real-person accuracy.
