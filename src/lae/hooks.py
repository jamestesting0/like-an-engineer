"""Session hooks (harness.md §3). They never fail the host: always exit 0, errors go to a log. Only the Stop check
sends anything back: a reply with words the owner can't act on goes back to the agent once (plain.py)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

IDLE_HOURS = 1


# A background process that outlives the hook: its own session on POSIX; detached, new group on Windows.
DETACHED = ({"creationflags": 0x00000008 | 0x00000200} if os.name == "nt" else {"start_new_session": True})


def find_root(cwd: Path) -> Path | None:
    """The nearest folder with LAE records, without starting git (this runs on every session start)."""
    for d in [cwd, *cwd.parents]:
        if (d / ".lae" / "lae.yaml").is_file():
            return d
        if (d / ".git").exists():
            return None
    return None


def local_dir(root: Path) -> Path:
    git_path = root / ".git"
    if git_path.is_file():
        gitdir = Path(git_path.read_text(encoding="utf-8").split("gitdir:", 1)[1].strip())
        gitdir = gitdir if gitdir.is_absolute() else (root / gitdir).resolve()
        common = gitdir / "commondir"
        git_path = (gitdir / common.read_text(encoding="utf-8").strip()).resolve() if common.is_file() else gitdir
    path = git_path / "lae"
    path.mkdir(parents=True, exist_ok=True)
    return path


def branch(root: Path) -> str:
    head = root / ".git" / "HEAD"
    if head.is_file():
        text = head.read_text(encoding="utf-8").strip()
        return text.split("refs/heads/", 1)[-1] if text.startswith("ref:") else text[:7]
    return ""


def now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def append(path: Path, item: dict) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")


def read_sessions(local: Path) -> list[dict]:
    path = local / "sessions.jsonl"
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def mode(local: Path) -> str:
    path = local / "mode.json"
    return json.loads(path.read_text(encoding="utf-8")).get("mode", "assisted") if path.is_file() else "assisted"


def reconcile(local: Path, current: str) -> None:
    """Sessions that started but never ended (a crash, a force quit) are queued as ended unexpectedly."""
    last_of: dict[str, dict] = {}
    for s in read_sessions(local):
        if s.get("event") in ("started", "ended"):
            last_of[s.get("session_id")] = s
    cutoff = time.time() - IDLE_HOURS * 3600
    # The latest start/end event decides: a session that ended, was resumed and then crashed ends with "started".
    for sid, last in last_of.items():
        if sid == current or last.get("event") != "started":
            continue
        transcript = Path(last.get("transcript_path") or "")
        active = transcript.stat().st_mtime if transcript.is_file() else datetime.fromisoformat(last["time"]).timestamp()
        if active < cutoff:
            append(local / "sessions.jsonl", {**{k: last.get(k) for k in ("session_id", "host", "transcript_path", "cwd", "branch")},
                                              "event": "ended", "time": now(), "unexpected": True})


def session_start(root: Path, local: Path, host: str, payload: dict) -> None:
    sid = payload.get("session_id", "")
    if mode(local) != "paused" and sid:
        append(local / "sessions.jsonl", {"event": "started", "session_id": sid, "host": host, "time": now(),
                                          "transcript_path": payload.get("transcript_path", ""), "cwd": str(root),
                                          "branch": branch(root), "source": payload.get("source", "")})
        reconcile(local, sid)
    from .paths import Project
    from .store import Store
    from .views import digest
    emit(host, "session-start", digest(Store(Project(root)), host, sid))


def stop(root: Path, local: Path, host: str, payload: dict) -> None:
    """The plain-words check on the reply about to reach the owner, at most once a turn (the host sets
    `stop_hook_active` while the agent answers a check), never while recording is paused or when the project turned
    it off (`chat: {plain_words: false}` in lae.yaml, for an owner who reads code)."""
    if payload.get("stop_hook_active") or mode(local) == "paused":
        return
    if _settings_section(root, "chat").get("plain_words") is False:
        return
    from . import plain
    transcript = Path(payload.get("transcript_path") or "")
    reply, owner = plain.last_turn(transcript) if transcript.is_file() else ("", "")
    reply = payload.get("last_assistant_message") or reply
    found = plain.internal_words(reply, owner, plain.feature_keys(root)) if reply else {}
    if found:
        append(local / "plain-checks.jsonl", {"time": now(), "host": host, "session_id": payload.get("session_id", ""),
                                             "found": found})
        print(json.dumps({"decision": "block", "reason": plain.reason(found)}, ensure_ascii=False))


# Git run by hand that discards or rewrites work: what the instruction block forbids ("Never restore or reset files
# with git by hand"). Agents did it anyway (S12 twice, S6), and a revert by hand took the records and receipts with it.
GIT = r"\bgit(?:\s+-[Cc]\s+\S+)*\s+"
GIT_BY_HAND = re.compile("|".join([
    GIT + r"(?:revert|reset|clean|rebase)\b",
    GIT + r"stash(?!\s+(?:list|show)\b)",
    GIT + r"restore\b(?![^;&|\n]*--staged)",
    GIT + r"checkout\b[^;&|\n]*(?:\s--(?:\s|$)|\s\.(?:\s|$|[;&|]))",
    GIT + r"show\b[^;&|\n]*\S:\S[^;&|\n]*>\s*\S",
    GIT + r"commit\b[^;&|\n]*--amend",
    GIT + r"push\b[^;&|\n]*\s(?:--force(?:-with-lease)?|-f)\b"]))


# `LAE=/path/to/lae; $LAE status` (Gate B m11: 35 of 140 calls in one set of sessions, each one an approval).
LAE_IN_VARIABLE = re.compile(r"(?:^|[;&|(]\s*|\bexport\s+)[A-Za-z_]+=(?:'[^']*\blae'|\"[^\"]*\blae\"|[^\s;'\"]*/lae)(?=[\s;&|]|$)"
                             r"|\$\{?LAE\b")


# A shell script that writes into the records (Gate B and S0: map sections, log fields and statuses rewritten with
# sed and Python heredocs, where `lae` has a command and the Edit tool is fine for prose).
LAE_PATH = r"['\"]?(?:\./)?\.lae/"
RECORDS_BY_SCRIPT = re.compile("|".join([
    r"\bsed\s+(?:-[a-zA-Z]*i|--in-place)\b[^;&|\n]*" + LAE_PATH,
    r"\bperl\s+-[a-zA-Z]*i[^;&|\n]*" + LAE_PATH,
    r">>?\s*" + LAE_PATH,
    r"\btee\b[^;&|\n]*" + LAE_PATH,
    r"\.lae/[^\n]*\b(?:write_text|write_bytes)\(|open\([^)\n]*\.lae/[^)\n]*,\s*['\"][wa]",
    r"\b(?:p|path)\s*=\s*['\"][^'\"\n]*\.lae/[^\n]*[\s\S]*?\bopen\(\s*(?:p|path)\s*,\s*['\"][wa]"]))


def _settings_section(root: Path, key: str) -> dict:
    import yaml
    from .records import frontmatter

    try:
        settings = frontmatter((root / ".lae" / "lae.yaml").read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError):
        return {}
    section = settings.get(key) if isinstance(settings, dict) else None
    return section if isinstance(section, dict) else {}


def _workflow_guards(root: Path) -> tuple[bool, bool]:
    """Git and record guards are independent; the missing record flag inherits the old Git flag."""
    workflow = _settings_section(root, "workflow")
    git_guard = workflow.get("guard_git") is not False
    record_guard = workflow.get("guard_records") is not False if "guard_records" in workflow else git_guard
    return git_guard, record_guard


def pre_tool(root: Path, local: Path, host: str, payload: dict) -> None:
    """Refuses git by hand that discards or rewrites work, pointing to `lae undo`; off with
    `workflow: {guard_git: false}` in lae.yaml for an owner who works with git themselves."""
    command = str((payload.get("tool_input") or {}).get("command") or "")
    if LAE_IN_VARIABLE.search(command):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": "LAE: call `lae` directly (`lae status`), "
                                                 "not through a shell variable: the coding app's permission rule matches "
                                                 "the command as written, so a variable makes the owner approve every call."}}))
        return
    script = RECORDS_BY_SCRIPT.search(command)
    git_command = GIT_BY_HAND.search(command)
    if not (script or git_command):
        return
    git_guard, record_guard = _workflow_guards(root)
    if script and record_guard:
        append(local / "guarded.jsonl", {"time": now(), "host": host, "command": command[:300]})
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": "LAE: records are changed with `lae` commands (`lae log set`, `lae map section`, "
            "`lae answer`, `lae confirm`…), or for a prose section with your editor, never by a shell script: a script "
            "can write a status or a statement no one made, and nothing checks it."}}))
        return
    if not (git_command and git_guard):
        return
    reason = (f"LAE: `{git_command.group(0).strip()}` by hand can discard work and the records and receipts saved with it. To take "
              "work back, `lae undo <LOG-ID>` (it shows what it will change and keeps the records); to bring undone work "
              "back, `lae undo` on its \"Undid\" entry. To leave out files that belong to other work, stage only yours "
              "for `lae checkpoint`. If the owner asked for this exact git command, tell them what it does and that LAE "
              "stops it unless lae.yaml sets workflow: guard_git: false.")
    append(local / "guarded.jsonl", {"time": now(), "host": host, "command": command[:300]})
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))


def normalise(payload: dict) -> dict:
    """The hosts name the same things differently: Claude Code and Codex send `session_id`, `cwd` and
    `transcript_path`; Cursor sends `session_id`/`conversation_id`, `workspace_roots` and `transcript_path`;
    Antigravity sends `conversationId`, `workspacePaths`, `cwd` and `transcriptPath`."""
    roots = payload.get("workspace_roots") or payload.get("workspacePaths") or []
    return {**payload,
            "session_id": payload.get("session_id") or payload.get("conversation_id") or payload.get("conversationId") or "",
            "transcript_path": payload.get("transcript_path") or payload.get("transcriptPath") or "",
            "cwd": payload.get("cwd") or (roots[0] if roots else "")}


def emit(host: str, kind: str, text: str) -> None:
    """Context for the agent, in the host's format: plain text for Claude Code and Codex, `additional_context`
    for Cursor, an injected system message for Antigravity."""
    if not text:
        return
    if host == "cursor":
        print(json.dumps({"additional_context": text}))
    elif host == "antigravity":
        print(json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": text}}]}))
    else:
        print(text)


def yaml_scalar(value: str) -> str:
    """A one-line YAML string without loading a YAML parser (this hook runs on every message)."""
    value = value.strip()
    if len(value) > 1 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    if len(value) > 1 and value[0] == value[-1] == '"':
        try:
            return json.loads(value)
        except ValueError:
            return value[1:-1]
    return value


def prompt(root: Path, local: Path, payload: dict, host: str = "claude-code") -> None:
    """One line when the owner did something in the web app the agent hasn't seen yet."""
    inbox = root / ".lae" / "inbox"
    if not inbox.is_dir():
        return
    seen_path = local / "prompt-seen.json"
    seen = json.loads(seen_path.read_text(encoding="utf-8")) if seen_path.is_file() else {}
    sid = payload.get("session_id", "")
    already = set(seen.get(sid, []))
    new = []
    for path in sorted(inbox.glob("IN-*.md")):
        item_id = path.name[:14]
        if item_id in already:
            continue
        text = path.read_text(encoding="utf-8")
        if "\nstatus: open" in text:
            title = next((yaml_scalar(line[7:]) for line in text.splitlines() if line.startswith("title: ")), item_id)
            image = next((yaml_scalar(line[7:]) for line in text.splitlines() if line.startswith("image: ")), "")
            new.append((item_id, title + (f", with a screenshot at {image}" if image else "")))
    if not new:
        return
    from .paths import Project
    from .store import RECORDS_MODE, Store
    records_only = Store(Project(root)).settings.get("workspace_mode") == RECORDS_MODE
    suffix = "." if records_only else ". Handle these after the owner's current request, then `lae inbox done <id>`."
    emit(host, "prompt", "New from the owner (LAE web app): " + "; ".join(f"{t} ({i})" for i, t in new) + suffix)
    seen[sid] = sorted(already | {i for i, _ in new})
    seen_path.write_text(json.dumps(seen), encoding="utf-8")


