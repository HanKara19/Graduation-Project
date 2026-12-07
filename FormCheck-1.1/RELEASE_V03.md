# FormCheck v0.3 — feature development

Based on v0.2. Existing pose estimation, segmentation, live feedback and change decisions are unchanged.

## New features
- Descriptive movement phase estimates (toward peak, near peak, return), based on the existing 101-sample normalized primary-angle curve and measured duration. Near peak means within 5 degrees of the minimum angle, not a detected stationary pause. Ambiguous or incomplete curves return unavailable. A median phase reference is displayed only when all baseline phase estimates are available.
- Normalized curve RMSE (degrees) against the median baseline curve, using only paired finite samples and at least 85% coverage. Timing normalization does not measure absolute speed; phase times are separate. Both outputs are descriptive, not part of automatic change detection.
- Personal consistency indicator: percent of fully assessed, counted post-baseline attempts with no directional deviation. Numerator, denominator and excluded post-baseline attempts are displayed. Not a technique quality, safety, fitness or clinical score. No eligible attempts means unavailable.
- Local web workout history with exercise and source filters, archived HTML report and JSON links. The archive reads completed web job directories from results, including older versions and after restart; demo records are labeled. It does not claim improvement across different camera conditions or personal baselines. CLI output folders are not indexed. Existing output files remain local; there is no automatic history deletion.
- New fields in details.json and summary.json, phase and pattern columns in reps.csv, indicator in HTML report.

## Verification status
Feature development pass, not final validation. Basic Python/JavaScript syntax and synthetic report smoke checks only. Added regression tests for the next full test phase. Flask server, real MediaPipe, physical camera, browser interactions and independent human recordings must still be validated. The initial descriptive thresholds (5 degrees and 85% paired coverage) have not been calibrated on real data.

## Run
Install requirements, then `python -m formcheck app`. Open History from the header; results appear after completing a web analysis. For full verification later: `python -m pytest -q` and `python tools/benchmark.py`.
