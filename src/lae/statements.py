"""What people say and decide, recorded exactly (model.md §7.1, §16), plus the tracked inbox (§18)."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import timedelta

from . import ids
from .paths import LaeError
from .records import Block, Doc, load, mask_quotes, new_doc, one_line, quote, unquote_all
from .status import parse_confirmation, text_hash
from .store import CHANNELS, STAGES, Store, create_dated, listed


@dataclass
class Said:
    """Who said it, how, and (when the agent records it from a conversation) where and in which words."""
    by: str
    via: str = "app"
    session: str = ""
    quote: str = ""
    on_behalf: str = ""

    def check(self, store: Store) -> None:
        people = store.people()
        if self.by not in people and self.by != "owner":
            raise LaeError(f"`{self.by}` isn't one of the people in project.md ({', '.join(people) or 'none yet'}).")
        if self.via not in CHANNELS:
            raise LaeError(f"`--via` must be one of {', '.join(sorted(CHANNELS))}.")
        if self.via != "app" and (not self.session or not self.quote):
            raise LaeError("When you record what someone said in a chat, email, call or message, add "
                           "`--session <id>` and `--quote \"<their exact words>\"`. Never record a statement they didn't make.")

    def may_decide(self, store: Store, area: str, what: str) -> None:
        """Only the owner, or someone project.md lists as approving `area` (`approves: [workflows]`), decides here:
        anyone else's word is theirs to pass on to the owner, not a decision."""
        approvers = {"owner"} | {pid for pid, p in store.people().items() if area in (p.get("approves") or [])}
        if self.by not in approvers:
            raise LaeError(f"Only the owner {what} (or someone project.md says approves {area}), so nothing changed. "
                           "Ask the owner, and record their answer.")

    def suffix(self) -> str:
        if self.via == "app":
            return ""
        return f" recorded {self.session} quote {quote(self.quote)}"


def _history(block: Block, event: str, ref: str = "", note: str = "") -> None:
    items = block.items("history") if isinstance(block.fields.get("history"), list) else []
    line = f"{ids.now_iso()} {event}" + (f" {ref}" if ref else "") + (f" {quote(note)}" if note else "")
    block.fields["history"] = items + [line]


# ----- the register of statements the agent recorded for someone (model.md §16) -----

def recorded_by_agent(said: Said) -> bool:
    """A statement the agent wrote down from a conversation, which the owner should check. The owner's own
    clicks in the web app, and what they enter there for someone else, need no check."""
    return said.via != "app" and said.session != "web-app"


def register(store: Store, said: Said, kind: str, ref: str, summary: str, was: str | None = None) -> str | None:
    """Keep a statement the agent recorded in `.lae/statements/<month>.md`, so the owner sees and checks it.
    `was` keeps what it replaced, so the owner's "That's not right" can put it back."""
    if not recorded_by_agent(said):
        return None
    st_id = ids.dated("ST")
    month = ids.now_iso()[:7]
    path = store.lae / "statements" / f"{month}.md"
    doc = load(path) if path.is_file() else new_doc(path, {"kind": "statements", "month": month}, ["Statements"])
    fields = {"kind": kind, "ref": ref, "by": said.by, "via": said.via, "session": said.session,
              "quote": quote(said.quote), "at": ids.now_iso()}
    if was is not None:
        fields["was"] = was
    doc.put_block(Block(st_id, summary, fields), section="Statements")
    doc.save()
    return st_id


def _named(text: str) -> str:
    """A requirement, question, rule or decision as the owner reads it: in its own words, never by its ID."""
    return f"“{text}”"


def _plan_name(store: Store, key: str) -> str:
    """"the Gift cards plan" for a feature's plan; a project plan by its title."""
    plan = store.plan(key)
    if (plan.meta.get("scope") or "feature") == "feature":
        return f"the {store.feature(key).title} plan"
    return f"the plan {_named(plan.meta.get('title') or key)}"


def _flow_name(store: Store, key: str) -> str:
    path = store.lae / "map" / "flows" / f"{key}.md"
    return f"the flow {_named((load(path).meta.get('title') if path.is_file() else None) or key)}"


# What a stage change means, in the words the owner would use.
STAGE_SAID = {"idea": "put {} back as an idea", "defining": "moved {} back to agreeing what to build",
              "agreed": "marked {} as agreed", "planned": "marked {} as planned", "building": "said to start building {}",
              "paused": "paused {}", "dropped": "dropped {}"}


def statement_docs(store: Store) -> list[Doc]:
    folder = store.lae / "statements"
    return [load(p) for p in sorted(folder.glob("*.md"))] if folder.is_dir() else []


