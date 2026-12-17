"""The `lae` command (cli.md). Imports are local to each command so hooks start fast."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys


def out(args, data, text: str | None = None) -> None:
    if getattr(args, "json", False):
        print(json.dumps(data, indent=2, ensure_ascii=False, default=str))
    else:
        print(text if text is not None else data)


def store_here():
    from .paths import project
    from .store import Store
    return Store(project())


def said(args):
    """Who said it and how. The CLI is the agent's tool, so it never records `via app`: only the web app,
    where the person clicks themselves, does that."""
    from .paths import LaeError
    from .statements import Said
    if not args.by:
        raise LaeError("Say who said or decided it: --by <person> --via <channel> (and --session/--quote from a conversation).")
    if not args.via:
        raise LaeError("Say how they said it: --via chat|email|call|message|in-person.")
    session = getattr(args, "session", "") or ""
    if session and (session.split(":")[-1] == "web-app" or not re.fullmatch(r"[A-Za-z0-9._:-]+", session)):
        raise LaeError("--session takes the ID of the conversation you heard it in (like claude-code:5f1c…); "
                       "`web-app` is reserved for what the owner enters in the web app.")
    return Said(by=args.by, via=args.via, session=getattr(args, "session", "") or "", quote=getattr(args, "quote", "") or "",
                on_behalf=getattr(args, "for_", "") or "")


def current_session(store) -> str:
    """The session this command runs in, as the session-start hook recorded it: the latest one that started in
    this project and hasn't ended. Without hooks (Codex without LAE's hooks, say), the host's session file being
    written right now is this session, so its write-ups still name it and `lae coverage` can account for it."""
    import time
    from .paths import read_jsonl
    from .sessions import list_project
    latest: dict[str, dict] = {}
    for e in read_jsonl(store.p.local / "sessions.jsonl"):
        if e.get("session_id") and e.get("event") in ("started", "ended"):
            latest[e["session_id"]] = e
    open_ = [e for e in latest.values() if e["event"] == "started"]
    if open_:
        e = max(open_, key=lambda x: str(x.get("time")))
        return f"{e.get('host')}:{e['session_id']}"
    live = [s for s in list_project(store.p.root) if time.time() - s["modified"] < 120]
    return f"{live[0]['host']}:{live[0]['session_id']}" if live else ""


# The record files as they were when this command started (`run_command`), so `committed` knows which it wrote.
_records_before: dict = {}


def committed(store, paths, action: str) -> None:
    """Commit what this command wrote. `.lae` stands for the records it changed, never the whole folder: someone's
    unsaved or staged edit to another record stays theirs to save."""
    from .work import record_commit, record_files
    if store.lae in paths:
        after = record_files(store.p)
        wrote = [store.p.root / rel for rel in _records_before.keys() | after.keys()
                 if _records_before.get(rel) != after.get(rel)]
        paths = [p for p in paths if p != store.lae] + wrote
    record_commit(store, paths, action)


# ----- handlers -----

def cmd_init(args):
    from .init import init, plan_init, remove_block
    from .paths import project
    proj = project()
    if args.remove_block:
        for name in ("AGENTS.md", "CLAUDE.md"):
            if remove_block(proj.root / name):
                print(f"Removed the working agreement from {name}.")
        return
    if args.dry_run:
        actions = plan_init(proj)
        print("`lae init` would:\n" + "\n".join(f"- {a}" for a in actions) if actions else "Nothing to do; LAE is set up here.")
        return
    reconnect = proj.exists()
    from . import gitops
    setup_files = ("AGENTS.md", "CLAUDE.md", ".gitignore", ".gitattributes")
    before = {f: (proj.root / f).read_bytes() if (proj.root / f).is_file() else None for f in setup_files}
    tracked = set(gitops.tracked_files(proj.root))
    dirty = set(gitops.dirty_tracked(proj.root))
    done = init(proj, args.name or "", args.summary or "", args.owner or "")
    # Commit what init wrote, but never someone's own uncommitted edits to the same files.
    ours = [f for f in setup_files if (proj.root / f).is_file() and (proj.root / f).read_bytes() != before[f]
            and (before[f] is None or (f in tracked and f not in dirty))
            and subprocess.run(["git", "check-ignore", "-q", f], cwd=proj.root).returncode != 0]  # never force an ignored file in
    from .store import Store
    committed(Store(proj), [proj.lae] + [proj.root / f for f in ours], "set up LAE" if not reconnect else "reconnect LAE")
    if reconnect:
        print("This project already has LAE records; reconnected this computer (settings, merge driver, working agreement).")
        print("Sessions and test output from other computers aren't available here.")
    for d in done:
        print(f"- {d}")


def cmd_new(args):
    from . import ids
    from .paths import LaeError
    from .store import (DECISION_SECTIONS, FLOW_SECTIONS, LOG_SECTIONS, LOG_TYPES, PART_SECTIONS, PLAN_SECTIONS,
                        SOURCE_SECTIONS, create_dated, create_feature)
    from .records import Block, Doc, load, new_doc
    store = store_here()
    kind = args.kind
    if kind == "feature":
        f = create_feature(store, args.title, args.key or "", args.summary or "", args.stage or "defining")
        out(args, {"path": str(f.doc.path), "key": f.key}, f"Created {f.key} at {store.p.rel(f.doc.path)}")
    elif kind == "source":
        doc = create_dated(store, "SRC", "sources", args.title,
                           {"kind": "source", "type": args.type or "other", "at": ids.now_iso(), "people": [],
                            "summary": args.summary or "", "features": [], "raw": store.settings["privacy"]["raw_sources"]},
                           SOURCE_SECTIONS)
        # Saving the note is the first half; what it asks for becomes requirements before any work (lae-draft).
        out(args, {"id": doc.meta["id"], "path": str(doc.path)},
            f"Created {doc.meta['id']} at {store.p.rel(doc.path)}. Write their words under What was said, then turn what it "
            f"asks for into requirements before building (`lae list features`, `lae new feature …`, `lae next <KEY>`), "
            f"each with `source: note {doc.meta['id']} \"<their words>\" <person>`.")
    elif kind == "plan":
        sections = PLAN_SECTIONS
        if args.feature:
            feature = store.feature(args.feature)
            path = feature.folder / "plan.md"
            # A plan per change: titled by what the change does. The feature's earlier plan, once approved and
            # unchanged since, is kept in its versions, and the new plan takes its place.
            key, scope, title = feature.key, "feature", args.title or args.summary or f"{feature.title}: how we'll build it"
            sections = [s for s in PLAN_SECTIONS if s != "Goals"]  # goals are a system plan's
            approved = feature.versions("plan")
            if path.exists() and approved and load(path).lines == approved[-1].lines and not approved[-1].meta.get("withdrawn"):
                path.unlink()
        else:
            if not args.key or not args.title:
                raise LaeError("A system plan needs a title and its own key: `lae new plan \"<title>\" --key BU --scope project`.")
            path = store.lae / "plans" / ids.slugify(args.title) / "plan.md"
            key, scope, title = args.key, args.scope or "project", args.title
        if path.exists():
            raise LaeError(f"{store.p.rel(path)} already exists.")
        doc = new_doc(path, {"kind": "plan", "key": key, "title": title, "summary": args.summary or "", "scope": scope,
                             "parts": [], "created": ids.now_iso()}, sections)
        doc.save()
        out(args, {"path": str(path), "key": key}, f"Created the plan at {store.p.rel(path)}")
    elif kind == "decision":
        # `--why "<reason>"` gives the reason in words; `--reason unknown` says nobody knows it. A sentence given to
        # --reason is taken as the reason itself, since that's what an agent writing quickly means by it.
        why = args.why or (args.reason if args.reason and args.reason not in ("given", "unknown") else "")
        origin = "unknown" if args.reason == "unknown" and not args.why else "given"
        if origin == "given" and not why and args.reason != "given":
            raise LaeError('Give the reason with --why "<the reason, as stated at the time>", or --reason unknown.')
        proposed = args.status == "proposed"
        if proposed and (args.by or args.found):
            raise LaeError("A proposed decision is nobody's yet: leave out --by and --found, and when the owner says yes, "
                           "record it with `lae decision accept <DEC-ID> --by <person> --via <channel>`.")
        doc = create_dated(store, "DEC", "decisions", args.title,
                           # --found: a choice already made in the code or docs, which the agent records but didn't make.
                           # --status proposed: a choice waiting for the owner's yes (model.md §9), decided by nobody
                           # until `lae decision accept`.
                           {"kind": "decision", "status": args.status or "accepted",
                            "decided_by": None if proposed else args.by or ("found" if args.found else "agent"),
                            **({"learned_from": args.source} if args.source else {"learned_from": "code"} if args.found else {}),
                            **({"created": ids.now_iso()} if proposed else {}),
                            "decided_at": None if proposed else ids.now_iso(), "reason": {"origin": origin, "by": args.by or "agent",
                                                                    "at": ids.now_iso(), "reviewed_by": None},
                            "summary": args.summary or "", "for_you": "", "features": [store.feature(args.feature).slug] if args.feature else [],
                            "parts": [], "sessions": [args.session or current_session(store)] if (args.session or current_session(store)) else [],
                            "replaces": [], "replaced_by": []}, DECISION_SECTIONS)
        if why:
            doc.set_section("Why", why)
            doc.save()
        out(args, {"id": doc.meta["id"], "path": str(doc.path)}, f"Created {doc.meta['id']} at {store.p.rel(doc.path)}")
    elif kind == "log":
        types = [t.strip() for t in (args.type or "feature").split(",")]
        unknown = [t for t in types if t not in LOG_TYPES and not t.startswith("x-")]
        if unknown:
            raise LaeError(f"Unknown type {', '.join(unknown)}. Types: {', '.join(sorted(LOG_TYPES))} (or x-<your own>).")
        doc = create_dated(store, "LOG", "log", args.title,
                           # An entry dated by --date is written from history (Gate B, m11: the skill had the agent set
                           # `origin: history` by hand).
                           {"kind": "log", "type": types, "outcome": "in-progress", "origin": "history" if args.date else "work",
                            "summary": args.summary or "", "features": [store.feature(args.feature).slug] if args.feature else [],
                            "delivers": [], "checked": [], "evidence": [], "steps": [], "decisions": [], "parts": [],
                            "sessions": [s for s in [args.session or current_session(store)] if s],
                            # When the work was done: now, or for an entry written from history, the day it happened.
                            "started": ids.date_iso(args.date) if args.date else ids.now_iso()},
                           LOG_SECTIONS, monthly=True)
        unknown_session = "" if doc.meta["sessions"] else (
            " No session recorded: LAE can't tell which conversation this is (no hooks here, and no session file of "
            "this project's being written). Add it with `--session <host:id>` when you start the entry.")
        out(args, {"id": doc.meta["id"], "path": str(doc.path)},
            f"Created {doc.meta['id']} at {store.p.rel(doc.path)}.{unknown_session}")
    elif kind in ("part", "flow"):
        from .mapping import LAYERS, PART_ID, ROLES, refuse_part_id
        if args.id and not PART_ID.match(args.id):
            raise LaeError(f"`{args.id}` can't be an id: lowercase letters and digits joined by single hyphens.")
        slug = args.id or ids.slugify(args.title)
        if kind == "part":
            refuse_part_id(store, slug)
        folder = store.lae / "map" / ("parts" if kind == "part" else "flows")
        path = folder / f"{slug}.md"
        if path.exists():
            raise LaeError(f"{store.p.rel(path)} already exists.")
        meta = {"kind": kind, "id": slug, "title": args.title, "summary": args.summary or ""}
        if kind == "part":
            role = args.role or "internal"
            if role not in ROLES:
                raise LaeError(f"`--role` is internal, service, planned or support, not `{role}`: "
                               + "; ".join(f"{name}: {what}" for name, what in ROLES.items()) + ".")
            if args.parent and not (folder / f"{args.parent}.md").is_file():
                raise LaeError(f"No part `{args.parent}` to put this one inside (`lae list parts`); create parts top-down.")
            if args.layer and args.layer not in LAYERS:
                raise LaeError(f"`--layer` is entry, logic, data, service, setup or support, not `{args.layer}`: "
                               + "; ".join(f"{name}: {what}" for name, what in LAYERS.items()) + ".")
            if args.layer and args.parent:
                raise LaeError("Only a part at the top takes `--layer`; the parts inside it are in its lane.")
            meta.update({"parent": args.parent or None, "role": role, **({"layer": args.layer} if args.layer else {}),
                         **({"service": ""} if role == "service" else {}),
                         "paths": [], "depends_on": [], "reviewed": {}})
            summary = "" if args.summary else "`summary` (one plain sentence of at most 100 characters, naming no files)"
            # The full instructions once, while the map is new; after that a reminder, since the agent has read them.
            if len(store.parts) > 2 and role != "service":
                fill = ("Fill in its page as the first ones: " + (f"{summary}, " if summary else "") + "`paths:`, "
                        "`depends_on:`, Key files, What it does and What people can do here (map.md, Writing the map).")
            elif role == "service":
                fill = (f"Fill in `service:` (the outside service's name, such as Resend){f' and {summary}' if summary else ''}. It owns no "
                        "files, so `paths:` stays empty; each part that uses it connects to it, with a label.")
            else:
                fill = (f"Fill in {f'{summary}, ' if summary else ''}`paths:` (globs), `depends_on:` as `{{id: <part>, label: <what this part does "
                        "with it>}`, under Key files a line `- path — what it is responsible for` for every code file (a "
                        "folder line may cover 3 or more of one kind; `lae map files <id>` lists the undescribed), under What it "
                        "does 2–4 plain sentences on what it does for people, and under What people can do here every "
                        "command, page, job or other entry point in its code, one per line: `- `/orders list` — shows "
                        "today's orders (Staff)`, ending each with who can use it (`lae map entrypoints` finds them)."
                        + (" A support part needs no connections; tests may have one, `checks`, to what they test."
                           if role == "support" else ""))
        else:
            meta.update({"type": "procedure" if args.procedure else "system", "parts": []})
            tag = "person or tool" if args.procedure else "part-id"
            fill = (f"Write 3–12 steps of at most 25 words, `1. [{tag}] what happens`, with a branch as "
                    f"`- if <condition> → [{tag}] what happens`.")
        doc = new_doc(path, meta, PART_SECTIONS if kind == "part" else FLOW_SECTIONS)
        doc.save()
        if kind == "part" and (meta.get("role") or "internal") != "service":
            words = len(args.title.split())
            if len(store.parts) <= 3:
                fill += (" Plan for the map's rules now: a name of 1–4 words"
                         + (f" (this one has {words} words; rename it with `lae map rename`)" if words > 4 else "")
                         + ", and a part with more than about 25 source files, or a second job, gets parts of its own.")
            elif words > 4:
                fill += f" Its name has {words} words; keep to 4 (`lae map rename`)."
        out(args, {"id": slug, "path": str(path)}, f"Created {store.p.rel(path)}. {fill}")
    elif kind == "study":
        from .studies import create
        doc = create(store, args.title, args.size, args.shape or "choice", args.feature)
        out(args, {"id": doc.meta["id"], "path": str(doc.path)}, f"Created {doc.meta['id']} at {store.p.rel(doc.path)}. "
            "Fill it in as lae-record's studies reference shows, then `lae study ready` it.")
    elif kind in ("learned", "health"):
        from .adopt import set_plan
        doc = store.adoption()
        if not doc:
            set_plan(store.p, "standard")
            doc = store.adoption()
        prefix = "LEARN" if kind == "learned" else "HEALTH"
        bid = store.next_numbered(prefix, doc)
        if kind == "learned":
            if not args.plain:
                raise LaeError('Add what it means for the owner, in one plain line: --plain "<meaning>". They are asked '
                               "whether it is right, so it must be in words they can judge.")
            fields = {"kind": args.type or "other", "origin": args.origin or "agent", "detail": args.summary or "",
                      "plain": args.plain, "state": "open", "reviewed": "", "record": ""}
        else:
            fields = {"level": args.level or "warn", "plan": args.plan or "", "state": "open",
                      **({"detail": args.detail} if args.detail else {})}
        doc.put_block(Block(bid, args.title, fields), section="Learned" if kind == "learned" else "Health")
        doc.save()
        out(args, {"id": bid}, f"Added {bid}")
    del Doc


def cmd_log(args):
    """`lae log set <LOG-ID> …`: fill in a log entry's fields without hand-editing its YAML."""
    from .paths import LaeError
    from .store import OUTCOMES, listed
    store = store_here()
    doc = store.find_doc(args.id)
    if doc.meta.get("kind") != "log":
        raise LaeError(f"{args.id} isn't a log entry.")
    if args.workflow:
        from .workflows import cite
        doc.meta["workflow"] = cite(store, args.workflow)  # an unknown workflow or version is refused here
    lists = {"delivers": args.delivers, "checked": args.checked, "evidence": args.evidence, "steps": args.steps,
             "decisions": args.decisions, "parts": args.parts}
    for name, value in lists.items():
        if value is not None:
            items = [x.strip() for x in value.split(",") if x.strip()]
            for item in items if name in ("delivers", "checked") else []:
                store.find_block(item)  # an ID that doesn't exist is refused here, not discovered later
            for item in items if name == "evidence" else []:
                if not store.receipt(item):
                    raise LaeError(f"No receipt {item}. `lae list evidence` shows them.")
            doc.meta[name] = items
    if args.outcome:
        if args.outcome not in OUTCOMES:
            raise LaeError(f"Outcome is one of {', '.join(sorted(OUTCOMES))}.")
        doc.meta["outcome"] = args.outcome
    if args.summary:
        doc.meta["summary"] = args.summary
    if args.title:
        doc.meta["title"] = args.title
    from . import gitops
    from .work import FINISHED, refresh_saved
    saved = gitops.checkpoint_of(store.p.root, args.id, store.p.rel(doc.path))
    here = current_session(store)
    if here and not saved and here not in listed(doc.meta.get("sessions")):
        # A session that finishes another's entry (one cut off mid-task) is part of that write-up.
        doc.meta["sessions"] = listed(doc.meta.get("sessions")) + [here]
    doc.save()
    if saved and doc.meta.get("outcome") in FINISHED:
        refresh_saved(store, doc, saved)  # already-saved work: its proof follows the corrected record at once
    given = [name for name, value in lists.items() if value is not None] + \
        [name for name, value in (("outcome", args.outcome), ("summary", args.summary), ("workflow", args.workflow)) if value]

    def shown(name: str) -> str:
        value = doc.meta.get(name)
        if isinstance(value, list):
            return ", ".join(value) or "(none)"
        return f"“{value}”" if name == "summary" else str(value)
    print(f"{args.id}: " + ("; ".join(f"{name} {shown(name)}" for name in given) or "nothing to set"))


