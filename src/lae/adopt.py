"""Learning an existing project (adoption.md): survey, git episodes, work outside LAE, adoption progress."""

from __future__ import annotations

import re
import time
from collections import Counter
from pathlib import Path

from . import coverage, gitops, ids, sessions
from .init import BEGIN, END, GITIGNORE
from .paths import LaeError, Project, git, read_json, write_json
from .records import Doc, load

STEPS = ["survey", "map", "history", "features", "decisions", "works", "health", "review", "playbook", "baseline"]
STEP_HELP = {
    "survey": "Run `lae survey`, show the owner the summary and the Quick, Standard and Deep options, then `lae adopt plan <option>`.",
    "map": "Read the code and map it as a hierarchy (lae-init, references/adopt.md step 2): layers first, one part at "
           "the top per kind the project has (`lae new part \"<name>\" --layer entry|logic|data|setup`, outside services and "
           "support beside them) from `lae map entrypoints` and `lae map imports`, topics as areas inside the features, "
           "2–8 parts inside each, at most 3 levels, created top-down (`lae new part \"<name>\" --parent <id>`), every "
           "file in exactly one part, every entry point on one page's What people can do "
           "here (`lae map entrypoints`), labelled connections; start the flow catalog with the 3–5 main actions; then the brief's "
           "What it needs to run (`lae survey --environment`); `lae map stamp --all`.",
    "history": "`lae history git`: one history log entry per meaningful episode (origin: history). Then past sessions, newest first, in batches (`lae session list`, `lae session show <id> --condensed`), skipping this conversation and every session `lae coverage --json` lists: those went on after LAE joined.",
    "features": "Write features and requirements from what the code does and what the owner asked for; inferred ones have `source: agent`, agreement draft.",
    "decisions": "Record visible choices as decisions (reason only from a stated source, otherwise unknown) and repeated conventions as proposed house rules.",
    "works": "Ask once before running the project's tests; run them through `lae verify` so passing requirements get evidence.",
    "health": "List risks as HEALTH items in adoption.md, each with a proposed system plan where it matters.",
    "review": "One question batch for the owner, plus the LEARN items to confirm; record each answer with `lae learned right|corrected <LEARN-n> --by owner --via chat --session <id> --quote \"<words>\"`.",
    "playbook": "Draft the project playbook from the adopted rules, decisions and map (`lae playbook draft`) for approval.",
    "baseline": "Commit everything with `lae checkpoint <LOG-ID> --adopt` (a log entry titled “LAE learned this project”).",
}
LANGS = {".py": "Python", ".js": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript", ".jsx": "JavaScript",
         ".go": "Go", ".rs": "Rust", ".rb": "Ruby", ".java": "Java", ".kt": "Kotlin", ".swift": "Swift", ".php": "PHP",
         ".cs": "C#", ".cpp": "C++", ".cc": "C++", ".c": "C", ".cu": "CUDA", ".html": "HTML", ".css": "CSS",
         ".vue": "Vue", ".svelte": "Svelte", ".sql": "SQL", ".sh": "Shell", ".dart": "Dart"}
FRAMEWORKS = ["django", "flask", "fastapi", "react", "next", "vue", "svelte", "express", "rails", "laravel", "torch",
              "tensorflow", "jax", "pandas", "streamlit", "discord", "spring", "nuxt", "astro", "tailwindcss", "prisma"]


# The lines `lae init` (or `lae doctor`'s advice) puts in a project's root files besides its managed block: the
# CLAUDE.md line that imports AGENTS.md, the .gitignore template and the record merger in .gitattributes.
LAE_LINES = {"AGENTS.md": set(), "CLAUDE.md": {"@AGENTS.md"},
             ".gitignore": {line for lines in GITIGNORE.values() for line in lines},
             ".gitattributes": {".lae/**/*.md merge=lae"}}


