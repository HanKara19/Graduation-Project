/* FormCheck result + detailed-analysis rendering, shared by Workout results and Research.
 * Every number shown here comes from the server (job status or archived summary/details).
 * Wording is localised from structured fields (event kind, metric key, rule key), never by
 * translating the server's English sentence.
 */
"use strict";
(function () {
  const t = (k, v) => FC.t(k, v), esc = FC.esc, fmt = FC.fmt;
  const RULES_BY_EX = { squat: ["squat_depth", "squat_lean", "squat_stand"], curl: ["curl_top", "curl_extend", "curl_drift", "curl_swing"],
    pushup: ["pushup_depth", "pushup_lockout", "pushup_body"] };
  const PRIMARY = { squat: "depth_knee_min", curl: "peak_flexion", pushup: "depth_elbow_min" };
  // Check thresholds in use (built-in or calibrated, 1.4), shown inside the check names.
  const THRESH = { squat_depth: 110, squat_lean: 50, squat_stand: 160, curl_top: 60, curl_extend: 150, curl_drift: 30, curl_swing: 15,
    pushup_depth: 100, pushup_lockout: 155, pushup_body: 20 };
  if (typeof fetch === "function" && typeof location !== "undefined") {
    fetch("/api/rules").then(r => r.ok ? r.json() : null).then(j => {
      if (j && j.thresholds) Object.values(j.thresholds).forEach(x => Object.assign(THRESH, x));   // used from the next render on
    }).catch(() => {});
  }
  const SYMBOL = { warm: "W", base: "B", ok: "✓", warn: "~", bad: "!", skip: "—", unclear: "?" };

  // ------------------------------------------------------------- wording
  function exName(ex) { return t({ curl: "ex.curl", auto: "ex.auto", pushup: "ex.pushup" }[ex] || "ex.squat"); }
  // Exercise name for a history row; both-arms curl sessions add the arm (1.2).
  function exLabel(r) { return exName(r.exercise) + (r.arm ? " · " + t("arm." + r.arm) : ""); }
  function srcName(kind) { return t("src." + (kind || "demo")); }
  function metricName(m) {
    const key = typeof m === "string" ? m : m && m.key;
    return FC.has("metric." + key) ? t("metric." + key) : (m && m.label) || key;
  }
  function valText(v, unit) {
    if (v == null || !Number.isFinite(Number(v))) return "—";
    return fmt(v, 2) + (unit === "deg" ? "°" : " " + t("unit.s"));
  }
  function phrase(d) {
    const key = "phrase." + d.metric + "." + (d.delta >= 0 ? "up" : "down");
    if (!FC.has(key)) return d.phrase || metricName(d.metric);
    const v = d.unit === "s" ? fmt(Math.abs(d.delta), 1) : fmt(Math.round(Math.abs(d.delta)), 0);
    return t(key, { v });
  }
  function ruleText(k) { return FC.has("rule." + k) ? t("rule." + k, { v: THRESH[k] != null ? fmt(THRESH[k], 0) : "?" }) : k; }
  // Rep number, plus the movement number only when they differ (same rule as numbering.py).
  function repLabel(rep, attempt) {
    if (rep == null) return t("ref.movementNotCounted", { m: attempt });
    return t("ref.rep", { n: rep }) + (attempt != null && attempt !== rep ? t("ref.movementSuffix", { m: attempt }) : "");
  }
  function attemptById(R, id) { return ((R.details || {}).attempts || []).find(a => a.attempt_id === id); }
  function refFor(R, id) { const a = attemptById(R, id); return repLabel(a && a.number != null ? a.number : null, id); }

  function eventText(e, exercise) {
    const R = repLabel(e.rep != null ? e.rep : null, e.attempt);
    const what = (e.deviations || []).slice(0, 2).map(phrase).join(", ");
    let s;
    switch (e.kind) {
      case "warmup": s = t("ev.warmup", { ref: R }); break;
      case "building": s = t("ev.building", { ref: R, c: e.baseline_count, n: e.baseline_n }); break;
      case "baseline_unstable": s = t("ev.baselineUnstable"); break;
      case "baseline_ready": s = t("ev.baselineReady", { ref: R, reps: ((e.info || {}).reps || []).join(", ") }); break;
      case "consistent": s = t("ev.consistent", { ref: R }); break;
      case "deviation": s = t("ev.deviation", { ref: R, what }); break;
      case "change": s = t("ev.change", { ref: R, what }); break;
      case "unclear": s = t("ev.unclear", { ref: R }); break;
      case "partial_change": s = t("ev.partialChange", { m: (e.info || {}).attempt_id, what }); break;
      case "partial_deviation": s = t("ev.partialDeviation", { m: (e.info || {}).attempt_id, what }); break;
      case "not_counted": {
        let why = FC.has("nc." + e.reason) ? t("nc." + e.reason) : e.reason;
        if (e.reason === "incomplete" && e.info && e.info.reached != null)
          why += t("nc.reached", { angle: t(exercise === "squat" ? "angle.knee" : "angle.elbow"), a: e.info.reached, b: e.info.needed });
        s = t("ev.notCounted", { m: e.attempt, why }); break;
      }
      default: s = e.text || "";
    }
    const rules = (e.rules || []).map(r => t("ev.check", { rule: ruleText(Array.isArray(r) ? r[0] : r.key) }));
    return rules.length ? s + " " + rules.join(" ") : s;
  }
  function eventKind(e) {
    return { warmup: "warm", building: "base", baseline_ready: "base", baseline_unstable: "warn", consistent: "ok", deviation: "warn", change: "bad",
      unclear: "unclear", not_counted: "skip", partial_change: "bad", partial_deviation: "warn" }[e.kind] || "unclear";
  }
  function attemptKind(a) {
    if (a.confirmed) return "bad";
    if (a.role === "warmup") return "warm";
    if (a.role === "baseline") return "base";
    if (a.role === "uncertain") return a.number == null ? "skip" : "unclear";
    if (a.role === "partial") return a.deviations.length ? "warn" : "skip";
    return a.deviations.length ? "warn" : "ok";
  }
  function attemptStatus(a) { return t("kind." + attemptKind(a)); }
  function bead(kind, label, opts) {
    opts = opts || {};
    const sym = SYMBOL[kind] || "?";
    const tag = opts.button ? "button" : "span";
    const attrs = opts.button ? ' type="button" data-attempt="' + opts.id + '" aria-pressed="' + !!opts.pressed + '"' : "";
    return '<li class="bead"><' + tag + ' class="b k-' + kind + '"' + attrs + ' aria-label="' + esc(label + " · " + t("kind." + kind)) + '" title="' + esc(label + " · " + t("kind." + kind)) + '">' +
      sym + '</' + tag + '>' + (opts.caption != null ? '<small aria-hidden="true">' + esc(opts.caption) + '</small>' : "") + "</li>";
  }
  function legend(kinds) {
    return '<div class="legend" aria-hidden="false">' + (kinds || ["warm", "base", "ok", "warn", "bad", "skip", "unclear"])
      .map(k => '<span><span class="b k-' + k + '" aria-hidden="true">' + SYMBOL[k] + '</span>' + esc(t("kind." + k)) + "</span>").join("") + "</div>";
  }
  function beadsFromEvents(events) {
    // Newest first from the server; show in movement order, one bead per finished movement.
    const list = (events || []).filter(e => e.kind !== "baseline_unstable" || e.rep != null).slice().reverse();
    return list.map(e => {
      const kind = eventKind(e);
      const caption = e.rep != null ? e.rep : "×";
      return bead(kind, repLabel(e.rep != null ? e.rep : null, e.attempt), { caption });
    }).join("");
  }
  function counts(D) {
    const C = (D && D.insights && D.insights.consistency) || null;
    return C;
  }

  // ------------------------------------------------------------- live gauge
  // Personal range of the deepest point (starting form) and where the LAST rep's deepest point landed.
  // The live angle is shown as text only: mid-rep values are not compared with the range.
  function gauge(s, ex) {
    const bp = s.baseline_primary, last = s.last_rep_primary, label = t(ex === "squat" ? "angle.knee" : "angle.elbow");
    const now = '<p class="help">' + esc(t("train.angleNow", { label, a: s.angle == null ? "—" : s.angle + "°" })) + "</p>";
    if (!bp || !Number.isFinite(bp.median)) {
      return (last ? '<p class="small"><b>' + esc(t("train.lastRep", { ref: repLabel(last.rep, null), v: fmt(last.value, 0) })) + "</b></p>" : "") + '<p class="help">' + esc(t("train.gaugeLater")) + "</p>" + now;
    }
    const lo = Math.max(0, bp.median - bp.threshold), hi = Math.min(180, bp.median + bp.threshold);
    const inside = last && last.value >= lo && last.value <= hi;
    const range = { lo: Math.round(lo), hi: Math.round(hi) };
    return '<div class="gauge" role="img" aria-label="' + esc(last ? t("train.gaugeAria", { label, v: fmt(last.value, 0), ...range }) : t("train.rangeOnly", range)) + '"><span class="band" style="left:' + (lo / 180 * 100) + "%;width:" + ((hi - lo) / 180 * 100) + '%"></span>' +
      (last ? '<span class="mark" style="left:' + Math.max(0, Math.min(100, last.value / 180 * 100)) + '%"></span>' : "") + "</div>" +
      (last ? '<p class="small" style="margin-top:8px"><b>' + esc(t("train.lastRep", { ref: repLabel(last.rep, null), v: fmt(last.value, 0) })) + "</b> · " + esc(t(inside ? "train.inRange" : "train.outRange", range)) + "</p>"
            : '<p class="help">' + esc(t("train.rangeOnly", range)) + "</p>") + now;
  }

  // ------------------------------------------------------------- live angle meter (1.6)
  // Vertical bar on the video: 180° at the top, 0° at the bottom, so going down in the movement
  // moves the marker down. Shows the counting line and, once it exists, the starting-form range.
  function liveMeter(s, ex) {
    const a = s.angle, c = s.count_angle;
    if (a == null || c == null || !Number.isFinite(a)) return "";
    const pos = v => (100 - Math.max(0, Math.min(180, v)) / 180 * 100).toFixed(2);
    const label = t(ex === "squat" ? "angle.knee" : "angle.elbow");
    const bp = s.baseline_primary;
    let band = "";
    if (bp && Number.isFinite(bp.median) && Number.isFinite(bp.threshold)) {
      const lo = Math.max(0, bp.median - bp.threshold), hi = Math.min(180, bp.median + bp.threshold);
      band = '<span class="m-band" style="top:' + pos(hi) + "%;height:" + (pos(lo) - pos(hi)).toFixed(2) + '%" title="' + esc(t("meter.band")) + '"></span>';
    }
    const hit = a <= c;
    return '<div class="meter' + (hit ? " hit" : "") + '" role="img" aria-label="' + esc(t("meter.aria", { label, a, c: fmt(c, 0) })) + '">' +
      '<span class="m-fill" style="height:' + pos(a) + '%"></span>' + band +
      '<span class="m-count" style="top:' + pos(c) + '%"><em>' + esc(t("meter.count")) + "</em></span>" +
      '<span class="m-now" style="top:' + pos(a) + '%"></span></div>';
  }

  // Side-view outline shown while nobody is tracked (1.6): where to stand, not a measurement.
  function ghostSVG(ex) {
    const st = 'fill="none" stroke="currentColor" stroke-width="6" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="10 9"';
    if (ex === "pushup") return '<svg viewBox="0 0 300 140" width="100%" height="100%" aria-hidden="true" focusable="false"><circle cx="40" cy="62" r="16" ' + st +
      '/><path d="M58 70 L170 92 L262 112 M70 74 L74 126 M262 112 L284 120" ' + st + "/></svg>";
    const arm = ex === "curl" ? "M100 58 L102 104 L128 82" : "M100 60 L134 96";
    return '<svg viewBox="0 0 200 230" width="100%" height="100%" aria-hidden="true" focusable="false"><circle cx="100" cy="24" r="17" ' + st +
      '/><path d="M100 44 L102 128 L104 176 L100 222 M102 128 L98 176 L102 222 M' + arm.slice(1) + '" ' + st + "/></svg>";
  }

  // ------------------------------------------------------------- rep chart (1.6)
  // Every counted rep's value of one measurement against the starting-form range (median ± tolerance).
  function repChart(D, key, selectedId) {
    const metric = (D.metrics || []).find(m => m.key === key) || (D.metrics || [])[0];
    if (!metric) return '<p class="help">' + esc(t("an.noMeasurements")) + "</p>";
    const pts = (D.attempts || []).filter(a => a.number != null && a.metrics && Number.isFinite(a.metrics[metric.key]));
    if (!pts.length) return '<p class="help">' + esc(t("an.noMeasurements")) + "</p>";
    const stat = D.baseline && D.baseline[metric.key];
    const hasBand = stat && Number.isFinite(stat.median) && Number.isFinite(stat.threshold);
    const vals = pts.map(a => a.metrics[metric.key]).concat(hasBand ? [stat.median - stat.threshold, stat.median + stat.threshold] : []);
    let low = Math.min(...vals), high = Math.max(...vals);
    const nonneg = Math.min(...pts.map(a => a.metrics[metric.key])) >= 0;   // a tolerance band may reach below 0, the values cannot
    const pad = Math.max((high - low) * .18, metric.unit === "deg" ? 3 : .1); low -= pad; high += pad;
    if (nonneg) low = Math.max(0, low);   // no negative axis for values that cannot be negative
    const W = 900, H = 290, L = 56, R = 24, T = 28, B = 42;
    const n = pts.length, x = i => n === 1 ? (L + W - R) / 2 : L + (W - L - R) * i / (n - 1), y = v => T + (H - T - B) * (high - v) / (high - low);
    let out = '<svg class="chart repchart" viewBox="0 0 ' + W + " " + H + '" role="group" aria-label="' + esc(t("rc.aria", { metric: metricName(metric) })) + '">';
    for (let i = 0; i < 5; i++) {
      const v = low + (high - low) * i / 4;
      out += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + y(v).toFixed(1) + '" y2="' + y(v).toFixed(1) + '" style="stroke:var(--line)"/><text x="' + (L - 8) + '" y="' + (y(v) + 4).toFixed(1) + '" text-anchor="end" font-size="12" style="fill:var(--ink-3)">' + esc(fmt(v, metric.unit === "deg" ? 0 : 2)) + "</text>";
    }
    if (hasBand) {
      const y1 = y(Math.min(high, stat.median + stat.threshold)), y2 = y(Math.max(low, stat.median - stat.threshold));
      out += '<rect x="' + L + '" y="' + y1.toFixed(1) + '" width="' + (W - L - R) + '" height="' + (y2 - y1).toFixed(1) + '" rx="8" style="fill:var(--sem-ok);opacity:.14"/>' +
        '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + y(stat.median).toFixed(1) + '" y2="' + y(stat.median).toFixed(1) + '" style="stroke:var(--sem-ok)" stroke-dasharray="6 5" stroke-width="1.6"/>' +
        '<text x="' + (L + 8) + '" y="' + (y2 - 7).toFixed(1) + '" font-size="12" font-weight="700" style="fill:var(--sem-ok)">' + esc(t("rc.band")) + "</text>";
    }
    const worse = metric.direction === "higher_worse" ? t("rc.worseUp") : metric.direction === "lower_worse" ? t("rc.worseDown") : "";
    if (worse) out += '<text x="' + L + '" y="16" font-size="12" font-weight="700" style="fill:var(--ink-3)">' + esc(worse) + "</text>";
    let path = "";
    pts.forEach((a, i) => { path += (i ? " L" : "M") + x(i).toFixed(1) + " " + y(a.metrics[metric.key]).toFixed(1); });
    out += '<path d="' + path + '" fill="none" style="stroke:var(--ink-3)" stroke-width="1.5" opacity=".55"/>';
    const every = Math.ceil(n / 14);
    pts.forEach((a, i) => {
      const kind = attemptKind(a), v = a.metrics[metric.key], sel = a.attempt_id === selectedId;
      const col = kind === "warm" ? "var(--surface)" : "var(--sem-" + kind + ")";
      out += '<g class="rc-pt" data-attempt="' + a.attempt_id + '" tabindex="0" role="button" aria-pressed="' + sel + '" aria-label="' + esc(t("rc.point", { rep: repLabel(a.number, a.attempt_id), v: valText(v, metric.unit), kind: t("kind." + kind) })) + '">' +
        "<title>" + esc(repLabel(a.number, a.attempt_id) + " · " + valText(v, metric.unit) + " · " + t("kind." + kind)) + "</title>" +
        (sel ? '<circle cx="' + x(i).toFixed(1) + '" cy="' + y(v).toFixed(1) + '" r="12" style="fill:none;stroke:var(--ink)" stroke-width="2"/>' : "") +
        '<circle cx="' + x(i).toFixed(1) + '" cy="' + y(v).toFixed(1) + '" r="7.5" style="fill:' + col + ';stroke:' + (kind === "warm" ? "var(--ink-3)" : "var(--surface)") + '" stroke-width="2"/></g>';
      if (i % every === 0 || i === n - 1) out += '<text x="' + x(i).toFixed(1) + '" y="' + (H - B + 22) + '" text-anchor="middle" font-size="12" style="fill:var(--ink-3)">' + esc(String(a.number)) + "</text>";
    });
    out += '<text x="' + ((L + W - R) / 2) + '" y="' + (H - 4) + '" text-anchor="middle" font-size="12" style="fill:var(--ink-3)">' + esc(t("rc.xAxis")) + "</text>";
    return out + "</svg>" + (hasBand ? "" : '<p class="help">' + esc(t("rc.noBand")) + "</p>");
  }
  function repChartMetrics(D) {
    return (D.metrics || []).filter(m => m.primary && (D.attempts || []).some(a => a.number != null && a.metrics && Number.isFinite(a.metrics[m.key])));
  }

  // ------------------------------------------------------------- verdict
  function verdict(s) {
    const R = s.result, bl = (R.baseline_reps || []);
    const blText = bl.length ? (bl.length > 1 && bl[bl.length - 1] - bl[0] === bl.length - 1 ? bl[0] + "–" + bl[bl.length - 1] : bl.join(", ")) : "—";
    let cls, tag, title, text, changes = [];
    if (R.status === "no_reps") { cls = "v-info"; tag = t("verdict.none.tag"); title = t("verdict.none.title"); text = t("verdict.none.text"); }
    else if (R.baseline_quality && R.baseline_quality.status === "unstable") { cls = "v-warn"; tag = t("verdict.unstable.tag"); title = t("verdict.unstable.title"); text = t("verdict.unstable.text"); }
    else if (R.status === "no_baseline") { cls = "v-info"; tag = t("verdict.few.tag"); title = t("verdict.few.title"); text = t("verdict.few.text", { n: (s.baseline_n || 3) + 1 }); }
    else if (R.change_attempt) {
      cls = "v-bad"; tag = t("verdict.change.tag");
      title = t("verdict.change.title");
      text = t("verdict.change.text", { start: refFor(R, R.change_attempt), confirm: refFor(R, R.confirmation_attempt), base: blText });
      changes = (R.change_details || []).map(d => phrase(d));
    }
    else if (R.possible_change_attempt) { cls = "v-warn"; tag = t("verdict.possible.tag"); title = t("verdict.possible.title", { ref: refFor(R, R.possible_change_attempt) }); text = t("verdict.possible.text"); }
    else if (R.status === "uncertain") { cls = "v-warn"; tag = t("verdict.unknown.tag"); title = t("verdict.unknown.title"); text = t("verdict.unknown.text"); }
    else { cls = "v-ok"; tag = t("verdict.ok.tag"); title = t("verdict.ok.title"); text = t("verdict.ok.text", { base: blText }); }
    if (R.status === "ok" && (R.left_out || (R.uncertain_reps || []).length)) text += " " + t("verdict.limited");
    return { cls, tag, title, text, changes, baseline: blText };
  }
  function verdictHtml(s, level) {
    const v = verdict(s), R = s.result, h = "h" + (level || 3);
    let facts = "";
    if (R.change_attempt) facts = '<dl class="row" style="gap:6px 22px;margin:10px 0 0"><div><dt class="muted small">' + esc(t("verdict.started")) + '</dt><dd style="margin:0;font-weight:800;font-size:18px">' + esc(refFor(R, R.change_attempt)) + '</dd></div><div><dt class="muted small">' + esc(t("verdict.confirmed")) + '</dt><dd style="margin:0;font-weight:800;font-size:18px">' + esc(refFor(R, R.confirmation_attempt)) + "</dd></div></dl>";
    return '<div class="verdict ' + v.cls + '"><span class="tag">' + esc(v.tag) + "</span><" + h + ' class="vt">' + esc(v.title) + "</" + h + "><p>" + esc(v.text) + "</p>" + facts +
      (v.changes.length ? '<ul class="chips">' + v.changes.map(c => "<li>" + esc(c) + "</li>").join("") + "</ul>" : "") + "</div>";
  }
  function rulesHtml(s) {
    const R = s.result; if (!R.counted) return "";
    const keys = RULES_BY_EX[s.exercise] || RULES_BY_EX.squat, sum = R.rule_summary || {}, unk = R.rule_unknown || {};
    const items = keys.map(k => {
      if (sum[k] && sum[k].length) return '<li class="fail"><span class="sym" aria-hidden="true">!</span><span><b>' + esc(ruleText(k)) + "</b> — " + esc(t("rules.reps", { reps: sum[k].join(", "), n: sum[k].length })) + "</span></li>";
      if (unk[k] && unk[k].length) return '<li class="unk"><span class="sym" aria-hidden="true">?</span><span>' + esc(ruleText(k)) + " — " + esc(t("rules.unmeasured", { reps: unk[k].join(", "), n: unk[k].length })) + "</span></li>";
      return '<li class="pass"><span class="sym" aria-hidden="true">✓</span><span>' + esc(t("rules.passed", { rule: ruleText(k) })) + "</span></li>";
    }).join("");
    return '<ul class="rules">' + items + "</ul>" + ((R.baseline_rule_keys || []).length ? '<p class="note warn" style="margin-top:10px">' + esc(t("rules.baselineNote")) + "</p>" : "");
  }

  // ------------------------------------------------------------- pose drawing (observed landmarks only)
  // Put a joint label beside its point where it crosses the fewest drawn segments (then: stays inside the frame).
  function placeLabel(x, y, txt, size, segs, cls) {
    const w = txt.length * size * 0.58, h = size;
    const cands = [[x + 10, y + h / 3, "start"], [x - 10, y + h / 3, "end"], [x, y + h + 9, "middle"], [x, y - 10, "middle"]];
    let best = null;
    cands.forEach(([tx, ty, anchor], i) => {
      const x0 = anchor === "start" ? tx : anchor === "end" ? tx - w : tx - w / 2, y0 = ty - h, pad = 5;
      let hits = 0;
      segs.forEach(([ax, ay, bx, by]) => { for (let j = 0; j <= 40; j++) { const sx = ax + (bx - ax) * j / 40, sy = ay + (by - ay) * j / 40; if (sx > x0 - pad && sx < x0 + w + pad && sy > y0 - pad && sy < ty + pad) { hits++; } } });
      const out = (x0 < 0 ? 1 : 0) + (x0 + w > 220 ? 1 : 0) + (y0 < 0 ? 1 : 0) + (ty > 200 ? 1 : 0);
      const score = hits * 10 + out * 30 + i;
      if (!best || score < best.score) best = { score, tx, ty, anchor };
    });
    return '<text class="' + cls + '" x="' + best.tx.toFixed(1) + '" y="' + best.ty.toFixed(1) + '" text-anchor="' + best.anchor + '" style="font-size:' + size + 'px">' + esc(txt) + "</text>";
  }
  // Drawing aids only: a thicker torso, a floor line under the squat's ankle and a dumbbell disc at the curl's
  // wrist. Every point drawn is an observed landmark; joint names label them, the measured joint carries its angle.
  function poseFrames(base, row, exercise) {
    if (!base || !row || !base.peak_pose || !row.peak_pose || !base.peak_pose.points || !row.peak_pose.points) return null;
    const squat = exercise === "squat", push = exercise === "pushup", anchor = squat || push ? "ankle" : "hip", measured = squat ? "knee" : "elbow";
    const tr = a => { const p = a.peak_pose.points; if (!p[anchor]) return null; return Object.fromEntries(Object.entries(p).map(([k, v]) => [k, [v[0] - p[anchor][0], v[1] - p[anchor][1]]])); };
    const pts = [tr(base), tr(row)]; if (!pts[0] || !pts[1]) return null;
    const all = pts.flatMap(p => Object.values(p));
    const xmin = Math.min(...all.map(p => p[0]), 0), xmax = Math.max(...all.map(p => p[0]), 0), ymin = Math.min(...all.map(p => p[1]), 0), ymax = Math.max(...all.map(p => p[1]), 0);
    const cx = (xmin + xmax) / 2, cy = (ymin + ymax) / 2;
    // leave room at the sides for the joint labels
    const scale = Math.min(130 / Math.max(1e-6, xmax - xmin), 150 / Math.max(1e-6, ymax - ymin));
    const X = x => 110 + (x - cx) * scale, Y = y => 96 + (y - cy) * scale;
    const edges = squat ? [["shoulder", "hip"], ["hip", "knee"], ["knee", "ankle"]] : push ? [["ankle", "hip"], ["hip", "shoulder"], ["shoulder", "elbow"], ["elbow", "wrist"]] : [["hip", "shoulder"], ["shoulder", "elbow"], ["elbow", "wrist"]];
    const torso = ([k, l]) => (k === "shoulder" && l === "hip") || (k === "hip" && l === "shoulder");
    const n = v => v.toFixed(1);
    const ground = squat || push ? '<line class="floor" x1="12" x2="208" y1="' + n(Y(0) + 9) + '" y2="' + n(Y(0) + 9) + '" aria-hidden="true"/>' : "";
    const draw = (p, color, dash, angle) => {
      const lines = edges.map(e => { const [k, l] = e; return p[k] && p[l] ? '<line x1="' + n(X(p[k][0])) + '" y1="' + n(Y(p[k][1])) + '" x2="' + n(X(p[l][0])) + '" y2="' + n(Y(p[l][1])) + '" style="stroke:' + color + '" stroke-width="' + (torso(e) ? (dash ? 8 : 11) : 6) + '" stroke-linecap="round"' + (dash ? ' stroke-dasharray="2 9"' : "") + "/>" : ""; }).join("");
      const dumbbell = exercise === "curl" && p.wrist ? '<g aria-hidden="true" transform="translate(' + n(X(p.wrist[0])) + " " + n(Y(p.wrist[1])) + ')"><circle r="12" style="fill:' + (dash ? "none" : color) + ";fill-opacity:.22;stroke:" + color + '" stroke-width="2.5"' + (dash ? ' stroke-dasharray="2 5"' : "") + '/><circle r="7.5" style="fill:none;stroke:' + color + ';opacity:.55" stroke-width="1.5"/></g>' : "";
      const joints = Object.values(p).map(v => '<circle cx="' + n(X(v[0])) + '" cy="' + n(Y(v[1])) + '" r="5.5" style="fill:var(--surface);stroke:' + color + '" stroke-width="3"/>').join("");
      const segs = edges.filter(([k, l]) => p[k] && p[l]).map(([k, l]) => [X(p[k][0]), Y(p[k][1]), X(p[l][0]), Y(p[l][1])]);
      const labels = dash ? "" : Object.entries(p).map(([k, v]) => {
        const main = k === measured, size = main ? 10 : 8.5;
        const txt = t("joint." + k) + (main && angle != null && Number.isFinite(angle) ? " " + fmt(angle, 0) + "°" : "");
        return placeLabel(X(v[0]), Y(v[1]), txt, size, segs, "jl" + (main ? " main" : ""));
      }).join("");
      return dumbbell + lines + joints + labels;
    };
    return { pts, draw, ground, anchor };
  }
  function poseCompare(base, row, exercise, mode) {
    const f = poseFrames(base, row, exercise);
    if (!f) return '<p class="note">' + esc(t("compare.noPose")) + "</p>";
    const baseCol = "var(--sem-base)", rowCol = attemptKind(row) === "bad" ? "var(--sem-bad)" : attemptKind(row) === "warn" ? "var(--sem-warn)" : "var(--acc)";
    const ang = a => '<strong>' + esc(a.peak_pose.angle == null ? "—" : fmt(a.peak_pose.angle, 0) + "°") + "</strong>";
    const note = '<p class="help">' + esc(t("compare.poseNote", { anchor: t(f.anchor === "ankle" ? "joint.ankle" : "joint.hip") }) + " " + t(exercise === "squat" ? "compare.aidSquat" : exercise === "pushup" ? "compare.aidPushup" : "compare.aidCurl")) + "</p>";
    if (mode === "overlay") {
      return '<div class="pose"><svg viewBox="0 0 220 200" role="img" aria-label="' + esc(t("compare.overlayAria", { a: repLabel(base.number, base.attempt_id), b: repLabel(row.number, row.attempt_id) })) + '">' + f.ground + f.draw(f.pts[0], baseCol, true) + f.draw(f.pts[1], rowCol, false, row.peak_pose.angle) +
        '</svg><div class="row" style="justify-content:center;gap:18px"><span><b style="color:' + baseCol + '">┄ ' + esc(t("compare.startingForm")) + "</b> " + ang(base) + '</span><span><b style="color:' + rowCol + '">━ ' + esc(repLabel(row.number, row.attempt_id)) + "</b> " + ang(row) + "</span></div></div>" + note;
    }
    const one = (p, a, color, heading) => '<div class="pose"><b>' + esc(heading) + '</b><small class="muted">' + esc(repLabel(a.number, a.attempt_id)) + '</small><svg viewBox="0 0 220 200" role="img" aria-label="' + esc(heading) + '">' + f.ground + f.draw(p, color, false, a.peak_pose.angle) + "</svg>" + ang(a) + "</div>";
    return '<div class="pose-pair">' + one(f.pts[0], base, baseCol, t("compare.startingForm")) + one(f.pts[1], row, rowCol, t("compare.selected")) + "</div>" + note;
  }
  function changedList(D, row) {
    const devs = (row.deviations || []).slice().sort((a, b) => Math.abs(b.delta) - Math.abs(a.delta));
    if (row.role === "baseline") return '<p class="help">' + esc(t("compare.isBaseline")) + "</p>";
    if (row.role === "uncertain") return '<p class="help">' + esc(t("compare.uncertain")) + "</p>";
    if (!devs.length) return '<p class="help">' + esc(t("compare.noDeviation")) + "</p>";
    return '<ul class="chips">' + devs.map(d => "<li>" + esc(phrase(d)) + "</li>").join("") + "</ul>";
  }

  // ------------------------------------------------------------- replay
  function replayInfo(s, row, localURL) {
    const R = s.result || {};
    const local = s.kind === "upload" && localURL;
    const saved = s.kind === "live" && R.replay && R.replay.available;
    if (!local && !saved) return { ok: false, reason: R.replay && R.replay.requested ? "failed" : "none" };
    const interval = local ? [row.t_start, row.t_end] : row.replay_interval;
    if (!interval || !interval.every(Number.isFinite) || interval[1] <= interval[0]) return { ok: false, reason: "outside" };
    return { ok: true, local, interval, src: local ? localURL : (s.archived ? "/archive/" : "/results/") + encodeURIComponent((!s.archived && s.result && s.result.job_ref) || s.id) + "/replay.webm", truncated: saved && R.replay.truncated };
  }
  function bindReplay(video, button, msg, info) {
    let stopAt = null;
    video.src = info.src;
    video.onerror = () => { msg.textContent = t("replay.codec"); };
    video.ontimeupdate = () => { if (stopAt !== null && video.currentTime >= stopAt) { video.pause(); stopAt = null; } };
    button.onclick = async () => {
      try {
        if (video.readyState < 1) await new Promise((res, rej) => { video.addEventListener("loadedmetadata", res, { once: true }); setTimeout(() => rej(new Error("timeout")), 4000); });
        video.currentTime = info.interval[0]; stopAt = info.interval[1]; await video.play();
        msg.textContent = "";
      } catch (e) { msg.textContent = t("replay.notReady"); }
    };
  }

  // ------------------------------------------------------------- charts
  function chartSVG(series, xlabels, yLabel, refs, selected) {
    refs = refs || [];
    const values = series.flatMap(s => s.values).concat(refs.map(r => r.value)).filter(Number.isFinite);
    if (!values.length) return '<p class="help">' + esc(t("an.noMeasurements")) + "</p>";
    let low = Math.min(...values), high = Math.max(...values); const pad = Math.max((high - low) * .15, high === low ? .5 : .01); low -= pad; high += pad;
    const W = 640, H = 224, L = 62, R = 20, T = 17, B = 44; const n = Math.max(2, ...series.map(s => s.values.length));
    const x = i => L + (W - L - R) * i / (n - 1), y = v => T + (H - T - B) * (high - v) / (high - low);
    let out = '<svg class="chart" viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="' + esc(yLabel) + '">';
    for (let i = 0; i < 5; i++) { const v = low + (high - low) * i / 4; out += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + y(v) + '" y2="' + y(v) + '" style="stroke:var(--line)"/><text x="' + (L - 7) + '" y="' + (y(v) + 4) + '" text-anchor="end" font-size="11" style="fill:var(--ink-3)">' + esc(fmt(v, 1)) + "</text>"; }
    for (const ref of refs) if (Number.isFinite(ref.value)) out += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + y(ref.value) + '" y2="' + y(ref.value) + '" style="stroke:' + ref.color + '" stroke-dasharray="5 4" stroke-width="1.6"/>';
    if (selected != null) out += '<line x1="' + x(selected) + '" x2="' + x(selected) + '" y1="' + T + '" y2="' + (H - B) + '" style="stroke:var(--ink-3)" stroke-dasharray="3 3"/>';
    for (const s of series) {
      let path = "", active = false;
      s.values.forEach((v, i) => { if (!Number.isFinite(v)) { active = false; return; } path += (active ? " L" : " M") + x(i).toFixed(2) + " " + y(v).toFixed(2); active = true; });
      out += '<path d="' + path + '" fill="none" style="stroke:' + s.color + '" stroke-width="2.6" stroke-linejoin="round"/>';
      if (s.dots) s.values.forEach((v, i) => { if (Number.isFinite(v)) out += '<circle cx="' + x(i) + '" cy="' + y(v) + '" r="' + (selected === i ? 5.5 : 3.5) + '" style="fill:' + (s.colors ? s.colors[i] : s.color) + '"/>'; });
    }
    xlabels.forEach(([i, label]) => { out += '<text x="' + x(i) + '" y="' + (H - B + 18) + '" text-anchor="middle" font-size="11" style="fill:var(--ink-3)">' + esc(label) + "</text>"; });
    return out + '<text x="' + L + '" y="' + (H - 4) + '" font-size="11" style="fill:var(--ink-3)">' + esc(yLabel) + "</text></svg>";
  }

  // ------------------------------------------------------------- detailed-analysis panels
  const panel = (title, body) => '<section class="card flat stack tight"><h3>' + esc(title) + "</h3>" + body + "</section>";
  const tiles = list => '<div class="grid g3">' + list.map(([v, k]) => '<div class="tile"><b>' + esc(v) + "</b><span>" + esc(k) + "</span></div>").join("") + "</div>";
  function countTiles(C) {
    return tiles([[C.assessed ? C.consistent + "/" + C.assessed : "—", t("an.consistentMovements")], [C.deviating ?? "—", t("an.deviatingMovements")], [C.uncertain ?? "—", t("an.uncertainMovements")], [C.not_counted ?? "—", t("an.notCounted")]]);
  }
  function dashboardPanel(D) {
    const A = D && D.insights && D.insights.dashboard, C = D && D.insights && D.insights.consistency; if (!A || !C) return "";
    const tips = ["depth_knee_min", "peak_flexion", "duration_s", "pattern_rmse_deg", "trunk_lean_max", "trunk_swing"];
    const entries = Object.entries(A.deviation_counts || {}).slice(0, 4);
    const hints = entries.length ? '<ul class="stack tight" style="padding-left:18px;margin:0">' + entries.map(([k, n]) => "<li><b>" + esc(metricName({ key: k })) + " · " + esc(t("an.movementsN", { n })) + "</b><br><span class=\"muted\">" + esc(tips.includes(k) ? t("an.tip." + k) : t("an.tip.default")) + "</span></li>").join("") + "</ul>"
      : '<p class="help">' + esc(A.assessed_complete ? t("an.noFlagged") : t("an.noData")) + "</p>";
    return panel(t("an.overview"), tiles([[A.attempts, t("an.movements")], [C.assessed ? C.consistent + "/" + C.assessed : "—", t("an.consistentMovements")], [C.deviating ?? "—", t("an.deviatingMovements")], [C.uncertain ?? A.uncertain, t("an.uncertainMovements")], [C.not_counted ?? A.incomplete, t("an.notCounted")], [A.confirmation_gap ?? "—", t("an.confirmGap")]]) +
      '<p class="help">' + esc(t("an.overviewNote", { c: C.consistent, a: C.assessed, x: C.excluded })) + '</p><p class="help">' + esc(t("an.rulesNote", { pass: A.rules.pass, fail: A.rules.fail, unk: A.rules.unknown })) + "</p><h4>" + esc(t("an.review")) + "</h4>" + hints + '<p class="help">' + esc(t("an.educational")) + "</p>");
  }
  function qualityPanel(R) {
    const P = R.performance || {};
    const list = [[FC.pct(R.valid_frame_ratio), t("an.q.visible")], [fmt(P.average_processed_fps, 1), t("an.q.fps")], [P.median_frame_ms == null ? "—" : fmt(P.median_frame_ms, 0) + " ms", t("an.q.frameMs")], [P.processing_time_s == null ? "—" : fmt(P.processing_time_s, 1) + " " + t("unit.s"), t("an.q.total")], [P.max_analysis_gap_s == null ? "—" : fmt(P.max_analysis_gap_s, 2) + " " + t("unit.s"), t("an.q.gap")], [R.model ? t("model." + R.model) : "—", t("an.q.model")]];
    const warn = P.gaps_over_tracking_limit > 0 ? '<p class="note warn">' + esc(t("an.q.gapWarn", { n: P.gaps_over_tracking_limit, s: fmt(P.tracking_gap_limit_s, 1) })) + "</p>" : "";
    return panel(t("an.q.title"), tiles(list) + warn);
  }
  function baselineDiagnostics(D) {
    const Q = D.insights && D.insights.baseline_quality, P = D.insights && D.insights.pattern_model; if (!Q) return "";
    const rows = (Q.metrics || []).map(m => "<tr><td>" + esc(metricName({ key: m.metric, label: m.label })) + "</td><td>" + esc(valText(m.range, m.unit)) + "</td><td>" + esc(valText(m.limit, m.unit)) + "</td><td>" + esc(m.stable ? t("an.bq.within") : m.gates === false ? t("an.bq.infoOnly") : t("an.bq.variable")) + "</td></tr>").join("");
    return panel(t("an.bq.title"), "<b>" + esc(t("an.bq." + (Q.status || "building"))) + '</b><p class="help">' + esc(t("an.bq.candidates", { reps: (Q.candidate_reps || []).join(", ") })) + '</p><div class="table"><table><thead><tr><th>' + esc(t("an.metric")) + "</th><th>" + esc(t("an.range")) + "</th><th>" + esc(t("an.limit")) + "</th><th>" + esc(t("an.status")) + "</th></tr></thead><tbody>" + rows + '</tbody></table></div><p class="help">' + esc(t("an.bq.note")) + "</p><b>" + esc(t(P ? "an.pattern.on" : "an.pattern.off")) + "</b>" + (P ? '<p class="help">' + esc(t("an.pattern.threshold", { v: valText(P.median + P.tolerance, "deg") })) + "</p>" : ""));
  }
  // Phase timing (tempo) of one movement next to the starting form's median (also on the Results view since 1.2).
  function tempoHtml(D, row, compact) {
    const phase = row && row.phases, ref = D && D.insights ? D.insights.baseline_phases : null;
    const keys = ["toward_peak_s", "near_peak_s", "return_s"];
    const labels = D.exercise !== "curl" ? [t("an.ph.descent"), t("an.ph.bottom"), t("an.ph.ascent")] : [t("an.ph.flexion"), t("an.ph.peak"), t("an.ph.extension")];
    const colors = ["var(--sem-base)", "var(--sem-warn)", "var(--acc)"];
    const total = phase ? keys.reduce((sum, k) => sum + phase[k], 0) : 0;
    const bar = phase && total > 0 ? '<div style="display:flex;height:16px;border-radius:6px;overflow:hidden;background:var(--surface-2)" aria-hidden="true">' + keys.map((k, i) => '<span style="width:' + (100 * phase[k] / total) + "%;background:" + colors[i] + '"></span>').join("") + "</div>" : "";
    if (compact) {
      const rows = phase ? '<div class="table"><table><tbody>' + keys.map((k, i) => "<tr><th scope=\"row\">" + esc(labels[i]) + "</th><td style=\"white-space:nowrap\"><b>" + esc(valText(phase[k], "s")) + '</b></td><td class="muted small">' + esc(t("an.ph.ref", { v: valText(ref ? ref[k] : null, "s") })) + "</td></tr>").join("") + "</tbody></table></div>" : '<p class="help">' + esc(t("an.ph.unavailable")) + "</p>";
      return bar + rows;
    }
    const cards = phase ? '<div class="grid g3">' + keys.map((k, i) => '<div class="tile"><span>' + esc(labels[i]) + "</span><b>" + esc(valText(phase[k], "s")) + '</b><span class="muted small">' + esc(t("an.ph.ref", { v: valText(ref ? ref[k] : null, "s") })) + "</span></div>").join("") + "</div>" : '<p class="help">' + esc(t("an.ph.unavailable")) + "</p>";
    return bar + cards + '<p class="help">' + esc(t("an.ph.note")) + "</p>";
  }
  function insightPanel(D, row) {
    if (!D.insights) return "";
    const C = D.insights.consistency, pattern = row.pattern_difference;
    return panel(t("an.afterBaseline"), countTiles(C) + '<p class="help">' + esc(t("an.countNote")) + "</p>") +
      panel(t("an.ph.title"), tempoHtml(D, row)) +
      panel(t("an.pattern.title"), "<b>" + esc(valText(pattern ? pattern.rmse_deg : null, "deg")) + ' RMSE</b><p class="help">' + esc(t("an.pattern.coverage", { p: FC.pct(pattern ? pattern.coverage : 0) })) + "</p>" +
        (pattern && pattern.dtw_deg != null ? '<p class="help">' + esc(t("an.pattern.dtw", { v: valText(pattern.dtw_deg, "deg") })) + "</p>" : "")) +
      threeDPanel(D, row);
  }
  // 2-D vs 3-D deepest primary angle (1.2, descriptive; MediaPipe world landmarks).
  function threeDPanel(D, row) {
    const key = PRIMARY[D.exercise] || "depth_knee_min";
    const pairs = (D.attempts || []).filter(a => a.number != null && a.primary_3d != null && a.metrics && a.metrics[key] != null).map(a => a.metrics[key] - a.primary_3d);
    if (!(D.attempts || []).some(a => a.primary_3d != null)) return panel(t("an.3d.title"), '<p class="help">' + esc(t("an.3d.none")) + "</p>");
    const mean = pairs.length ? pairs.reduce((x, y) => x + y, 0) / pairs.length : null;
    const mabs = pairs.length ? pairs.reduce((x, y) => x + Math.abs(y), 0) / pairs.length : null;
    return panel(t("an.3d.title"), "<b>" + esc(t("an.3d.row", { a: valText(row.metrics ? row.metrics[key] : null, "deg"), b: valText(row.primary_3d, "deg") })) + "</b>" +
      (pairs.length ? "<p>" + esc(t("an.3d.mean", { n: pairs.length, d: valText(mean, "deg"), m: valText(mabs, "deg") })) + "</p>" : "") +
      '<p class="help">' + esc(t("an.3d.note")) + "</p>");
  }
  // Starting form vs the same profile's previous set (1.3). P = /api/personal/<session> answer.
  function personalHtml(P, exercise) {
    if (!P) return "";
    if (!P.available) {
      const key = P.reason === "first" ? "pers.first" : P.reason === "demo" ? "pers.demo" : "pers.noBase";
      return '<p class="help">' + esc(t(key, { ex: exName(exercise) })) + "</p>";
    }
    const when = P.previous.created ? new Date(P.previous.created).toLocaleString(FC.lang().locale, { dateStyle: "medium", timeStyle: "short" }) : "—";
    const rows = (P.metrics || []).map(m => {
      const dir = m.delta === 0 ? "" : " · " + phrase({ metric: m.metric, delta: m.delta, unit: m.unit });
      return '<li style="padding:8px 10px;border-radius:12px;background:var(--surface-2)"><b>' + esc(metricName(m.metric)) + '</b><br><span style="white-space:nowrap">' +
        esc(valText(m.previous, m.unit) + " → " + valText(m.current, m.unit)) + "</span>" + esc(dir) + '<br><span class="small" style="font-weight:700;color:var(--sem-' + (m.notable ? "warn" : "ok") + ')">' +
        (m.notable ? "~ " : "✓ ") + esc(t(m.notable ? "pers.notable" : "pers.within")) + "</span></li>";
    }).join("");
    return '<p class="small">' + esc(t("pers.prev", { when })) + '</p><ul class="stack tight" style="list-style:none;margin:0;padding:0">' + rows + '</ul><p class="help">' + esc(t("pers.note")) + "</p>";
  }
  // Reference set (1.4). Rf = /api/reference/<session> answer. Buttons carry data-ref-action="make|remove".
  function referenceHtml(Rf, exercise) {
    if (!Rf) return "";
    const btn = (act, key, cls) => '<button type="button" class="btn ' + cls + '" data-ref-action="' + act + '">' + esc(t(key)) + "</button>";
    if (Rf.reason === "demo") return '<p class="help">' + esc(t("ref.demo")) + "</p>";
    if (Rf.is_reference) return "<p><b>" + esc(t("ref.this", { ex: exName(exercise) })) + "</b></p>" + btn("remove", "ref.remove", "secondary");
    const make = Rf.can_be_reference ? btn("make", "ref.make", "secondary") : '<p class="help">' + esc(t("ref.noBaseline")) + "</p>";
    if (!Rf.available) return '<p class="help">' + esc(t("ref.none")) + "</p>" + make;
    const when = Rf.reference.created ? new Date(Rf.reference.created).toLocaleString(FC.lang().locale, { dateStyle: "medium", timeStyle: "short" }) : "—";
    const R = Rf.reps || {};
    const metrics = (R.per_metric || []).filter(m => m.measured).map(m => "<li>" + esc(t("ref.metric", { metric: metricName(m.metric), k: m.outside, n: m.measured })) + "</li>").join("");
    const start = (Rf.starting_form || []).length ? "<h4 style=\"margin:8px 0 4px\">" + esc(t("ref.start")) + "</h4>" + personalHtml({ available: true, previous: Rf.reference, metrics: Rf.starting_form }, exercise).replace(/<p class="small">[^<]*<\/p>/, "").replace(/<p class="help">[^<]*<\/p>$/, "") : "";
    return '<p class="small">' + esc(t("ref.from", { when })) + "</p><p><b>" + esc(t("ref.reps", { k: R.outside_any || 0, n: R.counted || 0 })) + "</b></p>" +
      (metrics ? '<ul class="small" style="margin:0;padding-left:18px">' + metrics + "</ul>" : "") + start + '<p class="help">' + esc(t("ref.note")) + "</p>" + make;
  }
  function timelinePanel(D, row) {
    const end = Math.max(0, ...D.attempts.map(a => a.t_end)); if (!end) return "";
    const semKind = a => attemptKind(a) === "warm" ? "skip" : attemptKind(a);   // warm-up has no own colour token
    const col = a => "var(--sem-" + semKind(a) + ")";
    return panel(t("an.timeline"), '<p class="help">' + esc(t("an.timelineHelp")) + '</p><div style="overflow-x:auto"><div style="position:relative;height:48px;min-width:320px;border-radius:10px;background:var(--surface-2);border:1px solid var(--line)">' +
      D.attempts.map(a => '<button type="button" data-time-attempt="' + a.attempt_id + '" aria-pressed="' + (a === row) + '" aria-label="' + esc(repLabel(a.number, a.attempt_id) + " · " + attemptStatus(a)) + '" title="' + esc(repLabel(a.number, a.attempt_id) + " · " + fmt(a.t_start, 1) + "–" + fmt(a.t_end, 1) + " " + t("unit.s")) + '" style="position:absolute;top:5px;height:36px;border:2px solid ' + (a === row ? "var(--ink)" : "var(--surface)") + ";border-radius:6px;min-width:4px;padding:0;cursor:pointer;font-size:11px;font-weight:800;color:var(--sem-" + semKind(a) + "-on);left:" + Math.max(0, a.t_start / end * 100) + "%;width:" + Math.max(0, (a.t_end - a.t_start) / end * 100) + "%;background:" + col(a) + '">' + ((a.t_end - a.t_start) / end * 320 >= 20 ? a.attempt_id : "") + "</button>").join("") +   // number only where it fits; aria-label always names it
      '</div><div class="row small muted" style="justify-content:space-between;min-width:320px"><span>0 ' + esc(t("unit.s")) + "</span><span>" + esc(valText(end, "s")) + "</span></div></div>");
  }

  // Full detailed analysis for one session (live result or archive).
  class Explorer {
    constructor(root, s, opts) { this.root = root; this.s = s; this.opts = opts || {}; const D = s.result.details; this.attempt = this.opts.attempt || D.change_attempt || D.possible_change_attempt || D.attempts[D.attempts.length - 1].attempt_id; this.metric = D.metrics[0].key; this.render(); }
    select(id) { this.attempt = id; this.render(); }
    render() {
      const s = this.s, D = s.result.details, root = this.root;
      if (!D || !D.attempts || !D.attempts.length) { root.innerHTML = '<p class="note">' + esc(t("an.noData")) + "</p>"; return; }
      const row = D.attempts.find(a => a.attempt_id === this.attempt) || D.attempts[0];
      const base = D.attempts.find(a => a.attempt_id === D.reference_attempt);
      const metric = D.metrics.find(m => m.key === this.metric) || D.metrics[0];
      const stat = D.baseline[metric.key], refs = stat ? [{ value: stat.median, color: "var(--sem-ok)" }] : [];
      if (stat && metric.primary) { if (metric.direction !== "lower_worse") refs.push({ value: stat.median + stat.threshold, color: "var(--sem-warn)" }); if (metric.direction !== "higher_worse") refs.push({ value: stat.median - stat.threshold, color: "var(--sem-warn)" }); }
      const xs = D.attempts.map((a, i) => [i, a.attempt_id]).filter(([i]) => i === 0 || i === D.attempts.length - 1 || i % Math.ceil(D.attempts.length / 12) === 0);
      const dotColor = a => "var(--sem-" + (a.confirmed_metrics.includes(metric.key) ? "bad" : a.deviations.some(d => d.metric === metric.key) ? "warn" : a.role === "uncertain" || a.role === "baseline" || a.role === "warmup" || !metric.primary ? "base" : "ok") + ")";
      const trend = chartSVG([{ values: D.attempts.map(a => a.metrics[metric.key]), color: "var(--acc)", dots: true, colors: D.attempts.map(dotColor) }], xs, t("an.trendAxis", { metric: metricName(metric) }), refs, D.attempts.indexOf(row));
      const curves = chartSVG([{ values: D.baseline_curve, color: "var(--sem-base)" }, { values: row.curve, color: "var(--acc)" }], [[0, "0%"], [25, "25%"], [50, "50%"], [75, "75%"], [100, "100%"]], t("an.curveAxis"));
      const jumps = [[D.change_attempt, "an.jump.first"], [D.confirmation_attempt, "an.jump.confirm"], [D.possible_change_attempt, "an.jump.possible"]].filter(x => x[0] != null);
      const table = '<div class="table"><table><thead><tr><th>' + esc(t("an.metric")) + "</th><th>" + esc(t("an.value")) + "</th><th>" + esc(t("an.baseline")) + "</th><th>Δ</th></tr></thead><tbody>" + D.metrics.map(m => { const v = row.metrics[m.key], b = D.baseline[m.key], d = v != null && b ? v - b.median : null; return "<tr><td>" + esc(metricName(m)) + '<br><small class="muted">' + esc(t(m.primary ? "an.decisionMetric" : "an.descriptiveMetric")) + "</small></td><td>" + esc(valText(v, m.unit)) + "</td><td>" + esc(valText(b && b.median, m.unit)) + "</td><td>" + esc(d == null ? "—" : (d > 0 ? "+" : "") + valText(d, m.unit)) + "</td></tr>"; }).join("") + "</tbody></table></div>";
      const rules = '<ul class="rules">' + Object.entries(row.rules).map(([k, v]) => { const r = (D.rule_specs || []).find(x => x.key === k), m = r && D.metrics.find(x => x.key === r.metric); const crit = r && m ? metricName(m) + " " + (r.op === "<=" ? "≤" : "≥") + " " + valText(r.threshold, m.unit) : ruleText(k); return '<li class="' + (v === "pass" ? "pass" : v === "fail" ? "fail" : "unk") + '"><span class="sym" aria-hidden="true">' + (v === "pass" ? "✓" : v === "fail" ? "!" : "?") + "</span><span><b>" + esc(t("an.rule." + v)) + "</b> · " + esc(crit) + "</span></li>"; }).join("") + "</ul>";
      root.innerHTML =
        (jumps.length ? '<div class="row">' + jumps.map(([id, k]) => '<button class="btn secondary" type="button" data-jump="' + id + '">' + esc(t(k, { m: id })) + "</button>").join("") + "</div>" : "") +
        timelinePanel(D, row) + baselineDiagnostics(D) +
        panel(t("an.explorer"), '<p class="help">' + esc(t("an.explorerHelp")) + '</p><ul class="beads mini" role="group" aria-label="' + esc(t("an.selectMovement")) + '">' + D.attempts.map(a => bead(attemptKind(a), repLabel(a.number, a.attempt_id), { button: true, id: a.attempt_id, pressed: a === row, caption: a.attempt_id })).join("") + "</ul>" +
          '<div class="row" style="justify-content:space-between"><b>' + esc(repLabel(row.number, row.attempt_id)) + '</b><span class="muted">' + esc(attemptStatus(row)) + '</span></div><p class="help">' + esc(t("an.missingFrames", { p: FC.pct(row.missing_ratio) })) + (row.reason && FC.has("nc." + row.status) ? " · " + esc(t("nc." + row.status)) : "") + "</p>" + table + rules) +
        panel(t("an.poseTitle"), poseCompare(base, row, D.exercise, "side")) +
        panel(t("an.trendTitle"), '<label class="sr" for="explMetric">' + esc(t("an.metric")) + '</label><select id="explMetric">' + D.metrics.map(m => '<option value="' + esc(m.key) + '"' + (m.key === metric.key ? " selected" : "") + ">" + esc(metricName(m)) + "</option>").join("") + "</select>" + trend + '<p class="help">' + esc(t("an.trendNote")) + "</p>") +
        panel(t("an.curveTitle"), '<div class="legend"><span style="color:var(--sem-base)">● ' + esc(t("an.baselineMedian")) + '</span><span style="color:var(--acc-ink)">● ' + esc(t("compare.selected")) + "</span></div>" + curves + '<p class="help">' + esc(t("an.curveNote")) + "</p>") +
        insightPanel(D, row) + dashboardPanel(D) + qualityPanel(s.result);
      root.querySelectorAll("[data-attempt],[data-time-attempt],[data-jump]").forEach(b => b.onclick = () => {
        const id = Number(b.dataset.attempt || b.dataset.timeAttempt || b.dataset.jump);
        this.select(id); if (this.opts.onSelect) this.opts.onSelect(id);
        const f = root.querySelector('[data-attempt="' + id + '"]'); if (f) f.focus();
      });
      const sel = root.querySelector("#explMetric");
      sel.onchange = e => { this.metric = e.target.value; this.render(); root.querySelector("#explMetric").focus(); };
    }
  }

  // ------------------------------------------------------------- archive -> same shape as a live job result
  function fromArchive(row, summary, details) {
    const a = summary.analysis || {}, m = summary.meta || {};
    const frames = m.frames, valid = m.frames_with_body;
    return {
      id: row.id, archived: true, kind: row.mode, exercise: row.exercise, baseline_n: m.baseline_size, created: m.created, group: m.group,
      result: {
        replay: m.replay || { available: false }, status: a.status, message: a.message, counted: a.counted_reps, left_out: a.left_out_movements,
        change_rep: a.first_change_rep, change_attempt: a.first_change_attempt, confirmation_attempt: a.confirmation_attempt,
        possible_change_attempt: a.possible_change_attempt, details, change_details: a.change_details, possible_change_rep: a.possible_change_rep,
        baseline_reps: a.baseline_reps, baseline_quality: a.baseline_quality, baseline_rule_keys: a.baseline_rule_keys, rule_summary: a.rule_summary,
        rule_unknown: a.rule_unknown, confirmation_rep: a.confirmation_rep, uncertain_reps: (a.reps || []).filter(r => r.role === "uncertain" && r.number != null).map(r => r.number),
        performance: m.performance, valid_frame_ratio: frames ? Math.round(valid / frames * 1000) / 1000 : null, model: m.model,
        files: { pdf: row.has_pdf ? "report.pdf" : null, reps: "reps.csv" },
      },
    };
  }

  window.FA = { SYMBOL, gauge, liveMeter, ghostSVG, repChart, repChartMetrics, PRIMARY, exName, exLabel, srcName, metricName, valText, phrase, ruleText, repLabel, refFor, eventText, eventKind, attemptKind, attemptStatus,
    bead, legend, beadsFromEvents, counts, tempoHtml, personalHtml, referenceHtml, verdict, verdictHtml, rulesHtml, poseCompare, changedList, replayInfo, bindReplay, chartSVG, Explorer, fromArchive, qualityPanel };
})();
