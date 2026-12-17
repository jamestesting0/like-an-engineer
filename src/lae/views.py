"""Plain-language views of the records: status, lists, context, trace, reports, guide and the session digest."""

from __future__ import annotations

import fnmatch
import html
import re
from collections import Counter
from datetime import datetime

from . import ids
from .paths import LaeError, read_jsonl
from .records import Doc
from .statements import plan_gaps, unacknowledged
from .status import WORKING, Engine, feature_chip
from .store import Store, is_client, listed


def plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def ago(when: datetime) -> str:
    days = (datetime.now(when.tzinfo) - when).days
    if days < 1:
        return "today"
    if days < 2:
        return "yesterday"
    if days < 14:
        return f"{days} days ago"
    if days < 60:
        return f"{round(days / 7)} weeks ago"
    if days < 365:
        return f"{round(days / 30)} months ago"
    return "over a year ago"


def stand_line(results) -> str:
    keys = [r.key for r in results]
    w = sum(k in WORKING for k in keys)
    rep = keys.count("reported")
    bits = [f"{w} of {len(keys)} working" + (f" ({rep} only reported)" if rep else "")]
    probs = keys.count("problem") + keys.count("failing")
    look = sum(keys.count(k) for k in ("recheck", "stale", "unsaved", "built"))
    if probs:
        bits.append(plural(probs, "problem"))
    if look:
        bits.append(f"{look} to check")
    if keys.count("building"):
        bits.append(f"{keys.count('building')} being built")
    return " · ".join(bits)


def open_questions(store: Store) -> list[tuple]:
    return [(f, q) for f in store.features for q in f.questions() if q.get("status") == "open"]


def client_questions(store: Store) -> list[tuple]:
    """Open questions for the client. A teammate's question, or one with no `for:`, is the owner's, as the app shows it."""
    clients = {pid for pid, p in store.people().items() if is_client(p)}
    return [(f, q) for f, q in open_questions(store) if q.get("for") in clients]


def unapproved_plans(store: Store) -> list:
    out = []
    for f in store.features:
        plan = f.plan()
        if plan and not [v for v in f.versions("plan") if not v.meta.get("withdrawn")]:
            out.append((f.title, plan))
    for plan in store.system_plans():
        vdir = plan.path.parent / "versions"
        if not any(vdir.glob("plan-v*.md")):
            out.append((plan.meta.get("title"), plan))
    return out


def live_line(engine: Engine) -> str:
    rel = engine._live.get("live")
    if not rel:
        return ""
    return f"Live: version {rel['version']} since {rel['when']:%d %b}" + ("" if rel["verified"] else " (reported, not checked)")


def incident_first_step(engine: Engine) -> str:
    """What an incident on the live version asks first (lae-record, incidents, step 2), said where the agent meets it
    (S14: a run that read only the report went straight to a fix, leaving the live site broken until then)."""
    from .store import RECORDS_MODE

    rel = engine._live.get("live")
    if engine.store.settings.get("workspace_mode") == RECORDS_MODE:
        return (f"Last recorded live release: {rel['version']} from {rel['when']:%d %b}." if rel
                else "No live release is recorded.")
    way = (f"the last release, version {rel['version']} from {rel['when']:%d %b}" if rel else
           "no release is recorded, so the version before the change that broke it: `lae history outside`, `git log`")
    return ("Incident: first tell the owner who is affected and since when, and offer to put the last good version back "
            f"live ({way}) while you prepare the fix. Change nothing live until they say yes to that step.")


def status_text(store: Store, feature_ref: str | None = None) -> str:
    engine = Engine(store)
    lines = [f"{store.project_doc.meta.get('name')}: {store.project_doc.meta.get('summary') or 'no summary yet'}"]
    live = live_line(engine)
    if live:
        lines.append(live)
    features = [store.feature(feature_ref)] if feature_ref else store.features
    if not features:
        lines.append("No features yet. Tell your agent what you want to build.")
    for f in features:
        results = [engine.status(f, r) for r in f.reqs() if r.get("agreement") != "dropped"]
        chip, _tone = feature_chip(f, results)
        lines.append(f"\n{f.title} ({f.key}) · {chip}")
        if results:
            lines.append("  " + stand_line(results))
        if feature_ref:
            for req, res in zip(f.reqs(), results):
                lines.append(f"  {req.id}  {res.label:<32} {req.title}")
    theirs = len(client_questions(store))
    mine = len(open_questions(store)) - theirs
    needs = []
    if mine:
        needs.append(plural(mine, "question") + " for you")
    if theirs:
        needs.append(plural(theirs, "question") + " for your client")
    # A plan still missing what it does, its steps or its cost can't be approved yet (model.md §7): it's being written.
    plans = unapproved_plans(store)
    ready = [title for title, plan in plans if not plan_gaps(plan)]
    writing = [title for title, plan in plans if plan_gaps(plan)]
    if ready:
        needs.append(plural(len(ready), "plan") + " waiting for your go-ahead")
    acks = unacknowledged(store)
    if acks:
        needs.append(plural(len(acks), "statement") + " your agent recorded for you to check")
    if needs:
        lines.append("\nNeeds you: " + "; ".join(needs) + ".")
    if writing:
        lines.append(f"Being written: {plural(len(writing), 'plan')} ({', '.join(writing)}).")
    requests = [d for d in store.inbox if d.meta.get("status") == "open"]
    if requests:
        lines.append("Waiting for agent: " + "; ".join(d.meta.get("title", "") for d in requests[:5]))
    return "\n".join(lines)


LISTS = ("features", "requirements", "questions", "plans", "decisions", "log", "sources", "prefs", "rules", "learned",
         "health", "studies", "inbox", "parts", "flows", "evidence", "statements")


