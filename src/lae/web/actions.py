"""What the owner's clicks and forms in the web app do: each calls the same core as the CLI, as `via app`."""

from __future__ import annotations

import base64
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

from .. import ids, playbook, statements as st, studies, workflows
from ..paths import LaeError, git, read_json, write_json
from ..statements import Said
from ..status import parse_confirmation
from ..store import Store, create_feature, is_client
from ..work import record_commit, record_files

CHANNELS = {"email", "call", "message", "in-person", "chat"}


def owner() -> Said:
    return Said(by="owner", via="app")


def person_said(store: Store, who: str, via: str, words: str) -> Said:
    """A statement the owner enters for someone. Their own click is `via app`; a client's answer relayed by the
    owner names its channel and is marked as entered in the web app, so it needs no separate check."""
    if who in ("owner", "you", ""):
        return owner()
    if who not in store.people():
        raise LaeError(f"`{who}` isn't one of the people in the project brief.")
    if via == "self":
        return Said(by="owner", via="app", on_behalf=who)
    if via not in CHANNELS:
        raise LaeError("Say how they told you: email, call, message or in person.")
    return Said(by=who, via=via, session="web-app", quote=words)


def unchanged(path, seen: str | None) -> None:
    from .state import rev
    if seen and rev(path) != seen:
        raise LaeError("This changed since you opened it, so nothing was saved. The page now shows the latest version; "
                       "check it and try again.")


def save_owner_incident(store: Store, data: dict) -> str:
    """Save or resume the same report. The API holds the project write lock around this call.

    A retry key is not a content match: two explicitly started reports can say the same thing.
    Keep the key with the receipt so losing an HTTP response or restarting the server cannot
    turn the same submission into a second incident.
    """
    from ..store import INCIDENT_SECTIONS, create_dated

    text = data["text"].strip()
    if not text:
        raise LaeError("Say what happened.")
    place, picture = data.get("on") or "unsure", data.get("image")
    if place not in ("unsure", "live", "local"):
        raise LaeError("Choose where it happened.")
    token = data.get("submission")
    doc = None
    submission = {}
    if token is not None:
        if not isinstance(token, str) or not re.fullmatch(r"[a-f0-9]{32}", token):
            raise LaeError("The report reference wasn’t valid. Reload the page before starting another report.")
        saved_hash = hashlib.sha256(json.dumps([text, place, picture], ensure_ascii=True,
                                               separators=(",", ":")).encode()).hexdigest()
        submission = {"incident_submission": token, "incident_submission_hash": saved_hash}
        doc = next((log for log in store.log if log.meta.get("incident_submission") == token), None)
        if doc and doc.meta.get("incident_submission_hash") != saved_hash:
            raise LaeError("That reference already belongs to a different report. Check History.")
    if doc is None:
        image = save_image(store, "incident", picture)
        doc = create_dated(store, "LOG", "log", " ".join(text.split())[:80],
                           {"kind": "log", "type": ["incident"], "outcome": "in-progress",
                            "origin": "work", "summary": text, "features": [], "delivers": [],
                            "checked": [], "evidence": [], "reported_by": "owner", "on": place,
                            "started": ids.now_iso()} | submission | ({"image": image} if image else {}),
                           INCIDENT_SECTIONS, monthly=True)
    if not doc.section("What happened"):
        doc.set_section("What happened", text)
        doc.save()
    record = doc.meta["id"]
    where = {"live":"on the live version", "local":"on your computer",
             "unsure":"not sure where, maybe the live version"}.get(place, f"on {place}")
    note = f"Incident {where}: {text}"
    # A previous attempt can have saved the log but failed before writing the agent's notice.
    # A completed notice for the same record is never reopened or written twice.
    notice = next((item for item in store.inbox if item.meta.get("request") == "incident" and item.meta.get("ref") == record), None)
    if notice is None:
        st.inbox_add(store, "incident", note, "owner", record, doc.meta.get("image") or "")
    elif not notice.lines and notice.meta.get("status") == "open":
        notice.lines = [note]
        notice.save()
    return record


