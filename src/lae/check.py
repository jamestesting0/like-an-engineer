"""`lae check` (model.md §17): errors that make records untrustworthy, warnings worth fixing."""

from __future__ import annotations

import re

from . import gitops, ids
from .mapping import flow_steps
from .paths import LaeError, git
from .records import load
from .statements import body_hash
from .status import parse_confirmation
from .store import CHANNELS, LOG_TYPES, OUTCOMES, STAGES, Store, listed
from .studies import lint as lint_studies

CONFLICT = re.compile(r"^(<<<<<<<|=======|>>>>>>>)( |$)", re.M)


def run(store: Store) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    root = store.p.root
    lae = store.lae

    ignored = gitops.git(root, "ls-files", "--others", "--ignored", "--exclude-standard", "--", ".lae", check=False).split()
    if ignored:
        errors.append("Git ignores these records, so they'd never be saved: " + ", ".join(ignored[:8]) +
                      (" and more" if len(ignored) > 8 else "") + ". Run `lae init` to repair (it adds .lae/.gitignore).")

    for path in sorted(lae.rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        if CONFLICT.search(text):
            errors.append(f"{store.p.rel(path)}: two lines of work both changed this record and git couldn't combine them; "
                          "open the file, keep the right text between the <<<<<<< and >>>>>>> markers, and remove the markers.")
            continue
        try:
            load(path)
        except LaeError as e:
            errors.append(str(e))
    if errors:
        return errors, warnings

    people = set(store.people()) | {"owner", "agent", "team", "unknown"}
    seen_ids: dict[str, str] = {}

    def note_id(item_id: str, where: str) -> None:
        if item_id in seen_ids and seen_ids[item_id] != where:
            errors.append(f"{item_id} is used twice ({seen_ids[item_id]} and {where}); renumber one with `lae next`.")
        seen_ids.setdefault(item_id, where)

    keys = {}
    for f in store.features:
        where = store.p.rel(f.doc.path)
        if f.key in keys:
            errors.append(f"The key {f.key} is used by two features ({keys[f.key]} and {where}).")
        keys[f.key] = where
        if f.stage not in STAGES:
            errors.append(f"{where}: unknown stage `{f.stage}`.")
        for b in f.reqs():
            note_id(b.id, where)
            parts = ids.split_keyed(b.id)
            if not parts or parts[0] != f.key or parts[1]:
                errors.append(f"{where}: requirement {b.id} doesn't match the feature key {f.key}.")
            if b.get("agreement") not in ("draft", "agreed", "changed", "later", "dropped", None, ""):
                errors.append(f"{where}: {b.id} has an unknown agreement `{b.get('agreement')}`.")
            if b.get("agreement") == "agreed" and not b.get("source"):
                errors.append(f"{where}: {b.id} is agreed but has no source.")
            if not b.items("check"):
                warnings.append(f"{b.id} has no check steps.")
            for line in b.items("confirmations"):
                c = parse_confirmation(line)
                if not c:
                    errors.append(f"{where}: {b.id} has a confirmation that doesn't follow the grammar: {line}")
                    continue
                if c.person not in people:
                    errors.append(f"{where}: {b.id} confirmation by `{c.person}`, who isn't in project.md.")
                if c.via not in CHANNELS:
                    errors.append(f"{where}: {b.id} confirmation via unknown channel `{c.via}`.")
        for q in f.questions():
            note_id(q.id, where)
            if q.get("status") == "open" and not q.items("options"):
                warnings.append(f"{q.id} has no options or recommendation.")
            if q.get("for") and q.get("for") not in people:
                errors.append(f"{where}: {q.id} is for `{q.get('for')}`, who isn't in project.md.")
        for kind in ("spec", "plan"):
            for v in f.versions(kind):
                if body_hash(v) != v.meta.get("sha256"):
                    errors.append(f"{store.p.rel(v.path)}: an agreed version was edited. Agreed versions never change; "
                                  "restore it from git and record changes as a new version.")
    for plan in store.plans():
        where = store.p.rel(plan.path)
        for b in plan.blocks():
            note_id(b.id, where)

    receipt_ids = {r["id"] for r in store.receipts}
    for r in store.receipts:
        if str(r.get("cwd", ".")).startswith(("/", "..")):
            errors.append(f"{r['id']}: the receipt's folder leaves the project.")
    for d in store.log:
        where = store.p.rel(d.path)
        m = d.meta
        note_id(m.get("id", where), where)
        for t in m.get("type") or []:
            if t not in LOG_TYPES and not str(t).startswith("x-"):
                warnings.append(f"{where}: unknown type `{t}` (project-defined types start with x-).")
        if m.get("outcome") not in OUTCOMES:
            errors.append(f"{where}: unknown outcome `{m.get('outcome')}`.")
        if m.get("outcome") == "in-progress" and m.get("stamp"):
            errors.append(f"{where}: an in-progress entry carries a checkpoint stamp.")
        for ev in m.get("evidence") or []:
            if ev not in receipt_ids:
                errors.append(f"{where}: cites evidence {ev}, which has no receipt.")
            else:
                r = store.receipt(ev)
                if r["exit"] != 0 and any(x in (m.get("checked") or []) for x in r.get("covers", {})):
                    errors.append(f"{where}: cites {ev} as a check, but that run failed.")
                if not r.get("runner") or not r.get("tests"):
                    warnings.append(f"{where}: {ev} isn't from a recognised test runner, so it counts as a report, not evidence.")
        if m.get("outcome") in ("done", "partial") and m.get("checked") and not m.get("stamp"):
            warnings.append(f"{m.get('id')} is finished but not saved as a checkpoint (`lae checkpoint {m.get('id')}`).")
    for d in store.decisions:
        proposed = d.meta.get("status") == "proposed" and not d.meta.get("decided_by")  # nobody's yes yet
        if d.meta.get("decided_by") not in people | {"found"} and not proposed:  # "found": already in the code (`--found`)
            errors.append(f"{store.p.rel(d.path)}: decided by `{d.meta.get('decided_by')}`, who isn't in project.md.")
    # Everything that links work to a feature matches on the folder name, so a key or a typo silently unlinks it.
    slug_of_key = {f.key: f.slug for f in store.features}
    for d in [*store.log, *store.decisions]:
        bad = [ref for ref in listed(d.meta.get("features")) if ref not in slug_of_key.values()]
        if bad:
            fixes = [f"{ref} → {slug_of_key[ref]}" for ref in bad if ref in slug_of_key]
            errors.append(f"{store.p.rel(d.path)}: `features:` takes a list of feature folder names (`lae list features`), "
                          f"not {', '.join(bad)}" + (f"; `lae check --fix` changes {', '.join(fixes)}" if fixes else "") + ".")
    for d in store.reports:
        if not d.meta.get("sent"):
            errors.append(f"{store.p.rel(d.path)}: has no `sent:` date, so LAE can't tell when this update went out and puts "
                          "it after every dated one; add when it was sent, such as `sent: '2026-12-01T10:00:00+01:00'`.")
    part_ids = {p.meta.get("id") for p in store.parts}
    for flow in store.flows:
        where = store.p.rel(flow.path)
        procedure = flow.meta.get("type") == "procedure"
        tag, example = ("person or tool", "Sam") if procedure else ("part", "part-id")
        steps, branches, unread = flow_steps(flow.section("Steps"))
        if not steps:
            warnings.append(f"{where}: has no steps yet, so its diagram is empty; write `1. [{example}] what happens`.")
        untagged = [str(i + 1) for i, x in enumerate(steps) if not x["c"]]
        if untagged:
            many = len(untagged) > 1
            warnings.append(f"{where}: step{'s' if many else ''} {', '.join(untagged)} {'have' if many else 'has'} no [{tag}] tag, so the "
                            f"diagram puts {'them' if many else 'it'} in a row of {'their' if many else 'its'} own; "
                            f"write `1. [{example}] what happens`.")
        empty = [str(i + 1) for i, x in enumerate(steps) if not x["t"]]
        if empty:
            warnings.append(f"{where}: step{'s' if len(empty) > 1 else ''} {', '.join(empty)} {'say' if len(empty) > 1 else 'says'} "
                            "nothing, so the box is blank.")
        for b in branches:
            if not b["c"]:
                warnings.append(f"{where}: the branch after step {b['after'] + 1} has no [{tag}] tag; write "
                                f"`- if <condition> → [{example}] what happens`.")
        if len(branches) > 1:
            extra = len(branches) - 1
            warnings.append(f"{where}: the diagram draws one branch per flow, so {'the other branch shows' if extra == 1 else f'the other {extra} branches show'} "
                            "only in the flow's file; split the flow, or fold them into the steps.")
        if unread:
            one = len(unread) == 1
            warnings.append(f"{where}: {'1 line' if one else f'{len(unread)} lines'} under Steps {'is' if one else 'are'} neither a "
                            f"step (`1. [{example}] …`) nor a branch (`- if <condition> → [{example}] …`), so the diagram leaves "
                            f"{'it' if one else 'them'} out: “{unread[0][:60]}”{'' if one else ' and more'}.")
        if not procedure:  # a procedure's steps name people and tools, not parts
            unknown = sorted({x["c"] for x in [*steps, *branches] if x["c"]} - part_ids)
            if unknown:
                warnings.append(f"{where}: {', '.join(unknown)} {'are not parts' if len(unknown) > 1 else 'is not a part'} "
                                "on the map (`lae list parts`).")

    # Statements are only added or marked, never deleted.
    if gitops.has_head(root):
        for f in store.features:
            rel = store.p.rel(f.doc.path)
            old = git(root, "show", f"HEAD:{rel}", check=False)
            if not old:
                continue
            before = {line.strip() for line in old.splitlines() if re.match(r"^\s+- \S+ \S+ (works|problem) via", line)}
            now = {c.split(" retracted ")[0].split(" seen ")[0] for b in f.reqs() for c in b.items("confirmations")}
            for line in before:
                body = line[2:].split(" retracted ")[0].split(" seen ")[0]
                if body not in now:
                    errors.append(f"{rel}: a confirmation was deleted ({body[:60]}…). Confirmations are only ever "
                                  "taken back (`lae confirm --retract`), never removed.")

    secret = gitops.SECRET_TEXT
    for path in lae.rglob("*"):
        if path.is_file() and path.suffix in (".md", ".json", ".yaml"):
            if secret.search(path.read_text(encoding="utf-8", errors="ignore")):
                warnings.append(f"{store.p.rel(path)} contains something that looks like a password or key.")
    accounts = store.project_doc.section("Accounts and costs")
    if re.search(r"(key|token|password|secret)\s*[:=]\s*\S{8,}", accounts, re.I):
        warnings.append("Accounts and costs looks like it contains a key; write only where it lives.")
    for prefs in store.prefs():
        if prefs.get("status") == "conflicting":
            warnings.append(f"{prefs.id} conflicts with another preference; adopt one and retire the other.")
    for d in store.decisions:
        reason = d.meta.get("reason")
        origin = reason.get("origin") if isinstance(reason, dict) else None
        if origin not in ("given", "added-later", "agent-draft", "unknown", "study"):
            errors.append(f"{d.meta['id']}: reason.origin must be given, added-later, agent-draft, unknown or study; put "
                          "the reason itself under ## Why.")
    study_errors, study_warnings = lint_studies(store)
    errors += study_errors
    warnings += study_warnings
    workflow_errors, workflow_warnings = check_workflows(store)
    errors += workflow_errors
    warnings += workflow_warnings
    warnings += quotes_not_in_transcripts(store)
    return errors, warnings


def check_workflows(store: Store) -> tuple[list[str], list[str]]:
    """Every workflow against workflows.md §3, and its approved versions against what was approved. A draft's
    problems are errors; for a workflow whose draft is still exactly the installed version, they're warnings about
    that version (a command missing on this computer, a skill of the same name installed here since)."""
    from . import workflows as wfs
    errors = wfs.frozen_problems(store)
    warnings: list[str] = []
    for wf in wfs.all_workflows(store.lae):
        if wf.status in ("retired", "declined"):
            continue
        found, notes = wfs.check(store, wf.id)
        where = store.p.rel(wf.folder)
        inst = wf.installed()
        as_installed = bool(inst) and not wf.meta.get("proposed") and \
            wfs.fingerprints(wf)["skill"] == wfs.fingerprint(wf.version_skill(int(inst["version"])))
        if as_installed:
            warnings += [f"{where} (installed version {inst['version']}): {e}" for e in found]
        else:
            errors += [f"{where}: {e}" for e in found]
        warnings += [f"{where}: {w}" for w in notes]
    return errors, warnings


def fix(store: Store) -> list[str]:
    """Mechanical repairs only: missing created times, feature keys where folder names belong, and a decision's
    reason written where its origin belongs."""
    fixed = []
    for f in store.features:
        if not f.doc.meta.get("created"):
            f.doc.meta["created"] = ids.now_iso()
            f.doc.save()
            fixed.append(f"{f.key}: added the created time")
    slug_of_key = {f.key: f.slug for f in store.features}
    for d in [*store.log, *store.decisions]:
        refs = listed(d.meta.get("features"))
        if any(ref in slug_of_key for ref in refs):
            d.meta["features"] = [slug_of_key.get(ref, ref) for ref in refs]
            d.save()
            fixed.append(f"{d.meta['id']}: wrote feature folder names instead of keys")
    for d in store.decisions:
        reason = d.meta.get("reason") if isinstance(d.meta.get("reason"), dict) else {}
        origin = reason.get("origin")
        if origin and origin not in ("given", "added-later", "agent-draft", "unknown", "study"):
            if not d.section("Why"):
                d.set_section("Why", origin)
            d.meta["reason"] = {**reason, "origin": "given"}
            d.save()
            fixed.append(f"{d.meta['id']}: moved the reason under ## Why")
    return fixed


def _normal(text: str) -> str:
    text = text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    return " ".join(text.lower().split())


def _strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


def quotes_not_in_transcripts(store: Store) -> list[str]:
    """model.md §16: a quote the agent recorded should be in the session it names, while that transcript exists."""
    import json
    from . import sessions
    from .statements import unacknowledged
    from . import ids
    from .paths import read_jsonl
    # The hooks note every session on this computer. A statement made while they were already noting sessions,
    # citing one they never saw, names a conversation that didn't happen here: its words can't be checked.
    seen = read_jsonl(store.p.local / "sessions.jsonl")
    known = {e.get("session_id") for e in seen}
    since = min((ids.parse_time(e["time"]) for e in seen if e.get("time")), default=None)
    out = []
    for st in unacknowledged(store):
        try:
            _host, path = sessions.find(store.p.root, st["session"] or "")
        except LaeError:
            sid = str(st["session"] or "").split(":", 1)[-1]
            if since and st.get("at") and sid and sid not in known and ids.parse_time(str(st["at"])) > since:
                out.append(f"{st['id']}: it cites session {st['session']}, which never ran on this computer, so the quote "
                           "\"" + st["quote"][:80] + "\" can't be checked; ask the person whether they said it.")
            continue  # the host deleted it, or it's from another computer: nothing to compare with
        said = []
        with path.open(encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    said += _strings(json.loads(line))
                except ValueError:
                    continue
        if _normal(st["quote"]) not in _normal(" ".join(said)):
            out.append(f"{st['id']}: the quote \"{st['quote'][:80]}\" isn't in session {st['session']}; check that "
                       "it's what the person said.")
    return out
