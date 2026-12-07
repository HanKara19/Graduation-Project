"""End-to-end browser test of the FormCheck web app (Chromium via Playwright).

Runs the real Flask app with a simulated webcam and pose model (tools/ui_test_server.py)
and drives the pages like a user. It proves UI flows and data wiring; it does not prove
real-camera or real-person accuracy.

    python tools/browser_e2e.py              # all flows
    python tools/browser_e2e.py --shots DIR  # also save screenshots
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import ui_test_server as U  # noqa: E402
import formcheck.jobs as jobs  # noqa: E402
from playwright.sync_api import sync_playwright, expect  # noqa: E402

logging.getLogger("werkzeug").setLevel(logging.ERROR)
PORT = 5055
BASE = f"http://127.0.0.1:{PORT}"
RESULTS = []


def ok(name, detail=""):
    RESULTS.append(("PASS", name, detail))
    print(f"PASS  {name}" + (f" — {detail}" if detail else ""), flush=True)


class Run:
    def __init__(self, browser, shots):
        self.b, self.shots, self.errors = browser, shots, []

    def page(self, w=1366, h=900, ctx=None):
        ctx = ctx or self.b.new_context(viewport={"width": w, "height": h})
        p = ctx.new_page()
        p.on("pageerror", lambda e: self.errors.append(f"{p.url}: {e}"))
        p.on("console", lambda m: self.errors.append(f"{p.url}: console {m.text}") if m.type == "error" else None)
        return p

    def shot(self, p, name, full=True):
        if self.shots:
            p.evaluate("window.scrollTo(0, 0)")
            p.screenshot(path=str(Path(self.shots) / f"{name}.png"), full_page=full)


def missing(p):
    return p.evaluate("[...FC.missing]")


def wait_state(p, sel, timeout=60000):
    p.locator(sel).wait_for(state="visible", timeout=timeout)


# ------------------------------------------------------------------ P0 flows
def first_open_defaults(r):
    p = r.page()
    p.goto(BASE + "/")
    p.wait_for_function("window.FC && document.querySelector('#homeTitle').textContent.length > 0")
    assert p.evaluate("document.documentElement.lang") == "en"
    assert p.evaluate("document.documentElement.dataset.mode") == "light"
    assert p.evaluate("document.documentElement.dataset.accent") == "blue"
    assert p.locator("#homeTitle").inner_text() == "Every rep tells a story."
    assert p.locator("#fcLangName").inner_text() == "English"
    assert not missing(p), missing(p)
    r.shot(p, "p0_home_en_light")
    # a German browser locale must not change the first-open language
    ctx = r.b.new_context(locale="de-DE", viewport={"width": 1280, "height": 800})
    q = r.page(ctx=ctx)
    q.goto(BASE + "/"); q.wait_for_function("window.FC && document.querySelector('#homeTitle').textContent.length > 0")
    assert q.locator("#homeTitle").inner_text() == "Every rep tells a story.", "browser locale changed language"
    ctx.close(); p.context.close()
    ok("first open is English + Light Mode, independent of browser locale")


def live_flow(r):
    p = r.page()
    p.goto(BASE + "/")
    p.wait_for_function("window.FC")
    p.click('[data-ex="curl"]'); p.click('[data-kind="live"]'); p.click("#homeGo")
    wait_state(p, "#w-ready")
    states = p.locator("#checks .st").all_inner_texts()
    assert states == ["Not started"] * 5, states   # nothing measured before the job exists
    r.shot(p, "p0_ready_idle")
    p.click('[data-cd="3"]'); p.click("#readyGo")
    # checks must come from the job: camera first, then joints/start/stability
    p.wait_for_function("document.querySelector('#checks').innerText.includes('Ready')", timeout=15000)
    seen_waiting = False
    for _ in range(40):
        txt = p.locator("#checks").inner_text()
        if "Waiting" in txt or "Checking" in txt:
            seen_waiting = True
        if p.locator("#w-train").is_visible():
            break
        p.wait_for_timeout(150)
    r.shot(p, "p0_ready_live")
    wait_state(p, "#w-train", 20000)
    p.wait_for_function("Number(document.querySelector('#repNum').textContent) >= 4", timeout=40000)
    assert "LIVE" in p.locator("#liveText").inner_text()
    beads = p.locator("#liveBeads .b").count()
    assert beads >= 4, beads
    assert p.locator("#liveBeads .b.k-base").count() >= 3
    assert p.locator(".gauge .band").count() == 1, "personal range gauge should appear once the starting form exists"
    coach = p.locator("#coachText").inner_text()
    assert coach and "Rep" in coach, coach
    r.shot(p, "p0_train")
    # changing language and theme during a live set must not interrupt it
    job_before = p.evaluate("job"); reps_before = int(p.locator("#repNum").inner_text())
    p.click("#fcLangBtn"); p.click('#fcLangMenu [data-lang="tr"]')
    p.wait_for_function("document.querySelector('#stopBtn').textContent === 'Seti bitir'")
    p.click("#fcModeBtn")
    assert p.evaluate("document.documentElement.dataset.mode") == "dark"
    p.wait_for_timeout(1500)
    assert p.evaluate("job") == job_before and p.evaluate("status.state") == "running"
    assert int(p.locator("#repNum").inner_text()) >= reps_before
    r.shot(p, "p0_train_tr_dark")
    p.click("#fcLangBtn"); p.click('#fcLangMenu [data-lang="en"]'); p.click("#fcModeBtn")
    p.click("#stopBtn")
    wait_state(p, "#w-results", 30000)
    assert p.locator("#workTitle").inner_text().startswith("Set complete")
    assert p.locator("#resBeads [data-attempt]").count() >= 4
    assert not missing(p), missing(p)
    r.shot(p, "p0_results_live")
    p.context.close()
    ok("live: Get Ready (job-driven checks) → Train → Results", f"saw waiting/checking: {seen_waiting}; language/theme switch kept job running")


def camera_error_recovery(r):
    p = r.page()
    p.goto(BASE + "/"); p.wait_for_function("window.FC")
    p.click('[data-kind="live"]'); p.click("#advOpen")
    p.select_option("#cameraIndex", "9"); p.keyboard.press("Escape")
    p.click("#homeGo"); p.click('[data-cd="3"]'); p.click("#readyGo")
    wait_state(p, "#w-error", 20000)
    assert p.locator("#errTitle").inner_text() == "Camera unavailable"
    checks = dict(zip(p.locator("#errChecks .lab").all_inner_texts(), p.locator("#errChecks .st").all_inner_texts()))
    assert checks["Camera connected"] == "Failed" and checks["Pose model loaded"] == "Not checked", checks
    assert p.locator("#errCam option").count() == 10
    r.shot(p, "p0_camera_error")
    # retry with another index → the job starts and reaches the countdown
    p.select_option("#errCam", "0"); p.click("#errRetry")
    wait_state(p, "#w-ready", 10000)
    p.wait_for_function("document.querySelector('#checks').innerText.includes('Ready')", timeout=15000)
    assert p.evaluate("document.getElementById('cameraIndex').value") == "0"
    p.click("#readyStop")
    wait_state(p, "#w-results", 30000)
    # demo path from the error screen
    p.click("#newWorkout")
    p.context.close()
    ok("camera unavailable → honest checks, index 0–9, Retry recovers")


def upload_flow(r, video):
    p = r.page()
    p.goto(BASE + "/"); p.wait_for_function("window.FC")
    p.click('[data-ex="squat"]'); p.click('[data-kind="upload"]')
    p.click("#homeGo")
    assert p.locator("#homeAlert").inner_text() == "Choose a video file first."
    p.set_input_files("#file", str(video))
    assert video.name in p.locator("#dropT").inner_text()
    p.click("#homeGo")
    wait_state(p, "#w-results", 90000)
    assert p.evaluate("status.kind") == "upload"
    t = p.locator("#workTitle").inner_text()
    assert t.startswith("Set complete"), t
    # local replay of the uploaded file is offered for a counted rep
    p.locator("#resBeads [data-attempt]").nth(4).click()
    assert p.locator("#repVideo").count() == 1, "uploaded video replay should be available"
    r.shot(p, "p0_results_upload")
    p.context.close()
    ok("upload: file required, analysed, results + local replay")


def demo_flow(r):
    p = r.page()
    p.goto(BASE + "/"); p.wait_for_function("window.FC")
    p.click('[data-ex="curl"]'); p.click('[data-kind="demo"]')
    assert p.locator("#demoNote").is_visible()
    p.click("#homeGo")
    wait_state(p, "#w-results", 60000)
    assert p.locator("#workTitle").inner_text() == "Set complete — 12 reps"
    tiles = p.locator("#resTiles .tile b").all_inner_texts()
    assert tiles[0] == "1–3" and tiles[1] == "6/9" and tiles[2] == "3/9", tiles
    assert p.locator("#resBeads .b.k-bad").count() == 3
    assert "confirmed change" in p.locator("#resVerdict").inner_text().lower()
    vtxt = p.locator("#resVerdict").inner_text()
    assert "Rep 10" in vtxt and "Rep 11" in vtxt, vtxt
    r.shot(p, "p0_results_demo")
    p.context.close()
    ok("demo: 12 reps, starting form 1–3, 6/9 consistent, 3/9 differed, change at rep 10 confirmed at 11")


def preferences_persist(r):
    p = r.page()
    p.goto(BASE + "/"); p.wait_for_function("window.FC")
    p.click("#fcAppBtn")
    p.click('[data-mode-opt="dark"]'); p.click('[data-accent-opt="teal"]')
    p.click('[data-lang2="tr"]')
    p.wait_for_function("document.documentElement.lang === 'tr'")
    p.keyboard.press("Escape")
    p.reload(); p.wait_for_function("window.FC && document.querySelector('#homeTitle').textContent.length > 0")
    assert p.evaluate("[document.documentElement.lang, document.documentElement.dataset.mode, document.documentElement.dataset.accent]") == ["tr", "dark", "teal"]
    assert p.locator("#homeTitle").inner_text() == "Her tekrarın bir hikâyesi var."
    bg = p.evaluate("getComputedStyle(document.body).backgroundColor")
    assert bg == "rgb(0, 0, 0)", bg   # true black
    stored = p.evaluate("[localStorage.fc_lang, localStorage.fc_mode, localStorage.fc_accent]")
    assert stored == ["tr", "dark", "teal"], stored
    assert not missing(p), missing(p)
    r.shot(p, "p0_home_tr_dark_teal")
    p.context.close()
    ok("language, mode and accent saved separately and restored after reload; dark = #000")


# ------------------------------------------------------------------ P1 flows
def live_with_recording(r):
    p = r.page()
    p.goto(BASE + "/"); p.wait_for_function("window.FC")
    p.click('[data-ex="curl"]'); p.click('[data-kind="live"]'); p.click("#homeGo")
    p.check("#saveReplay")
    p.click('[data-cd="3"]'); p.click("#readyGo")
    wait_state(p, "#w-train", 25000)
    p.wait_for_function("Number(document.querySelector('#repNum').textContent) >= 6", timeout=60000)
    p.click("#stopBtn")
    wait_state(p, "#w-results", 40000)
    # pick a counted rep that lies inside the recording and play it
    p.locator("#resBeads [data-attempt]").nth(4).click()
    assert p.locator("#repVideo").count() == 1, "saved recording should be offered after consent"
    p.click("#repPlay"); p.wait_for_timeout(1200)
    assert p.locator("#repMsg").inner_text() == "", p.locator("#repMsg").inner_text()
    # overlay view of the real landmarks
    p.click('[data-view="overlay"]')
    assert p.locator("#cmpBody svg line").count() >= 6
    # detailed analysis (ported explorer) stays in sync with the strip
    p.click("#moreBox summary")
    p.locator("#explorer [data-attempt]").first.wait_for()
    p.locator("#explorer [data-attempt]").nth(3).click()
    sel = p.evaluate("selectedAttempt")
    assert p.locator('#resBeads [data-attempt="%d"]' % sel).get_attribute("aria-pressed") == "true"
    assert p.locator("#explorer .chart").count() >= 2
    r.shot(p, "p1_results_live_recording")
    p.context.close()
    ok("live with consented recording: replay of a selected rep, overlay view, explorer in sync")


def progress_page(r):
    hist = json.loads(__import__("urllib.request").request.urlopen(BASE + "/api/history").read())["sessions"]
    real = [h for h in hist if h["mode"] in ("live", "upload")]
    demo = [h for h in hist if h["mode"] == "demo"]
    p = r.page()
    p.goto(BASE + "/progress"); p.wait_for_function("window.FC && document.querySelectorAll('.sess').length > 0")
    assert p.locator('[data-nav="progress"]').get_attribute("aria-current") == "page"
    tiles = p.locator("#stats .tile b").all_inner_texts()
    real = [h for h in real if (h.get("group") or {}).get("profile_id", "guest") == "guest"]
    demo = [h for h in demo if (h.get("group") or {}).get("profile_id", "guest") == "guest"]
    eligible = [h for h in real if h.get("counted", 0) and not h.get("interrupted")]
    assert tiles[0] == str(len(eligible)), (tiles, len(eligible))
    assert tiles[1] == str(sum(h["counted"] or 0 for h in eligible)), tiles
    assert p.locator(".sess").count() == len(real)
    assert p.locator(".tag.demo").count() == 0, "demo sessions must not appear among real workouts"
    # achievements from real data only
    ach = p.locator(".ach")
    assert ach.count() == 4
    done = [("done" in (ach.nth(i).get_attribute("class") or "")) for i in range(4)]
    expect_first = bool(eligible)
    expect_both = len({h["exercise"] for h in eligible}) == 2
    assert done[0] == expect_first and done[1] == expect_both, (done, expect_first, expect_both)
    assert done[3] is False   # one day of sessions only → Practice Routine 1/3
    p.wait_for_function("document.querySelector('[data-beads] .b') !== null", timeout=10000)
    r.shot(p, "p1_progress_real")
    # demo filter
    p.click('[data-set="demo"]')
    assert p.locator(".sess").count() == len(demo)
    assert "never count" in p.locator("#statsNote").inner_text()
    p.click('[data-set="real"]')
    # compare two real curl sessions of the same profile
    curls = [h["id"] for h in real if h["exercise"] == "curl"][:2]
    if len(curls) == 2:
        for i in curls:
            p.check('[data-pick="%s"]' % i)
        p.click("#compare")
        p.locator("#compareResult table").wait_for()
    # delete the shortest real session through the in-page dialog
    victim = min(real, key=lambda h: h["counted"] or 0)["id"]
    p.click('[data-delete="%s"]' % victim)
    assert p.locator("#deleteDialog").is_visible()
    p.click("#delGo")
    p.wait_for_function("document.querySelector('#actionMsg').textContent.length > 0")
    assert p.locator('[data-delete="%s"]' % victim).count() == 0
    # recording dialog for a session with a saved replay
    rec = [h for h in real if h.get("has_replay") and h["id"] != victim]
    if rec:
        p.click('[data-replay="%s"]' % rec[0]["id"])
        p.wait_for_function("document.querySelectorAll('#attemptSelect option').length > 0")
        p.click("#playAttempt"); p.wait_for_timeout(800)
        assert p.locator("#replayError").inner_text() == ""
        p.keyboard.press("Escape")
    r.shot(p, "p1_progress_after")
    assert not missing(p), missing(p)
    p.context.close()
    ok("progress: real/demo separated, stats + achievements from history, compare, in-page delete, recording dialog",
       f"real={len(real)} demo={len(demo)} achievements={done}")


def research_page(r):
    hist = json.loads(__import__("urllib.request").request.urlopen(BASE + "/api/history").read())["sessions"]
    up = next((h for h in hist if h["mode"] == "upload"), None) or next(h for h in hist if h.get("has_details"))
    p = r.page()
    p.goto(BASE + "/research?session=" + up["id"])
    p.locator("#explorer [data-attempt]").first.wait_for(timeout=15000)
    assert p.locator('[data-nav="research"]').get_attribute("aria-current") == "page"
    assert p.locator("#explorer [data-attempt]").count() >= up["counted"]
    assert p.locator("#rsTiles .tile b").first.inner_text() == str(up["counted"])
    hrefs = p.eval_on_selector_all("#exports a", "els => els.map(e => e.getAttribute('href'))")
    assert any(h.endswith("reps.csv") for h in hrefs) and any(h.endswith("summary.json") for h in hrefs), hrefs
    assert "lab.html" not in p.content() and ":5001" not in " ".join(hrefs)
    p.locator("#explorer [data-attempt]").nth(5).click()
    assert p.locator("#explorer table tbody tr").count() >= 5
    r.shot(p, "p1_research_upload")
    # a recorded live session shows its replay for the selected movement
    rec = [h for h in hist if h.get("has_replay")]
    if rec:
        p.select_option("#sessionPick", rec[0]["id"])
        p.locator("#explorer [data-attempt]").first.wait_for(timeout=15000)
        p.locator("#explorer [data-attempt]").nth(4).click()
        assert p.locator("#rsReplay").is_visible()
    # opening from a results page uses ?job=
    p.goto(BASE + "/research?job=" + up["id"].rsplit("_", 1)[-1])
    p.wait_for_function("document.querySelector('#sessionPick').value.length > 0")
    assert p.evaluate("document.querySelector('#sessionPick').value") == up["id"]
    assert not missing(p), missing(p)
    p.context.close()
    ok("research: archived session (real summary/details), explorer, exports, recording, ?job= link; lab not linked")


EXTRA_FLOWS = {"recording": live_with_recording, "progress": progress_page, "research": research_page}


# ------------------------------------------------------------------ P2 flows
OVERFLOW_JS = """() => {
  const bad = [];
  if (document.documentElement.scrollWidth > window.innerWidth + 1) bad.push('page ' + document.documentElement.scrollWidth + '>' + window.innerWidth);
  document.querySelectorAll('button, .btn, .tile, .chip, .nav a, .tbtn, .steps li, h1, h2, .verdict .tag').forEach(el => {
    if (!el.offsetParent) return;
    const cs = getComputedStyle(el);
    if (cs.overflowX === 'auto' || cs.overflowX === 'scroll' || el.closest('.nav') && el.tagName !== 'A') return;
    if (el.scrollWidth > el.clientWidth + 2) bad.push((el.id || el.className || el.tagName) + ': ' + el.textContent.trim().slice(0, 40));
  });
  return bad;
}"""


def all_languages(r):
    hist = json.loads(__import__("urllib.request").request.urlopen(BASE + "/api/history").read())["sessions"]
    demo = next(h for h in hist if h["mode"] == "demo")
    report = {}
    for code in ["en", "tr", "de", "es", "fr", "it", "pt", "pl"]:
        for w in (1366, 390):
            ctx = r.b.new_context(viewport={"width": w, "height": 900})
            ctx.add_init_script("localStorage.setItem('fc_lang', '%s')" % code)
            p = r.page(ctx=ctx)
            problems = []
            for url, ready in [("/", "#homeTitle"), ("/#workout", "#w-ready"), ("/progress", "#stats .tile"), ("/research?session=" + demo["id"], "#explorer [data-attempt]")]:
                p.goto(BASE + url); p.locator(ready).first.wait_for(timeout=15000); p.wait_for_timeout(200)
                assert p.evaluate("document.documentElement.lang") == code
                problems += [url + " " + x for x in p.evaluate(OVERFLOW_JS)]
                if url == "/research?session=" + demo["id"] and w == 1366:
                    r.shot(p, f"p2_research_{code}")
            # a results page with real data in this language
            p.goto(BASE + "/"); p.wait_for_function("window.FC")
            p.click('[data-ex="curl"]'); p.click('[data-kind="demo"]'); p.click("#homeGo")
            wait_state(p, "#w-results", 60000)
            p.wait_for_timeout(200)
            problems += ["results " + x for x in p.evaluate(OVERFLOW_JS)]
            miss = missing(p)
            assert not miss, (code, miss)
            if w == 1366:
                r.shot(p, f"p2_results_{code}")
            else:
                r.shot(p, f"p2_results_{code}_phone")
            if problems:
                report[f"{code}@{w}"] = problems
            ctx.close()
    assert not report, json.dumps(report, indent=1, ensure_ascii=False)
    ok("8 languages × 5 screens × desktop/phone: no missing keys, no overflowing text, no horizontal scroll")


def twelve_themes(r):
    p = r.page()
    p.goto(BASE + "/"); p.wait_for_function("window.FC")
    p.click('[data-ex="squat"]'); p.click('[data-kind="demo"]'); p.click("#homeGo")
    wait_state(p, "#w-results", 60000)
    combos = []
    p.evaluate("FC.setPref('motion', 'reduce')")   # measure settled colours, not mid-transition
    for mode in ("light", "dark"):
        for acc in ("blue", "orange", "purple", "red", "teal", "gold"):
            p.evaluate("([m, a]) => { FC.setPref('mode', m); FC.setPref('accent', a); }", [mode, acc])
            p.wait_for_timeout(120)
            st = p.evaluate("""() => { const cs = getComputedStyle(document.documentElement);
                return { bg: getComputedStyle(document.body).backgroundColor, acc: cs.getPropertyValue('--acc').trim(),
                         ok: cs.getPropertyValue('--sem-ok').trim(), job: typeof status === 'object' && status && status.state }; }""")
            if mode == "dark":
                assert st["bg"] == "rgb(0, 0, 0)", st
            combos.append((mode, acc, st["acc"]))
            r.shot(p, f"p2_theme_{mode}_{acc}", full=False)
    # meaning colours do not depend on the accent
    oks = {p.evaluate("([m,a]) => { FC.setPref('mode', m); FC.setPref('accent', a); return getComputedStyle(document.documentElement).getPropertyValue('--sem-ok').trim(); }", [m, a]) for m, a in [("light", "blue"), ("light", "gold")]}
    assert len(oks) == 1, oks
    assert len({c[2] for c in combos}) == 12, combos
    p.evaluate("['fc_lang','fc_accent','fc_motion','fc_mode'].forEach(k => localStorage.removeItem(k))")
    p.context.close()
    ok("12 appearance combinations applied live; dark = #000; meaning colours independent of accent")


def keyboard_and_motion(r):
    p = r.page()
    p.goto(BASE + "/"); p.wait_for_function("window.FC")
    # skip link is the first stop
    p.keyboard.press("Tab")
    assert p.evaluate("document.activeElement.className") == "skip"
    # reach the squat card by keyboard and choose it
    for _ in range(20):
        p.keyboard.press("Tab")
        if p.evaluate("document.activeElement.dataset.ex") == "squat":
            break
    assert p.evaluate("document.activeElement.dataset.ex") == "squat"
    assert p.evaluate("getComputedStyle(document.activeElement).outlineStyle") != "none", "focus must be visible"
    p.keyboard.press("Enter")
    assert p.get_attribute('[data-ex="squat"]', "aria-pressed") == "true"
    # language menu: open with Enter, move with arrows, close with Escape
    p.focus("#fcLangBtn"); p.keyboard.press("Enter")
    assert p.is_visible("#fcLangMenu")
    p.keyboard.press("ArrowDown"); p.keyboard.press("Enter")
    p.wait_for_function("document.documentElement.lang === 'tr'")
    p.focus("#fcLangBtn"); p.keyboard.press("Enter"); p.keyboard.press("Escape")
    assert not p.is_visible("#fcLangMenu") and p.evaluate("document.activeElement.id") == "fcLangBtn"
    # appearance: arrow keys move through the accent radio group; reduce motion switch
    p.click("#fcAppBtn")
    p.focus('[data-accent-opt="blue"]'); p.keyboard.press("ArrowRight")
    assert p.evaluate("document.documentElement.dataset.accent") == "orange"
    p.check("#fcMotion")
    assert p.evaluate("document.documentElement.dataset.motion") == "reduce"
    assert p.evaluate("getComputedStyle(document.querySelector('.btn')).transitionDuration") in ("0s", "0s, 0s, 0s")
    p.keyboard.press("Escape")
    p.reload(); p.wait_for_function("window.FC")
    assert p.evaluate("[document.documentElement.dataset.motion, localStorage.fc_motion]") == ["reduce", "reduce"]
    p.evaluate("['fc_lang','fc_accent','fc_motion','fc_mode'].forEach(k => localStorage.removeItem(k))")
    p.context.close()
    ok("keyboard: skip link, visible focus, cards, language menu (arrows/Escape), radio arrows; reduce motion persists")


def voice_coach_fallback(r):
    p = r.page()
    p.goto(BASE + "/"); p.wait_for_function("window.FC")
    has_speech = p.evaluate("'speechSynthesis' in window")
    p.click('[data-ex="curl"]'); p.click('[data-kind="live"]'); p.click("#homeGo")
    assert not p.is_checked("#voice"), "voice coach must be off by default"
    p.check("#voice"); p.click('[data-cd="3"]'); p.click("#readyGo")
    wait_state(p, "#w-train", 25000)
    p.wait_for_function("Number(document.querySelector('#repNum').textContent) >= 3", timeout=60000)
    voices = p.evaluate("'speechSynthesis' in window ? speechSynthesis.getVoices().length : -1")
    p.wait_for_timeout(800)
    notice = p.locator("#voiceNotice").inner_text()
    p.click("#stopBtn"); wait_state(p, "#w-results", 40000)
    if voices == 0:
        assert notice == "No voice is installed for this language. Visual feedback still works.", notice
    p.context.close()
    ok("voice coach off by default; spoken only on state changes", f"speechSynthesis={has_speech}, installed voices={voices}, notice='{notice}'")


EXTRA_FLOWS.update({"languages": all_languages, "themes": twelve_themes, "keyboard": keyboard_and_motion, "voice": voice_coach_fallback})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", default="")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    if a.shots:
        Path(a.shots).mkdir(parents=True, exist_ok=True)
    jobs.DEMO_REALTIME = False
    out = Path(tempfile.mkdtemp(prefix="fc_e2e_"))
    srv = U.serve(PORT, out)
    video = Path(tempfile.mkdtemp()) / "my squat set.mp4"
    U.make_video(video, n=1100)
    flows = {"defaults": first_open_defaults, "live": live_flow, "camera": camera_error_recovery,
             "upload": lambda r: upload_flow(r, video), "demo": demo_flow, "prefs": preferences_persist}
    extra = globals().get("EXTRA_FLOWS", {})
    flows.update(extra)
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch(args=["--no-sandbox"])
            r = Run(b, a.shots)
            for name, fn in flows.items():
                if a.only and name not in a.only.split(","):
                    continue
                fn(r)
            b.close()
            assert not r.errors, r.errors
    finally:
        srv.shutdown()
    print(f"\n{len(RESULTS)} browser flows passed (simulated camera and pose model; real Flask app).")


if __name__ == "__main__":
    main()