def save_owner_idea(store: Store, data: dict) -> str:
    """One feature and one agent notice per UI submission, even if the HTTP reply never arrives."""
    text = data["text"].strip()
    if not text:
        raise LaeError("Write your idea first.")
    title = text if len(text) <= 60 else text[:58].rsplit(" ", 1)[0] + "…"
    token = data.get("submission")
    receipt = feature = None
    if token is not None:
        if not isinstance(token, str) or not re.fullmatch(r"[a-f0-9]{32}", token):
            raise LaeError("The idea reference isn’t valid. Check Features.")
        receipt = (token, hashlib.sha256(text.encode()).hexdigest())
        feature = next((f for f in store.features if f.doc.meta.get("idea_submission") == token), None)
        if feature and feature.doc.meta.get("idea_submission_hash") != receipt[1]:
            raise LaeError("That reference already belongs to a different idea. Check Features.")
    if feature is None:
        feature = create_feature(store, title, free_key(store, title), text, stage="idea", source="app owner",
                                 idea_receipt=receipt)
    notice = next((d for d in store.inbox if d.meta.get("request") == "idea" and d.meta.get("ref") == feature.key), None)
    if notice is None:
        if not feature.doc.section("Why"):
            feature.doc.set_section("Why", "The owner's idea, saved in the web app.")
            feature.doc.save()
        st.inbox_add(store, "idea", title, "owner", feature.key)
    elif not notice.lines and notice.meta.get("status") == "open":
        notice.lines = [title]
        notice.save()
    return feature.key


