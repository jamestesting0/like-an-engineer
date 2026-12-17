"""The local review app only compares receipts whose workload and meaning still match."""
import json

import pytest

from lae.web.measurements import MAX_BYTES, measurements


def point(hour, **edits):
    return {
        "at": f"2026-03-01T{hour:02d}:00:00+01:00",
        "measured": "2026-03-05T05:10:00Z",
        "revision": str(hour) * 40,
        "change": "Loaded records once",
        "workload": "Large project",
        "environment": "Reader machine",
        "method": "Warm runs",
        "unit": "ms",
        "direction": "lower",
        "output": "a" * 64,
        "samples": [9, 8, 11, 12],
        **edits,
    }


def series(*points):
    return {"id": "session", "name": "Session start", "kind": "benchmark", "points": list(points)}


def read(root, *items, schema=1, **rest):
    path = root / "measurements.json"
    path.write_text(json.dumps({"schema": schema, "series": list(items), **rest}))
    return measurements(root)


def test_matching_counts_do_not_imply_paired_observations(tmp_path):
    a = point(1, pairing="warm-1")
    b = point(2, samples=[8, 8, 10, 15])
    c = dict(b, pairing="warm-1")
    for right in (b, dict(c, pairing="warm-2"), dict(c, output="b" * 64)):
        assert "paired" not in read(tmp_path, series(a, right))["series"][0]["points"][1]
    result = read(tmp_path, series(c, a))["series"][0]["points"]
    assert result[1]["paired"] == {"lower": 2, "higher": 1}
    assert "error" in read(tmp_path, series(a, dict(c, samples=[1])))
    assert "error" in read(tmp_path, dict(series(a, c), kind="production"))


def test_absent_or_invalid_local_receipt_is_not_evidence(tmp_path):
    assert measurements(tmp_path) == {}
    path = tmp_path / "measurements.json"
    for payload in (b"{}", b"bad", b"\xff", b" " * MAX_BYTES + b"{}"):
        path.write_bytes(payload)
        assert list(measurements(tmp_path)) == ["error"]
    path.unlink()
    path.mkdir()
    assert "error" in measurements(tmp_path)


def test_sort_instants_and_compute_median_without_keeping_unrelated_fields(tmp_path):
    gh = {"repo": "example/example.app", "revision": "b" * 40}
    doc = read(tmp_path, series(point(2), point(1, at="20260301T000001Z", note="not a field")), github=gh)
    points = doc["series"][0]["points"]
    assert doc["github"] == gh
    assert points[0]["at"] == "2026-03-01T00:00:01+00:00"
    assert "note" not in points[0]
    assert [p["median"] for p in points] == [10, 10]
    assert not points[1]["reset"]
    # Permuting the input file must not invalidate shared deep links.
    keys = [p["key"] for p in points]
    again = read(tmp_path, series(point(1, at="2026-03-01T00:00:01+00:00"), point(2)))
    assert keys == [p["key"] for p in again["series"][0]["points"]]


@pytest.mark.parametrize("change", [
    {"method": "Cold run"}, {"output": "b" * 64}, {"workload": "Small project"},
    {"unit": "s"}, {"direction": "higher"}, {"environment": "Different host"},
])
def test_switching_back_does_not_bridge_an_incomparable_run(tmp_path, change):
    result = read(tmp_path, series(point(1), point(2, **change), point(3), point(4, samples=[0])))
    pts = result["series"][0]["points"]
    assert [bool(p["reset"]) for p in pts] == [False, True, True, False]
    assert pts[1]["reset"] == pts[2]["reset"]
    assert pts[-1]["median"] == 0


@pytest.mark.parametrize("invalid", [
    {"samples": []}, {"samples": [False]}, {"samples": [float("nan")]}, {"samples": [-1]},
    {"samples": [float("inf")]}, {"samples": [1] * 5001}, {"at": "2026-03-01"},
    {"measured": "2026-03-01 02:03"}, {"output": "not a digest"}, {"revision": "main"},
    {"change": " "}, {"method": None}, {"direction": "sideways"},
])
def test_bad_row_cannot_create_a_false_comparison_by_being_dropped(tmp_path, invalid):
    doc = read(tmp_path, series(point(1), point(2, **invalid), point(3)))
    assert list(doc) == ["error"]


def test_reject_ambiguous_revision_order_or_invalid_links(tmp_path):
    same = point(2, at="2026-03-01T00:00:00+00:00")
    assert "error" in read(tmp_path, series(point(1), same))
    assert "error" in read(tmp_path, series(point(1)), series(point(2)))
    assert "error" in read(tmp_path, series(point(1)), github={"repo": "a/../b", "revision": "1" * 40})
    for schema in (True, 1.0, 0):
        assert "error" in read(tmp_path, series(point(1)), schema=schema)


def test_production_and_local_benchmarks_never_share_a_line(tmp_path):
    live = dict(series(point(1, output="HTTP 200")), id="production-latency", kind="production")
    result = read(tmp_path, series(point(1)), live)["series"]
    assert [s["kind"] for s in result] == ["benchmark", "production"]
    assert all(len(s["points"]) == 1 and not s["points"][0]["reset"] for s in result)