def list_items(store: Store, kind: str, filters: dict) -> list[dict]:
    engine = Engine(store) if kind == "requirements" else None
    rows = []
    if kind == "features":
        for f in store.features:
            rows.append({"id": f.key, "title": f.title, "stage": f.stage, "slug": f.slug})
    elif kind == "requirements":
        for f, r in store.all_reqs():
            res = engine.status(f, r)
            rows.append({"id": r.id, "title": r.title, "feature": f.slug, "status": res.key, "label": res.label,
                         "agreement": r.get("agreement", "draft")})
    elif kind == "questions":
        for f in store.features:
            for q in f.questions():
                rows.append({"id": q.id, "title": q.title, "feature": f.slug, "status": q.get("status"), "for": q.get("for")})
    elif kind == "plans":
        for d in store.plans():
            rows.append({"id": d.meta.get("key"), "title": d.meta.get("title"), "scope": d.meta.get("scope")})
    elif kind == "decisions":
        for d in store.decisions:
            rows.append({"id": d.meta["id"], "title": d.meta.get("title"), "status": d.meta.get("status"),
                         "reason": (d.meta.get("reason") or {}).get("origin", "unknown"), "feature": ",".join(listed(d.meta.get("features")))})
    elif kind == "log":
        for d in store.log:
            rows.append({"id": d.meta["id"], "title": d.meta.get("title"), "type": ",".join(d.meta.get("type") or []),
                         "outcome": d.meta.get("outcome"), "started": str(d.meta.get("started"))})
    elif kind == "sources":
        for d in store.sources:
            rows.append({"id": d.meta["id"], "title": d.meta.get("title"), "type": d.meta.get("type")})
    elif kind in ("prefs", "rules"):
        for b in store.prefs():
            if b.id.startswith("PREF-" if kind == "prefs" else "RULE-"):
                rows.append({"id": b.id, "title": b.title, "status": b.get("status")})
    elif kind in ("learned", "health"):
        doc = store.adoption()
        for b in (doc.blocks() if doc else []):
            if b.id.startswith("LEARN-" if kind == "learned" else "HEALTH-"):
                rows.append({"id": b.id, "title": b.title, "state": b.get("state")})
    elif kind == "studies":
        for d in store.studies:
            rows.append({"id": d.meta["id"], "title": d.meta.get("title"), "status": d.meta.get("status")})
    elif kind == "inbox":
        for d in store.inbox:
            rows.append({"id": d.meta["id"], "title": d.meta.get("title"), "status": d.meta.get("status"),
                         "request": d.meta.get("request")})
    elif kind == "statements":
        for st in unacknowledged(store):
            rows.append({"id": st["id"], "title": st["text"], "status": "waiting for the owner", "person": st["person"]})
    elif kind in ("parts", "flows"):
        for d in store.parts if kind == "parts" else store.flows:
            rows.append({"id": d.meta.get("id"), "title": d.meta.get("title"),
                         "parent" if kind == "parts" else "type": d.meta.get("parent") if kind == "parts" else d.meta.get("type")})
    elif kind == "evidence":
        for r in store.receipts:
            rows.append({"id": r["id"], "title": r.get("summary"), "covers": ",".join(r.get("covers") or {}),
                         "started": r.get("started"), "status": "superseded" if r.get("superseded_by") else ""})
    else:
        raise LaeError(f"Unknown list `{kind}`. Lists: {', '.join(LISTS)}.")
    for key, value in filters.items():
        if value is None:
            continue
        wanted = set(value.split(","))
        rows = [r for r in rows if str(r.get(key)) in wanted]
    return rows


def show(store: Store, ref: str) -> str:
    try:
        f = store.feature(ref)
        return f.doc.path.read_text(encoding="utf-8")
    except LaeError:
        pass
    if ids.DATED.match(ref):
        return store.find_doc(ref).path.read_text(encoding="utf-8")
    _doc, block = store.find_block(ref)
    text = "\n".join(block.render())
    feature = store.feature_of(ref)
    if feature and any(r.id == ref for r in feature.reqs()):
        text += f"\n\nStatus: {Engine(store).status(feature, block).label}"
    return text


def search(store: Store, words: str) -> list[tuple[str, str, str]]:
    needle = words.lower()
    hits = []
    for f in store.features:
        if needle in (f.title + " " + str(f.doc.meta.get("summary", ""))).lower():
            hits.append(("feature", f.key, f.title))
        for b in f.reqs() + f.questions():
            if needle in (b.id + " " + b.title).lower():
                hits.append(("requirement" if "-Q" not in b.id else "question", b.id, b.title))
    for kind, pool in (("decision", store.decisions), ("log", store.log), ("source", store.sources), ("study", store.studies)):
        for d in pool:
            hay = (d.meta.get("title", "") + " " + str(d.meta.get("summary", "")) + " " + "\n".join(d.lines)).lower()
            if needle in hay:
                hits.append((kind, d.meta["id"], d.meta.get("title", "")))
    for d in store.parts + store.flows:
        if needle in (d.meta.get("title", "") + " " + str(d.meta.get("summary", ""))).lower():
            hits.append((d.meta.get("kind"), d.meta.get("id"), d.meta.get("title")))
    return hits


# How many of each kind `lae context` lists before saying how many more there are.
def _no_reason(d) -> str:
    """Said wherever a decision is listed, as the web app says it: nobody may read an unknown reason as a known one."""
    return " (reason unknown)" if (d.meta.get("reason") or {}).get("origin") == "unknown" else ""


CONTEXT_CAP = {"parts": 5, "requirements": 12, "decisions": 8, "work": 5}


