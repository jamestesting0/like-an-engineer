"""The map's layout (web-app.md, How it works): measured under node on fixed and 300 random graphs by
tests/map_layout.mjs, with its own geometry checks (no box crowding, no line through a box, no lines running along
each other, no label touching anything but its own line, few bends and crossings, the same picture every time), and
the levels of a large map as the page builds them."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest


def test_every_map_level_is_laid_out_without_overlaps_and_with_few_bends_and_crossings(tmp_path):
    """Also a large map's levels (tests/synthetic_map.py, the shape real projects reach): each readable whole at 85 % or
    more on a 1440 × 900 window's canvas, drawn as a graph or, when no drawing fits, in focus mode."""
    if not shutil.which("node"):
        pytest.skip("node isn't installed")
    from synthetic_map import comps
    large = tmp_path / "large-map.json"
    large.write_text(json.dumps(comps()), encoding="utf-8")
    script = Path(__file__).parent / "map_layout.mjs"
    run = subprocess.run(["node", str(script), str(large)], capture_output=True, text=True, timeout=600, encoding="utf-8")
    report = json.loads(run.stdout) if run.stdout.strip().startswith("{") else None
    assert report is not None, run.stdout + run.stderr
    print(json.dumps({"fixtures": report["fixtures"], "random": report["random"], "large": report["large"]}, indent=1))
    assert not report["failures"], json.dumps(report["failures"], indent=1)
    assert run.returncode == 0, run.stderr
