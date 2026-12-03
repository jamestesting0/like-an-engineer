"""The map's layout (web-app.md, How it works): measured under node on fixed and 300 random graphs by
tests/map_layout.mjs, with its own geometry checks (no box crowding, no line through a box, no lines running along
each other, no label touching anything but its own line, few bends and crossings, the same picture every time)."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest


def test_every_map_level_is_laid_out_without_overlaps_and_with_few_bends_and_crossings():
    if not shutil.which("node"):
        pytest.skip("node isn't installed")
    script = Path(__file__).parent / "map_layout.mjs"
    run = subprocess.run(["node", str(script)], capture_output=True, text=True, timeout=600, encoding="utf-8")
    report = json.loads(run.stdout) if run.stdout.strip().startswith("{") else None
    assert report is not None, run.stdout + run.stderr
    print(json.dumps({"fixtures": report["fixtures"], "random": report["random"]}, indent=1))
    assert not report["failures"], json.dumps(report["failures"], indent=1)
    assert run.returncode == 0, run.stderr
