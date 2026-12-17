"""The web app's one state document (D33): every record, shaped for the page, with statuses computed here."""

from __future__ import annotations

import difflib
import re
from datetime import datetime
from urllib.parse import quote

from .. import gitops, ids
from ..paths import LaeError, git_snapshot, read_json, read_jsonl
from ..records import Block, Doc, outside_fences, unquote_all
from ..status import Engine, parse_confirmation
from ..store import Store, is_client, listed
from .measurements import measurements

TYPE_LABELS = {"feature": "New feature", "quality-of-life": "Improvement", "bug-fix": "Bug fix", "performance": "Speed",
               "refactor": "Tidy-up", "migration": "Data change", "research": "Research", "experiment": "Experiment",
               "incident": "Incident", "security": "Security", "operations": "Setup & operations",
               "docs-and-tests": "Docs and tests", "data-ml": "Data and models", "release": "Release", "undo": "Undo"}
HOSTS = {"claude-code": "Claude Code", "codex": "Codex", "cursor": "Cursor", "antigravity": "Antigravity"}


def local(value) -> str | None:
    """Times as local wall-clock ISO without offset, so the page can sort them as strings."""
    if not value:
        return None
    t = ids.parse_time(str(value))
    return t.astimezone().strftime("%Y-%m-%dT%H:%M")


def exact(value) -> str | None:
    """A time to the second, with its offset: "Since you last looked" compares these with the owner's last visit."""
    return ids.parse_time(str(value)).astimezone().isoformat(timespec="seconds") if value else None


def short(value) -> str:
    if not value:
        return ""
    t = ids.parse_time(str(value)).astimezone()
    return f"{t.day} {t:%b}" + ("" if t.year == datetime.now().year else f" {t.year}")


def short_name(name: str) -> str:
    """The name to use in running text: the first name, or the whole name when it starts with a title."""
    first = name.split(" ")[0]
    return name if first.endswith(".") or first.lower() in ("dr", "prof", "mr", "mrs", "ms") else first


def rev(path) -> str:
    """What the owner saw: actions that agree, approve or answer send it back, and are refused if it changed."""
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def first(text: str) -> str:
    """The first paragraph of a section, as plain text."""
    return text.strip().split("\n\n", 1)[0].strip() if text else ""


def bullets(text: str) -> list[str]:
    """A section's items: its bullet or numbered lines, or, written as prose, each of its paragraphs (all of them:
    the page showed only the first, and lost what the owner most needed to read)."""
    items = [re.sub(r"^(\s*[-*]|\s*\d+\.)\s+", "", line).strip() for line in text.splitlines()
             if re.match(r"^\s*([-*]|\d+\.)\s+", line)]
    return items or [" ".join(p.split()) for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]


class People:
    def __init__(self, store: Store):
        from ..statements import unacknowledged
        self.people = store.people()
        self.client = next((pid for pid, p in self.people.items() if is_client(p)), None)
        self.acks = unacknowledged(store)
        # Statements the owner hasn't checked yet, by what they're about (`ORD-1@<time>`, `ORD:spec:2`, `ORD-Q1`).
        self.unchecked = {a["ref"] for a in self.acks}

    def who(self, slug: str | None) -> str:
        """`you`, `client` or a name: the words the page uses for a person."""
        if not slug or slug == "owner" or (self.people.get(slug) or {}).get("role") == "builder":
            return "you"
        if slug == self.client:
            return "client"
        return (self.people.get(slug) or {}).get("name", slug)

    def name(self, slug: str | None) -> str:
        if not slug or slug == "owner":
            return "you"
        return short_name((self.people.get(slug) or {}).get("name", slug))


def source_of(block: Block, people: People) -> dict:
    src = block.get("source") or "agent"
    quoted = unquote_all(src)
    quote = quoted[0] if quoted else ""
    who = src.rsplit(" ", 1)[-1] if quoted else ""
    kind = src.split(" ", 1)[0]
    if kind == "note":
        return {"note": src.split(" ")[1], "quote": quote, "who": people.name(who).capitalize() if who != "owner" else "You"}
    if kind == "chat":
        return {"chat": f"{people.name(who).capitalize() if who != 'owner' else 'You'}, in a chat", "quote": quote}
    if kind in ("code", "git", "doc"):
        return {"chat": {"code": "Read in the code", "git": "From project history", "doc": "From your docs"}[kind], "quote": ""}
    return {"agent": True}


def confirmation(block: Block, people: People) -> tuple[dict | None, dict | None]:
    """The latest standing confirmation and the latest retracted one, shaped for the page."""
    parsed = [c for c in (parse_confirmation(x) for x in block.items("confirmations")) if c]
    live = [c for c in parsed if not c.retracted]
    gone = [c for c in parsed if c.retracted]

    def shape(c) -> dict:
        out = {"date": local(c.raw_time), "raw": c.raw_time, "by": people.who(c.person), "person": c.person, "via": c.via,
               "on": c.on, "seen": f"{block.id}@{c.raw_time}" not in people.unchecked, "image": c.image}
        if c.works:
            out["note"] = c.note
        else:
            out["problem"] = c.note or "Something's wrong"
        if c.recorded:
            out["recorded"] = "the web app" if c.recorded == "web-app" else f"a chat, {short(c.raw_time)}"
            out["session"] = c.recorded
            out["quote"] = c.quote
        return out
    return (shape(live[-1]) if live else None), (shape(gone[-1]) if gone else None)


def file_owners(store: Store) -> dict[str, str]:
    """Each tracked file's part, the most specific one claiming it (mapping.owners), worked out once per state."""
    from ..mapping import file_owner
    return file_owner(store)


def implemented_in(store: Store, block: Block) -> list[str]:
    """The parts whose files a requirement's `paths:` name: what implements it, by the most specific owner, so a
    broad part (startup, shared settings) never stands in for the part that does the work."""
    owner = file_owners(store)
    return list(dict.fromkeys(owner[p] for p in block.items("paths") if p in owner))


def requirement(store: Store, feature, block: Block, people: People, result) -> dict:
    confirmed, retracted = confirmation(block, people)
    changed = next((h.split(" ")[0] for h in reversed(block.items("history")) if " changed" in h), None)
    detail = result.detail
    receipt = detail.get("recheck") or detail.get("receipt")
    out = {"id": block.id, "text": block.title, "agreement": block.get("agreement") or "draft",
           "priority": block.get("priority") or "must", "paths": block.items("paths"), "src": source_of(block, people),
           "check": block.items("check"), "confirmed": confirmed, "retracted": retracted, "status": result.key,
           "changed": local(changed), "must": block.get("must") == "true", "parts": block.items("parts"),
           "inParts": implemented_in(store, block),
           "live": detail.get("live")}
    if receipt:
        from ..verify import output_of
        output = output_of(store, receipt["id"]) or ""
        out["proof"] = {"id": receipt["id"], "plain": receipt.get("summary"), "date": local(receipt.get("started")),
                        "on": receipt.get("on"), "steps": (receipt.get("covers", {}).get(block.id) or {}).get("steps") or [],
                        "command": receipt.get("command"), "exit": receipt.get("exit"), "recheck": bool(detail.get("recheck")),
                        "out": output[-4000:] or None}
    out["basis"] = "person" if detail.get("confirmation") else "check" if detail.get("log") else None
    if detail.get("later"):
        out["later"] = [{"sha": c.sha[:7], "subject": c.subject, "date": local(c.time.isoformat())} for c in detail["later"][:5]]
    return out


def question(block: Block, people: People) -> dict:
    options = []
    for item in block.items("options"):
        parts = [p.strip() for p in item.split("|")]
        options.append({"v": parts[0], "c": parts[1] if len(parts) > 1 else "", "rec": "recommended" in parts[2:]})
    asked = (block.get("asked") or "").split(" ")[0]
    answered = block.get("answered") or ""
    return {"id": block.id, "for": people.who(block.get("for")) if block.get("for") != "team" else "team",
            "forSlug": block.get("for"), "status": block.get("status") or "open", "asked": local(asked) if asked else None,
            "text": block.title, "affects": block.items("affects"), "options": options, "answer": block.get("answer") or None,
            "via": (answered.split(" via ")[1].split(" ")[0] if " via " in answered else None),
            # Who answered: a client's question the owner answered for them is theirs, not the client's (Gate B).
            "by": answered.split(" ")[1] if answered.count(" ") >= 1 else None}


def standing(every: list[Doc]) -> list[Doc]:
    """The versions that still count: a withdrawn version's file stays, marked withdrawn (model.md §7.1)."""
    return [v for v in every if not v.meta.get("withdrawn")]


def next_version(every: list[Doc]) -> int:
    """The number the next approval or agreement gets: `lae freeze` counts withdrawn versions too."""
    return every[-1].meta["version"] + 1 if every else 1


def withdrawable(store: Store, key: str, kind: str, vs: list[Doc]) -> int | None:
    """The latest standing version, while the owner can still withdraw it: until the agent acts on it (W1)."""
    from ..statements import acted_on
    return vs[-1].meta["version"] if vs and not acted_on(store, key, kind, vs[-1]) else None


def versions_of(store: Store, feature, people: People, vs: list[Doc]) -> list[dict]:
    from ..statements import diff
    out = []
    for i, v in enumerate(vs):
        changes = []
        if i:
            for line in diff(store, feature.key, "spec", vs[i - 1].meta["version"], v.meta["version"]):
                m = re.match(r"~ (\S+): “(.*)” → “(.*)”$", line)
                if m:
                    changes.append({"id": m.group(1), "from": m.group(2), "to": m.group(3)})
        n = sum(1 for line in v.lines if line.startswith("### "))
        out.append({"v": v.meta["version"], "date": short(v.meta.get("frozen_at")), "iso": local(v.meta.get("frozen_at")),
                    "by": people.name(v.meta.get("frozen_by")).capitalize() if v.meta.get("frozen_by") != "owner" else "you",
                    "recorded": f"{v.meta.get('via')}, {short(v.meta.get('frozen_at'))}" if v.meta.get("recorded") else None,
                    "seen": f"{feature.key}:spec:{v.meta['version']}" not in people.unchecked,
                    "note": f"{len(changes)} changed" if changes else f"{n} requirement{'' if n == 1 else 's'}", "changes": changes if i else None,
                    "agreedNow": []})
    return list(reversed(out))