def _statement(store: Store, st_id: str) -> tuple[Doc, Block]:
    for doc in statement_docs(store):
        block = doc.block(st_id)
        if block:
            return doc, block
    raise LaeError(f"No statement {st_id}. `lae list statements` shows the ones waiting for the owner.")


def unacknowledged(store: Store) -> list[dict]:
    """Statements the agent recorded that the owner hasn't checked yet, oldest first."""
    out = []
    for doc in statement_docs(store):
        for b in doc.blocks("Statements"):
            if not b.get("seen") and not b.get("disputed"):
                said = unquote_all(b.get("quote") or "")
                out.append({"id": b.id, "kind": b.get("kind"), "ref": b.get("ref"), "text": b.title, "person": b.get("by"),
                            "via": b.get("via"), "session": b.get("session"), "quote": said[0] if said else "",
                            "at": b.get("at")})
    return out


def same_session(a: str, b: str) -> bool:
    """`claude-code:abc` and `abc` name the same session."""
    return bool(a) and bool(b) and a.split(":")[-1] == b.split(":")[-1]


def ack(store: Store, st_id: str, said: Said) -> Doc:
    """The owner checked a statement the agent recorded and says it's right."""
    if said.by != "owner":
        raise LaeError("Only the owner checks what the agent recorded.")
    said.check(store)
    doc, block = _statement(store, st_id)
    if block.get("seen") or block.get("disputed"):
        raise LaeError(f"{st_id} was already checked.")
    if said.via != "app" and same_session(str(block.get("session")), said.session):
        raise LaeError("The owner's check must come later, not from the session that recorded the statement.")
    block.fields["seen"] = f"{ids.now_iso()} via {said.via}"
    doc.put_block(block)
    doc.save()
    return doc


def stage_without_disputed(store: Store, key: str, current: str) -> str:
    """The stage a feature has once every stage change the owner disputed is taken out, in whatever order they
    disputed them (Gate B m1: rejecting "paused" and then "moved back" left the feature paused). Each change keeps the
    stage it replaced; the stage it set is the next change's `was`, the newest one's the stage now."""
    changes = sorted((b for d in statement_docs(store) for b in d.blocks("Statements")
                      if b.get("kind") == "stage" and str(b.get("ref")) == key and b.get("was")),
                     key=lambda b: str(b.get("at")))
    if not changes:
        return current
    tos = [str(b.get("was")) for b in changes[1:]] + [current]
    stage = str(changes[0].get("was"))
    for b, to in zip(changes, tos):
        if not b.get("disputed"):
            stage = to
    return stage


