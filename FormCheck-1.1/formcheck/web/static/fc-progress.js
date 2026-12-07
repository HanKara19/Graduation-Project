/* FormCheck progress and achievements, computed only from /api/history rows.
 * Demo sessions never count. No achievement rewards doing more repetitions.
 */
"use strict";
(function () {
  // Clear Capture thresholds (documented in the UI text ach.clear.desc).
  const CLEAR_VISIBLE = 0.95;

  const isReal = r => r.mode === "live" || r.mode === "upload";
  const tracked = r => isReal(r) && !r.interrupted && Number(r.counted) > 0;   // a real set with at least one counted rep
  const day = r => String(r.created || "").slice(0, 10);

  function stats(rows, demo = false) {
    const real = rows.filter(r => demo ? r.mode === "demo" && !r.interrupted && Number(r.counted) > 0 : tracked(r));
    if (!rows.length) return { sets: null, reps: null, comparable: null };
    return {
      sets: real.length,
      reps: real.reduce((s, r) => s + (Number(r.counted) || 0), 0),
      comparable: real.reduce((s, r) => s + ((r.consistency && Number(r.consistency.assessed)) || 0), 0),
    };
  }
  function clearCapture(r) {
    return tracked(r) && r.valid_frame_ratio != null && r.valid_frame_ratio >= CLEAR_VISIBLE && r.tracking_gaps === 0;
  }
  function achievements(rows, profile = "guest") {
    const list = rows.filter(r => tracked(r) && (r.group?.profile_id || "guest") === profile);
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
    if (r.interrupted) return "interrupted";
    if (r.status === "no_reps") return "noReps";
    if (r.change_attempt != null) return "change";
    if (r.possible_change_attempt != null) return "possible";
    if (r.status === "no_baseline") return "noBaseline";
    if (r.status === "ok") return "noChange";
    return "uncertain";
  }
  window.FP = { isReal, tracked, stats, achievements, statusKey, clearCapture, CLEAR_VISIBLE };
})();
