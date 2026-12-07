# v0.6.0 — feature-development release

Built on v0.5. Existing analysis and report formats retained.

- Local SQLite profile labels and workout groups (`results/profiles.sqlite3`); monotonically allocated set numbers per workout. Profiles are not authenticated accounts and do not restrict access to data. Failed/cancelled starts may leave numbering gaps. Old sessions without grouping appear under Guest / standalone.
- History filters by profile and workout, comparison restricted to the same profile; each set builds its own personal reference. Baseline reset completes the current live set first, then the user starts a new set. Earlier saved results are not rewritten.
- Requested camera index 0–9 and 640×480 / 1280×720 / 1920×1080 resolution; actual resolution recorded when frames arrive. Hardware may ignore the request. No automatic device enumeration.
- Lite/Full/Heavy MediaPipe model and 2/3 consecutive usable attempts for persistence; defaults unchanged. These experimental options require real-data calibration.
- Optional spoken live alerts in the selected language when a local OS/browser speech voice is available. Existing visual feedback remains available. Speech not enabled by default.
- Light/dark theme saved in browser storage, shared by main and history pages.
- Bilingual printable PDF summary including decisions, group metadata, and measurement charts. JSON/CSV/HTML outputs retained. ReportLab is a new dependency.

## Development checks
Python compile and JavaScript syntax checks; four focused profile/group tests passed. CLI synthetic squat and curl reports generated (12 complete reps each); PDF creation verified. No full test suite, real camera/model, Flask runtime, browser speech, or end-to-end UI validation in this release environment (Flask unavailable). These are next-phase tasks, not claims of validated accuracy.

## Run
`python -m pip install -r requirements.txt`
`python -m formcheck app`

Use the existing Guest profile or create a local profile and optional workout. Select a workout before starting each set to group its results. Choose standalone for single-set analyses. PDF reports can be downloaded from the results and history screens. Local data remain in `results`; session deletion removes session artifacts but not the profile/workout labels in the SQLite database.
