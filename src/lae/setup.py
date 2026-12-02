"""Installing LAE into a host (harness.md §5): skills, hooks and the optional allow rule, with receipts.

Every file LAE writes is recorded with its hash; settings files are backed up first, so removal can put
them back byte for byte.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from datetime import datetime
from importlib import resources
from pathlib import Path

from .init import lae_command
from .paths import LaeError, read_json, write_json
from .sessions import home

SKILLS = ("lae-init", "lae-draft", "lae-record", "lae-engineer")
HOSTS = ("claude-code", "codex", "cursor", "antigravity")
NAMES = {"claude-code": "Claude Code", "codex": "Codex", "cursor": "Cursor", "antigravity": "Antigravity"}
# The optional allow rule (cli.md, Permissions). ALLOWED commands only read or write `.lae/` records with any of
# their flags, so they're allowed as prefixes. Commands with a risky flag (`report --out`, `guide --export`,
# `doctor --host`, `open --new-token`) are allowed only in these exact forms: a prefix rule plus an "ask" rule
# for the risky flag can be sidestepped by putting another flag first.
ALLOWED = ["status", "list", "show", "search", "context", "trace", "impact", "questions", "stats", "digest", "diff",
           "check", "map", "session list", "session show", "session mark", "history", "survey", "adopt",
           "playbook status", "playbook draft", "playbook reject", "inbox", "checkpoint list", "new", "log set", "study", "next",
           "answer", "confirm", "stage", "drop", "plan-changes", "reason", "pref", "rule", "learned", "health",
           "freeze", "unfreeze", "recording", "index", "incident", "coverage"]
ALLOWED_EXACT = ["report", "report --for-client", "report --since-last", "report --for-client --since-last", "guide",
                 "doctor", "doctor --repo", "open", "open --no-browser", "open guide", "--help"]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def receipts_dir() -> Path:
    return home() / ".lae"


def host_paths(host: str) -> dict:
    h = home()
    if host == "claude-code":
        return {"skills": h / ".claude" / "skills", "settings": h / ".claude" / "settings.json"}
    if host == "codex":
        return {"skills": h / ".agents" / "skills", "settings": h / ".codex" / "hooks.json"}
    if host == "cursor":
        return {"skills": h / ".cursor" / "skills", "settings": h / ".cursor" / "hooks.json"}
    if host == "antigravity":
        return {"skills": h / ".gemini" / "config" / "skills", "settings": h / ".gemini" / "config" / "hooks.json"}
    raise LaeError(f"Unknown host `{host}`. Choose {', '.join(HOSTS)}.")


def hook_entries(host: str, command: str) -> dict:
    """LAE's three hooks in each host's own format. Antigravity has no prompt or session-end event: its Stop
    (the end of each run) stands in for the session's end, and the digest carries what the prompt hook would."""
    def call(kind: str) -> str:
        return f"{command} hook {kind} --host {host}"
    if host == "cursor":
        return {"sessionStart": [{"command": call("session-start"), "timeout": 10}],
                "beforeSubmitPrompt": [{"command": call("prompt"), "timeout": 5}],
                "sessionEnd": [{"command": call("session-end"), "timeout": 3}]}
    if host == "antigravity":
        return {"SessionStart": [{"hooks": [{"type": "command", "command": call("session-start"), "timeout": 10}]}],
                "Stop": [{"hooks": [{"type": "command", "command": call("session-end"), "timeout": 3}]}]}

    def entry(kind: str, timeout: int) -> dict:
        return {"type": "command", "command": call(kind), "timeout": timeout}
    start = {"hooks": [entry("session-start", 10)]}
    if host == "claude-code":
        start["matcher"] = "startup|resume|clear|compact"
    return {"SessionStart": [start], "UserPromptSubmit": [{"hooks": [entry("prompt", 5)]}],
            "SessionEnd": [{"hooks": [entry("session-end", 3 if host == "codex" else 2)]}]}


def is_ours(item: dict) -> bool:
    hook = r'hook (session-start|prompt|session-end) --host (' + "|".join(HOSTS) + ')$'
    commands = [h.get("command", "") for h in item.get("hooks", [])] + ([item["command"]] if "command" in item else [])
    # Case-insensitive: Windows reports the program as `lae.EXE`.
    return any(re.search(r'(^|[/\\\s"])lae(\.exe)?"? ' + hook + r'|-m lae ' + hook, c, re.I) for c in commands)


