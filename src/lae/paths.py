"""Where things live: the repository, its `.lae/` records and LAE's local state."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


class LaeError(Exception):
    """An error the CLI reports to the agent in plain words, with exit code 1."""


# Inside `git_snapshot()` each git read runs once and its answer is reused. For building one picture of the project
# (the web app's state), which asks git the same questions dozens of times and writes nothing. Per thread: another
# request, such as a save, never sees these answers.
_SNAPSHOT: ContextVar[dict | None] = ContextVar("git_snapshot", default=None)


@contextmanager
def git_snapshot():
    token = _SNAPSHOT.set({})
    try:
        yield
    finally:
        _SNAPSHOT.reset(token)


def snapshot_cache() -> dict | None:
    """The open snapshot's answers, for other reads of git's state that are worth computing once (gitops)."""
    return _SNAPSHOT.get()


# How long to wait, try by try, for another git process to let go of the repository's lock (about 6 s in all).
GIT_LOCK_WAITS = (0.1, 0.2, 0.4, 0.8, 1.0, 1.5, 2.0, 0)
GIT_LOCKED = re.compile(r"Unable to create '[^']*\.lock': File exists")


def git(root: Path, *args: str, input: str | None = None, env: dict | None = None, check: bool = True) -> str:
    cache = _SNAPSHOT.get()
    key = (str(root), args, input, check) if cache is not None and env is None else None
    if key in (cache or {}):
        return cache[key]
    # core.quotePath=false: file names with non-ASCII letters come back as they are, not as "pr\303\274f.py".
    for wait in GIT_LOCK_WAITS:
        result = subprocess.run(
            ["git", "-c", "core.quotePath=false", *args], cwd=root, input=input, capture_output=True, text=True,
            encoding="utf-8", errors="surrogateescape", env={**os.environ, **(env or {})},
        )
        # Another git process (an editor's git view, the web app, a hook) holds the repository's lock for a moment;
        # git stops before changing anything, so the same command is tried again once it has let go.
        if result.returncode == 0 or not GIT_LOCKED.search(result.stderr):
            break
        time.sleep(wait)
    if check and result.returncode != 0:
        raise LaeError(f"git {' '.join(args[:2])} failed: {result.stderr.strip() or result.stdout.strip()}")
    if key is not None:
        cache[key] = result.stdout
    return result.stdout


def find_root(start: Path | None = None) -> Path:
    start = (start or Path.cwd()).resolve()
    if not shutil.which("git"):
        raise LaeError("git isn't installed on this computer. LAE keeps its records with git; install it first.")
    result = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=start, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise LaeError("This folder isn't a git repository. LAE keeps its records with git; run `git init` first.")
    return Path(result.stdout.strip())


@dataclass(frozen=True)
class Project:
    root: Path

    @property
    def lae(self) -> Path:
        return self.root / ".lae"

    @property
    def local(self) -> Path:
        """Local state shared by all worktrees and never committed (model.md §13): `<git dir>/lae`, or a
        temporary stand-in when a sandbox makes the git folder read-only (Codex's workspace-write mode)."""
        return local_dir(self.root)

    @property
    def git_writable(self) -> bool:
        return local_dir(self.root) == git_local(self.root)

    def rel(self, path: Path) -> str:
        return path.resolve().relative_to(self.root).as_posix()

    def exists(self) -> bool:
        return (self.lae / "lae.yaml").is_file()

    def require(self) -> "Project":
        if not self.exists():
            raise LaeError("No LAE records here yet. Run `lae init` (or ask your agent to set up LAE).")
        return self


def project(start: Path | None = None) -> Project:
    return Project(find_root(start))


def read_json(path: Path, default):
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def replace_file(tmp: Path, path: Path) -> None:
    """Move a finished temporary file into place. On Windows this fails while another process (the web app,
    a hook) has the old file open for a moment, so it retries briefly before giving up."""
    for attempt in range(20):
        try:
            tmp.replace(path)
            return
        except PermissionError:
            if os.name != "nt" or attempt == 19:
                raise
            time.sleep(0.05)


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    replace_file(tmp, path)


def append_jsonl(path: Path, item: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    items = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            items.append(json.loads(line))
    return items


def git_local(root: Path) -> Path:
    common = git(root, "rev-parse", "--git-common-dir").strip()
    return (root / common).resolve() / "lae"


def writable(folder: Path) -> bool:
    """Whether files can really be created here (a sandbox can refuse writes that permissions would allow)."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / f".probe-{os.getpid()}"
        probe.write_text("", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


HOOK_FILES = ("sessions.jsonl", "mode.json", "prompt-seen.json", "web.json", "allowed-once.json", "adoption.json",
              "survey.json", "stats.jsonl")


@lru_cache(maxsize=None)
def local_dir(root: Path) -> Path:
    main = git_local(root)
    if writable(main):
        return main
    # Read-only git folder: work from a temporary copy of the small state files the hooks keep, so commands
    # still see the recording mode and the session queue. What's written here is lost later; the records
    # themselves live in .lae/, which stays writable.
    stand_in = Path(tempfile.gettempdir()) / "lae-local" / hashlib.sha256(str(root).encode()).hexdigest()[:12]
    stand_in.mkdir(parents=True, exist_ok=True)
    for name in HOOK_FILES:
        if (main / name).is_file() and not (stand_in / name).exists():
            shutil.copy2(main / name, stand_in / name)
    return stand_in


READ_ONLY_GIT = ("Git's folder is read-only here (a sandbox, such as Codex's workspace-write mode), so this can't be "
                 "saved to git. Run this same command again with the owner's approval to run outside the sandbox. "
                 "To stop these prompts for this project, `lae doctor --host codex` shows the one setting to add.")


@contextmanager
def write_lock(local: Path, wait_s: float = 15.0):
    """One writer at a time across the CLI and the web server (model.md §18)."""
    path = local / "write.lock"
    deadline = time.monotonic() + wait_s
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            try:
                # A process killed mid-write can't remove its lock; after ten minutes it is certainly gone.
                if time.time() - path.stat().st_mtime > 600:
                    path.unlink(missing_ok=True)
                    continue
            except FileNotFoundError:
                continue
            if time.monotonic() > deadline:
                raise LaeError("Another LAE command is still writing the records. Try again in a moment.")
            time.sleep(0.05)
    os.write(fd, str(os.getpid()).encode())
    os.close(fd)
    try:
        yield
    finally:
        path.unlink(missing_ok=True)