def lae_setup_file(root: Path, path: str) -> bool:
    """Whether LAE wrote this file rather than the project: anything in `.lae/`, and a root AGENTS.md, CLAUDE.md,
    .gitignore or .gitattributes holding nothing but what `lae init` puts there. A project's own instruction file
    keeps LAE's block inside it and is still one of the project's documents."""
    if path.startswith(".lae/"):
        return True
    if path not in LAE_LINES:
        return False
    try:
        text = (root / path).read_text(encoding="utf-8", errors="replace")
    except OSError:  # tracked but deleted, or unreadable: the project's file either way
        return False
    begin = BEGIN.search(text)
    end = text.find(END, begin.start()) if begin else -1
    if end >= 0:
        text = text[:begin.start()] + text[end + len(END):]
    return all(line.strip() in LAE_LINES[path] for line in text.splitlines() if line.strip())


# Folders that tools fill (installed packages, caches). A project's .gitignore may not name them, so their files show
# as not committed yet; a virtual environment, whatever its name, is the folder holding pyvenv.cfg.
TOOL_FOLDERS = {"node_modules", "site-packages", "__pycache__", ".tox", ".nox"}


def tool_folder(path: str, envs: tuple[str, ...]) -> str | None:
    """The tool folder an untracked file is in (`env/`, `web/node_modules/`), or None for the project's own file."""
    env = next((e for e in envs if path.startswith(e)), None)
    if env:
        return env
    parts = path.split("/")[:-1]
    return next(("/".join(parts[:i + 1]) + "/" for i, p in enumerate(parts) if p in TOOL_FOLDERS), None)


def line_count(path: Path, limit_mb: float) -> int | None:
    """Lines in a code file, read in pieces; None for a binary file (a zero byte near the start), one over the
    large-file limit (a data dump, not code to read), or one that can't be read."""
    try:
        if path.stat().st_size > limit_mb * 1024 * 1024:
            return None
        with path.open("rb") as f:
            head = f.read(8192)
            if b"\0" in head:
                return None
            lines, last = head.count(b"\n"), head[-1:]
            for chunk in iter(lambda: f.read(1 << 16), b""):
                lines, last = lines + chunk.count(b"\n"), chunk[-1:]
    except OSError:
        return None
    return lines + (1 if last not in (b"", b"\n") else 0)


def adoption_requirements(store) -> set[str]:
    """Requirements adoption wrote about work that already existed: those the adoption baseline or a history entry
    delivers. Agreeing to something new never agrees these as a side effect; the owner confirms them on their own."""
    from .work import checkpoints
    base = next((c for c in reversed(checkpoints(store)) if c.trailers("LAE-Adopt")), None)
    logs = set(base.trailers("LAE-Log")) if base else set()
    return {rid for d in store.log if d.meta.get("origin") == "history" or d.meta["id"] in logs
            for rid in d.meta.get("delivers") or []}


def commits_before_lae(root: Path) -> int:
    """The saved changes the Project guide says adoption read, with one definition: the project's commits before LAE
    joined (its first commit with `.lae/`), merges not counted, since a merge saves no change of its own. It comes
    from history alone, so it is the same whenever it's asked, and the guide says it that way. (The survey's own
    `commits` counts the whole history it reads, merges included.)"""
    history = gitops.history(root)
    first = coverage.joined(root)
    shas = [c.sha for c in history]
    before = history[shas.index(first.sha) + 1:] if first and first.sha in shas else history
    return sum(1 for c in before if len(c.parents) < 2 and not c.trailers("LAE-Record"))