def _whole_words(topic: str, every: bool = True):
    """A test that every word of the topic appears in a text as a whole word ("sum" doesn't find "summary"). A word of
    five letters or more also finds its relatives by its stem ("deploy" finds "deployments", "calculation" finds
    "calculates"), since agents ask in their own words. `every=False`: any of the words, for the closest matches."""
    import re
    words = re.findall(r"\w+", topic.lower())

    def pattern(w: str) -> str:
        if len(w) < 5:
            return rf"(?<!\w){re.escape(w)}(?!\w)"
        stem = re.sub(r"(ations?|ions?|ings?|ments?|ers?|ed|es|s)$", "", w)
        return rf"(?<!\w){re.escape(stem if len(stem) >= 4 else w)}\w*"
    patterns = [re.compile(pattern(w)) for w in words]

    def test(text: str) -> int:
        """0 when a word is missing (or, with `every=False`, all are); otherwise how many of the words the text has."""
        low = text.lower()
        found = [bool(p.search(low)) for p in patterns]
        return sum(found) if words and (all(found) if every else any(found)) else 0
    return test


def _capped(kind: str, lines: list[str]) -> list[str]:
    cap = CONTEXT_CAP[kind]
    return lines[:cap] + ([f"… and {len(lines) - cap} more {kind} (narrow the topic)"] if len(lines) > cap else [])


def context(store: Store, topic: str, max_chars: int) -> str:
    """What the agent should know before touching a file, part or record (harness.md §1). A feature key or folder
    name, a requirement or question ID, or a part's id is resolved exactly first; anything else is matched by whole
    words, best matches first, a bounded number of each kind."""
    out: list[str] = []
    topic = topic.strip()
    topic_l = topic.lower()
    engine = Engine(store)
    feature = next((f for f in store.features if topic.upper() == f.key or topic_l == f.slug), None)
    if feature:
        out.append(f"## Feature: {feature.title} ({feature.key})\n{feature.doc.meta.get('summary') or ''}".rstrip())
        out += _capped("requirements", [f"- {r.id} {r.title} [{engine.status(feature, r).label}]"
                                        + (" (must never break)" if r.get("must") else "") for r in feature.reqs()])
        out += [f"- Open question {q.id}: {q.title}" for q in feature.questions() if q.get("status") == "open"]
        if feature.plan():
            out.append(f"- Plan: {feature.plan().meta.get('title')}")
        out += _capped("decisions", [f"- Decision {d.meta['id']}: {d.meta.get('title')}{_no_reason(d)}" for d in store.decisions
                                     if d.meta.get("status") == "accepted" and {feature.key, feature.slug} & set(listed(d.meta.get("features")))])
        out += context_workflows(store, feature.slug) + context_studies(store, feature.slug, {r.id for r in feature.reqs()})
        return _bounded("\n".join(out), max_chars)
    try:
        doc, block = store.find_block(topic.upper())
    except LaeError:
        block = None
    if block is not None:
        owner = store.feature_of(block.id)
        out.append(f"## {block.id} · {block.title}" + (f" (feature {owner.title})" if owner else ""))
        if owner and block in owner.reqs():
            out.append(f"Status: {engine.status(owner, block).label}")
        out += [f"- {name}: {', '.join(block.items(name))}" for name in ("paths", "parts", "affects", "covers") if block.items(name)]
        out += context_studies(store, "", {block.id})
        return _bounded("\n".join(out), max_chars)
    # Any of the topic's words, ranked by how many each record has: "rating calculation" finds the part that works out
    # the rating change even though its page never says "calculation".
    found = _matched(store, engine, topic, topic_l, _whole_words(topic, every=False))
    return _bounded(found, max_chars) if found else f"Nothing in the records mentions `{topic}` yet."


def _matched(store: Store, engine: Engine, topic: str, topic_l: str, match) -> str:
    """context()'s records for a topic by `match`, best first, a bounded number of each kind; "" when none."""
    out: list[str] = []
    path_like = "/" in topic or "." in topic
    # A part is matched by its whole page: what it does and its watch-outs say what it's about better than its name.
    named = lambda p: match(p.meta.get("id", "") + " " + p.meta.get("title", ""))  # its name counts double
    parts = sorted(((match(" ".join([p.meta.get("id", ""), p.meta.get("title", ""), p.meta.get("summary", ""),
                                     p.section("What it does"), p.section("Watch out for"), p.section("Key files")])), p)
                    for p in store.parts), key=lambda x: -(x[0] + 2 * named(x[1])))
    parts = [p for n, p in parts if n or topic_l == p.meta.get("id")] + \
        ([p for p in store.parts if path_like and any(fnmatch.fnmatch(topic, g) for g in (p.meta.get("paths") or []))])
    parts = list({p.meta.get("id"): p for p in parts}.values())
    out += _capped("parts", [f"## Part: {p.meta.get('title')} ({p.meta.get('id')})\n{p.meta.get('summary', '')}\n"
                             + p.section("Watch out for") for p in parts])
    part_ids = {p.meta.get("id") for p in parts}
    reqs = []
    for f, r in store.all_reqs():
        n = match(" ".join([r.id, r.title] + r.items("paths") + r.items("parts")))
        if n or (path_like and any(topic.endswith(path) for path in r.items("paths"))) or part_ids & set(r.items("parts")):
            reqs.append((-(n + 2 * match(r.title)), r.id, f, r))
    out += _capped("requirements", [f"- {r.id} {r.title} [{engine.status(f, r).label}]" + (" (must never break)" if r.get("must") else "")
                                    for _n, _i, f, r in sorted(reqs, key=lambda x: (x[0], x[1]))])
    out += _capped("decisions", [f"- Decision {d.meta['id']}: {d.meta.get('title')}{_no_reason(d)} — {d.meta.get('summary', '')}" for d in store.decisions
                                 if d.meta.get("status") == "accepted" and (match(d.meta.get("title", "")) or part_ids & set(listed(d.meta.get("parts"))))])
    rules = [b for b in store.prefs() if b.get("status") == "adopted"]
    if rules:
        out.append("Preferences and house rules: " + "; ".join(f"{b.id} {b.title}" for b in rules))
    out += _capped("work", [f"- Work {d.meta['id']}: {d.meta.get('title')} ({d.meta.get('outcome')})" for d in store.log
                            if match(d.meta.get("title", "") + " " + " ".join(listed(d.meta.get("parts"))))])
    out += context_workflows(store, topic_l) + context_studies(store, topic_l, {r.id for _n, _i, _f, r in reqs})
    if not [line for line in out if not line.startswith("Preferences and house rules: ")]:
        return ""  # the house rules alone are no match: they come with every answer
    return "\n".join(out)


