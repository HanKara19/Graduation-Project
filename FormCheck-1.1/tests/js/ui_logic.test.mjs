// Unit tests of the browser-side logic (no browser needed): node --test tests/js/
// The real fc-core.js, fc-progress.js and fc-analysis.js are loaded into a VM context with a
// tiny window stub; language files are read from disk. Run from pytest via tests/test_js_unit.py.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import vm from "node:vm";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const STATIC = join(ROOT, "formcheck", "web", "static");

async function load(storage = {}, lang = "en") {
  const store = new Map(Object.entries(storage));
  const ctx = {
    console, Intl, Number, Math, JSON, Promise, Set, Map, Array, Object, String, Date,
    localStorage: { getItem: k => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, String(v)) },
    fetch: async url => {
      const m = /\/static\/i18n\/(\w+)\.json$/.exec(url);
      if (!m) return { ok: false, status: 404 };
      return { ok: true, json: async () => JSON.parse(readFileSync(join(STATIC, "i18n", m[1] + ".json"), "utf8")) };
    },
    document: { documentElement: { dataset: {} } },
  };
  ctx.window = ctx;
  vm.createContext(ctx);
  for (const f of ["fc-core.js", "fc-progress.js", "fc-analysis.js"]) vm.runInContext(readFileSync(join(STATIC, f), "utf8"), ctx, { filename: f });
  await ctx.FC.loadDict("en");
  if (lang !== "en") { await ctx.FC.loadDict(lang); ctx.FC.prefs.lang = lang; }
  return ctx;
}

// ------------------------------------------------------------------ fc-core
test("first open is English + Light + blue, whatever is missing", async () => {
  const { FC } = await load();
  assert.equal(FC.prefs.lang, "en"); assert.equal(FC.prefs.mode, "light"); assert.equal(FC.prefs.accent, "blue"); assert.equal(FC.prefs.motion, "auto");
});
test("stored preferences are restored separately; invalid values fall back", async () => {
  let { FC } = await load({ fc_lang: "pl", fc_mode: "dark", fc_accent: "teal", fc_motion: "reduce" });
  assert.deepEqual([FC.prefs.lang, FC.prefs.mode, FC.prefs.accent, FC.prefs.motion], ["pl", "dark", "teal", "reduce"]);
  ({ FC } = await load({ fc_lang: "xx", fc_mode: "neon", fc_accent: "pink" }));
  assert.deepEqual([FC.prefs.lang, FC.prefs.mode, FC.prefs.accent], ["en", "light", "blue"]);
  ({ FC } = await load({ fc_accent: "gold" }));
  assert.deepEqual([FC.prefs.lang, FC.prefs.mode, FC.prefs.accent], ["en", "light", "gold"], "one stored key must not reset the others");
});
test("t() fills placeholders, falls back to English and records the gap", async () => {
  const { FC } = await load({}, "tr");
  assert.equal(FC.t("ref.rep", { n: 4 }), "4. tekrar");
  assert.equal(FC.t("ready.go"), "Hazırım");
  assert.equal(FC.t("no.such.key"), "no.such.key");
  assert.ok(FC.missing.has("en:no.such.key"));
});
test("plural forms follow CLDR (Polish one/few/many)", async () => {
  const { FC } = await load({}, "pl");
  const forms = [1, 2, 5, 22, 25].map(n => FC.t("rs.reps", { n }));
  assert.deepEqual(forms.slice(0, 3), ["1 powtórzenie", "2 powtórzenia", "5 powtórzeń"]);
  assert.equal(forms[3], "22 powtórzenia", "22 uses the few form, like 2");
  assert.equal(forms[4], "25 powtórzeń", "25 uses the many form, like 5");
});
test("numbers use the language's decimal mark; missing values are a dash", async () => {
  assert.equal((await load({}, "en")).FC.fmt(12.5), "12.5");
  assert.equal((await load({}, "tr")).FC.fmt(12.5), "12,5");
  assert.equal((await load({}, "de")).FC.fmt(12.5), "12,5");
  const { FC } = await load();
  assert.equal(FC.fmt(null), "—"); assert.equal(FC.fmt(NaN), "—"); assert.equal(FC.pct(undefined), "—");
  assert.equal(FC.pct(0.95), "95%");
});
test("esc() escapes HTML", async () => {
  const { FC } = await load();
  assert.equal(FC.esc(`<b a="1">&'`), "&lt;b a=&quot;1&quot;&gt;&amp;&#39;");
});

