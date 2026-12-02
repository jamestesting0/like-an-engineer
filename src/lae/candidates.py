"""`lae workflows candidates` (workflows.md §2, "Noticing jobs in the history"): jobs that recur in this project's
history, counted without a model, for the agent to judge.

It reads, on this computer only, this project's coding-app sessions (the owner's own messages, with what the app
injected removed, and the commands the agent ran with whether they worked), the work log and its receipts, and git
history. It reads only periods when recording was on, only as far back as adoption read, and leaves out skipped,
cut-off, still-running and unclearly-authored sessions. The report holds job keys, counts, command shapes, file names
and evidence pointers (session and line, commit), never the owner's words; it stays in local state for 90 days and is
never committed.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median

import yaml

from . import gitops, ids, sessions
from .paths import LaeError, git, read_json, read_jsonl, write_json
from .store import Store, listed

FLOOR = {"sessions_with_commands": 10, "owner_messages": 30, "commits": 50}
RECENT_DAYS = 60
KEEP_DAYS = 90
RUNNING_S = 30 * 60
REPORT = "workflow-candidates.json"

# Text a coding app puts in the user's turn that the owner never typed.
INJECTED_TAGS = ("system-reminder", "local-command-stdout", "local-command-stderr", "local-command-caveat", "bash-stdout",
                 "bash-stderr", "user-prompt-submit-hook", "task-notification", "command-message", "environment_context",
                 "user_instructions", "turn_aborted", "ide_selection", "ide_opened_file", "user_shell_command",
                 "post-tool-use-hook", "session-start-hook")
INJECTED_PREFIXES = ("Caveat: The messages below were generated", "This session is being continued from a previous",
                     "[Request interrupted by user", "# AGENTS.md instructions", "Base directory for this skill:",
                     "Stop hook feedback:", "PreToolUse:", "PostToolUse:", "Hook ", "API Error", "<", "LAE · ",
                     "New from the owner (LAE web app)")
OWNER_FLAGS = (None, "user", "human", "keyboard", "typed", "external")

EXPLORE = {"ls", "cat", "head", "tail", "grep", "rg", "find", "wc", "pwd", "echo", "cd", "which", "tree", "less", "file",
           "stat", "du", "df", "ps", "open", "true", "sleep", "sed", "awk", "sort", "uniq", "diff", "jq", "env", "whoami",
           "date", "printf", "xargs", "test", "type", "man", "history", "clear", "mkdir", "touch", "cp", "mv", "chmod"}
GIT_READ = {"status", "log", "diff", "show", "branch", "remote", "rev-parse", "ls-files", "blame", "fetch", "config",
            "describe", "stash", "add", "restore", "checkout", "switch"}
CHECK = re.compile(r"\b(pytest|unittest|jest|vitest|mocha|playwright|ruff|mypy|pyright|eslint|tsc|prettier|flake8|black"
                   r"|clippy|go test|go vet|cargo test|npm (run )?(test|lint|check|typecheck)|pnpm (run )?(test|lint)"
                   r"|yarn (test|lint)|make (test|check|lint)|lae (verify|quality|check))\b")
SAVES = ("git commit", "lae checkpoint")
# Steps nearly every job in a project ends with, so they don't tell one job from another (nor do looking around and the
# project's checks): saving and sharing the work, and LAE's own records.
GENERIC = {"git add", "git commit", "git push", "git pull", "lae verify", "lae log", "lae checkpoint", "lae push"}
# Programs that run a script: the script they run tells the job, not the program.
RUNNERS = {"python", "python3", "node", "bash", "sh", "zsh", "ruby", "perl", "uv run", "deno run", "bun run"}
MULTI = {"run", "exec", "compose", "x", "release", "s3", "-m", "dlx", "workspace"}
VERBS = {"release", "deploy", "publish", "push", "commit", "ship", "upload", "update", "upgrade", "bump", "add", "create",
         "setup", "prepare", "generate", "build", "migrate", "backup", "sync", "send", "report", "export", "import",
         "seed", "reset", "restore", "rebuild", "refresh", "regenerate", "package", "tag", "merge", "rotate", "clean"}
FILLER = {"the", "a", "an", "my", "our", "this", "that", "these", "those", "it", "them", "and", "then", "to", "please",
          "now", "again", "new", "latest", "up", "all", "some", "for", "of", "on", "in", "with", "me", "us", "just", "also"}
CORRECTION = re.compile(r"^\s*(no\b|nope\b|don'?t\b|do not\b|stop\b|wrong\b|that'?s not\b|that is not\b|not like that\b"
                        r"|you forgot\b|i said\b|i told you\b|why did you\b|please don'?t\b|never\b|again\b|you didn'?t\b)", re.I)


@dataclass
class Session:
    ref: str
    host: str
    path: Path
    turns: list = field(default_factory=list)       # (line, text, time)
    commands: list = field(default_factory=list)    # dicts: line, command, ok, time
    edits: list = field(default_factory=list)       # lines of file edits
    times: list = field(default_factory=list)
    cut_off: bool = False
    unclear: bool = False


def _when(value) -> datetime | None:
    try:
        return ids.parse_time(str(value).replace("Z", "+00:00")) if value else None
    except ValueError:
        return None


def _text(content) -> str:
    if isinstance(content, str):
        return content
    return "\n".join(c.get("text", "") for c in content or [] if isinstance(c, dict) and c.get("type") in ("text", "input_text"))


def clean(text: str) -> str:
    """The owner's own words in a user turn: a slash command keeps its name and arguments; blocks and turns the app
    injected (reminders, hook output, command output, compaction summaries, interruptions) are removed."""
    if "<command-name>" in text:
        name = re.search(r"<command-name>(.*?)</command-name>", text, re.S)
        args = re.search(r"<command-args>(.*?)</command-args>", text, re.S)
        return " ".join(x for x in ((name.group(1) if name else ""), (args.group(1) if args else "")) if x).strip()
    shell = re.search(r"<bash-input>(.*?)</bash-input>", text, re.S)
    if shell:
        return "! " + shell.group(1).strip()
    for tag in INJECTED_TAGS:
        text = re.sub(rf"<{tag}\b[^>]*>.*?</{tag}>", "", text, flags=re.S)
    text = text.strip()
    if not text or text.startswith(INJECTED_PREFIXES):
        return ""
    return text


def _shell_command(arguments) -> str:
    data = arguments
    if isinstance(arguments, str):
        try:
            data = json.loads(arguments)
        except ValueError:
            return arguments
    if isinstance(data, dict):
        data = data.get("command") or data.get("cmd") or ""
    if isinstance(data, list):
        if len(data) >= 3 and str(data[0]).split("/")[-1] in ("bash", "sh", "zsh") and data[1] in ("-lc", "-c"):
            return str(data[2])
        return " ".join(str(x) for x in data)
    return str(data or "")


def _exit_ok(output) -> bool | None:
    text = output if isinstance(output, str) else json.dumps(output)
    try:
        data = json.loads(text)
        code = (data.get("metadata") or {}).get("exit_code", data.get("exit_code")) if isinstance(data, dict) else None
        if code is not None:
            return int(code) == 0
    except (ValueError, TypeError):
        pass
    m = re.search(r"(?:Exit code|exit_code|Process exited with code)[\"':\s]*(-?\d+)", text)
    return int(m.group(1)) == 0 if m else None


def read_session(host: str, path: Path, ref: str) -> Session:
    s = Session(ref, host, path)
    results: dict[str, bool] = {}
    pending: dict[str, dict] = {}
    codex_typed = []
    with path.open(encoding="utf-8", errors="replace") as f:
        for line_no, raw in enumerate(f, 1):
            if not raw.strip():
                continue
            try:
                item = json.loads(raw)
            except ValueError:
                s.cut_off = True
                continue
            if not isinstance(item, dict):
                continue
            when = _when(item.get("timestamp") or item.get("time"))
            if when:
                s.times.append(when)
            if host == "claude-code":
                _claude_line(s, item, line_no, when, results, pending)
            elif host == "codex":
                _codex_line(s, item, line_no, when, results, pending, codex_typed)
            else:
                _generic_line(s, item, line_no, when, pending)
    if host == "codex" and codex_typed:
        s.turns = codex_typed  # the app's own record of what was typed; its response items repeat it with context
    for call_id, cmd in pending.items():
        s.commands.append({**cmd, "ok": results.get(call_id)})
    s.commands.sort(key=lambda c: c["line"])
    seen = set()
    s.turns = [t for t in s.turns if not ((t[1], t[2]) in seen or seen.add((t[1], t[2])))]
    return s


def _claude_line(s, item, line_no, when, results, pending):
    if item.get("isSidechain"):
        s.unclear = True  # a subagent's transcript: nobody typed it
        return
    if str(item.get("entrypoint") or "").startswith("sdk"):
        s.unclear = True  # a script ran this session, not a person
    content = (item.get("message") or {}).get("content")
    if item.get("type") == "user":
        if isinstance(content, list) and any(isinstance(c, dict) and c.get("type") == "tool_result" for c in content):
            for c in content:
                if isinstance(c, dict) and c.get("type") == "tool_result":
                    results[c.get("tool_use_id")] = not c.get("is_error")
            return
        if item.get("isMeta") or item.get("isCompactSummary") or item.get("isVisibleInTranscriptOnly"):
            return
        if item.get("userType") not in OWNER_FLAGS or item.get("promptSource") not in OWNER_FLAGS \
                or item.get("turnOrigin") not in OWNER_FLAGS:
            return
        text = clean(_text(content))
        if text:
            s.turns.append((line_no, text, when))
    elif item.get("type") == "assistant":
        for c in content if isinstance(content, list) else []:
            if not isinstance(c, dict) or c.get("type") != "tool_use":
                continue
            if c.get("name") in sessions.EDIT_TOOLS:
                s.edits.append(line_no)
            elif c.get("name") in ("Bash", "shell"):
                pending[c.get("id")] = {"line": line_no, "command": str((c.get("input") or {}).get("command") or ""), "time": when}


def _codex_line(s, item, line_no, when, results, pending, typed):
    payload = item.get("payload") or {}
    kind = payload.get("type")
    if item.get("type") == "session_meta" and str(payload.get("originator") or "").endswith("exec"):
        s.unclear = True  # `codex exec`: a script, not a person
    if item.get("type") == "event_msg" and kind == "user_message":
        text = clean(str(payload.get("message") or ""))
        if text:
            typed.append((line_no, text, when))
    elif item.get("type") == "response_item" and kind == "message" and payload.get("role") == "user":
        text = clean(_text(payload.get("content")))
        if text:
            s.turns.append((line_no, text, when))
    elif kind in ("function_call", "local_shell_call", "custom_tool_call"):
        args = payload.get("arguments") or payload.get("input") or (payload.get("action") or {})
        command = _shell_command(args)
        if payload.get("name") == "apply_patch" or "*** Begin Patch" in command:
            s.edits.append(line_no)
        elif command:
            pending[payload.get("call_id") or f"line{line_no}"] = {"line": line_no, "command": command, "time": when}
    elif kind in ("function_call_output", "custom_tool_call_output"):
        ok = _exit_ok(payload.get("output"))
        if ok is not None:
            results[payload.get("call_id")] = ok
    elif kind == "exec_command_end" and "exit_code" in payload:
        results[payload.get("call_id")] = payload.get("exit_code") == 0
    elif isinstance(payload.get("item"), dict) and "command" in payload["item"] and "exit_code" in payload["item"]:
        done = payload["item"]
        pending[done.get("id") or f"line{line_no}"] = {"line": line_no, "command": _shell_command(done["command"]), "time": when}
        results[done.get("id") or f"line{line_no}"] = done.get("exit_code") == 0


def _generic_line(s, item, line_no, when, pending):
    """Cursor and Antigravity, read through the transcripts LAE's hooks saw: roles and tool calls only."""
    message = item.get("message") if isinstance(item.get("message"), dict) else {}
    role = str(item.get("role") or message.get("role") or item.get("type") or "").lower()
    content = item.get("content") if "content" in item else message.get("content", item.get("text"))
    if role in ("user", "human") and content is not None:
        text = clean(_text(content))
        if text:
            s.turns.append((line_no, text, when))
    for call in item.get("toolCalls") or item.get("tool_calls") or []:
        if not isinstance(call, dict):
            continue
        name = str(call.get("name") or (call.get("function") or {}).get("name") or "")
        args = call.get("args") or call.get("arguments") or (call.get("function") or {}).get("arguments") or {}
        if name in sessions.EDIT_TOOLS:
            s.edits.append(line_no)
        elif re.search(r"shell|terminal|command|bash", name, re.I):
            pending[f"line{line_no}"] = {"line": line_no, "command": _shell_command(args), "time": when}