def run(store: Store, data: dict) -> str | dict[str, str]:
    a = data.get("action")
    before = record_files(store.p)
    if data.get("rev"):
        unchanged(target_file(store, data), data["rev"])
    msg = "Saved"
    record = None
    queued = "Saved · waiting for agent"
    if a == "answer":
        qid, text = data["id"], data.get("answer", "").strip()
        if not text:
            raise LaeError("Choose an answer first.")
        said = person_said(store, data.get("who", "owner"), data.get("via", ""), text)
        st.answer(store, qid, text, said)
        st.inbox_add(store, "answer", f"{qid} answered: {text}", said.by, qid)
        msg = queued
    elif a == "keep-open":
        st.answer(store, data["id"], "", None, keep_open=True)
        msg = "Kept open"
    elif a == "confirm":
        said = person_said(store, data.get("who", "owner"), data.get("via", ""), data.get("note") or "it works")
        st.confirm(store, data["id"], True, data.get("note", ""), said, data.get("on") or "local")
        # Every action reaches the agent (S10: an "It works" never did, so the next reply didn't mention it).
        _doc, block = store.find_block(data["id"])
        st.inbox_add(store, "works", f"It works: {block.title}" + (f" ({data['note']})" if data.get("note") else ""),
                     said.by, data["id"])
        msg = queued
    elif a == "problem":
        image = save_image(store, data["id"], data.get("image"))
        on = data.get("on") or "local"
        st.confirm(store, data["id"], False, data["text"], owner(), on, image)
        # Where the owner saw it reaches the agent: one on the live version is an incident (stabilise first).
        where = {"live": " (seen on the live version)", "unsure": " (not sure where: maybe the live version)"}.get(on, "")
        st.inbox_add(store, "problem", f"{data['id']}: {data['text']}{where}", "owner", data["id"], image or "")
        msg = queued
    elif a == "takeback":
        _doc, block = store.find_block(data["id"])
        live = [x for x in block.items("confirmations") if (c := parse_confirmation(x)) and not c.retracted]
        if not live:
            raise LaeError("There's nothing to take back.")
        st.retract(store, data["id"], live[-1].split(" ")[0], data.get("why") or "taken back in the web app", owner())
        # The "It works" still waiting for the agent goes, and the take back takes its place (S9: a check-up reported
        # an "It works" the owner had taken back).
        for item in store.inbox:
            if item.meta.get("status") == "open" and item.meta.get("request") == "works" and item.meta.get("ref") == data["id"]:
                st.inbox_done(store, item.meta["id"])
        st.inbox_add(store, "takeback", f"You took back \u201cIt works\u201d: {block.title}", "owner", data["id"])
        msg = queued
    elif a == "ack":
        st.ack(store, data["id"], owner())
    elif a == "ack-wrong":
        shown = next((x for x in st.unacknowledged(store) if x["id"] == data["id"]), None)
        disputed = st.dispute(store, data["id"])
        if shown and shown["kind"] == "workflow-install":
            msg = str(disputed.block(data["id"]).get("effect") or queued)
        elif shown and shown["kind"] == "workflow-approve":
            msg = workflow_taken_back(store, shown["ref"])
    elif a == "agree":
        said = person_said(store, data.get("who", "owner"), data.get("via", ""), "agreed")
        doc = st.freeze(store, data["key"], "spec", said)
        st.inbox_add(store, "agreed", f"Version {doc.meta['version']} of {data['key']} agreed", said.by, data["key"])
        msg = queued
    elif a == "withdraw-agree":
        n = shown_version(store, data["key"], "spec", data)
        st.unfreeze(store, data["key"], "spec", n, owner())
        withdrawn(store, "agreed", data["key"], f"You withdrew the agreement on version {n} of {data['key']}")
        msg = "Agreement withdrawn"
    elif a == "approve-plan":
        doc = st.freeze(store, data["key"], "plan", owner())
        st.inbox_add(store, "plan-approved", f"You approved the {data['key']} plan (version {doc.meta['version']})", "owner", data["key"])
        msg = queued
    elif a == "withdraw-plan":
        n = shown_version(store, data["key"], "plan", data)
        st.unfreeze(store, data["key"], "plan", n, owner())
        withdrawn(store, "plan-approved", data["key"], f"You withdrew approval of the {data['key']} plan (version {n})")
        msg = "Approval withdrawn"
    elif a == "plan-changes":
        st.plan_changes(store, data["key"], data["text"], owner())
        st.inbox_add(store, "plan-changes", data["text"], "owner", data["key"])
        msg = queued
    elif a == "approve-flow":
        doc = st.freeze(store, data["id"], "flow", owner())
        st.inbox_add(store, "flow-approved", f"You approved the flow {data['id']} (version {doc.meta['version']})", "owner", data["id"])
        msg = queued
    elif a == "withdraw-flow":
        n = shown_version(store, data["id"], "flow", data)
        st.unfreeze(store, data["id"], "flow", n, owner())
        withdrawn(store, "flow-approved", data["id"], f"You withdrew approval of the flow {data['id']} (version {n})")
        msg = "Approval withdrawn"
    elif a == "feature-stage":
        # The feature menu (web-app.md, Feature menu): pause, drop (an idea: delete) or bring back, with a reason; the
        # feature keeps its history, and the agent is told.
        f = store.feature(data["key"])
        why, to = " ".join(str(data.get("why") or "").split()), data.get("to")
        if to not in ("pause", "drop", "bring-back") or (to != "bring-back" and not why):
            raise LaeError("Choose pause, drop or bring back, and say why in a few words.")
        if to == "drop":
            msg = "Idea deleted" if f.stage == "idea" else "Dropped"
            st.drop(store, f.key, why, owner())
            # An idea the agent hasn't drafted yet is no longer to be drafted.
            for item in store.inbox:
                if (item.meta.get("request"), item.meta.get("ref"), item.meta.get("status")) == ("idea", f.key, "open"):
                    st.inbox_done(store, item.meta["id"])
        else:
            back = "idea" if not f.reqs() else "defining"
            st.stage(store, f.key, "paused" if to == "pause" else back, owner(), why)
            msg = "Paused" if to == "pause" else "Brought back"
        st.inbox_add(store, f"feature-{to}", f"{msg}: {f.title}" + (f" ({why})" if why else ""), "owner", f.key)
    elif a == "undo-request":
        st.inbox_add(store, "undo", f"Undo “{data.get('title') or data['id']}”", "owner", data["id"])
        msg = queued
    elif a == "reasons":
        n = 0
        for dec_id, text in (data.get("reasons") or {}).items():
            if text.strip():
                st.reason(store, dec_id, text.strip(), owner())
                n += 1
        if not n:
            raise LaeError("Nothing to save yet.")
    elif a == "decision-accept":
        doc = st.accept_decision(store, data["id"], owner())
        st.inbox_add(store, "decision-accepted", f"You accepted the decision “{doc.meta.get('title')}”", "owner", data["id"])
        msg = "Accepted · waiting for agent"
    elif a == "decision-not-this":
        # The recommendation stays proposed: the agent reads why and proposes another, or drops it.
        why = (data.get("why") or "").strip()
        if not why:
            raise LaeError("Say why not first.")
        if store.find_doc(data["id"]).meta.get("status") != "proposed":
            raise LaeError("This decision isn't waiting for you any more. The page now shows where it stands.")
        st.inbox_add(store, "decision-not-this", why, "owner", data["id"])
        msg = queued
    elif a == "draft-reasons":
        st.inbox_add(store, "draft-reasons", "Draft the missing reasons for the decisions", "owner")
        msg = queued
    elif a == "pref":
        st.pref_set(store, data["id"], data["to"], owner())
    elif a == "learn":
        st.learned(store, data["id"], data["to"], data.get("note", ""), owner())
        if data["to"] == "corrected":
            st.inbox_add(store, "learned-corrected", f"{data['id']} isn't quite right", "owner", data["id"])
        elif data["to"] in ("right", "adopted", "rejected"):
            verdict = {"right": "is right", "adopted": "becomes a house rule", "rejected": "isn't a rule to keep"}[data["to"]]
            st.inbox_add(store, "learned", f"What LAE learned ({data['id']}) {verdict}", "owner", data["id"])
        msg = queued if data["to"] != "open" else msg
    elif a == "playbook":
        playbook.set_status(store, data["id"], "approved" if data["to"] == "approved" else "later")
        if data["to"] == "approved":
            st.inbox_add(store, "playbook-approved", f"You approved the playbook change {data['id']}", "owner", data["id"])
            msg = queued
    elif a == "study-adopt":
        # Why it can't be adopted, in the owner's words, before `adopt` adds the details meant for the agent.
        blockers = studies.review(store, studies.find(store, data["id"])).blockers
        if blockers:
            raise LaeError(" ".join(blockers))
        done = studies.adopt(store, data["id"], owner(), data.get("option"), data.get("fp"))
        st.inbox_add(store, "study-adopted", f"You adopted “{done.decision.meta['title']}” from a study", "owner", data["id"])
        msg = queued
    elif a == "study-aside":
        why = data.get("why", "").strip()
        studies.set_aside(store, data["id"], why, data.get("decision") or None, owner())
        kept = {"keep": " Its decision stays.", "withdraw": " Its decision is withdrawn."}.get(data.get("decision"), "")
        st.inbox_add(store, "study-set-aside", f"You set aside a study: {why.rstrip('.')}.{kept}", "owner", data["id"])
        msg = queued
    elif a == "study-read":
        studies.read(store, data["id"], owner())
        msg = "Marked as read"
    elif a == "study-ask":
        studies.ask(store, data["id"], int(data.get("step") or 1), data["text"], owner())
        st.inbox_add(store, "study-question", data["text"], "owner", data["id"])
        msg = queued
    elif a.startswith("workflow-"):
        msg = workflow_action(store, a, data)
    elif a == "idea":
        record = save_owner_idea(store, data)
        msg = queued
    elif a == "incident":
        record = save_owner_incident(store, data)
        msg = queued
    elif a == "report-sent":
        from ..views import save_sent_report
        save_sent_report(store, data["text"], data.get("to") or store_client(store), data.get("via") or "email")
    elif a == "settings":
        settings = store.settings
        name, value = data["name"], data["value"]
        if name == "recording" and value in ("assisted", "on-request", "paused"):
            settings["recording"]["mode"] = value
            write_json(store.p.local / "mode.json", {"mode": value})
        elif name == "checkpoints" and value in ("auto", "ask", "off"):
            settings["workflow"]["checkpoints"] = value
        elif name == "planFor" and value in ("off", "small", "medium", "large"):
            settings["workflow"]["plan_for"] = value
        elif name == "backup" and value in ("on", "off"):
            settings["workflow"]["push"] = value == "on"
        elif name == "originals" and value in ("local", "project"):
            settings["privacy"]["raw_sources"] = value
        else:
            raise LaeError(f"Unknown setting {name}.")
        store.save_settings(settings)
    elif a == "seen":
        web = read_json(store.p.local / "web.json", {})
        web["lastSeen"] = ids.now_iso()
        write_json(store.p.local / "web.json", web)
        return "Marked as seen"
    else:
        raise LaeError(f"Unknown action `{a}`.")
    after = record_files(store.p)
    written = [store.p.root / rel for rel in before.keys() | after.keys() if before.get(rel) != after.get(rel)]
    try:
        record_commit(store, written, f"web app: {a} {data.get('id') or data.get('key') or ''}".strip())
    except LaeError:
        if not record:
            raise
        pending = store.p.local / "pending-records.json"
        write_json(pending, sorted(set(read_json(pending, [])) | {store.p.rel(path) for path in written}))
        msg = ("Idea" if a == "idea" else "Report") + " saved · checkpoint pending"
    return {"message": msg, "record": record} if record else msg


