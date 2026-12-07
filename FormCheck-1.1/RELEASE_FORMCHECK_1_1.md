# FormCheck 1.1 — Reliability & experience update

UI release 1.1, keeping the v0.9.1 analysis engine and its scientific rules. The original archive is not modified. All eight languages and six accent colors, Light/Dark/System modes, privacy/consent rules and independent blinded lab are retained.

## Reliability fixes
- An unexpected camera read failure after a successful frame now ends the job with `camera_disconnected`, not a successful finish. Available partial results are archived, flagged in Progress/Research and English/Turkish reports, and excluded from completed-set statistics and achievements. A read blocked indefinitely by the camera driver is not solved by this change.
- Progress totals follow profile, workout, exercise, source and date filters. Failed zero-rep records and interrupted sets stay visible but are excluded from completed totals. Achievements are calculated for the selected real profile only; no aggregated or demo awards.
- History exposes the actual archive file inventory. Research export links only offer the CSV files that exist. The history bead cache stores attempt data rather than translated HTML.
- Backend live compared-count is independent of the bounded recent-event list. The peak-range visualization no longer implies that the instantaneous angle is a live pass/fail score.
- Status polling displays a reconnecting warning on failure, uses a five-second fetch timeout and clears the warning after recovery.

## Experience
- Optional four-step first-visit quick guide; skip or reopen from Help.
- Native fullscreen workout when supported by the browser, large rep count, accessible finish button and live voice toggle.
- Profile/exercise/date-filtered activity and recording-quality charts from actual history. Tracking quality is not a technique score.
- Shared video replay speed selector (0.5×, 0.75×, 1×), where a replay is available. Existing measured side-by-side/overlay comparison is preserved.
- Refined achievement artwork with earned markers; respects reduced-motion preferences. No extra rep targets or artificial fitness scores.
- All new user-facing messages translated in eight locale files; translations need native-speaker review.

## Distribution and limitations
This is a clean release: previous results, profile database, `.git`, virtual environment and temporary files are not included. The full pose model is included; other variants may require internet to download. Exact Windows dependency pins, an offline dependency bundle, native Windows installer, and human-subject validation are not provided. Existing installation scripts and working model/camera fallback corrections are preserved.

See `TEST_RESULTS_1_1.txt` for executed checks and environment limitations. Full Flask/MediaPipe webcam, real audio, physical devices and Windows batch validation remain necessary.