def owner_text_of(root: Path, session_ref: str) -> str:
    """The owner's own messages in one session of this project, joined (for the workflow copy check); empty when
    the session isn't on this computer."""
    try:
        host, path = sessions.find(root, session_ref)
    except LaeError:
        return ""
    return "\n".join(t[1] for t in read_session(host, path, session_ref).turns)


# ----- what may be read -----

def paused_periods(store: Store) -> list[tuple[datetime, datetime | None]]:
    """When recording was paused, from the committed history of lae.yaml (and now, if it is paused now)."""
    root = store.p.root
    changes = []
    out = git(root, "log", "--reverse", "--format=%H %cI", "--", ".lae/lae.yaml", check=False)
    for line in out.splitlines():
        sha, when = line.split(" ", 1)
        try:
            data = yaml.safe_load(git(root, "show", f"{sha}:.lae/lae.yaml", check=False)) or {}
        except yaml.YAMLError:
            continue
        changes.append((datetime.fromisoformat(when), ((data.get("recording") or {}).get("mode") == "paused")))
    now_paused = store.settings["recording"]["mode"] == "paused"
    if not changes or changes[-1][1] != now_paused:
        changes.append((datetime.fromtimestamp((store.lae / "lae.yaml").stat().st_mtime).astimezone(), now_paused))
    periods, start = [], None
    for when, paused in changes:
        if paused and start is None:
            start = when
        elif not paused and start is not None:
            periods.append((start, when))
            start = None
    if start is not None:
        periods.append((start, None))
    return periods


