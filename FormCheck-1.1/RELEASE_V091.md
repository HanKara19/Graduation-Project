# v0.9.1 — Research validity and bug fixes

Based on Claude's v0.9 archive. No new exercise, UI redesign, trained model,
change-detection threshold tuning, or changes to the academic report/slides.

## Fixes

1. **Temporal matching:** require at least 50% overlap of both intervals, with
   one-to-one matching; unmatched onset/confirmation remains null. No nearest
   movement fallback. CSV/JSON reports expose unmatched predictions and original
   attempt IDs. The matching criterion is a predefined pilot choice, not a
   validated threshold. Matching is greedy (largest overlap, then IoU).
2. **Evaluation:** distinguish selective precision/recall/F1 from overall
   detection metrics. Positive abstentions count as missed detections in overall
   recall/F1; negative abstentions are not true negatives. Overall onset
   accuracy uses all eligible positive labels, not just matched detections.
   Legacy precision/recall/F1 JSON keys remain selective for compatibility.
3. **Final decision:** an unconfirmed end-of-set deviation is `uncertain`, not
   a negative decision. The web and bilingual reports explain uncertainty.
   Reliability thresholds are unchanged. A partial measurement is not counted
   as a full repetition.
4. **Methods:** M1 is a non-personal new fixed-rule violation proxy (requires a
   prior measured pass), not an equivalent personalized change detector; it
   breaks persistence on missing/partial movements and is excluded from
   selection. M2 uses only absolute minimum tolerances; M3–M5 retain the
   application thresholds. Each method calculates its own assessment coverage
   (baseline observations included). Newly saved record precision is retained
   for replay near thresholds. Re-run old results for experimental use.
5. **Selection:** maximize overall detection F1 times decision coverage on the
   calibration split, with documented tie-breakers. This pragmatic ranking is
   predeclared; it is not a validated clinical or statistical score.
6. **Independent evaluation:** grid comparisons are calibration-only; assigned
   test sets cannot be included in raw evaluation. The frozen configuration
   snapshots both splits, label data, recording hashes, result records and
   Python source/dependency specification hashes. All records must be present.
   Changes after freezing invalidate the test. Local files are still accessible:
   this is a workflow guard, not a security boundary. Independent test records
   must not be manually inspected or used for tuning. Re-running v0.9 results
   with v0.9.1 is recommended before freezing; the manifest checks integrity
   after freezing, not provenance of results generated before freezing.
7. **Windows:** installer now checks doctor exit status, and helper scripts
   preserve failure exit codes. They have not been run on Windows.

## Verification in this environment

- Python compile check passed.
- 120 tests passed (113 existing non-Flask tests + 7 new regression tests).
  Three test modules that import Flask were excluded because Flask was absent
  and could not be installed from the local package cache; 14 of the original
  127 tests therefore remain unverified here. No all-tests-passed claim.
- 180-set synthetic benchmark independently run: 180/180 count and incomplete
  rejection, 120/120 injected changes detected, 0/60 false changes; 37/60
  stable sets received a negative decision, 23/60 abstained. See benchmark_v091.txt.
  Onset offsets 1–3 movements; confirmation delays 2–4 movements.
- 270 independently defined synthetic scenarios (2 exercises × 15 seeds ×
  3 onset conditions × 3 persistence settings), using mixed partials and frame
  dropouts: live/final onset and first confirmation agree in 270/270.
  Reproduce with `python tools/check_live_final.py`.
- Both CLI demo modes ran and produced English/Turkish HTML and PDF reports.
- No real MediaPipe model, physical webcam, Flask endpoints, browser playback,
  Windows scripts or real human evaluation were verified in this environment.
- Synthetic results are software logic checks, not human performance estimates.

## Next

Use `install_windows.bat`, `check_system.bat`, then `python -m pytest -q` from
an activated Windows virtual environment. Resolve actual runtime errors before
collecting independent real-person recordings. No experiment scores are claimed.
