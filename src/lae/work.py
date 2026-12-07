"""Checkpoints, record commits, undo, releases and pushing (harness.md §4, model.md §10 and §18)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from . import gitops, ids
from .paths import READ_ONLY_GIT, LaeError, Project, git, read_json, write_json
from .records import Doc, load
from .status import text_hash
from .store import LOG_SECTIONS, Store, create_dated, listed

FINISHED = {"done", "partial", "abandoned", "inconclusive", "no-code-change"}
UNDO_WARN = {
    "data already changed in a database": ["**/migrations/**", "*.sql", "**/alembic/**", "**/schema.prisma"],
    "a live site already deployed": ["render.yaml", "Dockerfile", "fly.toml", "vercel.json", "netlify.toml",
                                     ".github/workflows/*", "Procfile", "app.yaml"],
    "emails already sent": ["**/*email*", "**/*mail*"],
    "payments already taken": ["**/*payment*", "**/*stripe*", "**/*billing*"],
}


# ----- record commits -----

def record_commit(store: Store, paths: list[Path], action: str) -> str | None:
    """Commit changed records on their own (`LAE-Record`), never code; deferred during merges and the like."""
    root = store.p.root
    if store.settings["workflow"]["checkpoints"] == "off":
        return None
    if not store.p.git_writable:
        # The records are written in .lae/ already; the next lae command that can write to git commits them.
        print("Recorded in .lae/. Not committed yet: git's folder is read-only here; the next checkpoint or "
              "record commit outside the sandbox includes it.", file=sys.stderr)
        return None
    pending_file = store.p.local / "pending-records.json"
    pending = read_json(pending_file, [])
    rels = sorted({store.p.rel(p) for p in paths} | set(pending))
    if not rels:  # `git add -A` without paths would take in everything
        return None
    if gitops.in_progress_operation(root):
        write_json(pending_file, rels)
        return None
    if gitops.identity_problem(root):
        write_json(pending_file, rels)
        return None
    message = f"LAE: {action}\n\nLAE-Record: {action}"
    sha = gitops.commit_paths(root, rels, message)
    if pending_file.exists():
        pending_file.unlink()
    return sha


def record_files(p: Project) -> dict[str, tuple[int, int] | None]:
    """Each record file git would see, with its modification time and size. Compared before and after a command,
    they give the files it wrote, so its commit leaves someone's unsaved edit to another record theirs to save."""
    out = git(p.root, "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", p.rel(p.lae))
    found = {}
    for rel in filter(None, out.split("\0")):
        try:
            stat = (p.root / rel).stat()
            found[rel] = (stat.st_mtime_ns, stat.st_size)
        except FileNotFoundError:  # deleted but still in git's index
            found[rel] = None
    return found


# ----- checkpoint -----

def tested_and_delivered(store: Store, meta: dict) -> list[str]:
    """Delivered requirements that a passing test run listed in the entry's evidence covers: those were checked,
    whether or not the entry also says so in `checked`."""
    from .status import Engine
    out = []
    for ev_id in meta.get("evidence") or []:
        r = store.receipt(ev_id)
        if r and Engine.valid_evidence(r):
            out += [rid for rid in r.get("covers") or {} if rid in (meta.get("delivers") or []) and rid not in out]
    return out


def requirement_paths(store: Store, feature, block, code_files: list[str]) -> list[str]:
    """A requirement's `paths:` after a checkpoint that delivered it, as a list. The paths it has stay (an agent may
    have picked them by hand). Files the checkpoint saved are added only when they belong to the requirement's parts
    (its own `parts:`, else its feature's), so a file the work also touched elsewhere never makes it look changed
    later. With no parts named and no paths yet, the checkpoint's files are its first paths."""
    from .mapping import owners
    from .store import listed
    kept = block.items("paths")
    named = block.items("parts") or (listed(feature.doc.meta.get("parts")) if feature else [])
    if not named:
        return sorted(set(kept) | set(code_files)) if not kept else kept
    parents = {p.meta.get("id"): p.meta.get("parent") for p in store.parts}

    def inside(pid: str | None) -> bool:
        seen = set()
        while pid and pid not in seen:
            if pid in named:
                return True
            seen.add(pid)
            pid = parents.get(pid)
        return False
    owner = {f: claim[0] for f, claim in owners(store).items()}
    from .mapping import claims
    globs = [(p.meta.get("id"), g) for p in store.parts for g in p.meta.get("paths") or []]

    def part_of(f: str) -> str | None:
        # A file new in this checkpoint isn't in git's list when the map last looked; its most specific glob decides.
        if f in owner:
            return owner[f]
        from .mapping import specificity
        hits = sorted(((specificity(g, f), pid) for pid, g in globs if claims(g, f)), reverse=True)
        return hits[0][1] if hits else None
    return sorted(set(kept) | {f for f in code_files if inside(part_of(f))})


