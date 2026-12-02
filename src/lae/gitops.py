"""Git: history with LAE trailers, file fingerprints, safety checks and commits of records (harness.md §4)."""

from __future__ import annotations

import fnmatch
import hashlib
import os
import re
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from .paths import LaeError, git

TRAILER = re.compile(r"^(LAE-[A-Za-z]+):\s*(.+?)\s*$", re.M)
SECRET_NAMES = [".env", ".env.*", "*.pem", "*.key", "id_rsa*", "id_ed25519*", "*.p12", "*.pfx", "credentials.json",
                "secrets.*", "*.keystore"]
SECRET_TEXT = re.compile(
    r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{40,}"
    r"|sk-(?:ant-|proj-)?[A-Za-z0-9_-]{24,}|xox[bpas]-[A-Za-z0-9-]{20,}|AIza[0-9A-Za-z_-]{35}|re_[A-Za-z0-9]{24,}"
)


@dataclass
class Commit:
    sha: str
    parents: list[str]
    time: datetime
    message: str
    files: list[str] = field(default_factory=list)
    author: str = ""

    @property
    def subject(self) -> str:
        return self.message.splitlines()[0] if self.message else ""

    def trailers(self, name: str) -> list[str]:
        values = []
        for key, value in TRAILER.findall(self.message):
            if key == name:
                values += [v.strip() for v in value.split(",") if v.strip()]
        return values


def has_head(root: Path) -> bool:
    return bool(git(root, "rev-parse", "--verify", "-q", "HEAD", check=False).strip())


@lru_cache(maxsize=8)
def _history(root: Path, head: str) -> tuple[Commit, ...]:
    out = git(root, "log", head, "--format=%x1e%H%x1f%P%x1f%cI%x1f%an%x1f%B%x1d", "--name-only", "--no-renames")
    commits = []
    for chunk in out.split("\x1e")[1:]:
        head_part, _, files_part = chunk.partition("\x1d")
        sha, parents, when, author, message = head_part.split("\x1f", 4)
        files = [line for line in files_part.splitlines() if line.strip()]
        commits.append(Commit(sha, parents.split(), datetime.fromisoformat(when), message.strip(), files, author))
    return tuple(commits)


def history(root: Path) -> list[Commit]:
    """Commits reachable from HEAD, newest first, each with the files it changed."""
    if not has_head(root):
        return []
    head = git(root, "rev-parse", "HEAD").strip()
    return list(_history(root, head))


def checkpoint_of(root: Path, log_id: str, log_path: str) -> Commit | None:
    """The commit that saved a log entry: by its `LAE-Log` trailer, else the first commit containing the file."""
    commits = history(root)
    for c in commits:
        if log_id in c.trailers("LAE-Log"):
            return c
    # Without a trailer: the first commit that contains the log file, unless LAE made it as a record commit
    # (those carry records only, so they can't be the work's checkpoint).
    for c in reversed(commits):
        if log_path in c.files and not c.trailers("LAE-Record"):
            return c
    return None


def blob_hash(root: Path, rel: str) -> str | None:
    path = root / rel
    if not path.is_file():
        return None
    return git(root, "hash-object", "--", rel).strip()


def blobs(root: Path, paths: list[str], at: str | None = None) -> dict[str, str | None]:
    """Git's content hash of each file, in the working tree or at commit `at`; None where the file is absent."""
    wanted = sorted(set(paths))
    found: dict[str, str] = {}
    # Batched so a long path list stays under Windows' command-line limit.
    for i in range(0, len(wanted), 200):
        chunk = wanted[i:i + 200]
        if at:
            for entry in git(root, "ls-tree", "-r", "-z", at, "--", *chunk).split("\0"):
                if "\t" in entry:
                    meta, rel = entry.split("\t", 1)
                    found[rel] = meta.split()[2]
        else:
            present = [p for p in chunk if (root / p).is_file()]
            if present:
                found.update(zip(present, git(root, "hash-object", "--stdin-paths", input="\n".join(present) + "\n").split()))
    return {p: found.get(p) for p in wanted}


