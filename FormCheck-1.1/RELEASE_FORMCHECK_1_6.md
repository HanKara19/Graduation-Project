# FormCheck 1.6: clearer results and live screen

Only the interface changed. The analysis is the same as in 1.5, so the benchmark and
`REAL_DATA_EVALUATION.md` still apply. All new text is available in the 8 languages.

## Results page

1. **Headline verdict first.** The result appears above the number tiles, at full width and
   in its colour: green for consistent, amber for unclear or possible change, red for a
   confirmed change, grey when too few reps were usable. It gives the reps where the change
   started and was confirmed, and what changed.
2. **"Every rep against your starting form" chart.** Each counted rep is a dot coloured by
   its verdict, drawn against the starting-form range (median ± tolerance) as a green band.
   The top of the chart says which side is worse. Selecting a dot (mouse or Enter/Space)
   selects that rep everywhere: rep strip, movement comparison, tempo. Buttons switch between
   the decision measurements.
3. **Balanced layout.** The reference set, previous-set comparison and tempo cards are in one
   row below the comparison. The side column now holds only the technique checks.

## Live screen

4. **Angle meter on the video.** A vertical bar runs from 180° at the top to 0° at the bottom.
   It shows the current joint angle, the line below which a movement counts, and the
   starting-form range once it exists. The bar turns green below the count line.
5. **Rep symbols under the counter.** One symbol per finished movement now appears right under
   the counter, so a screen recording shows each verdict as it happens. The colour legend
   stays below the video.
6. **Where to stand.** If nobody has been tracked for 1.5 s during a live set, a dashed
   side-view outline and the text "Stand side-on to the camera, with your whole body in the
   picture" appear over the video.
7. **Change moment.** A confirmed change frames the video in red for about 3 s, and a single
   deviation frames it in amber. The coach card takes the colour of the latest verdict. With
   "reduce motion" the frame does not pulse.

## Small fixes

8. The footer of Progress and Research now names the university, as on the home page. The
   All-Rounder achievement says "at least two different exercises", since push-ups exist.
9. Found while testing: a new CSS class named `.ghost` also styled the existing `.btn.ghost`
   link ("Open in Research"), so the link covered the page. The class was renamed, and a test
   now prevents such collisions.

## Checked

* 214 Python tests (6 new in `tests/test_v16.py`) and 32 JS unit tests (5 new).
* 17 browser flows, with new checks: the meter and its count line, symbols in the counter
  card, the red frame and coach colour on the demo's confirmed change, the headline before the
  tiles, the chart's 12 points and band, selecting reps from the chart by mouse and keyboard,
  and switching the measurement.
* 8 languages × 5 screens × desktop and phone: no missing keys, no text overflow, no
  horizontal scroll.
* The accessibility audit (headings, names, landmarks) passes. The headline verdict is an h2.
* Status gives the meter `count_angle` and `top_angle`.