def dispute(store: Store, st_id: str) -> Doc:
    """The owner says a recorded statement wasn't said: undo what it did where that's still what stands (a study's
    adoption withdraws its decision and flags the plans that cite it, unless someone said to keep it later; a study's
    set-aside or read puts it back; an accepted decision is proposed again), and tell the agent, who puts right
    anything else (an incident entry)."""
    doc, block = _statement(store, st_id)
    if block.get("seen") or block.get("disputed"):
        raise LaeError(f"{st_id} was already checked.")
    block.fields["disputed"] = ids.now_iso()
    doc.put_block(block)
    doc.save()
    kind, ref, was = block.get("kind"), str(block.get("ref") or ""), block.get("was")
    owner_click = Said(by="owner", via="app")
    done = ""
    if kind in ("workflow-approve", "workflow-install") and "@v" in ref:
        from .workflows import approval_disputed
        done = " " + approval_disputed(store, ref, st_id if kind == "workflow-install" else None)
        if kind == "workflow-install":
            block.fields["effect"] = done.strip()
            doc.put_block(block)
            doc.save()
    elif kind == "confirm" and "@" in ref:
        rid, when = ref.split("@", 1)
        _doc, req = store.find_block(rid)
        line = next((x for x in req.items("confirmations") if x.startswith(when + " ")), "")
        if line and not parse_confirmation(line).retracted:
            retract(store, rid, when, "the owner says this wasn't said", owner_click)
    elif kind == "retract" and "@" in ref:
        rid, when = ref.split("@", 1)
        _edit_confirmation(store, rid, when, _without_retraction)
    elif kind == "answer":
        qdoc, q = store.find_block(ref)
        # Only if that answer still stands: the owner may have answered again since.
        if f" recorded {block.get('session')} " in str(q.get("answered") or ""):
            q.fields.update({"status": "open", "answer": "", "answered": ""})
            _history(q, "reopened", note="the owner says this answer wasn't given")
            qdoc.put_block(q)
            qdoc.save()
    elif kind == "study-adopt":
        from .studies import disputed
        note = disputed(store, ref)
        done = f" {note}" if note else ""
    elif kind == "study-set-aside":
        from .studies import set_aside_disputed
        set_aside_disputed(store, ref, was)
    elif kind == "study-read":
        from .studies import read_disputed
        read_disputed(store, ref)
    elif kind == "decision-accept":
        _acceptance_disputed(store, ref, str(block.get("by") or ""))
    elif kind in ("freeze", "unfreeze") and ref.count(":") == 2:
        key, what, n = ref.split(":")
        version = _version(store, key, what, int(n))
        if kind == "freeze":
            version.meta["withdrawn"] = f"{ids.now_iso()} owner (says it wasn't agreed)"
        else:
            version.meta.pop("withdrawn", None)
        version.save()
        if what == "spec":
            _agreement_follows_versions(store, key)
    elif kind == "stage" and was:
        feature = store.feature(ref)
        stage = stage_without_disputed(store, ref, feature.stage)
        feature.doc.meta["stage"] = stage
        feature.doc.append_to_section("Change log", f"- {ids.now_iso()} stage back to {stage} (the owner says the change wasn't asked for)")
        feature.doc.save()
    elif kind == "drop" and was:
        if ids.KEY.match(ref):
            feature = store.feature(ref)
            feature.doc.meta["stage"] = was
            feature.doc.save()
        else:
            ddoc, item = store.find_block(ref)
            item.fields["agreement"] = was
            _history(item, "restored", note="the owner says it wasn't dropped")
            ddoc.put_block(item)
            ddoc.save()
    elif kind == "playbook-approve":
        from .playbook import proposals, set_status
        found = next((d for d in proposals(store) if d.meta["id"] == ref), None)
        if found and found.meta.get("status") == "approved":
            set_status(store, ref, was or "open")
        elif found:  # already in AGENTS.md: the agent asks before keeping it
            inbox_add(store, "wrong-statement", f"You say you didn't approve the playbook change {ref}, which is "
                      "already in AGENTS.md: your agent asks you before keeping it", "owner", ref)
    elif kind in ("pref", "learned", "must") and was is not None:
        pdoc, item = store.find_block(ref) if not ref.startswith("DEC-") else (store.find_doc(ref), None)
        if item is None:
            pdoc.meta.pop("must", None) if was == "" else None
            pdoc.save()
        else:
            field_name = {"pref": "status", "learned": "state", "must": "must"}[kind]
            if was == "":
                item.fields.pop(field_name, None)
            else:
                item.fields[field_name] = was
            pdoc.put_block(item)
            pdoc.save()
    inbox_add(store, "wrong-statement", f"The owner says this wasn't said: {block.title}. Put it right.{done}", "owner", st_id)
    return doc


def _without_retraction(line: str) -> str:
    masked = mask_quotes(line)
    i = masked.find(" retracted ")
    return line[:i] if i >= 0 else line


def _agreement_follows_versions(store: Store, key: str) -> None:
    """After a spec version is withdrawn, only what a standing version agreed stays agreed."""
    feature = store.feature(key)
    standing = [v for v in versions(store, key, "spec") if not v.meta.get("withdrawn")]
    agreed = {b.id: b.title for b in standing[-1].blocks()} if standing else {}
    changed = False
    for block in feature.reqs():
        if block.get("agreement") == "agreed" and agreed.get(block.id) != block.title:
            block.fields["agreement"] = "draft"
            _history(block, "withdrawn", f"{key} spec")
            feature.doc.put_block(block)
            changed = True
    if changed:
        feature.doc.save()


# ----- answers and confirmations -----

def answer(store: Store, qid: str, text: str, said: Said | None, assumed: bool = False, keep_open: bool = False) -> Doc:
    doc, block = store.find_block(qid)
    if not qid.split("-")[1].startswith("Q"):
        raise LaeError(f"{qid} isn't a question.")
    if assumed or keep_open:
        block.fields["status"] = "assumed" if assumed else "kept-open"
        _history(block, "assumed" if assumed else "kept-open")
    else:
        said.check(store)
        if block.get("for") not in (said.by, "team") and not said.on_behalf and said.by != "owner":
            raise LaeError(f"{qid} is for {block.get('for')}; record who answered with --by.")
        previous = block.get("answer")
        block.fields["status"] = "answered"
        block.fields["answer"] = text
        answered = f"{ids.now_iso()} {said.by} via {said.via}"
        if said.on_behalf:
            answered += f" for {said.on_behalf}"
        block.fields["answered"] = answered + said.suffix()
        _history(block, "changed" if previous else "answered", note=f"was: {previous}" if previous else "")
    doc.put_block(block)
    doc.save()
    if said and not (assumed or keep_open):
        register(store, said, "answer", qid, f"answered {_named(block.title)}: {text}")
        agree_covered(store, block.items("affects"), qid)
    return doc