def cmd_next(args):
    store = store_here()
    kind = "Q" if args.question else "S" if args.step else "G" if args.goal else ""
    print(store.next_id(args.key, kind))


def attach(store, rid: str, source: str, keep_local: bool) -> str:
    """Copy a screenshot into the records (`attachments/`), or into local state with --local; returns its name."""
    import shutil
    from pathlib import Path
    from .paths import LaeError
    src = Path(source).expanduser()
    if src.suffix.lower() not in (".png", ".jpg", ".jpeg", ".gif", ".webp") or not src.is_file():
        raise LaeError("--image takes a PNG, JPEG, GIF or WebP file that exists.")
    if src.stat().st_size > 5_000_000:
        raise LaeError("The screenshot is larger than 5 MB.")
    folder = (store.p.local / "attachments") if keep_local else (store.lae / "attachments")
    folder.mkdir(parents=True, exist_ok=True)
    from . import ids
    name = f"{rid}-{ids.now_iso()[:19].replace(':', '').replace('-', '')}{src.suffix.lower()}"
    shutil.copyfile(src, folder / name)
    return name


def cmd_statement(args):
    from . import statements as st
    from .paths import LaeError
    store = store_here()
    c = args.cmd
    if c == "answer":
        doc = st.answer(store, args.id, args.text or "", said(args) if not (args.assumed or args.keep_open) else None,
                        assumed=args.assumed, keep_open=args.keep_open)
    elif c == "confirm":
        if args.retract:
            doc = st.retract(store, args.id, args.retract, args.why or "", said(args))
        else:
            if args.verdict not in ("works", "problem"):
                raise LaeError("Say `works` or `problem`.")
            image = attach(store, args.id, args.image, args.local) if args.image else ""
            doc = st.confirm(store, args.id, args.verdict == "works", args.note or "", said(args), args.on or "", image)
    elif c == "ack":
        doc = st.ack(store, args.ref, said(args))
    elif c == "stage":
        doc = st.stage(store, args.key, args.stage, said(args))
    elif c == "drop":
        doc = st.drop(store, args.id, args.why, said(args))
    elif c == "plan-changes":
        doc = st.plan_changes(store, args.key, args.text, said(args))
        st.inbox_add(store, "plan-changes", args.text, args.by, args.key)
    elif c == "reason":
        doc = st.reason(store, args.id, args.text or "", said(args), keep_draft=args.keep_draft)
    elif c in ("pref", "rule") and args.action == "propose":
        if c == "rule" and not args.plain:
            raise LaeError('Add what the rule means for the owner, in one plain line: --plain "<meaning>". They adopt it '
                           "or not, so it must be in words they can judge.")
        doc, pid = st.propose(store, args.target, c == "rule", args.source or "", args.seen_in or "", args.plain or "")
        print(f"Proposed {pid}; the owner adopts it with `lae {c} adopt {pid}`.")
    elif c == "pref":
        if args.action == "add":
            doc, pid = st.pref_add(store, args.target, said(args))
            print(f"Added {pid}")
        else:
            doc = st.pref_set(store, args.target, "adopted" if args.action == "adopt" else "retired", said(args))
    elif c == "rule":
        if args.action == "must":
            doc = st.must(store, args.target, said(args))
        else:
            doc = st.pref_set(store, args.target, "adopted" if args.action == "adopt" else "retired", said(args))
    elif c == "learned":
        doc = st.learned(store, args.id, args.state, args.note or "", said(args))
    elif c == "health" and args.set == "edit":
        doc = st.health_edit(store, args.id, args.risk, args.plan, args.detail)
    elif c == "health":
        if not args.state:
            raise LaeError("Give the state: `lae health set <HEALTH-ID> open|planned|fixed|accepted-risk`.")
        doc = st.health_set(store, args.id, args.state, log=args.log, evidence=args.evidence)
    else:
        raise LaeError(c)
    if not (c in ("pref", "rule") and args.action == "propose") and c != "health":
        # What people say is committed at once, so it can't be lost or quietly changed, and only the records this
        # command wrote. A proposal or a health finding is the agent's own record, nobody's statement: it goes in with
        # the next commit of records, the checkpoint of the work it belongs to.
        committed(store, [store.lae], f"{c} {getattr(args, 'id', '') or getattr(args, 'key', '') or getattr(args, 'target', '') or ''}".strip())
    print(f"Recorded ({c}). {store.p.rel(doc.path)}")


def cmd_versions(args):
    from . import statements as st
    store = store_here()
    if args.cmd == "freeze":
        only = [x.strip() for x in (args.only or "").split(",") if x.strip()] or None
        doc = st.freeze(store, args.key, args.kind, said(args), only=only)
        committed(store, [store.lae], f"freeze {args.key} {args.kind} v{doc.meta['version']}")
        print(f"Froze version {doc.meta['version']} of {args.key} {args.kind}.")
    elif args.cmd == "unfreeze":
        doc = st.unfreeze(store, args.key, args.kind, int(args.version.lstrip("v")), said(args))
        committed(store, [store.lae], f"withdraw {args.key} {args.kind} {args.version}")
        print(f"Withdrew {args.version} of {args.key} {args.kind}.")
    elif args.cmd == "diff":
        print("\n".join(st.diff(store, args.key, args.kind, args.a, args.b)))


def cmd_status(args):
    from .views import status_text
    store = store_here()
    if args.json:
        from .status import Engine
        engine = Engine(store)
        out(args, {r.id: engine.status(f, r).key for f, r in store.all_reqs()})
    else:
        print(status_text(store, args.feature))