def _bounded(text: str, max_chars: int) -> str:
    return text if len(text) <= max_chars else text[:max_chars - 40] + "\n… (more: narrow the topic)"


def context_workflows(store: Store, topic_l: str) -> list[str]:
    """Workflows whose job, trigger, name or named files match the topic: the project's own way of doing that job."""
    from . import workflows as wfs
    out = []
    for wf in wfs.all_workflows(store.lae):
        if wf.status in ("retired", "declined"):
            continue
        inst = wf.installed()
        text = wf.version_skill(int(inst["version"])) if inst else wf.skill_text()
        hay = " ".join([wf.id, wf.skill, wf.title, str(wf.meta.get("when") or "")] + wfs.paths_in(text)).lower()
        if topic_l in hay:
            state = f"in use, version {inst['version']}: use it" if inst else wfs.status_words(wf).lower()
            out.append(f"- Workflow `{wf.skill}`: {wf.title} ({state}" +
                       ("; only when the owner asks for it by name" if wf.on_request else "") + ")")
    return out


def context_studies(store: Store, topic_l: str, reqs: set[str]) -> list[str]:
    """Studies whose question, feature or requirements match the topic: why things are the way they are."""
    out = []
    for d in store.studies:
        m = d.meta
        feature = str(m.get("feature") or "")
        if (topic_l and topic_l in str(m.get("title", "")).lower()) or (feature and topic_l and topic_l in feature.lower()) or \
                set(m.get("requirements") or []) & (reqs | {topic_l.upper()}):
            out.append(f"- Study {m.get('id')}: {m.get('title')} ({m.get('status')})"
                       + (f" — {m.get('short')}" if m.get("short") else "") + (f", decision {m['decision']}" if m.get("decision") else ""))
    return out


def trace(store: Store, rid: str) -> str:
    feature = store.feature_of(rid)
    _doc, block = store.find_block(rid)
    engine = Engine(store)
    lines = [f"{rid} · {block.title}", f"Status: {engine.status(feature, block).label}", f"Source: {block.get('source', 'none recorded')}"]
    for h in block.items("history"):
        lines.append(f"History: {h}")
    for plan in store.plans():
        for step in plan.blocks("Steps"):
            if rid in step.items("covers"):
                lines.append(f"Plan step: {step.id} {step.title}")
    for d in store.log:
        if rid in (d.meta.get("delivers") or []) or rid in (d.meta.get("checked") or []):
            commit = engine.log_commit(d)
            lines.append(f"Work: {d.meta['id']} {d.meta.get('title')}" + (f" (checkpoint {commit.sha[:7]})" if commit else " (not saved)"))
    for r in store.receipts:
        if rid in r.get("covers", {}):
            lines.append(f"Evidence: {r['id']} {r['summary']} ({r['started']})")
    if block.items("paths"):
        lines.append("Files: " + ", ".join(block.items("paths")))
    return "\n".join(lines)


def impact(store: Store, rid: str) -> str:
    _doc, block = store.find_block(rid)
    lines = [f"If {rid} changes, revisit:"]
    for plan in store.plans():
        for step in plan.blocks("Steps"):
            if rid in step.items("covers"):
                lines.append(f"- plan step {step.id} {step.title}")
    if block.items("paths"):
        lines.append("- files: " + ", ".join(block.items("paths")))
    checks = [r["id"] for r in store.receipts if rid in r.get("covers", {})]
    if checks:
        lines.append(f"- {plural(len(checks), 'automated check')} will need re-running ({', '.join(checks[-3:])})")
    if block.items("confirmations"):
        lines.append("- people's confirmations will no longer count; ask them to try it again")
    feature = store.feature_of(rid)
    qs = [q for q in feature.questions() if rid in q.items("affects") and q.get("status") == "open"] if feature else []
    for q in qs:
        lines.append(f"- open question {q.id}: {q.title}")
    if feature and feature.versions("spec"):
        lines.append(f"- {feature.title} needs a new agreed version afterwards")
    return "\n".join(lines) if len(lines) > 1 else f"Nothing else depends on {rid} yet."


def questions_message(store: Store, person: str) -> str:
    qs = [(f, q) for f, q in open_questions(store) if q.get("for") == person]
    name = store.people().get(person, {}).get("name", person)
    if not qs:
        return f"No open questions for {name}."
    owner = person == "owner"
    # To the owner, plainly: no greeting or thanks as if to a client. Keeping a question open is always an answer.
    lines = ([] if owner else [f"Hi {name},", ""]) + ["A few quick questions:" if len(qs) > 1 else "A quick question:", ""]
    for i, (_f, q) in enumerate(qs, 1):
        lines.append(f"{i}. {q.title}")
        rec = None
        for opt in q.items("options"):
            parts = [p.strip() for p in opt.split("|")]
            lines.append(f"   - {parts[0]}" + (f": {parts[1]}" if len(parts) > 1 else ""))
            if len(parts) > 2 and parts[2] == "recommended":
                rec = parts[0]
        lines.append("   - Or keep it open for now")
        if rec:
            lines.append(f"   My suggestion: {rec}.")
        lines.append("")
    if not owner:
        lines.append("Thanks!")
    return "\n".join(lines).rstrip() + "\n"


REPORT_SECTIONS = (("Working on the live site", "working_live"), ("Ready for the next release", "working_next"),
                   ("Built, not checked yet", "built"), ("Being built or checked", "building"), ("Known problems, being fixed", "problems"),
                   ("Waiting for you", "waiting"))


