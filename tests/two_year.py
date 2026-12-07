"""A project two years in, the profile `web-app.md` §12 designs for, generated the same way every time: 40 features with
450 requirements (one feature with 60), 2,000 pieces of work over two years, each saved by its own commit, 50 of them
releases with their tags, 300 decisions (60 without a reason, 30 replaced), 130 client notes, and the 79-part map of
synthetic_map.py. Used by test_scale.py to hold LAE to its performance budgets (`engineering.md`).

    python tests/two_year.py /tmp/two-years    writes it into a new folder there
"""

from __future__ import annotations

import subprocess
import sys
from datetime import datetime, timedelta, timezone
from itertools import product
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import synthetic_map  # noqa: E402

from lae.records import Doc  # noqa: E402
from lae.store import DECISION_SECTIONS, FEATURE_SECTIONS, LOG_SECTIONS, SOURCE_SECTIONS  # noqa: E402

START = datetime(2024, 12, 2, 9, 0, tzinfo=timezone(timedelta(hours=1)))
DAYS = 730
FEATURES, LOGS, RELEASE_EVERY, DECISIONS, UNKNOWN, REPLACED, NOTES = 40, 2000, 40, 300, 60, 30, 130
CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
TYPES = ["feature", "bug-fix", "quality-of-life", "refactor", "docs-and-tests", "performance", "operations"]
STAGES = ["done"] * 15 + ["building"] * 13 + ["planned"] * 4 + ["defining"] * 4 + ["idea"] * 2 + ["paused", "dropped"]