def agree_covered(store: Store, rids: list[str], ref: str) -> list[str]:
    """What the owner's yes covers becomes agreed: the requirements an approved plan's steps cover, or an answered
    question affects. Only drafts and changed ones, and never one adoption wrote about existing work."""
    from .adopt import adoption_requirements
    existing = adoption_requirements(store)
    done = []
    for rid in dict.fromkeys(rids):
        if rid in existing:
            continue
        try:
            doc, block = store.find_block(rid)
        except LaeError:
            continue
        if block.get("agreement") in ("draft", "changed", "", None) and not rid.split("-")[1].startswith(("Q", "S", "G")):
            block.fields["agreement"] = "agreed"
            _history(block, "agreed", ref)
            doc.put_block(block)
            doc.save()
            done.append(rid)
    return done


def confirm(store: Store, rid: str, works: bool, note: str, said: Said, on: str, image: str = "") -> Doc:
    said.check(store)
    if not on or not re.fullmatch(r"[A-Za-z0-9._-]+", on):
        raise LaeError("Say where it was tried in one word: `--on local`, `--on live`, or a place's name from lae.yaml.")
    doc, block = store.find_block(rid)
    if works and not any(rid in (d.meta.get("delivers") or []) for d in store.log):
        raise LaeError(f"Nothing has built {rid} yet, so it can't be confirmed as working. If it exists, record the work "
                       f"that built it first (`lae log set <LOG-ID> --delivers {rid}`).")
    existing = block.items("confirmations") if isinstance(block.fields.get("confirmations"), list) else []
    # A confirmation is addressed as `<rid>@<when>` (its statement, taking it back, disputing it), so a second one in
    # the same second would share the first one's address; it moves on by a second, which keeps their order.
    taken = {item.split(" ", 1)[0] for item in existing}
    when = ids.now_iso()
    while when in taken:
        when = (ids.parse_time(when) + timedelta(seconds=1)).isoformat(timespec="seconds")
    line = f"{when} {said.by} {'works' if works else 'problem'} via {said.via} on {on} hash:{text_hash(block)}"
    if note:
        line += f" {quote(note)}"
    if image:
        line += f" image:{image}"
    line += said.suffix()
    block.fields["confirmations"] = existing + [line]
    doc.put_block(block)
    doc.save()
    register(store, said, "confirm", f"{rid}@{when}",
             (f"said {_named(block.title)} works" if works else f"reported a problem with {_named(block.title)}")
             + (f": {note}" if note else ""))
    return doc


def _edit_confirmation(store: Store, rid: str, when: str, edit) -> Doc:
    doc, block = store.find_block(rid)
    lines = block.items("confirmations") if isinstance(block.fields.get("confirmations"), list) else []
    for i, line in enumerate(lines):
        if line.startswith(when + " "):
            lines[i] = edit(line)
            block.fields["confirmations"] = lines
            doc.put_block(block)
            doc.save()
            return doc
    raise LaeError(f"No confirmation of {rid} at {when}. `lae show {rid}` lists them.")


def retract(store: Store, rid: str, when: str, why: str, said: Said) -> Doc:
    """Take back a confirmation. It's a statement too: someone says the earlier one was wrong."""
    said.check(store)
    if not why:
        raise LaeError("Say why it's taken back: --why \"<reason>\".")
    doc = _edit_confirmation(store, rid, when, lambda line: f"{line} retracted {ids.now_iso()} {quote(why)}")
    register(store, said, "retract", f"{rid}@{when}", f"took back what was said about {_named(store.find_block(rid)[1].title)}: {why}")
    return doc


# ----- features, plans, decisions -----

def stage(store: Store, key: str, new_stage: str, said: Said, why: str = "") -> Doc:
    if new_stage not in STAGES - {"done"}:
        raise LaeError(f"Stage must be one of {', '.join(sorted(STAGES - {'done'}))}; Done is calculated.")
    said.check(store)
    feature = store.feature(key)
    doc = feature.doc
    was = doc.meta.get("stage")
    doc.meta["stage"] = new_stage
    doc.append_to_section("Change log", f"- {ids.now_iso()} stage → {new_stage} ({said.by} via {said.via})"
                                        + (f": {one_line(why)}" if why else ""))
    doc.save()
    register(store, said, "stage", key, STAGE_SAID[new_stage].format(feature.title), was=was)
    return doc


