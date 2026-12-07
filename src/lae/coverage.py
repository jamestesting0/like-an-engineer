"""What LAE has accounted for since it joined the project (harness.md §8).

The report is computed from git and from the hosts' own session files, not from what an agent chose to write down,
so a gap can't hide: every conversation on this computer, every commit, every unsaved change, every tracked file and
every saved piece of code work is either accounted for or listed.
"""

from __future__ import annotations

import re
import time
from pathlib import Path

from . import gitops, sessions
from .paths import read_jsonl
from .store import Store

RUNNING_S = 30 * 60   # a transcript written to in the last half hour belongs to a conversation still going on


def joined(root: Path) -> gitops.Commit | None:
    """The commit where LAE's records begin: the first one that added `.lae/`."""
    return next((c for c in reversed(gitops.history(root)) if any(f.startswith(".lae/") for f in c.files)), None)


def written_up_commits(store: Store, among: list | None = None) -> set[str]:
    """Commits a log entry names, alone or as a range `a..b` (both ends included), as history entries do. With
    `among` (the commits in question), only their names are looked for: two years in, asking git about every
    hex-looking word in 2,000 entries took a tenth of the session-start digest."""
    root, text = store.p.root, " ".join(d.path.read_text(encoding="utf-8") for d in store.log)
    shas = set()
    if among is not None:
        prefixes = sorted({c.sha[:7] for c in among})
        words = re.findall(r"\b(?:%s)[0-9a-f]{0,33}\b" % "|".join(prefixes), text) if prefixes else []
        named = {w: (c.sha, "") for w in words for c in among if c.sha.startswith(w)}
    else:
        named = gitops.known_commits(root, re.findall(r"\b[0-9a-f]{7,40}\b", text))  # one git run for them all
    for a, b in re.findall(r"\b([0-9a-f]{7,40})\.\.([0-9a-f]{7,40})\b", text) if ".." in text else []:
        listed = gitops.git(root, "rev-list", f"{a}..{b}", check=False, steady="refs").split()
        shas.update(listed)
        if listed and a in named:
            shas.add(named[a][0])
    return shas | {full for full, _when in named.values()}


def conversations(store: Store, since: float) -> dict[str, list[dict]]:
    """Every agent session for this project since `since`, from the hooks' queue and from the hosts' own files
    (a host without LAE's hooks, or a session from before they were set up, is still found)."""
    queue: dict[str, list[str]] = {}
    branch: dict[str, str] = {}
    host: dict[str, str] = {}
    for e in read_jsonl(store.p.local / "sessions.jsonl"):
        if e.get("session_id"):
            queue.setdefault(e["session_id"], []).append(e.get("event") or "")
            if e.get("branch"):
                branch[e["session_id"]] = e["branch"]
            if e.get("host"):
                host[e["session_id"]] = e["host"]
    found = {s["session_id"]: s for s in sessions.list_project(store.p.root) if s["modified"] >= since}
    for sid in queue:
        found.setdefault(sid, {"session_id": sid, "host": host.get(sid, ""), "path": "", "modified": since})
    cited = {str(x).split(":")[-1] for d in store.log for x in (d.meta.get("sessions") or [])}
    out: dict[str, list[dict]] = {"recorded": [], "talk": [], "running": [], "open": []}
    now = time.time()
    for sid, s in found.items():
        s["branch"] = branch.get(sid)
        events = queue.get(sid, [])
        ends = [i for i, e in enumerate(events) if e == "ended"]
        marks = [(i, e) for i, e in enumerate(events) if e in ("recorded", "skipped")]
        path = Path(s.get("path") or "")
        if sid in cited or (marks and (not ends or marks[-1][0] > ends[-1]) and marks[-1][1] == "recorded"):
            out["recorded"].append(s)
        elif marks and (not ends or marks[-1][0] > ends[-1]):
            out["talk"].append(s)  # marked skipped: nothing to write up
        elif path.is_file() and now - path.stat().st_mtime < RUNNING_S and (not ends or events[-1] == "started") \
                and not finished(s.get("host") or "", path):
            out["running"].append(s)
        elif events and events[-1] == "started" and not path.is_file():
            # Just started: the host writes the transcript after the start hook has run. (One that crashed before
            # writing anything gets its `ended` when the next session starts.)
            out["running"].append(s)
        elif path.is_file() and not sessions.edited_files(s.get("host") or "", path):
            out["talk"].append(s)
        elif not path.is_file() and (copy := store.p.local / "sessions" / f"{sid}.txt").is_file() and \
                not sessions.edited_in_copy(copy.read_text(encoding="utf-8", errors="replace")):
            out["talk"].append(s)  # the host deleted it; LAE's copy, kept at its end, shows it only talked
        else:
            s["gone"] = not path.is_file() and not (store.p.local / "sessions" / f"{sid}.txt").is_file()
            out["open"].append(s)
    return out


def finished(host: str, path: Path) -> bool:
    """Whether the host's own file says the session is over (Codex ends a run with `task_complete`)."""
    if host != "codex":
        return False
    with path.open("rb") as f:
        f.seek(max(0, path.stat().st_size - 4096))
        tail = f.read().decode("utf-8", "replace")
    last = [line for line in tail.splitlines() if '"event_msg"' in line]
    return bool(last) and '"task_complete"' in last[-1]


