"""Plain-language views of the records: status, lists, context, trace, reports, guide and the session digest."""

from __future__ import annotations

import fnmatch
import html
from datetime import datetime

from . import ids
from .paths import LaeError, read_jsonl
from .statements import unacknowledged
from .status import WORKING, Engine, feature_chip
from .store import Store, listed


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


def waiting_plans(store: Store) -> list:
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
    qs = open_questions(store)
    mine = [(f, q) for f, q in qs if q.get("for") in ("owner", "team")]
    theirs = [(f, q) for f, q in qs if q.get("for") not in ("owner", "team")]
    needs = []
    if mine:
        needs.append(plural(len(mine), "question") + " for you")
    if theirs:
        needs.append(plural(len(theirs), "question") + " for your client")
    if waiting_plans(store):
        needs.append(plural(len(waiting_plans(store)), "plan") + " waiting for your go-ahead")
    acks = unacknowledged(store)
    if acks:
        needs.append(plural(len(acks), "statement") + " your agent recorded for you to check")
    if needs:
        lines.append("\nNeeds you: " + "; ".join(needs) + ".")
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


def context(store: Store, topic: str, max_chars: int) -> str:
    """What the agent should know before touching a file, part or record (harness.md §1)."""
    out: list[str] = []
    topic_l = topic.lower()
    parts = [p for p in store.parts if topic_l in (p.meta.get("id", "") + " " + p.meta.get("title", "")).lower()
             or any(fnmatch.fnmatch(topic, g) for g in (p.meta.get("paths") or []))]
    for p in parts:
        out.append(f"## Part: {p.meta.get('title')} ({p.meta.get('id')})\n{p.meta.get('summary', '')}\n" + p.section("Watch out for"))
    engine = Engine(store)
    for f, r in store.all_reqs():
        hay = " ".join([r.id, r.title] + r.items("paths") + r.items("parts"))
        if topic_l in hay.lower() or any(topic.endswith(path) for path in r.items("paths")) or \
                any(p.meta.get("id") in r.items("parts") for p in parts):
            out.append(f"- {r.id} {r.title} [{engine.status(f, r).label}]" + (" (must never break)" if r.get("must") else ""))
    for d in store.decisions:
        if d.meta.get("status") == "accepted" and (topic_l in d.meta.get("title", "").lower() or
                                                   any(p.meta.get("id") in (d.meta.get("parts") or []) for p in parts)):
            out.append(f"- Decision {d.meta['id']}: {d.meta.get('title')} — {d.meta.get('summary', '')}")
    rules = [b for b in store.prefs() if b.get("status") == "adopted"]
    if rules:
        out.append("Preferences and house rules: " + "; ".join(f"{b.id} {b.title}" for b in rules))
    recent = [d for d in store.log if topic_l in (d.meta.get("title", "") + " ".join(d.meta.get("parts") or [])).lower()][:5]
    for d in recent:
        out.append(f"- Work {d.meta['id']}: {d.meta.get('title')} ({d.meta.get('outcome')})")
    text = "\n".join(out) or f"Nothing in the records mentions `{topic}` yet."
    return text if len(text) <= max_chars else text[:max_chars - 40] + "\n… (more: narrow the topic)"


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
    lines = [f"Hi {name},", "", "A few quick questions:" if len(qs) > 1 else "A quick question:", ""]
    for i, (_f, q) in enumerate(qs, 1):
        lines.append(f"{i}. {q.title}")
        rec = None
        for opt in q.items("options"):
            parts = [p.strip() for p in opt.split("|")]
            lines.append(f"   - {parts[0]}" + (f": {parts[1]}" if len(parts) > 1 else ""))
            if len(parts) > 2 and parts[2] == "recommended":
                rec = parts[0]
        if rec:
            lines.append(f"   My suggestion: {rec}.")
        lines.append("")
    lines.append("Thanks!")
    return "\n".join(lines)


REPORT_SECTIONS = (("Working on the live site", "working_live"), ("Ready for the next release", "working_next"),
                   ("Being built or checked", "building"), ("Known problems, being fixed", "problems"),
                   ("Waiting for you", "waiting"))


def report_data(store: Store, since: str | None) -> dict:
    """The client update, one version for every place it's shown, copied, saved or archived (web-app.md, Progress
    report): what's working or being built in features changed since `since`, summarised one line per feature past
    15 items; every known problem, however old, because an update must never hide one; at most five questions."""
    engine = Engine(store)
    how = {"confirmed": "tried and confirmed", "stillpassing": "tried and confirmed",
           "evidence": "checked with automated tests", "reported": "reported working; not yet tried by a person"}
    out = {"live": live_line(engine), "working_live": [], "working_next": [], "building": [], "problems": [], "waiting": []}
    groups = []
    for f in store.features:
        changed = not since or any(f.slug in listed(d.meta.get("features")) and str(d.meta.get("started")) > since
                                   for d in store.log)
        g = {"feature": f, "working_live": [], "working_next": [], "building": [], "how": []}
        for r in f.reqs():
            res = engine.status(f, r)
            if res.key in ("problem", "failing"):
                out["problems"].append(r.title)
            elif not changed:
                continue
            elif res.key in WORKING:
                g["working_live" if res.detail.get("live") else "working_next"].append(f"{r.title} ({how[res.key]})")
                g["how"].append(how[res.key])
            elif res.key in ("building", "unsaved", "recheck", "stale"):
                g["building"].append(r.title)
        groups.append(g)
    if sum(len(g["working_live"]) + len(g["working_next"]) + len(g["building"]) for g in groups) > 15:
        for g in groups:
            total = len(g["feature"].reqs())
            strengths = ", ".join(f"{g['how'].count(h)} {h}" for h in dict.fromkeys(g["how"]))
            for key in ("working_live", "working_next"):
                if g[key]:
                    out[key].append(f"{g['feature'].title}: {len(g[key])} of {total} working ({strengths})")
            if g["building"]:
                out["building"].append(f"{g['feature'].title}: {plural(len(g['building']), 'item')} being built or checked")
    else:
        for g in groups:
            for key in ("working_live", "working_next", "building"):
                out[key] += g[key]
    client = [q for f, q in open_questions(store) if q.get("for") not in ("owner", "team")]
    out["waiting"] = [q.title for q in client[:5]] + ([f"and {len(client) - 5} more questions"] if len(client) > 5 else [])
    return out