def drop(store: Store, item_id: str, why: str, said: Said) -> Doc:
    said.check(store)
    if ids.KEY.match(item_id):
        feature = store.feature(item_id)
        was = feature.doc.meta.get("stage")
        feature.doc.meta["stage"] = "dropped"
        feature.doc.append_to_section("Change log", f"- {ids.now_iso()} dropped by {said.by}: {one_line(why)}")
        feature.doc.save()
        register(store, said, "drop", item_id, f"dropped {feature.title}: {why}", was=was)
        return feature.doc
    doc, block = store.find_block(item_id)
    was = block.get("agreement") or "draft"
    block.fields["agreement"] = "dropped"
    _history(block, "dropped", note=why)
    doc.put_block(block)
    doc.save()
    register(store, said, "drop", item_id, f"dropped {_named(block.title)}: {why}", was=was)
    return doc


def plan_changes(store: Store, key: str, text: str, said: Said) -> Doc:
    said.check(store)
    doc = store.plan(key)
    doc.append_to_section("Change log", f"- {ids.now_iso()} {said.by} asked for changes: {one_line(text)}")
    doc.save()
    register(store, said, "plan-changes", key, f"asked for changes to {_plan_name(store, key)}: {text}")
    return doc


def reason(store: Store, dec_id: str, text: str, said: Said, keep_draft: bool = False) -> Doc:
    said.check(store)
    doc = store.find_doc(dec_id)
    current = doc.meta.get("reason") or {}
    if current.get("origin") in ("given", "added-later", "study") and not keep_draft:
        raise LaeError(f"{dec_id} already has a reason ({current['origin']}); it isn't overwritten.")
    if keep_draft:
        current["reviewed_by"] = said.by
        doc.meta["reason"] = current
    else:
        doc.meta["reason"] = {"origin": "added-later", "by": said.by, "at": ids.now_iso(), "reviewed_by": None}
        doc.set_section("Why", text)
    doc.save()
    title = _named(doc.meta.get("title") or dec_id)
    register(store, said, "reason", dec_id, f"kept the drafted reason for {title}" if keep_draft else f"gave the reason for {title}: {text}")
    return doc


def accept_decision(store: Store, dec_id: str, said: Said) -> Doc:
    """A person accepts a decision the agent proposed (studies.md §1). It is their statement: the agent proposes, and
    never accepts for them."""
    if said.by == "agent":
        raise LaeError("Only a person accepts a decision: record who said yes with --by <person>.")
    said.check(store)
    said.may_decide(store, "decisions", "accepts a decision")
    doc = store.find_doc(dec_id)
    if doc.meta.get("kind") != "decision":
        raise LaeError(f"{dec_id} isn't a decision.")
    if doc.meta.get("status") != "proposed":
        raise LaeError(f"{dec_id} isn't waiting for anyone's yes: it's {doc.meta.get('status') or 'accepted'}.")
    doc.meta.update({"status": "accepted", "decided_by": said.by, "decided_at": ids.now_iso()})
    doc.save()
    register(store, said, "decision-accept", dec_id, f"accepted the decision {_named(doc.meta.get('title') or dec_id)}")
    return doc


def _acceptance_disputed(store: Store, dec_id: str, by: str) -> None:
    """The owner says the decision wasn't accepted: it's proposed again, if that acceptance still stands."""
    try:
        doc = store.find_doc(dec_id)
    except LaeError:
        return
    if doc.meta.get("status") == "accepted" and doc.meta.get("decided_by") == by:
        doc.meta.update({"status": "proposed", "decided_by": None, "decided_at": None})
        doc.save()


def pref_add(store: Store, text: str, said: Said, rule: bool = False, status: str = "adopted") -> tuple[Doc, str]:
    said.check(store)
    doc = store.project_doc
    pid = store.next_numbered("RULE" if rule else "PREF", doc)
    source = f"chat {said.session} {quote(said.quote)} {said.by}" if said.via != "app" else f"app {said.by}"
    block = Block(pid, text, {"status": status, "source": source, "since": ids.now_iso()})
    doc.put_block(block, section="Standing preferences", heading="Standing preferences and house rules")
    doc.save()
    register(store, said, "pref", pid, f"set a {'house rule' if rule else 'preference'}: {text}", was="retired")
    return doc, pid


def propose(store: Store, text: str, rule: bool, source: str, seen_in: str = "", plain: str = "") -> tuple[Doc, str]:
    """A preference or house rule the agent noticed (in code, docs or history); it waits for the owner to adopt it."""
    if not source:
        raise LaeError("Say where you saw it: --source \"code server/db.py\" (or docs <file>, history <range>).")
    doc = store.project_doc
    pid = store.next_numbered("RULE" if rule else "PREF", doc)
    fields = {"status": "proposed", "source": source, "since": ids.now_iso()}
    if seen_in:
        fields["seen_in"] = seen_in
    if plain:
        fields["plain"] = plain  # what the rule means for the owner, who adopts it or not
    doc.put_block(Block(pid, text, fields), section="Standing preferences", heading="Standing preferences and house rules")
    doc.save()
    return doc, pid


