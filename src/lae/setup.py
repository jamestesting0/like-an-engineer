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
from datetime import datetime, timedelta
from importlib import resources
from pathlib import Path

from .init import lae_command
from .paths import LaeError, read_json, write_json
from .sessions import home

SKILLS = ("lae-init", "lae-draft", "lae-record", "lae-workflows")
RETIRED_SKILLS = ("lae-engineer", "lae-study")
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
           "freeze", "unfreeze", "recording", "index", "incident", "coverage", "ask", "session current"]
ALLOWED_EXACT = ["report", "report --for-client", "report --since-last", "report --for-client --since-last", "guide",
                 "doctor", "doctor --repo", "open", "open --no-browser", "open guide", "--help"]
# Workflows (workflows.md §10): approve is a person’s decision; install and retire can change coding-app instructions.
# None of those operations is auto-allowed.
ALLOWED += ["workflows list", "workflows status", "workflows check", "workflows candidates", "workflows new",
            "workflows propose", "workflows decline", "workflows not-now", "workflows take-edit", "workflows adopt"]
ALLOWED_EXACT += ["workflows", "workflows --json"]
# A person's yes to a proposed decision is a statement like an answer: the owner checks it (model.md §16).
ALLOWED += ["decision accept"]
# Files the operating system writes into any folder someone opens: neither LAE's nor the person's work.
SYSTEM_FILES = {".DS_Store", "Thumbs.db", "desktop.ini"}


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
    """LAE's hooks in each host's own format (Claude Code and Codex: four, with the Stop check). Antigravity has no prompt or session-end event: its Stop
    (the end of each run) stands in for the session's end, and the digest carries what the prompt hook would."""
    def call(kind: str) -> str:
        return f"{command} hook {kind} --host {host}"
    if host == "cursor":
        return {"sessionStart": [{"command": call("session-start"), "timeout": 10}],
                "beforeSubmitPrompt": [{"command": call("prompt"), "timeout": 5}],
                "sessionEnd": [{"command": call("session-end"), "timeout": 3}]}
    if host == "antigravity":
        # Antigravity's hooks reference: SessionStart and Stop list their handlers directly, with no matcher.
        return {"SessionStart": [{"type": "command", "command": call("session-start"), "timeout": 10}],
                "Stop": [{"type": "command", "command": call("session-end"), "timeout": 3}]}

    def entry(kind: str, timeout: int) -> dict:
        return {"type": "command", "command": call(kind), "timeout": timeout}
    start = {"hooks": [entry("session-start", 10)]}
    if host == "claude-code":
        start["matcher"] = "startup|resume|clear|compact"
    # Stop: the plain-words check on each reply before the owner reads it (plain.py). PreToolUse (Claude Code): git
    # by hand that discards work is refused, pointing to `lae undo` (hooks.pre_tool).
    entries = {"SessionStart": [start], "UserPromptSubmit": [{"hooks": [entry("prompt", 5)]}],
               "Stop": [{"hooks": [entry("stop", 5)]}],
               "SessionEnd": [{"hooks": [entry("session-end", 3 if host == "codex" else 2)]}]}
    if host == "claude-code":
        entries["PreToolUse"] = [{"matcher": "Bash", "hooks": [entry("pre-tool", 5)]}]
    return entries


def is_ours(item: dict) -> bool:
    hook = r'hook (session-start|prompt|stop|pre-tool|session-end) --host (' + "|".join(HOSTS) + ')$'
    commands = [h.get("command", "") for h in item.get("hooks", [])] + ([item["command"]] if "command" in item else [])
    # Case-insensitive: Windows reports the program as `lae.EXE`.
    return any(re.search(r'(^|[/\\\s"])lae(\.exe)?"? ' + hook + r'|-m lae ' + hook, c, re.I) for c in commands)


def hooks_of(settings: dict, host: str) -> dict:
    """Where a host keeps its event lists: `hooks` (Claude Code, Codex, Cursor) or LAE's own named definition
    (Antigravity, whose hooks.json is keyed by hook name)."""
    return settings.get("lae", {}) if host == "antigravity" else settings.get("hooks") or {}


