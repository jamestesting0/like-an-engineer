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


# Answers to `steady` git reads, kept while what each depends on stays as it was (`repo_state`): the web app's server
# asks the same questions on every page load, and each git run costs 10-15 ms. Per repository and kind of read; a
# changed state replaces the old answers.
_STEADY: dict[tuple[str, str], tuple[tuple, dict]] = {}
# What a steady read can depend on, each including those before it on its line:
#   fixed   nothing that changes (a commit's tree, where the git folder is)
#   config  the repository's own settings (its remotes)
#   head    which branch is checked out
#   tip     the commit HEAD points to
#   refs    every branch, tag and remote ref, and the commit HEAD points to
#   index   what is staged
SCOPES = ("fixed", "config", "head", "tip", "refs", "index")


def _git_dirs(root: Path) -> tuple[Path, Path] | None:
    """The repository's git folder and the folder it shares with its worktrees, found without running git."""
    dot = root / ".git"
    if dot.is_dir():
        own = dot
    elif dot.is_file():
        m = re.match(r"gitdir:\s*(.+)", dot.read_text(encoding="utf-8").strip())
        if not m:
            return None
        own = Path(m.group(1)) if Path(m.group(1)).is_absolute() else root / m.group(1)
    else:
        return None
    common = own / "commondir"
    return own, ((own / common.read_text(encoding="utf-8").strip()).resolve() if common.is_file() else own)


def _stat(path: Path) -> tuple | None:
    try:
        st = path.stat()
    except FileNotFoundError:
        return None
    return st.st_mtime_ns, st.st_size, st.st_ino


def repo_state(root: Path, scope: str = "index") -> tuple | None:
    """A fingerprint of what a git read of this `scope` (SCOPES) depends on, read from the git folder without running
    git: HEAD, the current branch's ref, every refs folder (git renames a ref into place, which touches its folder),
    packed refs, the index, the config files. Never the working tree: reads of it (`status`, `hash-object`) aren't
    steady. None when the layout isn't one this understands (a reftable repository), so nothing is kept."""
    try:
        dirs = _git_dirs(root)
        if not dirs or (dirs[1] / "reftable").exists():
            return None
        own, common = dirs
        parts: list = [str(root), scope]
        if scope == "fixed":
            return tuple(parts)
        if scope == "config":
            return (*parts, _stat(common / "config"), _stat(own / "config.worktree"))
        head = (own / "HEAD").read_text(encoding="utf-8")
        parts.append(head)
        if scope == "head":
            return tuple(parts)
        ref = common / head[5:].strip() if head.startswith("ref: ") else None
        parts += [ref.read_text(encoding="utf-8") if ref and ref.is_file() else None, _stat(common / "packed-refs")]
        if scope == "tip":
            return tuple(parts)
        for folder, _dirs, _files in os.walk(common / "refs"):
            parts.append((folder, os.stat(folder).st_mtime_ns))
        if scope == "refs":
            return tuple(parts)
        return (*parts, _stat(own / "index"))
    except OSError:
        return None


# How long to wait, try by try, for another git process to let go of the repository's lock (about 6 s in all).
GIT_LOCK_WAITS = (0.1, 0.2, 0.4, 0.8, 1.0, 1.5, 2.0, 0)
GIT_LOCKED = re.compile(r"Unable to create '[^']*\.lock': File exists")


def git(root: Path, *args: str, input: str | None = None, env: dict | None = None, check: bool = True,
        steady: str | None = None) -> str:
    """Run git in `root` and return what it printed. `steady`: a read whose answer depends only on what that scope
    names (SCOPES), never on the working tree; it is kept across calls until `repo_state` for that scope changes."""
    cache = _SNAPSHOT.get()
    key = (str(root), args, input, check) if cache is not None and env is None else None
    if key in (cache or {}):
        return cache[key]
    state = repo_state(root, steady) if steady and env is None else None
    if state is not None:
        kept = _STEADY.get((str(root), steady))
        if kept is None or kept[0] != state:
            kept = _STEADY[(str(root), steady)] = (state, {})
        if (args, input, check) in kept[1]:
            return kept[1][(args, input, check)]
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
    if state is not None and (result.returncode == 0 or not check) and repo_state(root, steady) == state:
        kept[1][(args, input, check)] = result.stdout  # unless something changed the repository meanwhile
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
        # Records are read from under the root as plain absolute paths: those need no trip to the disk (resolving
        # each one took a quarter of the web app's state at 2,000 entries). Anything else is resolved as before.
        if path.is_absolute() and ".." not in path.parts:
            try:
                return path.relative_to(self.root).as_posix()
            except ValueError:
                pass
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
    common = git(root, "rev-parse", "--git-common-dir", steady="fixed").strip()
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
