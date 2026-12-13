/* FormCheck shared core: preferences, localisation, header, appearance.
 * No network beyond this local server. Preferences live in localStorage under
 * separate keys: fc_lang, fc_mode, fc_accent, fc_motion. First open: English + Light.
 */
"use strict";
(function () {
  const LANGS = [
    { code: "en", name: "English", voice: ["en-US", "en-GB", "en"], locale: "en-US" },
    { code: "tr", name: "Türkçe", voice: ["tr-TR", "tr"], locale: "tr-TR" },
    { code: "de", name: "Deutsch", voice: ["de-DE", "de"], locale: "de-DE" },
    { code: "es", name: "Español", voice: ["es-ES", "es-MX", "es"], locale: "es-ES" },
    { code: "fr", name: "Français", voice: ["fr-FR", "fr"], locale: "fr-FR" },
    { code: "it", name: "Italiano", voice: ["it-IT", "it"], locale: "it-IT" },
    { code: "pt", name: "Português", voice: ["pt-PT", "pt-BR", "pt"], locale: "pt-PT" },
    { code: "pl", name: "Polski", voice: ["pl-PL", "pl"], locale: "pl-PL" },
  ];
  const ACCENTS = [
    { key: "blue", light: "#3459E6", dark: "#87A2FF" },
    { key: "orange", light: "#C34E13", dark: "#FF9957" },
    { key: "purple", light: "#7541C8", dark: "#C09AFF" },
    { key: "red", light: "#C32B49", dark: "#FF8298" },
    { key: "teal", light: "#087E80", dark: "#64D6D4" },
    { key: "gold", light: "#8B691E", dark: "#E9C36A" },
  ];
  // Reports exist only in these languages; others get the English report (stated in the UI).
  const REPORT_LANGS = ["en", "tr"];

  const store = {
    get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch (e) {} },
  };
  const prefs = {
    lang: LANGS.some(l => l.code === store.get("fc_lang")) ? store.get("fc_lang") : "en",
    mode: ["light", "dark", "system"].includes(store.get("fc_mode")) ? store.get("fc_mode") : "light",
    accent: ACCENTS.some(a => a.key === store.get("fc_accent")) ? store.get("fc_accent") : "blue",
    motion: store.get("fc_motion") === "reduce" ? "reduce" : "auto",
  };
  const dicts = {};
  const missing = new Set();
  const listeners = [];
  const darkQuery = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;

  function effectiveMode() {
    if (prefs.mode === "system") return darkQuery && darkQuery.matches ? "dark" : "light";
    return prefs.mode;
  }
  function applyAppearance() {
    const d = document.documentElement;
    d.dataset.mode = effectiveMode();
    d.dataset.accent = prefs.accent;
    if (prefs.motion === "reduce") d.dataset.motion = "reduce"; else delete d.dataset.motion;
  }
  if (darkQuery && darkQuery.addEventListener) darkQuery.addEventListener("change", () => { if (prefs.mode === "system") { applyAppearance(); emit("mode"); } });

  async function loadDict(code) {
    if (dicts[code]) return dicts[code];
    try {
      const r = await fetch("/static/i18n/" + code + ".json", { cache: "no-cache" });
      if (!r.ok) throw new Error(r.status);
      dicts[code] = await r.json();
    } catch (e) {
      dicts[code] = null;
    }
    return dicts[code];
  }
  function lookup(code, key) {
    const d = dicts[code];
    return d && Object.prototype.hasOwnProperty.call(d, key) ? d[key] : undefined;
  }
  function plural(v, n) {
    if (v == null || typeof v !== "object") return v;
    let cat = "other";
    try { cat = new Intl.PluralRules(lang().locale).select(Number(n)); } catch (e) {}
    return v[cat] != null ? v[cat] : v.other;
  }
  function t(key, vars) {
    vars = vars || {};
    let v = lookup(prefs.lang, key);
    if (v === undefined) {
      if (prefs.lang !== "en") missing.add(prefs.lang + ":" + key);
      v = lookup("en", key);
      if (v === undefined) { missing.add("en:" + key); return key; }
    }
    v = plural(v, vars.n != null ? vars.n : vars.count);
    return String(v).replace(/\{(\w+)\}/g, (m, name) => (vars[name] == null ? m : String(vars[name])));
  }
  const has = key => lookup(prefs.lang, key) !== undefined || lookup("en", key) !== undefined;
  function lang() { return LANGS.find(l => l.code === prefs.lang) || LANGS[0]; }
  function fmt(v, digits) {
    if (v == null || !Number.isFinite(Number(v))) return "—";
    return Number(v).toLocaleString(lang().locale, { maximumFractionDigits: digits == null ? 1 : digits });
  }
  function pct(ratio, digits) {
    if (ratio == null || !Number.isFinite(Number(ratio))) return "—";
    return Number(ratio).toLocaleString(lang().locale, { style: "percent", maximumFractionDigits: digits || 0 });
  }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  function applyText(root) {
    (root || document).querySelectorAll("[data-i18n]").forEach(el => { el.textContent = t(el.dataset.i18n); });
    (root || document).querySelectorAll("[data-i18n-attr]").forEach(el => {
      el.dataset.i18nAttr.split(";").forEach(pair => {
        const [attr, key] = pair.split(":");
        if (attr && key) el.setAttribute(attr.trim(), t(key.trim()));
      });
    });
  }
  function emit(what) { listeners.forEach(fn => { try { fn(what); } catch (e) { console.error(e); } }); }
  function onChange(fn) { listeners.push(fn); }

  async function setLang(code) {
    if (!LANGS.some(l => l.code === code)) return;
    await loadDict(code);
    prefs.lang = code; store.set("fc_lang", code);
    document.documentElement.lang = code;
    applyText(document); renderHeaderState(); emit("lang");
  }
  function setPref(k, v) {
    prefs[k] = v; store.set("fc_" + k, v);
    applyAppearance(); renderHeaderState(); emit(k);
  }
  function reportLang() { return REPORT_LANGS.includes(prefs.lang) ? prefs.lang : "en"; }

  let toastTimer = null;
  function toast(msg) {
    let el = document.getElementById("fcToast");
    if (!el) { el = document.createElement("div"); el.id = "fcToast"; el.className = "toast"; el.setAttribute("role", "status"); document.body.appendChild(el); }
    el.textContent = msg; el.hidden = false;
    clearTimeout(toastTimer); toastTimer = setTimeout(() => { el.hidden = true; }, 2200);
  }

  // ---------------------------------------------------------------- header
  const ICON = {
    globe: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.6 2.8 3.8 5.8 3.8 9s-1.2 6.2-3.8 9c-2.6-2.8-3.8-5.8-3.8-9S9.4 5.8 12 3z"/></svg>',
    sun: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>',
    moon: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/></svg>',
    palette: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3a9 9 0 1 0 0 18c1.2 0 1.8-.9 1.4-2l-.3-.8c-.4-1.1.4-2.2 1.6-2.2H17a4 4 0 0 0 4-4c0-5-4-9-9-9z"/><circle cx="7.5" cy="11" r="1.2"/><circle cx="10.5" cy="7.5" r="1.2"/><circle cx="15" cy="8" r="1.2"/></svg>',
    help: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.8.4-1 .9-1 1.7M12 17h.01"/></svg>',
  };
  let page = "home";
  function header(active) {
    page = active;
    const host = document.getElementById("fcHeader");
    if (!host) return;
    host.className = "fc-header";
    host.innerHTML =
      '<a class="skip" href="#main" data-i18n="a11y.skip"></a>' +
      '<div class="bar">' +
      '<a class="brand" href="/" aria-label="FormCheck"><span class="mark" aria-hidden="true">F</span><b>FormCheck</b></a>' +
      '<nav class="nav" data-i18n-attr="aria-label:nav.label">' +
      '<a href="/#home" data-nav="home" data-i18n="nav.home"></a>' +
      '<a href="/#workout" data-nav="workout" data-i18n="nav.workout"></a>' +
      '<a href="/progress" data-nav="progress" data-i18n="nav.progress"></a>' +
      '<a href="/research" data-nav="research" data-i18n="nav.research"></a></nav>' +
      '<div class="tools">' +
      '<div class="pop"><button type="button" class="tbtn" id="fcLangBtn" aria-haspopup="menu" aria-expanded="false">' + ICON.globe + '<span id="fcLangName"></span></button>' +
      '<div class="menu" id="fcLangMenu" role="menu" hidden><h3 data-i18n="lang.choose"></h3>' +
      LANGS.map(l => '<button type="button" role="menuitemradio" data-lang="' + l.code + '" lang="' + l.code + '"><span>' + esc(l.name) + '</span><span aria-hidden="true" class="tick"></span></button>').join("") +
      '</div></div>' +
      '<button type="button" class="tbtn icon" id="fcModeBtn"></button>' +
      '<button type="button" class="tbtn" id="fcAppBtn" data-i18n-attr="aria-label:appearance.title">' + ICON.palette + '<span class="label" data-i18n="appearance.title"></span></button>' +
      (document.getElementById("helpDialog") ? '<button type="button" class="tbtn icon" id="fcHelpBtn" data-i18n-attr="aria-label:help.open;title:help.open">' + ICON.help + '</button>' : "") +
      '</div></div>';
    buildAppearanceDialog();
    wireHeader();
    applyText(host);
    renderHeaderState();
  }
  function setActiveNav(name) {
    page = name;
    document.querySelectorAll("[data-nav]").forEach(a => {
      if (a.dataset.nav === name) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
  }
  function renderHeaderState() {
    const n = document.getElementById("fcLangName");
    if (!n) return;
    n.textContent = lang().name;
    document.querySelectorAll("#fcLangMenu [data-lang]").forEach(b => {
      const on = b.dataset.lang === prefs.lang;
      b.setAttribute("aria-checked", String(on));
      b.querySelector(".tick").textContent = on ? "✓" : "";
    });
    const dark = effectiveMode() === "dark";
    const mb = document.getElementById("fcModeBtn");
    mb.innerHTML = dark ? ICON.sun : ICON.moon;
    mb.setAttribute("aria-label", t(dark ? "appearance.toLight" : "appearance.toDark"));
    mb.title = mb.getAttribute("aria-label");
    setActiveNav(page);
    document.querySelectorAll("#fcAppearance [data-mode-opt]").forEach(b => b.setAttribute("aria-checked", String(b.dataset.modeOpt === prefs.mode)));
    document.querySelectorAll("#fcAppearance [data-accent-opt]").forEach(b => {
      const on = b.dataset.accentOpt === prefs.accent;
      b.setAttribute("aria-checked", String(on));
      const a = ACCENTS.find(x => x.key === b.dataset.accentOpt);
      const dot = b.querySelector(".dot");
      dot.style.background = dark ? a.dark : a.light;
      dot.style.color = dark ? "#000" : "#fff";
      dot.textContent = on ? "✓" : "";
    });
    const acc = ACCENTS.find(x => x.key === prefs.accent);
    document.querySelectorAll("#fcAppearance .pv").forEach(p => { p.style.setProperty("--swatch-l", acc.light); p.style.setProperty("--swatch-d", acc.dark); });
    const mo = document.getElementById("fcMotion");
    if (mo) mo.checked = prefs.motion === "reduce";
    document.querySelectorAll("#fcAppearance [data-lang2]").forEach(b => b.setAttribute("aria-checked", String(b.dataset.lang2 === prefs.lang)));
  }
  function buildAppearanceDialog() {
    if (document.getElementById("fcAppearance")) return;
    const d = document.createElement("dialog");
    d.id = "fcAppearance";
    d.setAttribute("aria-labelledby", "fcAppTitle");
    d.innerHTML =
      '<div class="dh"><h2 id="fcAppTitle" data-i18n="appearance.title"></h2><button type="button" class="xbtn" data-close data-i18n-attr="aria-label:common.close">×</button></div>' +
      '<div class="db"><div class="split"><div class="main stack" style="flex-basis:380px">' +
      '<div><p class="eyebrow" id="fcModeLbl" data-i18n="appearance.mode"></p><div class="modes" role="radiogroup" aria-labelledby="fcModeLbl" style="margin-top:10px">' +
      ["light", "dark", "system"].map(m => '<button type="button" class="modecard" role="radio" data-mode-opt="' + m + '"><div class="pv ' + m[0] + '" aria-hidden="true"><i></i><i></i><i class="a"></i></div><span data-i18n="appearance.mode.' + m + '"></span></button>').join("") +
      '</div></div>' +
      '<div><p class="eyebrow" id="fcAccLbl" data-i18n="appearance.accent"></p><div class="swatches" role="radiogroup" aria-labelledby="fcAccLbl" style="margin-top:10px">' +
      ACCENTS.map(a => '<button type="button" class="swatch" role="radio" data-accent-opt="' + a.key + '"><span class="dot" aria-hidden="true"></span><span data-i18n="accent.' + a.key + '"></span></button>').join("") +
      '</div></div>' +
      '<label class="switch"><input type="checkbox" id="fcMotion"><span data-i18n="appearance.motion"></span></label>' +
      '<p class="help" data-i18n="appearance.saved"></p></div>' +
      '<div class="side"><p class="eyebrow" id="fcLangLbl" data-i18n="lang.title"></p><div class="stack tight" role="radiogroup" aria-labelledby="fcLangLbl" style="margin-top:10px">' +
      LANGS.map(l => '<button type="button" class="modecard" style="text-align:left;padding:12px 14px" role="radio" data-lang2="' + l.code + '" lang="' + l.code + '">' + esc(l.name) + '</button>').join("") +
      '</div><p class="help" data-i18n="lang.reportNote"></p></div></div></div>';
    document.body.appendChild(d);
    d.addEventListener("click", e => { if (e.target === d || e.target.closest("[data-close]")) d.close(); });
    d.querySelectorAll("[data-mode-opt]").forEach(b => b.onclick = () => { setPref("mode", b.dataset.modeOpt); toast(t("appearance.saved")); });
    d.querySelectorAll("[data-accent-opt]").forEach(b => b.onclick = () => { setPref("accent", b.dataset.accentOpt); toast(t("appearance.saved")); });
    d.querySelectorAll("[data-lang2]").forEach(b => b.onclick = async () => { await setLang(b.dataset.lang2); toast(t("appearance.saved")); });
    radioKeys(d.querySelector('[aria-labelledby="fcModeLbl"]'));
    radioKeys(d.querySelector('[aria-labelledby="fcAccLbl"]'));
    radioKeys(d.querySelector('[aria-labelledby="fcLangLbl"]'));
    d.querySelector("#fcMotion").onchange = e => setPref("motion", e.target.checked ? "reduce" : "auto");
  }
  function radioKeys(group) {
    if (!group) return;
    group.addEventListener("keydown", e => {
      const items = [...group.querySelectorAll('[role="radio"]')];
      const i = items.indexOf(document.activeElement);
      if (i < 0) return;
      const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
      if (!step) return;
      e.preventDefault();
      const next = items[(i + step + items.length) % items.length];
      next.focus(); next.click();
    });
  }
  function wireHeader() {
    const btn = document.getElementById("fcLangBtn"), menu = document.getElementById("fcLangMenu");
    const close = (focus) => { menu.hidden = true; btn.setAttribute("aria-expanded", "false"); if (focus) btn.focus(); };
    btn.onclick = () => {
      const open = menu.hidden;
      menu.hidden = !open; btn.setAttribute("aria-expanded", String(open));
      if (open) (menu.querySelector('[aria-checked="true"]') || menu.querySelector("[data-lang]")).focus();
    };
    menu.querySelectorAll("[data-lang]").forEach(b => b.onclick = async () => { close(true); await setLang(b.dataset.lang); });
    menu.addEventListener("keydown", e => {
      const items = [...menu.querySelectorAll("[data-lang]")], i = items.indexOf(document.activeElement);
      if (e.key === "Escape") { e.preventDefault(); close(true); }
      else if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); items[(i + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length].focus(); }
      else if (e.key === "Home") { e.preventDefault(); items[0].focus(); }
      else if (e.key === "End") { e.preventDefault(); items[items.length - 1].focus(); }
      else if (e.key === "Tab") close(false);
    });
    document.addEventListener("click", e => { if (!menu.hidden && !e.target.closest(".pop")) close(false); });
    document.getElementById("fcModeBtn").onclick = () => setPref("mode", effectiveMode() === "dark" ? "light" : "dark");
    document.getElementById("fcAppBtn").onclick = () => { renderHeaderState(); document.getElementById("fcAppearance").showModal(); };
    const hb = document.getElementById("fcHelpBtn");
    if (hb) hb.onclick = () => document.getElementById("helpDialog").showModal();
  }

  async function init(active) {
    applyAppearance();
    document.documentElement.lang = prefs.lang;
    await loadDict("en");
    if (prefs.lang !== "en") await loadDict(prefs.lang);
    header(active);
    applyText(document);
  }

  window.FC = { LANGS, ACCENTS, REPORT_LANGS, prefs, t, has, fmt, pct, esc, init, setLang, setPref, onChange, emit, applyText,
    lang, effectiveMode, reportLang, toast, setActiveNav, missing, loadDict };
})();