def cmd_list(args):
    from .views import list_items
    store = store_here()
    rows = list_items(store, args.kind, {"feature": args.feature, "status": args.status, "agreement": args.agreement,
                                         "for": args.for_, "reason": args.reason})
    if args.since:
        rows = [r for r in rows if str(r.get("started", "9999")) >= args.since]
    if args.sample:
        import random
        rng = random.Random(args.seed)
        rows = rng.sample(rows, min(args.sample, len(rows)))
    if args.json:
        out(args, rows)
        return
    for r in rows:
        keys = ("label", "stage", "outcome", "state", "reason") if r.get("label") else ("status", "stage", "outcome", "state", "reason")
        extra = " · ".join(str(r[k]) for k in keys if r.get(k))
        print(f"{r['id']:<18} {r['title']}" + (f"  [{extra}]" if extra else ""))
    if not rows:
        print("Nothing to list.")


def cmd_show(args):
    store = store_here()
    if args.version:
        from .statements import _version
        doc = _version(store, args.ref, "spec" if store.feature(args.ref) else "plan", args.version)
        print(doc.path.read_text(encoding="utf-8"))
        return
    if args.agreed:
        from .statements import versions
        vs = [v for v in versions(store, args.ref, "spec") if not v.meta.get("withdrawn")]
        print(vs[-1].path.read_text(encoding="utf-8") if vs else "Nothing agreed yet.")
        return
    from .views import show
    print(show(store, args.ref))


def cmd_search(args):
    from .views import search
    hits = search(store_here(), args.words)
    for kind, item_id, title in hits:
        print(f"{kind:<12} {item_id:<18} {title}")
    if not hits:
        print("Nothing matches.")


def cmd_context(args):
    from .views import context
    print(context(store_here(), args.topic, args.max_chars))


def cmd_trace(args):
    from .views import impact, trace
    store = store_here()
    print(trace(store, args.id) if args.cmd == "trace" else impact(store, args.id))


def cmd_questions(args):
    from .views import open_questions, questions_message
    store = store_here()
    if args.as_message:
        print(questions_message(store, args.for_ or "owner"))
        return
    for f, q in open_questions(store):
        if args.for_ and q.get("for") != args.for_:
            continue
        print(f"{q.id:<10} for {q.get('for'):<8} {q.title}")


def cmd_ask(args):
    """`lae ask <Q-ID>…`: say the questions were put to their person now, so `asked:` is when they were asked."""
    from . import ids
    from .paths import LaeError
    store = store_here()
    for qid in args.ids:
        doc, block = store.find_block(qid)
        if not ids.split_keyed(qid) or ids.split_keyed(qid)[1] != "Q":
            raise LaeError(f"{qid} isn't a question.")
        block.fields["asked"] = f"{ids.now_iso()} {args.via}"
        doc.put_block(block)
        doc.save()
    print(f"Marked {', '.join(args.ids)} as asked now, via {args.via}.")


def cmd_report(args):
    from . import ids
    from .paths import LaeError
    from .views import last_report_sent, report_text, save_sent_report, to_html
    store = store_here()
    by = None
    if args.since:
        try:
            by = ids.parse_time(args.since)
        except ValueError:
            raise LaeError(f"`--since` takes a date or time, such as 2026-12-01, not `{args.since}`.") from None
    # A sent report is kept as the client update since the last one sent, which is what `--for-client --since-last` printed.
    last = last_report_sent(store, by) if (by or args.since_last or args.sent) else None
    text = report_text(store, args.for_client or args.sent, last)
    if args.sent:
        rep_id = save_sent_report(store, text, args.to, args.via)
        committed(store, [store.lae], f"report sent to {args.to}")
        print(f"Kept the report as sent ({rep_id}).")
        return
    if args.out:
        from pathlib import Path
        Path(args.out).write_text(to_html("Progress report", text), encoding="utf-8")
        print(f"Wrote {args.out}")
    else:
        print(text)


