# FormCheck 1.3 (analysis engine 0.9.2, unchanged)

Five additions for real recordings and for the project report. The analysis
decision is unchanged; `tools/benchmark.py` output is still identical to
`benchmark_v091.txt`.

## Live camera: lighting and other people

* **Lighting check** (`formcheck/lighting.py`): every 5th frame a small grey copy is measured.
  *Too dark* when the mean grey value is below 55; *back light* when at least 15 % of the picture
  is near-white and the person is clearly darker than the picture (40 grey levels) or dark
  themself. The most frequent level of the last 9 checks is shown. New setup check row
  "Lighting"; a note on the Train screen while it is not ok. Saved per set in
  `meta.lighting` (share of checks that were ok / dark / backlit). Prototype thresholds.
* **Other people**: the pose model now looks for up to two people. The analysed person is the
  one who continues the previous frame's position (on the first frame: the largest person), so a
  second person walking in does not take over the analysis. New setup check row "Only you in the
  picture"; a note on the Train screen; `meta.people_max`.
* Both rows are guidance: like the side-view estimate they make the first "I'm ready" press warn,
  but they never stop a set.

## Results and Research: compared with your previous set

The starting form of a set is compared with the **same profile's previous real set of the same
exercise** (and arm): squat depth, knee range of motion, trunk lean / curl peak, range, upper-arm
angle, trunk swing. A difference is "larger than your usual variation" when it exceeds the previous
starting form's own tolerance, the same yardstick the set analysis uses. Repetition time is not
compared. Demo sets are never compared. `GET /api/personal/<session>`.

## Progress: change across the sets of a workout

For a workout with at least two real sets of one exercise: one bar per set (green until the first
changed movement, red from there, a dot where the change was confirmed), and one sentence comparing
the first and the last set (earlier / later / same / new / gone / none). A set without a decision is
never treated as "no change". It describes the sets; it does not measure fatigue.

## Progress: download all sessions (CSV)

`GET /api/history.csv` / button on Progress: one row per set with profile, workout, set number,
counted and uncounted movements, warm-up and starting-form reps, status, first change and
confirmation movement, changed metrics, consistency counts, recording quality, settings, model and
version. UTF-8 with BOM (Turkish letters stay correct in spreadsheet programs). Empty cells where
nothing was measured, never 0. Demo sets are included and marked in `mode`.

## Verification

| Check | Result |
|---|---|
| `python -m pytest -q` | 190 passed |
| `node --test tests/js/*.test.mjs` | 27 passed |
| `python tools/browser_e2e.py` | 17 flows passed (new: two uploaded sets in one workout → previous-set comparison, trend, CSV; lighting and people rows) |
| `python tools/benchmark.py` vs `benchmark_v091.txt` | identical |

## Not verified

Lighting thresholds and two-person tracking on a real camera; the simulated test camera is dark,
so the browser tests always see "too dark". Native-speaker review of the new texts.
