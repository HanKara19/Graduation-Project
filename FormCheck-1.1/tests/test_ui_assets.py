"""FormCheck v1.0 user-interface assets: languages, themes, routes and new read-only fields.

No browser needed. The browser flows are covered by tools/browser_e2e.py.
"""
import json
import re
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "formcheck" / "web"
I18N = WEB / "static" / "i18n"
sys.path.insert(0, str(ROOT / "tools"))

LANGS = ["en", "tr", "de", "es", "fr", "it", "pt", "pl"]
PLURAL_FORMS = {"en": {"one", "other"}, "tr": {"one", "other"}, "de": {"one", "other"}, "es": {"one", "many", "other"},
                "fr": {"one", "many", "other"}, "it": {"one", "many", "other"}, "pt": {"one", "many", "other"}, "pl": {"one", "few", "many", "other"}}


def load(code):
    return json.loads((I18N / f"{code}.json").read_text(encoding="utf-8"))


def placeholders(v):
    vals = v.values() if isinstance(v, dict) else [v]
    return set().union(*(set(re.findall(r"\{(\w+)\}", s)) for s in vals))


def available_langs():
    return [c for c in LANGS if (I18N / f"{c}.json").exists()]


def test_every_language_file_has_every_key_and_same_placeholders():
    en = load("en")
    report = {}
    for code in available_langs():
        d = load(code)
        missing = sorted(set(en) - set(d))
        extra = sorted(set(d) - set(en))
        bad = sorted(k for k in en if k in d and placeholders(en[k]) != placeholders(d[k]))
        empty = sorted(k for k, v in d.items() if (v if isinstance(v, str) else "x").strip() == "")
        if missing or extra or bad or empty:
            report[code] = {"missing": missing, "extra": extra, "placeholders": bad, "empty": empty}
    assert not report, json.dumps(report, indent=1, ensure_ascii=False)


def test_plural_entries_cover_the_language_plural_categories():
    en = load("en")
    plural_keys = [k for k, v in en.items() if isinstance(v, dict)]
    assert plural_keys
    for code in available_langs():
        d = load(code)
        for k in plural_keys:
            assert isinstance(d[k], dict) and "other" in d[k], (code, k)
            assert PLURAL_FORMS[code] <= set(d[k]), (code, k, sorted(d[k]))


def test_all_eight_languages_are_shipped():
    assert available_langs() == LANGS


def test_keys_used_by_the_pages_exist():
    en = load("en")
    used = set()
    for f in [WEB / "index.html", WEB / "history.html", WEB / "research.html", *(WEB / "static").glob("*.js")]:
        if not f.exists():
            continue
        s = f.read_text(encoding="utf-8")
        used |= set(re.findall(r'\bt\(\s*"([A-Za-z0-9_.]+)"', s))
        used |= set(re.findall(r'data-i18n="([^"]+)"', s))
        for attr in re.findall(r'data-i18n-attr="([^"]+)"', s):
            used |= {pair.split(":")[1] for pair in attr.split(";")}
    # keys built at run time from data enums
    families = {
        "kind.": ["base", "ok", "warn", "bad", "skip", "unclear"],
        "src.": ["live", "upload", "demo"],
        "accent.": ["blue", "orange", "purple", "red", "teal", "gold"],
        "appearance.mode.": ["light", "dark", "system"],
        "model.": ["lite", "full", "heavy", "synthetic"],
        "nc.": ["incomplete", "interrupted", "too_fast", "too_slow", "unfinished"],
        "rule.": ["squat_depth", "squat_lean", "squat_stand", "curl_top", "curl_extend", "curl_drift", "curl_swing"],
        "chk.": ["camera", "model", "joints", "start", "stable", "perm", "file"],
        "coach.": ["wait", "wait_top", "top", "in_rep", "finishing"],
        "replay.": ["none", "failed", "outside"],
        "an.bq.": ["building", "unstable", "ready"],
        "an.rule.": ["pass", "fail", "unknown"],
    }
    for prefix, names in families.items():
        used |= {prefix + n for n in names}
    for code in ["camera", "model", "video", "other"]:
        used |= {f"err.{code}.title", f"err.{code}.text"}
    from formcheck.exercises import get_exercise
    for ex in ("squat", "curl"):
        for m in get_exercise(ex).metrics:
            used |= {f"metric.{m.key}", f"phrase.{m.key}.up", f"phrase.{m.key}.down"}
    for a in ["first", "both", "clear", "routine"]:
        used |= {f"ach.{a}.title", f"ach.{a}.desc"}
    missing = sorted(k for k in used if "'" not in k and not k.endswith(".") and k not in en)
    assert not missing, missing