def _in(periods, when: datetime) -> bool:
    return any(a <= when and (b is None or when < b) for a, b in periods)


def _candidate_sessions(store: Store) -> list[dict]:
    """Every session of this project on this computer: the hosts' own files, plus the transcripts LAE's hooks
    noted for Cursor and Antigravity."""
    found = {s["session_id"]: s for s in sessions.list_project(store.p.root)}
    for e in read_jsonl(store.p.local / "sessions.jsonl"):
        path = Path(e.get("transcript_path") or "")
        if e.get("host") in ("cursor", "antigravity") and e.get("session_id") and path.is_file():
            found.setdefault(e["session_id"], {"host": e["host"], "session_id": e["session_id"], "path": str(path),
                                               "modified": path.stat().st_mtime})
    return list(found.values())


def readable_sessions(store: Store) -> tuple[list[Session], Counter]:
    """The sessions the report may read, and how many were left out for each reason."""
    from . import coverage
    from .adopt import progress
    left = Counter()
    marks: dict[str, str] = {}
    for e in read_jsonl(store.p.local / "sessions.jsonl"):
        if e.get("event") in ("recorded", "skipped", "ended") and e.get("session_id"):
            marks[e["session_id"]] = e["event"] if e["event"] != "ended" else marks.get(e["session_id"], "")
    joined_commit = coverage.joined(store.p.root)
    joined = joined_commit.time if joined_commit else datetime.now().astimezone()
    plan = progress(store.p).get("plan")
    paused = paused_periods(store)
    now = time.time()
    rows = sorted(_candidate_sessions(store), key=lambda s: s["modified"], reverse=True)
    before = [r for r in rows if datetime.fromtimestamp(r["modified"]).astimezone() < joined]
    allowed_before = {"deep": before, "standard": before[:50],
                      "quick": [r for r in before if datetime.fromtimestamp(r["modified"]).astimezone() >= joined - timedelta(days=30)]
                      }.get(plan or "", [])
    allowed_ids = {r["session_id"] for r in allowed_before}
    before_ids = {r["session_id"] for r in before}
    out = []
    for r in rows:
        sid = r["session_id"]
        if marks.get(sid) == "skipped":
            left["skipped"] += 1
        elif now - r["modified"] < RUNNING_S:
            left["running"] += 1
        elif sid in before_ids and sid not in allowed_ids:
            left["before adoption"] += 1
        else:
            s = read_session(r["host"], Path(r["path"]), f"{r['host']}:{sid}")
            if s.cut_off:
                left["cut off"] += 1
            elif s.unclear or not s.turns:
                left["author unclear"] += 1
            elif any(_in(paused, t) for t in s.times):
                left["paused"] += 1
            else:
                out.append(s)
    return out, left