def proven(store: Store, meta: dict) -> list[str]:
    """What a piece of work checked: by hand (`checked`), and by the passing test runs in its evidence."""
    return list(dict.fromkeys((meta.get("checked") or []) + tested_and_delivered(store, meta)))


def refresh_saved(store: Store, doc: Doc, saved: gitops.Commit) -> str | None:
    """Bring a saved entry's proof up to date after its record changed: stamp what it checked, give what it
    delivered the files of its checkpoint, and commit the records (never code)."""
    meta = doc.meta
    stamp = meta.get("stamp") or {"at": ids.now_iso(), "hashes": {}}
    for rid in proven(store, meta):
        stamp["hashes"].setdefault(rid, text_hash(store.find_block(rid)[1]))
    meta["stamp"] = stamp
    doc.save()
    code_files = sorted({f for c in gitops.history(store.p.root) if meta["id"] in c.trailers("LAE-Log")
                         for f in c.files if not f.startswith(".lae/")})
    for rid in meta.get("delivers") or []:
        fdoc = load(store.find_block(rid)[0].path)
        block = fdoc.block(rid)
        new = requirement_paths(store, store.feature_of(rid), block, code_files)
        if code_files and new != block.items("paths"):
            block.fields["paths"] = new
            fdoc.put_block(block)
            fdoc.save()
    return record_commit(store, [store.lae], f"update the record of {meta['id']}")

def allow_once(store: Store, rel: str, person: str) -> None:
    allowed = read_json(store.p.local / "allowed-once.json", {})
    allowed[rel] = {"by": person, "at": ids.now_iso()}
    write_json(store.p.local / "allowed-once.json", allowed)