def survey(proj: Project) -> dict:
    root = proj.root
    # Files not committed yet count too: a folder of code that was never in git is still a project to adopt. Those in
    # a tool folder the .gitignore doesn't name (a virtual environment, node_modules) are left out and counted.
    untracked = [f for f in git(root, "ls-files", "--others", "--exclude-standard").splitlines()
                 if f and not lae_setup_file(root, f)]
    envs = tuple(f.removesuffix("pyvenv.cfg") for f in untracked if f.endswith("/pyvenv.cfg"))
    folder_of = {f: tool_folder(f, envs) for f in untracked}
    tools = Counter(folder for folder in folder_of.values() if folder)
    untracked = [f for f, folder in folder_of.items() if not folder]
    files = [f for f in gitops.tracked_files(root) if not lae_setup_file(root, f)] + untracked
    langs = Counter(LANGS[Path(f).suffix] for f in files if Path(f).suffix in LANGS)
    manifests = [f for f in files if Path(f).name in ("package.json", "pyproject.toml", "requirements.txt", "Gemfile",
                                                      "go.mod", "Cargo.toml", "composer.json", "pubspec.yaml")]
    text = "\n".join((root / m).read_text(encoding="utf-8", errors="ignore").lower() for m in manifests[:10])
    # A framework counts only as a dependency name ("flask>=3", "react": "^18", a requirements line), not a word
    # anywhere in the manifest, where a project's links and descriptions would give false matches.
    frameworks = [fw for fw in FRAMEWORKS
                  if re.search(rf'(^|["\'\s])@?{re.escape(fw)}(\[[^\]]*\])?\s*(["\']\s*:|[<>=~!;,"\']|$)', text, re.M)]
    tests = [f for f in files if re.search(r"(^|/)(tests?|__tests__|spec)/|(_test|\.test|\.spec|test_)\w*\.\w+$|(^|/)tests?\.(?:py|js|ts|mjs|rb|go)$", f)]
    # LAE's record commits (`lae init`'s among them) keep only its own records, and its workflow installs only those
    # and the installed copies, so they aren't the project's history. Checkpoints save the project's work and count,
    # as do merges and the owner's own commits, whatever they touch.
    lae_workflow = workflow_commits(proj)
    commits = [c for c in gitops.history(root) if not c.trailers("LAE-Record") and not lae_workflow(c)]
    code_files = {f for f in files if Path(f).suffix in LANGS}
    top = Counter(p.split("/")[0] for c in commits for p in c.files if "/" in p and not p.startswith(".lae/"))
    # Past sessions are those last written before LAE joined; `lae coverage` accounts for every later one. The setup
    # conversation goes on after `lae init`, so it isn't history to adopt. Before LAE's first commit exists, the
    # conversation running now (written in the last two minutes, as `current_session` judges it) is left out instead.
    joined = coverage.joined(root)
    cutoff = joined.time.timestamp() if joined else time.time() - 120
    found_sessions = [s for s in sessions.list_project(root) if s["modified"] < cutoff]
    limit = 10
    secrets = [f for f in files if gitops.refused_reason(root, f, limit) and "larger" not in (gitops.refused_reason(root, f, limit) or "")]
    unsaved = set(untracked)
    large = [f for f in files if (root / f).is_file() and (root / f).stat().st_size > limit * 1024 * 1024]
    session_bytes = sum(s["bytes"] for s in found_sessions)
    data = {
        "files": len(files), "languages": dict(langs.most_common(6)), "frameworks": frameworks, "manifests": manifests,
        "entry_points": [f for f in files if Path(f).name in ("main.py", "app.py", "manage.py", "index.js", "server.js",
                                                               "main.go", "main.rs", "index.html")][:8],
        "tests": len(tests), "ci": [f for f in files if f.startswith(".github/workflows/")],
        "docs": [f for f in files if Path(f).suffix.lower() in (".md", ".rst", ".txt", ".adoc") and
                 (Path(f).name.lower().startswith(("readme", "agents", "claude", "changelog", "changes", "contributing"))
                  or f.startswith(("docs/", "adr/", "doc/")))][:20],
        "commits": len(commits), "first_commit": commits[-1].time.isoformat() if commits else None,
        "last_commit": commits[0].time.isoformat() if commits else None, "busiest_folders": dict(top.most_common(6)),
        # Hotspots for a check-up (lae-engineer upkeep.md): most often changed and largest code files still here.
        "most_changed": dict(Counter(p for c in commits for p in c.files if p in code_files).most_common(8)),
        "largest": dict(sorted(((f, lines) for f in code_files if (lines := line_count(root / f, limit)) is not None),
                               key=lambda x: (-x[1], x[0]))[:5]),
        # A secret-like file is in the repository only once committed; one not saved in git yet can still be kept out.
        "sessions": len(found_sessions), "session_bytes": session_bytes, "large": large,
        "secret_like": [f for f in secrets if f not in unsaved], "secret_unsaved": [f for f in secrets if f in unsaved],
        "untracked": len(untracked), "left_out": dict(sorted(tools.items())),
    }
    # Rough model-token estimates (a token is about four characters). Condensed transcripts are about a sixth
    # of the raw size. Quick reads the code's top levels (about half of it); Standard reads all of it plus the
    # git history in episodes; Deep reads everything twice over. Each commit costs about 40 tokens to summarise.
    per_session = session_bytes / max(len(found_sessions), 1) / 6
    code = sum((root / f).stat().st_size for f in files if (root / f).is_file() and Path(f).suffix in LANGS)
    data["estimates"] = {
        "quick": round(code / 2 / 4 + per_session * min(len(found_sessions), 10) / 4),
        "standard": round(code / 4 + len(commits) * 40 + per_session * min(len(found_sessions), 50) / 4),
        "deep": round(code * 2 / 4 + len(commits) * 80 + per_session * len(found_sessions) / 4),
    }
    # survey.json is what adoption read (the Project guide and `lae adopt status` show it), so once adoption is
    # finished a later survey, such as a check-up's, only reports.
    if not set(STEPS) <= set(progress(proj)["done"]):
        write_json(proj.local / "survey.json", data)
    return data