# ----- shapes of commands -----

def _strip_quotes(command: str) -> str:
    return re.sub(r"\"(?:[^\"\\]|\\.)*\"|'[^']*'", "", command)


def shape(simple: str) -> str:
    """A command's shape: the program and its subcommand words, never its arguments' values or quoted text."""
    words = [w for w in _strip_quotes(simple).split() if not re.match(r"^\w+=", w)]
    while words and words[0] in ("sudo", "env", "time", "command", "exec"):
        words = words[1:]
    if not words:
        return ""
    out = [words[0].split("/")[-1]]
    limit = 1
    for w in words[1:]:
        if len(out) > limit:
            break
        if w == "-m" and out[0].startswith("python"):
            out.append(w)
            limit += 1
            continue
        if w.startswith("-"):
            continue
        if not re.match(r"^[a-z][\w:.-]{0,30}$", w) or "/" in w:
            break
        out.append(w)
        if w in MULTI:
            limit += 1
    return gitops.SECRET_TEXT.sub("[hidden]", " ".join(out))


def category(simple: str, sh: str) -> str:
    from .workflows import CONSEQUENTIAL
    exe = sh.split()[0] if sh else ""
    sub = sh.split()[1] if len(sh.split()) > 1 else ""
    if not exe or exe in EXPLORE or (exe == "git" and sub in GIT_READ) or (exe == "lae" and sub not in ("checkpoint", "release", "push", "verify", "quality", "check")):
        return "explore"
    if CHECK.search(sh) or CHECK.search(simple):
        return "check"
    if CONSEQUENTIAL.search(simple) or sh in ("git commit", "git tag", "git merge", "git rebase", "lae checkpoint", "lae release") \
            or "migrate" in sh or exe in ("psql", "mysql", "sqlite3", "mongosh", "redis-cli"):
        return "change"
    return "run"


def _steps(s: Session) -> list[dict]:
    out = []
    for c in s.commands:
        for simple in [p.strip() for p in re.split(r"&&|\|\||;|\|", c["command"]) if p.strip()]:
            sh = shape(simple)
            kind = category(simple, sh)
            if kind != "explore":
                out.append({"line": c["line"], "shape": sh, "kind": kind, "ok": c["ok"], "time": c["time"],
                            "command": simple})
    return out


def _distinctive(simple: str, checks: set[str]) -> set[str]:
    """What a command says about which job it belongs to: its shape and the files it names, or nothing for a step
    every job shares (GENERIC, looking around, a check or one of the project's own checks)."""
    from .workflows import FILE_LIKE
    sh = shape(simple)
    if category(simple, sh) in ("explore", "check") or sh in GENERIC or sh in checks:
        return set()
    files = set()
    for word in _strip_quotes(simple).replace("\\", "/").split()[1:]:
        if not word.startswith(("-", "$", "~")) and "://" not in word and "=" not in word and word.strip("./") \
                and ("/" in word or FILE_LIKE.match(word)):
            files.add(word.removeprefix("./"))
    return files | ({sh} if sh not in RUNNERS else set())


def _project_checks(store: Store) -> set[str]:
    """The shapes of the playbook's own check commands (Checking a change): the project's tests, however they run."""
    from .playbook import check_commands
    from .workflows import simple_commands
    return {shape(simple) for command in check_commands(store) for simple in simple_commands(command)}


def _common(occurrences: list[set[str]]) -> set[str]:
    """What at least half of the occurrences have."""
    counted = Counter(x for occ in occurrences for x in occ)
    return {x for x, n in counted.items() if 2 * n >= len(occurrences)}


def _key(kind: str, ident: str) -> str:
    """A job's key: the same on every run and every computer for the same job (never from set or dict order)."""
    return "job-" + hashlib.sha1(f"{kind}:{ident}".encode()).hexdigest()[:8]


def _last_time(s: Session) -> datetime:
    return max(s.times) if s.times else datetime.fromtimestamp(s.path.stat().st_mtime).astimezone()


def _day(s: Session) -> str:
    return _last_time(s).date().isoformat()


def _time_at(s: Session, line: int) -> datetime:
    """When what's on this line of the session happened (the session's last moment when the line has no time)."""
    for turn_line, _text, when in s.turns:
        if turn_line == line and when:
            return when
    for c in s.commands:
        if c["line"] == line and c["time"]:
            return c["time"]
    return _last_time(s)


def _ordered(occurrences: list[list[str]], minimum: float = 0.5) -> list[str]:
    """Shapes present in at least half of the occurrences, in their usual (median) order."""
    positions: dict[str, list[int]] = defaultdict(list)
    for seq in occurrences:
        for shape_, i in {sh: i for i, sh in reversed(list(enumerate(seq)))}.items():
            positions[shape_].append(i)
    keep = [sh for sh, pos in positions.items() if len(pos) >= minimum * len(occurrences)]
    return sorted(keep, key=lambda sh: median(positions[sh]))


# ----- the report -----