def lae_forms(command: str) -> list[str]:
    """Every way an agent may start this same LAE: the command setup recorded, plain `lae`, the `lae` script beside
    the Python that runs it, and `python -m lae`. The digest names the form found when the agent runs, which can
    differ from the one found at setup (S8/M6: every LAE command prompted the owner because the two differed)."""
    import sys
    here = Path(sys.executable).parent
    script = next((str(here / name) for name in ("lae", "lae.exe") if (here / name).is_file()), None)
    forms = [command, "lae", script, f"{sys.executable} -m lae"]
    return list(dict.fromkeys(f for f in forms if f))


def help_forms() -> list[str]:
    """`lae help` in any form, and `lae <command> --help` for every command: help never runs anything (M6: an agent
    checking `lae verify --help` before using it had to ask the owner)."""
    from .cli import build_parser
    commands = build_parser()._subparsers._group_actions[0].choices
    return [f"{c} --help" for c in sorted(commands)]


def our_rules(command: str) -> set[str]:
    """Exactly the permission rules LAE adds for a given `lae` command, in each form it can be started by."""
    exact = ALLOWED_EXACT + help_forms()
    return {rule for prog in lae_forms(command) for rule in
            [f"Bash({prog} {cmd}:*)" for cmd in ALLOWED + ["help"]] + [f"Bash({prog} {cmd})" for cmd in exact]}


def without_ours(entries: list) -> list:
    """An event's entries without LAE's own commands. A command someone added to a group LAE created stays in that
    group, and a group goes only when nothing is left in it."""
    out = []
    for entry in entries:
        if "hooks" in entry:
            kept = [h for h in entry["hooks"] if not is_ours(h)]
            if kept != entry["hooks"]:
                if not kept:
                    continue
                entry = {**entry, "hooks": kept}
        elif is_ours(entry):
            continue
        out.append(entry)
    return out


def strip_ours(settings: dict, rules: set[str]) -> dict:
    """The settings without anything LAE added: its hook commands, and exactly the permission rules it wrote. A rule
    someone wrote that merely mentions a folder called `lae` is theirs and stays."""
    out = json.loads(json.dumps(settings))
    # Event lists live under `hooks` (Claude Code, Codex, Cursor) or LAE's named definition `lae` (Antigravity).
    for key in ("hooks", "lae"):
        events = out.get(key)
        if not isinstance(events, dict):
            continue
        for event in [e for e, entries in events.items() if isinstance(entries, list)]:
            events[event] = without_ours(events[event])
            if not events[event]:
                del events[event]
        if not events:
            del out[key]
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
    if host == "cursor":
        out.setdefault("version", 1)
    hooks = out.setdefault("lae" if host == "antigravity" else "hooks", {})
    for event, entries in hook_entries(host, command).items():
        hooks[event] = without_ours(hooks.get(event, [])) + entries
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


def is_hook(item) -> bool:
    """An entry in the shape `is_ours` reads: an object whose command is text and whose `hooks` list holds the same."""
    return (isinstance(item, dict) and isinstance(item.get("command", ""), str)
            and isinstance(item.get("hooks", []), list) and all(map(is_hook, item.get("hooks", []))))


def shape_problem(settings, host: str) -> str | None:
    """Which part of valid JSON isn't in the shape the app uses, where LAE reads or edits it (None when all is)."""
    if not isinstance(settings, dict):
        return "the whole file should be one { } block"
    key = "lae" if host == "antigravity" else "hooks"
    events = settings.get(key, {})
    if not isinstance(events, dict):
        return f'"{key}" should be a {{ }} block'
    for event, entries in events.items():
        if isinstance(entries, list) and not all(map(is_hook, entries)):
            return f'"{key}" → "{event}" has an entry that isn\'t a hook'
        if not isinstance(entries, list) and event in hook_entries(host, "lae"):
            return f'"{key}" → "{event}" should be a [ ] list'
    perms = settings.get("permissions", {})
    if not isinstance(perms, dict) or not all(
            isinstance(perms.get(name, []), list) and all(isinstance(r, str) for r in perms.get(name, []))
            for name in ("allow", "ask")):
        return '"permissions" should be a { } block whose "allow" and "ask" are [ ] lists of rules'
    return None