class Baseline:
    """Where LAE's own records begin in an adopted project (adoption.md step 10): what was learned up to that point
    describes work that already existed, so it is shown as built and reviewed as "what LAE learned", never put to the
    owner as a proposal to agree or approve."""

    def __init__(self, store: Store):
        self.adopted = store.adoption() is not None
        from ..work import checkpoints
        base = next((c for c in reversed(checkpoints(store)) if c.trailers("LAE-Adopt")), None) if self.adopted else None
        self.sha = base.sha if base else None
        self.when = local(base.time.isoformat()) if base else None
        self.time = base.time if base else None
        logs = set(base.trailers("LAE-Log")) if base else set()
        # Requirements the adoption entry or a history entry delivers: behaviour that was there before LAE.
        self.reqs = {rid for d in store.log if d.meta.get("origin") == "history" or d.meta["id"] in logs
                     for rid in d.meta.get("delivers") or []}
        flows = [store.p.rel(d.path) for d in store.flows]
        self._flow_blobs = (gitops.blobs(store.p.root, flows, at=self.sha), gitops.blobs(store.p.root, flows)) if self.sha else None

    def before(self, created) -> bool:
        """Whether a record was written while LAE learned the project: before the baseline, or during adoption."""
        if not self.adopted or not created:
            return False
        return self.time is None or ids.parse_time(str(created)) <= self.time

    def flow(self, doc: Doc, rel: str) -> bool:
        """A flow describes how the existing code works while adoption is still writing it, or when it is unchanged
        since the baseline. A later edit is a proposed change and needs approval like any other."""
        if not self.adopted:
            return False
        if not self.sha:
            return True
        at_base, now = self._flow_blobs
        return at_base.get(rel) is not None and at_base.get(rel) == now.get(rel)


def feature_state(store: Store, feature, people: People, baseline: Baseline, statuses: list[tuple[Block, object]]) -> dict:
    """`statuses`: each requirement with its status, worked out once per build."""
    doc = feature.doc
    current = [(b, res) for b, res in statuses if b.get("agreement") != "dropped"]
    reqs = [requirement(store, feature, b, people, res) for b, res in current]
    for r in reqs:
        # A description of existing behaviour, not yet confirmed by the owner: not a proposal waiting for agreement.
        if r["agreement"] == "draft" and r["id"] in baseline.reqs:
            r["agreement"] = "learned"
    drafts = [r for r in reqs if r["agreement"] in ("draft", "changed")]
    learned = [r for r in reqs if r["agreement"] == "learned"]
    # The same calculation as `lae status` (model.md §6): Done needs a person's confirmation, not only tests.
    from ..status import feature_chip
    results = [res for _b, res in current]
    chip = feature_chip(feature, results)[0]
    # Once every requirement is built, the feature is built whatever its stage says (an adopted project's features
    # stay `defining`): a problem report or a failing check is shown on the requirement, never as "Agreeing".
    built = bool(results) and not any(r.key in ("building", "planned", "notstarted", "undone") for r in results)
    status = ("done" if chip == "Done" else "partly" if chip.startswith("Built · ") and chip.endswith("more to build")
              else "built" if built and feature.stage not in ("building", "paused", "dropped")
              else "agreed" if chip == "Agreed" else "planned" if chip == "Approved · not started" else feature.stage)
    every = feature.versions("spec")
    agreed = standing(every)
    return {"slug": feature.slug, "key": feature.key, "title": feature.title, "status": status, "rev": rev(doc.path),
            "summary": doc.meta.get("summary") or "", "why": first(doc.section("Why")) or None,
            "usage": bullets(doc.section("How people will use it")), "notIncluded": bullets(doc.section("Not included")),
            "versions": versions_of(store, feature, people, agreed), "nextVersion": next_version(every),
            "justAgreed": withdrawable(store, feature.key, "spec", agreed),
            "draftChanges": (f"{len(drafts)} requirement{'s' if len(drafts) != 1 else ''} not agreed yet") if drafts and status != "idea" else None,
            "learned": len(learned), "learnedSince": baseline.when,
            "reqs": reqs, "questions": [question(q, people) for q in feature.questions()]}


_WAITING: dict[tuple, str | None] = {}


def waiting_since(store: Store, engine: Engine, doc: Doc, approved: Doc | None) -> str | None:
    """When a plan started waiting for the owner. Not when it was created: `lae new plan` leaves an empty template,
    which can't be approved until the agent fills it in, maybe days later. Git shows the versions since which it has
    been complete (and not its approved version); it was ready by the oldest of those commits, or by its last change
    if that came first (the file is often committed later, with other records), and not before the last version that
    wasn't ready."""
    rel = store.p.rel(doc.path)
    stat = doc.path.stat()
    key = (rel, engine.commits[0].sha if engine.commits else "", stat.st_mtime_ns, stat.st_size, approved and approved.path.name)
    if key not in _WAITING:
        from ..records import parse
        from ..statements import plan_gaps
        since = not_ready = None
        for c in (c for c in engine.commits if rel in c.files):  # newest first
            text = gitops.git(store.p.root, "show", f"{c.sha}:{rel}", check=False)
            try:
                then = parse(doc.path, text) if text else None
            except LaeError:
                then = None
            if not then or plan_gaps(then) or (approved and then.lines == approved.lines):
                not_ready = c.time
                break
            since = c.time
        changed = datetime.fromtimestamp(stat.st_mtime).astimezone()
        since = min(since, changed) if since else changed
        if not_ready and since < not_ready:
            since = not_ready
        if len(_WAITING) > 256:
            _WAITING.clear()
        _WAITING[key] = exact(since.isoformat())
    return _WAITING[key]


def plan_state(store: Store, engine: Engine, doc: Doc, people: People) -> dict:
    from ..statements import plan_gaps, versions
    key = doc.meta.get("key")
    scope = doc.meta.get("scope") or "feature"
    feature = next((f for f in store.features if f.key == key), None) if scope == "feature" else None
    every = versions(store, key, "plan")
    vs = standing(every)
    current = vs[-1] if vs else None
    approved_now = current and current.lines == doc.lines
    done_steps = {s for d in store.log for s in (d.meta.get("steps") or []) if d.meta.get("outcome") != "in-progress"}
    doing = {s for d in store.log for s in (d.meta.get("steps") or []) if d.meta.get("outcome") == "in-progress"}

    def steps_of(d: Doc) -> list[dict]:
        return [{"id": b.id, "title": b.title, "covers": b.items("covers"), "size": b.get("size"),
                 "skipped": str(b.get("status") or "").startswith("skipped"),
                 "state": "doing" if b.id in doing else "done" if b.id in done_steps else "todo"} for b in d.blocks("Steps")]
    steps = steps_of(doc)
    cost = first(doc.section("Cost"))
    missing = plan_gaps(doc)
    status = "approved" if approved_now else "drafting" if missing else "waiting"
    # A waiting plan counts from when it became ready to approve, for its wait and for "Since you last looked".
    drafted = waiting_since(store, engine, doc, current) if status == "waiting" else exact(doc.meta.get("created"))
    out = {"key": key, "feature": feature.slug if feature else None, "title": doc.meta.get("title"), "rev": rev(doc.path),
           "status": status, "missing": missing, "version": current.meta["version"] if current else 0,
           "next": next_version(every), "justApproved": withdrawable(store, key, "plan", vs),
           "approved": f"{short(current.meta.get('frozen_at'))} by {people.name(current.meta.get('frozen_by'))}" if current else None,
           "drafted": short(drafted), "draftedAt": local(drafted), "readyAt": drafted,
           "summary": doc.meta.get("summary") or first(doc.section("In short")), "inShort": doc.section("In short").strip() or None,
           "users": bullets(doc.section("What will change for users")), "cost": cost or None,
           # The whole first line: cutting at the first full stop turned "plus 1.5 % per order" into "plus 1".
           "costShort": doc.meta.get("cost_short") or (re.sub(r"^(?:[-*]|\d+\.)\s+", "", cost.splitlines()[0]) if cost else None),
           "steps": steps,
           "decisions": [d.meta["id"] for d in store.decisions if key in (d.meta.get("plans") or [])] +
                        re.findall(r"DEC-\d{6}-[0-9A-Z]{4}", doc.section("Decisions in this plan")),
           "risks": bullets(doc.section("Risks")),
           # Changes the owner asked for that the agent hasn't taken up yet.
           "asked": ["\n".join(d.lines).strip() for d in store.inbox if d.meta.get("status") == "open"
                     and d.meta.get("request") == "plan-changes" and d.meta.get("ref") == key]}
    if current and not approved_now:
        out["changedSince"] = current.meta["version"]
        # What the owner approved is what's being built while the change is written, so its progress is what counts.
        out["approvedSteps"] = steps_of(current)
    if scope != "feature":
        out["system"] = True
        out["scope"] = (doc.meta.get("parts") or ["Whole project"])[0] if scope == "part" else "Whole project"
        out["comp"] = (doc.meta.get("parts") or [None])[0]
        out["goals"] = [{"id": b.id, "title": b.title, "check": b.items("check")} for b in doc.blocks("Goals")]
    return out


# The paragraph under "How it was checked" that says what wasn't (lae-record log.md asks for "Not checked: …"; agents
# also write "**Not checked:**", "Wasn't checked yet", "Didn't check …"). The rest of the line is what wasn't checked.
NOT_CHECKED = re.compile(r"^[*_]*(?:not\s+(?:yet\s+)?(?:checked|tried)|(?:wasn['’]t|was not)\s+(?:yet\s+)?(?:checked|tried)|"
                         r"(?:didn['’]t|did not)\s+(?:yet\s+)?(?:check|try))(?:\s+yet)?[*_]*\s*[:.,—-]?[*_]*\s*", re.I)


def known_feature(meta: dict, slugs: dict[str, str]) -> str | None:
    """The first of a record's `features:` that names a feature, by folder name or key, as its folder name; `lae
    check` reports the others."""
    return next((slugs[ref] for ref in listed(meta.get("features")) if ref in slugs), None)


DOC_FILE = re.compile(r"(?:^|/)(?:docs?|adr)/|\.(?:md|rst|txt|adoc)$", re.I)


