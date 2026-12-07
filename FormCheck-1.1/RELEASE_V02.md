# FormCheck 0.2 — movement explorer and decision reliability

## Implemented
- Separate sequential movement attempt IDs from completed repetition numbers. Valid partial cycles after the baseline may contribute depth/flexion evidence; they never increase the completed-rep count and cannot enter the baseline. Interrupted, too-fast and unreliable movements do not confirm changes. Confirmation requires the same metric and direction on consecutive eligible attempts. The canonical onset/confirmation fields are now `first_change_attempt` and `confirmation_attempt` in summary.json; counted-rep fields remain for compatibility and can be null when a partial attempt starts or confirms a change.
- Per-metric coverage: minimum 75% finite observations in the repetition buffer, and the existing maximum 25% tracking loss; baseline primary metrics must all be usable. This is an engineering heuristic, not a scientifically calibrated quality guarantee.
- Live and final analysis share decision logic; missing data, opposite tempo deviations, and long tracking gaps are handled more conservatively. Baseline still uses the first 3 eligible completed reps by default (configurable). Direction-specific rules remain as in the original research prototype.
- Web result explorer (English/Turkish): choose any movement attempt, inspect measured values and baseline differences, see rule pass/fail/unknown, choose a trend metric, view a representative observed baseline pose next to the chosen pose, and compare normalized movement curves. `details.json` stores the structured result. No invented measurements or stock images. Pose diagrams use actual landmark samples at the lowest smoothed primary angle, aligned at ankle (squat) or hip (curl) with a common pixel scale. The baseline curve is a pointwise median of 101 normalized time samples; missing intervals remain missing. Curves are descriptive only, not a new classifier.
- Live web camera readiness: sufficient visible required joints, initial joint angle, and 10 consecutive frames spanning at least 0.5 s on one side. Analysis starts only after both readiness and countdown; no automatic validation of lighting, camera viewpoint, or multiple people. CLI live behavior unchanged.
- Atomic reservation of one live camera, protected event snapshots, serialized Matplotlib output, invalid exercise requests rejected, upload deletion attempted after analysis. Last-frame JPEG and coordinate/report outputs still remain locally; automatic full retention/deletion management is not implemented.
- Reports and CSV now include movement attempt identifiers and metric coverage. The upper-arm metric is explicitly described as a torso-relative angle, not a directional elbow displacement.

## Verification (development environment)
`python -m pytest -q tests/test_formcheck.py tests/test_regressions.py tests/test_attempt_explorer.py`: **50 passed** (26 original core tests, 24 additional regression/feature tests).
`python tools/benchmark.py`: 180/180 correct synthetic counts; 180/180 single partial movements correctly excluded from count; 0/60 confirmed false alarms in steady synthetic sets; 120/120 injected changes detected. Estimated onset offset 1–3 attempts, confirmation latency 2–4 attempts. See `benchmark_v02.txt`.
Chromium smoke check: actual synthetic Job outputs for squat and curl injected into local HTML; attempt/metric selection, TR/EN switching, pose comparison and curves worked without JS errors. This does not verify the Flask HTTP endpoints. Flask and MediaPipe are unavailable in this environment; six existing Flask tests, real camera, and real human validity remain unverified. No real-world accuracy claim.

## Run on Windows
Extract to a new folder, open `technique-consistency` in VS Code and run:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -q
python -m formcheck app
```

Open http://127.0.0.1:5000 if a browser does not open automatically. Try **Demo** with both exercises, then inspect the Movement explorer. Try a real side-view recording next; for live camera stand in the starting pose until the readiness screen clears. Real camera validation and threshold calibration remain the priority. A 0–100 consistency score, session history, new exercises and ML training are deferred; they would require further methodological decisions or validation.