PROOF = {"confirmed": "tried and confirmed", "stillpassing": "tried and confirmed",
         "evidence": "checked with automated tests", "reported": "reported working by the agent; not yet tried by a person",
         "tried": "tried by {owner}, waiting for them to confirm", "built": "built, not checked yet"}
# Past 15 items, how a feature's line counts the proof of its items, strongest first (web-app.md, Progress report).
PROOF_COUNTED = {"confirmed": "tried by a person", "stillpassing": "tried by a person",
                 "evidence": "checked by automated tests", "reported": "reported by the agent",
                 "tried": "tried, waiting for confirmation", "built": "not checked yet"}


def update_reqs(store: Store) -> list[tuple]:
    """The requirements an update can mention: never a dropped one, nor one of a dropped feature."""
    return [(f, r) for f in store.features if f.stage != "dropped" for r in f.reqs() if r.get("agreement") != "dropped"]


def report_live(store: Store, engine: Engine) -> str:
    """What's live, as the update says it: "Version 0.3.0 at lotus-bookings.onrender.com, since 1 Dec"."""
    from .web.state import short
    rel = engine._live.get("live")
    if not rel:
        return ""
    url = next((p.get("url") for p in store.settings.get("places") or [] if p.get("name") == "live"), None)
    return (f"Version {rel['version']}" + (f" at {url}" if url else "") + f", since {short(rel['when'].isoformat())}"
            + ("" if rel["verified"] else " (reported, not checked)"))


def not_checked_by_requirement(store: Store) -> dict[str, str]:
    """What the latest finished work on each requirement says it didn't check ("Not checked: no real email was
    sent"), so a client update never turns "checked with automated tests" into more than it was (Gate B)."""
    from .web.state import NOT_CHECKED
    out: dict[str, str] = {}
    done = [d for d in store.log if d.meta.get("outcome") in ("done", "partial")]
    for d in sorted(done, key=lambda d: str(d.meta.get("started"))):
        gap = next((p.strip() for p in d.section("How it was checked").split("\n\n") if NOT_CHECKED.match(p.strip())), "")
        # The first sentence only: the rest is for the owner, and often technical (S2 texts: "The project quality
        # command found no configured code checkers" reached a client).
        first_sentence = re.split(r"(?<=[.!?])\s", NOT_CHECKED.sub("", gap, count=1).strip(), maxsplit=1)[0] if gap else ""
        for rid in listed(d.meta.get("delivers")):
            out[rid] = first_sentence.rstrip(".")
    return out


def report_data(store: Store, last: Doc | None) -> dict:
    """The client update, one version for every place it's shown, copied, saved or archived (web-app.md, Progress
    report). A requirement is listed as working or being built when what `last`, the update this one follows, said
    about it has changed: its status, or whether it works on the live site (an update kept without that lists
    everything). Past 15 items, one line per feature and section. Every known problem is listed, however old, because
    an update must never hide one; a dropped requirement never is; at most five of the client's questions."""
    engine = Engine(store)
    told = last.meta.get("statuses") if last else None
    told_live = set(last.meta.get("live") or []) if last else set()
    out = {"live": report_live(store, engine), "working_live": [], "working_next": [], "built": [], "building": [], "problems": [],
           "waiting": []}
    owner_name = (store.people().get("owner") or {}).get("name") or "the owner"
    groups: dict = {}
    for f, r in update_reqs(store):
        g = groups.setdefault(f.slug, {"feature": f, "total": 0, "working_live": [], "working_next": [], "built": [], "building": []})
        g["total"] += 1
        res = engine.status(f, r)
        live = res.key in WORKING and bool(res.detail.get("live"))
        if res.key in ("problem", "failing"):
            out["problems"].append(r.title)
            continue
        if res.key in WORKING:
            section = "working_live" if live else "working_next"
        elif res.key == "built":
            # Built but not checked (Gate B, M5: half of a project's built work was missing from the update).
            section = "built"
        elif res.key in ("building", "unsaved", "recheck", "stale"):
            section = "building"
        else:
            continue
        changed = told is None or told.get(r.id) != res.key or live != (r.id in told_live)
        # An "it works" the owner gave but hasn't checked yet is theirs, not the agent's report (Gate B, M5).
        key = "tried" if res.key == "reported" and res.detail.get("pending") else res.key
        g[section].append((r.title, key, changed, r.id))
    sections = ("working_live", "working_next", "built", "building")
    if sum(changed for g in groups.values() for s in sections for _t, _k, changed, _r in g[s]) > 15:
        # Each line counts all of its feature's items in that section, so "n of total" stays true.
        for g in groups.values():
            title = g["feature"].title
            for s in ("working_live", "working_next", "built"):
                if any(changed for _t, _k, changed, _r in g[s]) and s == "built":
                    out[s].append(f"{title}: {plural(len(g[s]), 'item')} built, not checked yet")
                elif any(changed for _t, _k, changed, _r in g[s]):
                    counts = Counter(PROOF_COUNTED[k] for _t, k, _c, _r in g[s])
                    proof = ", ".join(f"{counts[w]} {w}" for w in dict.fromkeys(PROOF_COUNTED.values()) if counts[w])
                    out[s].append(f"{title}: {len(g[s])} of {g['total']} working ({proof})")
            if any(changed for _t, _k, changed, _r in g["building"]):
                out["building"].append(f"{title}: {plural(len(g['building']), 'item')} being built or checked")
    else:
        gaps = not_checked_by_requirement(store)
        for g in groups.values():
            for s in ("working_live", "working_next", "built"):
                out[s] += [f"{t} ({PROOF[k].format(owner=owner_name)}" + (f"; not checked: {gaps[rid]}" if gaps.get(rid) else "") + ")"
                           for t, k, changed, rid in g[s] if changed]
            out["building"] += [t for t, _k, changed, _rid in g["building"] if changed]
    client = client_questions(store)
    out["waiting"] = [q.title for _f, q in client[:5]] + ([f"and {plural(len(client) - 5, 'more question')}"] if len(client) > 5 else [])
    return out


