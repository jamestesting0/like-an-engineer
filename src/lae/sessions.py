"""Reading earlier agent sessions by ID (harness.md §6): Claude Code and Codex transcripts, read-only."""

from __future__ import annotations

import json
import re
import os
import sys
from pathlib import Path

from .gitops import SECRET_TEXT
from .paths import LaeError

CAP = 40_000


def home() -> Path:
    # Normalised (`a/../home` → `home`): install receipts compare paths as text, so one spelling of the same folder
    # must not read as files someone changed.
    return Path(os.path.abspath(os.environ.get("LAE_HOME") or Path.home()))


def encode(path: Path) -> str:
    """Claude Code's folder name for a working folder: every character but a letter or digit becomes `-`
    (on Windows too: `C:\\Users\\Sam\\shop` → `C--Users-Sam-shop`)."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def _cwd_of(transcript: Path) -> str:
    try:
        with transcript.open(encoding="utf-8") as f:
            for _ in range(20):
                line = f.readline()
                if not line:
                    break
                cwd = json.loads(line).get("cwd") if line.strip() else None
                if cwd:
                    return cwd
    except (OSError, ValueError):
        pass
    return ""


def claude_dirs(root: Path) -> list[Path]:
    """This project's Claude Code session folders: its own, and its worktrees' when a transcript confirms its
    working folder is inside this project (a name prefix alone would also match `shop-other-client`)."""
    base = home() / ".claude" / "projects"
    if not base.is_dir():
        return []
    encoded = encode(root)
    found = []
    for d in base.iterdir():
        if not d.is_dir():
            continue
        if d.name == encoded:
            found.append(d)
        elif d.name.startswith(encoded + "-"):
            sample = next(iter(sorted(d.glob("*.jsonl"))), None)
            cwd = _cwd_of(sample) if sample else ""
            if cwd and (Path(cwd).resolve() == root.resolve() or Path(cwd).resolve().is_relative_to(root.resolve())):
                found.append(d)
    return found


def codex_files() -> list[Path]:
    base = home() / ".codex" / "sessions"
    return sorted(base.rglob("rollout-*.jsonl")) if base.is_dir() else []


def _first_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                return json.loads(line)
    return {}


def codex_cwd(path: Path) -> str:
    meta = _first_json(path)
    return (meta.get("payload") or {}).get("cwd", "")


def find(root: Path, session_id: str, any_project: bool = False) -> tuple[str, Path]:
    session_id = session_id.split(":")[-1]  # `claude-code:abc`, as `lae session list` prints it, means `abc`
    if not re.fullmatch(r"[A-Za-z0-9._-]+", session_id):
        raise LaeError(f"`{session_id}` isn't a session ID.")
    for d in claude_dirs(root):
        path = d / f"{session_id}.jsonl"
        if path.is_file():
            return "claude-code", path
    for path in codex_files():
        if session_id in path.name:
            if any_project or Path(codex_cwd(path) or "/").resolve().is_relative_to(root):
                return "codex", path
    for app in ("antigravity", "antigravity-cli", "antigravity-ide"):
        path = home() / ".gemini" / app / "brain" / session_id / ".system_generated" / "logs" / "transcript.jsonl"
        if path.is_file():
            return "antigravity", path
    # Cursor (and any host) says where the transcript is in the hook payload, which the session queue kept.
    from .paths import local_dir, read_jsonl
    for event in reversed(read_jsonl(local_dir(root) / "sessions.jsonl")):
        if event.get("session_id") == session_id and event.get("transcript_path") and Path(event["transcript_path"]).is_file():
            return event.get("host") or "cursor", Path(event["transcript_path"])
    if any_project:
        base = home() / ".claude" / "projects"
        for path in base.glob(f"*/{session_id}.jsonl") if base.is_dir() else []:
            return "claude-code", path
    raise LaeError(f"Couldn't find session {session_id} for this project. It may have been deleted by the host "
                   "(Claude Code keeps sessions for 30 days by default), or it belongs to another folder "
                   "(`lae session other <id>`, with the owner's OK).")


def list_project(root: Path) -> list[dict]:
    out = []
    for d in claude_dirs(root):
        for path in d.glob("*.jsonl"):
            out.append({"host": "claude-code", "session_id": path.stem, "path": str(path), "modified": path.stat().st_mtime,
                        "bytes": path.stat().st_size})
    for path in codex_files():
        cwd = codex_cwd(path)
        if cwd and Path(cwd).resolve().is_relative_to(root):
            sid = path.stem.split("-", 6)[-1] if path.stem.count("-") >= 6 else path.stem
            out.append({"host": "codex", "session_id": sid, "path": str(path), "modified": path.stat().st_mtime,
                        "bytes": path.stat().st_size})
    return sorted(out, key=lambda s: s["modified"], reverse=True)


def _text(content) -> str:
    if isinstance(content, str):
        return content
    parts = []
    for item in content or []:
        if isinstance(item, dict) and item.get("type") in ("text", "input_text", "output_text"):
            parts.append(item.get("text", ""))
    return "\n".join(parts)


def condense(host: str, path: Path, with_output: bool = False) -> str:
    lines: list[str] = []
    partial = False
    with path.open(encoding="utf-8") as f:
        for raw in f:
            try:
                item = json.loads(raw)
            except json.JSONDecodeError:
                partial = True
                continue
            if host == "claude-code":
                kind, msg = item.get("type"), item.get("message") or {}
                content = msg.get("content")
                if kind == "user":
                    if isinstance(content, list) and any(isinstance(c, dict) and c.get("type") == "tool_result" for c in content):
                        if with_output:
                            for c in content:
                                if c.get("type") == "tool_result":
                                    out = c.get("content")
                                    lines.append("    → " + (_text(out) if not isinstance(out, str) else out)[:400])
                        continue
                    text = _text(content).strip()
                    if text and not text.startswith("<"):
                        lines.append(f"USER: {text}")
                elif kind == "assistant":
                    for c in content if isinstance(content, list) else []:
                        if c.get("type") == "text" and c.get("text", "").strip():
                            lines.append(f"AGENT: {c['text'].strip()}")
                        elif c.get("type") == "tool_use":
                            arg = json.dumps(c.get("input", {}), ensure_ascii=False)
                            lines.append(f"  [tool {c.get('name')}] {arg[:200]}")
            elif host in ("cursor", "antigravity"):
                lines += _generic(item, with_output)
            else:
                payload = item.get("payload") or {}
                if item.get("type") == "response_item":
                    ptype = payload.get("type")
                    if ptype == "message" and payload.get("role") in ("user", "assistant"):
                        text = _text(payload.get("content")).strip()
                        if text and not text.startswith("<"):
                            lines.append(("USER: " if payload["role"] == "user" else "AGENT: ") + text)
                    elif ptype in ("function_call", "custom_tool_call", "local_shell_call"):
                        lines.append(f"  [tool {payload.get('name', ptype)}] {str(payload.get('arguments', ''))[:200]}")
                    elif ptype == "function_call_output" and with_output:
                        lines.append("    → " + str(payload.get("output", ""))[:400])
    text = SECRET_TEXT.sub("[hidden]", "\n".join(lines))
    if len(text) > CAP:
        half = CAP // 2
        text = text[:half] + f"\n\n… ({len(text) - CAP} characters left out from the middle) …\n\n" + text[-half:]
    if partial:
        text += "\n\n(Some lines of this transcript couldn't be read.)"
    return text


def _generic(item: dict, with_output: bool) -> list[str]:
    """Cursor and Antigravity transcripts: lines with a role and text, and tool calls by name, whatever the nesting."""
    message = item.get("message") if isinstance(item.get("message"), dict) else {}
    role = str(item.get("role") or message.get("role") or item.get("type") or "").lower()
    content = item.get("content") if "content" in item else message.get("content", item.get("text"))
    text = _text(content).strip() if content is not None else ""
    out = []
    if text and not text.startswith("<"):
        if role in ("user", "human"):
            out.append(f"USER: {text}")
        elif role in ("assistant", "model", "agent", "ai"):
            out.append(f"AGENT: {text}")
        elif with_output and role in ("tool", "tool_result", "function"):
            out.append("    → " + text[:400])
    for call in (item.get("toolCalls") or item.get("tool_calls") or ([item["toolCall"]] if isinstance(item.get("toolCall"), dict) else [])):
        if isinstance(call, dict):
            name = call.get("name") or (call.get("function") or {}).get("name") or "tool"
            args = call.get("args") or call.get("arguments") or (call.get("function") or {}).get("arguments") or ""
            out.append(f"  [tool {name}] {json.dumps(args, ensure_ascii=False)[:200] if not isinstance(args, str) else args[:200]}")
    return out


EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit", "edit_file", "search_replace", "write_to_file",
              "replace_file_content", "multi_replace_file_content", "write", "apply_patch", "str_replace_editor"}
# Shell commands that change files. LAE's own commands aren't here: what they change, LAE accounts for itself.
SHELL_WRITE = re.compile(r"\bsed\s+-i|\bperl\s+-pi|\btee\b|(^|[\s;&|(])(mv|cp|rm|touch|mkdir|truncate)\s|"
                         r"\bgit\s+(apply|checkout|restore|reset|revert|stash|am|cherry-pick)\b|"
                         r"(^|[\s;&|])\d?>>?\s*(?!/dev/null|&)[\w./~\-]")


def _tool_calls(obj):
    """Every tool call in a transcript line, whatever the host: (name, what it was given as text)."""
    if isinstance(obj, dict):
        kind = obj.get("type")
        if kind == "tool_use":  # Claude Code (and hosts using its format)
            yield obj.get("name") or "", json.dumps(obj.get("input") or {})
        elif kind in ("custom_tool_call", "function_call", "local_shell_call"):  # Codex
            yield obj.get("name") or "", str(obj.get("input") or obj.get("arguments") or obj.get("action") or "")
        for v in obj.values():
            yield from _tool_calls(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _tool_calls(v)


def edited_files(host: str, path: Path) -> bool:
    """Whether the session changed any files, so sessions that only talked can be skipped. Judged from the tool
    calls actually made, not from the transcript's text: transcripts also list the tools available (an "Edit"
    tool appears in every Claude Code session) and quote files that mention editing."""
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"tool_use"' not in line and "tool_call" not in line:
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                continue
            for name, given in _tool_calls(obj):
                if name in EDIT_TOOLS or "*** Begin Patch" in given or "apply_patch" in given:
                    return True
                if name in ("Bash", "shell", "exec_command", "local_shell") or host == "codex":
                    command = given
                    try:
                        command = json.loads(given).get("command", given) if given.startswith("{") else given
                    except ValueError:
                        pass
                    if SHELL_WRITE.search(str(command)):
                        return True
    return False


def edited_in_copy(text: str) -> bool:
    """`edited_files` for LAE's condensed copy, once the host has deleted the transcript: the copy keeps each tool
    call as `  [tool <name>] <arguments>`, cut to 200 characters."""
    for m in re.finditer(r"^  \[tool ([^\]]+)\] (.*)$", text, re.M):
        name, given = m.group(1), m.group(2)
        if name in EDIT_TOOLS or "*** Begin Patch" in given or "apply_patch" in given:
            return True
        if name in ("Bash", "shell", "exec_command", "local_shell", "shell_command") and SHELL_WRITE.search(given):
            return True
    return False


def main(argv: list[str]) -> int:
    """`python -m lae.sessions condense <host> <transcript> <out>`: run detached by the SessionEnd hook."""
    if len(argv) == 4 and argv[0] == "condense":
        host, src, out = argv[1], Path(argv[2]), Path(argv[3])
        if src.is_file():
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(condense(host, src), encoding="utf-8")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