def workflow_action(store: Store, a: str, data: dict) -> str:
    """The owner's decisions on a workflow's page (workflows.md §4, §8). Approve sends back what the page showed
    (`binding`), so LAE refuses if the workflow, the branch or the commit changed since, or if the page belongs to
    another checkout."""
    wf = workflows.find(store, data["id"])
    if a == "workflow-install":
        version = data.get("version")
        if type(version) is not int or version < 1:
            raise LaeError("Select the approved version to install.")
        result = workflows.install(store, wf.id, version, owner(), workflow_binding(data))
        return f"Installed version {result['version']}. Nothing ran."
    if a == "workflow-approve":
        seen = workflow_binding(data)
        try:
            result = workflows.approve(store, wf.id, owner(), seen)
        except LaeError as e:
            plain = approve_refused(store, wf.id, seen)
            if plain:
                raise plain from e
            raise
        st.inbox_add(store, "workflow-approved", f"You approved version {result['version']} of the workflow “{wf.title}”",
                     "owner", wf.id)
        return f"Version {result['version']} approved."
    if a == "workflow-bring-back":
        # A proposal the owner set aside waits for them again, checked as when the agent first proposed it.
        try:
            workflows.propose(store, wf.id)
        except LaeError as e:
            busy = sum(1 for w in workflows.waiting(store) if w.id != wf.id)
            raise LaeError(f"{busy} workflows already wait for you. Decide on one of them first, then bring this back."
                           if busy >= workflows.MAX_WAITING else
                           "This version needs work from your agent before it can come back. Ask your agent to look at it.") from e
        return "Waiting for you again"
    if a == "workflow-changes":
        text = (data.get("text") or "").strip()
        if not text:
            raise LaeError("Write what should change first.")
        st.inbox_add(store, "workflow-changes", text, "owner", wf.id)
        return "Saved · waiting for agent"
    if a == "workflow-decline":
        seen = workflow_binding(data) if data.get("binding") else None
        declined = workflows.decline(store, wf.id, owner(), seen)
        st.inbox_add(store, "workflow-declined", f"You declined the workflow “{wf.title}”", "owner", wf.id)
        if workflows.changed_copies(store, declined):
            return ("Declined · its instructions in your coding apps were changed outside LAE and still differ from "
                    "the version in use (see What your agent reads)")
        return "Declined"
    if a == "workflow-not-now":
        workflows.not_now(store, wf.id, owner())
        return "Set aside"
    if a == "workflow-retire":
        why = (data.get("why") or "").strip()
        if not why:
            raise LaeError("Say why you're retiring it first.")
        try:
            workflows.retire(store, wf.id, why, owner())
        except LaeError as e:
            if edited_copy(store, wf.id):
                raise LaeError(EDITED_COPY) from e
            raise
        st.inbox_add(store, "workflow-retired", f"You retired the workflow “{wf.title}”: {why}", "owner", wf.id)
        return "Retired · waiting for agent"
    raise LaeError(f"Unknown action `{a}`.")