def test_twelve_theme_combinations_meet_contrast_targets():
    import theme_tokens as T
    tok = T.tokens()
    assert len(tok) == 12
    for (accent, mode), c in tok.items():
        pairs = [("ink", "bg"), ("ink", "surface"), ("ink-2", "surface"), ("ink-3", "bg"), ("ink-3", "surface"), ("ink-3", "surface-2"),
                 ("acc-ink", "bg"), ("acc-ink", "surface"), ("acc-ink", "tint"), ("on-acc", "acc"), ("ink", "tint")]
        for fg, bg in pairs:
            ratio = T.contrast(c[fg], c[bg])
            assert ratio >= 4.5, (accent, mode, fg, bg, round(ratio, 2))
    for mode, sem in T.SEMANTIC.items():
        for k, (bg, fg) in sem.items():
            assert T.contrast(fg, bg) >= 4.5, (mode, k)
    assert all(T.NEUTRAL["dark"][k] == v for k, v in {"bg": "#000000"}.items())


def test_generated_theme_css_is_up_to_date():
    import theme_tokens as T
    assert (WEB / "static" / "fc-theme.css").read_text(encoding="utf-8") == T.css()


def test_brief_accent_values_are_used_unchanged():
    import theme_tokens as T
    assert {k: (v[1], v[2]) for k, v in T.ACCENTS.items()} == {
        "blue": ("#3459E6", "#87A2FF"), "orange": ("#C34E13", "#FF9957"), "purple": ("#7541C8", "#C09AFF"),
        "red": ("#C32B49", "#FF8298"), "teal": ("#087E80", "#64D6D4"), "gold": ("#8B691E", "#E9C36A")}


def test_first_open_defaults_are_english_and_light():
    core = (WEB / "static" / "fc-core.js").read_text(encoding="utf-8")
    assert 'store.get("fc_lang")) ? store.get("fc_lang") : "en"' in core
    assert 'store.get("fc_mode") : "light"' in core
    assert "navigator.language" not in core   # no browser-language or location detection
    page = (WEB / "index.html").read_text(encoding="utf-8")
    assert "navigator.language" not in page and "geolocation" not in page


def test_no_external_network_resources():
    for f in [WEB / "index.html", WEB / "history.html", WEB / "research.html", *(WEB / "static").glob("*")]:
        if f.is_file() and f.suffix in (".html", ".js", ".css"):
            s = f.read_text(encoding="utf-8")
            assert not re.search(r'(src|href)=["\']https?://', s), f.name
            assert "fonts.googleapis" not in s and "cdn." not in s, f.name


# ------------------------------------------------------------------ server side
@pytest.fixture
def app_client(tmp_path):
    from formcheck.webapp import create_app
    app = create_app(out_base=str(tmp_path / "results"))
    app.config["TESTING"] = True
    return app.test_client()


def test_pages_and_static_files_are_served(app_client):
    for url in ["/", "/progress", "/history", "/research", "/static/fc-core.js", "/static/fc.css", "/static/fc-theme.css",
                "/static/i18n/en.json", "/static/i18n/tr.json"]:
        r = app_client.get(url)
        assert r.status_code == 200, url
    assert b"FormCheck" in app_client.get("/").data
    assert app_client.get("/static/i18n/xx.json").status_code == 404
    assert app_client.get("/static/../webapp.py").status_code == 404


def test_lab_tool_is_not_reachable_from_the_user_app(app_client):
    assert app_client.get("/lab").status_code == 404
    for page in ["/", "/progress", "/research"]:
        assert b"lab.html" not in app_client.get(page).data


def test_status_exposes_baseline_range_after_starting_form(tmp_path, monkeypatch):
    import formcheck.jobs as jobs
    monkeypatch.setattr(jobs, "DEMO_REALTIME", False)
    j = jobs.Job("demo", "curl", tmp_path).start()
    j._thread.join(60)
    s = j.status()
    bp = s["baseline_primary"]
    assert bp["metric"] == "peak_flexion"
    base = s["result"]["details"]["baseline"]["peak_flexion"]
    assert abs(bp["median"] - base["median"]) < 0.06 and abs(bp["threshold"] - base["threshold"]) < 0.06
    lr = s["last_rep_primary"]
    last = [a for a in s["result"]["details"]["attempts"] if a["number"] is not None][-1]
    assert lr["rep"] == last["number"] and abs(lr["value"] - last["metrics"]["peak_flexion"]) < 0.06
    json.dumps(s, allow_nan=False)


def test_history_rows_carry_recording_quality(tmp_path, monkeypatch):
    import formcheck.jobs as jobs
    from formcheck.history import history_entries
    monkeypatch.setattr(jobs, "DEMO_REALTIME", False)
    j = jobs.Job("demo", "squat", tmp_path).start()
    j._thread.join(60)
    row = history_entries(tmp_path)[0]
    assert row["valid_frame_ratio"] == 1.0 and row["tracking_gaps"] == 0


def test_history_handles_old_sessions_without_quality_fields(tmp_path):
    from formcheck.history import history_entries
    p = tmp_path / "20261203-010000_squat_live_0123456789"
    p.mkdir()
    (p / "summary.json").write_text(json.dumps({"meta": {"created": "2026-12-03T01:00:00"}, "analysis": {"status": "ok", "counted_reps": 4}}))
    (p / "report.html").write_text("r")
    row = history_entries(tmp_path)[0]
    assert row["valid_frame_ratio"] is None and row["tracking_gaps"] is None and row["counted"] == 4
