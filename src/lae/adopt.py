"""Learning an existing project (adoption.md): survey, git episodes, work outside LAE, adoption progress."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from . import gitops, ids, sessions
from .paths import LaeError, Project, read_json, write_json
from .records import Doc, load

STEPS = ["survey", "map", "history", "features", "decisions", "works", "health", "review", "playbook", "baseline"]
STEP_HELP = {
    "survey": "Run `lae survey`, show the owner the summary and the Quick, Standard and Deep options, then `lae adopt plan <option>`.",
    "map": "Read the code and write 4–12 parts (`lae new part`) with paths and connections, plus flows for the 3–5 main actions; `lae map stamp --all`.",
    "history": "`lae history git --episodes`: one history log entry per meaningful episode (origin: history). Then past sessions, newest first, in batches (`lae session list`, `lae session show <id> --condensed`).",
    "features": "Write features and requirements from what the code does and what the owner asked for; inferred ones have `source: agent`, agreement draft.",
    "decisions": "Record visible choices as decisions (reason only from a stated source, otherwise unknown) and repeated conventions as proposed house rules.",
    "works": "Ask once before running the project's tests; run them through `lae verify` so passing requirements get evidence.",
    "health": "List risks as HEALTH items in adoption.md, each with a proposed system plan where it matters.",
    "review": "One question batch for the owner, plus the LEARN items to confirm (`lae learned right|corrected`).",
    "playbook": "Draft the project playbook from the adopted rules, decisions and map (`lae playbook draft`) for approval.",
    "baseline": "Commit everything with `lae checkpoint <LOG-ID> --adopt` (a log entry titled “LAE learned this project”).",
}
LANGS = {".py": "Python", ".js": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript", ".jsx": "JavaScript",
         ".go": "Go", ".rs": "Rust", ".rb": "Ruby", ".java": "Java", ".kt": "Kotlin", ".swift": "Swift", ".php": "PHP",
         ".cs": "C#", ".cpp": "C++", ".cc": "C++", ".c": "C", ".cu": "CUDA", ".html": "HTML", ".css": "CSS",
         ".vue": "Vue", ".svelte": "Svelte", ".sql": "SQL", ".sh": "Shell", ".dart": "Dart"}
FRAMEWORKS = ["django", "flask", "fastapi", "react", "next", "vue", "svelte", "express", "rails", "laravel", "torch",
              "tensorflow", "jax", "pandas", "streamlit", "discord", "spring", "nuxt", "astro", "tailwindcss", "prisma"]


# What `lae init` adds to a project. It isn't the project's own work, so it never makes an empty folder look like
# a project to adopt.
LAE_SETUP = (".lae/", "AGENTS.md", "CLAUDE.md", ".gitignore", ".gitattributes")


def lae_setup_file(path: str) -> bool:
    return path.startswith(LAE_SETUP[0]) or path in LAE_SETUP[1:]


def survey(proj: Project) -> dict:
    root = proj.root
    files = [f for f in gitops.tracked_files(root) if not lae_setup_file(f)]
    langs = Counter(LANGS[Path(f).suffix] for f in files if Path(f).suffix in LANGS)
    manifests = [f for f in files if Path(f).name in ("package.json", "pyproject.toml", "requirements.txt", "Gemfile",
                                                      "go.mod", "Cargo.toml", "composer.json", "pubspec.yaml")]
    text = "\n".join((root / m).read_text(encoding="utf-8", errors="ignore").lower() for m in manifests[:10])
    # A framework counts only as a dependency name ("flask>=3", "react": "^18", a requirements line), not a word
    # anywhere in the manifest, where a project's links and descriptions would give false matches.
    frameworks = [fw for fw in FRAMEWORKS
                  if re.search(rf'(^|["\'\s])@?{re.escape(fw)}(\[[^\]]*\])?\s*(["\']\s*:|[<>=~!;,"\']|$)', text, re.M)]
    tests = [f for f in files if re.search(r"(^|/)(tests?|__tests__|spec)/|(_test|\.test|\.spec|test_)\w*\.\w+$", f)]
    commits = [c for c in gitops.history(root) if not all(lae_setup_file(p) for p in c.files)]
    code_files = {f for f in files if Path(f).suffix in LANGS}
    top = Counter(c_file.split("/")[0] for c in commits for c_file in c.files if "/" in c_file)
    found_sessions = sessions.list_project(root)
    limit = 10
    secrets = [f for f in files if gitops.refused_reason(root, f, limit) and "larger" not in (gitops.refused_reason(root, f, limit) or "")]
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
        "largest": dict(sorted(((f, len((root / f).read_bytes().splitlines())) for f in code_files if (root / f).is_file()),
                               key=lambda x: -x[1])[:5]),
        "sessions": len(found_sessions), "session_bytes": session_bytes, "secret_like": secrets, "large": large,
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
    lines.append(f"Tests: {data['tests']} files" + (f" · CI: {len(data['ci'])} workflows" if data["ci"] else " · no CI"))
    if data["commits"]:
        lines.append(f"History: {n(data['commits'], 'commit')} from {data['first_commit'][:10]} to {data['last_commit'][:10]}; "
                     "busiest: " + ", ".join(data["busiest_folders"]))
    if data.get("most_changed"):
        lines.append("Most changed: " + ", ".join(f"{k} ({v})" for k, v in data["most_changed"].items()))
    if data.get("largest"):
        lines.append("Largest: " + ", ".join(f"{k} ({n(v, 'line')})" for k, v in data["largest"].items()))
    lines.append(f"Past agent sessions for this project: {data['sessions']}")
    if data["docs"]:
        lines.append("Documents: " + ", ".join(data["docs"][:8]))
    if data["secret_like"]:
        lines.append("Looks like secrets in the repository: " + ", ".join(data["secret_like"][:5]))
    if data["large"]:
        lines.append("Very large files: " + ", ".join(data["large"][:5]))
    e = data["estimates"]
    lines.append(f"Reading estimate (model tokens): Quick ~{e['quick']:,} · Standard ~{e['standard']:,} (recommended) · Deep ~{e['deep']:,}")
    return "\n".join(lines)


def episodes(root: Path, since: str | None = None, target: int | None = None) -> list[dict]:
    """Git history grouped into a readable number of episodes (adoption.md §3).

    Boundaries are scored: a release tag is the strongest, then a merge, then the length of the quiet gap
    before the next commit. The highest-scoring boundaries split the history into about `target` episodes
    (by default one per 15 commits, between 1 and 40), so a long history stays something one can write up.
    """
    commits = list(reversed(gitops.history(root)))
    if since:
        commits = [c for c in commits if c.time.date().isoformat() >= since]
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
        gap_days = (b.time - a.time).total_seconds() / 86400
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
        result.append({"from": group[0].time.date().isoformat(), "to": group[-1].time.date().isoformat(),
                       "commits": len(group), "range": f"{group[0].sha[:7]}..{group[-1].sha[:7]}",
                       "areas": [a for a, _ in areas.most_common(4)],
                       "subjects": [c.subject for c in group if not c.subject.lower().startswith("merge")][:6],
                       "tags": [tags[c.sha] for c in group if c.sha in tags]})
    return result


# Every commit an LAE command makes carries one of these (checkpoints, record commits, adoption, undo, playbook).
LAE_TRAILERS = ("LAE-Log", "LAE-Record", "LAE-Adopt", "LAE-Reverts", "LAE-Playbook")


def outside(root: Path) -> list[gitops.Commit]:
    """Commits on this branch since LAE joined that no LAE command made."""
    commits = gitops.history(root)
    joined = next((c for c in reversed(commits) if any(f.startswith(".lae/") for f in c.files)), None)
    if not joined:
        return []
    out = []
    for c in commits:
        if c.sha == joined.sha:
            break
        if not any(c.trailers(t) for t in LAE_TRAILERS):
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
            data["done"] = list(STEPS)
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


def mark_done(proj: Project, step: str) -> dict:
    if step not in STEPS:
        raise LaeError(f"Unknown step `{step}`. Steps: {', '.join(STEPS)}.")
    data = progress(proj)
    if step not in data["done"]:
        data["done"].append(step)
    write_json(proj.local / "adoption.json", data)
    return data


def next_step(proj: Project) -> str:
    data = progress(proj)
    for step in STEPS:
        if step not in data["done"]:
            return f"Next: {step}. {STEP_HELP[step]}"
    return "Adoption is finished."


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