def read_settings(host: str, path: Path) -> dict:
    """A host's settings file ({} when there is none). One that isn't valid JSON, or isn't in the shape the app uses
    where LAE adds its entries, is a plain error naming it: LAE won't guess what it should say, or overwrite it."""
    if not path.is_file():
        return {}
    try:
        settings = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:  # a JSON mistake, or bytes that aren't UTF-8
        line = f" (line {e.lineno})" if isinstance(e, json.JSONDecodeError) else ""
        raise LaeError(f"{NAMES[host]}'s settings file {path} can't be read: it isn't valid JSON{line}. Correct that "
                       "(often a missing or extra comma), then run this again.") from None
    problem = shape_problem(settings, host)
    if problem:
        raise LaeError(f"{NAMES[host]}'s settings file {path} can't be read: it isn't in {NAMES[host]}'s settings "
                       f"format ({problem}). Correct that, then run this again.")
    return settings


def skill_changes(target: Path, src: Path, owned: dict) -> tuple[list[Path], list[Path]]:
    """In an installed skill folder, LAE's files someone edited and the files someone added. A file is LAE's own when
    it matches LAE's receipt or its shipped copy. A file LAE shipped, now or in an older version (by the receipt), that
    matches neither was edited; any other file is the person's. Files the system writes are neither."""
    edited, added = [], []
    for p in sorted(target.rglob("*")) if target.is_dir() else []:
        if not p.is_file() or p.name in SYSTEM_FILES:
            continue
        shipped = src / p.relative_to(target)
        if owned.get(str(p)) == sha(p) or (shipped.is_file() and sha(shipped) == sha(p)):
            continue
        (edited if shipped.is_file() or str(p) in owned else added).append(p)
    return edited, added


def retire_skills(root: Path, previous: dict, dry_run: bool) -> list[str]:
    """Remove a retired stock folder only when every file is an exact match to this host's receipt.
    Hand edits, supplementary files and unknown copies remain together, with no future claim on them."""
    out = []
    owned = previous.get("files", {})
    for name in RETIRED_SKILLS:
        folder = root / name
        if not (folder.exists() or folder.is_symlink()):
            continue
        if root.is_symlink() or folder.is_symlink() or not folder.is_dir():
            out.append(f"left retired skill {folder} untouched (not an owned folder)")
            continue
        paths = sorted(folder.rglob("*"))
        files = [p for p in paths if p.is_file()]
        if any(p.is_symlink() for p in paths) or not files or any(
                p.name not in SYSTEM_FILES and owned.get(str(p)) != sha(p) for p in files) or not any(
                p.name not in SYSTEM_FILES and str(p) in owned for p in files):
            out.append(f"left retired skill {folder} untouched (edited, added or not in LAE's receipt); "
                       "move it out of the host's skills folder yourself if you no longer want it loaded")
            continue
        out.append(f"{'remove' if dry_run else 'removed'} unchanged retired LAE skill {folder}")
        if not dry_run:
            shutil.rmtree(folder)
    return out