def session_end(root: Path, local: Path, host: str, payload: dict) -> None:
    if mode(local) == "paused":
        return
    sid = payload.get("session_id", "")
    transcript = payload.get("transcript_path", "")
    append(local / "sessions.jsonl", {"event": "ended", "session_id": sid, "host": host, "time": now(),
                                      "transcript_path": transcript, "cwd": str(root), "branch": branch(root),
                                      "reason": payload.get("reason", "")})
    if transcript and Path(transcript).is_file():
        out = local / "sessions" / f"{sid}.txt"
        subprocess.Popen([sys.executable, "-m", "lae.sessions", "condense", host, transcript, str(out)],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **DETACHED)


def run(kind: str, host: str) -> int:
    started = time.monotonic()
    for stream in (sys.stdout, sys.stderr):  # the host reads this pipe as UTF-8 (see cli.utf8_output)
        if hasattr(stream, "reconfigure") and (stream.encoding or "").lower().replace("-", "") != "utf8":
            stream.reconfigure(encoding="utf-8", errors="replace")
    local = None
    try:
        try:
            payload = json.loads(sys.stdin.buffer.read().decode("utf-8", errors="replace") or "{}")
        except ValueError:
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        payload = normalise(payload)
        root = find_root(Path(payload.get("cwd") or os.getcwd()))
        if not root:
            return 0
        local = local_dir(root)
        if kind == "session-start":
            session_start(root, local, host, payload)
        elif kind == "prompt":
            prompt(root, local, payload, host)
        elif kind == "session-end":
            session_end(root, local, host, payload)
        elif kind == "stop":
            stop(root, local, host, payload)
        elif kind == "pre-tool":
            pre_tool(root, local, host, payload)
    except Exception:  # A hook must never break the host session; the failure is logged for `lae doctor`.
        if local is None:
            return 0
        try:
            with (local / "hook-errors.log").open("a", encoding="utf-8") as f:
                f.write(f"{now()} {kind} {host}\n{traceback.format_exc()}\n")
        except OSError:
            return 0
    try:
        append(local / "stats.jsonl", {"hook": kind, "host": host, "ms": round((time.monotonic() - started) * 1000), "time": now()})
    except OSError:
        pass
    return 0