def pref_set(store: Store, pid: str, new_status: str, said: Said) -> Doc:
    said.check(store)
    doc, block = store.find_block(pid)
    if new_status == "adopted" and block.get("conflicts"):
        other = next((b for b in store.prefs() if b.id == block.get("conflicts")), None)
        if other and other.get("status") == "adopted":
            raise LaeError(f"{pid} conflicts with {other.id}. Retire {other.id} first.")
    was = block.get("status") or "proposed"
    block.fields["status"] = new_status
    _history(block, new_status, note=f"by {said.by}")
    doc.put_block(block)
    doc.save()
    register(store, said, "pref", pid, f"{new_status} the {'house rule' if pid.startswith('RULE-') else 'preference'} {_named(block.title)}",
             was=was)
    return doc


def must(store: Store, item_id: str, said: Said) -> Doc:
    said.check(store)
    if item_id.startswith("DEC-"):
        doc = store.find_doc(item_id)
        was = "true" if doc.meta.get("must") else ""
        doc.meta["must"] = True
        doc.save()
    else:
        doc, block = store.find_block(item_id)
        was = block.get("must") or ""
        block.fields["must"] = "true"
        doc.put_block(block)
        doc.save()
    title = doc.meta.get("title") if item_id.startswith("DEC-") else block.title
    register(store, said, "must", item_id, f"said {_named(title or item_id)} must never break", was=was)
    return doc


def learned(store: Store, lid: str, state: str, note: str, said: Said) -> Doc:
    # "open" takes an answer back: the statement waits in the review again.
    if state not in ("right", "corrected", "adopted", "rejected", "open"):
        raise LaeError("State must be right, corrected, adopted, rejected or open.")
    said.check(store)
    doc, block = store.find_block(lid)
    was = block.get("state") or "open"
    block.fields["state"] = state
    block.fields["reviewed"] = f"{ids.now_iso()} {said.by}" + (f" {quote(note)}" if note else "")
    doc.put_block(block)
    doc.save()
    if state == "open":
        for item in store.inbox:
            if (item.meta.get("request"), item.meta.get("ref"), item.meta.get("status")) == ("learned-corrected", lid, "open"):
                inbox_done(store, item.meta["id"])
    verdict = {"right": "confirmed what LAE learned", "corrected": "corrected what LAE learned", "adopted": "adopted as a house rule",
               "rejected": "said this isn't a house rule", "open": "took back the answer on what LAE learned"}[state]
    register(store, said, "learned", lid, f"{verdict}: {block.title}" + (f" ({note})" if note else ""), was=was)
    return doc


def health_set(store: Store, hid: str, state: str, log: str | None = None, evidence: str | None = None) -> Doc:
    """A health finding's state. "fixed" names the work that fixed it (a log entry, or a test run), so it never reads
    as fixed before the fix exists; each change is kept in its history for the owner's History."""
    if state not in ("open", "planned", "fixed", "accepted-risk"):
        raise LaeError("State must be open, planned, fixed or accepted-risk.")
    doc, block = store.find_block(hid)
    ref = ""
    if state == "fixed":
        if not (log or evidence):
            raise LaeError(f"Say which work fixed {hid}: `--log <LOG-ID>` (the entry of the fix, saved with its "
                           "checkpoint), or `--evidence <EV-ID>` (a test run that shows it).")
        if log:
            store.find_doc(log)  # an unknown entry is refused
            ref = log
        if evidence and not store.receipt(evidence):
            raise LaeError(f"No test run {evidence} (`lae list evidence`).")
        ref = ref or evidence
        block.fields["fixed_by"] = ref
    block.fields["state"] = state
    _history(block, state, ref)
    doc.put_block(block)
    doc.save()
    return doc


def health_edit(store: Store, hid: str, risk: str | None, plan: str | None, detail: str | None) -> Doc:
    """Change what a health finding says: its risk and plan are for the owner, its detail holds the code names."""
    if not hid.startswith("HEALTH-"):
        raise LaeError(f"Unknown health item `{hid}` (`lae list health`).")
    try:
        doc, block = store.find_block(hid)
    except LaeError:
        raise LaeError(f"Unknown health item `{hid}` (`lae list health`).") from None
    if not any(x is not None for x in (risk, plan, detail)):
        raise LaeError("Say what to change: --risk, --plan or --detail.")
    if risk is not None:
        block.title = risk
    if plan is not None:
        block.fields["plan"] = plan
    if detail is not None:
        block.fields["detail"] = detail
    doc.put_block(block)
    doc.save()
    return doc