def survey_text(data: dict) -> str:
    if not data["files"] and not data["commits"] and not data["sessions"]:
        return "Nothing here yet besides LAE's own setup: a new project, so there's nothing to adopt."
    def n(count: int, word: str) -> str:
        return f"{count} {word}{'' if count == 1 else 's'}"
    lines = [n(data["files"], "file") + " · " + ", ".join(f"{k} {v}" for k, v in data["languages"].items())]
    if data["frameworks"]:
        lines.append("Built with: " + ", ".join(data["frameworks"]))
    lines.append(f"Tests: {n(data['tests'], 'file')}" + (f" · CI: {n(len(data['ci']), 'workflow')}" if data["ci"] else " · no CI"))
    if data["commits"]:
        lines.append(f"History: {n(data['commits'], 'commit')} from {data['first_commit'][:10]} to {data['last_commit'][:10]}; "
                     "busiest: " + ", ".join(data["busiest_folders"]))
    if data["untracked"]:
        lines.append(f"Not committed yet: {n(data['untracked'], 'file')}")
    if data["left_out"]:
        lines.append(f"Left out: {n(sum(data['left_out'].values()), 'file')} in folders of installed packages or caches, "
                     "not committed yet: " + ", ".join(list(data["left_out"])[:5]))
    if data.get("most_changed"):
        lines.append("Most changed: " + ", ".join(f"{k} ({v})" for k, v in data["most_changed"].items()))
    if data.get("largest"):
        lines.append("Largest: " + ", ".join(f"{k} ({n(v, 'line')})" for k, v in data["largest"].items()))
    lines.append(f"Past agent sessions for this project: {data['sessions']}")
    if data["docs"]:
        lines.append("Documents: " + ", ".join(data["docs"][:8]))
    if data["secret_like"]:
        lines.append("Looks like secrets in the repository: " + ", ".join(data["secret_like"][:5]))
    if data["secret_unsaved"]:
        lines.append("Looks like secrets in your files, not saved in git: " + ", ".join(data["secret_unsaved"][:5]))
    if data["large"]:
        lines.append("Very large files: " + ", ".join(data["large"][:5]))
    e = data["estimates"]
    lines.append(f"Reading estimate (model tokens): Quick ~{e['quick']:,} · Standard ~{e['standard']:,} (recommended) · Deep ~{e['deep']:,}")
    lines.append("Choose how much to read with `lae adopt plan quick|standard|deep`.")
    return "\n".join(lines)