def checkpoint(store: Store, log_id: str, adopt: bool = False, no_commit: bool = False) -> str | None:
    root = store.p.root
    doc = store.find_doc(log_id)
    meta = doc.meta
    if meta.get("outcome") not in FINISHED:
        raise LaeError(f"{log_id} is still `{meta.get('outcome')}`. Set its outcome (done, partial, abandoned, "
                       "inconclusive or no-code-change) before saving a checkpoint.")
    if "feature" in (meta.get("type") or []) and meta.get("outcome") in ("done", "partial") and not meta.get("delivers"):
        raise LaeError(f"{log_id} is new work but doesn't say which requirements it delivers, so they'd still show "
                       f"\"Not started\". Run `lae log set {log_id} --delivers <IDs>` (and --checked for the ones you "
                       "checked), or give it another type if it delivers none.")
    if adopt:
        # The baseline says what already existed (adoption.md §3). A requirement nobody has built yet (a request from
        # this session, a client wish) has no files implementing it, and counting it as built would hide open work.
        unbuilt = []
        for rid in meta.get("delivers") or []:
            feature = store.feature_of(rid)
            block = feature.doc.block(rid) if feature else None
            if block and not gitops.expand(root, block.items("paths")):
                unbuilt.append(rid)
        if unbuilt:
            raise LaeError(f"The baseline can only include work that already exists, and {', '.join(unbuilt)} "
                           f"{'have' if len(unbuilt) > 1 else 'has'} no files that implement {'them' if len(unbuilt) > 1 else 'it'}. "
                           f"If {'they are' if len(unbuilt) > 1 else 'it is'} new work, take {'them' if len(unbuilt) > 1 else 'it'} "
                           f"out of `delivers` (`lae log set {log_id} --delivers <IDs>`); if {'they exist' if len(unbuilt) > 1 else 'it exists'}, "
                           "list the files in `paths:`.")
    for rid in meta.get("checked") or []:
        if rid not in (meta.get("delivers") or []) and not any(rid in (d.meta.get("delivers") or []) for d in store.log):
            raise LaeError(f"{log_id} says it checked {rid}, but no piece of work delivers {rid}.")
    if not no_commit:
        problem = gitops.identity_problem(root) or (
            f"git is in the middle of a {op}; finish or abort it first." if (op := gitops.in_progress_operation(root)) else None)
        if problem:
            raise LaeError(problem)

    no_commit = no_commit or store.settings["workflow"]["checkpoints"] == "off"
    if not no_commit and not store.p.git_writable:
        raise LaeError(READ_ONLY_GIT)
    staged = [f for f in gitops.staged_files(root) if not f.startswith(".lae/")]
    unstaged_code = [f for f in gitops.unstaged_changes(root) if not f.startswith(".lae/")]
    saved = gitops.checkpoint_of(root, log_id, store.p.rel(doc.path)) if not staged and not no_commit else None
    if saved:
        # The work is already saved; what changed is its record (requirements filled in afterwards, a better
        # summary), so it's a record commit and the work keeps one checkpoint.
        return refresh_saved(store, doc, saved)
    if not staged and unstaged_code and not adopt and not no_commit:
        listing = "\n".join(f"  {f}" for f in unstaged_code[:30])
        raise LaeError("Nothing is staged. These files changed; stage the ones that belong to this work with "
                       f"`git add <file>`, then run `lae checkpoint {log_id}` again:\n{listing}")

    allowed = read_json(store.p.local / "allowed-once.json", {})
    limit = store.settings["limits"]["large_file_mb"]
    refused = []
    for rel in staged:
        reason = gitops.refused_reason(root, rel, limit)
        if reason and rel not in allowed:
            refused.append(f"  {rel} {reason}")
    ignored = [f for f in staged if subprocess.run(["git", "check-ignore", "-q", "--no-index", f], cwd=root).returncode == 0]
    refused += [f"  {f} is listed in .gitignore" for f in ignored if f not in allowed]
    if refused:
        raise LaeError("Not saved. These staged files shouldn't go into the project's history:\n" + "\n".join(refused) +
                       "\nUnstage them (`git restore --staged <file>`), or ask the owner whether to allow one "
                       "(`lae allow-once <file> --by owner`).")

    if not no_commit:
        untested = []
        for ev_id in meta.get("evidence") or []:
            receipt = store.receipt(ev_id)
            if receipt and receipt.get("superseded_by"):
                raise LaeError(f"{ev_id} was replaced by a re-check ({receipt['superseded_by']}); list that one in the "
                               "log entry's evidence instead.")
            for cover in (receipt or {}).get("covers", {}).values():
                tested = cover.get("files") or {}
                staged_now = gitops.index_blobs(root, list(tested))
                untested += [f for f, blob in tested.items()
                             if staged_now.get(f) != blob and f not in untested and not gitops.generated(f)]
        if untested:
            raise LaeError("The check ran with files that this checkpoint wouldn't save as they were tested:\n" +
                           "\n".join(f"  {f}" for f in untested[:20]) + "\nStage them if they belong to this work; "
                           "otherwise move them aside and run the check again, so the evidence matches what's saved.")

    # Stamp and maintain requirement paths, remembering the originals so a failed commit leaves nothing behind.
    touched: dict[Path, str] = {doc.path: doc.path.read_text(encoding="utf-8")}
    hashes = {}
    for rid in proven(store, meta):
        _d, block = store.find_block(rid)
        hashes[rid] = text_hash(block)
    meta["stamp"] = {"at": ids.now_iso(), "hashes": hashes}
    doc.save()
    # Without a commit nothing is staged on purpose, so the changed files stand in for the delivered ones.
    code_files = staged or (unstaged_code if no_commit else [])
    for rid in meta.get("delivers") or []:
        feature = store.feature_of(rid)
        if not feature or not code_files:
            continue
        fdoc = load(feature.doc.path)
        block = fdoc.block(rid)
        if not block:
            continue
        new = requirement_paths(store, feature, block, code_files)
        if new != block.items("paths"):
            touched.setdefault(fdoc.path, fdoc.path.read_text(encoding="utf-8"))
            block.fields["paths"] = new
            fdoc.put_block(block)
            fdoc.save()
    if no_commit:
        return None

    git(root, "add", "-A", "--", ".lae")
    for rel in allowed:
        if rel in staged:
            git(root, "add", "-f", "--", rel)
    trailers = [f"LAE-Log: {log_id}"]
    if meta.get("delivers"):
        trailers.append("LAE-Delivers: " + ", ".join(meta["delivers"]))
    if proven(store, meta):
        trailers.append("LAE-Checked: " + ", ".join(proven(store, meta)))
    if meta.get("evidence"):
        trailers.append("LAE-Evidence: " + ", ".join(meta["evidence"]))
    trailers += [f"LAE-Allowed: {rel}" for rel in allowed if rel in staged]
    if adopt:
        trailers.append("LAE-Adopt: 1")
    message = f"{meta.get('title', log_id)}\n\n{meta.get('summary', '')}\n\n" + "\n".join(trailers)
    result = subprocess.run(["git", "commit", "-q", "-F", "-"], cwd=root, input=message, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        for path, original in touched.items():
            path.write_text(original, encoding="utf-8")
        git(root, "add", "-A", "--", ".lae")
        why = (result.stderr or result.stdout).strip().splitlines()
        raise LaeError("The commit failed, so nothing was saved and the log entry is as it was. Git said:\n  " +
                       "\n  ".join(why[-8:]))
    for rel in [r for r in allowed if r in staged]:
        allowed.pop(rel)
    write_json(store.p.local / "allowed-once.json", allowed)
    return git(root, "rev-parse", "HEAD").strip()


def job_hint(store: Store, log_id: str, sha: str) -> str | None:
    """What the agent should hear after saving work that repeats a job (workflows.md §2, §5). An agent in a fresh
    session can't see that the job was done before; LAE can, by the files the work changed. Work like a job an
    installed workflow was learned from should cite that workflow; work like an earlier job no workflow covers is
    a job the owner keeps asking for, which the agent may offer to save as one."""
    from .records import load as load_doc
    from .status import Engine
    doc = store.find_doc(log_id)
    if doc.meta.get("workflow"):
        return None  # the agent already said which workflow it used
    commits = {c.sha: c for c in gitops.history(store.p.root)}
    now = {f for f in (commits[sha].files if sha in commits else []) if not f.startswith(".lae/")}
    if not now:
        return None
    engine = Engine(store)
    by_id = {d.meta.get("id"): d for d in store.log}

    def files_of(d: Doc | None) -> set[str]:
        c = engine.log_commit(d) if d else None
        return {f for f in c.files if not f.startswith(".lae/")} if c and c.sha != sha else set()

    def alike(files: set[str]) -> bool:
        return bool(files) and len(now & files) / len(now | files) >= 0.5
    covered = set()
    for path in sorted((store.lae / "workflows").glob("*/workflow.md")):
        m = load_doc(path).meta
        evidence = set(listed(m.get("evidence")))
        covered |= evidence
        installed = m.get("installed") or {}
        if installed.get("version") and m.get("status") != "retired" and any(alike(files_of(by_id.get(e))) for e in evidence):
            return (f"This work looks like the job the “{m.get('title')}” workflow covers. If you used it, say so and cite "
                    f"it: `lae log set {log_id} --workflow {m.get('id')}@v{installed['version']}`.")
    for d in sorted(store.log, key=lambda d: str(d.meta.get("started")), reverse=True):
        m = d.meta
        if m.get("id") in covered or m.get("id") == log_id or m.get("outcome") not in ("done", "partial"):
            continue
        # The same kind of work on the same feature, not only the same files (Gate B m14: two unrelated changes to
        # the same two files were called the same job).
        same_kind = set(listed(m.get("type"))) & set(listed(doc.meta.get("type")))
        same_feature = set(listed(m.get("features"))) == set(listed(doc.meta.get("features")))
        if alike(files_of(d)) and same_kind and same_feature:
            return (f"This looks like a job done before: “{m.get('title')}” ({m['id']}). If the owner will keep asking "
                    "for it, offer in one line to save it as a workflow, unless they already said no "
                    "(lae-workflows, references/capture.md).")
    return None


def checkpoints(store: Store) -> list[gitops.Commit]:
    return [c for c in gitops.history(store.p.root) if c.trailers("LAE-Log")]


# ----- undo -----

def undo(store: Store, log_id: str, and_later: bool = False, dry_run: bool = False) -> str:
    root = store.p.root
    doc = store.find_doc(log_id)
    target = gitops.checkpoint_of(root, log_id, store.p.rel(doc.path))
    if not target:
        raise LaeError(f"{log_id} has no checkpoint, so there's nothing to undo in git.")
    if len(target.parents) > 1:
        raise LaeError(f"{log_id} was saved as a merge commit. Merges aren't undone automatically; "
                       "ask your agent to remove the change by hand, as a new piece of work.")
    history = gitops.history(root)
    later = []
    for c in history:
        if c.sha == target.sha:
            break
        if c.trailers("LAE-Log") and not c.trailers("LAE-Reverts"):
            later.append(c)
    commits = (later + [target]) if and_later else [target]
    code_files = sorted({f for c in commits for f in c.files if not f.startswith(".lae/")})
    warnings = [what for what, pats in UNDO_WARN.items() if any(gitops.matches(f, pats) for f in code_files)]
    released_after = [d for d in store.log if (d.meta.get("release") or {}).get("tag") and
                      str(d.meta.get("started")) > target.time.isoformat()]
    if released_after:
        warnings.append("a release made since then (the live site keeps the change until the next release)")
    lines = [f"Undo {'these changes' if len(commits) > 1 else 'this change'}:"]
    for c in commits:
        lines.append(f"  {c.subject} ({', '.join(c.trailers('LAE-Log'))})")
    lines.append("Files put back as they were: " + (", ".join(code_files) if code_files else "none (records only)"))
    if later and not and_later:
        overlapping = [c for c in later if set(c.files) & set(code_files)]
        if overlapping:
            lines.append("Later work changed the same files: " + "; ".join(c.subject for c in overlapping) +
                         ". If the undo conflicts, use --and-later.")
    if warnings:
        lines.append("Git can't undo: " + "; ".join(warnings) + ".")
    putting_back = "undo" in (doc.meta.get("type") or []) and str(doc.meta.get("title", "")).startswith("Undid: ")
    lines.append("All records stay; what the undo took back shows as built again." if putting_back else
                 "All records stay; what was built shows as Undone.")
    summary = "\n".join(lines)
    if dry_run:
        return summary
    if not store.p.git_writable:
        raise LaeError(READ_ONLY_GIT)
    problem = gitops.identity_problem(root) or (
        f"git is in the middle of a {op}; finish or abort it first." if (op := gitops.in_progress_operation(root)) else None)
    if problem:
        raise LaeError(problem)
    if any(f.startswith(".lae/") for f in gitops.unstaged_changes(root) + gitops.staged_files(root)):
        record_commit(store, [store.lae], "records before undo")
    if gitops.dirty_tracked(root):
        raise LaeError("There are changes that aren't saved yet. Save or set them aside first (checkpoint them, "
                       "or `git stash`), then undo.")
    for c in commits:
        result = subprocess.run(["git", "revert", "--no-commit", c.sha], cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if result.returncode != 0:
            subprocess.run(["git", "revert", "--abort"], cwd=root, capture_output=True)
            # The tree was clean before the undo started, so this only discards the failed attempt.
            if gitops.dirty_tracked(root):
                git(root, "reset", "-q", "--hard", "HEAD")
            raise LaeError("Nothing was changed: later work depends on this change, so undoing it alone conflicts.\n"
                           f"Choose: undo this and everything after it (`lae undo {log_id} --and-later`), "
                           "or ask your agent to remove the change by hand, as a new piece of work.")
    git(root, "checkout", "HEAD", "--", ".lae")
    undone_ids = [i for c in commits for i in c.trailers("LAE-Log")]
    title = doc.meta.get("title", log_id)
    redo = "undo" in (doc.meta.get("type") or []) and str(title).startswith(("Undid: ", "Put back: "))
    title = (f"Put back: {title.split(': ', 1)[1]}" if str(title).startswith("Undid: ") else f"Undid: {title.split(': ', 1)[1]}") if redo else f"Undid: {title}"
    undo_doc = create_dated(store, "LOG", "log", title,
                            {"kind": "log", "type": ["undo"], "outcome": "done", "origin": "work",
                             "summary": (f"Put back the work that {', '.join(undone_ids)} had undone." if redo else
                                         f"Put the code back as it was before {', '.join(undone_ids)}.") + " The records are kept.",
                             "features": listed(doc.meta.get("features")), "delivers": [], "checked": [], "evidence": [],
                             "reverts": undone_ids, "started": ids.now_iso()}, LOG_SECTIONS, monthly=True)
    undo_doc.set_section("What changed", summary)
    undo_doc.save()
    git(root, "add", "-A", "--", ".lae")
    message = (f"{'Put back' if title.startswith('Put back: ') else 'Undo'}: {title.split(': ', 1)[1]}\n\n" + summary + "\n\n" +
               f"LAE-Log: {undo_doc.meta['id']}\nLAE-Reverts: {', '.join(undone_ids)}")
    result = subprocess.run(["git", "commit", "-q", "-F", "-"], cwd=root, input=message, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        # The tree was clean when the undo started, so going back to HEAD loses nothing but this attempt.
        subprocess.run(["git", "revert", "--quit"], cwd=root, capture_output=True)
        git(root, "reset", "-q", "--hard", "HEAD")
        undo_doc.path.unlink(missing_ok=True)
        why = (result.stderr or result.stdout).strip().splitlines()
        raise LaeError("Nothing was undone: the commit failed. Git said:\n  " + "\n  ".join(why[-8:]))
    return summary


# ----- releases and pushing -----

def release(store: Store, version: str, place: str, verified_by: str | None, log_id: str | None) -> Doc:
    root = store.p.root
    if not store.p.git_writable:
        raise LaeError(READ_ONLY_GIT)
    tag = version if version.startswith("v") else f"v{version}"
    if git(root, "rev-parse", "-q", "--verify", f"refs/tags/{tag}", check=False).strip():
        raise LaeError(f"The tag {tag} already exists.")
    if verified_by and not store.receipt(verified_by):
        raise LaeError(f"No evidence receipt {verified_by}.")
    carried = released_work(store, root)  # before this release's own entry exists
    doc = create_dated(store, "LOG", "log", f"Version {version.lstrip('v')} went live",
                       {"kind": "log", "type": ["release"], "outcome": "done", "origin": "work",
                        "summary": f"Version {version.lstrip('v')} is live ({place}).", "features": [], "delivers": [],
                        "checked": [], "evidence": [verified_by] if verified_by else [], "started": ids.now_iso(),
                        "release": {"place": place, "tag": tag, "verified": verified_by or None, "follows": log_id}},
                       LOG_SECTIONS, monthly=True)
    doc.set_section("What changed", carried)
    receipt = store.receipt(verified_by) if verified_by else None
    doc.set_section("How it was checked", f"Checked on {place} after it went up: {receipt.get('summary') or verified_by}."
                    if receipt else f"Not checked on {place} yet.")
    doc.save()
    record_commit(store, [doc.path], f"release {tag}")
    git(root, "tag", "-a", tag, "-m", f"Release {tag} ({place})")
    return doc


def released_work(store: Store, root) -> str:
    """What this release carries: the pieces of work saved since the last release, by title (S14: the release's own
    entry said nothing, so it read as empty beside the incident it closed)."""
    last = [(d.meta.get("release") or {}).get("tag") for d in store.log if (d.meta.get("release") or {}).get("tag")]
    since = git(root, "rev-parse", "-q", "--verify", f"refs/tags/{last[-1]}^{{commit}}", check=False).strip() if last else ""
    titles = []
    for c in gitops.history(root):
        if c.sha == since:
            break
        for log_id in c.trailers("LAE-Log"):
            try:
                title = store.find_doc(log_id).meta.get("title") or log_id
            except LaeError:
                continue
            if title not in titles:
                titles.append(title)
    if not titles:
        return "No new piece of work since the last release; the same version went up again."
    shown = "\n".join(f"- {t}" for t in titles[:15])
    return f"What went live{' since the last release' if last else ''}:\n{shown}" + (f"\n- and {len(titles) - 15} more" if len(titles) > 15 else "")


def push(store: Store, yes_public: bool = False) -> str:
    root = store.p.root
    if not store.p.git_writable:
        raise LaeError(READ_ONLY_GIT)
    visibility = gitops.remote_visibility(root)
    if visibility == "none":
        raise LaeError("There's no backup remote. Ask the owner whether to connect a private GitHub repository.")
    if visibility == "public" and not yes_public:
        raise LaeError("The remote is PUBLIC. Pushing would publish the project's records, including client quotes "
                       "and names. Only push with the owner's explicit yes (`lae push --public-ok`).")
    result = subprocess.run(["git", "push", "--follow-tags"], cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise LaeError("Push failed: " + (result.stderr or result.stdout).strip())
    return visibility