// ------------------------------------------------------------------ fc-progress (achievements from real data only)
const row = (o) => ({ mode: "live", exercise: "squat", counted: 6, created: "2026-12-01T10:00:00", valid_frame_ratio: 0.99, tracking_gaps: 0, ...o });

test("demo sessions never count; empty history shows no numbers", async () => {
  const { FP } = await load();
  assert.deepEqual({ ...FP.stats([]) }, { sets: null, reps: null, comparable: null });
  const demo = [row({ mode: "demo", counted: 12 }), row({ mode: "demo", exercise: "curl", created: "2026-12-02" })];
  assert.deepEqual({ ...FP.stats(demo) }, { sets: null, reps: null, comparable: null });
  assert.ok(FP.achievements(demo).every(a => !a.done));
});
test("stats add real sets and reps only", async () => {
  const { FP } = await load();
  const s = FP.stats([row({ counted: 5, consistency: { assessed: 2 } }), row({ mode: "upload", counted: 7, consistency: { assessed: 4 } }), row({ mode: "demo", counted: 99 })]);
  assert.deepEqual({ ...s }, { sets: 2, reps: 12, comparable: 6 });
});
test("no reward for doing more reps", async () => {
  const { FP } = await load();
  const many = JSON.parse(JSON.stringify(FP.achievements([row({ counted: 500 })]).map(a => [a.key, a.done])));
  assert.deepEqual(many, [["first", true], ["both", false], ["clear", true], ["routine", false]]);
});
test("a set without counted reps does not count", async () => {
  const { FP } = await load();
  assert.ok(FP.achievements([row({ counted: 0 })]).every(a => !a.done));
});
test("Clear Capture: ≥ 95 % visible and no tracking gaps", async () => {
  const { FP } = await load();
  assert.equal(FP.CLEAR_VISIBLE, 0.95);
  assert.equal(FP.clearCapture(row({ valid_frame_ratio: 0.95 })), true, "boundary is inclusive");
  assert.equal(FP.clearCapture(row({ valid_frame_ratio: 0.949 })), false);
  assert.equal(FP.clearCapture(row({ tracking_gaps: 1 })), false);
  assert.equal(FP.clearCapture(row({ valid_frame_ratio: null })), false, "unknown quality is not a success");
  const old = FP.achievements([row({ valid_frame_ratio: null, tracking_gaps: null })]).find(a => a.key === "clear");
  assert.equal(old.done, false); assert.equal(old.unknown, true);
});
test("both exercises and a 3-day routine", async () => {
  const { FP } = await load();
  const sameDay = [row({}), row({ created: "2026-12-01T18:00:00" }), row({ created: "2026-12-01T20:00:00", exercise: "curl" })];
  const a = Object.fromEntries(FP.achievements(sameDay).map(x => [x.key, x]));
  assert.equal(a.both.done, true); assert.equal(a.routine.done, false); assert.equal(a.routine.have, 1);
  const days = [row({}), row({ created: "2026-12-03T09:00:00" }), row({ created: "2026-12-09T09:00:00" })];
  assert.equal(FP.achievements(days).find(x => x.key === "routine").done, true);
});
test("session status key: change before possible change before status", async () => {
  const { FP } = await load();
  assert.equal(FP.statusKey({ status: "ok", change_attempt: 9, possible_change_attempt: 7 }), "change");
  assert.equal(FP.statusKey({ status: "ok", possible_change_attempt: 7 }), "possible");
  assert.equal(FP.statusKey({ status: "ok" }), "noChange");
  assert.equal(FP.statusKey({ status: "no_reps" }), "noReps");
  assert.equal(FP.statusKey({ status: "no_baseline" }), "noBaseline");
  assert.equal(FP.statusKey({ status: "uncertain" }), "uncertain");
});

