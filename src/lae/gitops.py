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