def _verified(store: Store, s: Session, after_line: int, reverted: set[str]) -> bool:
    """Did this occurrence work (workflows.md §2)? A finished, checked log entry citing the session, or the check
    command passing after the last edit; and the owner didn't push back afterwards in the same session."""
    from .workflows import verified_run
    if any(CORRECTION.match(t[1]) for t in s.turns if t[0] > after_line):
        return False
    for d in store.log:
        if any(sessions_match(x, s.ref) for x in listed(d.meta.get("sessions"))) and verified_run(store, d, reverted):
            return True
    last_edit = max(s.edits, default=0)
    checks = [st for st in _steps(s) if st["kind"] == "check" and st["line"] > last_edit]
    return bool(checks) and checks[-1]["ok"] is True


def sessions_match(a: str, b: str) -> bool:
    return a.split(":")[-1] == b.split(":")[-1]


def _guidance(store: Store) -> dict[str, str]:
    """What the project already tells agents: its instruction files and every skill in it."""
    from .workflows import all_workflows, other_skills
    root = store.p.root
    texts = {}
    for rel in [f for f in gitops.tracked_files(root) if f.split("/")[-1] in ("AGENTS.md", "CLAUDE.md")] + ["AGENTS.md", "CLAUDE.md"]:
        if (root / rel).is_file():
            texts[rel] = (root / rel).read_text(encoding="utf-8", errors="replace")
    for row in other_skills(store):
        if row["scope"] == "project":
            texts[row["path"]] = (root / row["path"] / "SKILL.md").read_text(encoding="utf-8", errors="replace")
    for wf in all_workflows(store.lae):
        if wf.status not in ("declined", "retired"):
            texts[f"workflow {wf.id}"] = wf.skill_text()
    return texts


def _covered(guidance: dict[str, str], terms: list[str]) -> list[str]:
    """Files that already say this: every term on one line."""
    out = []
    for name, text in guidance.items():
        if any(all(t.lower() in line.lower() for t in terms) for line in text.splitlines()):
            out.append(name)
    return out


def _evidence(occ: list[tuple[Session, int]]) -> list[dict]:
    return [{"session": s.ref, "line": line} for s, line in sorted(occ, key=lambda x: x[0].ref)[:6]]


def _candidate(kind: str, ident: str, occ: list[tuple[Session, int]], store, reverted, steps=(), failed=0,
               corrections=0, label: str | None = None, terms: list[str] | None = None) -> dict:
    """One job. `ident` makes its key; the label shown is a command's shape or a file's name (`ident` itself), or
    nothing for a request or a correction, whose words are the owner's. Fields starting with `_` stay in memory: the
    sessions it was seen in, when (once per session), and the words that find it in the instructions."""
    by_session = {}
    for s, line in occ:
        by_session.setdefault(s.ref, (s, line))
    days = {_day(s) for s, _l in by_session.values()}
    last = max(days) if days else ""
    return {"key": _key(kind, ident), "kind": kind, "label": ident if label is None else label, "sessions": len(by_session),
            "days": len(days), "last_seen": last, "runs": len(occ),
            "runs_verified": sum(_verified(store, s, line, reverted) for s, line in by_session.values()) if kind in ("routine", "request") else 0,
            "failed": failed, "corrections": corrections, "steps": list(steps), "evidence": _evidence(list(by_session.values())),
            "hint": {"check": "a check (the playbook's Checking a change)", "co-change": "a convention, or a step in a workflow",
                     "correction": "a convention, or a Watch out for line"}.get(kind, "a workflow"),
            "_sessions": {ref.split(":")[-1] for ref in by_session},
            "_when": [_time_at(s, line) for s, line in by_session.values()],
            "_terms": [ident] if terms is None else terms}


def _recent(c: dict, today: str) -> bool:
    return bool(c["last_seen"]) and c["last_seen"] >= (datetime.fromisoformat(today) - timedelta(days=RECENT_DAYS)).date().isoformat()


def report(store: Store) -> dict:
    """Read the history and save the report in local state (replacing the previous one). It holds job keys, counts,
    command shapes, file names and pointers: nothing the owner typed."""
    root = store.p.root
    readable, left = readable_sessions(store)
    commits = gitops.history(root)
    counts = {"sessions_with_commands": sum(1 for s in readable if s.commands),
              "owner_messages": sum(len(s.turns) for s in readable), "commits": len(commits)}
    data = {"generated": ids.now_iso(), "counts": counts, "floor": FLOOR, "left_out": dict(left),
            "enough": all(counts[k] >= v for k, v in FLOOR.items()), "candidates": [], "declined_hidden": 0}
    if data["enough"]:
        data["candidates"], data["declined_hidden"] = _mine(store, readable, commits)
    write_json(store.p.local / REPORT, data)
    return data


def _mine(store: Store, readable: list[Session], commits) -> tuple[list[dict], int]:
    """The jobs worth listing: recurring often enough and lately, marked (`_mark`), without the in-memory fields."""
    today = ids.now_iso()[:10]
    kept = []
    for c in _jobs(store, readable, commits):
        if c["kind"] == "co-change":
            ok = True
        elif c["kind"] == "correction":
            ok = c["runs"] >= 2 and c["sessions"] >= 2
        elif c["kind"] == "request":
            ok = c["sessions"] >= 3 or (c["sessions"] >= 2 and c["agrees"])
        else:
            ok = c["sessions"] >= 3 and c["days"] >= 2
        if ok and (c["kind"] == "co-change" or _recent(c, today)):
            kept.append(c)
    shown, hidden = _mark(store, kept)
    return [{k: v for k, v in c.items() if not k.startswith("_")} for c in shown], hidden


