# v0.5 — Session review, privacy and reporting

Implemented on top of v0.4. The decision algorithm and experimental thresholds remain unchanged.

- Session overview reports attempt counts, assessed complete attempts, uncertain/partial attempts, onset-to-confirmation gap, rule outcomes, and frequency of metric deviations. Review hints are educational and derived from measurements, not medical advice or a diagnosis.
- Time-scaled movement timeline links to the selected attempt and its detailed analysis.
- History compares two completed sessions of the same exercise; demo and real data cannot be mixed. Different or unknown recording mode, baseline length, software version, pose model or completed count are flagged. Each set uses its own baseline; conditions are not verified and comparison is not evidence of progress.
- Webcam replay is opt-in, silent and local. Only processed frames after readiness are written to WebM (VP8, fixed 15 fps, up to 13,500 frames); frames are mapped to analysis timestamps for attempt replay. Playback speed may differ from actual movement speed. If encoding fails, the analysis remains available. Upload replay still uses the local browser file, not a stored source video. Compatibility depends on OpenCV video backend and browser.
- History offers confirmed permanent deletion of a completed session's directory, including reports, measurements and optional recording. It does not erase external copies. Older session directories retain any previously stored images until deleted. New web jobs no longer save the last frame by default.
- Turkish and English web views, HTML reports and trend/timeline PNG charts. CSV/JSON keep stable English identifiers; legacy OpenCV overlay and raw exception diagnostics remain English. Older archives may only contain English reports.
- Version and pose model are saved for new web sessions. No database or cloud upload has been introduced.

## Verification status

Python compilation, JavaScript syntax, four focused `tests/test_v05.py` tests, and synthetic squat/curl report generation were run. Full test suite, Flask endpoints, physical webcam, real MediaPipe, video encoding/playback and visual browser interaction are not validated in this release. No accuracy claim is made for real users. Before real testing, install requirements and run `python -m pytest -q` and `python tools/benchmark.py` from the project root.
