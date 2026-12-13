/* FormCheck 1.2 - exercise guide: an animated side-view stick figure of the movement
 * (correct form and one typical mistake) and the basic checks the app measures.
 * The figure uses the same geometry as the synthetic demo (formcheck/synthetic.py);
 * the check limits mirror formcheck/exercises.py (a test keeps them in step).
 */
"use strict";
(function () {
  const t = (k, v) => FC.t(k, v), esc = FC.esc;
  // Basic technique checks, identical to the RuleSpec thresholds in exercises.py.
  const RULES = { squat_depth: 110, squat_lean: 50, squat_stand: 160, curl_top: 60, curl_extend: 150, curl_drift: 30, curl_swing: 15,
    pushup_depth: 100, pushup_lockout: 155, pushup_body: 20 };
  const rad = d => d * Math.PI / 180;
  const rot = (u, phi) => { const p = rad(phi); return [u[0] * Math.cos(p) - u[1] * Math.sin(p), u[0] * Math.sin(p) + u[1] * Math.cos(p)]; };
  const profile = x => (1 - Math.cos(2 * Math.PI * x)) / 2;

  function squatPose(theta, s, lean) {
    const beta = 28 * s, gamma = lean * s, A = [390, 430], Ls = 110, Lth = 118, Ltr = 140;
    const K = [A[0] + Ls * Math.sin(rad(beta)), A[1] - Ls * Math.cos(rad(beta))];
    const d = rot([-Math.sin(rad(beta)), Math.cos(rad(beta))], theta);
    const H = [K[0] + Lth * d[0], K[1] + Lth * d[1]];
    const S = [H[0] + Ltr * Math.sin(rad(gamma)), H[1] - Ltr * Math.cos(rad(gamma))];
    const E = [S[0] + 68, S[1] + 14 - 20 * s], W = [E[0] + 62, E[1] + 2], N = [S[0] + 10 + 8 * s, S[1] - 42];
    return { shoulder: S, elbow: E, wrist: W, hip: H, knee: K, ankle: A, nose: N };
  }
  function curlPose(theta, drift, trunk) {
    const A = [390, 430], K = [390, 325], H = [388, 220];
    const S = [H[0] + 125 * Math.sin(rad(trunk)), H[1] - 125 * Math.cos(rad(trunk))];
    const E = [S[0] + 82 * Math.sin(rad(drift)), S[1] + 82 * Math.cos(rad(drift))];
    const d = rot([-Math.sin(rad(drift)), -Math.cos(rad(drift))], theta);
    const W = [E[0] + 74 * d[0], E[1] + 74 * d[1]], N = [S[0] + 8, S[1] - 42];
    return { shoulder: S, elbow: E, wrist: W, hip: H, knee: K, ankle: A, nose: N };
  }
  // Push-up (1.4): feet and hands on the floor, body line from ankle to shoulder (as synthetic.py).
  function pushupPose(theta, sag) {
    const A = [560, 420], W = [250, 420], L = 330, Lu = 82, Lf = 80;
    const d = Math.sqrt(Lu * Lu + Lf * Lf - 2 * Lu * Lf * Math.cos(rad(theta)));
    const circ = (P, r1, Q, r2, pick) => {
      const dx = Q[0] - P[0], dy = Q[1] - P[1], D = Math.hypot(dx, dy), a = (r1 * r1 - r2 * r2 + D * D) / (2 * D), h = Math.sqrt(Math.max(0, r1 * r1 - a * a));
      const mx = P[0] + a * dx / D, my = P[1] + a * dy / D;
      return pick([mx + h * dy / D, my - h * dx / D], [mx - h * dy / D, my + h * dx / D]);
    };
    const S = circ(A, L, W, d, (p, q) => (p[1] < q[1] ? p : q));
    const E = circ(S, Lu, W, Lf, (p, q) => (p[0] > q[0] ? p : q));
    const ux = (S[0] - A[0]) / L, uy = (S[1] - A[1]) / L;
    const H = [A[0] + 0.52 * L * ux, A[1] + 0.52 * L * uy + sag], K = [(A[0] + H[0]) / 2, (A[1] + H[1]) / 2 + sag * 0.3];
    return { shoulder: S, elbow: E, wrist: W, hip: H, knee: K, ankle: A, nose: [S[0] - 34, S[1] - 6] };
  }
  function angleAt(a, b, c) {
    const v1 = [a[0] - b[0], a[1] - b[1]], v2 = [c[0] - b[0], c[1] - b[1]];
    const cos = (v1[0] * v2[0] + v1[1] * v2[1]) / (Math.hypot(...v1) * Math.hypot(...v2));
    return Math.acos(Math.max(-1, Math.min(1, cos))) * 180 / Math.PI;
  }
  // Pose at phase x in [0,1) of one repetition; "mistake" = shallow + leaning squat / drifting, swinging curl.
  function poseAt(ex, x, mistake) {
    const s = profile(x);
    if (ex === "squat") {
      const depth = mistake ? 128 : 88, lean = mistake ? 58 : 30;
      return squatPose(172 - (172 - depth) * s, s, lean);
    }
    if (ex === "pushup") return pushupPose(165 - (165 - (mistake ? 120 : 85)) * s, (mistake ? 45 : 8) * s);
    const depth = mistake ? 70 : 42, drift = mistake ? 38 : 10, swing = mistake ? 20 : 3;
    return curlPose(165 - (165 - depth) * s, 6 + drift * s, -swing * s);
  }
  function figureSVG(ex, x, mistake) {
    const P = poseAt(ex, x, mistake);
    const seg = (a, b, w) => '<line x1="' + P[a][0].toFixed(1) + '" y1="' + P[a][1].toFixed(1) + '" x2="' + P[b][0].toFixed(1) + '" y2="' + P[b][1].toFixed(1) + '" stroke-width="' + w + '"/>';
    const vertex = ex === "squat" ? ["hip", "knee", "ankle"] : ["shoulder", "elbow", "wrist"];
    const ang = Math.round(angleAt(P[vertex[0]], P[vertex[1]], P[vertex[2]]));
    const V = P[vertex[1]];
    const label = t(ex === "squat" ? "guide.angleKnee" : "guide.angleElbow", { v: ang });
    const color = mistake ? "var(--sem-bad)" : "var(--acc)";
    return '<svg viewBox="180 20 420 440" role="img" aria-label="' + esc(t("guide.svgAria")) + '">' +
      '<rect x="180" y="20" width="420" height="440" rx="16" style="fill:var(--tint)"/>' +
      '<rect x="200" y="432" width="380" height="5" rx="2.5" style="fill:var(--line)"/>' +
      '<g style="stroke:' + color + '" stroke-linecap="round" fill="none">' +
      seg("ankle", "knee", 9) + seg("knee", "hip", 10) + seg("hip", "shoulder", 14) + seg("shoulder", "elbow", 8) + seg("elbow", "wrist", 7) + "</g>" +
      '<circle cx="' + P.nose[0].toFixed(1) + '" cy="' + (P.nose[1] + 8).toFixed(1) + '" r="20" style="fill:' + color + '"/>' +
      (ex === "curl" ? '<circle cx="' + P.wrist[0].toFixed(1) + '" cy="' + P.wrist[1].toFixed(1) + '" r="11" style="fill:var(--ink-2)"/>' : "") +
      '<circle cx="' + V[0].toFixed(1) + '" cy="' + V[1].toFixed(1) + '" r="8" style="fill:var(--surface);stroke:var(--ink)" stroke-width="3"/>' +
      '<text x="' + (V[0] - (ex === "curl" ? 34 : 16)).toFixed(1) + '" y="' + (V[1] + (ex === "curl" ? 52 : 34)).toFixed(1) + '" text-anchor="end" font-size="20" font-weight="800" style="fill:var(--ink)">' + esc(label) + "</text></svg>";
  }
  // Thresholds in use (built-in or calibrated, 1.4); RULES above are the built-in values.
  let live = null;
  function loadRules() {
    if (live || typeof fetch !== "function") return Promise.resolve();
    return fetch("/api/rules").then(r => r.ok ? r.json() : null).then(j => { if (j && j.thresholds) live = Object.assign({}, j.thresholds.squat, j.thresholds.curl, j.thresholds.pushup || {}); }).catch(() => {});
  }
  function cues(ex) {
    const R = Object.assign({}, RULES, live || {});
    const list = ex === "squat"
      ? [t("guide.squat.c1"), t("guide.squat.c2", { v: R.squat_depth }), t("guide.squat.c3", { v: R.squat_lean }), t("guide.squat.c4", { v: R.squat_stand })]
      : ex === "pushup"
      ? [t("guide.pushup.c1"), t("guide.pushup.c2", { v: R.pushup_depth }), t("guide.pushup.c3", { v: R.pushup_lockout }), t("guide.pushup.c4", { v: R.pushup_body })]
      : [t("guide.curl.c1"), t("guide.curl.c2", { v: R.curl_extend }), t("guide.curl.c3", { v: R.curl_top }), t("guide.curl.c4", { v: R.curl_drift }), t("guide.curl.c5", { v: R.curl_swing })];
    return "<ul class=\"stack tight\" style=\"padding-left:20px;margin:0\">" + list.map(c => "<li>" + esc(c) + "</li>").join("") + "</ul>";
  }

  // Animated guide in `host`. Reduce motion (setting or system) shows the deepest point, without animation.
  class Guide {
    constructor(host, ex, opts) {
      this.host = host; this.ex = ex; this.mistake = false; this.opts = opts || {};
      this.t0 = performance.now(); this.raf = null;
      this.render();
      loadRules().then(() => { if (this.host.isConnected) this.render(); });
    }
    reduced() { return document.documentElement.dataset.motion === "reduce" || (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches); }
    render() {
      const ex = this.ex;
      this.host.innerHTML =
        '<div class="split"><section class="main stack tight"><div class="seg" role="group" aria-label="' + esc(t("guide.title", { ex: FA.exName(ex) })) + '">' +
        '<button type="button" data-gm="0" aria-pressed="' + !this.mistake + '">' + esc(t("guide.correct")) + '</button><button type="button" data-gm="1" aria-pressed="' + this.mistake + '">' + esc(t("guide.mistake")) + "</button></div>" +
        '<div class="guide-fig" data-fig></div>' +
        '<p class="help">' + esc(this.mistake ? t("guide." + ex + ".m") : t("guide.cycle")) + "</p></section>" +
        '<section class="side stack tight"><h3>' + esc(t("guide.checks")) + "</h3>" + cues(ex) + '<p class="help">' + esc(t("guide.note")) + "</p>" +
        (this.opts.placement ? "<h3>" + esc(t("guide.camera")) + "</h3>" + this.opts.placement(ex) + '<p class="help">' + esc(t("ready.placementNote")) + "</p>" : "") + "</section></div>";
      this.host.querySelectorAll("[data-gm]").forEach(b => b.onclick = () => { this.mistake = b.dataset.gm === "1"; this.render(); });
      this.fig = this.host.querySelector("[data-fig]");
      this.frame();
    }
    frame() {
      cancelAnimationFrame(this.raf);
      if (!this.host.isConnected || !this.fig) return;
      const x = this.reduced() ? 0.5 : ((performance.now() - this.t0) / 2600) % 1;
      this.fig.innerHTML = figureSVG(this.ex, x, this.mistake);
      if (!this.reduced()) this.raf = requestAnimationFrame(() => this.frame());
    }
    stop() { cancelAnimationFrame(this.raf); this.raf = null; }
  }

  window.FG = { RULES, poseAt, angleAt, figureSVG, Guide };
})();