def workflow_binding(data: dict) -> workflows.Seen:
    fields = data.get("binding")
    if not isinstance(fields, dict) or set(fields) != {"root", "branch", "head", "workflow", "skill"} or \
            not all(isinstance(value, str) for value in fields.values()) or not fields["root"]:
        raise LaeError("This page doesn't identify the version. Reload it, then try again.")
    return workflows.Seen(**fields)


EDITED_COPY = ("Its instructions were changed outside LAE (see What your agent reads), so LAE left everything as it was. "
               "Ask your agent to keep the change as a new version or to undo it, then try again.")


def edited_copy(store: Store, wf_id: str) -> bool:
    return any(c["state"] in ("changed", "unexpected") for c in workflows.installed_state(store, workflows.find(store, wf_id)))


def approve_refused(store: Store, wf_id: str, seen: workflows.Seen) -> LaeError | None:
    """Why Approve was refused, in the owner's words and with what to do next, where LAE's own reason names files
    or commands, or would call the workflow changed when only other work was saved while the page was open."""
    root = store.p.root
    if Path(seen.root).resolve() != root.resolve():
        return None
    wf = workflows.find(store, wf_id)
    proposed, fp = wf.meta.get("proposed"), workflows.fingerprints(wf)
    if not proposed:
        return LaeError("This workflow isn't waiting for your yes any more, so approval was not saved. The page now shows "
                        "where it stands.")
    if (seen.workflow, seen.skill) != (fp["workflow"], fp["skill"]):
        return LaeError("This workflow changed since you opened it, so approval was not saved. The page now shows the "
                        "latest version: look at it again, then approve.")
    if (seen.branch, seen.head) != (git(root, "branch", "--show-current", check=False).strip(),
                                    git(root, "rev-parse", "HEAD", check=False).strip()):
        return LaeError("Other work was saved in the project while this page was open, so approval was not saved. This "
                        "workflow is the same: review it again, then approve.")
    if (proposed.get("workflow"), proposed.get("skill")) != (fp["workflow"], fp["skill"]):
        return LaeError("Your agent changed this workflow after suggesting it, so approval was not saved. Ask your agent "
                        "to suggest it again.")
    return None