def codex_can_write_git(root) -> bool:
    """Whether Codex's own settings already let it write the project's git folder (full access, or the folder listed
    as writable), so `lae doctor --host codex` needn't tell the person to add it."""
    import tomllib
    from .paths import git_local
    from .sessions import home
    try:
        conf = tomllib.loads((home() / ".codex" / "config.toml").read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return False
    roots = (conf.get("sandbox_workspace_write") or {}).get("writable_roots") or []
    return conf.get("sandbox_mode") == "danger-full-access" or str(git_local(root).parent) in roots


def cmd_export(args):
    from pathlib import Path
    from .views import export_feature
    html_text = export_feature(store_here(), args.key, args.version)
    path = Path(args.out or f"{args.key}-for-client.html")
    path.write_text(html_text, encoding="utf-8")
    print(f"Wrote {path}")


def cmd_verify(args):
    from .paths import LaeError
    from .verify import recheck, run_check
    store = store_here()
    if args.recheck:
        results = recheck(store, args.affected, args.allow_any)
        print("\n".join(f"{r['id']}: {r['summary']}" for r in results) or "Nothing needed re-checking.")
        return 1 if any(r["exit"] != 0 for r in results) else 0
    cmd = args.command
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        raise LaeError("Give the check command after `--`.")
    steps = [int(x) for x in args.steps.split(",")] if args.steps else None
    covers = [rid.strip() for value in args.covers or [] for rid in value.split(",") if rid.strip()]
    receipt = run_check(store, covers, cmd, steps=steps, on=args.on or "local")
    print(f"{receipt['id']}: {receipt['summary']} (exit {receipt['exit']})")
    attached = attach_receipt(store, receipt)
    if attached:
        print(f"Added to {attached}: evidence {receipt['id']}.")
    if receipt.get("unrun"):
        print("It doesn't count as a failure: the requirements stay as they were. Install what's missing and run it "
              "again, or say in the log entry that it couldn't be checked here, and how to run it.")
    elif not receipt["runner"]:
        print("Note: this isn't a recognised test runner, so it counts as a report, not as evidence. Recognised: pytest, "
              "python -m unittest (a tests.py file: python -m unittest tests), jest, vitest, node --test, bun test, deno test, "
              "go test, cargo test. Say so in your reply too: the owner sees it as reported, not checked.")
    return 1 if receipt["exit"] != 0 else 0


def attach_receipt(store, receipt: dict) -> str | None:
    """A passing test run belongs to the work in progress: when exactly one open log entry is about the covered
    requirements' feature, the receipt goes into its evidence. It counts by itself; `checked` stays for what someone
    checked by hand, so the page never says "reported working" when nobody reported anything."""
    from .store import listed
    if receipt["exit"] != 0 or not receipt.get("runner") or not receipt.get("covers"):
        return None
    features = {x for f in (store.feature_of(rid) for rid in receipt["covers"]) if f for x in (f.slug, f.key)}
    open_ = [d for d in store.log if d.meta.get("outcome") == "in-progress" and features & set(listed(d.meta.get("features")))]
    # An entry already delivering other requirements is other work (Trial 2's S7: a fix for ORD-3 joined the
    # unfinished ORD-2 email entry); one delivering a covered requirement wins, else one that names none yet.
    covers = set(receipt["covers"])
    open_ = ([d for d in open_ if covers & set(listed(d.meta.get("delivers")))]
             or [d for d in open_ if not listed(d.meta.get("delivers"))])
    if len(open_) != 1:
        return None
    doc = open_[0]
    doc.meta["evidence"] = list(dict.fromkeys((doc.meta.get("evidence") or []) + [receipt["id"]]))
    doc.save()
    return doc.meta["id"]


def cmd_checkpoint(args):
    from .work import checkpoint, checkpoints
    store = store_here()
    if args.log_id == "list":
        for c in checkpoints(store):
            print(f"{c.sha[:7]} {c.time:%Y-%m-%d %H:%M} {c.subject} ({', '.join(c.trailers('LAE-Log'))})")
        return
    sha = checkpoint(store, args.log_id, adopt=args.adopt, no_commit=args.no_commit)
    from . import gitops
    saved_before = sha and gitops.git(store.p.root, "log", "-1", "--format=%(trailers:key=LAE-Record,valueonly)", sha).strip()
    if saved_before:
        # A saved entry's record changed: say so, and what is still unsaved, rather than "Saved checkpoint" (S12: the
        # agent told the owner its work was saved when only the record was).
        unsaved = [f for f in gitops.unstaged_changes(store.p.root) + gitops.staged_files(store.p.root) if not f.startswith(".lae/")]
        print(f"Updated the record of {args.log_id} ({sha[:7]}); its work was saved earlier."
              + (f" Not saved by this: {', '.join(sorted(set(unsaved))[:8])} (another piece of work's, or stage them "
                 "and save a new entry)." if unsaved else ""))
    else:
        print(f"Saved checkpoint {sha[:7]}." if sha else "Stamped (not committed: checkpoints are off or --no-commit).")
    unagreed = drafts_delivered(store, args.log_id) if sha and not args.adopt else []
    if unagreed:
        print(unagreed_note(store, unagreed))
    open_items = incident_open_items(store, args.log_id)
    if open_items:
        print("Before this incident is closed: " + "; ".join(open_items) + ".")
    from .work import job_hint
    hint = job_hint(store, args.log_id, sha) if sha and not args.adopt else None
    if hint:
        print(hint)
    from . import gitops
    if sha and not args.adopt and not store.find_doc(args.log_id).meta.get("delivers"):
        commit = next(c for c in gitops.history(store.p.root) if c.sha == sha)
        code = [f for f in commit.files if not f.startswith(".lae/")]
        if code:
            # Work that delivers no requirement appears nowhere in Features and can never be shown as checked.
            print(f"Note: this work changed {len(code)} file(s) but delivers no requirement, so the owner won't see it in "
                  f"Features and it can't show as checked. If it answers a request, add its requirements and "
                  f"`lae log set {args.log_id} --delivers <IDs>`.")


def drafts_delivered(store, log_id: str) -> list[str]:
    """Requirements this work built that nobody has agreed yet (S1-S5 on the research codebase: the supervisor's wish
    was built straight away, and its requirements stayed drafts the supervisor approves)."""
    from .paths import LaeError
    out = []
    for rid in store.find_doc(log_id).meta.get("delivers") or []:
        try:
            _doc, block = store.find_block(rid)
        except LaeError:
            continue
        if (block.get("agreement") or "draft") in ("draft", "proposed"):
            out.append(rid)
    return out


def unagreed_note(store, rids: list[str]) -> str:
    who = [p.get("name") or pid for pid, p in store.people().items() if pid != "owner" and "requirements" in (p.get("approves") or [])]
    agree = " or ".join(who + ["the owner"]) if who else "the owner"
    return (f"Built but not agreed yet: {', '.join(rids)}. Show them to {agree} in plain words; on their yes, record it "
            "(`lae freeze <KEY> spec` with what they said). Until then the web app shows them as proposals.")


def incident_open_items(store, log_id: str) -> list[str]:
    """For an incident's entry, what lae-record's incident steps still ask for: a release for what went live, outside
    changes written up, and how it won't happen again. Said at the checkpoint, when the agent is about to call it done
    (S14: each run dropped a different step of the list)."""
    from . import coverage
    doc = store.find_doc(log_id)
    m = doc.meta
    if "incident" not in (m.get("type") or []):
        return []
    items = []
    started = str(m.get("started") or "")
    if m.get("on") in ("live", "unsure") and not any((d.meta.get("release") or {}) and str(d.meta.get("started") or "") >= started
                                                      for d in store.log):
        items.append("what went live (the last good version or the fix) is recorded with `lae release` after `lae verify --on live`")
    outside = coverage.report(store)["commits"]["not_written_up"]
    if outside:
        items.append(f"{len(outside)} change(s) made outside LAE written up (`lae history outside`), the cause among them if it was one")
    if not doc.section("How we'll stop it happening again").strip():
        items.append("**How we'll stop it happening again** written, with a rule proposed for the owner if one would have prevented it")
    return items


def cmd_receipt(args):
    """A receipt that is gone for good, with what happened: kept beside the receipts, so `lae check` lists it as lost
    instead of an error nothing can clear (S10, S14: receipts removed outside the agent's work)."""
    from . import ids
    from .paths import LaeError, write_json
    store = store_here()
    output = store.p.local / "evidence" / f"{args.id}.txt"
    if store.receipt(args.id):
        raise LaeError(f"{args.id} has its receipt; nothing is lost.")
    if not output.is_file():
        raise LaeError(f"No test run {args.id} on this computer.")
    path = store.lae / "evidence" / "lost.json"
    lost = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []
    lost = [x for x in lost if x["id"] != args.id] + [{"id": args.id, "why": args.why, "at": ids.now_iso()}]
    write_json(path, lost)
    committed(store, [path], f"receipt {args.id} lost")
    print(f"Recorded {args.id} as lost: {args.why}")


def cmd_allow_once(args):
    from .work import allow_once
    allow_once(store_here(), args.path, args.by)
    print(f"The next checkpoint may include {args.path}.")


def cmd_undo(args):
    from .work import undo
    summary = undo(store_here(), args.log_id, and_later=args.and_later, dry_run=args.dry_run)
    print(summary if args.dry_run else "Done. " + summary.replace("Undo this change:", "Undid this change:", 1)
          .replace("Undo these changes:", "Undid these changes:", 1))


def cmd_release(args):
    from .work import release
    doc = release(store_here(), args.version, args.place, args.verified_by, args.log)
    print(f"Recorded the release ({doc.meta['id']}) and tagged it.")


def cmd_push(args):
    from .work import push
    print(f"Pushed (remote is {push(store_here(), args.public_ok)}).")


def cmd_incident(args):
    from . import ids
    from .statements import inbox_add, register
    from .store import INCIDENT_SECTIONS, create_dated
    store = store_here()
    s = said(args)
    s.check(store)
    doc = create_dated(store, "LOG", "log", args.what[:80],
                       {"kind": "log", "type": ["incident"], "outcome": "in-progress", "origin": "work",
                        "summary": args.what, "features": [], "delivers": [], "checked": [], "evidence": [],
                        "reported_by": s.by, "on": args.on, "started": ids.now_iso()}, INCIDENT_SECTIONS, monthly=True)
    doc.set_section("What happened", args.what)
    doc.save()
    inbox_add(store, "problem", args.what, s.by, doc.meta["id"])
    register(store, s, "incident", doc.meta["id"], f"reported something broken: {args.what}")
    committed(store, [store.lae], f"incident {doc.meta['id']}")
    print(f"Started incident {doc.meta['id']}.")
    if args.on in ("live", "unsure"):
        from .status import Engine
        from .views import incident_first_step
        print(incident_first_step(Engine(store)))


def cmd_survey(args):
    from .adopt import survey, survey_text
    from .paths import project
    if args.environment:
        from .detect import environment, environment_text
        env = environment(project().root)
        out(args, env, environment_text(env))
        return
    data = survey(project())
    out(args, data, survey_text(data))


def cmd_coverage(args):
    from . import coverage
    store = store_here()
    r = coverage.report(store)
    if args.json:
        conv = {k: [{"host": x.get("host"), "session_id": x["session_id"]} for x in v] for k, v in r["conversations"].items()}
        out(args, {**r, "conversations": conv, "commits": {"total": r["commits"]["total"], "by_lae": r["commits"]["by_lae"],
                   "written_up": [c.sha for c in r["commits"]["written_up"]], "not_written_up": [c.sha for c in r["commits"]["not_written_up"]]},
                   "gaps": coverage.gaps(r)})
    else:
        print(coverage.text(r))
    if args.strict and coverage.gaps(r):
        raise SystemExit(1)


def cmd_history(args):
    from .adopt import episodes
    store = store_here()
    if args.what == "outside":
        from .coverage import report
        commits = report(store)["commits"]["not_written_up"]
        for c in commits:
            print(f"{c.sha[:7]} {c.time:%Y-%m-%d} {c.subject}")
        print(f"{len(commits)} change(s) made outside LAE." if commits else "Nothing was changed outside LAE.")
        return
    eps = episodes(store.p.root, args.since, args.episodes)
    if args.json:
        out(args, eps)
        return
    for e in eps:
        tags = f" · {e['tags'][0]}" + (f"–{e['tags'][-1]}" if len(e["tags"]) > 1 else "") if e["tags"] else ""
        print(f"{e['from']} → {e['to']} · {e['commits']} commits · {', '.join(e['areas'])} · {e['range']}{tags}")
        for s in e["subjects"][:4]:
            print(f"    {s}")


def cmd_adopt(args):
    from . import adopt
    from .paths import project
    proj = project()
    if args.action == "plan":
        if not args.option:
            from .adopt import survey, survey_text
            print(survey_text(survey(proj)))
            return
        adopt.set_plan(proj, args.option)
        print(adopt.status_text(proj))
    elif args.action == "status":
        print(adopt.status_text(proj))
    elif args.action == "next":
        print(adopt.next_step(proj))
    elif args.action == "done":
        adopt.mark_done(proj, args.option)
        print(adopt.next_step(proj))


def cmd_guide(args):
    from pathlib import Path
    from .views import guide_html, guide_markdown
    text = guide_markdown(store_here())
    if args.export:
        path = Path(args.export)
        path.write_text(guide_html(text) if path.suffix == ".html" else text, encoding="utf-8")
        print(f"Wrote {path}")
    else:
        print(text)


def cmd_stats(args):
    from .stats import stats
    data = stats(store_here(), args.since)
    out(args, data, "\n".join(f"{k}: {v}" for k, v in data.items()))


def cmd_recording(args):
    from .paths import write_json
    store = store_here()
    settings = store.settings
    settings["recording"]["mode"] = {"pause": "paused", "resume": "assisted"}.get(args.mode, args.mode)
    store.save_settings(settings)
    write_json(store.p.local / "mode.json", {"mode": settings["recording"]["mode"]})
    committed(store, [store.lae / "lae.yaml"], f"recording {settings['recording']['mode']}")
    print(f"Recording is now {settings['recording']['mode']}." + (" Earlier records stay; nothing is backfilled on resume." if args.mode in ("pause", "resume") else ""))


def cmd_session(args):
    from . import sessions
    from .paths import LaeError, append_jsonl, read_jsonl
    from .views import pending_sessions
    store = store_here()
    root = store.p.root
    if args.action == "current":
        # What `--session` takes: the conversation this command runs in, as the hooks recorded it.
        current = current_session(store)
        print(current or "LAE can't tell which conversation this is (no hooks here, and no session file of this "
                         "project's being written). Ask the owner, or use your host's session ID as <host>:<id>.")
        return
    if args.action == "list":
        local = read_jsonl(store.p.local / "sessions.jsonl")
        if args.pending:
            for s in pending_sessions(local, store):
                print(f"{s['host']}:{s['session_id']}  ended {s.get('time', '')}" + ("  (ended unexpectedly)" if s.get("unexpected") else ""))
            return
        for s in sessions.list_project(root)[:50]:
            print(f"{s['host']}:{s['session_id']}  {s['bytes'] // 1024} KB")
    elif args.action in ("show", "other"):
        cached = store.p.local / "sessions" / f"{args.id.split(':')[-1]}.txt"
        try:
            host, path = sessions.find(root, args.id, any_project=args.action == "other")
            text = sessions.condense(host, path, args.with_output)
        except LaeError:
            # The host deleted the transcript; the copy condensed at session end is what's left.
            if not cached.is_file():
                raise
            text = "(The host no longer has this session; this is the copy LAE condensed when it ended.)\n" + \
                cached.read_text(encoding="utf-8")
        from .adopt import tally
        tally(store.p, "sessions")
        print(text)
    elif args.action == "mark":
        append_jsonl(store.p.local / "sessions.jsonl", {"event": args.state, "session_id": args.id.split(":")[-1],
                                                         "records": args.records or [],
                                                         "time": __import__("lae.ids", fromlist=["now_iso"]).now_iso()})
        print(f"Marked {args.id} {args.state}.")


def cmd_digest(args):
    from .views import digest
    print(digest(store_here()))


def cmd_hook(args):
    from .hooks import run
    return run(args.kind, args.host)


def cmd_map(args):
    from . import mapping
    from .paths import LaeError
    store = store_here()
    if args.action == "status":
        rows = mapping.stale(store)
        for part, why in rows:
            print(f"{part.meta['id']}: may be out of date ({why})")
        print("All map pages are current." if not rows else "")
    elif args.action == "coverage":
        files = mapping.coverage(store)
        print("\n".join(files[:200]) if files else "Every file belongs to a part.")
    elif args.action == "imports":
        from . import imports
        if args.parts:
            report = imports.by_part(store)
            out(args, report, imports.by_part_text(report, {p.meta.get("id"): p.meta.get("title") for p in store.parts}))
        else:
            report = imports.by_folder(store)
            out(args, report, imports.by_folder_text(report))
    elif args.action == "entrypoints":
        from .detect import NOTE, entry_points, entry_points_text
        found = entry_points(store)
        titles = {p.meta.get("id"): p.meta.get("title") for p in store.parts}
        out(args, {"entrypoints": found, "note": NOTE}, entry_points_text(found, titles) + "\n\n" + NOTE)
    elif args.action == "stamp":
        chosen = [x for x in [args.target, args.new, *args.more] if x]
        if not chosen and not args.all:
            raise LaeError("Name the parts you reviewed (`lae map stamp <part-id> …`), or `--all` after reviewing every page.")
        print("Stamped: " + ", ".join(mapping.stamp(store, None if args.all else chosen)))
    elif args.action == "rename":
        if not args.target or not args.new:
            raise LaeError("Name the part and its new id: `lae map rename <old-id> <new-id> [--title \"<name>\"]`.")
        changed = mapping.rename(store, args.target, args.new, args.title)
        print(f"Renamed `{args.target}` to `{args.new}`; changed {', '.join(changed)}. Log entries keep `{args.target}`, "
              "which the part keeps as an alias. Run `lae check`.")
    elif args.action == "files" and args.undescribed:
        found = mapping.undescribed(store)
        total = sum(len(p["undescribed"]) for p in found)
        lines = [f"{total} code file(s) not described under Key files, in {len(found)} part(s)." if found else
                 "Every code file is described under Key files."]
        for p in found:
            lines.append(f"{p['part']}: {len(p['undescribed'])} of {p['code']} code files")
            lines += [f"  {f}" for f in p["undescribed"]]
        out(args, {"parts": found}, "\n".join(lines))
    elif args.action == "files":
        part = next((p for p in store.parts if p.meta.get("id") == args.target), None)
        if not part:
            raise LaeError(f"Name a part: `lae map files <part-id>` (`lae list parts`){f'; no part `{args.target}`' if args.target else ''}.")
        mine = sorted(f for f, claim in mapping.owners(store).items() if claim[0] == args.target)
        rows = mapping.file_roles(store, part, mine)
        todo = [r for r in rows if r["status"] == "undescribed"]
        lines = [f"{len(rows)} file(s) in {args.target}; {len(todo)} source file(s) not described under Key files."]
        for r in rows:
            said = r["role"] + (f" (by {r['by']})" if r.get("by") else "") if r["status"] == "described" else r["status"].upper() \
                if r["status"] == "undescribed" else f"no line needed: {r['status']}"
            lines.append(f"  {r['path']} — {said}")
        out(args, {"part": args.target, "files": rows}, "\n".join(lines))
    elif args.action == "section":
        title = args.brief if isinstance(args.brief, str) else args.target if args.brief else args.new
        if not title or (not args.brief and not args.target) or (args.text is None) == (args.file is None):
            raise LaeError('Name the page, the section and its text once: `lae map section <part-id> "<Section>" '
                           '--text "…"` (or --file <path>); `lae map section --brief "<Section>" …` for the project brief.')
        from pathlib import Path
        text = args.text if args.text is not None else Path(args.file).read_text(encoding="utf-8")
        page, heading, before = mapping.put_section(store, None if args.brief else args.target, title, text)
        lines = len([x for x in text.splitlines() if x.strip()])
        print(f"Wrote {page}: " + (f"added {heading} ({lines} lines)." if before is None else
                                   f"replaced {heading}: {lines} lines, was {before}."))
    elif args.action == "remove":
        if not args.target:
            raise LaeError("Name the part: `lae map remove <id>`.")
        print(f"Removed {mapping.remove(store, args.target)}. Its files belong to no part now unless another part's "
              "`paths:` name them (`lae map coverage`).")


def cmd_check(args):
    from .check import fix, run
    store = store_here()
    if args.fix:
        for line in fix(store):
            print(f"Fixed: {line}")
    errors, warnings = run(store, full=args.all or args.json)
    if args.json:
        from .check import owner_text_findings
        hits, unsaid, tagged = owner_text_findings(store)
        out(args, {"errors": errors, "warnings": warnings, "ownerText": hits, "whoMissing": unsaid, "jobsTagged": tagged})
        return 1 if errors else 0
    for e in errors:
        print(f"ERROR {e}")
    for w in warnings:
        print(f"warn  {w}")
    print(f"{len(errors)} error(s), {len(warnings)} warning(s).")
    return 1 if errors else 0


def cmd_index(args):
    from .paths import write_json
    from .status import Engine
    store = store_here()
    engine = Engine(store)
    write_json(store.p.local / "index.json", {r.id: engine.status(f, r).key for f, r in store.all_reqs()})
    print("Index rebuilt.")


def cmd_migrate(args):
    store = store_here()
    print(f"Records are at format {store.settings['schema']}; up to date.")


def cmd_inbox(args):
    from .statements import inbox_done
    store = store_here()
    if args.action == "done":
        inbox_done(store, args.id)
        committed(store, [store.lae], f"handled {args.id}")
        print(f"Marked {args.id} handled.")
        return
    items = [d for d in store.inbox if d.meta.get("status") == "open"]
    if args.json:
        print(json.dumps({"items": [{k: d.meta.get(k) for k in ("id", "request", "ref", "title", "by", "at", "image")}
                                    | {"text": "\n".join(d.lines).strip()} for d in items]}, ensure_ascii=False))
        return
    for d in items:
        print(f"{d.meta['id']}  {d.meta.get('request'):<14} {d.meta.get('title')}  ({d.meta.get('ref') or ''})"
              + (f"\n    with a screenshot: {d.meta['image']} (look at it)" if d.meta.get("image") else ""))
    if any(d.meta.get("request") == "incident" for d in items):
        from .status import Engine
        from .views import incident_first_step
        print(incident_first_step(Engine(store)))
    if not items:
        print("Nothing waiting.")


def cmd_merge_driver(args):
    from .merge import driver
    return driver(args.base, args.ours, args.theirs)


def cmd_setup(args):
    from .paths import LaeError
    from .setup import HOSTS, receipts_dir, remove, setup
    if args.host:
        hosts = HOSTS if args.host == "all" else (args.host,)
    else:
        # Without --host, refresh (or remove) the hosts LAE was set up in before.
        hosts = tuple(h for h in HOSTS if (receipts_dir() / "receipts" / f"{h}.json").is_file())
        if not hosts and not args.remove:
            # First setup on this computer: connect every coding app that's installed here.
            from .setup import host_installed
            hosts = tuple(h for h in HOSTS if host_installed(h))
            if not hosts:
                raise LaeError("No coding app found on this computer (Claude Code, Codex, Cursor or Antigravity). "
                               "Install one, then run `lae setup` again.")
            print("Connecting the coding apps found here: " + ", ".join(hosts) + " (`--host` picks one).")
    from .setup import NAMES, host_installed
    if args.host == "all" and not args.remove:
        for host in [h for h in hosts if not host_installed(h)]:
            print(f"{host}: skipped ({NAMES[host]} isn't installed here)")
        hosts = tuple(h for h in hosts if host_installed(h))
    # Every app is checked (a dry run) before any is changed, so a refusal leaves them all as they were.
    plans = {} if args.remove else {host: setup(host, args.allow_rule, dry_run=True) for host in hosts}
    for host in hosts:
        if args.remove:
            lines = remove(host)
        else:
            lines = plans[host] if args.dry_run else setup(host, args.allow_rule)
        print(f"{host}:" + "".join(f"\n- {line}" for line in lines))
    if not args.remove and not args.dry_run:
        print("Start a new session so the agent sees LAE's skills and hooks.")


def cmd_quality(args):
    from . import quality
    store = store_here()
    rules = [b.title for b in store.prefs() if b.get("status") == "adopted"]
    report = quality.run(store.p.root, store.p.local, rejected=quality.rejected_by(rules))
    if args.json:
        out(args, {**report, "checks": [{k: v for k, v in c.items() if k != "output"} for c in report["checks"]]})
    else:
        print(quality.text(report))
    # Strict means something checked the code and all of it passed: no checks at all is not a pass.
    if args.strict and (not report["checks"] or any(c["state"] != "ok" for c in report["checks"])):
        raise SystemExit(1)


def cmd_update(args):
    from .lifecycle import update
    print("\n".join(f"- {line}" for line in update(args.local)))


def cmd_uninstall(args):
    from .lifecycle import uninstall
    from .paths import LaeError
    done, failed = uninstall(args.host, args.program)
    # Flushed so that, read through a pipe, what was removed comes before why the rest wasn't.
    print("\n".join(f"- {line}" for line in done), flush=True)
    if failed:
        raise LaeError("\n".join(failed))


def cmd_skills(args):
    from .lifecycle import skill_diff, skill_text, skills_status
    from .paths import LaeError
    if args.action == "list":
        rows = skills_status(args.host)
        if args.json:
            out(args, rows)
            return
        for r in rows:
            print(f"{r['host']:<12} {r['skill']:<12} {r['state']}" + (f" ({', '.join(r['changed'][:4])})" if r["changed"] else ""))
        return
    if not args.name:
        raise LaeError(f"Name the skill: `lae skills {args.action} lae-init`.")
    if args.action == "show":
        print(skill_text(args.name, args.host))
    else:
        if not args.host:
            raise LaeError("Say which coding app's copy to compare: `--host claude-code`.")
        print(skill_diff(args.name, args.host))


def cmd_version(args):
    from .lifecycle import version_text
    print(version_text())


def cmd_help(args):
    if args.topic == "all":
        build_parser().print_help()
    else:
        print_short_help()


def print_short_help() -> None:
    from . import __version__
    from .lifecycle import HELP
    shown = {"setup", "doctor", "open", "status", "guide", "coverage", "report", "update", "uninstall", "skills", "version", "help"}
    total = len(build_parser()._subparsers._group_actions[0].choices)
    print(HELP.format(version=__version__, n=total - len(shown)))


def cmd_doctor(args):
    from .paths import LaeError, project
    from .setup import capability, doctor
    try:
        root = project().root
    except LaeError:
        root = None
    if args.host:
        from .paths import Project
        rows, fixes = capability(root, args.host)
        for state, name in rows:
            print(f"{state}  {name}")
        for fix in fixes:
            print(f"Fix: {fix}")
        if not root:
            print("Run this inside a project with LAE to see whether this coding app's sessions reach LAE there.")
        elif not Project(root).exists():
            print("The session checks start once LAE is set up in this project (`lae init`, or say \"Set up LAE for this project\").")
        elif any(state == "not yet" for state, _n in rows):
            print("To complete the check: start a session in the host here, send one message, end the session, run this again."
                  + (" Codex runs the hooks only after you approve them with /hooks." if args.host == "codex" else ""))
        if args.host == "codex" and root and not codex_can_write_git(root):
            from .paths import git_local
            print("\nCodex's workspace-write sandbox keeps the git folder read-only, so saving checkpoints asks for approval "
                  "each time. To let LAE save them in this project without asking, add its git folder to "
                  f"~/.codex/config.toml:\n  [sandbox_workspace_write]\n  writable_roots = [\"{git_local(root).parent}\"]")
        return 1 if any(state == "FAIL" for state, _n in rows) else 0
    ok, problems, warnings = doctor(root)
    for line in ok:
        print(f"ok    {line}")
    for line in warnings:
        print(f"warn  {line}")
    for line in problems:
        print(f"FIX   {line}")
    if args.repo and root:
        from . import gitops
        from .paths import Project
        if not Project(root).exists():
            print("note  LAE isn't set up in this project yet: `lae init` sets it up.")
            return 1 if problems else 0
        print("ok    LAE records found")
        ignored = gitops.git(root, "ls-files", "--others", "--ignored", "--exclude-standard", "--", ".lae", check=False).split()
        if ignored:
            print(f"FIX   Git ignores {len(ignored)} record(s), so they'd never be saved; run `lae init` to repair.")
            return 1
    return 1 if problems else 0


def cmd_open(args):
    from .web.server import make_launcher, open_app
    if args.launcher:
        path = make_launcher(store_here())
        print(f"Created {path.name} in the project folder: double-click it to open LAE. It stays out of git.")
        return
    url = open_app(store_here(), args.route or "", args.no_browser, args.new_token, args.stop)
    if url:
        print(url)


def cmd_playbook(args):
    from . import playbook
    store = store_here()
    if args.action == "status":
        print("\n".join(playbook.status(store)))
    elif args.action == "draft":
        doc = playbook.draft(store)
        print(f"Drafted {doc.meta['id']} at {store.p.rel(doc.path)}. Edit its summary and wording, then show the owner.")
    elif args.action == "apply":
        print(f"Applied {playbook.apply(store, args.id)} to AGENTS.md and committed it.")
    elif args.action == "reject":
        playbook.set_status(store, args.id, "declined", args.why or "")
        committed(store, [store.lae], f"playbook {args.id} declined")
        print(f"Declined {args.id}.")
    elif args.action == "approve":
        # The owner's yes, from chat or a message: who, how and their words, kept as a statement they check (Gate B:
        # the rules every agent reads could be approved in the owner's name with no trace).
        from .statements import register
        who = said(args)
        who.check(store)  # a chat yes needs its session and words, as `confirm` and `freeze` ask (Gate B m6)
        before = next((d.meta.get("status") or "open" for d in playbook.proposals(store) if d.meta["id"] == args.id), "open")
        doc = playbook.set_status(store, args.id, "approved")
        what = str(doc.meta.get("summary") or "").strip().rstrip(".")
        register(store, who, "playbook-approve", args.id, "approved the change to how agents work on this project"
                 + (f": “{what}”" if what else ""), was=before)
        committed(store, [store.lae], f"playbook {args.id} approved")
        print(f"Approved {args.id}; the agent applies it with `lae playbook apply {args.id}`.")
    elif args.action == "check":
        from .verify import run_check
        import shlex
        for cmd in playbook.check_commands(store):
            r = run_check(store, [], shlex.split(cmd))
            print(f"{cmd}: {r['summary']}")


def cmd_decision(args):
    """`lae decision accept <DEC-ID> --by <person> --via <channel>`: the owner's yes to a proposed decision."""
    from .statements import accept_decision
    store = store_here()
    doc = accept_decision(store, args.id, said(args))
    committed(store, [store.lae], f"decision accept {args.id}")
    out(args, {"id": args.id, "status": "accepted", "decided_by": doc.meta["decided_by"]},
        f"Accepted: “{doc.meta.get('title')}”, by {doc.meta['decided_by']}.")


def cmd_study(args):
    from . import studies
    from .paths import LaeError
    store = store_here()
    action, data = args.action, {"id": args.id}
    if action == "ready":
        warnings = studies.ready(store, args.id)
        title = studies.find(store, args.id).meta.get("title")
        data["warnings"] = warnings
        text = f"Ready for the owner: {title}" + "".join(f"\nwarn  {w}" for w in warnings)
    elif action == "adopt":
        try:
            result = studies.adopt(store, args.id, said(args), option=args.option)
        except LaeError as e:  # the owner's reasons leave out what the agent must fix
            raise LaeError(str(e) + studies.agent_details(store, args.id)) from None
        decision = result.decision.meta
        data.update({"decision": decision["id"], "option": result.option, "earlier": result.earlier, "warnings": result.warnings})
        text = (f"{'Already adopted' if result.earlier else 'Adopted'}: the decision {decision['id']} “{decision['title']}”."
                + "".join(f"\nwarn  {w}" for w in result.warnings))
    elif action == "set-aside":
        flagged = studies.set_aside(store, args.id, args.why, args.decision, said(args) if args.by else None)
        data["flagged_plans"] = flagged
        text = "Set aside." + (f" Its decision was withdrawn; plans flagged for the owner: {', '.join(flagged)}." if flagged
                               else " Its decision was withdrawn." if args.decision == "withdraw" else "")
    elif action == "read":
        studies.read(store, args.id, said(args))
        text = "Marked as read."
    elif action == "ask":
        from .statements import Said, inbox_add
        studies.ask(store, args.id, args.step, args.text, Said(args.by))  # a question, not a statement to check
        inbox_add(store, "study-question", args.text, args.by, args.id)
        text = "Question added."
    else:  # answer
        studies.answer(store, args.id, args.n, " ".join(args.text))
        text = f"Answered question {args.n}."
    committed(store, [store.lae], f"study {action} {args.id}")
    out(args, data, text)


def cmd_workflows(args):
    """`lae workflows …` (workflows.md §10)."""
    from . import workflows as wfs
    store = store_here()
    action = args.action or "list"
    if action == "list":
        data = wfs.overview(store)
        out(args, data, wfs.overview_text(data))
    elif action == "candidates":
        from . import candidates
        if args.forget:
            print("Deleted the history report." if candidates.forget(store) else "There was no history report to delete.")
            return 0
        data = candidates.report(store)
        out(args, data, candidates.text(data))
    elif action == "check":
        errors, warnings = wfs.check(store, args.id)
        out(args, {"errors": errors, "warnings": warnings},
            "\n".join([f"ERROR {e}" for e in errors] + [f"warn  {w}" for w in warnings]
                      + [f"{len(errors)} error(s), {len(warnings)} warning(s)."]))
        return 1 if errors else 0
    elif action == "status":
        data = wfs.status_report(store)
        out(args, data, wfs.status_text(data))
    elif action == "new":
        wf = wfs.create(store, args.title, args.when or "", args.skill or "", args.on_request, args.from_ or "",
                        args.from_flow or "", args.asked)
        committed(store, [store.lae], f"workflow {wf.id} started")
        out(args, {"id": wf.id, "workflow": str(wf.folder / "workflow.md"), "skill": str(wf.skill_file)},
            f"Created the workflow `{wf.id}`: write {store.p.rel(wf.folder / 'workflow.md')} and "
            f"{store.p.rel(wf.skill_file)}, then `lae workflows check {wf.id}`.")
    elif action == "propose":
        result = wfs.propose(store, args.id, args.asked)
        committed(store, [store.lae], f"workflow {args.id} proposed")
        lines = [f"Version {result['version']} of `{args.id}` is waiting for the owner on the Workflows page."]
        lines += [f"warn  {w}" for w in result["warnings"]]
        out(args, result, "\n".join(lines))
    elif action == "approve":
        result = wfs.approve(store, args.id, said(args))
        out(args, result, f"Approved version {result['version']} of `{args.id}`. Installed copies did not change.")
    elif action == "install":
        result = wfs.install(store, args.id, args.version, said(args))
        out(args, result, f"Installed version {result['version']} of `{args.id}` ({result['commit'][:7]}). Nothing ran.")
    elif action == "export":
        _, text, _ = wfs.approved_content(wfs.find(store, args.id), args.version)
        if args.json:
            out(args, {"version": args.version, "skill": text}, text)
        else:
            sys.stdout.write(text)
    elif action == "decline":
        wf = wfs.decline(store, args.id, said(args))
        committed(store, [store.lae], f"workflow {args.id} declined")
        print(f"Declined `{args.id}`; it won't be suggested again without clearly new evidence.")
        for rel in wfs.changed_copies(store, wf):
            print(f"Note: {rel} differs from the version in use (edited outside LAE); it was left as it is. "
                  f"Tell the owner, then undo the edit or take it in (`lae workflows take-edit {args.id}`).")
    elif action == "not-now":
        wfs.not_now(store, args.id, said(args) if args.by else None)
        committed(store, [store.lae], f"workflow {args.id} set aside")
        print(f"Set `{args.id}` aside; propose it again when the owner wants to decide.")
    elif action == "retire":
        result = wfs.retire(store, args.id, args.why or "", said(args))
        out(args, result, f"Retired `{args.id}` ({result['commit'][:7]}); its record and versions stay.")
    elif action == "take-edit":
        wf = wfs.take_edit(store, args.id)
        committed(store, [store.lae], f"workflow {args.id} edit taken in")
        print(f"The edit in {wf.meta['edit_taken']['from']} is now the draft of the next version. Make workflow.md agree, "
              f"then `lae workflows propose {wf.id}`.")
    elif action == "adopt":
        wf = wfs.adopt(store, args.folder)
        committed(store, [store.lae], f"workflow {wf.id} adopted")
        print(f"`{args.folder}` is now the draft workflow `{wf.id}`. Write its steps in "
              f"{store.p.rel(wf.folder / 'workflow.md')}, then `lae workflows check {wf.id}`.")
    return 0


PRIVATE = ("raw", "sessions", "evidence")  # what exists only on this computer: client originals, sessions, test output


def cmd_private_export(args):
    import shutil
    from pathlib import Path
    from .paths import LaeError
    store = store_here()
    folder = Path(args.folder).expanduser()
    if args.action == "import":
        # A new computer (a lost laptop, a second one) takes the copy back; what it already has stays as it is.
        if not any((folder / sub).is_dir() for sub in PRIVATE):
            raise LaeError(f"{folder} holds no copy from `lae private export` (no {', '.join(PRIVATE)} folder).")
        restored = 0
        for sub in PRIVATE:
            for src in (folder / sub).rglob("*") if (folder / sub).is_dir() else []:
                dest = store.p.local / sub / src.relative_to(folder / sub)
                if src.is_file() and not dest.exists():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dest)
                    restored += 1
        print(f"Restored {restored} private file(s) from {folder}; files this computer already had were kept.")
        return
    folder.mkdir(parents=True, exist_ok=True)
    copied = 0
    for sub in PRIVATE:
        src = store.p.local / sub
        if src.is_dir():
            shutil.copytree(src, folder / sub, dirs_exist_ok=True)
            copied += sum(1 for _ in src.rglob("*") if _.is_file())
    print(f"Copied {copied} private file(s) to {folder}. On another computer, after cloning the project: "
          f"`lae private import {folder}`.")