def last_report_sent(store: Store, by: datetime | None = None) -> Doc | None:
    """The newest update kept as sent, or the newest one sent by `by`."""
    return next((d for d in store.reports if by is None or (d.meta.get("sent") and ids.parse_time(str(d.meta["sent"])) <= by)), None)


def report_text(store: Store, for_client: bool, last: Doc | None, data: dict | None = None) -> str:
    from .web.state import short_name
    data = data or report_data(store, last)
    client = next((p for p in store.people().values() if is_client(p)), None)
    lines = [f"Hi {short_name(client['name'])}," if (for_client and client) else "Progress report", "",
             f"Here’s where {store.project_doc.meta.get('name')} stands."]
    if data["live"]:
        lines += ["", f"Live now: {data['live'].replace('Version', 'version', 1)}."]
    for title, key in REPORT_SECTIONS:
        if data[key]:
            lines += ["", title + ":"] + [f"- {x}" for x in data[key]]
    if for_client:
        lines += ["", "Thanks!"]
    return "\n".join(lines)


def save_sent_report(store: Store, text: str, to: str, via: str) -> str:
    """Keep a sent update exactly as it went out, with the version that was live then and what it said about each
    requirement: its status, and whether it works on the live site (model.md §10). The next update compares with it."""
    engine = Engine(store)
    rel = engine._live.get("live")
    statuses, live = {}, []
    for f, r in update_reqs(store):
        res = engine.status(f, r)
        statuses[r.id] = res.key
        if res.key in WORKING and res.detail.get("live"):
            live.append(r.id)
    rep = ids.dated("REP")
    Doc(store.lae / "reports" / f"{rep}.md", {"id": rep, "kind": "report", "sent": ids.now_iso(), "to": to, "via": via,
                                              "version": rel["version"] if rel else None, "statuses": statuses, "live": live},
        text.splitlines()).save()
    return rep


def client_report(store: Store) -> dict:
    """What the web app shows, copies, downloads and archives as sent: the client update since the last one sent."""
    last = last_report_sent(store)
    data = report_data(store, last)
    return {"since": str(last.meta.get("sent")) if last else None,
            "sections": [{"title": t, "items": data[k]} for t, k in REPORT_SECTIONS if data[k]],
            "live": data["live"], "text": report_text(store, True, last, data)}


def to_html(title: str, text: str) -> str:
    body = []
    for block in text.split("\n\n"):
        lines = block.splitlines()
        if all(line.startswith("- ") for line in lines[1:]) and len(lines) > 1:
            body.append(f"<h2>{html.escape(lines[0].rstrip(':'))}</h2><ul>" +
                        "".join(f"<li>{html.escape(line[2:])}</li>" for line in lines[1:]) + "</ul>")
        else:
            body.append("<p>" + "<br>".join(html.escape(line) for line in lines) + "</p>")
    return _html_document(title, body)


def guide_html(text: str) -> str:
    """Render the subset produced by guide_markdown. Escape all project text; don't interpret embedded HTML."""
    def inline(line):
        def markup(match):
            tag = "strong" if match[1] else "code"
            return f"<{tag}>{match[1] or match[2]}</{tag}>"

        return re.sub(r"\*\*([^*]+)\*\*|`([^`]+)`", markup, html.escape(line))

    def cells(line):
        return [s.strip().replace(r"\|", "|") for s in re.split(r"(?<!\\)\|", line.strip()[1:-1])]

    lines = text.splitlines()
    title = "Project guide"
    if lines and lines[0].startswith("# "):
        title += ": " + lines.pop(0)[2:]
    body = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("## "):
            body.append("<h2>" + inline(line[3:]) + "</h2>")
        elif line.startswith("- "):
            body.append("<ul>")
            while i < len(lines) and lines[i].startswith("- "):
                body.append("<li>" + inline(lines[i][2:]) + "</li>")
                i += 1
            body.append("</ul>")
            continue
        elif (i + 1 < len(lines) and line.startswith("|") and line.endswith("|")
              and re.fullmatch(r"\|(?:\s*:?-{3,}:?\s*\|)+", lines[i + 1])):
            header = cells(line)
            body.append('<div style="overflow:auto" tabindex="0"><table><thead><tr>' +
                        "".join('<th scope="col">' + inline(v) + "</th>" for v in header) + "</tr></thead><tbody>")
            i += 2
            while i < len(lines) and lines[i].startswith("|") and lines[i].endswith("|"):
                body.append("<tr>" + "".join("<td>" + inline(v) + "</td>" for v in cells(lines[i])) + "</tr>")
                i += 1
            body.append("</tbody></table></div>")
            continue
        elif line.strip():
            body.append("<p>" + inline(line) + "</p>")
        i += 1
    return _html_document(title, body, "body{overflow-wrap:anywhere}table{border-collapse:collapse}"
                          "th,td{text-align:left;padding:6px 10px;border-bottom:1px solid #8888;min-width:8ch}")


