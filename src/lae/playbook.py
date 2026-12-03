"""The project playbook (playbook.md): drafted from the records, approved by the owner, kept true."""

from __future__ import annotations

import difflib
import re
import shutil

from . import gitops, ids
from .paths import READ_ONLY_GIT, LaeError, write_json
from .records import Doc, load
from .store import Store

FENCE = "````"
BEGIN = "<!-- lae:playbook -->"
END = "<!-- /lae:playbook -->"


def agents_md(store: Store) -> str:
    path = store.p.root / "AGENTS.md"
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def current_section(store: Store) -> str:
    text = agents_md(store)
    if BEGIN not in text:
        return ""
    return text.split(BEGIN, 1)[1].split(END, 1)[0].strip("\n")


def proposals(store: Store) -> list[Doc]:
    folder = store.lae / "playbook" / "proposals"
    return [load(p) for p in sorted(folder.glob("PB-*.md"))] if folder.is_dir() else []


def commands_in(text: str) -> list[str]:
    """The commands a brief's section gives, in order: each line of its fenced code blocks (comments aside), and its
    inline `code` outside them."""
    out, fenced = [], False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
        elif fenced:
            if line.strip() and not line.lstrip().startswith("#"):
                out.append(line.strip())
        else:
            out += re.findall(r"`([^`]+)`", line)
    return out


def draft_text(store: Store) -> str:
    from .mapping import effective_paths
    p = store.project_doc
    from .adopt import survey
    data = survey(store.p)
    lines = [f"# {p.meta.get('name')}: how to work on this project", "", "## Overview",
             f"{p.meta.get('summary') or 'TODO: one sentence on what this project is.'}"]
    stack = list(data["languages"]) + data["frameworks"]
    if stack:
        lines.append("Built with " + ", ".join(stack[:6]) + ".")
    parts = [d for d in store.parts if not d.meta.get("parent")]
    if parts:
        lines += ["", "## Where to look", "| Task | Location | Notes |", "|---|---|---|"]
        for d in parts:
            globs = effective_paths(store, d)  # an area owns no files itself; its parts do
            paths = ", ".join(globs) or "(no paths yet)"
            nested = any((store.p.root / g.split("*")[0].rstrip("/") / "AGENTS.md").is_file() for g in globs if g)
            lines.append(f"| {d.meta.get('title')} | {paths} | {'Read its AGENTS.md before touching' if nested else d.meta.get('summary', '')} |")
    adopted = [b for b in store.prefs() if b.get("status") == "adopted"]
    never = [b for b in adopted if re.match(r"(?i)(never|don't|do not|no )", b.title)]
    always = [b for b in adopted if b not in never]
    if always:
        lines += ["", "## Conventions"] + [f"- {b.title}" for b in always]
    if never:
        lines += ["", "## Don't"] + [f"- {b.title}" for b in never]
    must = [r for _f, r in store.all_reqs() if r.get("must") == "true"] + [d for d in store.decisions if d.meta.get("must")]
    if must:
        lines += ["", "## Rules that matter"] + [f"- {getattr(m, 'title', None) or m.meta.get('title')}" for m in must]
    commands = sorted({r["command"] for r in store.receipts if r.get("runner")}, key=len)[:3]
    if commands:
        lines += ["", "## Checking a change"] + [f"- `{c}`" for c in commands]
    run = commands_in(p.section("How to run it"))
    if run or commands:
        lines += ["", "## Commands", "```bash"] + run[:6] + commands[:2] + ["```"]
    return "\n".join(lines)


def draft(store: Store) -> Doc:
    proposed = draft_text(store)
    current = current_section(store)
    if proposed.strip() == current.strip():
        raise LaeError("The playbook already says everything the records say; nothing to propose.")
    pb_id = ids.dated("PB")
    folder = store.lae / "playbook" / "proposals"
    diff = "\n".join(difflib.unified_diff(current.splitlines(), proposed.splitlines(), "current", "proposed", lineterm=""))
    doc = Doc(folder / f"{pb_id}.md", {"id": pb_id, "kind": "playbook-proposal", "status": "open", "created": ids.now_iso(),
                                       "summary": "Edit this line: what changes for the owner, in one plain sentence."},
              # Fenced, so the proposal's own `##` headings stay part of it and don't become sections of this file.
              ["## Proposed section", "", FENCE + "markdown", proposed, FENCE, "", "## Changes", "", "```diff", diff, "```"])
    doc.save()
    return doc


