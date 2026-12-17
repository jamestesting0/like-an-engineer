"""Installing, updating and removing LAE as a person does it (harness.md §5): `lae update`, `lae uninstall`,
`lae skills`, `lae version`, and the short help a person sees.
"""

from __future__ import annotations

import difflib
import hashlib
import shutil
import subprocess
import sys
from importlib import resources
from pathlib import Path

from .paths import LaeError, read_json
from .setup import HOSTS, NAMES, SKILLS, host_installed, host_paths, receipts_dir, skill_changes

PACKAGE = "like-an-engineer"

HELP = """Like an Engineer {version}: the engineering records your AI agent keeps for you.

Get started
  setup      Connect LAE to your coding apps (Claude Code, Codex, Cursor, Antigravity)
  doctor     Check that everything works
  open       Open this project's web app

Your project
  status     Where things stand, in plain words
  guide      The project guide: what it is, how to run it, how it fits together
  coverage   What LAE has accounted for, and anything it hasn't yet
  report     A progress report you can send

Manage
  update     Update LAE and refresh your coding apps and this project
  uninstall  Remove LAE from your coding apps (your records stay)
  skills     The skills your coding apps use, and whether anyone changed them
  version    The installed version and where LAE is connected

Your agent runs the other {n} commands while it works (`lae help all` lists them).
Then say "Set up LAE for this project" in a chat with your agent."""