def index_blobs(root: Path, paths: list[str]) -> dict[str, str | None]:
    """Content hashes as staged: what the next commit will contain for each path (None: not in it)."""
    wanted = sorted(set(paths))
    found: dict[str, str] = {}
    for i in range(0, len(wanted), 200):
        for entry in git(root, "ls-files", "-s", "-z", "--", *wanted[i:i + 200]).split("\0"):
            if "\t" in entry:
                meta, rel = entry.split("\t", 1)
                found[rel] = meta.split()[1]
    return {p: found.get(p) for p in wanted}


def tree_hash(root: Path, paths: list[str], at: str | None = None) -> str:
    """One fingerprint of several files: in the working tree, or at commit `at`."""
    h = hashlib.sha256()
    for rel, blob in blobs(root, paths, at).items():
        h.update(f"{rel}\0{blob or '-'}\n".encode())
    return "sha256:" + h.hexdigest()


def matches(path: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatch(path, pat) or fnmatch.fnmatch(Path(path).name, pat) for pat in patterns)


def tracked_files(root: Path) -> list[str]:
    return [f for f in git(root, "ls-files").splitlines() if f]


def expand(root: Path, patterns: list[str]) -> list[str]:
    files = tracked_files(root)
    return [f for f in files if matches(f, patterns)]


def staged_files(root: Path) -> list[str]:
    return [f for f in git(root, "diff", "--cached", "--name-only", "--no-renames").splitlines() if f]


def unstaged_changes(root: Path) -> list[str]:
    out = git(root, "status", "--porcelain", "--untracked-files=all")
    files = []
    for line in out.splitlines():
        status, path = line[:2], line[3:]
        if status[1] != " " or status == "??":
            files.append(path.split(" -> ")[-1].strip('"'))
    return files


def dirty_tracked(root: Path) -> list[str]:
    out = git(root, "status", "--porcelain", "--untracked-files=no")
    return [line[3:] for line in out.splitlines() if line.strip()]


def refused_reason(root: Path, rel: str, large_mb: float) -> str | None:
    """Why a file must not go into a checkpoint without the owner's allowance, or None."""
    if matches(rel, SECRET_NAMES) and not rel.endswith((".example", ".sample", ".template")):
        return "looks like a file of secrets"
    path = root / rel
    if not path.is_file():
        return None
    if path.stat().st_size > large_mb * 1024 * 1024:
        return f"is larger than {large_mb:g} MB"
    try:
        text = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return None
    if SECRET_TEXT.search(text):
        return "contains something that looks like a password or key"
    return None


def in_progress_operation(root: Path) -> str | None:
    gitdir = Path(git(root, "rev-parse", "--absolute-git-dir").strip())
    for marker, name in (("MERGE_HEAD", "merge"), ("REVERT_HEAD", "revert"), ("CHERRY_PICK_HEAD", "cherry-pick"),
                         ("rebase-merge", "rebase"), ("rebase-apply", "rebase")):
        if (gitdir / marker).exists():
            return name
    return None


def identity_problem(root: Path) -> str | None:
    if not git(root, "config", "user.name", check=False).strip() or not git(root, "config", "user.email", check=False).strip():
        return "git doesn't know who is making the commits. Set a name and email for this repository: " \
               "`git config user.name \"…\"` and `git config user.email \"…\"`."
    return None


def commit_paths(root: Path, paths: list[str], message: str) -> str:
    """Commit exactly `paths` in their working-tree state, without touching anything the agent staged.

    Uses a temporary index built from HEAD, then brings the real index in line for those paths only.
    """
    problem = identity_problem(root)
    if problem:
        raise LaeError(problem)
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": os.path.join(tmp, "index")}
        head = git(root, "rev-parse", "--verify", "-q", "HEAD", check=False).strip()
        if head:
            git(root, "read-tree", "HEAD", env=env)
        git(root, "add", "-A", "--", *paths, env=env)
        tree = git(root, "write-tree", env=env).strip()
        if head and tree == git(root, "rev-parse", "HEAD^{tree}").strip():
            return head
        args = ["commit-tree", tree, "-F", "-"] + (["-p", head] if head else [])
        sha = git(root, *args, input=message).strip()
    git(root, "update-ref", "HEAD", sha, *( [head] if head else [] ))
    git(root, "add", "-A", "--", *paths)
    return sha