def proposed_text(doc: Doc) -> str:
    """The proposed playbook section: everything inside the proposal's fence."""
    body = doc.section("Proposed section")
    start = body.find(FENCE + "markdown\n")
    end = body.rfind("\n" + FENCE)
    if start < 0 or end <= start:
        raise LaeError(f"{doc.meta.get('id')} has no fenced proposal (a {FENCE}markdown … {FENCE} block under ## Proposed section).")
    return body[start + len(FENCE) + len("markdown\n"):end]


def apply(store: Store, pb_id: str) -> str:
    doc = next((d for d in proposals(store) if d.meta["id"] == pb_id), None)
    if not doc:
        raise LaeError(f"No playbook proposal {pb_id}.")
    if doc.meta.get("status") != "approved":
        raise LaeError(f"{pb_id} hasn't been approved by the owner yet (it's `{doc.meta.get('status')}`). "
                       "Show it to them; the web app's Approve, or their yes in chat, approves it.")
    if not store.p.git_writable:
        raise LaeError(READ_ONLY_GIT)
    if "AGENTS.md" in gitops.dirty_tracked(store.p.root) + gitops.unstaged_changes(store.p.root):
        raise LaeError("AGENTS.md has changes that aren't saved yet. Save (commit) or set them aside first, so applying "
                       "the playbook doesn't commit someone else's unfinished edits.")
    section = proposed_text(doc)
    path = store.p.root / "AGENTS.md"
    text = agents_md(store)
    block = f"{BEGIN}\n{section}\n{END}"
    if BEGIN in text:
        before, rest = text.split(BEGIN, 1)
        text = before + block + rest.split(END, 1)[1]
    else:
        lae_block = re.search(r"<!-- lae:begin", text)
        text = (text[:lae_block.start()].rstrip("\n") + "\n\n" + block + "\n\n" + text[lae_block.start():]) if lae_block \
            else (text.rstrip("\n") + "\n\n" + block + "\n")
    path.write_text(text, encoding="utf-8")
    doc.meta["status"] = "applied"
    doc.meta["applied"] = ids.now_iso()
    doc.save()
    write_json(store.lae / "playbook.json", {"applied": pb_id, "at": doc.meta["applied"],
                                             "rules": [b.id for b in store.prefs() if b.get("status") == "adopted"]})
    # Only what this wrote goes in, through a temporary index: never work the agent has staged, nor other records.
    gitops.commit_paths(store.p.root, ["AGENTS.md", store.p.rel(doc.path), store.p.rel(store.lae / "playbook.json")],
                        f"Playbook: {doc.meta.get('summary')}\n\nLAE-Playbook: {pb_id}")
    return pb_id


def set_status(store: Store, pb_id: str, status: str, why: str = "") -> Doc:
    doc = next((d for d in proposals(store) if d.meta["id"] == pb_id), None)
    if not doc:
        raise LaeError(f"No playbook proposal {pb_id}.")
    doc.meta["status"] = status
    if why:
        doc.meta["reason"] = why
    doc.save()
    return doc


def status(store: Store) -> list[str]:
    notes = []
    section = current_section(store)
    text = agents_md(store)
    if not section:
        notes.append("No playbook yet. Draft one with `lae playbook draft`.")
    for path in re.findall(r"`([\w./-]+/)`|\| ([\w./-]+/) \|", section):
        p = next(x for x in path if x)
        if not (store.p.root / p).exists():
            notes.append(f"stale: `{p}` no longer exists")
    adopted = [b for b in store.prefs() if b.get("status") == "adopted"]
    for b in adopted:
        if b.title.lower() not in text.lower():
            notes.append(f"missing: {b.id} {b.title}")
    for b in store.prefs():
        if b.get("status") == "retired" and b.title.lower() in section.lower():
            notes.append(f"retired: {b.id} {b.title} is retired but still in AGENTS.md")
    for line in re.findall(r"^```bash\n(.*?)```", section, re.S | re.M):
        for cmd in line.splitlines():
            exe = cmd.split()[0] if cmd.split() else ""
            if exe and not shutil.which(exe) and not (store.p.root / exe).exists():
                notes.append(f"stale: the command `{exe}` isn't available here")
    budget = store.settings["playbook"]["max_root_chars"]
    if len(text) > budget:
        notes.append(f"too long: AGENTS.md is {len(text):,} characters (budget {budget:,}); move detail into guides or nested files")
    open_ = [d for d in proposals(store) if d.meta.get("status") == "open"]
    if open_:
        notes.append(f"{len(open_)} proposal(s) waiting for the owner: " + ", ".join(d.meta["id"] for d in open_))
    return notes or ["The playbook is current."]


def check_commands(store: Store) -> list[str]:
    section = current_section(store)
    checking = section.split("## Checking a change", 1)[1].split("\n## ", 1)[0] if "## Checking a change" in section else ""
    return re.findall(r"`([^`]+)`", checking)