// ------------------------------------------------------------------ fc-analysis
test("rep labels add the movement number only when it differs", async () => {
  const { FA } = await load();
  assert.equal(FA.repLabel(3, 3), "Rep 3");
  assert.equal(FA.repLabel(3, 5), "Rep 3 (movement 5)");
  assert.equal(FA.repLabel(null, 4), "Movement 4 (not counted)");
});
test("attempt kinds follow role, deviations and confirmation", async () => {
  const { FA } = await load();
  const a = o => ({ role: "compared", number: 5, deviations: [], ...o });
  assert.equal(FA.attemptKind(a({ role: "baseline" })), "base");
  assert.equal(FA.attemptKind(a({})), "ok");
  assert.equal(FA.attemptKind(a({ deviations: [{}] })), "warn");
  assert.equal(FA.attemptKind(a({ deviations: [{}], confirmed: true })), "bad");
  assert.equal(FA.attemptKind(a({ role: "uncertain" })), "unclear");
  assert.equal(FA.attemptKind(a({ role: "uncertain", number: null })), "skip");
});
test("every bead has a symbol and a spoken label, not colour only", async () => {
  const { FA } = await load();
  const html = FA.beadsFromEvents([{ kind: "change", rep: 10, attempt: 10 }, { kind: "consistent", rep: 9, attempt: 9 }]);
  assert.match(html, /aria-label="Rep 9 · Consistent"/);
  assert.match(html, /aria-label="Rep 10 · Confirmed change"/);
  assert.ok(html.indexOf("Rep 9") < html.indexOf("Rep 10"), "movement order");
  assert.match(html, />✓</); assert.match(html, />!</);
});
test("verdict: confirmed change names start and confirmation", async () => {
  const { FA } = await load();
  const s = { result: { status: "ok", baseline_reps: [1, 2, 3], change_attempt: 10, confirmation_attempt: 11,
    details: { attempts: [{ attempt_id: 10, number: 10 }, { attempt_id: 11, number: 11 }] }, change_details: [] } };
  const v = FA.verdict(s);
  assert.equal(v.cls, "v-bad"); assert.equal(v.baseline, "1–3");
  assert.match(v.text, /Rep 10/); assert.match(v.text, /Rep 11/);
  assert.equal(FA.verdict({ result: { status: "ok", baseline_reps: [1, 2, 3] } }).cls, "v-ok");
  assert.equal(FA.verdict({ result: { status: "no_reps" } }).cls, "v-info");
});

// live gauge: last counted rep vs personal range
test("gauge: waits for the starting form, then shows the last rep against the range", async () => {
  const { FA } = await load();
  const none = FA.gauge({ angle: 120 }, "curl");
  assert.doesNotMatch(none, /class="gauge"/);
  assert.match(none, /Elbow angle now: 120°/);
  const bp = { metric: "peak_flexion", median: 41, threshold: 10 };
  const rangeOnly = FA.gauge({ baseline_primary: bp, angle: 150 }, "curl");
  assert.match(rangeOnly, /class="band"/); assert.doesNotMatch(rangeOnly, /class="mark"/);
  assert.match(rangeOnly, /31–51°/);
  const inside = FA.gauge({ baseline_primary: bp, last_rep_primary: { rep: 4, value: 42.4 }, angle: 164 }, "curl");
  assert.match(inside, /Rep 4: deepest point 42°/); assert.match(inside, /inside your starting-form range \(31–51°\)/);
  assert.match(inside, /left:23\.5\d*%/, "marker at 42.4 / 180");
  const outside = FA.gauge({ baseline_primary: bp, last_rep_primary: { rep: 9, value: 63 }, angle: 164 }, "curl");
  assert.match(outside, /outside your starting-form range/);
  const sq = FA.gauge({ baseline_primary: { median: 175, threshold: 12 }, last_rep_primary: { rep: 2, value: 179 } }, "squat");
  assert.match(sq, /163–180°/, "range is clipped to 0–180");
  assert.match(sq, /Knee angle now: —/);
});
test("gauge text is localised (Turkish decimal comma not used for whole degrees)", async () => {
  const { FA } = await load({}, "tr");
  const html = FA.gauge({ baseline_primary: { median: 41, threshold: 10 }, last_rep_primary: { rep: 4, value: 42.4 } }, "curl");
  assert.match(html, /4\. tekrar: en derin nokta 42°/);
  assert.match(html, /başlangıç formu aralığının içinde/);
});