def code(n: int) -> str:
    return "".join(CROCKFORD[(n // 32 ** k) % 32] for k in range(3, -1, -1))


def dated(prefix: str, when: datetime, n: int) -> str:
    return f"{prefix}-{when:%y%m%d}-{code(n)}"


def at(fraction: float) -> datetime:
    return START + timedelta(days=DAYS * fraction)


def iso(when: datetime) -> str:
    return when.isoformat(timespec="seconds")


def features(lae: Path) -> list[tuple[str, str, list[str]]]:
    """(slug, key, requirement ids) for each feature, written to the records."""
    out = []
    keys = ["".join(p) for p in product("ABCDEFGHJKLMNPRSTW", repeat=2)][:FEATURES]
    for i, key in enumerate(keys):
        slug = f"feature-{key.lower()}"
        n = 60 if i == 0 else 10
        reqs = [f"{key}-{j}" for j in range(1, n + 1)]
        blocks = "".join(f"### {r} · Customers can do thing {j} of feature {key}\n- agreement: agreed\n- priority: must\n"
                         f"- source: agent\n- check:\n    1. Open the page.\n    2. See thing {j} work.\n"
                         for j, r in enumerate(reqs, 1))
        doc = Doc(lae / "features" / slug / "feature.md",
                  {"kind": "feature", "key": key, "title": f"Feature {key}", "summary": f"What feature {key} lets customers do.",
                   "stage": STAGES[i], "priority": "must", "for": [], "parts": [], "sources": [], "created": iso(at(i / FEATURES / 2))},
                  [line for h in FEATURE_SECTIONS
                   for line in ([f"## {h}", *blocks.splitlines(), ""] if h == "What it should do" else [f"## {h}", ""])])
        doc.save()
        out.append((slug, key, reqs))
    return out


def decisions(lae: Path) -> None:
    for i in range(DECISIONS):
        when = at(i / DECISIONS)
        did = dated("DEC", when, i)
        replaced = i < REPLACED
        reason = {"origin": "unknown"} if i % (DECISIONS // UNKNOWN) == 0 else {"origin": "given", "by": "agent", "at": iso(when)}
        meta = {"id": did, "kind": "decision", "status": "replaced" if replaced else "accepted", "decided_by": "agent",
                "decided_at": iso(when), "reason": reason, "summary": f"Choice number {i} about how the shop works.",
                "for_you": "", "features": [], "parts": [], "sessions": [], "replaces": [],
                "replaced_by": [dated("DEC", at((i + REPLACED) / DECISIONS), i + REPLACED)] if replaced else [],
                "title": f"Decision {i}"}
        doc = Doc(lae / "decisions" / f"{did}-decision-{i}.md", meta, [line for h in DECISION_SECTIONS for line in (f"## {h}", "")])
        if reason["origin"] == "given":
            doc.set_section("Why", f"Reason {i}.")
        doc.save()


def notes(lae: Path) -> None:
    for i in range(NOTES):
        when = at(i / NOTES)
        sid = dated("SRC", when, i)
        meta = {"id": sid, "kind": "source", "type": ["call", "email", "chat"][i % 3], "at": iso(when), "people": ["owner"],
                "summary": f"What the client asked for in note {i}.", "features": [], "raw": "local", "title": f"Client note {i}"}
        doc = Doc(lae / "sources" / f"{sid}-client-note-{i}.md", meta, [line for h in SOURCE_SECTIONS for line in (f"## {h}", "")])
        doc.set_section("What was said", f'- "Please add thing {i}." (client)')
        doc.save()


def work(root: Path, feats: list[tuple[str, str, list[str]]]) -> None:
    """2,000 pieces of work, each its own commit carrying LAE's trailers (as `lae checkpoint` writes them), in one
    `git fast-import` stream: a commit per entry through git itself would take minutes."""
    built = [(slug, r) for slug, _key, reqs in feats[:28] for r in reqs]  # the done and building features' requirements
    stream, tags = [], []
    for i in range(LOGS):
        when = at(i / LOGS)
        lid = dated("LOG", when, i)
        release = i % RELEASE_EVERY == RELEASE_EVERY - 1
        slug, req = built[i % len(built)]
        delivers = [] if release or i >= len(built) else [req]
        tag = f"v{i // RELEASE_EVERY + 1}.0.0"
        meta = {"id": lid, "kind": "log", "type": ["release"] if release else [TYPES[i % len(TYPES)]], "outcome": "done",
                "origin": "work", "summary": f"Piece of work {i}.", "features": [] if release else [slug], "delivers": delivers,
                "checked": [], "evidence": [], "steps": [], "decisions": [], "parts": [], "sessions": [], "started": iso(when),
                "title": f"Release {tag}" if release else f"Work {i}"}
        if release:
            meta["release"] = {"place": "live", "tag": tag, "verified": None, "follows": None}
        doc = Doc(Path(f".lae/log/{when:%Y-%m}/{lid}-work-{i}.md"), meta, [line for h in LOG_SECTIONS for line in (f"## {h}", "")])
        doc.set_section("What changed", f"Changed thing {i}.")
        record = doc.text().encode()
        src = f"src/{slug}.py".encode() if not release else b""
        trailers = f"LAE-Log: {lid}" + (f"\nLAE-Delivers: {', '.join(delivers)}" if delivers else "")
        msg = f"{meta['title']}\n\n{trailers}\n".encode()
        stamp = f"{int(when.timestamp())} +0100".encode()
        stream += [b"commit refs/heads/main\n", f"mark :{i + 1}\n".encode(),
                   b"author Sam <sam@example.com> " + stamp + b"\n", b"committer Sam <sam@example.com> " + stamp + b"\n",
                   f"data {len(msg)}\n".encode(), msg]
        if i == 0:
            stream.append(b"from refs/heads/main^0\n")
        stream += [f"M 100644 inline {doc.path.as_posix()}\n".encode(), f"data {len(record)}\n".encode(), record, b"\n"]
        if src:
            body = f"# {slug}, change {i}\n".encode()
            stream += [b"M 100644 inline " + src + b"\n", f"data {len(body)}\n".encode(), body, b"\n"]
        if release:
            tags.append((tag, i + 1))
    for tag, mark in tags:
        stream += [f"reset refs/tags/{tag}\n".encode(), f"from :{mark}\n\n".encode()]
    subprocess.run(["git", "fast-import", "--quiet"], cwd=root, input=b"".join(stream), check=True)
    subprocess.run(["git", "reset", "-q", "--hard", "main"], cwd=root, check=True)


def build(target: Path) -> Path:
    synthetic_map.build(target)
    lae = target / ".lae"
    feats = features(lae)
    decisions(lae)
    notes(lae)
    subprocess.run(["git", "add", "-A"], cwd=target, check=True)
    subprocess.run(["git", "commit", "-qm", "LAE: features, decisions and client notes\n\nLAE-Record: two-year profile"],
                   cwd=target, check=True)
    work(target, feats)
    return target


if __name__ == "__main__":
    print(build(Path(sys.argv[1])))
