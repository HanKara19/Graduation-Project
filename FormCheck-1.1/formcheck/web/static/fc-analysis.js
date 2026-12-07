/* FormCheck result + detailed-analysis rendering, shared by Workout results and Research.
 * Every number shown here comes from the server (job status or archived summary/details).
 * Wording is localised from structured fields (event kind, metric key, rule key), never by
 * translating the server's English sentence.
 */
"use strict";
(function () {
  const t = (k, v) => FC.t(k, v), esc = FC.esc, fmt = FC.fmt;
  const SQUAT_RULES = ["squat_depth", "squat_lean", "squat_stand"], CURL_RULES = ["curl_top", "curl_extend", "curl_drift", "curl_swing"];
  const SYMBOL = { base: "B", ok: "✓", warn: "~", bad: "!", skip: "—", unclear: "?" };

  // ------------------------------------------------------------- wording
  function exName(ex) { return t(ex === "curl" ? "ex.curl" : "ex.squat"); }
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
  function ruleText(k) { return FC.has("rule." + k) ? t("rule." + k) : k; }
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
          why += t("nc.reached", { angle: t(exercise === "curl" ? "angle.elbow" : "angle.knee"), a: e.info.reached, b: e.info.needed });
        s = t("ev.notCounted", { m: e.attempt, why }); break;
      }
      default: s = e.text || "";
    }
    const rules = (e.rules || []).map(r => t("ev.check", { rule: ruleText(Array.isArray(r) ? r[0] : r.key) }));
    return rules.length ? s + " " + rules.join(" ") : s;
  }
  function eventKind(e) {
    return { building: "base", baseline_ready: "base", baseline_unstable: "warn", consistent: "ok", deviation: "warn", change: "bad",
      unclear: "unclear", not_counted: "skip", partial_change: "bad", partial_deviation: "warn" }[e.kind] || "unclear";
  }
  function attemptKind(a) {
    if (a.confirmed) return "bad";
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
    return '<div class="legend" aria-hidden="false">' + (kinds || ["base", "ok", "warn", "bad", "skip", "unclear"])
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
  function verdictHtml(s) {
    const v = verdict(s), R = s.result;
    let facts = "";
    if (R.change_attempt) facts = '<dl class="row" style="gap:6px 22px;margin:10px 0 0"><div><dt class="muted small">' + esc(t("verdict.started")) + '</dt><dd style="margin:0;font-weight:800;font-size:18px">' + esc(refFor(R, R.change_attempt)) + '</dd></div><div><dt class="muted small">' + esc(t("verdict.confirmed")) + '</dt><dd style="margin:0;font-weight:800;font-size:18px">' + esc(refFor(R, R.confirmation_attempt)) + "</dd></div></dl>";
    return '<div class="verdict ' + v.cls + '"><span class="tag">' + esc(v.tag) + "</span><h3>" + esc(v.title) + "</h3><p>" + esc(v.text) + "</p>" + facts +
      (v.changes.length ? '<ul class="chips">' + v.changes.map(c => "<li>" + esc(c) + "</li>").join("") + "</ul>" : "") + "</div>";
  }
  function rulesHtml(s) {
    const R = s.result; if (!R.counted) return "";
    const keys = s.exercise === "curl" ? CURL_RULES : SQUAT_RULES, sum = R.rule_summary || {}, unk = R.rule_unknown || {};
    const items = keys.map(k => {
      if (sum[k] && sum[k].length) return '<li class="fail"><span class="sym" aria-hidden="true">!</span><span><b>' + esc(ruleText(k)) + "</b> — " + esc(t("rules.reps", { reps: sum[k].join(", "), n: sum[k].length })) + "</span></li>";
      if (unk[k] && unk[k].length) return '<li class="unk"><span class="sym" aria-hidden="true">?</span><span>' + esc(ruleText(k)) + " — " + esc(t("rules.unmeasured", { reps: unk[k].join(", "), n: unk[k].length })) + "</span></li>";
      return '<li class="pass"><span class="sym" aria-hidden="true">✓</span><span>' + esc(t("rules.passed", { rule: ruleText(k) })) + "</span></li>";
    }).join("");
    return '<ul class="rules">' + items + "</ul>" + ((R.baseline_rule_keys || []).length ? '<p class="note warn" style="margin-top:10px">' + esc(t("rules.baselineNote")) + "</p>" : "");
  }

  // ------------------------------------------------------------- pose drawing (observed landmarks only)
  function poseFrames(base, row, exercise) {
    if (!base || !row || !base.peak_pose || !row.peak_pose || !base.peak_pose.points || !row.peak_pose.points) return null;
    const anchor = exercise === "squat" ? "ankle" : "hip";
    const tr = a => { const p = a.peak_pose.points; if (!p[anchor]) return null; return Object.fromEntries(Object.entries(p).map(([k, v]) => [k, [v[0] - p[anchor][0], v[1] - p[anchor][1]]])); };
    const pts = [tr(base), tr(row)]; if (!pts[0] || !pts[1]) return null;
    const all = pts.flatMap(p => Object.values(p));
    const xmin = Math.min(...all.map(p => p[0]), 0), xmax = Math.max(...all.map(p => p[0]), 0), ymin = Math.min(...all.map(p => p[1]), 0), ymax = Math.max(...all.map(p => p[1]), 0);
    const scale = Math.min(190 / Math.max(1, xmax - xmin), 170 / Math.max(1, ymax - ymin));
    const X = x => 110 + (x - (xmin + xmax) / 2) * scale, Y = y => 100 + (y - (ymin + ymax) / 2) * scale;
    const edges = exercise === "squat" ? [["shoulder", "hip"], ["hip", "knee"], ["knee", "ankle"]] : [["hip", "shoulder"], ["shoulder", "elbow"], ["elbow", "wrist"]];
    const draw = (p, color, dash) => edges.map(([k, l]) => p[k] && p[l] ? '<line x1="' + X(p[k][0]).toFixed(1) + '" y1="' + Y(p[k][1]).toFixed(1) + '" x2="' + X(p[l][0]).toFixed(1) + '" y2="' + Y(p[l][1]).toFixed(1) + '" style="stroke:' + color + '" stroke-width="6" stroke-linecap="round"' + (dash ? ' stroke-dasharray="2 9"' : "") + "/>" : "").join("") +
      Object.values(p).map(v => '<circle cx="' + X(v[0]).toFixed(1) + '" cy="' + Y(v[1]).toFixed(1) + '" r="5.5" style="fill:var(--surface);stroke:' + color + '" stroke-width="3"/>').join("");
    return { pts, draw, anchor };
  }
  function poseCompare(base, row, exercise, mode) {
    const f = poseFrames(base, row, exercise);
    if (!f) return '<p class="note">' + esc(t("compare.noPose")) + "</p>";
    const baseCol = "var(--sem-base)", rowCol = attemptKind(row) === "bad" ? "var(--sem-bad)" : attemptKind(row) === "warn" ? "var(--sem-warn)" : "var(--acc)";
    const ang = a => '<strong>' + esc(a.peak_pose.angle == null ? "—" : fmt(a.peak_pose.angle, 0) + "°") + "</strong>";
    const note = '<p class="help">' + esc(t("compare.poseNote", { anchor: t(f.anchor === "ankle" ? "joint.ankle" : "joint.hip") })) + "</p>";
    if (mode === "overlay") {
      return '<div class="pose"><svg viewBox="0 0 220 200" role="img" aria-label="' + esc(t("compare.overlayAria", { a: repLabel(base.number, base.attempt_id), b: repLabel(row.number, row.attempt_id) })) + '">' + f.draw(f.pts[0], baseCol, true) + f.draw(f.pts[1], rowCol, false) +
        '</svg><div class="row" style="justify-content:center;gap:18px"><span><b style="color:' + baseCol + '">┄ ' + esc(t("compare.startingForm")) + "</b> " + ang(base) + '</span><span><b style="color:' + rowCol + '">━ ' + esc(repLabel(row.number, row.attempt_id)) + "</b> " + ang(row) + "</span></div></div>" + note;
    }
    const one = (p, a, color, heading) => '<div class="pose"><b>' + esc(heading) + '</b><small class="muted">' + esc(repLabel(a.number, a.attempt_id)) + '</small><svg viewBox="0 0 220 200" role="img" aria-label="' + esc(heading) + '">' + f.draw(p, color, false) + "</svg>" + ang(a) + "</div>";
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
    return { ok: true, local, interval, src: local ? localURL : (s.archived ? "/archive/" : "/results/") + encodeURIComponent(s.id) + "/replay.webm", truncated: saved && R.replay.truncated };
  }
  function bindSpeed(video) {
    let wrap=video.nextElementSibling;
    if (!wrap || !wrap.classList.contains("replay-speed")) {
      wrap=document.createElement("label"); wrap.className="row small replay-speed";
      const label=document.createElement("span"), select=document.createElement("select");
      for(const speed of [0.5,0.75,1]) select.add(new Option(speed+"×",String(speed)));
      select.value=String(video.playbackRate||1); select.onchange=()=>{video.playbackRate=Number(select.value);};
      wrap.append(label,select); video.after(wrap);
    }
    wrap.firstElementChild.textContent=t("new.speed");
  }
  function bindReplay(video, button, msg, info) {
    bindSpeed(video);
    let stopAt = null;
    if (video.getAttribute("src") !== info.src) video.src = info.src;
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
    const rows = (Q.metrics || []).map(m => "<tr><td>" + esc(metricName({ key: m.metric, label: m.label })) + "</td><td>" + esc(valText(m.range, m.unit)) + "</td><td>" + esc(valText(m.limit, m.unit)) + "</td><td>" + esc(m.stable ? t("an.bq.within") : t("an.bq.variable")) + "</td></tr>").join("");
    return panel(t("an.bq.title"), "<b>" + esc(t("an.bq." + (Q.status || "building"))) + '</b><p class="help">' + esc(t("an.bq.candidates", { reps: (Q.candidate_reps || []).join(", ") })) + '</p><div class="table"><table><thead><tr><th>' + esc(t("an.metric")) + "</th><th>" + esc(t("an.range")) + "</th><th>" + esc(t("an.limit")) + "</th><th>" + esc(t("an.status")) + "</th></tr></thead><tbody>" + rows + '</tbody></table></div><p class="help">' + esc(t("an.bq.note")) + "</p><b>" + esc(t(P ? "an.pattern.on" : "an.pattern.off")) + "</b>" + (P ? '<p class="help">' + esc(t("an.pattern.threshold", { v: valText(P.median + P.tolerance, "deg") })) + "</p>" : ""));
  }
  function insightPanel(D, row) {
    if (!D.insights) return "";
    const C = D.insights.consistency, phase = row.phases, ref = D.insights.baseline_phases, pattern = row.pattern_difference;
    const keys = ["toward_peak_s", "near_peak_s", "return_s"];
    const labels = D.exercise === "squat" ? [t("an.ph.descent"), t("an.ph.bottom"), t("an.ph.ascent")] : [t("an.ph.flexion"), t("an.ph.peak"), t("an.ph.extension")];
    const colors = ["var(--sem-base)", "var(--sem-warn)", "var(--acc)"];
    const total = phase ? keys.reduce((sum, k) => sum + phase[k], 0) : 0;
    const bar = phase && total > 0 ? '<div style="display:flex;height:16px;border-radius:6px;overflow:hidden;background:var(--surface-2)" aria-hidden="true">' + keys.map((k, i) => '<span style="width:' + (100 * phase[k] / total) + "%;background:" + colors[i] + '"></span>').join("") + "</div>" : "";
    const cards = phase ? '<div class="grid g3">' + keys.map((k, i) => '<div class="tile"><span>' + esc(labels[i]) + "</span><b>" + esc(valText(phase[k], "s")) + '</b><span class="muted small">' + esc(t("an.ph.ref", { v: valText(ref ? ref[k] : null, "s") })) + "</span></div>").join("") + "</div>" : '<p class="help">' + esc(t("an.ph.unavailable")) + "</p>";
    return panel(t("an.afterBaseline"), countTiles(C) + '<p class="help">' + esc(t("an.countNote")) + "</p>") +
      panel(t("an.ph.title"), bar + cards + '<p class="help">' + esc(t("an.ph.note")) + "</p>") +
      panel(t("an.pattern.title"), "<b>" + esc(valText(pattern ? pattern.rmse_deg : null, "deg")) + ' RMSE</b><p class="help">' + esc(t("an.pattern.coverage", { p: FC.pct(pattern ? pattern.coverage : 0) })) + "</p>");
  }
  function timelinePanel(D, row) {
    const end = Math.max(0, ...D.attempts.map(a => a.t_end)); if (!end) return "";
    const col = a => "var(--sem-" + attemptKind(a) + ")";
    return panel(t("an.timeline"), '<p class="help">' + esc(t("an.timelineHelp")) + '</p><div style="overflow-x:auto"><div style="position:relative;height:48px;min-width:320px;border-radius:10px;background:var(--surface-2);border:1px solid var(--line)">' +
      D.attempts.map(a => '<button type="button" data-time-attempt="' + a.attempt_id + '" aria-pressed="' + (a === row) + '" aria-label="' + esc(repLabel(a.number, a.attempt_id) + " · " + attemptStatus(a)) + '" title="' + esc(repLabel(a.number, a.attempt_id) + " · " + fmt(a.t_start, 1) + "–" + fmt(a.t_end, 1) + " " + t("unit.s")) + '" style="position:absolute;top:5px;height:36px;border:2px solid ' + (a === row ? "var(--ink)" : "var(--surface)") + ";border-radius:6px;min-width:4px;padding:0;cursor:pointer;font-size:11px;font-weight:800;color:var(--sem-" + attemptKind(a) + "-on);left:" + Math.max(0, a.t_start / end * 100) + "%;width:" + Math.max(0, (a.t_end - a.t_start) / end * 100) + "%;background:" + col(a) + '">' + a.attempt_id + "</button>").join("") +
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
      const dotColor = a => "var(--sem-" + (a.confirmed_metrics.includes(metric.key) ? "bad" : a.deviations.some(d => d.metric === metric.key) ? "warn" : a.role === "uncertain" || a.role === "baseline" || !metric.primary ? "base" : "ok") + ")";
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

  window.FA = { SYMBOL, exName, srcName, metricName, valText, phrase, ruleText, repLabel, refFor, eventText, eventKind, attemptKind, attemptStatus,
    bead, legend, beadsFromEvents, counts, verdict, verdictHtml, rulesHtml, poseCompare, changedList, replayInfo, bindReplay, bindSpeed, chartSVG, Explorer, fromArchive, qualityPanel };
})();
