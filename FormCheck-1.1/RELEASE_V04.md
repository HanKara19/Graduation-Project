# v0.4 development snapshot

## Changes
- Baseline diagnostics: fixed first usable candidate group, primary metric range
  checks, explicit unstable-reference state in live feedback, report, and UI.
- Automatic pattern decision: pointwise median of 101 normalized primary-angle
  samples, leave-one-out reference RMSE, minimum 85% matching samples, minimum
  three curves, provisional 12-degree tolerance floor plus robust spread.
  Uses the same direction-aware persistence engine as scalar deviations.
- No curve decision for partial movements. When the reference curve detector is
  active but a later curve is unavailable, scalar deviations can still provide
  evidence; no otherwise-consistent verdict is emitted for missing curve data.
- Movement explorer: reference diagnostic table, RMSE metric where available,
  onset/confirmation navigation, approximate video replay with start/stop bounds
  using a browser object URL of the original uploaded file. No permanent replay
  copy is created; current page session only, browser-supported formats only.
- Reports: diagnostic and pattern metadata in JSON, HTML and per-attempt times
  in details.json. Older historical benchmark remains explicitly historical.

## Development checks performed
- Python compileall and Node syntax check.
- Four targeted regressions (`python -m pytest -q tests/test_v04.py`): passed.
- CLI synthetic squat and curl demos: each counted 12; reference accepted and
  curve detector enabled; squat onset 9 / confirmation 10, curl 10 / 11.
  Reports generated successfully. These are synthetic examples, not validation.

## Deferred until full testing
- Full regression suite, full synthetic benchmark, Flask integration,
  browser video replay and codec checks, physical camera and MediaPipe model,
  independently annotated human data and calibration of thresholds.
- Live/archive replay intentionally not implemented to avoid retaining new
  personal video data. Nominal-FPS timestamps can be inaccurate for VFR videos.
- No cross-session improvement claim, no medical advice or clinical validation.