// pose drawing
const pose = (pts, angle) => ({ peak_pose: { points: pts, angle } });
const curlBase = { number: 1, attempt_id: 1, ...pose({ hip: [0.5, 0.8], shoulder: [0.5, 0.4], elbow: [0.52, 0.6], wrist: [0.6, 0.45] }, 43.2) };
const curlRow = { number: 10, attempt_id: 10, deviations: [], role: "compared", ...pose({ hip: [0.5, 0.8], shoulder: [0.49, 0.4], elbow: [0.53, 0.6], wrist: [0.62, 0.48] }, 56) };

test("pose drawing: labels every joint, measured joint carries its angle, dumbbell for curl", async () => {
  const { FA } = await load();
  const html = FA.poseCompare(curlBase, curlRow, "curl", "side");
  for (const j of ["shoulder", "elbow 43°", "elbow 56°", "wrist", "hip"]) assert.ok(html.includes(">" + j + "<"), j);
  assert.doesNotMatch(html, /NaN|undefined/);
  assert.equal((html.match(/<g aria-hidden="true" transform/g) || []).length, 2, "one dumbbell per pose");
  assert.doesNotMatch(html, /class="floor"/);
  assert.match(html, /drawing aid/);
});
test("pose drawing: floor line for squat, overlay labels only the selected movement", async () => {
  const { FA } = await load();
  const b = { number: 1, attempt_id: 1, ...pose({ ankle: [0.5, 0.9], knee: [0.55, 0.7], hip: [0.45, 0.6], shoulder: [0.5, 0.35] }, 87) };
  const r = { number: 5, attempt_id: 5, deviations: [{}], role: "compared", ...pose({ ankle: [0.5, 0.9], knee: [0.56, 0.7], hip: [0.44, 0.62], shoulder: [0.52, 0.36] }, 91) };
  const side = FA.poseCompare(b, r, "squat", "side");
  assert.equal((side.match(/class="floor"/g) || []).length, 2);
  assert.ok(side.includes(">knee 87°<") && side.includes(">knee 91°<"));
  const over = FA.poseCompare(b, r, "squat", "overlay");
  assert.equal((over.match(/class="jl/g) || []).length, 4, "labels for one pose only");
  assert.ok(over.includes(">knee 91°<") && !over.includes(">knee 87°<"));
});
test("pose drawing: labels stay inside the drawing area", async () => {
  const { FA } = await load();
  const html = FA.poseCompare(curlBase, curlRow, "curl", "side");
  for (const m of html.matchAll(/<text class="jl[^"]*" x="([\d.-]+)" y="([\d.-]+)" text-anchor="(\w+)"/g)) {
    const [x, y] = [Number(m[1]), Number(m[2])];
    assert.ok(x >= 0 && x <= 220 && y >= 0 && y <= 200, m[0]);
  }
});
test("pose drawing: missing landmarks give an honest note, not a guess", async () => {
  const { FA } = await load();
  assert.match(FA.poseCompare({ peak_pose: {} }, curlRow, "curl", "side"), /class="note"/);
  assert.match(FA.poseCompare({ ...curlBase, peak_pose: { points: { shoulder: [0, 0] } } }, curlRow, "curl", "side"), /class="note"/, "no anchor joint");
});

// replay
test("replay: offered only for an upload in this tab or a consented live recording", async () => {
  const { FA } = await load();
  const rowI = { t_start: 1, t_end: 3, replay_interval: [1.5, 3.5] };
  assert.equal(FA.replayInfo({ kind: "live", result: {} }, rowI, null).reason, "none");
  assert.equal(FA.replayInfo({ kind: "live", result: { replay: { requested: true, available: false } } }, rowI, null).reason, "failed");
  const live = FA.replayInfo({ kind: "live", id: "s1", result: { replay: { available: true } } }, rowI, null);
  assert.equal(live.ok, true); assert.deepEqual([...live.interval], [1.5, 3.5]); assert.equal(live.src, "/results/s1/replay.webm");
  const up = FA.replayInfo({ kind: "upload", result: {} }, rowI, "blob:x");
  assert.equal(up.ok, true); assert.deepEqual([...up.interval], [1, 3]);
  assert.equal(FA.replayInfo({ kind: "upload", result: {} }, { t_start: 3, t_end: 3 }, "blob:x").reason, "outside");
  assert.equal(FA.replayInfo({ kind: "upload", result: {} }, rowI, null).reason, "none", "upload after reload has no local file");
});

// ------------------------------------------------------------------ 1.3: set-to-set trend
const setRow = (n, change, status = change ? "ok" : "ok", extra = {}) => ({
  id: "s" + n, mode: "live", exercise: "squat", created: "2026-12-12T10:0" + n, status, change_attempt: change,
  counted: 10, left_out: 0, group: { workout_id: "w1", workout_name: "Leg day", set_number: n }, ...extra,
});
test("workout groups need two real sets of one exercise; demo and loose sets are ignored", async () => {
  const { FP } = await load();
  const rows = [setRow(1, 9), setRow(2, 6), { ...setRow(3, null), mode: "demo" }, { ...setRow(4, 7), group: {} },
                { ...setRow(5, null), exercise: "curl" }];
  const g = FP.workoutGroups(rows);
  assert.equal(g.length, 1);
  assert.deepEqual(JSON.parse(JSON.stringify(g[0].sets.map(r => r.group.set_number))), [1, 2]);   // VM realm arrays
});
test("trend compares the first and the last set and never treats 'no decision' as 'no change'", async () => {
  const { FP } = await load();
  const grp = sets => ({ sets });
  assert.deepEqual(JSON.parse(JSON.stringify(FP.trendSummary(grp([setRow(1, 9), setRow(2, 8), setRow(3, 6)])))), { key: "earlier", a: 9, b: 6 });
  assert.equal(FP.trendSummary(grp([setRow(1, 5), setRow(2, 8)])).key, "later");
  assert.equal(FP.trendSummary(grp([setRow(1, null), setRow(2, 7)])).key, "newChange");
  assert.equal(FP.trendSummary(grp([setRow(1, 7), setRow(2, null)])).key, "gone");
  assert.equal(FP.trendSummary(grp([setRow(1, null), setRow(2, null)])).key, "stable");
  assert.equal(FP.trendSummary(grp([setRow(1, null, "uncertain"), setRow(2, 7)])).key, "undecided");
});
test("previous-set comparison texts: first set, notable and within", async () => {
  const { FA } = await load();
  assert.match(FA.personalHtml({ available: false, reason: "first" }, "squat"), /first Squat set/);
  const html = FA.personalHtml({ available: true, previous: { created: "2026-12-10T10:00:00" }, metrics: [
    { metric: "depth_knee_min", unit: "deg", previous: 92, current: 80, delta: -12, tolerance: 8, notable: true },
    { metric: "knee_rom", unit: "deg", previous: 80, current: 82, delta: 2, tolerance: 10, notable: false }] }, "squat");
  assert.match(html, /larger than your usual variation/);
  assert.match(html, /within your usual variation/);
  assert.match(html, /deeper/);
});

// ------------------------------------------------------------------ 1.6: live meter, outline, rep chart
test("live meter: count line, current angle and starting-form band at the right height", async () => {
  const { FA } = await load();
  assert.equal(FA.liveMeter({ angle: null, count_angle: 90 }, "curl"), "");
  const h = FA.liveMeter({ angle: 45, count_angle: 90, baseline_primary: { median: 40, threshold: 10 } }, "curl");
  assert.match(h, /class="meter hit"/);                       // below the count line
  assert.match(h, /m-count" style="top:50\.00%/);              // 90° is half way
  assert.match(h, /m-now" style="top:75\.00%/);                // 45°
  assert.match(h, /m-band" style="top:72\.22%;height:11\.11%/); // 30–50°
  assert.match(h, /aria-label="Elbow angle now 45°\. A movement is counted once it goes below 90°\."/);
  assert.doesNotMatch(FA.liveMeter({ angle: 150, count_angle: 110 }, "squat"), /hit|m-band/);
});
test("standing outline exists for every exercise", async () => {
  const { FA } = await load();
  for (const ex of ["squat", "curl", "pushup", "auto"]) assert.match(FA.ghostSVG(ex), /^<svg [^>]*aria-hidden="true"/);
});
function chartDetails() {
  const at = (id, v, role, extra = {}) => ({ attempt_id: id, number: id, role, confirmed: false, deviations: [], metrics: { peak_flexion: v, duration_s: 1.2 }, ...extra });
  return {
    exercise: "curl",
    metrics: [{ key: "peak_flexion", label: "Peak flexion", unit: "deg", direction: "higher_worse", primary: true },
              { key: "duration_s", label: "Time", unit: "s", direction: "both", primary: true },
              { key: "extension", label: "Ext", unit: "deg", direction: "lower_worse", primary: false }],
    baseline: { peak_flexion: { median: 42, threshold: 10 } },
    attempts: [at(1, 44, "warmup"), at(2, 41, "baseline"), at(3, 42, "baseline"), at(4, 43, "baseline"), at(5, 45, "compared"),
               at(6, 58, "compared", { deviations: [{ metric: "peak_flexion" }] }), at(7, 63, "compared", { confirmed: true }),
               { attempt_id: 8, number: null, role: "uncertain", confirmed: false, deviations: [], metrics: { peak_flexion: 90 } }],
  };
}
test("rep chart: one point per counted rep, colours by verdict, band from the starting form", async () => {
  const { FA } = await load();
  const D = chartDetails(), svg = FA.repChart(D, "peak_flexion", 6);
  assert.equal((svg.match(/class="rc-pt"/g) || []).length, 7);   // the uncounted movement is left out
  assert.match(svg, /data-attempt="7"[^>]*aria-label="Rep 7: 63°, Confirmed change"/);
  assert.match(svg, /data-attempt="6"[^>]*aria-pressed="true"/);
  assert.match(svg, /<rect [^>]*fill:var\(--sem-ok\)/);
  assert.match(svg, /higher = further from good form/);
  assert.match(svg, /fill:var\(--sem-bad\)/); assert.match(svg, /fill:var\(--sem-warn\)/); assert.match(svg, /fill:var\(--surface\)/);
  // no starting form yet: points without a band, and a note instead
  const noBand = FA.repChart({ ...D, baseline: {} }, "peak_flexion", null);
  assert.doesNotMatch(noBand, /<rect /); assert.match(noBand, /appears once a starting form exists/);
  // only primary measurements that were measured are offered
  assert.deepEqual(JSON.parse(JSON.stringify(FA.repChartMetrics(D).map(m => m.key))), ["peak_flexion", "duration_s"]);
  assert.match(FA.repChart({ ...D, attempts: [] }, "peak_flexion"), /class="help"/);
});
test("rep chart: axis of a measurement that cannot be negative starts at 0 or above", async () => {
  const { FA } = await load();
  const D = chartDetails();
  D.metrics.push({ key: "trunk_swing", label: "Swing", unit: "deg", direction: "higher_worse", primary: true });
  D.attempts.forEach((a, i) => { a.metrics.trunk_swing = i % 3; });
  D.baseline.trunk_swing = { median: 1, threshold: 5 };
  const labels = [...FA.repChart(D, "trunk_swing").matchAll(/text-anchor="end"[^>]*>(-?[\d.,]+)</g)].map(m => Number(m[1].replace(",", ".")));
  assert.ok(labels.length === 5, String(labels));
  assert.ok(Math.min(...labels) >= 0, String(labels));
});
test("new 1.6 texts exist in all eight languages", async () => {
  const keys = ["meter.count", "meter.band", "meter.aria", "ghost.text", "train.legendNote", "rc.title", "rc.help", "rc.band", "rc.worseUp", "rc.worseDown", "rc.noBand", "rc.metric", "rc.point", "rc.aria", "rc.xAxis"];
  for (const l of ["en", "tr", "de", "es", "fr", "it", "pt", "pl"]) {
    const d = JSON.parse(readFileSync(join(STATIC, "i18n", l + ".json"), "utf8"));
    for (const k of keys) assert.ok(typeof d[k] === "string" && d[k].trim(), l + " " + k);
  }
});