def workflow_taken_back(store: Store, ref: str) -> str:
    """What taking back an approval of a workflow did (workflows.md §4): the version before it is in use again, a
    later approval stands, or nothing is installed."""
    from .state import kept_copies
    wf_id, _, v = ref.partition("@v")
    wf = workflows.find(store, wf_id)
    inst = wf.installed()
    now = int(inst["version"]) if inst else 0
    if not now:
        if kept_copies(store, wf, int(v)):
            return "Approval taken back · a copy edited by hand is still installed"
        return "Approval taken back · your agent no longer uses it"
    if now != int(v):
        return f"Approval taken back · version {now} is in use{' again' if now < int(v) else ''}"
    return "Approval taken back · your agent will take it out of your coding apps"


def target_file(store: Store, data: dict):
    """The record an approval or answer is about, so its revision can be compared with what the page showed."""
    a = data["action"]
    if a in ("answer", "agree", "keep-open"):
        return (store.feature_of(data["id"]) if a != "agree" else store.feature(data["key"])).doc.path
    if a == "approve-plan":
        return store.plan(data["key"]).path
    if a == "approve-flow":
        return store.lae / "map" / "flows" / f"{data['id']}.md"
    if a == "decision-accept":
        return store.find_doc(data["id"]).path
    if a == "playbook":
        return next(d.path for d in playbook.proposals(store) if d.meta["id"] == data["id"])
    raise LaeError(f"`{a}` doesn't take a revision.")