def reason_source(why: str) -> tuple[str | None, str | None]:
    """A reason that opens with where it came from ("`docs/history.md`: the shop outgrew…", "docs/history.md - …"):
    the reason alone, capitalised, and that source as `doc <path>` or `code <path>`. A reason that names its file
    in a sentence ("`docs/history.md` describes…") keeps its words and still gives the source."""
    m = re.match(r"^`?([\w.-]+(?:/[\w.-]+)*\.\w+)`?\s*(?::|—|–|-)\s+(.+)$", why, re.S) or \
        re.match(r"^`([\w.-]+(?:/[\w.-]+)*\.\w+)`(\s+\w.+)$", why, re.S)
    if not m:
        return why or None, None
    path, rest = m.group(1), m.group(2).strip()
    kind = "doc" if DOC_FILE.search(path) else "code"
    if m.re.pattern.startswith("^`(["):  # the file is the sentence's subject: keep the sentence, plain
        return f"{path} {rest}", f"{kind} {path}"
    return rest[:1].upper() + rest[1:], f"{kind} {path}"


def from_label(source) -> str | None:
    """Where a decision's reason came from, in one form: "From your docs (docs/history.md)", "Read in the code
    (shop/orders.py)", "From project history", "Said in a conversation"."""
    kind, _, where = str(source or "").partition(" ")
    label = {"doc": "From your docs", "docs": "From your docs", "code": "Read in the code", "git": "From project history",
             "history": "From project history", "chat": "Said in a conversation"}.get(kind)
    if not label:
        return None
    return f"{label} ({where.strip()})" if where.strip() and kind in ("doc", "docs", "code") else label


def decision_when(value) -> str | None:
    """Keep actual offsets for chronological display; a bare date has no invented time."""
    raw = str(value or "").strip()
    if not raw:
        return None
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
            return datetime.fromisoformat(raw).date().isoformat()
        return ids.parse_time(raw).isoformat(timespec="seconds")
    except (ValueError, OverflowError):
        return None


def decision_state(doc: Doc, people: People, baseline: Baseline, slugs: set[str], inbox: list[Doc]) -> dict:
    m = doc.meta
    reason = m.get("reason") if isinstance(m.get("reason"), dict) else {"origin": "given", "text": str(m.get("reason") or "")}
    origin = reason.get("origin", "unknown")
    stated = None
    if origin not in ("given", "added-later", "agent-draft", "unknown", "study"):
        # A reason written where its origin belongs (as `lae check` reports): show it as the reason given.
        origin, stated = "given", origin
    learned = m.get("learned_from")
    when = decision_when(m.get("decided_at") or m.get("created"))
    # A proposed decision is nobody's yet (model.md §9): it is the agent's recommendation, waiting for the owner.
    by = "proposed" if m.get("status") == "proposed" else m.get("decided_by") or "agent"
    if by == "agent" and baseline.before(decision_when(m.get("created") or m.get("decided_at"))):
        by = "found"
    who = by if by in ("agent", "found", "proposed", "team", "unknown") else people.who(by)
    decided = {"proposed": "Your agent recommends this", "agent": "Agent decided", "found": "Found in the code",
               "team": "The team decided", "unknown": "Who decided wasn't recorded", "you": "You decided"}.get(who) \
        or f"{short_name((people.people.get(by) or {}).get('name', by))} decided"
    if who == "found" and str(learned).startswith(("doc ", "docs ")):
        decided = "From project docs"
    elif who == "found" and str(learned).startswith(("git ", "history ")):
        decided = "From project history"
    # `withdrawn: <time> <person> "<why>"`, as `studies.withdraw_decision` writes it.
    why, source = reason_source(first(doc.section("Why")) or stated or reason.get("text") or "")
    gone = re.match(r"^(\S+)\s+(\S+)\s*(.*)$", str(m.get("withdrawn") or ""))
    why_gone = unquote_all(gone.group(3)) if gone else []
    return {"id": m["id"], "iso": (local(when) or "")[:10], "at": local(when), "date": short(when) + (", before LAE" if learned and "history" in str(learned) else ""),
            "when": when, "learned": learned, "title": m.get("title"), "by": who, "decided": decided,
            "reason": origin, "reasonBy": people.who(reason.get("by")) if origin == "study" else None,
            "withdrawn": {"date": short(gone.group(1)), "by": people.who(gone.group(2)), "why": why_gone[0] if why_gone else gone.group(3)}
            if gone and m.get("status") == "withdrawn" else None,
            "feature": known_feature(m, slugs), "comp": (m.get("parts") or [None])[0],
            "status": m.get("status") or "accepted", "summary": m.get("summary") or "", "forYou": m.get("for_you") or "",
            # A decision adopted from a study lists every option, the chosen one tagged; it is the decision itself.
            "options": [o for o in bullets(doc.section("Options we considered")) if not o.startswith(f"{m.get('title')} (chosen")],
            "why": why, "whyFrom": from_label(source or learned),
            "technical": doc.section("Technical details").strip() or None,
            "revisit": bullets(doc.section("Revisit if")), "must": bool(m.get("must")),
            "replaces": m.get("replaces") or [], "replacedBy": m.get("replaced_by") or [],
            "study": learned.split(" ", 1)[1] if learned and str(learned).startswith("study ") else None,
            # Accept sends it back, so a recommendation the agent changed since the page loaded isn't accepted unseen.
            "rev": rev(doc.path),
            # The owner's "Not this" on a recommendation, until the agent takes it up.
            "notThis": ["\n".join(d.lines).strip() for d in inbox
                        if d.meta.get("request") == "decision-not-this" and d.meta.get("ref") == m["id"]]}


def runs_plain(runs: list[dict]) -> str | None:
    """What a piece of work's test runs showed, every run counted: one run says it itself; several that all passed
    give each run's count (runs can repeat tests, so the counts aren't added up); otherwise each run's result."""
    if len(runs) < 2:
        return runs[0]["plain"] if runs else None
    if all(r["exit"] == 0 and r["tests"] and r.get("runner") and not r.get("unrun") for r in runs):
        counts = [str(r["tests"]) for r in runs]
        return f"{len(runs)} test runs passed: {', '.join(counts[:-1])} and {counts[-1]} automated tests"
    return "; ".join(r["plain"] for r in runs)


def history_text(doc: Doc) -> str:
    """Where a history entry names the commits of its work."""
    return doc.section("Technical details") + " " + str(doc.meta.get("source") or "")


def named_commits(text: str) -> list[str]:
    """The commits a history entry names: a range's end (`a1b2c3d..e4f5a6b`) or a list (`a1b2c3d, e4f5a6b`)."""
    span = re.search(r"\b[0-9a-f]{7,40}\.\.([0-9a-f]{7,40})\b", text)
    return [span.group(1)] if span else list(dict.fromkeys(re.findall(r"(?<![\w/])[0-9a-f]{7,40}(?![\w/])", text)))[:30]


def work_date(text: str, dates: dict[str, str]) -> str | None:
    """When a history entry's work was done: the newest of the commits it names, from `dates` (gitops.commit_dates,
    asked once for every entry). None when it names none git knows."""
    found = [dates[sha] for sha in named_commits(text) if sha in dates]
    return max(found, key=ids.parse_time) if found else None


_CODE_FILES: dict[str, list[str]] = {}


def code_files(commit) -> list[str]:
    """A commit's files outside `.lae/`, worked out once per commit (a commit never changes): entries that share one
    large commit filtered its whole list each time."""
    if not commit:
        return []
    if commit.sha not in _CODE_FILES:
        _CODE_FILES[commit.sha] = [f for f in commit.files if not f.startswith(".lae/")]
    return _CODE_FILES[commit.sha]


def log_state(store: Store, engine: Engine, doc: Doc, slugs: set[str], dates: dict[str, str] | None = None,
              known_decisions: set[str] | None = None) -> dict:
    m = doc.meta
    types = listed(m.get("type")) or ["feature"]
    is_incident = "incident" in types
    commit = engine.log_commit(doc) if m.get("outcome") != "in-progress" else None
    evidence, recheck = [], None
    from ..verify import output_of
    for ev in m.get("evidence") or []:
        r = store.receipt(ev)
        if not r:
            continue
        shaped = {"id": r["id"], "covers": list(r.get("covers") or {}), "command": r.get("command"), "exit": r.get("exit"),
                  "plain": r.get("summary"), "tests": r.get("tests") or 0, "steps": next(iter((r.get("covers") or {}).values()), {}).get("steps") or [],
                  "out": None if is_incident else (output_of(store, r["id"]) or None), "on": r.get("on"), "runner": r.get("runner")}
        if r.get("unrun"):
            shaped["unrun"] = True
        if r.get("recheck"):
            recheck = shaped
        else:
            evidence.append(shaped)
    paragraphs = [p.strip() for p in doc.section("How it was checked").split("\n\n") if p.strip()]
    not_checked = next((p for p in paragraphs if NOT_CHECKED.match(p)), None)
    # Automated results come from the receipts; "how" is what the agent checked by hand.
    how = "\n\n".join(p for p in paragraphs if p != not_checked and "automated test" not in p.lower())
    started = m.get("started")
    if m.get("origin") == "history":
        not_checked = None  # history is never counted as checked; the row says it's from before LAE
        if dates is None:
            dates = gitops.commit_dates(store.p.root, named_commits(history_text(doc)))
        started = work_date(history_text(doc), dates) or started
    out = {"id": m["id"], "date": local(started), "at": exact(started), "title": m.get("title"),
           "type": ", ".join(TYPE_LABELS.get(t, t.removeprefix("x-").replace("-", " ").capitalize()) for t in types),
           "status": m.get("outcome"), "feature": known_feature(m, slugs) if len(listed(m.get("features"))) < 2 else None,
           "delivers": m.get("delivers") or [],
           "checked": m.get("checked") or [], "steps": m.get("steps") or [], "evidence": evidence,
           "evidencePlain": runs_plain(evidence),
           "summary": m.get("summary") or first(doc.section("What changed")),
           "how": how or None, "notChecked": not_checked,
           "notCheckedWhat": NOT_CHECKED.sub("", not_checked, count=1).rstrip(".") if not_checked else None,
           "tryIt": doc.section("Try it yourself").strip() or None, "details": doc.section("Technical details").strip() or None,
           "followUps": doc.section("Problems and follow-ups").strip() or None,
           "checkpoint": commit.sha[:7] if commit else None, "files": code_files(commit),
           "stamped": bool(m.get("stamp")), "flow": m.get("flow"), "image": m.get("image")}
    if m.get("decisions"):
        if known_decisions is None:
            known_decisions = {d.meta["id"] for d in store.decisions}
        ids = list(dict.fromkeys(d for d in listed(m["decisions"]) if d in known_decisions))
        if ids:
            out["decisions"] = ids
    if is_incident:
        out["incident"] = incident_state(store, doc)
    if recheck:
        out["recheck"] = recheck
    if m.get("origin") == "history":
        out["origin"] = "From project history"
    if m.get("release"):
        rel = m["release"]
        out["release"] = {"where": rel.get("place"), "tag": rel.get("tag"), "verified": bool(rel.get("verified"))}
    if m.get("reverts"):
        out["reverts"] = m["reverts"]
    if used := re.match(r"^(.+)@v(\d+)$", str(m.get("workflow") or "")):
        out["workflow"] = {"id": used.group(1), "version": int(used.group(2))}
    if m["id"] in engine.reverted:
        out["undone"] = True
    return out


