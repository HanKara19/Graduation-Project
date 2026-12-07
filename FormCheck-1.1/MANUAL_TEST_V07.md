# Target-machine validation checklist (Windows)

Run from extracted `technique-consistency` directory in PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tools/benchmark.py
.\.venv\Scripts\python.exe -m formcheck app
```

1. Demo squat and curl: check counts, change onset and confirmation, baseline status, metrics, attempt selection, graph, both PDF/HTML languages.
2. Upload real side-view MP4 (with consent): compare manual count, inspect landmarks and replay interval, verify upload cleanup. Test corrupt MP4, non-video, variable-FPS recording.
3. Webcam: camera 0 then 1, lite/full models and resolutions, readiness, incomplete rep, tracking loss, finish early, start again. Verify camera released after error and after stop. Record actual FPS/latency separately.
4. With consent, enable local recording; play selected attempt, verify replay availability, timing caveat, and no saved video when disabled.
5. Create two profiles and a workout; run two sets; restart server. Verify independent history, comparison only for same profile/exercise/source class, PDF and report archive.
6. Delete one session after confirmation; verify only that session's files disappear. Test light/dark and TR/EN; enable local speech where installed.
7. Record expected/actual results, OS, Python and dependency versions, camera settings, model version, screenshots, and traceback for failures. Do not treat synthetic results as accuracy on people.

Real-recording calibration and independent evaluation remain v0.8 tasks.