def shown_version(store: Store, key: str, kind: str, data: dict) -> int:
    """The version the page offered to withdraw, else the latest one still standing (not one withdrawn before)."""
    if data.get("v"):
        return int(data["v"])
    standing = [v for v in st.versions(store, key, kind) if not v.meta.get("withdrawn")]
    if not standing:
        raise LaeError("There's nothing to withdraw.")
    return standing[-1].meta["version"]


def store_client(store: Store) -> str:
    return next((pid for pid, p in store.people().items() if is_client(p)), "owner")


def free_key(store: Store, title: str) -> str:
    """A feature key from the title's initials (Reminder emails → RE), made unique."""
    words = [w for w in re.findall(r"[A-Za-z]+", title.upper()) if w not in ("A", "AN", "THE", "AND", "OF", "FOR", "TO")]
    base = ("".join(w[0] for w in words[:3]) or "ID")
    if len(base) < 2:
        base = (words[0][:2] if words and len(words[0]) > 1 else "ID")
    used = {f.key for f in store.features} | {d.meta.get("key") for d in store.system_plans()}
    if base not in used:
        return base
    for n in range(2, 100):
        key = (base[:3] + str(n))[:4]
        if re.fullmatch(r"[A-Z]{2,4}", key) and key not in used:
            return key
    for a in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        if base[:3] + a not in used:
            return base[:3] + a
    raise LaeError("Couldn't find a free key for this idea.")


def withdrawn(store: Store, approval: str, ref: str, text: str) -> None:
    """A withdrawn approval reaches the agent as one: the approval it may not have handled yet is closed (it would
    start the work), and a request says to stop and ask."""
    for item in store.inbox:
        if (item.meta.get("request"), item.meta.get("ref"), item.meta.get("status")) == (approval, ref, "open"):
            st.inbox_done(store, item.meta["id"])
    st.inbox_add(store, "withdrawn", f"{text}: stop and ask before going on", "owner", ref)


def save_image(store: Store, rid: str, data_url: str | None) -> str:
    if not data_url:
        return ""
    m = re.match(r"data:image/(png|jpeg|gif|webp);base64,(.+)$", data_url, re.S)
    if not m:
        raise LaeError("The screenshot must be a PNG, JPEG, GIF or WebP image.")
    raw = base64.b64decode(m.group(2))
    if len(raw) > 5_000_000:
        raise LaeError("The screenshot is larger than 5 MB.")
    folder = store.lae / "attachments"
    folder.mkdir(exist_ok=True)
    stem, ext = f"{rid}-{datetime.now():%y%m%d-%H%M%S}", "jpg" if m.group(1) == "jpeg" else m.group(1)
    # Two screenshots in the same second (two reports from two tabs) each keep their own file; none is overwritten.
    for n in range(1, 1000):
        name = f"{stem}.{ext}" if n == 1 else f"{stem}-{n}.{ext}"
        try:
            with open(folder / name, "xb") as f:
                f.write(raw)
            return name
        except FileExistsError:
            continue
    raise LaeError("Couldn't find a free name for the screenshot.")