def incident_state(store: Store, doc: Doc) -> dict:
    m = doc.meta
    image = str(m.get("image") or "")
    report = doc.section("What happened").strip() or str(m.get("summary") or "")
    if image:
        report = report.removesuffix(f"\n\nScreenshot: .lae/attachments/{image}").rstrip()
    cause = doc.section("Why it happened").strip()
    source = doc.section("Evidence for the cause").strip()
    diagnosis = "unknown"
    if cause:
        diagnosis = "supported" if m.get("diagnosis") == "supported" and source else "suspected"
    return {"report": report, "on": m.get("on"), "by": m.get("reported_by"), "began": local(m.get("began")),
            "closed": m.get("outcome") in {"done", "no-code-change", "partial", "abandoned", "inconclusive"},
            "impact": doc.section("Who was affected and for how long").strip(), "cause": cause, "diagnosis": diagnosis,
            "source": source, "response": doc.section("What we did").strip(),
            "prevention": doc.section("How we'll stop it happening again").strip(),
            "affectedFlow": str(m.get("affected_flow") or ""), "recoveryCase": m.get("recovery_case"),
            "requirements": listed(m.get("affected_requirements")), "followUp": listed(m.get("follow_up")),
            "hasImage": bool(image and not any(c in image for c in "/\\") and ".." not in image
                             and (store.lae / "attachments" / image).is_file())}


def source_state(doc: Doc, people: People) -> dict:
    m = doc.meta
    quotes = []
    for line in doc.section("What was said").splitlines():
        q = unquote_all(line)
        if q:
            ref = re.search(r"\b([A-Z]{2,4}-\d+)\b", line)
            quotes.append({"q": q[0], "r": ref.group(1) if ref else None})
    said_by = listed(m.get("people"))
    # Whose words these are, as the page heads them: the owner's own request isn't "From the client".
    label = ("Your request" if said_by and set(said_by) <= {"owner"} else
             "From the client" if people.client and people.client in said_by else
             ("From " + ", ".join(people.name(p).capitalize() for p in said_by)) if said_by else "Note")
    return {"id": m["id"], "iso": (local(m.get("at") or m.get("created")) or "")[:10], "title": m.get("title"),
            "type": str(m.get("type") or "other").capitalize(), "date": short(m.get("at") or m.get("created")),
            "label": label, "fromOwner": bool(said_by) and set(said_by) <= {"owner"},
            "people": ", ".join(people.name(p).capitalize() for p in m.get("people") or []) or "",
            "summary": m.get("summary") or first(doc.section("Summary")), "quotes": quotes}


FILES_SHOWN = 3000  # files listed in the page's data, across all parts; the rest are only counted