# ----- parser -----

def add_said(p, by_required=True):
    p.add_argument("--by", required=by_required, help="who said or decided it (a person's slug from project.md)")
    p.add_argument("--via", choices=["chat", "email", "call", "message", "in-person"])
    p.add_argument("--session", help="the session in which you heard it (required unless --via app)")
    p.add_argument("--quote", help="their exact words (required unless --via app)")


# `lae new <kind> --help`. One parser takes every kind of record, so its own help lists every kind's flags at once;
# each kind's help names only what that kind takes: (what it creates, its title, {flag: what it means}).
NEW_KINDS = {
    "feature": ("Create a feature with its requirements file.", "<name>", {
        "--key": "2–4 capital letters that start its requirement IDs (ORD-1)", "--summary": "one plain sentence",
        "--stage": "idea, defining (the default), agreed, planned or building"}),
    "source": ("Save a client note: the exact words of a request, from a call, email, document, meeting or this chat.",
               "<what it is>", {"--type": "chat, email, call, document, meeting or other", "--summary": "one line"}),
    "plan": ("Start a plan: a feature's (--feature), or a system plan with its own key.", "[<title>]", {
        "--feature": "the key of the feature it plans", "--key": "a system plan's own key (2–4 capital letters)",
        "--scope": "a system plan's scope: project (the default) or part", "--summary": "one plain sentence"}),
    "decision": ("Record an important choice and why it was made.", "<the choice>", {
        "--why": "the reason, as stated at the time", "--reason": "unknown, when nobody knows the reason",
        "--source": "where the reason comes from: doc <file>, code <file>, git <commit> or chat <session>",
        "--by": "who made it (default: agent)", "--found": "a choice already made in the code or docs, not one you made",
        "--status": "proposed (waiting for the owner) or accepted (the default)",
        "--feature": "the key of the feature it belongs to", "--summary": "one plain sentence",
        "--session": "the conversation it was made in (host:id)"}),
    "log": ("Start a log entry for a piece of work.", "<what the work is>", {
        "--type": "comma-separated: feature (the default), bug-fix, refactor, research, … or x-<your own>",
        "--feature": "the key of the feature it works on", "--summary": "one plain sentence",
        "--session": "this conversation (host:id), when LAE can't tell",
        "--date": "when the work was done, for an entry written from history (2024-03-05 or a full time)"}),
    "part": ("Create the map page of a part of the project. Its name has 1–4 words; a part with more than about 25 "
             "source files, or a second job, gets parts of its own.", "<name>", {
        "--parent": "the part it sits inside (create parts top-down)",
        "--role": "internal (the default), service, planned or support",
        "--layer": "a part at the top: entry, logic, data, service, setup or support (map.md, Shape)",
        "--id": "its id, instead of one made from the name", "--summary": "one plain sentence of at most 100 characters"}),
    "flow": ("Create the map page of a flow: how an action moves through the system, step by step.", "<action>", {
        "--procedure": "a job people do instead, whose steps name people and tools rather than parts",
        "--id": "its id, instead of one made from the name", "--summary": "one plain sentence"}),
    "study": ("Start a study: research a solution and present it so the owner can decide.", "<question>", {
        "--size": "light, standard or deep (required)", "--shape": "choice (the default), explain, method or rewrite",
        "--feature": "the key of the feature it serves"}),
    "learned": ("Record something learned while adopting the project, for the owner to confirm.", "<fact>", {
        "--type": "requirement, decision, rule, map or history", "--origin": "code, history, session or docs",
        "--summary": "where it came from", "--plain": "required: what it means for the owner, in one plain line"}),
    "health": ("Record a risk found in the project.", "<the risk, in plain words>", {
        "--level": "warn (the default) or risk", "--plan": "the proposed fix, in plain words",
        "--detail": "the technical detail: modules, functions, tools"}),
}


