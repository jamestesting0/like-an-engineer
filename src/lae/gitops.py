"""Git: history with LAE trailers, file fingerprints, safety checks and commits of records (harness.md §4)."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from .paths import LaeError, git, repo_state, snapshot_cache

TRAILER = re.compile(r"^(LAE-[A-Za-z]+):\s*(.+?)\s*$", re.M)
SECRET_NAMES = [".env", ".env.*", "*.pem", "*.key", "id_rsa*", "id_ed25519*", "*.p12", "*.pfx", "credentials.json",
                "secrets.*", "*.keystore"]
# Each key starts a word ("flask-mega-tutorial-…" holds "sk-mega-tutorial…"), and a key has a digit in it.
SECRET_TEXT = re.compile(
    r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----|(?<![\w-])(?:AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{36}"
    r"|github_pat_[A-Za-z0-9_]{40,}|sk-(?:ant-|proj-)?(?=[A-Za-z_-]*\d)[A-Za-z0-9_-]{24,}|xox[bpas]-[A-Za-z0-9-]{20,}"
    r"|AIza[0-9A-Za-z_-]{35}|re_(?=[A-Za-z]*\d)[A-Za-z0-9]{24,})"
)


@dataclass
class Commit:
    sha: str
    parents: list[str]
    time: datetime
    message: str
    files: list[str] = field(default_factory=list)
    author: str = ""
    # When the work was first written (`%aI`): a rebase or cherry-pick moves `time`, the commit date, to the day it
    # ran, so history of work done before LAE reads from this (Gate B: 2017 work shown as 2024).
    written: datetime | None = None

    @property
    def subject(self) -> str:
        return self.message.splitlines()[0] if self.message else ""

    def trailers(self, name: str) -> list[str]:
        values = []
        for key, value in TRAILER.findall(self.message):
            if key == name:
                values += [v.strip() for v in value.split(",") if v.strip()]
        return values


def head_commit(root: Path) -> str:
    """The commit HEAD points to, or "" in a repository with no commits yet."""
    return git(root, "rev-parse", "--verify", "-q", "HEAD", check=False, steady="tip").strip()


def has_head(root: Path) -> bool:
    return bool(head_commit(root))


LOG_FORMAT = "--format=%x1e%H%x1f%P%x1f%cI%x1f%aI%x1f%an%x1f%B%x1d"


def _commits(out: str) -> tuple[Commit, ...]:
    commits = []
    for chunk in out.split("\x1e")[1:]:
        head_part, _, files_part = chunk.partition("\x1d")
        sha, parents, when, written, author, message = head_part.split("\x1f", 5)
        files = [line for line in files_part.splitlines() if line.strip()]
        commits.append(Commit(sha, parents.split(), datetime.fromisoformat(when), message.strip(), files, author,
                              datetime.fromisoformat(written)))
    return tuple(commits)


@lru_cache(maxsize=8)
def _full_history(root: Path, head: str) -> tuple[Commit, ...]:
    return _commits(git(root, "log", head, LOG_FORMAT, "--name-only", "--no-renames"))


_LATEST: dict[str, tuple[Commit, ...]] = {}  # each repository's history as last read
_SAVED: set[str] = set()


def _saved_file(root: Path) -> Path:
    from .paths import local_dir
    return local_dir(root) / "history.json"


def _load_saved(root: Path) -> None:
    """The history the last LAE run read, kept in the local folder: a history ending at a given commit never changes,
    and reading two years of it from git (2,000 commits with their files) took a third of the session-start digest.
    Only a start: `_history` checks it ends where HEAD is, or reads just the commits added since."""
    if str(root) in _SAVED or str(root) in _LATEST:
        return
    _SAVED.add(str(root))
    try:
        data = json.loads(_saved_file(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):  # not written yet, or cut short: git is asked instead
        return
    if data.get("format") != LOG_FORMAT or not data.get("commits"):
        return
    _LATEST[str(root)] = tuple(Commit(c[0], c[1], datetime.fromisoformat(c[2]), c[3], c[4], c[5],
                                      datetime.fromisoformat(c[6]) if c[6] else None) for c in data["commits"])


def _save(root: Path, commits: tuple[Commit, ...]) -> None:
    rows = [[c.sha, c.parents, c.time.isoformat(), c.message, c.files, c.author, c.written.isoformat() if c.written else ""]
            for c in commits]
    path = _saved_file(root)
    tmp = path.with_name(f"history.{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps({"format": LOG_FORMAT, "commits": rows}), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:  # only speed is lost: the next run asks git
        tmp.unlink(missing_ok=True)


def _history(root: Path, head: str) -> tuple[Commit, ...]:
    """The history from `head`. When it is the last history read plus a straight line of new commits on top (a save
    in the web app adds one), only those are read: git lists a straight line in order, then the rest as before."""
    _load_saved(root)
    last = _LATEST.get(str(root))
    if last and last[0].sha == head:
        return last
    commits = None
    if last:
        new = _commits(git(root, "log", f"{last[0].sha}..{head}", LOG_FORMAT, "--name-only", "--no-renames", check=False))
        chain = [c.parents for c in new] == [[n.sha] for n in new[1:]] + [[last[0].sha]] if new else False
        if chain and new[0].sha == head:
            commits = new + last
    if commits is None:
        commits = _full_history(root, head)
    _LATEST[str(root)] = commits
    _save(root, commits)
    return commits


def history(root: Path) -> list[Commit]:
    """Commits reachable from HEAD, newest first, each with the files it changed."""
    head = head_commit(root)
    return list(_history(root, head)) if head else []


_KNOWN: dict[tuple[str, str], tuple[str, str]] = {}  # a commit, once git knows it, keeps its full sha and date


def known_commits(root: Path, shas: list[str]) -> dict[str, tuple[str, str]]:
    """Each of these shas (short or full) that names a commit, with its full sha and when its work was written (`%aI`:
    a rebase moves the commit date, not this), in one git run for those not found before. Anything else that looks
    like a sha is left out."""
    wanted = sorted(set(shas))
    todo = [sha for sha in wanted if (str(root), sha) not in _KNOWN]
    if todo:
        out = git(root, "log", "--no-walk=unsorted", "--ignore-missing", "--format=%H %aI", *todo, check=False,
                  steady="refs")
        found = [line.split(" ", 1) for line in out.splitlines() if " " in line]
        for sha in todo:
            match = [(full, when) for full, when in found if full.startswith(sha)]
            if len(match) == 1:  # a short sha two commits share names neither, as git itself says
                _KNOWN[(str(root), sha)] = match[0]
    return {sha: _KNOWN[(str(root), sha)] for sha in wanted if (str(root), sha) in _KNOWN}


def commit_dates(root: Path, shas: list[str]) -> dict[str, str]:
    """When each of these commits' work was written (`%aI`), by the sha as given; those that name no commit are left out."""
    return {sha: when for sha, (_full, when) in known_commits(root, shas).items()}