def job_evidence(store: Store, wf) -> dict[str, dict]:
    """What a declined workflow's jobs rest on now, for `decline` to remember: each `job-…` key it was started from,
    and, as an offer has no key, the job it is about among those seen in the sessions of the runs it cites
    (`_is_about`), each with its sessions, runs and corrections, and for a correction the keys of its corrections.
    Read fresh, so it never depends on a saved report."""
    readable, _left = readable_sessions(store)
    found = {c["key"]: c for c in _jobs(store, readable, gitops.history(store.p.root))}
    captured = _captured(store, wf, _project_checks(store))
    wanted = listed(wf.meta.get("jobs")) + [c["key"] for c in found.values() if _is_about(c, captured)]
    out = {}
    for key in dict.fromkeys(wanted):
        c = found.get(key, {})
        out[key] = {k: c.get(k, 0) for k in ("sessions", "runs", "corrections")}
        if c.get("_aliases"):
            out[key]["aliases"] = c["_aliases"]
    return out


def _captured(store: Store, wf, checks: set[str]) -> tuple[set[str], set[str], str]:
    """What a workflow captured, to tell which job it is about: the sessions of the runs it cites, what is distinctive
    about the commands its instructions run (`_distinctive`), and the key of the request its title names."""
    from .workflows import run_commands, simple_commands
    marks = {m for command in run_commands(wf.skill_text()) for simple in simple_commands(command)
             for m in _distinctive(simple, checks)}
    words = request_key(wf.title)
    return _log_sessions(store, listed(wf.meta.get("evidence"))), marks, _key("request", words) if words else ""


def _is_about(c: dict, captured: tuple[set[str], set[str], str]) -> bool:
    """Whether a request or routine seen in the sessions of a workflow's runs is the job that workflow is about: the
    request its title names, or a job that has most of what is distinctive about the workflow's commands and files,
    and whose own distinctive steps are mostly the workflow's. A session holds other jobs too, and nearly every job
    ends with the same test-and-push steps, so neither sharing a session nor those steps is enough."""
    runs, marks, titled = captured
    if c["kind"] not in ("request", "routine") or not c["_sessions"] & runs:
        return False
    shared = c["_marks"] & marks
    return c["key"] == titled or (bool(shared) and 2 * len(shared) > len(marks) and 2 * len(shared) >= len(c["_marks"]))


def correction_aliases(store: Store, keys: list[str]) -> dict[str, list[str]]:
    """For each of these keys that is a correction job, every key it has had: the key of each correction in it. A
    workflow started from it keeps them, so the job keeps its key, and stays that workflow's (or declined with it),
    when its earliest correction can no longer be read here."""
    readable, _left = readable_sessions(store)
    found = {c["key"]: c for c in _jobs(store, readable, gitops.history(store.p.root)) if c["kind"] == "correction"}
    return {key: found[key]["_aliases"] for key in keys if key in found}


def _correction_aliases(store: Store) -> dict[str, str]:
    """The key of each correction a workflow started from a correction job, or a decline, recorded, mapped to the
    correction job it belonged to."""
    from .workflows import all_workflows
    out: dict[str, str] = {}
    for wf in all_workflows(store.lae):
        started_from = wf.meta.get("aliases")
        for key, aliases in started_from.items() if isinstance(started_from, dict) else []:
            for alias in listed(aliases):
                out.setdefault(alias, key)
        for entry in wf.meta.get("declined") or []:
            for key, counts in (entry.get("jobs") or {}).items():
                for alias in listed(counts.get("aliases")) if isinstance(counts, dict) else []:
                    out.setdefault(alias, key)
    return out


def _log_sessions(store: Store, log_ids: list[str]) -> set[str]:
    """The sessions (by ID) the log entries name."""
    out = set()
    for log_id in log_ids:
        try:
            doc = store.find_doc(log_id)
        except LaeError:
            continue
        out |= {str(ref).split(":")[-1] for ref in listed(doc.meta.get("sessions"))}
    return out