def setup(host: str, allow_rule: bool = False, dry_run: bool = False) -> list[str]:
    """Install or refresh LAE in one coding app. Everything is checked before anything changes, so a skill someone
    edited, or a settings file LAE can't read, stops it with nothing changed; a dry run stops the same way."""
    paths = host_paths(host)
    if not host_installed(host):
        raise LaeError(f"{NAMES[host]} doesn't seem to be installed on this computer "
                       "(no settings folder and no command found). Install it first, or choose the other host.")
    command = lae_command()
    actions = []
    receipt = {"host": host, "installed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
               "lae_command": command, "files": {}, "settings": {}, "allow_rule": allow_rule}
    previous = read_json(receipts_dir() / "receipts" / f"{host}.json", {})
    # A skills folder LAE makes goes again on removal, so the host's folder is left as it was.
    receipt["skills_root_created"] = previous.get("skills_root_created", not paths["skills"].exists())
    settings_path = paths["settings"]
    original_exists = settings_path.is_file()
    current = read_settings(host, settings_path)
    app = NAMES[host]
    with resources.as_file(resources.files("lae") / "skills") as skill_src:
        found = {name: skill_changes(paths["skills"] / name, skill_src / name, previous.get("files", {})) for name in SKILLS}
        edited = {name: changes[0] for name, changes in found.items() if changes[0]}
        if edited:
            files = ", ".join(p.relative_to(paths["skills"]).as_posix() for fs in edited.values() for p in fs[:3])
            raise LaeError(
                f"Someone changed LAE's {' and '.join(edited)} skill{'s' if len(edited) > 1 else ''} in {app} ({files}), "
                f"so LAE left your coding apps as they were. `lae skills diff {next(iter(edited))} --host {host}` "
                f"shows the changes. To keep that version, move {' and '.join(str(paths['skills'] / n) for n in edited)} "
                f"out of {app}'s skills folder (into your Documents folder, for example), then run this again. A copy "
                f"left in that folder under another name would still be loaded beside LAE's.")
        for name in SKILLS:
            target, added = paths["skills"] / name, found[name][1]
            actions.append(f"install the {name} skill in {target}")
            if added:
                actions.append(f"{'keep' if dry_run else 'kept'} the files you added to {name} in {app}: "
                               + ", ".join(p.relative_to(target).as_posix() for p in added))
            if dry_run:
                continue
            for p in [p for p in target.rglob("*") if p.is_file() and p not in added]:
                p.unlink()  # LAE's own files (an older version's too) and the system's
            shutil.copytree(skill_src / name, target, dirs_exist_ok=True)
            for rel in (p.relative_to(skill_src / name) for p in Path(skill_src / name).rglob("*") if p.is_file()):
                receipt["files"][str(target / rel)] = sha(target / rel)
    actions += retire_skills(paths["skills"], previous, dry_run)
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
    # Only the rules this setup inserted: one the person already had is theirs, and uninstall leaves it.
    had = set((current.get("permissions") or {}).get("allow") or [])
    claimed = set()
    if prior.get("written_sha") and original_exists and sha(settings_path) == prior["written_sha"]:
        # Nothing changed since LAE last wrote it: the original backup still describes what to restore.
        backup, existed = prior.get("backup"), prior.get("original_existed", True)
    elif original_exists and strip_ours(current, set(previous.get("rules") or [])) != current:
        # The file already holds LAE entries (an upgrade after someone edited it): there is no clean original
        # to back up, so removal will take LAE's entries out structurally instead of restoring bytes.
        backup = None
        if not previous:
            # LAE's hooks are here but its receipt isn't (~/.lae deleted, or settings from another computer), so
            # nothing says which rules the person had before: the ones that are exactly LAE's count as LAE's.
            claimed = our_rules(command) & had
    elif original_exists:
        backup_dir = receipts_dir() / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup = str(backup_dir / f"{host}-{datetime.now():%Y%m%d-%H%M%S}-{settings_path.name}")
        shutil.copy2(settings_path, backup)
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text(json.dumps(new, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    receipt["settings"] = {"path": str(settings_path), "backup": backup, "original_existed": existed,
                           "written_sha": sha(settings_path)}
    inserted = our_rules(command) - had if allow_rule and host == "claude-code" else set()
    receipt["rules"] = sorted(set(previous.get("rules") or []) | inserted | claimed)
    write_json(receipts_dir() / "receipts" / f"{host}.json", receipt)
    return actions


def remove(host: str) -> list[str]:
    receipt_path = receipts_dir() / "receipts" / f"{host}.json"
    receipt = read_json(receipt_path, None)
    if not receipt:
        return [f"LAE isn't installed for {host} on this computer."]
    s = receipt["settings"]
    path = Path(s["path"])
    unchanged = path.is_file() and sha(path) == s["written_sha"]
    restore = unchanged and s.get("backup") and Path(s["backup"]).is_file()
    created = unchanged and not s.get("original_existed", True)
    # Read before anything is deleted: a settings file LAE can't read stops removal with nothing changed.
    current = read_settings(host, path) if path.is_file() and not (restore or created) else None
    done = []
    kept = []
    for path_s, digest in receipt["files"].items():
        file = Path(path_s)
        if file.is_file():
            if sha(file) == digest:
                file.unlink()
            else:
                kept.append(path_s)
    for name in SKILLS:
        folder = host_paths(host)["skills"] / name
        if folder.exists():
            for p in [p for p in folder.rglob("*") if p.name in SYSTEM_FILES and p.is_file()]:
                p.unlink()
            for d in sorted((p for p in folder.rglob("*") if p.is_dir()), reverse=True):
                if not any(d.iterdir()):
                    d.rmdir()
            if not any(folder.iterdir()):
                folder.rmdir()
    root = host_paths(host)["skills"]
    if receipt.get("skills_root_created") and root.is_dir() and not any(root.iterdir()):
        root.rmdir()
    if kept:
        done.append("kept skill files someone changed: " + ", ".join(kept))
    if restore:
        shutil.copyfile(s["backup"], path)
        done.append(f"put {path} back exactly as it was")
    elif created:
        path.unlink()
        done.append(f"removed {path}, which LAE had created")
    elif current is not None:
        rules = set(receipt.get("rules") or [])
        path.write_text(json.dumps(strip_ours(current, rules), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        done.append(f"removed LAE's entries from {path}"
                    + ("" if unchanged else " (it changed after LAE set it up, so it was edited, not restored)"))
    receipt_path.unlink()
    done.append(f"removed LAE's skills and hooks for {host}")
    return done


def claude_version() -> str | None:
    if not shutil.which("claude"):
        return None
    out = subprocess.run(["claude", "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20).stdout
    m = re.search(r"(\d+\.\d+\.\d+)", out)
    return m.group(1) if m else None


def doctor(root: Path | None) -> tuple[list[str], list[str], list[str]]:
    """What works, what needs fixing, and warnings: findings that don't stop LAE working, each saying how to clear it.
    The project's own checks apply once it has LAE (`.lae/`), so before `lae init` a healthy install passes."""
    from .paths import Project
    ok, problems, warnings = [], [], []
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
        try:
            installed = hooks_installed(host)
        except LaeError as e:
            problems.append(f"{host}: {e}")
        else:
            if installed:
                ok.append(f"{host}: hooks installed in {settings}")
            else:
                problems.append(f"{host}: hooks missing in {settings}; run `lae setup --host {host}`.")
        if receipt["lae_command"] != command:
            problems.append(f"{host}: hooks point to {receipt['lae_command']}, but LAE is now at {command}; run `lae setup` again.")
    claude_md = root / "CLAUDE.md" if root else None
    imports = bool(claude_md and claude_md.is_file()) and any(
        mark in claude_md.read_text(encoding="utf-8") for mark in ("lae:begin", "@AGENTS.md"))
    # Claude Code's version matters only where LAE is connected to it.
    version = claude_version() if (receipts_dir() / "receipts" / "claude-code.json").is_file() else None
    if version and tuple(int(x) for x in version.split(".")) < (2, 1, 277):
        if imports:
            warnings.append(f"Claude Code {version} reads AGENTS.md only because this project's CLAUDE.md imports it, so "
                            "LAE works here. Updating Claude Code clears this warning.")
        else:
            problems.append(f"Claude Code {version} reads AGENTS.md only when CLAUDE.md imports it; update Claude Code "
                            "or add `@AGENTS.md` to CLAUDE.md.")
    elif version:
        ok.append(f"Claude Code {version}")
    if not (root and Project(root).exists()):
        return ok, problems, warnings
    if claude_md.is_file() and not imports:
        problems.append("CLAUDE.md exists without the LAE block, so Claude Code may skip AGENTS.md; run `lae init`.")
    for name in ("CLAUDE.local.md", "AGENTS.override.md"):
        if (root / name).is_file():
            problems.append(f"{name} exists and may hide the working agreement from the agent.")
    # Skills in the person's own folders differ from computer to computer, so the names are checked here too.
    from .store import Store
    from .workflows import personal_collisions
    problems += personal_collisions(Store(Project(root)))
    local = Project(root).local
    log = local / "hook-errors.log"
    if log.is_file() and log.stat().st_size:
        entries = hook_errors(local)
        which = "<app>"
        what = f"errors in {log}"
        if entries:
            when, kind, which = entries[-1]
            what = (f"{len(entries)} error{'' if len(entries) == 1 else 's'} in {log}, the latest on "
                    f"{when[:16].replace('T', ' ')} ({kind}, {NAMES.get(which, which)})")
        warnings.append(f"Hooks logged {what}. `lae doctor --host {which}` shows whether that still happens; delete "
                        "that file to clear this warning.")
    return ok, problems, warnings


def hooks_installed(host: str) -> bool:
    """LAE's hook for every event it uses, in the shape the host reads (Cursor's event names, Antigravity's handlers
    listed directly under each event), not only Claude Code's. A settings file that isn't valid JSON is an error."""
    found = hooks_of(read_settings(host, host_paths(host)["settings"]), host)
    expected = hook_entries(host, "lae")
    return all(any(is_ours(e) and ("hooks" in e) == ("hooks" in expected[event][0]) for e in found.get(event, []))
               for event in expected)


# hooks.py writes this line above each traceback in hook-errors.log.
ERROR_ENTRY = re.compile(r"^(\d{4}-\d\d-\d\dT\S+) (session-start|prompt|stop|pre-tool|session-end) (\S+)$")


def hook_errors(local: Path) -> list[tuple[str, str, str]]:
    """The errors the hooks logged, oldest first: (time, hook, host)."""
    path = local / "hook-errors.log"
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return [m.groups() for m in map(ERROR_ENTRY.match, lines) if m]


def failed_last_time(runs: list[dict], errors: list[str]) -> bool:
    """Whether a hook's latest run logged an error. Both logs keep whole seconds, so an error counts when it's no
    older than that run's start, give or take a second."""
    if not runs or not runs[-1].get("time"):
        return False
    start = datetime.fromisoformat(runs[-1]["time"]) - timedelta(milliseconds=runs[-1]["ms"] + 1000)
    return any(datetime.fromisoformat(t) >= start for t in errors)


def capability(root: Path | None, host: str) -> tuple[list[tuple[str, str]], list[str]]:
    """The capability check (harness.md §5): rows of (state, what's checked), and how to fix each failure. A row is
    "pass" once seen working, "not yet" with no evidence either way, "FAIL" when something isn't installed or the
    evidence shows it failing (a crash, a slow start), and "n/a" for an event this host doesn't have. The session
    rows need a project with LAE: until `lae init`, the hooks record nothing there."""
    from .paths import Project, read_jsonl
    paths = host_paths(host)
    fixes = []
    skills_ok = all((paths["skills"] / n / "SKILL.md").is_file() for n in SKILLS)
    try:
        hooks_ok = hooks_installed(host)
    except LaeError as e:
        hooks_ok = False
        fixes.append(str(e))
    if not skills_ok or not (hooks_ok or fixes):
        fixes.append(f"run `lae setup --host {host}`.")
    rows = [("pass" if skills_ok else "FAIL", "skills installed"),
            ("pass" if hooks_ok else "FAIL", f"hooks installed in {paths['settings']}")]
    if not (root and Project(root).exists()):
        return rows, fixes
    local = Project(root).local
    sessions = [s for s in read_jsonl(local / "sessions.jsonl") if s.get("host") == host]
    runs = [r for r in read_jsonl(local / "stats.jsonl") if r.get("host") == host]
    errors = [e for e in hook_errors(local) if e[2] == host]

    def evidence(kind: str, seen: bool) -> str:
        if failed_last_time([r for r in runs if r.get("hook") == kind], [t for t, k, _h in errors if k == kind]):
            fixes.append(f"LAE's {kind} hook failed the last time {NAMES[host]} ran it; the newest error in "
                         f"{local / 'hook-errors.log'} says why. Once that's fixed, run this again after the next session.")
            return "FAIL"
        return "pass" if seen else "not yet"

    rows.append((evidence("session-start", any(s.get("event") == "started" for s in sessions)),
                 "a session start was recorded (digest delivered)"))
    has_prompt = "hook prompt " in json.dumps(hook_entries(host, "lae"))
    rows.append((evidence("prompt", any(r.get("hook") == "prompt" for r in runs)) if has_prompt else "n/a",
                 "a message reached the prompt hook"))
    rows.append((evidence("session-end", any(s.get("event") == "ended" and not s.get("unexpected") for s in sessions)),
                 "a session end was recorded"))
    # The latest start decides, so the row recovers once starts are quick again.
    starts = [r for r in runs if r.get("hook") == "session-start"]
    budget = "not yet" if not starts else "pass" if starts[-1]["ms"] < 1500 else "FAIL"
    if budget == "FAIL":
        fixes.append(f"LAE's session start took {starts[-1]['ms'] / 1000:.1f} s the last time (the limit is 1.5 s). Run "
                     "this again after the next session; if it stays slow, `lae stats` shows the timings to report.")
    rows.append((budget, "hooks within budget (session start under 1.5 s)"))
    from .store import Store
    from .workflows import HOST_FOLDERS, host_missing
    count, missing = host_missing(Store(Project(root)), host)
    if count:
        rows.append(("FAIL" if missing else "pass",
                     f"the project's workflows are in {' or '.join(HOST_FOLDERS[host])}, where {NAMES[host]} reads them"))
        if missing:
            fixes.append(f"{NAMES[host]} can't see every workflow: {', '.join(missing)} "
                         f"{'is' if len(missing) == 1 else 'are'} missing. `git checkout HEAD -- {' '.join(missing)}` "
                         "puts the committed copies back; `lae workflows status` shows anything else.")
    return rows, fixes