_CHECKPOINTS: dict[tuple[str, str], tuple[dict[str, Commit], dict[str, Commit]]] = {}


def _checkpoint_index(root: Path, commits: list[Commit] | None = None) -> tuple[dict[str, Commit], dict[str, Commit]]:
    """Per history (keyed by HEAD): each log ID's newest commit with its `LAE-Log` trailer, and each file's oldest
    commit that isn't a record commit. Built once: looking each entry up by walking the history made the web app's
    state take a second at 2,000 entries (Gate B's scale probe). A caller holding the history passes it, which saves
    asking git for HEAD on every lookup."""
    commits = history(root) if commits is None else commits
    key = (str(root), commits[0].sha if commits else "")
    if key not in _CHECKPOINTS:
        by_log: dict[str, Commit] = {}
        for c in commits:  # newest first: the newest checkpoint of an entry wins
            for log_id in c.trailers("LAE-Log"):
                by_log.setdefault(log_id, c)
        by_file: dict[str, Commit] = {}
        for c in reversed(commits):  # oldest first
            # Another entry's checkpoint carries this entry's record along (a checkpoint commits every changed
            # record) but isn't its save: S12 took one for it, and the entry's own code went unsaved.
            if not c.trailers("LAE-Record") and not c.trailers("LAE-Log"):
                for f in c.files:
                    by_file.setdefault(f, c)
        _CHECKPOINTS.clear()
        _CHECKPOINTS[key] = (by_log, by_file)
    return _CHECKPOINTS[key]