def episodes(root: Path, since: str | None = None, target: int | None = None) -> list[dict]:
    """Git history grouped into a readable number of episodes (adoption.md §3).

    Boundaries are scored: a release tag is the strongest, then a merge, then the length of the quiet gap
    before the next commit. The highest-scoring boundaries split the history into about `target` episodes
    (by default one per 15 commits, between 1 and 40), so a long history stays something one can write up.
    """
    # LAE's own commits aren't the project's history; the work's dates are when it was written, not when a rebase
    # last moved it (Gate B, m1).
    commits = [c for c in reversed(gitops.history(root)) if not any(c.trailers(t) for t in LAE_TRAILERS)]
    when = lambda c: c.written or c.time
    if since:
        commits = [c for c in commits if when(c).date().isoformat() >= since]
    if not commits:
        return []
    tags = {}
    for line in gitops.git(root, "tag", "--format=%(objectname) %(*objectname) %(refname:short)").splitlines():
        parts = line.split()
        if len(parts) >= 2:
            tags[parts[-2] if len(parts) == 3 else parts[0]] = parts[-1]
    target = target or max(1, min(40, round(len(commits) / 15)))
    scores = []
    for i in range(len(commits) - 1):
        a, b = commits[i], commits[i + 1]
        gap_days = (when(b) - when(a)).total_seconds() / 86400
        score = (1000 if a.sha in tags else 0) + (100 if len(b.parents) > 1 else 0) + min(gap_days, 365)
        scores.append((score, i))
    cut = sorted(i for _score, i in sorted(scores, reverse=True)[:target - 1] if _score > 0)
    groups, start = [], 0
    for i in cut:
        groups.append(commits[start:i + 1])
        start = i + 1
    groups.append(commits[start:])
    result = []
    for group in groups:
        areas = Counter(f.split("/")[0] for c in group for f in c.files)
        result.append({"from": min(when(c) for c in group).date().isoformat(), "to": max(when(c) for c in group).date().isoformat(),
                       "commits": len(group), "range": f"{group[0].sha[:7]}..{group[-1].sha[:7]}",
                       "areas": [a for a, _ in areas.most_common(4)],
                       "subjects": [c.subject for c in group if not c.subject.lower().startswith("merge")][:6],
                       "tags": [tags[c.sha] for c in group if c.sha in tags]})
    return result


# Every commit an LAE command makes carries one of these (checkpoints, record commits, adoption, undo, playbook).
# A workflow's install carries `LAE-Workflow` and counts as LAE's only when it holds nothing else (`workflow_commits`).
LAE_TRAILERS = ("LAE-Log", "LAE-Record", "LAE-Adopt", "LAE-Reverts", "LAE-Playbook")


def workflow_commits(proj: Project):
    """Whether a commit is one LAE made to install, retire or put back a workflow: its `LAE-Workflow` trailer, and only
    records, installed copies and the instruction files' index in it (workflows.md §7)."""
    if not proj.exists():
        return lambda _c: False
    from .store import Store
    from .workflows import own_commit, own_paths
    store = Store(proj)
    installed = own_paths(store)
    return lambda c: own_commit(store, c, installed)


def outside(root: Path) -> list[gitops.Commit]:
    """Commits on this branch since LAE joined that no LAE command made."""
    commits = gitops.history(root)
    joined = next((c for c in reversed(commits) if any(f.startswith(".lae/") for f in c.files)), None)
    if not joined:
        return []
    lae_workflow = workflow_commits(Project(root))
    out = []
    for c in commits:
        if c.sha == joined.sha:
            break
        if not any(c.trailers(t) for t in LAE_TRAILERS) and not lae_workflow(c):
            if not all(f.startswith(".lae/") for f in c.files):
                out.append(c)
    return out


def progress(proj: Project) -> dict:
    """Adoption progress: this computer's notes, completed from the committed records, so a second computer (or a
    fresh clone) doesn't think adoption never started. The baseline checkpoint means every step is done."""
    data = read_json(proj.local / "adoption.json", {"plan": None, "done": [], "joined": None})
    doc = proj.lae / "adoption.md"
    if doc.is_file():
        from .records import load
        meta = load(doc).meta
        data["plan"] = data.get("plan") or meta.get("plan")
        data["joined"] = data.get("joined") or meta.get("joined")
        if "survey" not in data["done"]:
            data["done"] = ["survey"] + data["done"]
        if gitops.has_head(proj.root) and any(c.trailers("LAE-Adopt") for c in gitops.history(proj.root)):
            # The baseline finishes every step but those still waiting for the owner: learned items they haven't
            # answered (review), a playbook proposal they haven't decided (playbook).
            waiting = set()
            learned = load(doc).blocks("Learned")
            if any(b.get("state") in ("open", None, "") for b in learned):
                waiting.add("review")
            folder = proj.lae / "playbook" / "proposals"
            if folder.is_dir() and any(load(p).meta.get("status") in ("open", "approved") for p in folder.glob("PB-*.md")):
                waiting.add("playbook")
            data["done"] = [s for s in STEPS if s not in waiting]
    return data