def _jobs(store: Store, readable: list[Session], commits) -> list[dict]:
    """Every job the history shows, before any threshold."""
    from .status import effective_reverts
    reverted = effective_reverts(commits)
    steps_of = {s.ref: _steps(s) for s in readable}
    project_checks = _project_checks(store)
    for st in (st for seq in steps_of.values() for st in seq):
        st["marks"] = _distinctive(st["command"], project_checks)
    found: list[dict] = []
    # Check commands run before saving.
    checks: dict[str, list] = defaultdict(list)
    for s in readable:
        seq = steps_of[s.ref]
        saves = [st["line"] for st in seq if st["shape"] in SAVES]
        for st in seq:
            if st["kind"] == "check" and saves and st["line"] < max(saves):
                checks[st["shape"]].append((s, st["line"]))
    for sh, occ in checks.items():
        found.append(_candidate("check", sh, occ, store, reverted, [sh]))
    # Routines re-derived across sessions: the same consequential command, with what usually led up to it.
    anchors: dict[str, list] = defaultdict(list)
    for s in readable:
        for st in steps_of[s.ref]:
            if st["kind"] == "change":
                anchors[st["shape"]].append((s, st))
    for sh, occ in anchors.items():
        before, marks = [], []
        retried = 0
        for s, st in {s.ref: (s, st) for s, st in occ}.values():
            led_up = [x for x in steps_of[s.ref] if x["line"] < st["line"]]
            before.append([x["shape"] for x in led_up] + [sh])
            marks.append(set(st["marks"]).union(*(x["marks"] for x in led_up)))
            runs = [x for x in steps_of[s.ref] if x["shape"] == sh]
            retried += any(a["ok"] is False and b["ok"] for a, b in zip(runs, runs[1:]))
        failed = sum(1 for _s, st in occ if st["ok"] is False)
        c = _candidate("routine", sh, [(s, st["line"]) for s, st in occ], store, reverted, _ordered(before), failed)
        c["rederived"] = failed / max(len(occ), 1) >= 0.15 or retried >= 2 or len(set(c["steps"])) / max(c["sessions"], 1) >= 0.5
        c["_marks"] = _common(marks)
        found.append(c)
    # Jobs the owner keeps asking for, with the steps that usually followed.
    asks: dict[str, list] = defaultdict(list)
    follows: dict[str, list] = defaultdict(list)
    for s in readable:
        turns = sorted(s.turns)
        for i, (line, text, _when) in enumerate(turns):
            words = request_key(text)
            if not words:
                continue
            asks[words].append((s, line))
            end = turns[i + 1][0] if i + 1 < len(turns) else 10 ** 9
            follows[words].append([st for st in steps_of[s.ref] if line < st["line"] < end])
    routine_anchors = {c["label"] for c in found if c["kind"] == "routine"}
    for words, occ in asks.items():
        # The key comes from the request's words; the report shows only the steps that followed.
        c = _candidate("request", words, occ, store, reverted, _ordered([[st["shape"] for st in f] for f in follows[words]]),
                       label="", terms=words.split())
        c["agrees"] = bool(set(c["steps"]) & routine_anchors)
        c["_marks"] = _common([set().union(*(st["marks"] for st in f)) for f in follows[words]])
        found.append(c)
    # Corrections the owner repeated, grouped in the order they were made: the earliest of a group names it, so its
    # key stays the same as later corrections join. Each correction also has a key of its own; a decline records
    # those of all its corrections, so the job keeps its key when its earliest one can no longer be read here.
    known = _correction_aliases(store)
    corrections = sorted(((s, line, _content(text)) for s in readable for line, text, _w in s.turns if CORRECTION.match(text)),
                         key=lambda c: (_time_at(c[0], c[1]).timestamp(), c[0].ref, c[1]))
    clusters: list[dict] = []
    for s, line, words in corrections:
        own = _key("correction", " ".join(sorted(words)))
        if own in known:
            cl = next((cl for cl in clusters if cl["key"] == known[own]), None)
        else:
            cl = next((cl for cl in clusters if words and cl["words"]
                       and len(words & cl["words"]) / len(words | cl["words"]) >= 0.5), None)
        if cl is None:
            cl = {"key": known.get(own, own), "words": words, "items": []}
            clusters.append(cl)
        cl["items"].append((s, line, words, own))
    for cl in clusters:
        counted = Counter(w for _s, _l, ws, _k in cl["items"] for w in ws)
        terms = [w for w, _n in sorted(counted.items(), key=lambda wn: (-wn[1], wn[0]))[:2]]
        c = _candidate("correction", "", [(s, line) for s, line, _w, _k in cl["items"]], store, reverted,
                       corrections=len(cl["items"]), label="", terms=terms)
        c["key"] = cl["key"]
        c["_aliases"] = sorted({own for _s, _l, _w, own in cl["items"]})
        found.append(c)
    # Files that always change together.
    return found + _co_change(commits)


def request_key(text: str) -> str:
    """A request's job as two words, a verb from the workflow vocabulary and what it acts on ("release site"). Kept
    in memory to group requests and make their key; never saved or shown."""
    words = re.findall(r"[a-z]+", text.lower().replace("set up", "setup").replace("back up", "backup"))
    for i, w in enumerate(words[:12]):
        if w in VERBS:
            rest = [x for x in words[i + 1:i + 5] if x not in FILLER]
            return f"{w} {rest[0]}" if rest else ""
    return ""


def _content(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", text.lower()) if len(w) >= 4 and w not in FILLER
            and not CORRECTION.match(w)}


def _co_change(commits) -> list[dict]:
    """Hub files that other files pull along (association rules): at least 3 partners, each pairing in at least 3
    commits with confidence 0.5 and lift 2; merges and bulk commits (over 20 files) skipped."""
    usable = [c for c in commits if len(c.parents) <= 1 and 0 < len(c.files) <= 20]
    files = [[f for f in c.files if not f.startswith(".lae/")] for c in usable]
    n = len(files)
    single = Counter(f for fs in files for f in set(fs))
    pairs = Counter((a, b) for fs in files for a in set(fs) for b in set(fs) if a != b)
    out = []
    for hub in single:
        partners = [p for p in single if p != hub and pairs[(p, hub)] >= 3 and pairs[(p, hub)] / single[p] >= 0.5
                    and pairs[(p, hub)] * n / (single[p] * single[hub]) >= 2]
        if len(partners) < 3:
            continue
        with_hub = [c for c, fs in zip(usable, files) if hub in fs and set(fs) & set(partners)]
        days = {c.time.date().isoformat() for c in with_hub}
        out.append({"key": _key("co-change", hub), "kind": "co-change", "label": hub, "sessions": 0, "days": len(days),
                    "last_seen": max(days) if days else "", "runs": len(with_hub), "runs_verified": 0, "failed": 0,
                    "corrections": 0, "steps": sorted(partners)[:8],
                    "evidence": [{"commit": c.sha[:7]} for c in with_hub[:6]],
                    "hint": "a convention, or a step in a workflow",
                    "_sessions": set(), "_when": [c.time for c in with_hub], "_terms": [hub]})
    return out