def new_kind_help(kind: str) -> str:
    what, title, flags = NEW_KINDS[kind]
    ap = argparse.ArgumentParser(prog=f"lae new {kind}", description=what, add_help=False)
    ap.add_argument("title", metavar=title)
    for flag, means in flags.items():
        ap.add_argument(flag, help=means, **({"action": "store_true"} if flag in ("--procedure", "--found") else {}))
    ap.add_argument("--json", action="store_true", help="structured output")
    return ap.format_help()


def build_parser() -> argparse.ArgumentParser:
    # No abbreviated flags: permission rules match the exact words, so `--ou` must not mean `--out`.
    ap = argparse.ArgumentParser(prog="lae", description="Like an Engineer: engineering records your AI agent keeps for you.",
                                 allow_abbrev=False)
    ap.add_argument("--version", action="version", version=f"lae {__import__('lae').__version__}")
    ap.add_argument("-C", metavar="<folder>", help="run as if lae was started in <folder>, like git -C (before the command)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def p(name, handler, **kw):
        # An agent reads `lae <command> --help` before running something new: it must say what the command does.
        kw.setdefault("description", kw.get("help"))
        sp = sub.add_parser(name, allow_abbrev=False, **kw)
        sp.add_argument("--json", action="store_true", help="structured output")
        sp.set_defaults(handler=handler)
        return sp

    s = p("init", cmd_init, help="set up or reconnect LAE in this project")
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--remove-block", action="store_true")
    s.add_argument("--name")
    s.add_argument("--summary")
    s.add_argument("--owner", help="the owner's name")

    s = p("new", cmd_new, help="create a record")
    s.add_argument("kind", choices=["feature", "source", "plan", "decision", "log", "part", "flow", "study", "learned", "health"])
    s.add_argument("title", nargs="?", default="")
    for flag in ("--key", "--summary", "--type", "--feature", "--scope", "--parent", "--role", "--layer", "--id", "--by", "--reason",
                 "--why", "--session", "--stage", "--origin", "--level", "--plan", "--detail", "--plain", "--source", "--date"):
        s.add_argument(flag)
    s.add_argument("--size", choices=["light", "standard", "deep"], help="a study: how much research it needs (required)")
    s.add_argument("--shape", choices=["choice", "explain", "method", "rewrite"], help="a study: the kind of question (default: choice)")
    s.add_argument("--status", choices=["proposed", "accepted"], help="a decision: proposed (waiting for the owner) or accepted (the default)")
    s.add_argument("--procedure", action="store_true")
    s.add_argument("--found", action="store_true", help="a decision: a choice already made in the code or docs, not one you made")

    s = p("log", cmd_log, help="fill in a log entry's fields")
    s.add_argument("action", choices=["set"])
    s.add_argument("id", metavar="LOG-ID")
    for flag, what in (("--outcome", "done, partial, abandoned, inconclusive or no-code-change"),
                       ("--delivers", "requirement IDs this work built, comma-separated"),
                       ("--checked", "requirement IDs whose check steps you checked (tests listed in --evidence count by themselves)"),
                       ("--evidence", "receipt IDs from lae verify"), ("--steps", "plan step IDs"), ("--decisions", "decision IDs"),
                       ("--parts", "part IDs"), ("--summary", "one plain sentence"), ("--title", "what the work did, for the owner"),
                       ("--workflow", "the workflow this work used, as <id>@v<n>")):
        s.add_argument(flag, help=what)

    s = p("next", cmd_next, help="the next free ID for a key")
    s.add_argument("key")
    g = s.add_mutually_exclusive_group()
    g.add_argument("--question", action="store_true")
    g.add_argument("--step", action="store_true")
    g.add_argument("--goal", action="store_true")

    s = p("answer", cmd_statement, help="record an answer to a question")
    s.add_argument("id")
    s.add_argument("text", nargs="?")
    add_said(s, by_required=False)
    s.add_argument("--for", dest="for_")
    s.add_argument("--assumed", action="store_true")
    s.add_argument("--keep-open", action="store_true")
    s = p("confirm", cmd_statement, help="record that something works, or a problem")
    s.add_argument("id")
    s.add_argument("verdict", nargs="?")
    s.add_argument("note", nargs="?")
    add_said(s, by_required=False)
    s.add_argument("--on")
    s.add_argument("--image")
    s.add_argument("--local", action="store_true")
    s.add_argument("--retract", metavar="TIME", help="take back the confirmation made at TIME (needs --why and the source)")
    s.add_argument("--why", help="why it's taken back")
    s = p("ack", cmd_statement, help="the owner confirms a statement the agent recorded")
    s.add_argument("ref", metavar="ST-ID", help="the statement, from `lae list statements`")
    add_said(s)
    s = p("stage", cmd_statement, help="move a feature to another stage")
    s.add_argument("key")
    s.add_argument("stage")
    add_said(s)
    s = p("drop", cmd_statement, help="drop a requirement or a feature")
    s.add_argument("id")
    s.add_argument("why")
    add_said(s)
    s = p("plan-changes", cmd_statement, help="ask for changes to a plan")
    s.add_argument("key")
    s.add_argument("text")
    add_said(s)
    s = p("reason", cmd_statement, help="give a decision's reason")
    s.add_argument("id")
    s.add_argument("text", nargs="?")
    s.add_argument("--keep-draft", action="store_true")
    add_said(s)
    for name in ("pref", "rule"):
        s = p(name, cmd_statement, help=f"{'preferences' if name == 'pref' else 'house rules'}")
        s.add_argument("action", choices=["add", "propose", "adopt", "retire"] if name == "pref" else ["propose", "adopt", "retire", "must"])
        s.add_argument("target", help="the preference or rule in words (add, propose) or its ID")
        s.add_argument("--source", help="propose: where you saw it, e.g. \"code server/db.py\"")
        s.add_argument("--seen-in", help="propose: files where it's followed")
        s.add_argument("--plain", help="propose: " + ("required for a house rule: " if name == "rule" else "") +
                       "what it means for the owner, in one plain line")
        add_said(s, by_required=False)
    s = p("learned", cmd_statement, help="review something LAE learned")
    s.add_argument("state", choices=["right", "corrected", "adopted", "rejected", "open"])
    s.add_argument("id")
    s.add_argument("note", nargs="?")
    add_said(s)
    s = p("health", cmd_statement, help="set a health finding's state, or edit what it says")
    s.add_argument("set", choices=["set", "edit"], metavar="set|edit")
    s.add_argument("id")
    s.add_argument("state", nargs="?", help="set: open, planned, fixed or accepted-risk")
    s.add_argument("--risk", help="edit: the risk, in plain words for the owner")
    s.add_argument("--plan", help="edit: the proposed fix, in plain words for the owner")
    s.add_argument("--detail", help="edit: the technical detail (modules, functions, tools)")
    s.add_argument("--log", help="set … fixed: the log entry of the work that fixed it")
    s.add_argument("--evidence", help="set … fixed: a test run (EV-…) that shows it fixed")

    for name in ("freeze", "unfreeze"):
        s = p(name, cmd_versions, help="agree a version" if name == "freeze" else "withdraw an agreement")
        s.add_argument("key")
        s.add_argument("kind", choices=["spec", "plan", "flow"])
        if name == "unfreeze":
            s.add_argument("version")
        else:
            s.add_argument("--only", help="spec: agree only these requirements (comma-separated IDs)")
        add_said(s)
    s = p("diff", cmd_versions, help="what changed between versions")
    s.add_argument("key")
    s.add_argument("kind", choices=["spec", "plan", "flow"])
    s.add_argument("a", nargs="?", type=int)
    s.add_argument("b", nargs="?", type=int)

    s = p("status", cmd_status, help="where things stand")
    s.add_argument("--feature")
    s = p("list", cmd_list, help="list records")
    s.add_argument("kind")
    for flag in ("--feature", "--status", "--agreement", "--reason", "--since"):
        s.add_argument(flag)
    s.add_argument("--for", dest="for_")
    s.add_argument("--sample", type=int)
    s.add_argument("--seed", type=int, default=0)
    s = p("show", cmd_show, help="one record")
    s.add_argument("ref")
    s.add_argument("--agreed", action="store_true")
    s.add_argument("--version", type=int)
    s = p("search", cmd_search, help="search everything")
    s.add_argument("words")
    s = p("context", cmd_context, help="what to know before touching something")
    s.add_argument("topic")
    s.add_argument("--max-chars", type=int, default=8000)
    for name in ("trace", "impact"):
        s = p(name, cmd_trace)
        s.add_argument("id")
    s = p("questions", cmd_questions, help="open questions")
    s.add_argument("--for", dest="for_")
    s.add_argument("--as-message", action="store_true")
    s = p("ask", cmd_ask, help="mark questions as asked now (stamps `asked:`)")
    s.add_argument("ids", nargs="+", metavar="Q-ID")
    s.add_argument("--via", default="chat", choices=["chat", "email", "call", "message", "in-person"])
    s = p("report", cmd_report, help="a progress report")
    s.add_argument("--for-client", action="store_true")
    s.add_argument("--since")
    s.add_argument("--since-last", action="store_true")
    s.add_argument("--out")
    s.add_argument("--sent", action="store_true")
    s.add_argument("--to")
    s.add_argument("--via")
    s = p("export", cmd_export, help="a page of a feature for a client")
    s.add_argument("key")
    s.add_argument("--for-client", action="store_true")
    s.add_argument("--version", type=int)
    s.add_argument("--out")
    s = p("stats", cmd_stats, help="counts behind the success measures")
    s.add_argument("--since")

    s = p("verify", cmd_verify, help="run a check and keep a receipt")
    s.add_argument("--covers", action="append")
    s.add_argument("--steps")
    s.add_argument("--on")
    s.add_argument("--recheck", action="store_true")
    s.add_argument("--affected", action="store_true")
    s.add_argument("--allow-any", action="store_true")
    s.add_argument("command", nargs=argparse.REMAINDER)
    s = p("checkpoint", cmd_checkpoint, help="save the staged code, the log entry and every changed record in .lae/ as one git commit")
    s.add_argument("log_id")
    s.add_argument("--adopt", action="store_true")
    s.add_argument("--no-commit", action="store_true")
    s = p("receipt", cmd_receipt, help="record that a test run's receipt is gone for good, and what happened")
    s.add_argument("action", choices=["lost"])
    s.add_argument("id")
    s.add_argument("--why", required=True)
    s = p("allow-once", cmd_allow_once, help="let the next checkpoint include one refused file")
    s.add_argument("path")
    s.add_argument("--by", required=True)
    s = p("undo", cmd_undo, help="undo a checkpoint's code, keeping the records")
    s.add_argument("log_id")
    s.add_argument("--and-later", action="store_true")
    s.add_argument("--dry-run", action="store_true")
    s = p("release", cmd_release, help="record that a version went live")
    s.add_argument("version")
    s.add_argument("--place", default="live")
    s.add_argument("--verified-by")
    s.add_argument("--log")
    s = p("push", cmd_push, help="copy checkpoints to the backup remote")
    s.add_argument("--public-ok", action="store_true")
    s = p("incident", cmd_incident, help="something broke where people use it")
    s.add_argument("new", choices=["new"])
    s.add_argument("what")
    s.add_argument("--on", default="live")
    add_said(s)

    s = p("survey", cmd_survey, help="inventory an existing project")
    s.add_argument("--environment", action="store_true",
                   help="only what the project needs to run: dependency and runtime files, settings by name, services")
    s = p("coverage", cmd_coverage, help="what LAE has accounted for: conversations, changes, files, work")
    s.add_argument("--strict", action="store_true", help="exit 1 when anything is unaccounted for")
    s = p("history", cmd_history, help="git history in episodes, or work outside LAE")
    s.add_argument("what", choices=["git", "outside"])
    s.add_argument("--since")
    s.add_argument("--episodes", type=int, help="how many episodes (default: one per 15 commits, at most 40)")
    s = p("adopt", cmd_adopt, help="adoption progress")
    s.add_argument("action", choices=["plan", "status", "next", "done"])
    s.add_argument("option", nargs="?")
    s = p("guide", cmd_guide, help="the Project guide")
    s.add_argument("--export")
    s = p("recording", cmd_recording, help="change the recording mode")
    s.add_argument("mode", choices=["assisted", "on-request", "pause", "resume"])
    s = p("session", cmd_session, help="earlier sessions (read-only)")
    s.add_argument("action", choices=["list", "show", "mark", "other", "current"])
    s.add_argument("id", nargs="?")
    s.add_argument("state", nargs="?", choices=["recorded", "skipped"])
    s.add_argument("--pending", action="store_true")
    s.add_argument("--with-output", action="store_true")
    s.add_argument("--condensed", action="store_true")
    s.add_argument("--records", nargs="*")
    p("digest", cmd_digest, help="what the session-start hook shows")
    s = p("hook", cmd_hook, help="internal: called by host hooks")
    s.add_argument("kind", choices=["session-start", "prompt", "stop", "pre-tool", "session-end"])
    s.add_argument("--host", required=True)
    s = p("map", cmd_map, help="map freshness and coverage, the entry points pages name, the code's imports; rename or "
                               "remove a part", formatter_class=argparse.RawDescriptionHelpFormatter, epilog="""\
actions:
  status                  which part pages are out of date with their code
  coverage                files that belong to no part
  stamp <id>… | --all     mark part pages as reviewed against their code
  rename <id> <new-id>    give a part a new id (--title: a new name); links follow
  remove <id>             delete a part page once no record names it
  entrypoints             every command, page, route, job and script, with its file and the page that names it
  imports                 the project's folders as layers by their imports, with the outside services each talks to;
                          --parts: imports between the map's parts, and those the map has no connection for
  section <id> <title>    set a section of a part page (--text or --file); --brief: a section of the brief
  files                   each part's files; --undescribed: code files Key files don't describe""")
    s.add_argument("action", choices=["status", "coverage", "stamp", "rename", "remove", "entrypoints", "imports",
                                      "section", "files"])
    s.add_argument("target", nargs="?", help="a part's id (stamp also takes --all; section with --brief: the section)")
    s.add_argument("new", nargs="?", help="rename: the part's new id; section: the section's title")
    s.add_argument("more", nargs="*", help="stamp: more part ids")
    s.add_argument("--undescribed", action="store_true", help="files: every part with code files Key files don't describe")
    s.add_argument("--parts", action="store_true", help="imports: between the map's parts, not the project's folders")
    s.add_argument("--title", help="rename: the part's new name")
    s.add_argument("--all", action="store_true")
    # `--brief "<Section>"` takes the title itself: Python 3.11 won't read a title given after the flag as a positional.
    s.add_argument("--brief", nargs="?", const=True, default=False, metavar="SECTION",
                   help="section: a section of the project brief, not of a part (its title, or give the title first)")
    s.add_argument("--text", help="section: its new text")
    s.add_argument("--file", help="section: a file holding its new text")
    s = p("check", cmd_check, help="validate the records")
    s.add_argument("--fix", action="store_true")
    s.add_argument("--all", action="store_true", help="every finding in full, not the first few of a kind")
    p("index", cmd_index, help="rebuild the local index")
    s = p("migrate", cmd_migrate, help="move records to a newer format")
    s.add_argument("--dry-run", action="store_true")
    s = p("inbox", cmd_inbox, help="requests from the owner waiting for the agent")
    s.add_argument("action", choices=["list", "done"])
    s.add_argument("id", nargs="?")
    s = p("merge-driver", cmd_merge_driver, help="internal: git's record merger")
    s.add_argument("base")
    s.add_argument("ours")
    s.add_argument("theirs")
    s = p("setup", cmd_setup, help="install LAE into a host")
    s.add_argument("--host", choices=["claude-code", "codex", "cursor", "antigravity", "all"])
    s.add_argument("--allow-rule", action="store_true")
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--remove", action="store_true")
    s = p("quality", cmd_quality, help="run the project's own formatter, linter, type and architecture checks",
          description="Run the project's own formatter, linter, type checker, architecture contracts and dependency audit "
                      "from its own environment, and say plainly what each found. It installs no tools and "
                      "formatters only check, but the tools run project code the way its tests do: they load its config "
                      "files and plugins, and cargo clippy and go vet build it (fetching missing dependencies; cargo also "
                      "runs build scripts). Saves the result for the owner's Code health page. Start every check-up with it.")
    s.add_argument("--strict", action="store_true", help="exit 1 unless a check ran and every check passed")
    s = p("update", cmd_update, help="update LAE and refresh your coding apps and this project")
    s.add_argument("--local", action="store_true", help="refresh this version without fetching a new one")
    s = p("uninstall", cmd_uninstall, help="remove LAE from your coding apps (records stay)")
    s.add_argument("--host", choices=["claude-code", "codex", "cursor", "antigravity"])
    s.add_argument("--program", action="store_true", help="also remove the lae program")
    s = p("skills", cmd_skills, help="the skills your coding apps use, and whether anyone changed them")
    s.add_argument("action", choices=["list", "show", "diff"], nargs="?", default="list")
    s.add_argument("name", nargs="?")
    s.add_argument("--host", choices=["claude-code", "codex", "cursor", "antigravity"])
    s = p("version", cmd_version, help="the installed version and where LAE is connected")
    s = p("help", cmd_help, help="the short help, or `lae help all` for every command")
    s.add_argument("topic", nargs="?", choices=["all"])
    s = p("doctor", cmd_doctor, help="check the install")
    s.add_argument("--repo", action="store_true")
    s.add_argument("--host")
    s = p("open", cmd_open, help="open the web app")
    s.add_argument("route", nargs="?")
    s.add_argument("--no-browser", action="store_true")
    s.add_argument("--new-token", action="store_true")
    s.add_argument("--launcher", action="store_true")
    s.add_argument("--stop", action="store_true")
    s = p("playbook", cmd_playbook, help="the project playbook")
    s.add_argument("action", choices=["status", "draft", "apply", "reject", "approve", "check"])
    s.add_argument("id", nargs="?")
    s.add_argument("why", nargs="?")
    add_said(s, by_required=False)  # approve: who said yes, how, and their words
    s = p("study", cmd_study, help="check, adopt, set aside or mark as read a study, and questions on its steps")
    actions = s.add_subparsers(dest="action", required=True, metavar="ready|adopt|set-aside|read|ask|answer")

    def study_action(name: str, what: str):
        sp = actions.add_parser(name, help=what, description=what, allow_abbrev=False)
        sp.add_argument("id", help="the study's ID or folder name")
        sp.add_argument("--json", action="store_true", help="structured output")
        return sp
    study_action("ready", "Check the study against the rules for its shape (studies.md §4) and put it in front of the "
                          "owner. It lists everything to fix; warnings don't stop it.")
    sp = study_action("adopt", "Record that a person adopted an option of a ready choice study: writes the decision, titled "
                               "as the option, and links the study and the decision. Possible once; run again after an "
                               "interruption, it finishes the same decision. Waits while a question it depends on is open.")
    sp.add_argument("--option", metavar="O-ID", help="the option they chose, when it isn't the recommended one")
    add_said(sp)
    sp = study_action("set-aside", "Set a study aside, with the reason. For an adopted study, say whether its decision "
                                   "stays or is withdrawn; withdrawing flags the plans that cite it.")
    sp.add_argument("--why", required=True, help="the reason, in the person's words")
    sp.add_argument("--decision", choices=["keep", "withdraw"], help="an adopted study: what happens to its decision")
    add_said(sp, by_required=False)
    sp = study_action("read", "Record that a person read an explain study.")
    add_said(sp)
    sp = study_action("ask", "Add a person's question on a walkthrough step; it reaches the agent's inbox.")
    sp.add_argument("text", help="the question")
    sp.add_argument("--step", type=int, default=1, help="the step it's about (default 1)")
    sp.add_argument("--by", required=True, help="who asked it (a person's slug from project.md)")
    sp = study_action("answer", "Answer a question on a step, in place.")
    sp.add_argument("n", type=int, help="the question's number")
    sp.add_argument("text", nargs="+", help="the answer")
    s = p("decision", cmd_decision, help="accept a decision the agent proposed, as the person who said yes")
    sp = s.add_subparsers(dest="action", required=True, metavar="accept").add_parser(
        "accept", allow_abbrev=False, help="Record that a person accepted a proposed decision.",
        description="Record that a person accepted a proposed decision. Their statement: the agent never accepts one itself.")
    sp.add_argument("id", metavar="DEC-ID", help="the proposed decision")
    sp.add_argument("--json", action="store_true", help="structured output")
    add_said(sp)
    s = p("workflows", cmd_workflows, help="the project's workflow records, approved versions and optional installation")
    w = s.add_subparsers(dest="action", metavar="<action>")

    def wp(name, sentence):
        sp = w.add_parser(name, help=sentence, description=sentence, allow_abbrev=False)
        sp.add_argument("--json", action="store_true", help="structured output")
        return sp
    wp("list", "List the project's workflows and their status, and the other skills in the project.")
    c = wp("candidates", "List jobs that recur in this project's history, with evidence pointers, for you to judge.")
    c.add_argument("--forget", action="store_true", help="delete the saved history report from this computer")
    wp("check", "Check a workflow against every rule its two files must follow.").add_argument("id")
    wp("status", "Report what needs attention in the installed workflows: edits, copies, staleness, index.")
    c = wp("new", "Start a workflow: both files, ready for you to write.")
    c.add_argument("title", help="the job, as the owner says it")
    c.add_argument("--when", help="when it applies, in the owner's words")
    c.add_argument("--skill", help="the installed skill's name (default: from the title)")
    c.add_argument("--on-request", action="store_true", help="used only when the owner asks for it by name")
    c.add_argument("--from", dest="from_", help="log entries (LOG-…) and candidate jobs (job-…) it was learned from")
    c.add_argument("--from-flow", help="start its steps from this documented procedure, which stays as it is")
    c.add_argument("--asked", action="store_true", help="the owner asked for this workflow (not offered by you)")
    c = wp("propose", "Check a workflow and put it in front of the owner for their yes.")
    c.add_argument("id")
    c.add_argument("--asked", action="store_true", help="the owner asked for it again after declining it")
    c = wp("approve", "Record the owner's approval and freeze the version without installing it.")
    c.add_argument("id")
    add_said(c)
    c = wp("install", "Install one approved version as a project skill without running it.")
    c.add_argument("id")
    c.add_argument("version", type=int)
    add_said(c)
    c = wp("export", "Write one approved version's SKILL.md to standard output without installing it.")
    c.add_argument("id")
    c.add_argument("version", type=int)
    c = wp("decline", "Record the owner's no; the job isn't suggested again without clearly new evidence.")
    c.add_argument("id")
    add_said(c)
    c = wp("not-now", "Set a waiting workflow aside without deciding.")
    c.add_argument("id")
    add_said(c, by_required=False)
    c = wp("retire", "Remove an installed workflow from the coding apps, keeping its record and versions.")
    c.add_argument("id")
    c.add_argument("--why", help="why it is retired")
    add_said(c)
    wp("take-edit", "Turn an edit someone made to an installed copy into the draft of the next version.").add_argument("id")
    wp("adopt", "Make one of the project's other skills a workflow draft, from its existing text.").add_argument(
        "folder", help="the skill's folder, as `lae workflows` lists it")
    s = p("private", cmd_private_export, help="copy private material to a safe folder, or back onto a new computer")
    s.add_argument("action", choices=["export", "import"])
    s.add_argument("folder")
    return ap


# Commands that never write `.lae/`; everything else holds the write lock. `verify` writes only its own new
# receipt, and a test run can take minutes, so it doesn't block the owner's clicks in the web app meanwhile.
READ_ONLY = {"next", "status", "list", "show", "search", "context", "trace", "impact", "questions", "stats", "digest",
             "diff", "doctor", "survey", "history", "hook", "merge-driver", "verify", "setup", "open", "guide",
             "export", "private", "update", "uninstall", "skills", "version", "help", "coverage", "quality"}
# Subcommands that never write `.lae/` either (`candidates` writes only its report in local state).
READ_ONLY_ACTIONS = {"workflows": {None, "list", "candidates", "check", "status", "export"}}


def utf8_output() -> None:
    """Hosts read LAE's output from a pipe as UTF-8. On Windows a pipe defaults to the local code page, where
    "·" or "→" can't even be written; an interactive console already uses UTF-8 and is left alone."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and (stream.encoding or "").lower().replace("-", "") != "utf8":
            stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    utf8_output()
    # `lae -C <folder> …`, like git: a coding app's shell doesn't keep a `cd` from one call to the next.
    while argv[:1] == ["-C"] and len(argv) > 1:
        try:
            os.chdir(argv[1])
        except OSError:
            print(f"lae: -C: no folder {argv[1]}", file=sys.stderr)
            return 1
        argv = argv[2:]
    if argv in ([], ["-h"], ["--help"]):
        # A person sees the few commands they run; the agent's commands are one `lae help all` away.
        print_short_help()
        return 0
    if argv[:1] == ["new"] and argv[1:2] and argv[1] in NEW_KINDS and ("-h" in argv or "--help" in argv):
        print(new_kind_help(argv[1]), end="")
        return 0
    if argv[:1] == ["hook"] and "--host" in argv:
        from .hooks import run
        return run(argv[1], argv[argv.index("--host") + 1])
    args = build_parser().parse_args(argv)
    try:
        return run_command(args)
    except BrokenPipeError:  # the output went into something that stopped reading, like `head`
        sys.stderr.close()
        return 0


def run_command(args) -> int:
    global _records_before
    from .paths import LaeError, project, write_lock
    try:
        if args.cmd in READ_ONLY or (args.cmd == "init" and args.dry_run) \
                or getattr(args, "action", "") in READ_ONLY_ACTIONS.get(args.cmd, ()):
            result = args.handler(args)
        else:
            proj = project()
            with write_lock(proj.local):
                from .work import record_files
                _records_before = record_files(proj)
                result = args.handler(args)
    except LaeError as e:
        print(f"lae: {e}", file=sys.stderr)
        return 1
    return result if isinstance(result, int) else 0


if __name__ == "__main__":
    sys.exit(main())