def set_plan(proj: Project, option: str) -> dict:
    if option not in ("quick", "standard", "deep"):
        raise LaeError("Choose quick, standard or deep.")
    data = progress(proj)
    data["plan"] = option
    data["joined"] = data.get("joined") or ids.now_iso()
    if "survey" not in data["done"]:
        data["done"].append("survey")
    write_json(proj.local / "adoption.json", data)
    path = proj.lae / "adoption.md"
    if not path.is_file():
        Doc(path, {"kind": "adoption", "joined": data["joined"], "plan": option, "read": {}, "not_read": {}},
            ["## Learned", "", "## Health", ""]).save()
    else:
        doc = load(path)
        doc.meta["plan"] = option
        doc.save()
    return data


def step_errors(proj: Project, step: str) -> list[str]:
    """`lae check`'s errors in the records this adoption step writes, found by the record's path or ID in the error."""
    from .check import run
    from .store import Store
    store = Store(proj)
    names = {"map": [".lae/map/"], "features": [".lae/features/"],
             "decisions": [".lae/decisions/"] + [str(d.meta.get("id")) for d in store.decisions],
             "history": [store.p.rel(d.path) for d in store.log if d.meta.get("origin") == "history"],
             "works": [r["id"] for r in store.receipts], "health": [".lae/adoption.md"], "review": [".lae/adoption.md"],
             "playbook": [".lae/playbook/"]}.get(step, [])
    return [e for e in run(store)[0] if any(n in e for n in names)] if names else []


def mark_done(proj: Project, step: str) -> dict:
    if step not in STEPS:
        raise LaeError(f"Unknown step `{step}`. Steps: {', '.join(STEPS)}.")
    errors = step_errors(proj, step)
    if errors:
        raise LaeError(f"The {step} step isn't done: `lae check` finds {len(errors)} error(s) in its records. Fix them, "
                       "then mark it done again:\n" + "\n".join(f"- {e}" for e in errors))
    data = progress(proj)
    if step not in data["done"]:
        data["done"].append(step)
    write_json(proj.local / "adoption.json", data)
    return data


def next_step(proj: Project) -> str:
    data = progress(proj)
    for step in STEPS:
        if step not in data["done"]:
            waiting = owner_waiting(proj, step)
            if waiting:
                return waiting
            return f"Next: {step}. {STEP_HELP[step]}"
    return "Adoption is finished."


def owner_waiting(proj: Project, step: str) -> str | None:
    """After the baseline, a step still open only because the owner hasn't answered says so, naming what waits
    (Gate B m2: both adoptions read "Next: review" with nothing left for the agent to do)."""
    doc = proj.lae / "adoption.md"
    if not (doc.is_file() and gitops.has_head(proj.root) and any(c.trailers("LAE-Adopt") for c in gitops.history(proj.root))):
        return None
    from .records import load
    if step == "review":
        open_ids = [b.id for b in load(doc).blocks("Learned") if b.get("state") in ("open", None, "")]
        if open_ids:
            return (f"Waiting for the owner: {', '.join(open_ids)} to confirm or correct (Needs you in the web app, or "
                    "their answer in chat). Nothing else to do for this step.")
    if step == "playbook":
        return "Waiting for the owner to decide the playbook proposal (Needs you in the web app, or their yes in chat)."
    return None


def status_text(proj: Project) -> str:
    data = progress(proj)
    if not data["plan"]:
        return "Adoption hasn't started. " + STEP_HELP["survey"]
    done = [s for s in STEPS if s in data["done"]]
    lines = [f"{data['plan'].title()} adoption · {len(done)} of {len(STEPS)} steps done",
             "Done: " + (", ".join(done) or "none"), next_step(proj)]
    tally = data.get("read", {})
    if tally:
        lines.append("Read so far: " + ", ".join(f"{k} {v}" for k, v in tally.items()))
    survey_data = read_json(proj.local / "survey.json", None)
    if survey_data:
        lines.append(f"Estimate for this option: ~{survey_data['estimates'][data['plan']]:,} tokens")
    return "\n".join(lines)


def tally(proj: Project, kind: str, n: int = 1) -> None:
    data = progress(proj)
    data.setdefault("read", {})[kind] = data.get("read", {}).get(kind, 0) + n
    write_json(proj.local / "adoption.json", data)