def checkpoint_of(root: Path, log_id: str, log_path: str, commits: list[Commit] | None = None) -> Commit | None:
    """The commit that saved a log entry: by its `LAE-Log` trailer, else the first commit containing the file, unless
    LAE made it as a record commit or another entry's checkpoint (those carry it along, so they aren't its save). `commits`: the
    history from HEAD, when the caller already has it."""
    by_log, by_file = _checkpoint_index(root, commits)
    return by_log.get(log_id) or by_file.get(log_path)


def blob_hash(root: Path, rel: str) -> str | None:
    path = root / rel
    if not path.is_file():
        return None
    return git(root, "hash-object", "--", rel).strip()


def blobs(root: Path, paths: list[str], at: str | None = None) -> dict[str, str | None]:
    """Git's content hash of each file, in the working tree or at commit `at`; None where the file is absent."""
    wanted = sorted(set(paths))
    found: dict[str, str | None] = {}
    # Inside a git snapshot each working-tree file is hashed once, so a state build that fingerprints every part
    # asks git once for all of them (state.map_state hashes them together first).
    cache = snapshot_cache() if not at else None
    if cache is not None:
        found = {p: cache[("blob", str(root), p)] for p in wanted if ("blob", str(root), p) in cache}
        # A file `git status` reports unchanged has the hash the index holds for it; only the others are hashed.
        dirty = set(unstaged_changes(root, check=False))  # asked as coverage.report asks it, so git runs it once
        index = {}
        for entry in git(root, "ls-files", "-s", "-z", steady="index").split("\0"):
            if "\t" in entry:
                meta, rel = entry.split("\t", 1)
                index[rel] = meta.split()[1]
        found.update({p: index[p] for p in wanted if p not in found and p in index and p not in dirty})
    todo = [p for p in wanted if p not in found]
    # Batched so a long path list stays under Windows' command-line limit.
    for i in range(0, len(todo), 200):
        chunk = todo[i:i + 200]
        if at:
            for entry in git(root, "ls-tree", "-r", "-z", at, "--", *chunk, steady="fixed" if re.fullmatch(r"[0-9a-f]{40}", at) else "refs").split("\0"):
                if "\t" in entry:
                    meta, rel = entry.split("\t", 1)
                    found[rel] = meta.split()[2]
        else:
            present = [p for p in chunk if (root / p).is_file()]
            if present:
                found.update(zip(present, git(root, "hash-object", "--stdin-paths", input="\n".join(present) + "\n").split()))
    if cache is not None:
        cache.update({("blob", str(root), p): found.get(p) for p in wanted})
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
    # A pattern with a "/" can't match a file's bare name, which has none; git's paths always use "/".
    name = path.rsplit("/", 1)[-1]
    return any(fnmatch.fnmatch(path, pat) or ("/" not in pat and fnmatch.fnmatch(name, pat)) for pat in patterns)


_TRACKED: dict[tuple, tuple[str, ...]] = {}


def _index(root: Path) -> Path | None:
    """The repository's index file, found without asking git: `.git/index`, or in a worktree the index of the git
    folder its `.git` file points to."""
    dot = root / ".git"
    if dot.is_dir():
        return dot / "index"
    if dot.is_file():
        m = re.match(r"gitdir:\s*(.+)", dot.read_text(encoding="utf-8").strip())
        if m:
            folder = Path(m.group(1))
            return (folder if folder.is_absolute() else root / folder) / "index"
    return None