def hooks_of(settings: dict, host: str) -> dict:
    """Where a host keeps its event lists: `hooks` (Claude Code, Codex, Cursor) or LAE's own named definition
    (Antigravity, whose hooks.json is keyed by hook name)."""
    return settings.get("lae", {}) if host == "antigravity" else settings.get("hooks") or {}


def our_rules(command: str) -> set[str]:
    """Exactly the permission rules LAE adds for a given `lae` command (and for plain `lae`)."""
    return {rule for prog in (command, "lae") for rule in
            [f"Bash({prog} {cmd}:*)" for cmd in ALLOWED] + [f"Bash({prog} {cmd})" for cmd in ALLOWED_EXACT]}


def strip_ours(settings: dict, rules: set[str]) -> dict:
    """The settings without anything LAE added: its hooks, and exactly the permission rules it wrote. A rule
    someone wrote that merely mentions a folder called `lae` is theirs and stays."""
    out = json.loads(json.dumps(settings))
    if isinstance(out.get("lae"), dict) and all(is_ours(e) for entries in out["lae"].values()
                                                 if isinstance(entries, list) for e in entries):
        del out["lae"]  # Antigravity: LAE's named hook definition
    hooks = out.get("hooks") or {}
    for event in list(hooks):
        hooks[event] = [e for e in hooks[event] if not is_ours(e)]
        if not hooks[event]:
            del hooks[event]
    if "hooks" in out and not hooks:
        del out["hooks"]
    perms = out.get("permissions") or {}
    for name in ("allow", "ask"):
        if name in perms:
            perms[name] = [r for r in perms[name] if r not in rules]
            if not perms[name]:
                del perms[name]
    if "permissions" in out and not perms:
        del out["permissions"]
    return out


def merged_settings(settings: dict, host: str, command: str, allow_rule: bool) -> dict:
    out = json.loads(json.dumps(settings))
    if host == "antigravity":
        out["lae"] = hook_entries(host, command)
        return out
    if host == "cursor":
        out.setdefault("version", 1)
    hooks = out.setdefault("hooks", {})
    for event, entries in hook_entries(host, command).items():
        existing = [e for e in hooks.get(event, []) if not is_ours(e)]
        hooks[event] = existing + entries
    if allow_rule and host == "claude-code":
        perms = out.setdefault("permissions", {})
        current = perms.setdefault("allow", [])
        current += sorted(our_rules(command) - set(current))
    return out


def host_installed(host: str) -> bool:
    folder = {"claude-code": ".claude", "codex": ".codex", "cursor": ".cursor", "antigravity": ".gemini"}[host]
    commands = {"claude-code": ["claude"], "codex": ["codex"], "cursor": ["cursor-agent", "cursor"],
                "antigravity": ["agy", "antigravity"]}[host]
    return (home() / folder).is_dir() or any(shutil.which(c) for c in commands)