def _html_document(title: str, body: list[str], style: str = "") -> str:
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title><style>body{{font:16px/1.55 system-ui,sans-serif;max-width:720px;margin:40px auto;padding:0 20px;color:#16201c}}
h1{{font-size:26px}}h2{{font-size:17px;margin-top:24px}}li{{margin:4px 0}}{style}@media (prefers-color-scheme:dark){{body{{background:#101412;color:#e5ebe7}}}}</style>
<h1>{html.escape(title)}</h1>{''.join(body)}</html>"""


def export_feature(store: Store, key: str, version: int | None) -> str:
    feature = store.feature(key)
    from .statements import _version
    blocks = _version(store, feature.key, "spec", version).blocks() if version else feature.reqs()
    lines = [feature.doc.meta.get("summary", "")]
    for b in blocks:
        if b.get("agreement") == "dropped":
            continue
        lines.append(f"\n{b.id} · {b.title}")
        lines += [f"- {i}. {s}" for i, s in enumerate(b.items("check"), 1)]
    qs = [q for q in feature.questions() if q.get("status") == "open"]
    if qs:
        lines.append("\nQuestions:")
        lines += [f"- {q.title}" for q in qs]
    title = f"{feature.title}" + (f", version {version}" if version else ", what it should do")
    return to_html(title, "\n".join(lines))


def guide_markdown(store: Store) -> str:
    p = store.project_doc
    engine = Engine(store)
    lines = [f"# {p.meta.get('name')}", "", p.meta.get("summary", "")]
    live = live_line(engine)
    if live:
        lines += ["", live]
    for section in ("What it needs to run", "How to run it", "Going live", "If something breaks", "Accounts and costs"):
        text = p.section(section)
        if text:
            lines += ["", f"## {section}", "", text]
    if store.parts:
        from .mapping import LAYERS, layer_of
        order = list(LAYERS)  # the map's lanes, top to bottom, then what sits behind the scenes
        top = sorted((d for d in store.parts if not d.meta.get("parent")),
                     key=lambda d: order.index(layer_of(d.meta)) if layer_of(d.meta) in order else len(order))
        lines += ["", "## How it fits together", ""] + [f"- **{d.meta.get('title')}**: {d.meta.get('summary', '')}"
                                                       for d in top]
    if store.features:
        lines += ["", "## Features", ""]
        for f in store.features:
            chip, _ = feature_chip(f, [engine.status(f, r) for r in f.reqs() if r.get("agreement") != "dropped"])
            lines.append(f"- **{f.title}**: {chip}")
    accepted = [d for d in store.decisions if d.meta.get("status") == "accepted"]
    rules = [b for b in store.prefs() if b.get("status") == "adopted"]
    if accepted or rules:
        lines += ["", "## Things to know", ""] + [f"- {d.meta.get('title')}{_no_reason(d)}: {d.meta.get('summary', '')}" for d in accepted[:8]]
        lines += [f"- {b.title}" for b in rules]
    words = p.section("Words we use")
    if words:
        lines += ["", "## Words we use", "", words]
    adoption = store.adoption()
    if adoption:
        health = [b for b in adoption.blocks() if b.id.startswith("HEALTH-")]
        if health:
            lines += ["", "## Health", ""] + [f"- {b.title} ({b.get('state', 'open')})" for b in health]
    lines += ["", "## Working on this project without LAE", "",
              "The records in `.lae/` are plain Markdown and JSON. Write a log entry in `.lae/log/` for each change, "
              "and keep requirements in each feature's `feature.md`; nothing else is required."]
    return "\n".join(lines) + "\n"


def short_command() -> str:
    """How the agent should call LAE: plain `lae` when it is on the PATH (Gate B m11: the full path in the digest led
    agents to keep it in a shell variable, which the coding app's permission rule can't match, so it asked each time)."""
    import shutil
    from .init import lae_command
    return "lae" if shutil.which("lae") else lae_command() + " (call it as written, never through a shell variable)"


def digest(store: Store, host: str = "", session: str = "") -> str:
    """What every session starts with (harness.md §3), within the character budget."""
    from .store import RECORDS_MODE
    settings = store.settings
    records_only = settings.get("workspace_mode") == RECORDS_MODE
    budget = settings["recording"]["digest_max_chars"]
    p = store.project_doc.meta
    mode = settings["recording"]["mode"]
    engine = Engine(store)
    lines = [f"LAE · {p.get('name')}: {p.get('summary') or '(no summary yet)'}",
             f"This session: {host}:{session}   Recording: {mode}   LAE command: {short_command()}" if session else
             f"Recording: {mode}   LAE command: {short_command()}"]
    if mode == "paused":
        lines.append("Recording paused: don't write records unless the owner asks.")
    live = live_line(engine)
    if live:
        lines.append(live + ".")
    requests = [d for d in store.inbox if d.meta.get("status") == "open"]
    if requests:
        shown = "; ".join(f"{d.meta.get('title')} ({d.meta['id']}" + (f", screenshot {d.meta['image']}" if d.meta.get("image") else "")
                          + ")" for d in requests[:4])
        more = f"; and {len(requests) - 4} more (lae inbox list)" if len(requests) > 4 else ""
        suffix = "" if records_only else "  → Handle these first, then `lae inbox done <id>`."
        lines.append(f"From the owner (waiting for agent): {shown}{more}{suffix}")
        if not records_only and any(d.meta.get("request") == "incident" for d in requests):
            lines.append(incident_first_step(engine))
    results = engine.all()
    building = []
    for f in store.features:
        if f.stage == "building":
            mine = [results[r.id] for r in f.reqs()]
            line = f"{f.title} {sum(r.key in WORKING for r in mine)}/{len(mine)} working"
            plan = f.plan()
            if plan:
                done = {sid for d in store.log if d.meta.get("outcome") in ("done", "partial", "no-code-change")
                        for sid in (d.meta.get("steps") or [])}
                todo = [b.id for b in plan.blocks("Steps") if b.id not in done and not str(b.get("status") or "").startswith("skipped")]
                if todo:
                    line += f" · step {todo[0]} next"
            building.append(line)
    if building:
        lines.append("Building: " + "; ".join(building[:3]) + (f"; and {len(building) - 3} more" if len(building) > 3 else ""))
    ideas = [f.title for f in store.features if f.stage == "idea"]
    if ideas:
        lines.append(("Saved ideas: " if records_only else "Ideas to draft (lae-draft): ") + "; ".join(f'"{t}"' for t in ideas[:3]))
    sessions = read_jsonl(store.p.local / "sessions.jsonl")
    pending = pending_sessions(sessions, store)
    from . import coverage
    cov = coverage.report(store)
    unrecorded = []
    open_sessions = cov["conversations"]["open"]
    if open_sessions:
        crashed = sum(1 for s in pending if s.get("unexpected"))
        hosts = sorted({s.get("host") for s in open_sessions if s.get("host")})
        unrecorded.append(plural(len(open_sessions), "earlier session") + (f" ({crashed} ended unexpectedly)" if crashed else "")
                          + (f" ({', '.join(hosts)})" if len(hosts) > 1 else ""))
    if cov["commits"]["not_written_up"]:
        unrecorded.append(f"{plural(len(cov['commits']['not_written_up']), 'change')} made outside LAE")
    # An open incident is the owner's report, not work a session left: the inbox line says it (lae-record, incidents).
    unfinished = [f'{d.meta["id"]} "{d.meta.get("title")}"' for d in store.log
                  if d.meta.get("outcome") == "in-progress" and "incident" not in (d.meta.get("type") or [])
                  and f"{host}:{session}" not in (d.meta.get("sessions") or [])]
    if unfinished or cov["unsaved"]:
        what = (["in progress " + ", ".join(unfinished[:3]) + (f" and {len(unfinished) - 3} more" if len(unfinished) > 3 else "")]
                if unfinished else []) + \
               ([f"unsaved changes to {', '.join(cov['unsaved'][:4])}" + (" …" if len(cov["unsaved"]) > 4 else "")]
                if cov["unsaved"] else [])
        suffix = "." if records_only else (". Look at it before new work (a session may have been cut off): "
                                            "finish and checkpoint it, or ask the owner.")
        lines.append("Unfinished: " + "; ".join(what) + suffix)
    if unrecorded:
        suffix = " (`lae coverage`)." if records_only else (". Write them up at the next natural handoff, "
                                                          "after the owner's request (`lae coverage` lists each one).")
        lines.append("Not written up: " + "; ".join(unrecorded) + suffix)
    problems = [rid for rid, r in results.items() if r.key in ("problem", "failing")]
    if problems:
        lines.append(f"Problems: {', '.join(problems[:5])}" + (f" and {len(problems) - 5} more" if len(problems) > 5 else "")
                     + " (`lae show <id>`).")
    stale_reqs = [rid for rid, r in results.items() if r.key in ("stale", "recheck")]
    if stale_reqs:
        lines.append(f"Needs re-check: {', '.join(stale_reqs[:5])}" + (f" and {len(stale_reqs) - 5} more" if len(stale_reqs) > 5 else "")
                     + " (`lae verify --recheck --affected`).")
    from . import mapping, playbook
    proposals = [d for d in playbook.proposals(store) if d.meta.get("status") == "open"]
    if proposals:
        lines.append(f"Playbook: {plural(len(proposals), 'update')} proposed, waiting for the owner.")
    stale_map = mapping.stale(store)
    if stale_map:
        lines.append("May be out of date: map " + ", ".join(f'"{d.meta.get("title")}"' for d, _ in stale_map[:3])
                     + (f" and {len(stale_map) - 3} more" if len(stale_map) > 3 else "") + " (`lae map status`).")
    acks = unacknowledged(store)
    if acks:
        lines.append(f"The owner hasn't checked {plural(len(acks), 'statement')} you recorded for them; they'll see them in the app.")
    no_reason = [d for d in store.decisions if (d.meta.get("reason") or {}).get("origin") == "unknown"]
    if no_reason:
        lines.append(f"Decisions with no reason: {len(no_reason)}.")
    rules = [b for b in store.prefs() if b.get("status") == "adopted" and (b.get("scope") in (None, "", "project") or settings["digest"]["rules"] != "project")]
    if rules:
        lines.append("Follow: " + "; ".join(b.title for b in rules[:6]) + (f"; and {len(rules) - 6} more (lae list prefs)" if len(rules) > 6 else ""))
    ended = [s for s in sessions if s.get("event") == "ended"]
    if ended:
        last = ids.parse_time(ended[-1]["time"])
        gap = (datetime.now(last.tzinfo) - last).days
        if gap >= 21 and not records_only:
            lines.append(f"It's been {gap} days since the last session: offer the owner a check-up.")
    text = "\n".join(lines)
    if len(text) > budget:
        text = text[:budget - 30].rsplit("\n", 1)[0] + "\n… and more (lae status)"
    return text


def pending_sessions(sessions: list[dict], store: Store | None = None) -> list[dict]:
    """Ended sessions nobody wrote up. With the store, sessions a log entry cites count as recorded, and
    sessions whose transcript shows no file edits count as skipped (harness.md §3)."""
    from pathlib import Path
    from .sessions import edited_files
    cited = {sid for d in store.log for sid in (d.meta.get("sessions") or [])} if store else set()
    state: dict[str, dict] = {}
    for s in sessions:
        sid = s.get("session_id")
        if not sid:
            continue
        cur = state.setdefault(sid, {"session_id": sid})
        cur.update({k: v for k, v in s.items() if k != "event"})
        cur.setdefault("events", []).append(s.get("event"))
    out = []
    for s in state.values():
        # Pending when it ended after it was last written up: a resumed session can need writing up again.
        ends = [i for i, e in enumerate(s["events"]) if e == "ended"]
        handled = [i for i, e in enumerate(s["events"]) if e in ("recorded", "skipped")]
        if not ends or (handled and handled[-1] > ends[-1]):
            continue
        if f"{s.get('host')}:{s['session_id']}" in cited or s["session_id"] in cited:
            continue
        transcript = Path(s.get("transcript_path") or "")
        if store and transcript.is_file() and not edited_files(s.get("host", ""), transcript):
            continue
        out.append(s)
    return out