def installed_with_uv() -> bool:
    uv = shutil.which("uv")
    if not uv:
        return False
    listed = subprocess.run([uv, "tool", "list"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return listed.returncode == 0 and any(line.split(" ")[0] == PACKAGE for line in listed.stdout.splitlines())


def connected() -> list[str]:
    return [h for h in HOSTS if (receipts_dir() / "receipts" / f"{h}.json").is_file()]


def lae_now() -> list[str]:
    """The `lae` on PATH after an upgrade: the new version, not this already-running one."""
    found = shutil.which("lae")
    return [found] if found else [sys.executable, "-m", "lae"]


def update(local: bool) -> list[str]:
    from . import __version__
    done = []
    if not local:
        if not installed_with_uv():
            raise LaeError("This LAE wasn't installed with `uv tool install`, so `lae update` can't fetch a new version. "
                           "Update the copy you installed from, then run `lae update --local` to refresh your coding apps.")
        result = subprocess.run([shutil.which("uv"), "tool", "upgrade", PACKAGE], capture_output=True, text=True,
                                encoding="utf-8", errors="replace")
        if result.returncode != 0:
            raise LaeError("The update didn't download: " + (result.stderr or result.stdout).strip().splitlines()[-1])
        done.append(result.stdout.strip().splitlines()[-1] if result.stdout.strip() else "LAE is up to date")
    new = lae_now()
    version = subprocess.run(new + ["--version"], capture_output=True, text=True, encoding="utf-8").stdout.strip()
    if connected():
        refresh = subprocess.run(new + ["setup"], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if refresh.returncode != 0:
            reason = (refresh.stderr or refresh.stdout).strip().removeprefix("lae: ")
            if not local and version != f"lae {__version__}":
                # uv has already installed the new program; only the coding apps are left as they were.
                raise LaeError(f"LAE itself was updated to {version.removeprefix('lae ')} (was {__version__}), but "
                               f"your coding apps weren't refreshed: {reason}")
            raise LaeError("Refreshing your coding apps failed: " + reason)
        done.append(f"refreshed LAE's skills and hooks in {', '.join(NAMES[h] for h in connected())}")
        done += [line.strip().lstrip("-* ").strip() for line in refresh.stdout.splitlines()
                 if any(word in line for word in ("kept the files you added", "left retired skill",
                                                  "removed unchanged retired LAE skill"))]
    else:
        done.append("no coding app is connected yet: run `lae setup`")
    from .paths import project
    try:
        root = project().root
    except LaeError:
        root = None
    if root and (root / ".lae" / "lae.yaml").is_file():
        for step in (["migrate"], ["init"]):
            r = subprocess.run(new + step, cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if r.returncode != 0:
                raise LaeError(f"`lae {step[0]}` in this project failed: " + (r.stderr or r.stdout).strip())
        done.append("refreshed this project's records format and working agreement")
    done.append(f"{version or 'lae ' + __version__} (was {__version__}). Start a new session so your agent sees the new skills.")
    return done


def uninstall(host: str | None, program: bool) -> tuple[list[str], list[str]]:
    """What was removed, and why LAE is still in any app. An app whose settings file can't be read is left as it was
    while the others are removed; the program stays until every app is done, so this can run again."""
    from .setup import remove
    hosts = [host] if host else connected()
    done, failed = [], []
    for h in hosts:
        try:
            done += [f"{h}: {line}" for line in remove(h)]
        except LaeError as e:
            failed.append(f"LAE is still connected to {NAMES[h]}. {e}")
    if not hosts:
        done.append("LAE isn't connected to any coding app")
    if program and failed:
        failed.append("The lae program stays until LAE is removed from every app.")
    elif program and not installed_with_uv():
        failed.append("This LAE wasn't installed with `uv tool install`; remove it the way you installed it.")
    elif program:
        result = subprocess.run([shutil.which("uv"), "tool", "uninstall", PACKAGE], capture_output=True, text=True,
                                encoding="utf-8", errors="replace")
        if result.returncode != 0:
            failed.append("Removing the program failed: " + (result.stderr or result.stdout).strip())
        else:
            done.append("removed the lae program")
    done.append("Each project's .lae/ records stay, as plain Markdown you can read without LAE.")
    return done, failed


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def skill_files(name: str) -> dict[str, Path]:
    with resources.as_file(resources.files("lae") / "skills" / name) as src:
        return {p.relative_to(src).as_posix(): p for p in sorted(src.rglob("*")) if p.is_file()}


def not_shipped(host: str, name: str) -> tuple[list[str], list[str]]:
    """Files in an installed skill that LAE doesn't ship now: ones from an older LAE someone edited, and ones someone
    added. An unedited file from an older LAE is LAE's (the next update removes it); system files are no one's."""
    folder = host_paths(host)["skills"] / name
    owned = read_json(receipts_dir() / "receipts" / f"{host}.json", {}).get("files", {})
    with resources.as_file(resources.files("lae") / "skills" / name) as src:
        edited, added = skill_changes(folder, src, owned)
        older = [p for p in edited if not (src / p.relative_to(folder)).is_file()]
    return [p.relative_to(folder).as_posix() for p in older], [p.relative_to(folder).as_posix() for p in added]


def skills_status(host: str | None = None) -> list[dict]:
    """Every LAE skill in every connected coding app (or one), and whether its files are LAE's own copy."""
    out = []
    for h in [host] if host else (connected() or [x for x in HOSTS if host_installed(x)]):
        for name in SKILLS:
            folder = host_paths(h)["skills"] / name
            bundled = skill_files(name)
            if not folder.is_dir():
                out.append({"host": h, "skill": name, "state": "not installed", "changed": []})
                continue
            changed = [rel for rel, src in bundled.items() if not (folder / rel).is_file() or _sha(folder / rel) != _sha(src)]
            older, extra = not_shipped(h, name)
            changed += older + [f"{e} (added)" for e in extra]
            out.append({"host": h, "skill": name, "state": "changed" if changed else "as shipped",
                        "changed": changed, "path": str(folder)})
    return out


def skill_text(name: str, host: str | None) -> str:
    if name not in SKILLS:
        raise LaeError(f"`{name}` isn't one of LAE's skills ({', '.join(SKILLS)}).")
    if host:
        path = host_paths(host)["skills"] / name / "SKILL.md"
        if not path.is_file():
            raise LaeError(f"{name} isn't installed in {NAMES[host]}.")
        return path.read_text(encoding="utf-8")
    return skill_files(name)["SKILL.md"].read_text(encoding="utf-8")


def skill_diff(name: str, host: str) -> str:
    folder = host_paths(host)["skills"] / name
    lines = []
    for rel, src in skill_files(name).items():
        mine = folder / rel
        old = src.read_text(encoding="utf-8").splitlines()
        new = mine.read_text(encoding="utf-8").splitlines() if mine.is_file() else []
        lines += difflib.unified_diff(old, new, f"shipped/{name}/{rel}", f"{host}/{name}/{rel}", lineterm="")
    older, added = not_shipped(host, name)
    if older:
        lines.append(f"From an older LAE and changed here (LAE won't update this skill while it's here): {', '.join(older)}")
    if added:
        lines.append(f"Added here, not part of LAE (kept when LAE updates): {', '.join(added)}")
    return "\n".join(lines) or f"{name} in {NAMES[host]} is exactly as shipped."


def version_text() -> str:
    from . import __version__
    where = "installed with uv" if installed_with_uv() else f"running from {Path(__file__).resolve().parents[1]}"
    hosts = connected()
    return (f"lae {__version__} ({where})\nConnected to: " + (", ".join(NAMES[h] for h in hosts) if hosts else "no coding app yet (`lae setup`)"))
