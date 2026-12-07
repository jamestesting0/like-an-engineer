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
    # Outside services own no files: "Where to look" is about the project's own code (Gate B: "(no paths yet)").
    parts = [d for d in store.parts if not d.meta.get("parent") and d.meta.get("role") != "service"]
    if parts:
        lines += ["", "## Where to look", "| Task | Location | Notes |", "|---|---|---|"]
        held = area_files(store)
        nested = [f.rsplit("/", 1)[0] + "/" for f in gitops.tracked_files(store.p.root) if f.endswith("/AGENTS.md")]
        # A nested AGENTS.md goes on the area holding most of its folder's files; one in a folder several areas share
        # is said once under the table.
        home, shared = {}, []
        for n in nested:
            counts = {a: sum(f.startswith(n) for f in files) for a, files in held.items()}
            best = max(counts, key=counts.get) if counts else None
            if best and counts[best] * 2 > sum(counts.values()):
                home.setdefault(best, []).append(n)
            else:
                shared.append(n)
        for d in parts:
            pid = d.meta.get("id")
            # Before any file exists, the area's globs say where its files will be.
            where = ", ".join(folders(held.get(pid, [])) or effective_paths(store, d)[:4]) or "(no paths yet)"
            note = d.meta.get("summary", "") + "".join(f" Read {n}AGENTS.md first." for n in home.get(pid, []))
            lines.append(f"| {d.meta.get('title')} | {where} | {note.strip()} |")
        if shared:
            lines += ["", "Before changing files in " + ", ".join(shared) + ", read the AGENTS.md there."]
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
    # Only runs that worked: a counted runner that passed with tests (Gate B m7: runs that couldn't run, and runs of
    # test folders since deleted, were proposed as the project's checks).
    commands = sorted({r["command"] for r in store.receipts if r.get("runner") and r.get("exit") == 0 and (r.get("tests") or 0) > 0
                       and not r.get("unrun")}, key=len)[:3]
    if commands:
        lines += ["", "## Checking a change"] + [f"- `{c}`" for c in commands]
    run = commands_in(p.section("How to run it"))
    if run or commands:
        lines += ["", "## Commands", "```bash"] + run[:6] + commands[:2] + ["```"]
    return "\n".join(not_said(lines, own_text(store)))


def own_text(store: Store) -> str:
    """What the project's AGENTS.md says itself: everything but LAE's working agreement and the playbook section."""
    text = re.sub(r"<!-- lae:begin[\s\S]*?<!-- lae:end -->", "", agents_md(store))
    return re.sub(re.escape(BEGIN) + r"[\s\S]*?" + re.escape(END), "", text)


def _words(text: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", text.lower()).split())


def not_said(lines: list[str], own: str) -> list[str]:
    """The draft less every rule or command the project's AGENTS.md already says (it stays where the owner wrote it),
    and less any heading left with nothing under it."""
    said = _words(own)
    kept = [line for line in lines if not (line.startswith(("- ", "* ")) and _words(line[2:]) and _words(line[2:]) in said)]
    out = []
    for i, line in enumerate(kept):
        if line.startswith("## "):
            rest = next((x for x in kept[i + 1:] if x.strip()), "")
            if not rest or rest.startswith("## "):
                continue
        out.append(line)
    while out and not out[-1].strip():
        out.pop()
    return out


def area_files(store: Store) -> dict[str, list[str]]:
    """The files each top-level part holds, through the parts inside it."""
    from .mapping import owners
    parts = {p.meta.get("id"): p for p in store.parts}

    def top(pid: str) -> str:
        seen = []
        while parts[pid].meta.get("parent") in parts and pid not in seen:
            seen.append(pid)
            pid = parts[pid].meta["parent"]
        return pid
    held: dict[str, list[str]] = {}
    for f, claim in owners(store).items():
        if claim[0] in parts:
            held.setdefault(top(claim[0]), []).append(f)
    return held


def folders(files: list[str], most: int = 4) -> list[str]:
    """Where an area's files are, in a few folders rather than every file: their folders up to three deep, at most
    `most` of them (the busiest first); files at the top of the project by name."""
    by: dict[str, int] = {}
    for f in files:
        parts = f.split("/")
        # Up to three folders deep: `shop/orders/` and `shop/kitchen/` tell two areas apart where `shop/` wouldn't.
        key = "/".join(parts[:min(len(parts) - 1, 3)]) + "/" if len(parts) > 1 else f
        by[key] = by.get(key, 0) + 1
    ranked = sorted(by, key=lambda k: (-by[k], k))
    return ranked[:most] + (["…"] if len(ranked) > most else [])


def draft(store: Store) -> Doc:
    proposed = draft_text(store)
    current = current_section(store)
    if proposed.strip() == current.strip():
        raise LaeError("The playbook already says everything the records say; nothing to propose.")
    pb_id = ids.dated("PB")
    folder = store.lae / "playbook" / "proposals"
    diff = "\n".join(difflib.unified_diff(current.splitlines(), proposed.splitlines(), "current", "proposed", lineterm=""))
    doc = Doc(folder / f"{pb_id}.md", {"id": pb_id, "kind": "playbook-proposal", "status": "open", "created": ids.now_iso(),
                                       "summary": PLACEHOLDER},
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


PLACEHOLDER = "Edit this line: what changes for the owner, in one plain sentence."


def set_status(store: Store, pb_id: str, status: str, why: str = "") -> Doc:
    doc = next((d for d in proposals(store) if d.meta["id"] == pb_id), None)
    if not doc:
        raise LaeError(f"No playbook proposal {pb_id}.")
    if status == "approved" and str(doc.meta.get("summary") or "").strip() in ("", PLACEHOLDER):
        # The owner says yes to what the summary tells them: an unedited draft told them nothing (and its placeholder
        # became the playbook's commit message).
        raise LaeError(f"{pb_id}'s summary is still the draft's placeholder. Write what changes for the owner in one "
                       "plain sentence (its `summary:`), show them, then record their yes.")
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
    # LAE's working agreement is LAE's to keep short; the budget is for the project's own text.
    own = re.sub(r"<!-- lae:begin[\s\S]*?<!-- lae:end -->", "", text)
    if len(own) > budget:
        sizes = sorted(((len(body), title) for title, body in re.findall(r"^## (.+)\n([\s\S]*?)(?=^## |\Z)", own, re.M)),
                       reverse=True)[:3]
        notes.append(f"too long: AGENTS.md's own text is {len(own):,} characters (budget {budget:,}), not counting LAE's "
                     "working agreement; the longest sections: " + ", ".join(f"{t} ({n:,})" for n, t in sizes)
                     + "; move their detail into guides or nested AGENTS.md files")
    open_ = [d for d in proposals(store) if d.meta.get("status") == "open"]
    if open_:
        notes.append(f"{len(open_)} proposal(s) waiting for the owner: " + ", ".join(d.meta["id"] for d in open_))
    return notes or ["The playbook is current."]


def check_commands(store: Store) -> list[str]:
    section = current_section(store)
    checking = section.split("## Checking a change", 1)[1].split("\n## ", 1)[0] if "## Checking a change" in section else ""
    return re.findall(r"`([^`]+)`", checking)