# ----- agreed versions -----

def _versions_dir(store: Store, key: str, kind: str):
    if kind == "flow":
        return store.lae / "map" / "flows" / "versions", key
    if kind == "spec":
        return store.feature(key).folder / "versions", "spec"
    plan = store.plan(key)
    return plan.path.parent / "versions", "plan"


def _version(store: Store, key: str, kind: str, n: int) -> Doc:
    folder, stem = _versions_dir(store, key, kind)
    path = folder / f"{stem}-v{n}.md"
    if not path.is_file():
        raise LaeError(f"No version {n} of {key} {kind}.")
    return load(path)


def versions(store: Store, key: str, kind: str) -> list[Doc]:
    folder, stem = _versions_dir(store, key, kind)
    return sorted((load(p) for p in folder.glob(f"{stem}-v*.md")), key=lambda d: d.meta["version"])


def plan_gaps(plan: Doc) -> list[str]:
    """What a plan still lacks before the owner can approve it: what it does, its steps, and its cost (a cost, "none",
    or what isn't known yet). An empty template must not collect a go-ahead."""
    gaps = []
    if not (plan.meta.get("summary") or plan.section("In short").strip()):
        gaps.append("what it does, in short")
    if not plan.blocks("Steps"):
        gaps.append("its steps")
    if not plan.section("Cost").strip():
        gaps.append("what it costs, or that the cost isn't known yet")
    return gaps


# Who agrees or approves each kind of version, besides the owner: someone project.md lists as approving its area.
AREAS = {"spec": "requirements", "plan": "plans", "flow": "flows"}


def freeze(store: Store, key: str, kind: str, said: Said, only: list[str] | None = None) -> Doc:
    said.check(store)
    if kind in AREAS:
        said.may_decide(store, AREAS[kind], "agrees what a feature should do" if kind == "spec" else f"approves a {kind}")
    if kind == "flow":
        source = load(store.lae / "map" / "flows" / f"{key}.md")
        snapshot = "\n".join(source.lines)
    elif kind == "spec":
        feature = store.feature(key)
        open_qs = [q for q in feature.questions() if q.get("status") in ("open", "assumed", "kept-open")]
        ids_ = {b.id for b in feature.reqs()}
        if only and not set(only) <= ids_:
            raise LaeError(f"{', '.join(sorted(set(only) - ids_))} isn't a requirement of {key}.")
        # Agreeing a spec agrees what the owner agreed to: these requirements (`--only`), or every draft, but never one
        # adoption wrote about work that already existed, which the owner confirms on its own.
        from .adopt import adoption_requirements
        existing = set() if only else adoption_requirements(store)
        for block in feature.reqs():
            if only and block.id not in only or block.id in existing:
                continue
            if block.get("agreement") in ("draft", "changed", "", None):
                block.fields["agreement"] = "agreed"
                _history(block, "agreed", f"{key} spec")
                feature.doc.put_block(block)
        feature.doc.save()
        reqs = [b for b in load(feature.doc.path).blocks("What it should do") if b.get("agreement") != "dropped"]
        snapshot = "\n".join("\n".join(b.render()) + "\n" for b in reqs)
        if open_qs:
            snapshot += "\n## Questions at the time\n" + "\n".join(f"- {q.id} · {q.title} ({q.get('status')})" for q in open_qs)
    elif kind == "plan":
        plan = store.plan(key)
        missing = plan_gaps(plan)
        if missing:
            raise LaeError(f"The plan for {key} isn't finished ({', '.join(missing)}), so it can't be approved yet. "
                           "Your agent fills it in first.")
        snapshot = "\n".join(plan.lines)
    else:
        raise LaeError("Freeze a `spec`, a `plan` or a `flow`.")
    existing = versions(store, key, kind)
    n = (existing[-1].meta["version"] + 1) if existing else 1
    folder, stem = _versions_dir(store, key, kind)
    meta = {"kind": f"{kind}-version", "key": key, "version": n, "frozen_at": ids.now_iso(), "frozen_by": said.by,
            "via": said.via}
    if kind == "flow":  # the diagram's rows, so an approved version is drawn as it was approved
        meta["parts"] = source.meta.get("parts") or []
    if said.via != "app":
        meta.update({"recorded": said.session, "quote": said.quote})
    doc = Doc(folder / f"{stem}-v{n}.md", meta, snapshot.splitlines())
    doc.meta["sha256"] = body_hash(doc)
    doc.save()
    if kind == "plan":  # approving a plan agrees the requirements its steps cover
        agree_covered(store, [rid for b in store.plan(key).blocks("Steps") for rid in b.items("covers")], f"{key} plan v{n}")
    what = (f"agreed what {store.feature(key).title} should do (version {n})" if kind == "spec"
            else f"approved version {n} of {_plan_name(store, key) if kind == 'plan' else _flow_name(store, key)}")
    register(store, said, "freeze", f"{key}:{kind}:{n}", what)
    return doc


