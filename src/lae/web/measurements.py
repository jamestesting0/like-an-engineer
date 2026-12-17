"""Read local, opt-in measurement receipts. Viewing one never runs a benchmark or contacts a host."""

from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

MAX_BYTES = 2_000_000
SLUG = r"[a-z0-9][a-z0-9-]{0,62}"
REVISION = r"[0-9a-f]{40}"
# A comparison needs the same quantity, workload, method and result. A → B → A is three runs, not two.
MATCH = {"environment": "machine or runtime", "workload": "workload", "method": "measurement method",
         "output": "output contract", "unit": "unit", "direction": "metric direction"}


def _text(x, pattern=None):
    if not isinstance(x, str) or not x.strip() or len(x) > 512 or (pattern and not re.fullmatch(pattern, x)):
        raise ValueError("Invalid text")
    return x


def _time(x):
    value = datetime.fromisoformat(_text(x))
    if value.tzinfo is None:
        raise ValueError("Date needs a time zone")
    return value


def _point(raw, kind):
    samples = raw["samples"]
    if (not isinstance(samples, list) or not 1 <= len(samples) <= 5000 or
            not all(type(v) in (float, int) and 0 <= v < 1e15 and math.isfinite(v) for v in samples)):
        raise ValueError("Expected finite non-negative samples")
    point = {k: _text(raw[k]) for k in (*MATCH, "change")}
    for field in ("at", "measured"):
        point[field] = _time(raw[field]).astimezone(timezone.utc).isoformat()
    point["revision"] = _text(raw["revision"], REVISION)
    _text(point["direction"], r"lower|higher")
    if kind == "benchmark":
        _text(point["output"], r"[a-f0-9]{64}")
    if "pairing" in raw:
        if kind != "benchmark":
            raise ValueError("Only benchmark rounds may be paired")
        point["pairing"] = _text(raw["pairing"], SLUG)
    return dict(point, samples=samples, median=median(samples))


def _series(raw):
    kind = _text(raw["kind"], "benchmark|production")
    if not isinstance(raw["points"], list) or not 1 <= len(raw["points"]) <= 500:
        raise ValueError("Expected a sequence of measurements")
    points = [_point(p, kind) for p in raw["points"]]
    points.sort(key=lambda p: (_time(p["at"]), _time(p["measured"])))
    instants = {(_time(p["at"]), _time(p["measured"])) for p in points}
    if len(instants) != len(points):
        raise ValueError("Ambiguous observation order")
    for i, p in enumerate(points):
        p["key"] = hashlib.sha256(f"{p['revision']} {p['at']} {p['measured']}".encode()).hexdigest()[:16]
        p["reset"] = [reason for key, reason in MATCH.items() if i and p[key] != points[i - 1][key]]
        # Equal array lengths alone are not evidence of paired runs. Require an explicit run
        # identifier, equal-length rounds, adjacent comparable points and the same result.
        if i and not p["reset"] and p.get("pairing") and p["pairing"] == points[i-1].get("pairing"):
            previous = points[i-1]["samples"]
            if len(previous) != len(p["samples"]):
                raise ValueError("Unmatched benchmark rounds")
            pairs = list(zip(p["samples"], previous))
            p["paired"] = {"lower": sum(a < b for a, b in pairs), "higher": sum(a > b for a, b in pairs)}
    return {"id": _text(raw["id"], SLUG), "name": _text(raw["name"]), "kind": kind, "points": points}


def measurements(local: Path) -> dict:
    """One local file, not tracked, optional on all existing projects. Reject a bad file as a unit:
    removing just its offending row would let two observations compare across an unknown gap."""
    path = local / "measurements.json"
    try:
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError("Not a regular local file")
        with path.open("rb") as f:
            data = f.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError("Too large")
        raw = json.loads(data)
        if type(raw["schema"]) is not int or raw["schema"] != 1 or not isinstance(raw["series"], list) or len(raw["series"]) > 64:
            raise ValueError("Unsupported format")
        series = [_series(item) for item in raw["series"]]
        if len({s["id"] for s in series}) != len(series):
            raise ValueError("Duplicate series")
        result = {"series": series}
        if "github" in raw:
            result["github"] = {"repo": _text(raw["github"]["repo"], r"[A-Za-z0-9_-]+/[A-Za-z0-9_-][A-Za-z0-9_.-]*"),
                                "revision": _text(raw["github"]["revision"], REVISION)}
        return result
    except FileNotFoundError:
        return {}
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError, OSError):
        return {"error": "Couldn’t read measurements.json. Check the local file before comparing results."}