def tracked_files(root: Path) -> list[str]:
    """The files git tracks, as a list of the caller's own."""
    return list(tracked(root))


def tracked(root: Path) -> tuple[str, ...]:
    """The files git tracks. Listed once per state of the index: matching a map's globs asks for it hundreds of times,
    and each `git ls-files` took about 10 ms (an 86-part map spent 4 s here)."""
    index = _index(root)
    try:
        st = index.stat() if index else None
    except OSError:
        st = None
    key = (str(root), st.st_mtime_ns, st.st_size, st.st_ino) if st else None
    if key and key in _TRACKED:
        return _TRACKED[key]
    files = tuple(f for f in git(root, "ls-files").splitlines() if f)
    if key:
        _TRACKED.clear()  # only the latest state of each run's repository is worth keeping
        _TRACKED[key] = files
    return files


def expand(root: Path, patterns: list[str]) -> list[str]:
    files = tracked_files(root)
    return [f for f in files if matches(f, patterns)]


def staged_files(root: Path) -> list[str]:
    return [f for f in git(root, "diff", "--cached", "--name-only", "--no-renames").splitlines() if f]


def unstaged_changes(root: Path, check: bool = True) -> list[str]:
    out = git(root, "status", "--porcelain", "--untracked-files=all", check=check)
    files = []
    for line in out.splitlines():
        status, path = line[:2], line[3:]
        if status[1] != " " or status == "??":
            files.append(path.split(" -> ")[-1].strip('"'))
    return files


def dirty_tracked(root: Path) -> list[str]:
    out = git(root, "status", "--porcelain", "--untracked-files=no")
    return [line[3:] for line in out.splitlines() if line.strip()]


# Files that running or building the code makes: never part of a piece of work, whatever .gitignore says (a project
# started in an empty folder has no ignore lines for them yet).
GENERATED = re.compile(r"(^|/)(__pycache__|\.pytest_cache|\.mypy_cache|\.ruff_cache|node_modules|\.next|\.tox)/|"
                       r"\.py[cod]$|(^|/)\.DS_Store$")


def generated(rel: str) -> bool:
    return bool(GENERATED.search(rel))


def refused_reason(root: Path, rel: str, large_mb: float) -> str | None:
    """Why a file must not go into a checkpoint without the owner's allowance, or None."""
    if matches(rel, SECRET_NAMES) and not rel.endswith((".example", ".sample", ".template")):
        return "looks like a file of secrets"
    if generated(rel):
        return "is made by running the code (add it to .gitignore)"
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
    gitdir = Path(git(root, "rev-parse", "--absolute-git-dir", steady="fixed").strip())
    for marker, name in (("MERGE_HEAD", "merge"), ("REVERT_HEAD", "revert"), ("CHERRY_PICK_HEAD", "cherry-pick"),
                         ("rebase-merge", "rebase"), ("rebase-apply", "rebase")):
        if (gitdir / marker).exists():
            return name
    return None


_IDENTIFIED: set[tuple] = set()  # repository states in which git knew who commits: a save asks twice


def identity_problem(root: Path) -> str | None:
    state = repo_state(root, "config")
    if state is not None and state in _IDENTIFIED:
        return None
    said: dict[str, str] = {}
    for line in git(root, "config", "--get-regexp", r"^user\.(name|email)$", check=False).splitlines():
        name, _, value = line.partition(" ")
        said[name] = value.strip()  # the last one git lists is the one it uses
    if said.get("user.name") and said.get("user.email"):
        if state is not None:
            _IDENTIFIED.add(state)
        return None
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
        head = head_commit(root)
        if head:
            git(root, "read-tree", "HEAD", env=env)
        git(root, "add", "-A", "--", *paths, env=env)
        tree = git(root, "write-tree", env=env).strip()
        if head and tree == git(root, "rev-parse", f"{head}^{{tree}}", steady="fixed").strip():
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