def acted_on(store: Store, key: str, kind: str, version: Doc) -> list[Doc]:
    """The work the agent started on an approved or agreed version; once there is any, it can't be withdrawn (W1)."""
    frozen_at = str(version.meta["frozen_at"])
    feature_slug = store.feature(key).slug if kind == "spec" else None
    # `>=`: times have one-second precision, and work started in the freeze's second still came after it. A flow is
    # acted on by work that names it (`flow: <id>@v<n>`).
    return [d for d in store.log if str(d.meta.get("started", "")) >= frozen_at and
            ({feature_slug, key} & set(listed(d.meta.get("features"))) or key in " ".join(d.meta.get("steps") or [])
             or (kind == "flow" and str(d.meta.get("flow") or "").startswith(key + "@")))]


def unfreeze(store: Store, key: str, kind: str, n: int, said: Said) -> Doc:
    said.check(store)
    said.may_decide(store, AREAS[kind], "withdraws an agreement" if kind == "spec" else "withdraws an approval")
    doc = _version(store, key, kind, n)
    if doc.meta.get("withdrawn"):
        raise LaeError(f"Version {n} is already withdrawn.")
    acted = acted_on(store, key, kind, doc)
    if acted:
        raise LaeError(f"Your agent has already started on version {n} ({acted[0].meta['id']}). Changing your mind now "
                       "is a change request: say what should change instead.")
    doc.meta["withdrawn"] = f"{ids.now_iso()} {said.by}"
    doc.save()
    if kind == "spec":
        _agreement_follows_versions(store, key)
    what = (f"withdrew agreeing to version {n} of what {store.feature(key).title} should do" if kind == "spec"
            else f"withdrew approving version {n} of {_plan_name(store, key) if kind == 'plan' else _flow_name(store, key)}")
    register(store, said, "unfreeze", f"{key}:{kind}:{n}", what)
    return doc


def body_hash(doc: Doc) -> str:
    return hashlib.sha256("\n".join(doc.lines).strip("\n").encode()).hexdigest()


def frozen_ok(doc: Doc) -> bool:
    return body_hash(doc) == doc.meta.get("sha256")


def diff(store: Store, key: str, kind: str, a: int | None, b: int | None) -> list[str]:
    vs = versions(store, key, kind)
    if not vs:
        raise LaeError(f"{key} has no agreed {kind} yet.")

    def reqs_of(doc: Doc) -> dict[str, str]:
        return {blk.id: blk.title for blk in doc.blocks()}

    old = _version(store, key, kind, a) if a else vs[-1]
    if b:
        new_reqs = reqs_of(_version(store, key, kind, b))
    elif kind == "spec":
        new_reqs = {blk.id: blk.title for blk in store.feature(key).reqs() if blk.get("agreement") != "dropped"}
    else:
        return ["Plans and flows are compared as text: `lae show " + key + " --version N`."]
    old_reqs = reqs_of(old)
    lines = []
    for rid in sorted(set(old_reqs) | set(new_reqs), key=lambda x: (len(x), x)):
        if rid not in old_reqs:
            lines.append(f"+ {rid} · {new_reqs[rid]} (new)")
        elif rid not in new_reqs:
            lines.append(f"- {rid} · {old_reqs[rid]} (removed)")
        elif old_reqs[rid] != new_reqs[rid]:
            lines.append(f"~ {rid}: “{old_reqs[rid]}” → “{new_reqs[rid]}”")
    return lines or ["No changes."]


# ----- inbox -----

def inbox_add(store: Store, request: str, text: str, by: str, ref: str = "", image: str = "") -> Doc:
    """A request for the agent. `image`: a screenshot the owner attached, under `.lae/attachments/`, named so the agent
    looks at it."""
    title = text if len(text) <= 60 else text[:58].rsplit(" ", 1)[0] + "…"  # whole words, as the idea's title is
    doc = create_dated(store, "IN", "inbox", title or request,
                       {"kind": "request", "request": request, "ref": ref, "by": by, "at": ids.now_iso(), "status": "open"}
                       | ({"image": f".lae/attachments/{image}"} if image else {}), [])
    doc.lines = [text]
    doc.save()
    return doc


def inbox_done(store: Store, in_id: str) -> Doc:
    doc = store.find_doc(in_id)
    doc.meta["status"] = "done"
    doc.meta["handled_at"] = ids.now_iso()
    doc.save()
    return doc