def fair_shares(sizes: dict[str, int], budget: int) -> dict[str, int]:
    """How many of each part's files fit in one budget: every part the same number, or all of its own when it has
    fewer, so a small part still lists every file and the total never exceeds the budget."""
    out, left = {}, budget
    for i, (pid, n) in enumerate(sorted(sizes.items(), key=lambda kv: kv[1])):
        out[pid] = min(n, left // (len(sizes) - i))
        left -= out[pid]
    return out


# Files that test or document the project rather than run it: a part holding only these is support. (Images are
# left out: a site's pictures are part of what it does.)
SUPPORT_FILE = re.compile(r"(^|/)(tests?|__tests__|spec|specs|docs?|\.github)/|(^|/)(test_[^/]*|[^/]*_test\.[a-z]+|[^/]*\.(test|spec)\.[a-z]+"
                          r"|conftest\.py|[^/]*\.(md|rst))$", re.I)


# A part page's sections the details panel shows on their own (the summary, What people can do here, Key files) or as
# How it works and Watch out for; any other section the agent wrote shows under its own heading.
PART_SECTIONS = ("what it does", "how it works", "key files", "watch out for", "what people can do here")


def authored(part: Doc) -> list[list[str]]:
    heads = [line[3:].strip() for _, line in outside_fences(part.lines) if line.startswith("## ")]
    return [[h, part.section(h)] for h in heads if not h.lower().startswith(PART_SECTIONS) and part.section(h)]


def map_state(store: Store, unmapped: list[str]) -> tuple[dict, dict]:
    """The map's parts, for the page to lay out itself (web-app.md, How it works): connections with their labels, key
    files with what each is responsible for, and the files each part holds: each file under its one owner
    (mapping.owners), so every file is listed once. `unmapped`: the files on no part (coverage.report)."""
    from ..detect import line_group
    from ..mapping import connections, effective_paths, file_roles, files_of, is_fresh, key_files, layer_of, owners
    comps = {}
    parts = {p.meta["id"]: p for p in store.parts}
    # A part renamed with `lae map rename` keeps its old ids as aliases; older records still name it by them. An old
    # id that a part has again (made before LAE refused that) means that part, never the renamed one.
    current = {a: pid for pid, p in parts.items() for a in listed(p.meta.get("aliases")) if a not in parts}

    def named(doc: Doc) -> list[str]:
        return [current.get(x, x) for x in listed(doc.meta.get("parts"))]
    # A part's features: those whose records name it (the feature's `parts:` or a requirement's) and those whose
    # requirements' `paths:` are its files. Not a log entry's: one piece of work (the adoption baseline) can name a
    # few parts and every feature, and every part would then claim every feature.
    by_feature: dict[str, list[str]] = {}
    for f in store.features:
        for p in [*named(f.doc), *(current.get(x, x) for r in f.reqs() for x in r.items("parts")),
                  *(x for r in f.reqs() for x in implemented_in(store, r))]:
            if f.slug not in by_feature.setdefault(p, []):
                by_feature[p].append(f.slug)
    building = {p for d in store.log if d.meta.get("outcome") == "in-progress" for p in named(d)}

    def lineage(pid: str) -> list[str]:
        seen: list[str] = []
        while pid in parts and pid not in seen:  # a parent loop (`lae check` reports it) still ends
            seen.append(pid)
            pid = parts[pid].meta.get("parent")
        return seen
    owned: dict[str, list[str]] = {pid: [] for pid in parts}
    for f, pid in file_owners(store).items():
        owned[pid].append(f)
    # An area has the features of the parts inside it.
    for pid in list(by_feature):
        for up in lineage(pid)[1:]:
            by_feature.setdefault(up, [])
            by_feature[up] += [slug for slug in by_feature[pid] if slug not in by_feature[up]]
    # Every part's fingerprint hashes its files; hashing them all at once asks git once, not once per part.
    gitops.blobs(store.p.root, files_of(store, [g for p in parts.values() for g in effective_paths(store, p)]))
    # Support: a part says so (`role: support`), or everything it and the parts inside it hold is tests or docs.
    held: dict[str, list[str]] = {pid: [] for pid in parts}
    for pid, files in owned.items():
        for up in lineage(pid):
            held[up] += files
    support = {pid for pid, p in parts.items() if p.meta.get("role") == "support"
               or ((p.meta.get("role") or "internal") == "internal" and held[pid] and all(SUPPORT_FILE.search(f) for f in held[pid]))}
    keys_of = {pid: key_files(part) for pid, part in parts.items()}
    shown = {pid: sorted(files) for pid, files in owned.items()}
    if sum(len(v) for v in owned.values()) > FILES_SHOWN:
        # One budget for the whole map: first the files each part's Key files describe, then the rest.
        keyed = {pid: {k for k, _ in keys} for pid, keys in keys_of.items()}
        described = {pid: [f for f in shown[pid] if f in keyed[pid]] for pid in parts}
        rest = {pid: [f for f in shown[pid] if f not in keyed[pid]] for pid in parts}
        n_described = fair_shares({pid: len(v) for pid, v in described.items()}, FILES_SHOWN)
        n_rest = fair_shares({pid: len(v) for pid, v in rest.items()}, FILES_SHOWN - sum(n_described.values()))
        shown = {pid: sorted(described[pid][:n_described[pid]] + rest[pid][:n_rest[pid]]) for pid in parts}
    for pid, part in parts.items():
        m = part.meta
        reviewed = m.get("reviewed") or {}
        fresh = bool(is_fresh(store, part))
        keys = keys_of[pid]
        files = shown[pid]
        # What Key files say about each file, by the rule `lae map files` uses: its own line or its folder's, or none needed.
        roles = {r["path"]: r for r in file_roles(store, part, owned[pid])}
        parent = m.get("parent")
        top = lineage(pid)[-1]
        comps[pid] = {"title": m.get("title"), "parent": parent, "role": m.get("role") or "internal", "support": pid in support,
                      # Its lane in the whole-system picture (map.md, Shape): its own layer, or the layer of the part at
                      # the top it sits in.
                      "layer": layer_of(parts[top].meta),
                      "kind": {"service": f"Outside service · {m.get('service') or ''}".strip(" ·"), "planned": "Planned"}
                      .get(m.get("role"), f"Inside {parts[parent].meta.get('title')}" if parent in parts else "Part of your project"),
                      "summary": m.get("summary") or first(part.section("What it does")),
                      "features": by_feature.get(pid, []), "paths": m.get("paths") or [],
                      "deps": [[to, label] for to, label in connections(part) if to in parts and to != pid],
                      "keyFiles": [[path, role] for path, role in keys], "files": files, "fileCount": len(owned[pid]),
                      "described": sum(r["status"] == "described" for r in roles.values()),
                      # Files with nothing to describe (a package file that only re-exports, anything that isn't code):
                      # "all described" counts only the files that need a line.
                      "needNone": sum(r["status"] not in ("described", "undescribed") for r in roles.values()),
                      "covered": {f: roles[f]["by"] for f in files if roles[f].get("by")},
                      "noLine": {f: roles[f]["status"] for f in files if roles[f]["status"] not in ("described", "undescribed")},
                      "fresh": fresh,
                      "staleWhy": None if fresh else ("Never compared with the code." if not reviewed.get("fingerprint")
                                                      else "The code changed since this page was last reviewed."),
                      "planned": m.get("role") == "planned", "building": pid in building,
                      "canDo": part.section("What people can do here").strip() or None,
                      # Each line with who starts it (detect.GROUPS): command, job or script; None when the words don't say.
                      "canDoLines": [{"text": re.sub(r"^\s*[-*]\s+", "", line).strip(), "group": line_group(line)}
                                     for line in part.section("What people can do here").splitlines()
                                     if line.lstrip().startswith(("- ", "* "))],
                      "does": part.section("What it does").strip() or None,
                      "details": part.section("How it works").strip() or None, "watch": part.section("Watch out for").strip() or None,
                      "more": authored(part)}
    return comps, {"unmapped": unmapped[:500], "unmappedN": len(unmapped)}


# A file path in brackets ("(shop/orders.py)") is technical detail; other asides are part of the sentence.
TECH_ASIDE = re.compile(r"\s*\(([^()]*/[^()]*)\)")


def flow_drawing(doc: Doc) -> dict:
    """What the page shows of a flow page or one of its approved versions: its steps, every branch, and the lanes.
    A step's `text` is the whole step with its inline code, less a file path in brackets, which is its `tech`. A branch
    that goes "back to 3" is a loop (`back`). The lanes are the flow's `parts:` plus any tag it leaves out, so every
    step has its column."""
    from ..mapping import flow_recovery, flow_steps
    raw, branches, _ = flow_steps(doc.section("Steps"))
    steps = [{"c": x["c"], "t": x["t"], "text": " ".join(TECH_ASIDE.sub("", x["t"]).split()) or x["t"], "tech": TECH_ASIDE.findall(x["t"])}
             for x in raw]
    tags = [tag for i, x in enumerate(steps) for tag in [x["c"]] + [b["c"] for b in branches if b["after"] == i and b["back"] is None]]
    lanes = list(dict.fromkeys(listed(doc.meta.get("parts")) + tags))
    if "" in lanes:  # steps without a tag share one lane, the last
        lanes = [c for c in lanes if c] + [""]
    recovery, _ = flow_recovery(doc, len(steps))
    return {"steps": steps, "branches": branches, "lanes": lanes, "recovery": recovery, "notes": doc.section("Notes").strip()}


def flow_state(store: Store, doc: Doc, baseline: Baseline) -> dict:
    from ..statements import versions
    m = doc.meta
    every = versions(store, m["id"], "flow")
    vs = standing(every)
    current = vs[-1] if vs else None
    draft = None
    learned = not vs and baseline.flow(doc, store.p.rel(doc.path))
    if not learned and (not current or current.lines != doc.lines):
        draft = {"v": next_version(every), "written": short(m.get("updated") or m.get("created")),
                 "writtenAt": local(m.get("updated") or m.get("created")), "note": m.get("summary") or ""}
    now = flow_drawing(doc)
    # "New in this version": steps the shown version (the draft, else the latest) adds to the version before it.
    before = current if draft else (vs[-2] if len(vs) > 1 else None)
    if before:
        known = {x["t"] for x in flow_drawing(before)["steps"]}
        for step in now["steps"]:
            if step["t"] not in known:
                step["added"] = draft["v"] if draft else current.meta["version"]
    used = [d.meta["id"] for d in store.log if str(d.meta.get("flow") or "").startswith(m["id"] + "@")]
    return {"id": m["id"], "title": m.get("title"), "summary": m.get("summary") or "", "rev": rev(doc.path),
            "group": str(m.get("group") or "").strip(),
            "kind": "Work procedure" if m.get("type") == "procedure" else "System flow",
            "versions": [{"v": v.meta["version"], **flow_drawing(v),
                          "approved": f"{short(v.meta.get('frozen_at'))} by {'you' if v.meta.get('frozen_by') == 'owner' else v.meta.get('frozen_by')}"}
                         for v in reversed(vs)], "usedBy": used, **now, "draft": draft,
            "justApproved": withdrawable(store, m["id"], "flow", vs), "learned": (baseline.when or "now") if learned else None}


def criterion_source(store: Store, source: str) -> dict:
    """Where a criterion came from, in words: a requirement, a section of the brief, a house rule, a decision, or the
    agent's own assumption. A reference `lae check` reports as missing shows as written."""
    source = source.strip()
    if source in ("", "agent"):
        return {"kind": "agent"}
    if source.lower().startswith("brief "):
        return {"kind": "brief", "text": source[6:].strip()}
    try:
        if ids.DATED.match(source):
            found = store.find_doc(source)
            kind = "decision" if source.startswith("DEC-") else "note" if source.startswith("SRC-") else "record"
            return {"kind": kind, "ref": source, "text": found.meta.get("title") or source}
        _doc, block = store.find_block(source)
    except LaeError:
        return {"kind": "record", "text": source}
    kind = "rule" if source.startswith(("RULE-", "PREF-")) else "req"
    return {"kind": kind, "ref": source, "text": block.title}


def evidence_strength(kind: str, label: str) -> str:
    """The glyph and tone the page gives an evidence item: a measurement no test receipt backs reads as reported."""
    if kind == "measured":
        return "measured" if label == "Measured" else "reported"
    return kind if kind in ("docs", "unknown") else "reasoning"


def study_state(store: Store, doc: Doc, flows: dict) -> dict:
    from .. import studies
    m, study = doc.meta, studies.parse(doc)
    review = studies.review(store, doc)
    legacy = not study.shape  # written before studies had a shape (studies.md §6)
    steps, flow = [], None
    for s in study.steps:
        # `picture: flow <id> step <n>` shows that flow with box n highlighted; `image figures/<file>` shows that
        # picture from the study's folder; the study's first flow stands in for steps that picture something else.
        at = re.match(r"^\s*flow\s+([^\s@]+)(?:@v?\d+)?(?:\s+step\s+(\d+))?\s*$", s.picture, re.I)
        pictured = flows.get(at.group(1)) if at else None
        flow = flow or pictured
        n = int(at.group(2)) if at and at.group(2) else 0
        fig = studies.step_figure(doc.path.parent, s.picture)
        steps.append({"title": s.title, "text": s.text, "tech": s.technical, "flowId": pictured["id"] if pictured else None,
                      "flowStep": n - 1 if pictured and 1 <= n <= len(pictured["steps"]) else None,
                      "image": f"/api/figure/{quote(doc.path.parent.name)}/{quote(fig.name)}" if fig else None})
    blocks = {b.id: b for b in doc.blocks("Options")}
    options = []
    for o in study.options:
        rows = dict(o.rows)
        if legacy:  # older studies said `for_you` and `cost`
            rows.update(get=rows["get"] or str(blocks[o.id].get("for_you") or ""), money=rows["money"] or str(blocks[o.id].get("cost") or ""))
        # What the owner accepts with it, from its own rows: only the recommendation has the study's `give_up`.
        options.append({"id": o.id, "name": o.title, "rows": rows, "chooseIf": o.choose_if, "rec": o.recommended, "baseline": o.baseline,
                        "ruledOut": o.ruled_out, "evidence": o.evidence, "revisit": studies.signs(study, o),
                        "givesUp": studies.gives_up(study, o) if o.recommended else rows["risk"]})
    evidence = []
    for ev, b in zip(study.evidence, doc.blocks("Evidence")):
        label = studies.evidence_label(store, ev)
        # Only a web address becomes a link: an older study's `url:` was never checked for one.
        link = next((u for u in (ev.url, ev.source) if re.match(r"^https?://", u, re.I)), "")
        if ev.kind == "docs" and not link and not ev.legacy:  # a file in the project (studies.md §4)
            label = label.replace("From the docs", "From the project's files", 1)
        evidence.append({"id": ev.id, "claim": ev.title, "label": label, "strength": evidence_strength(ev.kind, label),
                         "url": link, "source": "" if ev.source == link else ev.source, "log": ev.log or None,
                         "detail": " ".join(line.strip() for line in b.notes if line.strip())})
    # The oldest date a price or version was checked: the page never sounds surer than its oldest such fact.
    volatile = sorted(ev.checked_on for ev in study.evidence if ev.kind == "docs" and ev.volatile and ev.checked_on)
    aside_by = str(m.get("set_aside_by") or "").split(" ", 1)
    read = str(m.get("read") or "").split(" ", 1)
    changes = []
    for line in doc.section("What changes").splitlines():
        mm = re.match(r"^\s*-\s*(New|Changed|Removed)\s*[:·]\s*([^:—-]+?)\s*[:—-]\s*(.*)$", line)
        if mm:
            changes.append([mm.group(1), mm.group(2).strip(), mm.group(3).strip()])
    qa = [{"step": int(b.get("step") or 1), "q": b.title, "a": b.get("answer") or None} for b in doc.blocks("Questions")]
    demo = (doc.path.parent / "demo.html").is_file()
    # The option the owner adopted, while its decision stands: one written before `study_option` existed adopted the
    # recommendation.
    decision = next((d for d in store.decisions if d.meta.get("id") == m.get("decision")), None)
    adopted = None
    if decision and decision.meta.get("status") == "accepted":
        adopted = str(decision.meta.get("study_option") or "") or (study.recommended.id if study.recommended else None)
    return {"id": m["id"], "slug": doc.path.parent.name, "fp": review.fingerprint, "question": m.get("title"), "status": review.status,
            "explain": study.shape == "explain", "practice": study.shape == "explain" and m.get("practice") is True,
            "legacy": legacy, "written": local(m.get("written")), "feature": m.get("feature"),
            "dependsOn": listed(m.get("depends_on")), "short": str(m.get("short") or ""), "strength": m.get("strength"),
            "turnsOn": m.get("turns_on"), "confidence": m.get("confidence"), "confidenceWhy": m.get("confidence_why"),
            "giveUp": m.get("give_up"), "undo": studies.UNDO.get(str(m.get("undo"))), "undoHow": m.get("undo_how"),
            "revisit": [str(x) for x in listed(m.get("revisit_if"))], "decidedBy": m.get("decided_by_criterion"),
            "against": m.get("against"), "waiting": m.get("waiting"), "reach": m.get("reach"),
            "notResearched": m.get("not_researched"), "researched": volatile[0] if volatile else None,
            "criteria": [{"id": c.id, "title": c.title, "must": c.must, "source": criterion_source(store, c.source)} for c in study.criteria],
            "flow": flow, "steps": steps, "options": options, "changes": changes, "evidence": evidence, "qa": qa, "demo": demo,
            "blockers": review.blockers, "adoptable": review.adoptable, "decision": m.get("decision"), "adopted": adopted,
            "aside": m.get("set_aside"), "asideAt": local(aside_by[0]) if aside_by[0] else None,
            "readAt": local(read[0]) if read[0] else None}


def uses_when(when: str) -> str:
    """"Your agent uses this when you ask to release …": `when` is written as its own sentence ("You ask to
    release …"), so a leading pronoun or article loses its capital mid-sentence; a name keeps it."""
    first, _, rest = when.strip().rstrip(".").partition(" ")
    if first in ("You", "Your", "The", "A", "An", "Someone", "Anyone"):
        first = first.lower()
    return " ".join(x for x in (first, rest) if x)


def kept_copies(store: Store, wf, n: int) -> list[dict]:
    """The copies of version n still where the coding apps read them, after its approval was taken back with nothing
    installed: `workflows.approval_disputed` removes the others and keeps only a copy someone edited by hand."""
    from .. import workflows
    meta = wf.version_meta(n)
    paths = workflows.install_paths(str(meta.get("skill") or wf.skill), meta.get("run") == "on-request")
    return [{"path": rel, "state": "changed"} for key, rel in paths.items() if key != "policy" and (store.p.root / rel).is_file()]


def skill_diff(old: str, new: str, context: int = 2) -> dict | None:
    """The agent's instructions, the version in use against the one waiting: each changed stretch of lines with a
    little context around it, as [" " | "-" | "+", line], and how many lines it adds and removes."""
    a, b = old.splitlines(), new.splitlines()
    if a == b:
        return None
    hunks, added, removed = [], 0, 0
    for group in difflib.SequenceMatcher(None, a, b, autojunk=False).get_grouped_opcodes(context):
        hunk = []
        for tag, i1, i2, j1, j2 in group:
            if tag == "equal":
                hunk += [[" ", x] for x in a[i1:i2]]
                continue
            hunk += [["-", x] for x in a[i1:i2]] + [["+", x] for x in b[j1:j2]]
            removed, added = removed + i2 - i1, added + j2 - j1
        hunks.append(hunk)
    return {"added": added, "removed": removed, "hunks": hunks}


def workflows_state(store: Store, people: People, inbox: list[Doc]) -> list[dict]:
    """Each workflow's page (workflows.md §8), from `lae.workflows.page`, with each approved version's steps and the
    owner's open requests for changes. The list, the Needs-you cards and search are built from these on the page."""
    from .. import workflows
    from ..records import load
    asked: dict[str, list[str]] = {}
    for d in inbox:
        if d.meta.get("request") == "workflow-changes":
            asked.setdefault(str(d.meta.get("ref")), []).append("\n".join(d.lines).strip())
    out = []
    for wf in workflows.all_workflows(store.lae):
        p = workflows.page(store, wf.id)
        when = uses_when(p["when"])
        versions = [{"version": v["version"], "approved": f"{short(v['approved_at'])} by {people.who(v['by'])}" if v["approved_at"] else "",
                     "withdrawn": bool(v["withdrawn"]), "changes": v["changes"],
                     "steps": workflows.workflow_steps(load(wf.version_dir(v["version"]) / "workflow.md").section("Steps"))[0]}
                    for v in reversed(p["versions"])]
        inst = p["installed"]
        latest = p["latest_approved"]
        for v in versions:
            try:
                _, text, approval = workflows.approved_content(wf, v["version"])
            except LaeError:
                continue  # Keep the historical record visible; an incomplete or edited copy can't be exported.
            v.update({"exportText": text, "binding": {**p["binding"],
                       **{k: approval[k] for k in ("workflow", "skill")}} if p["status"] != "retired" else None})
        in_use = int(inst["version"]) if inst else 0
        gone = p["status"] in ("retired", "declined")
        # A proposal the owner set aside with Not now: still a version of its own, so the page keeps showing it (a
        # draft that went back to the version in use has nothing left to show). Retiring or declining the workflow
        # leaves the core's set-aside mark behind; it no longer means anything can be brought back.
        aside = ({"version": workflows.next_version(wf), "date": short(p["aside"])}
                 if p["aside"] and not p["waiting"] and not gone and (not inst or p["changes"]) else None)
        # The owner took back an approval (a chat approval they checked in Needs you): the version before it went
        # back in, or nothing is installed. Until the agent proposes a new version, the page says so.
        taken = [v for v in p["versions"] if v["withdrawn"] and v["version"] >= in_use] if not p["waiting"] and not gone else []
        taken_back = {"version": taken[-1]["version"], "date": short(taken[-1]["withdrawn"])} if taken else None
        # Taking an approval back leaves a copy someone edited by hand where the coding apps read it, and the core
        # lists no copies once nothing is installed: the page names the kept copy, since the agent may still use it.
        kept = kept_copies(store, wf, taken_back["version"]) if taken_back and not inst else []
        if taken_back:
            taken_back["kept"] = bool(kept)
        words = p["status_words"]
        if aside and inst:
            words += f" · version {aside['version']} set aside"
        elif taken_back and not inst and not latest:
            words = "Approval taken back"
        # Only an installed version is one the agent uses: a proposal would be, and anything else says what it's for.
        # While one is installed, the line under the title, the list and the cards say when that version applies
        # (from its frozen copy), never a waiting version's setting; beside the approval, the waiting version says
        # what it would change: when the agent uses it, and its instructions' exact wording.
        frozen = wf.version_meta(in_use) if inst else {}
        run = frozen.get("run", p["run"]) if inst else p["run"]
        when = uses_when(str(frozen.get("when") or p["when"])) if inst else when
        uses = "only when you ask for it by name" if run == "on-request" else f"when {when}"
        sentence = (f"Your agent uses this {uses}." if inst else f"Your agent would use this {uses}." if p["waiting"]
                    else ("Your agent no longer uses this, even when you ask for it by name." if run == "on-request"
                          else f"Your agent no longer uses this {uses}.") if p["status"] == "retired"
                    else "For when you ask for it by name." if run == "on-request" else f"For when {when}.")
        declined = (wf.meta.get("declined") or [{}])[-1] if p["status"] == "declined" else None
        trigger = wording = None
        if inst and p["waiting"]:
            proposed = "only when you ask for it by name" if p["run"] == "on-request" else f"when {uses_when(p['when'])}"
            trigger = f"From now on, your agent uses this {proposed}." if proposed != uses else None
            wording = skill_diff(wf.version_skill(in_use), wf.skill_text())
        out.append({
            "id": p["id"], "title": p["title"], "when": when, "run": run, "status": p["status"],
            "trigger": trigger, "wording": wording,
            "statusWords": words, "notTried": p["not_tried"], "untried": p["untried"], "sentence": sentence,
            "learnedFrom": p["learned_from"], "checkedRuns": p["checked"].rstrip(".") + "." if p["checked"] else "",
            "installed": {"version": int(inst["version"]),
                          "approved": f"{short(inst.get('approved_at') or inst['at'])} by {people.who(inst.get('approved_by') or inst.get('by'))}"} if inst else None,
            "latestApproved": latest or None,
            "waiting": {"version": p["waiting"]["version"], "at": local(p["waiting"].get("at")),
                        "date": short(p["waiting"].get("at"))} if p["waiting"] else None,
            "aside": aside, "takenBack": taken_back, "steps": p["steps"], "installedSteps": p["installed_steps"],
            "changes": p["changes"], "versions": versions, "people": p["people"],
            "notes": [x for x in (re.sub(r"^\s*[-*]\s+", "", line).strip() for line in p["notes"].splitlines())
                      if x and not x.lower().startswith("checked against")],
            "declined": {"date": short(declined.get("at"))} if declined else None,
            "retired": {"at": short(p["retired"].get("at")), "why": p["retired"].get("why") or "",
                        "version": p["retired"].get("version")} if p["retired"] else None,
            "activity": [{"id": u["id"], "title": u["title"], "version": u["version"], "date": local(u["started"]),
                          "outcome": u["outcome"], "undone": u["undone"], "corrected": u["corrected"]}
                         for u in p["activity"]],
            "skillText": p["skill_text"], "copies": kept or p["copies"], "changedOutside": bool(kept) or p["changed_outside"],
            # Only while it's installed, or would be on Approve: with nothing installed, no app can use it. While one
            # is installed, only that version's setting counts: a waiting version's isn't in force yet.
            "antigravity": bool(inst or p["waiting"]) and (p["antigravity_note"] if not inst else
                                                           run == "on-request" and workflows._antigravity_here(store)),
            "binding": p["binding"],
            "asked": asked.get(p["id"], []),
        })
    return out


def playbook_state(store: Store, people: People) -> dict:
    from .. import playbook
    section = playbook.current_section(store)

    def rows(heading: str) -> list[str]:
        if f"## {heading}" not in section:
            return []
        body = section.split(f"## {heading}", 1)[1].split("\n## ", 1)[0]
        return [line[2:].strip() for line in body.splitlines() if line.startswith("- ")]
    where = []
    if "## Where to look" in section:
        body = section.split("## Where to look", 1)[1].split("\n## ", 1)[0]
        for line in body.splitlines()[3:]:
            cells = [c.strip() for c in line.strip("|").split("|")]
            if len(cells) >= 2 and cells[0]:
                # Paths and the note apart: only the paths are code (Gate B: the note showed as code, commas gone).
                where.append([cells[0], cells[1], cells[2] if len(cells) > 2 else ""])
    proposals = []
    for d in playbook.proposals(store):
        if d.meta.get("status") in ("open", "approved"):
            proposals.append({"id": d.meta["id"], "rev": rev(d.path), "when": local(d.meta.get("created")), "text": d.meta.get("summary"),
                              "why": d.meta.get("why") or "Drafted from the project's records.",
                              "diff": d.section("Changes").replace("```diff", "").replace("```", "").strip(),
                              "state": "approved" if d.meta.get("status") == "approved" else "open"})
    return {"where": where, "always": [[r, "a house rule"] for r in rows("Conventions")],
            "never": [[r, "a house rule"] for r in rows("Don't")],
            "checks": [[r, "the project's commands"] for r in rows("Checking a change")] +
                      [[r, "marked must never break"] for r in rows("Rules that matter")],
            "proposals": proposals, "exists": bool(section)}


def adoption_state(store: Store) -> dict | None:
    from ..adopt import STEPS, progress
    doc = store.adoption()
    if not doc:
        return None
    data = progress(store.p)
    names = {"survey": "Survey", "map": "Map", "history": "History", "features": "Features and requirements",
             "decisions": "Decisions and house rules", "works": "What works now", "health": "Health", "review": "Your review",
             "playbook": "Playbook", "baseline": "Baseline checkpoint"}
    learned = []
    for b in doc.blocks("Learned"):
        learned.append({"id": b.id, "kind": str(b.get("kind") or "other").capitalize(), "text": b.title,
                        "origin": {"code": "Read in the code", "history": "From project history", "session": "Said in a past session",
                                   "docs": "From your docs"}.get(b.get("origin"), "Agent assumption"),
                        "detail": b.get("detail") or "", "plain": b.get("plain") or None, "state": b.get("state") or "open",
                        "rule": b.get("record") or None})
    read = dict(data.get("read") or {})
    survey = read_json(store.p.local / "survey.json", None)
    if survey:
        # The commit count is worked out from history each time (adopt.commits_before_lae): a survey kept from before
        # its definition was fixed would otherwise say a number nobody can reproduce.
        from ..adopt import commits_before_lae
        read = {"files": survey["files"], "commits": commits_before_lae(store.p.root), **read}
    return {"joined": short(doc.meta.get("joined")), "joinedIso": local(doc.meta.get("joined")),
            "plan": str(doc.meta.get("plan") or "").capitalize(),
            "read": said_read(read) or "not recorded on this computer",
            "steps": [[names[s], int(s in data.get("done", []))] for s in STEPS], "learned": learned}


def said_read(read: dict) -> str:
    """What adoption read, in the owner's words ("832 files and 216 saved changes (not counting merges)"): a commit is
    a saved change. The page says it under "LAE joined the project", so it doesn't say "before LAE joined" again."""
    # The survey's count (adopt.survey): commits before LAE joined, merges not counted.
    words = {"commits": ("saved change (not counting merges)", "saved changes (not counting merges)")}
    parts = [f"{v:,} {words.get(k, (k.removesuffix('s'), k))[0 if v == 1 else 1]}" for k, v in read.items()]
    return ", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else "".join(parts)


def upper_first(text: str) -> str:
    """A line shown on its own starts with a capital ("a domain name" → "A domain name"); "iPhone" stays as written."""
    return text[0].upper() + text[1:] if text[:1].islower() and not text[1:2].isupper() else text


def guide_state(store: Store, engine: Engine, health_items: list) -> dict:
    p = store.project_doc
    run = p.section("How to run it").strip()
    accounts, note = [], []
    # An agent may bold an account's name ("- **Shop email account** (owned by …): …"); the page shows names bold anyway.
    for line in re.sub(r"\*\*(.+?)\*\*", r"\1", p.section("Accounts and costs")).splitlines():
        if line.startswith("|") and not re.match(r"^\|\s*-", line) and "---" not in line:
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if cells and cells[0].lower() not in ("what", "service", "account"):
                accounts.append(cells + [""] * (5 - len(cells)))
        elif line.startswith("- "):
            # "- Name: what it's for". Without a colon, a semicolon joins two accounts ("- Web host; a domain name") and
            # a name's details are in brackets ("- Payments account (`PAY_KEY`)."), so only names are shown bold.
            name, _, what = line[2:].partition(":")
            for name, what in ([(name, what)] if what else [(x, "") for x in name.split(";")]):
                mm = None if what else re.match(r"^(.+?)\s*\((.+)\)\.?$", name.strip())
                name, what = (mm.group(1), mm.group(2)) if mm else (name.strip().rstrip("."), what.strip())
                accounts.append([upper_first(name.strip()), upper_first(what.strip()), "", "", ""])
        elif line.strip() and accounts:
            note.append(line.strip())
    words = []
    for line in p.section("Words we use").splitlines():
        mm = re.match(r"^-\s*\*\*(.+?)\*\*\s*[:—–-]?\s*(.+)$", line) or re.match(r"^-\s*([^*:]+?)\s*(?::|\s[—–-])\s*(.+)$", line)
        if mm:
            words.append([mm.group(1).strip(), mm.group(2).strip()])
    # Everything the agent wrote about running the project, its commands in place under the step each belongs to: a
    # research project has several (train, evaluate), and the owner should see all of them.
    return {"run": run or None,
            "needs": p.section("What it needs to run").strip() or None,
            "live": p.section("Going live").strip() or None, "breaks": p.section("If something breaks").strip() or None,
            "accounts": accounts, "accountsNote": " ".join(note) or None, "words": words, "health": health_items, "branch": branch_state(store),
            "quality": quality_state(store)}


def quality_state(store: Store) -> dict | None:
    """The last `lae quality` run, for the guide's Code health (skills.md §4); None until one ran here."""
    from ..quality import KINDS
    q = read_json(store.p.local / "quality.json", None)
    if not q or not q.get("ecosystems"):
        return None
    return {"at": local(q.get("at")), "checks": [{"what": KINDS[c["kind"]], "tool": c["tool"], "state": c["state"],
                                                  "summary": c.get("summary") or ""} for c in q.get("checks", [])],
            "notSetUp": [KINDS[k] for k in q.get("not_set_up", [])],
            # Kinds of check the project's own house rules turn down: shown as not used here, never as missing.
            "notUsed": [KINDS[k] for k in q.get("rejected", [])]}


def side_branch(store: Store) -> tuple[str, str] | None:
    """(this branch, the main branch) when the project is on another branch than its main one (web-app.md, Another
    branch: what the owner saves here reaches the main project only when it's merged); None on the main branch."""
    root = store.p.root
    current = gitops.git(root, "branch", "--show-current", check=False, steady="head").strip()
    base = gitops.git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD", check=False, steady="refs").strip()
    if not base:
        base = next((b for b in ("main", "master")
                     if gitops.git(root, "rev-parse", "--verify", "-q", b, check=False, steady="refs").strip()), "")
    if not current or not base or base.split("/")[-1] == current:
        return None
    return current, base


def branch_state(store: Store) -> dict | None:
    """What this branch has that the main branch doesn't, and the other way round, so the owner can see what's
    different here without git. LAE's own record commits are left out of the lists: they change only `.lae/`."""
    branches = side_branch(store)
    if not branches:
        return None
    current, base = branches
    root = store.p.root

    def side(spec: str) -> list[str]:
        out = gitops.git(root, "log", "--no-merges", "--format=%x1e%s", "--name-only", spec, check=False, steady="refs")
        work = []
        for chunk in out.split("\x1e")[1:]:
            subject, *files = [line for line in chunk.splitlines() if line.strip()]
            if files and not all(f.startswith(".lae/") for f in files):
                work.append(subject)
        return work
    here, there = side(f"{base}..HEAD"), side(f"HEAD..{base}")
    if not here and not there:
        return None
    return {"name": current, "base": base, "here": here[:50], "hereN": len(here), "there": there[:50], "thereN": len(there)}


def health(store: Store, engine: Engine, results: dict, decisions: list[dict]) -> list:
    items = []
    checkpoints = [c for c in engine.commits if c.trailers("LAE-Log")]
    if checkpoints:
        items.append(["ok", "Every finished piece of work is saved as a checkpoint you can go back to.", ""])
    remote = gitops.git(store.p.root, "remote", check=False, steady="config").strip()
    if not remote:
        items.append(["warn", "No backup off this computer yet.", "Ask your agent: “Connect this project to a private GitHub repository.”"])
    else:
        upstream = gitops.git(store.p.root, "rev-parse", "--abbrev-ref", "@{u}", check=False).strip()
        ahead = gitops.git(store.p.root, "rev-list", "--count", f"{upstream}..HEAD", check=False).strip() if upstream else ""
        if not upstream or (ahead.isdigit() and int(ahead)):
            items.append(["warn", f"Your latest work isn't copied to the backup ({remote.splitlines()[0]}) yet.",
                          "Ask your agent: “Copy my project to the backup.”" if not store.settings["workflow"].get("push")
                          else "It's copied after the next checkpoint."])
    no_reason = [d for d in decisions if d["reason"] == "unknown"]
    if no_reason:
        items.append(["warn", f"{len(no_reason)} decision{'s have' if len(no_reason) != 1 else ' has'} no recorded reason.", "#/decisions/review"])
    stale = [r for r in results.values() if r.key == "stale"]
    if stale:
        items.append(["warn", f"{len(stale)} requirement{'s' if len(stale) != 1 else ''} may no longer work: the code changed since they were checked.", "#/features/all"])
    failing = [r for r in results.values() if r.key == "failing"]
    if failing:
        items.append(["bad", f"The check of {len(failing)} requirement{'s' if len(failing) != 1 else ''} now fails.", "#/features/all"])
    doc = store.adoption()
    for b in (doc.blocks("Health") if doc else []):
        if b.get("state") in ("open", None, ""):
            items.append(["warn" if b.get("level") != "risk" else "bad", b.title, b.get("plan") or "", b.get("detail") or ""])
    return items


def history_events(store: Store, people: People) -> list[dict]:
    """What History lists besides work and decisions: the owner's (or a client's) agreements and approvals, their
    answers, and each change to a health finding, newest first."""
    from ..statements import versions
    events = []

    def add(kind: str, at, by: str, title: str, ref: str, detail: str = "") -> None:
        if at:
            events.append({"kind": kind, "at": local(str(at)), "when": exact(str(at)), "date": short(str(at)), "by": by,
                           "who": people.who(by) if by else None, "title": title, "ref": ref, "detail": detail})
    for f in store.features:
        for kind, word in (("spec", "spec-agreed"), ("plan", "plan-approved")):
            for v in f.versions(kind):
                m = v.meta
                what = (f"Agreed what {f.title} should do" if kind == "spec" else f"Approved the plan for {f.title}")
                add(word, m.get("frozen_at"), m.get("frozen_by") or "", f"{what} (version {m.get('version')})",
                    f"{f.key} {kind} v{m.get('version')}", "withdrawn" if m.get("withdrawn") else "")
        for q in f.questions():
            answered = str(q.get("answered") or "").split()
            if len(answered) >= 2:
                add("answer", answered[0], answered[1], q.title, q.id, q.get("answer") or "")
    for flow in store.flows:
        for v in versions(store, flow.meta.get("id"), "flow"):
            add("flow-approved", v.meta.get("frozen_at"), v.meta.get("frozen_by") or "",
                f"Approved the steps of {flow.meta.get('title')} (version {v.meta.get('version')})", flow.meta.get("id"))
    adoption = store.adoption()
    for b in adoption.blocks("Health") if adoption else []:
        for line in b.items("history"):
            parts = line.split()
            if len(parts) >= 2:
                add("health", parts[0], "", b.title, b.id, " ".join(parts[1:]))
    return sorted(events, key=lambda e: e["at"], reverse=True)


def build(store: Store) -> dict:
    # One snapshot of git for the whole document: the engines, the report and the coverage count ask git the same
    # questions many times, and a save waits for this build before the page shows its result.
    with git_snapshot():
        # `git status` first: it refreshes the index when files were touched, and the answers kept for the index
        # (`steady="index"`) are read after it, so the next build finds them still good. Asked as coverage.report asks.
        gitops.unstaged_changes(store.p.root, check=False)
        return _build(store)


def _build(store: Store) -> dict:
    engine = Engine(store)
    people = People(store)
    project = store.project_doc.meta
    client = store.people().get(people.client) if people.client else None
    settings = store.settings
    baseline = Baseline(store)
    statuses = {f.slug: [(b, engine.status(f, b)) for b in f.reqs()] for f in store.features}
    features = [feature_state(store, f, people, baseline, statuses[f.slug]) for f in store.features]
    slugs = {f.slug: f.slug for f in store.features} | {f.key: f.slug for f in store.features}
    inbox = [d for d in store.inbox if d.meta.get("status") == "open"]
    decisions = [decision_state(d, people, baseline, slugs, inbox) for d in store.decisions]
    # Every history entry's commit dates in one git run (one each took 15 ms, and an adopted project has dozens).
    dates = gitops.commit_dates(store.p.root, [sha for d in store.log if d.meta.get("origin") == "history"
                                               for sha in named_commits(history_text(d))])
    known_decisions = {d["id"] for d in decisions}
    log = sorted((log_state(store, engine, d, slugs, dates, known_decisions) for d in store.log),
                 key=lambda x: x["date"] or "", reverse=True)
    releases = [entry for entry in log if entry.get("release")]
    live = None
    if releases:
        rel = releases[0]
        place = next((p for p in settings.get("places") or [] if p.get("name") == rel["release"]["where"]), {})
        live = {"version": rel["release"]["tag"].lstrip("v"), "where": place.get("url") or rel["release"]["where"],
                "since": rel["date"], "log": rel["id"], "verified": rel["release"]["verified"]}
    flows = {d.meta["id"]: flow_state(store, d, baseline) for d in store.flows}
    results = {b.id: res for pairs in statuses.values() for b, res in pairs}  # as engine.all() gives them
    sessions = read_jsonl(store.p.local / "sessions.jsonl")
    from ..views import pending_sessions
    from .. import coverage
    cov = coverage.report(store)
    comps, map_files = map_state(store, cov["unmapped"])
    outside_commits = cov["commits"]["not_written_up"]
    crashed = {s["session_id"] for s in pending_sessions(sessions, store) if s.get("unexpected")}
    web = read_json(store.p.local / "web.json", {})
    state = {
        "project": {"name": project.get("name"), "summary": project.get("summary") or "",
                    "client": short_name(client["name"]) if client else None, "clientFull": client.get("name") if client else None,
                    "clientSlug": people.client, "org": client.get("org") if client else None,
                    "owner": (store.people().get("owner") or {}).get("name", "Owner"),
                    "branch": (side_branch(store) or (None,))[0]},
        "people": [{"id": pid, **p} for pid, p in store.people().items()],
        "settings": {"recording": settings["recording"]["mode"], "checkpoints": settings["workflow"]["checkpoints"],
                     "planFor": settings["workflow"]["plan_for"], "backup": "on" if settings["workflow"].get("push") else "off",
                     "remote": bool(gitops.git(store.p.root, "remote", check=False, steady="config").strip()),
                     "places": settings.get("places") or [], "originals": settings["privacy"].get("raw_sources", "local")},
        "live": live,
        "measurements": measurements(store.p.local),
        "reports": [{"date": local(d.meta.get("sent")), "to": people.name(d.meta.get("to")).capitalize(), "via": d.meta.get("via"),
                     "version": d.meta.get("version") or "—"} for d in store.reports],
        "report": report_state(store) if any(is_client(p) for p in store.people().values()) else None,
        "studies": [study_state(store, d, flows) for d in store.studies],
        "playbook": playbook_state(store, people),
        "lastSeen": web.get("lastSeen"),
        "features": features,
        "plans": [plan_state(store, engine, d, people) for d in store.plans()],
        "decisions": decisions,
        "log": log,
        "unrecorded": [{"host": HOSTS.get(s.get("host"), s.get("host")), "id": s["session_id"],
                        "unexpected": s["session_id"] in crashed} for s in cov["conversations"]["open"]],
        # What LAE has accounted for, counted from git and the agents' own session files (coverage.py).
        "coverage": {"since": local(cov["since"]), "sessions": {k: len(v) for k, v in cov["conversations"].items()},
                     "commits": cov["commits"]["total"], "byLae": cov["commits"]["by_lae"],
                     "outsideWritten": len(cov["commits"]["written_up"]), "outsideOpen": len(outside_commits),
                     # Files the map counts, by the rule the Files tab uses (each file once, under its part), plus
                     # those on no part yet: the guide and Files say the same number.
                     # Unsaved project files, and apart from them LAE's own records not saved yet.
                     "unsaved": len(cov["unsaved"]), "unsavedRecords": len(cov["unsaved_records"]),
                     "files": sum(c["fileCount"] for c in comps.values()) + len(cov["unmapped"]),
                     # Tracked outside .lae/, and those that belong to no part by design (README, licence, settings,
                     # `map.ignore`): the guide says why the two totals differ.
                     "filesTracked": cov["tracked"],
                     "filesOffMap": cov["tracked"] - sum(c["fileCount"] for c in comps.values()) - len(cov["unmapped"]),
                     "unmapped": cov["unmapped"][:12],
                     "unmappedN": len(cov["unmapped"]), "noRequirement": cov["no_requirement"]},
        "outside": {"n": len(outside_commits), "who": ", ".join(sorted({c.author for c in outside_commits if c.author})) or "someone"} if outside_commits else None,
        "adoption": adoption_state(store),
        "sources": [source_state(d, people) for d in store.sources],
        "historyEvents": history_events(store, people),
        "comps": comps, "mapFiles": map_files,
        "flows": list(flows.values()),
        "workflows": workflows_state(store, people, inbox),
        "prefs": [{"id": b.id, "text": b.title, "plain": b.get("plain") or None, "status": b.get("status") or "proposed",
                   "rule": b.id.startswith("RULE-"),
                   "source": describe_source(b.get("source") or "", people), "conflict": b.get("conflicts") or None}
                  for b in store.prefs()],
        "acks": [{"id": a["id"], "text": a["text"], "quote": a["quote"], "at": local(a["at"]), "kind": a["kind"], "ref": a["ref"],
                  "who": people.name(a["person"]).capitalize() if a["person"] != "owner" else "You",
                  "how": f"{a['via']}, {short(a['at'])}"} for a in people.acks],
        "pending": [{"what": d.meta.get("title"), "ref": d.meta.get("ref"), "id": d.meta["id"], "request": d.meta.get("request")}
                    for d in inbox],
        "errors": {},
        "now": local(ids.now_iso()),
    }
    state["guide"] = guide_state(store, engine, health(store, engine, results, decisions))
    return state


def report_state(store: Store) -> dict:
    """The client update, with the file Save as a file downloads, built from the same text: the page keeps the text
    the owner copied or saved, so Mark as sent archives what the client got even if the records change meanwhile."""
    from ..views import client_report, to_html
    report = client_report(store)
    return {**report, "html": to_html("Progress report", report["text"])}


def describe_source(src: str, people: People) -> str:
    if not src:
        return ""
    kind, _, rest = src.partition(" ")
    if kind == "app":
        return f"{people.name(rest).capitalize()}, in the web app" if rest != "owner" else "You, in the web app"
    if kind == "chat":
        who = rest.rsplit(" ", 1)[-1]
        return f"{'You' if who == 'owner' else people.name(who).capitalize()}, in a chat"
    if kind == "code":
        return f"Read in the code: {rest}"
    if kind == "docs":
        return f"From your docs: {rest}"
    if kind == "session":
        return "Said in a past session"
    return src


# Values the page uses as IDs, in links and data attributes. Records are hand-editable, so anything that isn't
# shaped like an ID is replaced before it reaches the page (the page escapes text, and its CSP blocks scripts).
# Not `lanes`: a procedure's lanes are people and tools ("Label printer"), and the page only ever escapes them.
ID_KEYS = {"id", "key", "slug", "affects", "covers", "delivers", "checked", "dependsOn", "decisions", "conflict",
           "comp", "feature", "features", "usedBy", "parent", "forSlug", "clientSlug", "log", "replaces",
           "replacedBy", "study", "decision", "checkpoint", "ref", "reqs"}
ID_SHAPE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@+-]{0,120}$")


def clean_ids(value, key: str = ""):
    if isinstance(value, dict):
        return {(k if ID_SHAPE.match(str(k)) else "invalid-id") if key in ("comps", "nodes") else k: clean_ids(v, k)
                for k, v in value.items()}
    if isinstance(value, list):
        return [clean_ids(v, key) for v in value]
    if isinstance(value, str) and key in ID_KEYS and value and not ID_SHAPE.match(value):
        return "invalid-id"
    return value


def safe_build(store: Store) -> dict:
    """Like build, but an unreadable record shows as an error banner instead of breaking the page."""
    try:
        return clean_ids(build(store))
    except LaeError as e:
        match = re.search(r"(\.lae/\S+?)(?::(\d+))?\b", str(e))
        return {"fatal": str(e), "file": match.group(1) if match else None}
    except Exception as e:
        # A record value no reader expected. Without this the request fails and the page silently keeps old data.
        import traceback
        traceback.print_exc()
        return {"fatal": f"LAE hit something in the records it didn't expect ({type(e).__name__}: {e}). If `lae check` finds "
                         "nothing, this is a bug in LAE; the details are in the terminal where `lae open` runs.", "file": None}