def _entry(root: Path, rev_or_index: str, rel: str) -> tuple[str, str] | None:
    """A path's (mode, blob) in a commit (`HEAD`) or in the index (`:`), or None where it has none."""
    if rev_or_index == ":":
        out = git(root, "ls-files", "-s", "--", rel).split()
        return (out[0], out[1]) if out else None
    out = git(root, "ls-tree", rev_or_index, "--", rel, check=False).split()
    return (out[0], out[2]) if len(out) > 2 else None


def commit_files(root: Path, changes: dict, message: str, check=None) -> str:
    """Commit LAE's own change to exactly these files, computed from HEAD, and nothing else.

    `changes` maps each path to its change: a function from the file's content (text, or None when absent) to its
    new content (None removes it). The commit is HEAD's tree with each change applied to HEAD's version of the
    file, so an edit someone made to the same file and hasn't saved stays unsaved. A file keeps its mode (a script
    stays executable); a symbolic link is never rewritten, since its content is where it points. The index follows
    for these paths only: where nothing was staged it takes the committed content; where something was staged, the
    same change is applied to what was staged. The working tree is the caller's to write. Returns the new commit
    (HEAD itself when nothing changed).

    Everything that can fail happens before HEAD moves: building the commit, `check(sha)` (the caller's last look at
    it), then the index for these paths in one write (it fails while another git command holds the index). HEAD moves
    last, and only if it is still the commit this was built on; if it can't, the index is put back.
    """
    problem = identity_problem(root)
    if problem:
        raise LaeError(problem)
    head = git(root, "rev-parse", "--verify", "-q", "HEAD", check=False).strip()
    if not head:
        raise LaeError("This repository has no commits yet. Save a first commit, then try again.")

    def blob_text(blob: str) -> str:
        return _git_bytes(root, "cat-file", "blob", blob).decode("utf-8")

    def changed(rel: str, entry: tuple[str, str] | None, change) -> tuple[str, str] | None:
        """The path's new (mode, blob), from its current entry."""
        mode = entry[0] if entry else "100644"
        old = blob_text(entry[1]) if entry else None
        new = change(old)
        if mode in ("120000", "160000"):  # a symbolic link, or another repository inside this one
            if new != old:
                raise LaeError(f"`{rel}` is a link, which LAE never rewrites.")
            return entry
        if new is None:
            return None
        # --path applies the file's own conversions (line endings), exactly as `git add` would.
        blob = _git_bytes(root, "hash-object", "-w", "--stdin", f"--path={rel}", input=new.encode("utf-8")).decode().strip()
        return mode, blob

    def index_info(entries: dict) -> str:
        # Mode 0 removes the path; one `update-index` call writes them all at once, or none.
        return "".join(f"{e[0]} {e[1]}\t{rel}\0" if e else f"0 {'0' * len(head)}\t{rel}\0" for rel, e in entries.items())

    committed = {rel: changed(rel, _entry(root, head, rel), change) for rel, change in changes.items()}
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": os.path.join(tmp, "index")}
        git(root, "read-tree", head, env=env)
        git(root, "update-index", "-z", "--index-info", input=index_info(committed), env=env)
        tree = git(root, "write-tree", env=env).strip()
    if tree == git(root, "rev-parse", "HEAD^{tree}").strip():
        return head
    sha = git(root, "commit-tree", tree, "-p", head, "-F", "-", input=message).strip()
    if check:
        check(sha)
    staged = {rel: _entry(root, ":", rel) for rel in changes}
    index = {rel: committed[rel] if staged[rel] == _entry(root, head, rel) else changed(rel, staged[rel], change)
             for rel, change in changes.items()}
    git(root, "update-index", "-z", "--index-info", input=index_info(index))
    try:
        git(root, "update-ref", "HEAD", sha, head)
    except LaeError:
        git(root, "update-index", "-z", "--index-info", input=index_info(staged), check=False)
        raise LaeError("Something else saved to git at the same moment, so LAE's commit wasn't made. Try again.") from None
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
