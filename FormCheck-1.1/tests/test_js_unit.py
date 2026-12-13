"""Runs the browser-logic unit tests (tests/js/*.test.mjs) with Node, if Node is installed.

They load the real fc-core.js, fc-progress.js and fc-analysis.js; see the file header.
Skipped, not failed, on machines without Node (Node is not needed to run FormCheck).
"""
import shutil
import subprocess
from pathlib import Path

import pytest

JS = Path(__file__).parent / "js"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not installed")
def test_browser_logic_units():
    files = sorted(str(p) for p in JS.glob("*.test.mjs"))
    assert files
    r = subprocess.run(["node", "--test", *files], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout[-4000:] + r.stderr[-2000:]
    assert "# fail 0" in r.stdout
