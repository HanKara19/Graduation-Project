"""Quick Chromium smoke test of the FormCheck web app (requires playwright + Chromium).

v1.0 replaces the v0.9 smoke test, which drove the old single-page DOM
(renderV06, #attemptExplorer inside a collapsed panel) and already failed on
v0.9.1. The new pages load shared files from /static, so they are exercised
against the real Flask app with a simulated camera and pose model.

    python tools/browser_smoke.py          # first open, demo results, research page
    python tools/browser_e2e.py            # every flow (live, camera error, upload, demo,
                                           # recording, progress, research, 8 languages,
                                           # 12 themes, keyboard, voice)
"""
import subprocess
import sys
from pathlib import Path

if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    sys.exit(subprocess.call([sys.executable, str(here / "browser_e2e.py"), "--only", "defaults,demo,research"]))
