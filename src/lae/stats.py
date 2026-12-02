"""`lae stats`: the success measures LAE can count itself (product.md §4, roadmap Phase 2 gates)."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from . import sessions
from .paths import read_jsonl
from .status import Engine
from .store import Store
from .views import pending_sessions


def _p95(values: list[int]) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(0.95 * (len(ordered) - 1)))]


def stats(store: Store, since: str | None = None) -> dict:
    local = store.p.local
    events = [e for e in read_jsonl(local / "sessions.jsonl") if not since or str(e.get("time", "")) >= since]
    ended = {s["session_id"]: s for s in pending_sessions(events, store)}
    all_ended = {e["session_id"]: e for e in events if e.get("event") == "ended" and e.get("session_id")}
    logged = {sid for d in store.log for sid in (d.meta.get("sessions") or [])}
    marked = {e["session_id"]: e["event"] for e in events if e.get("event") in ("recorded", "skipped")}

    changed, recorded = 0, 0
    for sid, s in all_ended.items():
        transcript = Path(s.get("transcript_path") or "")
        # A session that edited no files has nothing to record, so it doesn't count either way.
        if transcript.is_file() and not sessions.edited_files(s.get("host", ""), transcript):
            continue
        changed += 1
        if sid in logged or f"{s.get('host')}:{sid}" in logged or marked.get(sid) == "recorded":
            recorded += 1

    timings: dict[str, list[int]] = {}
    for row in read_jsonl(local / "stats.jsonl"):
        if not since or str(row.get("time", "")) >= since:
            timings.setdefault(row["hook"], []).append(row["ms"])

    engine = Engine(store)
    proof = Counter(engine.status(f, r).key for f, r in store.all_reqs())
    questions = Counter(q.get("for") or "unknown" for f in store.features for q in f.questions())
    errors_log = local / "hook-errors.log"
    return {
        "sessions_with_changes": changed,
        "sessions_recorded": recorded,
        "recorded_share": f"{round(100 * recorded / changed)} %" if changed else "n/a",
        "sessions_waiting": len(ended),
        "ended_unexpectedly": sum(1 for s in all_ended.values() if s.get("unexpected")),
        "hook_p95_ms": {hook: _p95(ms) for hook, ms in timings.items()},
        "hook_errors": len(errors_log.read_text(encoding="utf-8").splitlines()) if errors_log.is_file() else 0,
        "requirements_by_status": dict(proof.most_common()),
        "questions_by_audience": dict(questions.most_common()),
    }