def setup(host: str, allow_rule: bool = False, dry_run: bool = False) -> list[str]:
    paths = host_paths(host)
    if not host_installed(host):
        raise LaeError(f"{NAMES[host]} doesn't seem to be installed on this computer "
                       "(no settings folder and no command found). Install it first, or choose the other host.")
    command = lae_command()
    actions = []
    receipt = {"host": host, "installed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
               "lae_command": command, "files": {}, "settings": {}, "allow_rule": allow_rule}
    previous = read_json(receipts_dir() / "receipts" / f"{host}.json", {})
    skill_src = resources.files("lae") / "skills"
    for name in SKILLS:
        target = paths["skills"] / name
        actions.append(f"install the {name} skill in {target}")
        if dry_run:
            continue
        with resources.as_file(skill_src / name) as src:
            added = []
            if target.exists():
                owned = previous.get("files", {})
                # A file is LAE's if LAE wrote it (by receipt) or it's identical to LAE's own copy. Someone's edit to
                # one of LAE's files is never overwritten; a file someone added (their own notes) is kept in place.
                foreign = [p for p in target.rglob("*") if p.is_file() and owned.get(str(p)) != sha(p)
                           and not ((src / p.relative_to(target)).is_file() and sha(src / p.relative_to(target)) == sha(p))]
                edited = [p for p in foreign if (src / p.relative_to(target)).is_file()]
                if edited:
                    raise LaeError(f"Someone changed LAE's {name} skill here ({', '.join(p.relative_to(target).as_posix() for p in edited[:3])}), "
                                   f"so LAE won't overwrite it. See how with `lae skills diff {name} --host {host}`. To keep "
                                   "your version, rename that folder, then run this again to install LAE's beside it.")
                added = foreign
                for p in target.rglob("*"):
                    if p.is_file() and p not in added:
                        p.unlink()
            shutil.copytree(src, target, dirs_exist_ok=True)
            if added:
                actions.append(f"kept the files you added to {name}: {', '.join(p.relative_to(target).as_posix() for p in added)}")
            for rel in (p.relative_to(src) for p in Path(src).rglob("*") if p.is_file()):
                receipt["files"][str(target / rel)] = sha(target / rel)
    settings_path = paths["settings"]
    original_exists = settings_path.is_file()
    current = json.loads(settings_path.read_text(encoding="utf-8")) if original_exists else {}
    new = merged_settings(current, host, command, allow_rule)
    actions.append(f"add LAE's hooks to {settings_path}" + (" and the allow rule" if allow_rule and host == "claude-code" else ""))
    if host == "codex":
        actions.append("then approve the LAE hooks in Codex with `/hooks` (Codex asks once for each changed hook)")
    if host == "cursor":
        actions.append("then start a new Cursor chat (or restart Cursor) so it loads the hooks")
    if host == "antigravity":
        actions.append("Antigravity has no prompt or session-end event: LAE uses its Stop event, and the digest at each "
                       "session start carries what's new from the web app")
    if dry_run:
        return actions
    backup = None
    prior = previous.get("settings", {})
    existed = original_exists
    if prior.get("written_sha") and original_exists and sha(settings_path) == prior["written_sha"]:
        # Nothing changed since LAE last wrote it: the original backup still describes what to restore.
        backup, existed = prior.get("backup"), prior.get("original_existed", True)
    elif original_exists and strip_ours(current, set(previous.get("rules") or [])) != current:
        # The file already holds LAE entries (an upgrade after someone edited it): there is no clean original
        # to back up, so removal will take LAE's entries out structurally instead of restoring bytes.
        backup = None
    elif original_exists:
        backup_dir = receipts_dir() / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup = str(backup_dir / f"{host}-{datetime.now():%Y%m%d-%H%M%S}-{settings_path.name}")
        shutil.copy2(settings_path, backup)
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text(json.dumps(new, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    receipt["settings"] = {"path": str(settings_path), "backup": backup, "original_existed": existed,
                           "written_sha": sha(settings_path)}
    # Only the rules this setup inserted: one the person already had is theirs, and uninstall leaves it.
    had = set((current.get("permissions") or {}).get("allow") or [])
    inserted = our_rules(command) - had if allow_rule and host == "claude-code" else set()
    receipt["rules"] = sorted(set(previous.get("rules") or []) | inserted)
    write_json(receipts_dir() / "receipts" / f"{host}.json", receipt)
    return actions


def remove(host: str) -> list[str]:
    receipt_path = receipts_dir() / "receipts" / f"{host}.json"
    receipt = read_json(receipt_path, None)
    if not receipt:
        return [f"LAE isn't installed for {host} on this computer."]
    done = []
    kept = []
    for path_s, digest in receipt["files"].items():
        path = Path(path_s)
        if path.is_file():
            if sha(path) == digest:
                path.unlink()
            else:
                kept.append(path_s)
    for name in SKILLS:
        folder = host_paths(host)["skills"] / name
        if folder.exists():
            for d in sorted((p for p in folder.rglob("*") if p.is_dir()), reverse=True):
                if not any(d.iterdir()):
                    d.rmdir()
            if not any(folder.iterdir()):
                folder.rmdir()
    if kept:
        done.append("kept skill files someone changed: " + ", ".join(kept))
    s = receipt["settings"]
    path = Path(s["path"])
    unchanged = path.is_file() and sha(path) == s["written_sha"]
    if unchanged and s.get("backup") and Path(s["backup"]).is_file():
        shutil.copyfile(s["backup"], path)
        done.append(f"put {path} back exactly as it was")
    elif unchanged and not s.get("original_existed", True):
        path.unlink()
        done.append(f"removed {path}, which LAE had created")
    elif path.is_file():
        rules = set(receipt.get("rules") or [])
        path.write_text(json.dumps(strip_ours(json.loads(path.read_text(encoding="utf-8")), rules), indent=2, ensure_ascii=False) + "\n",
                        encoding="utf-8")
        done.append(f"removed LAE's entries from {path} (it changed after LAE set it up, so it was edited, not restored)")
    receipt_path.unlink()
    done.append(f"removed LAE's skills and hooks for {host}")
    return done


def claude_version() -> str | None:
    if not shutil.which("claude"):
        return None
    out = subprocess.run(["claude", "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20).stdout
    m = re.search(r"(\d+\.\d+\.\d+)", out)
    return m.group(1) if m else None


def doctor(root: Path | None) -> tuple[list[str], list[str]]:
    ok, problems = [], []
    command = lae_command()
    ok.append(f"LAE command: {command}")
    for host in HOSTS:
        receipt = read_json(receipts_dir() / "receipts" / f"{host}.json", None)
        if not receipt:
            continue
        missing = [p for p, d in receipt["files"].items() if not Path(p).is_file()]
        if missing:
            problems.append(f"{host}: {len(missing)} skill files are missing; run `lae setup --host {host}` again.")
        settings = Path(receipt["settings"]["path"])
        hooks_ok = hooks_installed(host)
        (ok if hooks_ok else problems).append(f"{host}: hooks {'installed' if hooks_ok else 'missing'} in {settings}")
        if receipt["lae_command"] != command:
            problems.append(f"{host}: hooks point to {receipt['lae_command']}, but LAE is now at {command}; run `lae setup` again.")
    version = claude_version()
    if version:
        if tuple(int(x) for x in version.split(".")) < (2, 1, 277):
            problems.append(f"Claude Code {version} reads AGENTS.md only when CLAUDE.md imports it; update Claude Code "
                            "or add `@AGENTS.md` to CLAUDE.md.")
        else:
            ok.append(f"Claude Code {version}")
    if root:
        claude_md = root / "CLAUDE.md"
        if claude_md.is_file() and "lae:begin" not in claude_md.read_text(encoding="utf-8") and \
                "@AGENTS.md" not in claude_md.read_text(encoding="utf-8"):
            problems.append("CLAUDE.md exists without the LAE block, so Claude Code may skip AGENTS.md; run `lae init`.")
        for name in ("CLAUDE.local.md", "AGENTS.override.md"):
            if (root / name).is_file():
                problems.append(f"{name} exists and may hide the working agreement from the agent.")
        from .paths import Project
        local = Project(root).local
        errors = local / "hook-errors.log"
        if errors.is_file() and errors.stat().st_size:
            problems.append(f"Hooks have logged errors: {errors}")
    return ok, problems


def hooks_installed(host: str) -> bool:
    """LAE's hook for every event it uses, in the host's own format (Cursor's event names, Antigravity's named
    definition), not only Claude Code's."""
    path = host_paths(host)["settings"]
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except ValueError:
        return False
    found = hooks_of(data, host)
    return all(any(is_ours(e) for e in found.get(event, [])) for event in hook_entries(host, "lae"))


def capability(root: Path | None, host: str) -> list[tuple[str, bool | None]]:
    """What's installed for this host (True or False), then evidence from its sessions in this project that each part
    works: True once seen, None while not seen yet (a host that hasn't run here isn't broken)."""
    from .paths import Project, read_jsonl
    paths = host_paths(host)
    rows: list[tuple[str, bool | None]] = [
        ("skills installed", all((paths["skills"] / n / "SKILL.md").is_file() for n in SKILLS)),
        (f"hooks installed in {paths['settings']}", hooks_installed(host))]
    if not root:
        return rows
    local = Project(root).local
    sessions = [s for s in read_jsonl(local / "sessions.jsonl") if s.get("host") == host]
    stats = [s for s in read_jsonl(local / "stats.jsonl") if s.get("host") == host]
    seen = [
        ("a session start was recorded (digest delivered)", any(s.get("event") == "started" for s in sessions)),
        ("a message reached the prompt hook", any(s.get("hook") == "prompt" for s in stats)),
        ("a session end was recorded", any(s.get("event") == "ended" and not s.get("unexpected") for s in sessions)),
        ("hooks within budget (session start under 1.5 s)",
         bool(stats) and all(s["ms"] < 1500 for s in stats if s.get("hook") == "session-start")),
    ]
    return rows + [(name, True if seen_ok else None) for name, seen_ok in seen]