def report(store: Store) -> dict:
    root = store.p.root
    current = gitops.git(root, "branch", "--show-current", check=False, steady="head").strip()
    start = joined(root)
    since = start.time.timestamp() if start else 0.0
    commits, full = [], gitops.history(root)
    for c in full:
        commits.append(c)
        if start and c.sha == start.sha:
            break
    from .adopt import LAE_TRAILERS
    from .workflows import own_commit, own_paths
    installed = own_paths(store)
    by_lae = [c for c in commits if any(c.trailers(t) for t in LAE_TRAILERS) or (start and c.sha == start.sha)
              or own_commit(store, c, installed)]
    lae_made = {c.sha for c in by_lae}
    others = [c for c in commits if c.sha not in lae_made and not all(f.startswith(".lae/") for f in c.files)]
    named = written_up_commits(store, others) if others else set()
    status = gitops.git(root, "status", "--porcelain", "--untracked-files=all", check=False).splitlines()
    changed = {line[3:].split(" -> ")[-1].strip('"') for line in status if line[3:]}
    unsaved = sorted(f for f in changed if not f.startswith(".lae/") and not gitops.generated(f))
    unsaved_records = sorted(f for f in changed if f.startswith(".lae/"))
    from .mapping import coverage
    tracked = [f for f in gitops.tracked_files(root) if not f.startswith((".lae/", ".git"))]
    unmapped = coverage(store)
    no_requirement = []
    for d in store.log:
        m = d.meta
        if m.get("outcome") not in ("done", "partial") or m.get("delivers") or m.get("origin") == "history" \
                or set(m.get("type") or []) & {"undo", "release"}:
            continue
        c = gitops.checkpoint_of(root, m["id"], store.p.rel(d.path), full)
        if c and any(not f.startswith(".lae/") for f in c.files):
            no_requirement.append({"id": m["id"], "title": m.get("title")})
    return {"since": start.time.isoformat() if start else None,
            "conversations": conversations(store, since),
            "commits": {"total": len(commits), "by_lae": len(by_lae),
                        "written_up": [c for c in others if c.sha in named],
                        "not_written_up": [c for c in others if c.sha not in named]},
            "unsaved": unsaved, "unsaved_records": unsaved_records, "files": len(tracked),
            # Every tracked file outside .lae/ (`files` above also leaves out .github/ and the like).
            "tracked": len([f for f in gitops.tracked_files(root) if not f.startswith(".lae/")]), "unmapped": unmapped, "no_requirement": no_requirement,
            "branch": current}


def gaps(r: dict) -> int:
    return (len(r["conversations"]["open"]) + len(r["commits"]["not_written_up"]) + len(r["unsaved"])
            + len(r["unmapped"]) + len(r["no_requirement"]))


def text(r: dict) -> str:
    from .views import plural
    conv, com = r["conversations"], r["commits"]
    n_conv = sum(len(v) for v in conv.values())
    lines = [f"What LAE has accounted for since it joined{' (' + r['since'][:10] + ')' if r['since'] else ''}:"]
    lines.append(f"  Conversations  {plural(n_conv, 'session')} on this computer: {len(conv['recorded'])} written up, "
                 f"{len(conv['talk'])} with nothing to write up, {len(conv['running'])} in progress, "
                 f"{len(conv['open'])} not written up")
    lines.append(f"  Changes        {plural(com['total'], 'commit')}: {com['by_lae']} saved by LAE, "
                 f"{len(com['written_up'])} made outside LAE and written up, {len(com['not_written_up'])} not written up")
    lines.append(f"  Unsaved work   {plural(len(r['unsaved']), 'file') if r['unsaved'] else 'none'}")
    lines.append(f"  Code           {max(0, r['files'] - len(r['unmapped']))} of {r['files']} files belong to a part of the map"
                 + (f"; {len(r['unmapped'])} not added to git yet or in no part" if len(r['unmapped']) > r['files'] else ""))
    lines.append(f"  Work           " + (f"{plural(len(r['no_requirement']), 'saved piece', 'saved pieces')} of code work deliver no requirement"
                                       if r["no_requirement"] else "every saved piece of code work delivers a requirement"))
    if not gaps(r):
        lines.append("Nothing is unaccounted for.")
        return "\n".join(lines)
    lines.append("To account for:")
    for s in conv["open"]:
        elsewhere = f" (it ended on branch {s['branch']}; its write-up may be there)" if s.get("branch") and s["branch"] != r["branch"] else ""
        if s.get("gone"):
            lines.append(f"  - session {s.get('host') or 'unknown host'}:{s['session_id']} isn't linked to a write-up, and the coding app "
                         "has deleted it with no copy kept: ask the owner what it was for, then `lae session mark <id> recorded "
                         "--records <LOG-ID>`, or `skipped`")
            continue
        lines.append(f"  - session {s.get('host') or 'unknown host'}:{s['session_id']} changed files and isn't linked to a write-up{elsewhere}: "
                     "`lae session show <id> --condensed`, then `lae session mark <id> recorded --records <LOG-ID>` or a new log entry")
    for c in com["not_written_up"]:
        lines.append(f"  - commit {c.sha[:7]} {c.subject!r} was made outside LAE (write it up: `lae history outside`)")
    if r["unsaved"]:
        lines.append(f"  - unsaved: {', '.join(r['unsaved'][:8])}{' …' if len(r['unsaved']) > 8 else ''} (finish and checkpoint, or set aside)")
    if r["unmapped"]:
        lines.append(f"  - not on the map: {', '.join(r['unmapped'][:8])}{' …' if len(r['unmapped']) > 8 else ''} "
                     "(add to a part's `paths:` or to `map.ignore`)")
    for w in r["no_requirement"]:
        lines.append(f"  - {w['id']} {w['title']!r} changed code but delivers no requirement (fine for a tidy-up; a request needs its requirements)")
    return "\n".join(lines)
