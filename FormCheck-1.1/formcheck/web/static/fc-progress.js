/* FormCheck progress and achievements, computed only from /api/history rows.
 * Demo sessions never count. No achievement rewards doing more repetitions.
 */
"use strict";
(function () {
  // Clear Capture thresholds (documented in the UI text ach.clear.desc).
  const CLEAR_VISIBLE = 0.95;

  const isReal = r => r.mode === "live" || r.mode === "upload";
  const tracked = r => isReal(r) && Number(r.counted) > 0;   // a real set with at least one counted rep
  const day = r => String(r.created || "").slice(0, 10);

  function stats(rows) {
    const real = rows.filter(isReal);
    if (!real.length) return { sets: null, reps: null, comparable: null };
    return {
      sets: real.length,
      reps: real.reduce((s, r) => s + (Number(r.counted) || 0), 0),
      comparable: real.reduce((s, r) => s + ((r.consistency && Number(r.consistency.assessed)) || 0), 0),
    };
  }
  function clearCapture(r) {
    return tracked(r) && r.valid_frame_ratio != null && r.valid_frame_ratio >= CLEAR_VISIBLE && r.tracking_gaps === 0;
  }
  function achievements(rows) {
    const list = rows.filter(tracked);
    const exercises = new Set(list.map(r => r.exercise));
    const days = new Set(list.map(day).filter(Boolean));
    const clear = list.filter(clearCapture);
    const first = list.slice().sort((a, b) => String(a.created).localeCompare(String(b.created)))[0];
    return [
      { key: "first", done: list.length >= 1, have: Math.min(1, list.length), need: 1, when: first ? day(first) : null },
      { key: "both", done: exercises.size >= 2, have: exercises.size, need: 2 },
      { key: "clear", done: clear.length >= 1, have: Math.min(1, clear.length), need: 1, unknown: !list.some(r => r.valid_frame_ratio != null) && list.length > 0 },
      { key: "routine", done: days.size >= 3, have: Math.min(3, days.size), need: 3 },
    ];
  }
  function statusKey(r) {
    if (r.status === "no_reps") return "noReps";
    if (r.change_attempt != null) return "change";
    if (r.possible_change_attempt != null) return "possible";
    if (r.status === "no_baseline") return "noBaseline";
    if (r.status === "ok") return "noChange";
    return "uncertain";
  }
  // 1.3: sets of one workout (same exercise and arm), for the set-to-set trend. Real sets only.
  function workoutGroups(rows) {
    const groups = {};
    rows.filter(r => isReal(r) && r.group && r.group.workout_id && r.group.set_number != null).forEach(r => {
      const key = r.group.workout_id + "|" + r.exercise + "|" + (r.arm || "");
      (groups[key] = groups[key] || { key, workout: r.group.workout_name, exercise: r.exercise, arm: r.arm || null, sets: [] }).sets.push(r);
    });
    return Object.values(groups).filter(g => g.sets.length >= 2)
      .map(g => (g.sets.sort((x, y) => x.group.set_number - y.group.set_number), g))
      .sort((x, y) => String(y.sets[y.sets.length - 1].created).localeCompare(String(x.sets[x.sets.length - 1].created)));
  }
  // First vs last set: when did a confirmed change start? A set without a decision is not compared.
  function trendSummary(g) {
    const first = g.sets[0], last = g.sets[g.sets.length - 1];
    const decided = r => r.change_attempt != null || r.status === "ok";
    if (!decided(first) || !decided(last)) return { key: "undecided" };
    const a = first.change_attempt, b = last.change_attempt;
    if (a == null && b == null) return { key: "stable" };
    if (a == null) return { key: "newChange", b };
    if (b == null) return { key: "gone", a };
    return { key: b < a ? "earlier" : b > a ? "later" : "same", a, b };
  }
  window.FP = { isReal, tracked, stats, achievements, statusKey, clearCapture, CLEAR_VISIBLE, workoutGroups, trendSummary };
})();
