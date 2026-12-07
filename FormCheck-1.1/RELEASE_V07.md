# v0.7 — Testing and reliability

Based on v0.6.0; existing features retained. Not a production or real-world validated release.

## Fixes and improvements
- Archive comparison separates unknown settings from actual differences (including old archives missing persistence).
- Video decoding uses monotonically increasing source timestamps when available, with FPS fallback and fallback count in session metadata. Backend timestamps can still be approximate.
- Capture generator closes explicitly; empty/unreadable streams report an error; CLI releases camera and writer in finally.
- Model cache downloads are serialized within the process, use a temporary file, a connection/read timeout and cleanup on failure. The model is not cryptographically authenticated by this change. Invalid visibility probabilities are rejected rather than interpreted as logits.
- Status reads and per-frame decision updates are partially synchronized; stale/overlapping browser polls prevented. Failed stop requests can be retried. HTTP mutations reject cross-origin browser requests. Failed worker startup releases the reservation and upload. HTTP 413 returns JSON.
- Terminal job state follows upload cleanup attempt. Webcam/video preview width limited to 960 px (analysis resolution unchanged). Reuse existing PNGs in HTML reports instead of rendering them twice.
- Nine regression tests added, plus optional browser smoke harness. No threshold calibration or new research claims.

## Verified in development environment
- 75 tests passed; one Flask-dependent module skipped, six further Flask tests excluded from the run because Flask is missing. Full test collection without exclusion fails because Flask is missing. Seven existing Flask tests remain unverified.
- Command: `python -m pytest -q --ignore=tests/test_webapp.py`.
- `python tools/benchmark.py`: 180/180 correct synthetic counts, 180/180 partials rejected, 120/120 injected changes found, 0/60 false confirmed changes; onset offset 1–3 attempts, confirmation latency 2–4 attempts. See `benchmark_v07.txt`.
- Actual MP4 decoding and Job report pipeline tested using synthetic landmarks; no actual MediaPipe model used.
- Chromium smoke passed on real synthetic Job outputs with mocked HTTP responses; squat/curl explorer, language, metric/attempt selection, history comparison and theme. `python tools/browser_smoke.py` requires optional Playwright and Chromium.
- PDF output signature checked for both languages; Python and JavaScript syntax checked.

## Not verified
Full Flask HTTP integration (package unavailable; installation attempt failed), real MediaPipe model/download, Windows installation, physical webcam, real-person accuracy, actual browser video playback and speech, latency/FPS on target device. Preview optimization has no measured FPS claim. See manual checklist. No source videos or models included in the ZIP.