def last_report_sent(store: Store) -> str | None:
    return str(store.reports[0].meta.get("sent")) if store.reports else None


def report_text(store: Store, for_client: bool, since: str | None, data: dict | None = None) -> str:
    data = data or report_data(store, since)
    client = next((p for p in store.people().values() if p.get("role") == "client"), None)
    lines = [f"Hi {client['name']}," if (for_client and client) else "Progress report", "",
             f"Here’s where {store.project_doc.meta.get('name')} stands."]
    if data["live"]:
        lines += ["", data["live"] + "."]
    for title, key in REPORT_SECTIONS:
        if data[key]:
            lines += ["", title + ":"] + [f"- {x}" for x in data[key]]
    if for_client:
        lines += ["", "Thanks!"]
    return "\n".join(lines)


def save_sent_report(store: Store, text: str, to: str, via: str) -> str:
    """Keep a sent update exactly as it went out, with the version that was live then (model.md, Progress reports)."""
    from .records import Doc
    rel = Engine(store)._live.get("live")
    rep = ids.dated("REP")
    Doc(store.lae / "reports" / f"{rep}.md", {"id": rep, "kind": "report", "sent": ids.now_iso(), "to": to, "via": via,
                                              "version": rel["version"] if rel else None}, text.splitlines()).save()
    return rep


def client_report(store: Store) -> dict:
    """What the web app shows, copies, downloads and archives as sent: the client update since the last one sent."""
    since = last_report_sent(store)
    data = report_data(store, since)
    return {"since": since, "sections": [{"title": t, "items": data[k]} for t, k in REPORT_SECTIONS if data[k]],
            "live": data["live"], "text": report_text(store, True, since, data)}


def to_html(title: str, text: str) -> str:
    body = []
    for block in text.split("\n\n"):
        lines = block.splitlines()
        if all(line.startswith("- ") for line in lines[1:]) and len(lines) > 1:
            body.append(f"<h2>{html.escape(lines[0].rstrip(':'))}</h2><ul>" +
                        "".join(f"<li>{html.escape(line[2:])}</li>" for line in lines[1:]) + "</ul>")
        else:
            body.append("<p>" + "<br>".join(html.escape(line) for line in lines) + "</p>")
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title><style>body{{font:16px/1.55 system-ui,sans-serif;max-width:720px;margin:40px auto;padding:0 20px;color:#16201c}}
h1{{font-size:26px}}h2{{font-size:17px;margin-top:24px}}li{{margin:4px 0}}@media (prefers-color-scheme:dark){{body{{background:#101412;color:#e5ebe7}}}}</style>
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
    for section in ("How to run it", "Going live", "If something breaks", "Accounts and costs"):
        text = p.section(section)
        if text:
            lines += ["", f"## {section}", "", text]
    if store.parts:
        lines += ["", "## How it fits together", ""] + [f"- **{d.meta.get('title')}**: {d.meta.get('summary', '')}"
                                                       for d in store.parts if not d.meta.get("parent")]
    if store.features:
        lines += ["", "## Features", ""]
        for f in store.features:
            chip, _ = feature_chip(f, [engine.status(f, r) for r in f.reqs() if r.get("agreement") != "dropped"])
            lines.append(f"- **{f.title}**: {chip}")
    accepted = [d for d in store.decisions if d.meta.get("status") == "accepted"]
    rules = [b for b in store.prefs() if b.get("status") == "adopted"]
    if accepted or rules:
        lines += ["", "## Things to know", ""] + [f"- {d.meta.get('title')}: {d.meta.get('summary', '')}" for d in accepted[:8]]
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


def digest(store: Store, host: str = "", session: str = "") -> str:
    """What every session starts with (harness.md §3), within the character budget."""
    from .init import lae_command
    settings = store.settings
    budget = settings["recording"]["digest_max_chars"]
    p = store.project_doc.meta
    mode = settings["recording"]["mode"]
    engine = Engine(store)
    lines = [f"LAE · {p.get('name')}: {p.get('summary') or '(no summary yet)'}",
             f"This session: {host}:{session}   Recording: {mode}   LAE command: {lae_command()}" if session else
             f"Recording: {mode}   LAE command: {lae_command()}"]
    if mode == "paused":
        lines.append("Recording paused: don't write records unless the owner asks.")
    live = live_line(engine)
    if live:
        lines.append(live + ".")
    requests = [d for d in store.inbox if d.meta.get("status") == "open"]
    if requests:
        shown = "; ".join(f"{d.meta.get('title')} ({d.meta['id']})" for d in requests[:4])
        more = f"; and {len(requests) - 4} more (lae inbox list)" if len(requests) > 4 else ""
        lines.append(f"From the owner (waiting for agent): {shown}{more}  → Handle these first, then `lae inbox done <id>`.")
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
        lines.append("Ideas to draft (lae-draft): " + "; ".join(f'"{t}"' for t in ideas[:3]))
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
    if unrecorded:
        lines.append("Not written up: " + "; ".join(unrecorded) + ". Write them up at the next natural handoff, "
                     "after the owner's request (`lae coverage` lists each one).")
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
        if gap >= 21:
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

