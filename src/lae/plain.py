"""The plain-words check on the agent's reply (shared rules, "No internal words in chat"), run by the Stop hook.

Three samples of 20 owner-facing texts stalled at 17 followable, and every miss broke a rule the skills already state:
record IDs, `lae open`, file names, "an API key" and "DNS records" with no clicks. So the words are checked where the
reply is about to reach the owner, and a reply that has them goes back to the agent once, naming each one.
The owner's own words never count: when they wrote "ORD-2" or "DNS", the reply may use it too.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

DATED = re.compile(r"\b(?:DEC|LOG|SRC|EV|STU|IN|REP|PB|ST)-\d{6}-[0-9A-HJKMNP-TV-Z]{4}\b")
RULE = re.compile(r"\bRULE-\d+\b")
# A commit: hex with both a digit and a letter, so words ("decade") and numbers ("2026120") aren't one.
HASH = re.compile(r"\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b")
FILE = re.compile(r"(?<![\w@/.:-])(?:[\w.-]+/)*[\w-]+\.(?:py|js|mjs|ts|tsx|jsx|html|css|md|json|toml|ya?ml|sh|sql|cfg|ini|lock)\b")
URL = re.compile(r"\b(?:https?://|www\.)\S+|\b[\w.+-]+@[\w-]+\.[\w.]+")
COMMAND = re.compile(r"^\$?\s*(?:lae|git|python3?|pytest|uv|pip|npm|npx|node|bash|sh|cd|curl|make|docker|brew)\b"
                     r"|^/(?:clear|compact|resume|hooks|init|config|permissions|model|status|login)\b")
SPAN = re.compile(r"`([^`\n]+)`")
FENCE = re.compile(r"```[^\n]*\n(.*?)```", re.DOTALL)
# Account and tooling words a non-coder can't act on without help ("Steps only the owner can take").
JARGON = {"API key": r"\bAPI[- ]keys?\b", "DNS": r"\bDNS\b", "environment variable": r"\benvironment variables?\b|\benv vars?\b",
          "commit": r"\b(?:un)?commit(?:s|ted|ting)?\b", "repository": r"\brepo(?:sitory|sitories|s)?\b",
          "pull request": r"\bpull requests?\b", "endpoint": r"\bendpoints?\b", "stack trace": r"\bstack traces?\b",
          "dashboard": r"\bdashboards?\b", "git": r"\bgit\b", "branch": r"\bbranch(?:es)?\b", "pushed": r"\bpush(?:ed|ing)?\b",
          "linter": r"\blinters?\b|\bformatters?\b"}
# LAE's own words, with what the owner calls them (UI-CLARITY-REQUIREMENTS.md: the owner's vocabulary).
OWN_WORDS = {r"\bproject brief\b|\bthe brief\b": "the project guide", r"\bcheckpoints?\b": "a saved point you can go back to",
             r"\blog entr(?:y|ies)\b": "the write-up of that work"}


def feature_keys(root: Path) -> list[str]:
    keys = []
    for path in (root / ".lae" / "features").glob("*/feature.md"):
        m = re.search(r"^key:\s*['\"]?([A-Z]{2,4})\b", path.read_text(encoding="utf-8", errors="replace"), re.MULTILINE)
        if m:
            keys.append(m.group(1))
    return keys


def internal_words(text: str, owner: str, keys: list[str]) -> dict[str, list[str]]:
    """The words in `text` the owner can't act on, by kind, each once and in order; those the owner used are left out."""
    said = owner.lower()
    found: dict[str, list[str]] = {}

    def add(kind: str, word: str) -> None:
        if word.lower() not in said and word not in found.setdefault(kind, []):
            found[kind].append(word)
    for block in FENCE.findall(text):
        for line in block.splitlines():
            if COMMAND.match(line.strip()):
                add("commands", line.strip().lstrip("$ ").strip())
    prose = FENCE.sub(" ", text)
    for span in SPAN.findall(prose):
        if COMMAND.match(span.strip()) or " --" in span:
            add("commands", span.strip())
    prose = URL.sub(" ", SPAN.sub(lambda m: "" if COMMAND.match(m.group(1).strip()) else m.group(1), prose))
    ids = [DATED, RULE] + ([re.compile(rf"\b(?:{'|'.join(map(re.escape, keys))})-[QSG]?\d+\b")] if keys else [])
    for pattern in ids:
        for m in pattern.finditer(prose):
            add("record IDs", m.group(0))
    for m in FILE.finditer(prose):
        add("file names", m.group(0))
    for m in HASH.finditer(prose):
        add("commit numbers", m.group(0))
    for pattern in JARGON.values():
        m = re.search(pattern, prose, re.IGNORECASE)
        if m and not re.search(pattern, owner, re.IGNORECASE):
            add("tool and account words", m.group(0))
    for pattern, plain in OWN_WORDS.items():
        m = re.search(pattern, prose, re.IGNORECASE)
        if m and not re.search(pattern, owner, re.IGNORECASE):
            add("LAE's own words", f"{m.group(0)} (say: {plain})")
    return {k: v for k, v in found.items() if v}


HOW = {"record IDs": "name each by its title",
       "commands": "do it yourself and give them what it shows (the web app's address, the result), or the plain clicks",
       "file names": "say what that part of the project does",
       "commit numbers": "say which saved point you mean, by what it holds and when",
       "tool and account words": "give the plain clicks and what to tell you back, or say in a few words what it is",
       "LAE's own words": "use the owner's word"}


def reason(found: dict[str, list[str]]) -> str:
    lines = [f"- {', '.join(f'`{w}`' if kind == 'commands' else w for w in words[:6])} ({kind}: {HOW[kind]})"
             for kind, words in found.items()]
    return ("LAE's plain-words check: the owner reads this reply, and it shows them words they can't act on:\n"
            + "\n".join(lines) + "\nSend the same reply again in plain words, keeping everything it says. If one of these "
            "is something the owner asked about or must copy exactly, keep it and say in a few words what it is.")


def last_turn(transcript: Path) -> tuple[str, str]:
    """The agent's last reply (its last text) and the owner's last message, from a Claude Code or Codex transcript's last ~400 KB."""
    with transcript.open("rb") as f:
        f.seek(0, 2)
        f.seek(max(0, f.tell() - 400_000))
        lines = f.read().decode("utf-8", errors="replace").splitlines()
    agent = owner = ""
    for raw in reversed(lines):
        try:
            item = json.loads(raw)
        except ValueError:
            continue
        role, text = _message(item)
        if role == "assistant" and text and not agent:
            agent = text
        elif role == "user" and text and not text.startswith("<"):
            owner = text
            break
    return agent, owner


def _message(item: dict) -> tuple[str, str]:
    from .sessions import _text
    if item.get("type") in ("user", "assistant"):  # Claude Code
        content = (item.get("message") or {}).get("content")
        if isinstance(content, list) and any(isinstance(c, dict) and c.get("type") == "tool_result" for c in content):
            return "tool", ""
        return item["type"], _text(content).strip()
    payload = item.get("payload") or {}  # Codex
    if item.get("type") == "response_item" and payload.get("type") == "message":
        return payload.get("role", ""), _text(payload.get("content")).strip()
    return "", ""