def _git_bytes(root: Path, *args: str, input: bytes | None = None, env: dict | None = None) -> bytes:
    """git with exact bytes in and out: file contents must not pick up Windows line endings on the way."""
    import subprocess
    result = subprocess.run(["git", *args], cwd=root, input=input, capture_output=True,
                            env={**os.environ, **(env or {})})
    if result.returncode != 0:
        raise LaeError(f"git {' '.join(args[:2])} failed: {result.stderr.decode('utf-8', 'replace').strip()}")
    return result.stdout


def _entry(root: Path, rev_or_index: str, rel: str, env: dict | None = None) -> str | None:
    """A path's blob in a commit (`HEAD`) or in the index (`:`), or None where it has none."""
    if rev_or_index == ":":
        out = git(root, "ls-files", "-s", "--", rel, env=env).split()
        return out[1] if out else None
    out = git(root, "ls-tree", rev_or_index, "--", rel, check=False).split()
    return out[2] if len(out) > 2 else None


def commit_files(root: Path, changes: dict, message: str) -> str:
    """Commit LAE's own change to exactly these files, computed from HEAD, and nothing else.

    `changes` maps each path to its change: a function from the file's content (text, or None when absent) to its
    new content (None removes it). The commit is HEAD's tree with each change applied to HEAD's version of the
    file, so an edit someone made to the same file and hasn't saved stays unsaved. The index follows for these
    paths only: where nothing was staged it takes the committed content; where something was staged, the same
    change is applied to what was staged. The working tree is the caller's to write. HEAD moves only if it is still
    the commit this was built on. Returns the new commit (HEAD itself when nothing changed).
    """
    problem = identity_problem(root)
    if problem:
        raise LaeError(problem)
    head = git(root, "rev-parse", "--verify", "-q", "HEAD", check=False).strip()
    if not head:
        raise LaeError("This repository has no commits yet. Save a first commit, then try again.")

    def blob_text(blob: str | None) -> str | None:
        return None if blob is None else _git_bytes(root, "cat-file", "blob", blob).decode("utf-8")

    def stored(rel: str, text: str) -> str:
        # --path applies the file's own conversions (line endings), exactly as `git add` would.
        return _git_bytes(root, "hash-object", "-w", "--stdin", f"--path={rel}", input=text.encode("utf-8")).decode().strip()

    def put(rel: str, text: str | None, env: dict | None = None) -> None:
        if text is None:
            git(root, "update-index", "--force-remove", "--", rel, env=env)
        else:
            git(root, "update-index", "--add", "--cacheinfo", f"100644,{stored(rel, text)},{rel}", env=env)

    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": os.path.join(tmp, "index")}
        git(root, "read-tree", head, env=env)
        for rel, change in changes.items():
            put(rel, change(blob_text(_entry(root, head, rel))), env)
        tree = git(root, "write-tree", env=env).strip()
    if tree == git(root, "rev-parse", "HEAD^{tree}").strip():
        return head
    sha = git(root, "commit-tree", tree, "-p", head, "-F", "-", input=message).strip()
    git(root, "update-ref", "HEAD", sha, head)
    for rel, change in changes.items():
        staged, before = _entry(root, ":", rel), _entry(root, head, rel)
        if staged == before:
            committed = _entry(root, sha, rel)
            if committed is None:
                git(root, "update-index", "--force-remove", "--", rel)
            else:
                git(root, "update-index", "--add", "--cacheinfo", f"100644,{committed},{rel}")
        else:
            put(rel, change(blob_text(staged)))
    return sha


def remote_visibility(root: Path) -> str:
    """'private', 'public', or 'unknown' for the `origin` remote, using the GitHub CLI when present."""
    url = git(root, "remote", "get-url", "origin", check=False).strip()
    if not url:
        return "none"
    m = re.search(r"github\.com[:/]([^/]+/[^/.]+)", url)
    if not m:
        return "unknown"
    import shutil
    import subprocess
    if not shutil.which("gh"):
        return "unknown"
    result = subprocess.run(["gh", "repo", "view", m.group(1), "--json", "visibility", "-q", ".visibility"],
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
    return result.stdout.strip().lower() or "unknown"