def _mark(store: Store, found: list[dict]) -> tuple[list[dict], int]:
    """Mark what's already covered (instructions, skills, a workflow) and hide what the owner declined, unless there
    is clearly new evidence: twice the sessions (commits, for files that change together) the job had when it was
    declined, or a new correction since. The latest decline of a job counts. What it had then is the larger of what
    the decline recorded and what this computer sees from before it, so a decline recorded where these sessions
    weren't readable doesn't bring the job straight back."""
    from .workflows import all_workflows
    guidance = _guidance(store)
    workflows: dict[str, str] = {}
    captured: dict[str, tuple[set[str], set[str], str]] = {}
    declined: dict[str, tuple[datetime | None, dict]] = {}
    checks = _project_checks(store)
    for wf in all_workflows(store.lae):
        if wf.status != "declined":
            workflows.update({key: wf.id for key in listed(wf.meta.get("jobs"))})
            captured[wf.id] = _captured(store, wf, checks)
        for entry in wf.meta.get("declined") or []:
            at = _when(entry.get("at"))
            for key, counts in (entry.get("jobs") or {}).items():
                latest = declined.get(key)
                if latest is None or (at and (latest[0] is None or at > latest[0])):
                    declined[key] = (at, counts if isinstance(counts, dict) else {})
    out, hidden = [], 0
    for c in sorted(found, key=lambda c: (-c["sessions"] - c["runs"], c["kind"], c["label"], c["key"])):
        c["covered_by"] = _covered(guidance, c["_terms"][:2])
        c["workflow"] = workflows.get(c["key"]) or next(
            (wf_id for wf_id, cap in captured.items() if _is_about(c, cap)), None)
        c["new_evidence"] = False
        if c["key"] in declined:
            at, counts = declined[c["key"]]
            measure = "runs" if c["kind"] == "co-change" else "sessions"
            seen_before = sum(1 for t in c["_when"] if at is None or t <= at)
            then = max(int(counts.get(measure) or 0), seen_before, 1)
            new_correction = c["kind"] == "correction" and at is not None and any(t > at for t in c["_when"])
            if c[measure] < 2 * then and not new_correction:
                hidden += 1
                continue
            c["new_evidence"] = True
        out.append(c)
    return out, hidden


def _expired(data: dict) -> bool:
    try:
        made = ids.parse_time(str(data["generated"]))
    except (KeyError, ValueError, TypeError):
        return True  # a report that doesn't say when it was made can't show it is under 90 days old
    return made < ids.parse_time(ids.now_iso()) - timedelta(days=KEEP_DAYS)


def expire(store: Store) -> None:
    """Delete the report once it is 90 days old (workflows.md §2). Run whenever LAE reads the report, and by `lae
    workflows` and `lae workflows status`, so a report nobody reruns doesn't stay; writing one replaces it."""
    path = store.p.local / REPORT
    try:
        data = read_json(path, None)
    except ValueError:  # cut off or not JSON: it can be made again, and `lae workflows` mustn't fail on it
        data = "unreadable"
    if data is not None and (not isinstance(data, dict) or _expired(data)):
        path.unlink(missing_ok=True)


def saved_report(store: Store) -> dict | None:
    """The last report, while it is under 90 days old; an older one is deleted."""
    expire(store)
    return read_json(store.p.local / REPORT, None)


def forget(store: Store) -> bool:
    path = store.p.local / REPORT
    existed = path.is_file()
    path.unlink(missing_ok=True)
    return existed


def text(data: dict) -> str:
    c = data["counts"]
    if not data["enough"]:
        return ("Not enough history yet: " + ", ".join(f"{c[k]} of {v} {k.replace('_', ' ')}" for k, v in FLOOR.items())
                + ". A new project gets its workflows from the owner's requests and from offers after a job that worked.")
    lines = ["Jobs that recur in this project's history. This is evidence for you to judge, not a list to propose. "
             "Requests and corrections carry no words from the owner: read their evidence to see what they are."]
    for x in data["candidates"]:
        facts = [f"{x['sessions']} sessions on {x['days']} days" if x["sessions"] else f"{x['runs']} commits on {x['days']} days",
                 f"last {x['last_seen']}"]
        if x.get("runs_verified"):
            facts.append(f"{x['runs_verified']} verified")
        if x["failed"]:
            facts.append(f"{x['failed']} failed attempts")
        named = [x["label"]] if x["label"] else []
        lines.append(f"- [{x['kind']}] " + " · ".join(named + [x["key"]] + facts) + f" · likely {x['hint']}")
        if x["steps"]:
            lines.append("    steps: " + " → ".join(x["steps"]))
        lines.append("    evidence: " + ", ".join(f"{e['session']} line {e['line']}" if "session" in e else f"commit {e['commit']}"
                                                  for e in x["evidence"]))
        if x["covered_by"]:
            lines.append("    already covered by " + ", ".join(x["covered_by"]))
        if x["workflow"]:
            lines.append(f"    already the workflow `{x['workflow']}`")
        if x["new_evidence"]:
            lines.append("    the owner declined this before; there is clearly new evidence since")
    if not data["candidates"]:
        lines.append("- nothing recurs often enough")
    if data["declined_hidden"]:
        lines.append(f"Left out {data['declined_hidden']} the owner declined (no clearly new evidence).")
    if data["left_out"]:
        lines.append("Sessions not read: " + ", ".join(f"{n} {why}" for why, n in sorted(data["left_out"].items())) + ".")
    return "\n".join(lines)
