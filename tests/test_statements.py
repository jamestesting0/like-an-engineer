"""Recording what people said (model.md §16), versions (§7) and the record merger (§18)."""

import subprocess

import pytest

from conftest import SESSION


def test_a_statement_from_chat_needs_the_session_and_their_words(repo):
    out = repo.lae("confirm", "ORD-1", "works", "--by", "owner", "--via", "chat", "--on", "local", ok=False)
    assert "--session" in out and "--quote" in out


def test_the_cli_never_records_a_click_in_the_app(repo):
    """Only the web app, where the person clicks themselves, records `via app`."""
    out = repo.lae("confirm", "ORD-1", "works", "--by", "owner", "--via", "app", "--on", "local", ok=False)
    assert "invalid choice" in out
    out = repo.lae("confirm", "ORD-1", "works", "--by", "owner", "--on", "local", ok=False)
    assert "--via" in out


def test_only_declared_people_make_statements(repo):
    out = repo.lae("confirm", "ORD-1", "works", "--by", "dana", "--on", "local", *SESSION, ok=False)
    assert "isn't one of the people" in out


def waiting(repo) -> list[dict]:
    from lae.statements import unacknowledged
    return unacknowledged(repo.store())


def test_every_statement_the_agent_records_waits_for_the_owner(repo):
    """Answers, confirmations, agreements, stage changes, drops, reasons, preferences: all of them."""
    from conftest import built
    built(repo, "ORD-1")
    before = len(waiting(repo))  # the fixture's own agreement
    repo.lae("confirm", "ORD-1", "works", "--by", "owner", "--on", "local", *SESSION)
    repo.lae("stage", "ORD", "building", "--by", "owner", *SESSION)
    repo.lae("drop", "ORD-2", "Not needed after all", "--by", "owner", *SESSION)
    repo.lae("pref", "add", "Keep it short", "--by", "owner", *SESSION)
    kinds = [w["kind"] for w in waiting(repo)][before:]
    assert kinds == ["confirm", "stage", "drop", "pref"]
    assert all(w["quote"] == "yes" and w["session"] == "claude-code:test-session" for w in waiting(repo))


def test_what_the_agent_recorded_reads_in_plain_words_without_record_keys(repo):
    """The owner checks these in the web app and in `lae list statements`. They used to read "approved the plan for
    ORD", "said ORD-1 works", "moved Order a cake to building", "adopted RULE-1" and "approved the flow
    someone-orders-a-cake", which an owner who doesn't code can't check."""
    import re
    from conftest import built
    built(repo, "ORD-1")
    repo.lae("confirm", "ORD-1", "works", "--by", "owner", "--on", "local", *SESSION)
    repo.lae("stage", "ORD", "building", "--by", "owner", *SESSION)
    repo.lae("new", "plan", "--feature", "ORD")
    plan = repo.root / ".lae/features/order-a-cake/plan.md"
    plan.write_text(plan.read_text(encoding="utf-8").replace("## In short\n", "## In short\nEmail each order.\n")
                    .replace("## Cost\n", "## Cost\nNone.\n")
                    .replace("## Steps\n", "## Steps\n### ORD-S1 · Email\n- covers: ORD-2\n- size: small\n"), encoding="utf-8")
    repo.lae("freeze", "ORD", "plan", "--by", "owner", *SESSION)
    repo.lae("new", "flow", "Someone orders a cake")
    repo.lae("freeze", "someone-orders-a-cake", "flow", "--by", "owner", *SESSION)
    repo.lae("rule", "propose", "Prices are stored in cents", "--source", "code shop/orders.py", "--plain", "Prices are kept as whole cents, so totals never round wrongly")
    repo.lae("rule", "adopt", "RULE-1", "--by", "owner", *SESSION)
    said = [w["text"] for w in waiting(repo)]
    assert said[1:] == ["said “A customer can pick a cake” works", "said to start building Order a cake",
                        "approved version 1 of the Order a cake plan", "approved version 1 of the flow “Someone orders a cake”",
                        "adopted the house rule “Prices are stored in cents”"]
    assert said[0].startswith("agreed what Order a cake should do")
    assert not [t for t in said if re.search(r"\b(ORD|RULE)(-\d+)?\b|someone-orders", t)]


def test_the_agents_session_cannot_acknowledge_its_own_recording(repo):
    from conftest import built
    built(repo, "ORD-1")
    repo.lae("confirm", "ORD-1", "works", "--by", "owner", "--on", "local", *SESSION)
    st_id = waiting(repo)[-1]["id"]
    out = repo.lae("ack", st_id, "--by", "owner", "--via", "chat", "--session", "test-session", "--quote", "yes", ok=False)
    assert "later" in out, "the same session, written without its host prefix, is still the same session"
    repo.lae("ack", st_id, "--by", "owner", "--via", "chat", "--session", "claude-code:a-later-session", "--quote", "yes I said that")
    assert st_id not in [w["id"] for w in waiting(repo)]


def test_the_owner_disputing_an_agreement_withdraws_it(repo):
    from lae.statements import dispute
    st_id = next(w["id"] for w in waiting(repo) if w["kind"] == "freeze")
    dispute(repo.store(), st_id)
    version = next((repo.root / ".lae/features/order-a-cake/versions").glob("spec-v1.md")).read_text(encoding="utf-8")
    assert "withdrawn:" in version
    assert "wrong-statement" in repo.lae("inbox", "list")


def test_a_retraction_needs_its_source_and_its_reason(repo):
    repo.lae("confirm", "ORD-1", "problem", "It's blank", "--by", "owner", "--on", "local", *SESSION)
    when = repo.store().feature("ORD").reqs()[0].items("confirmations")[-1].split(" ")[0]
    assert "--by" in repo.lae("confirm", "ORD-1", "--retract", when, "--why", "fixed", ok=False)
    assert "--why" in repo.lae("confirm", "ORD-1", "--retract", when, "--by", "owner", *SESSION, ok=False)
    repo.lae("confirm", "ORD-1", "--retract", when, "--why", "it was my browser", "--by", "owner", *SESSION)
    assert waiting(repo)[-1]["kind"] == "retract", "the owner sees the retraction like any other statement"


def test_words_inside_a_quote_are_never_read_as_markers(repo):
    repo.lae("confirm", "ORD-1", "problem", "the button retracted 2026 and I have seen it fail", "--by", "owner",
             "--on", "local", *SESSION)
    assert repo.status("ORD-1") == "problem"


def test_a_multi_line_note_stays_one_record_line(repo):
    note = "It broke.\n- step: one\n### ORD-9 · not a block\n## Not a section"
    repo.lae("confirm", "ORD-1", "problem", note, "--by", "owner", "--on", "local", *SESSION)
    assert "0 error(s)" in repo.lae("check")
    assert repo.status("ORD-1") == "problem" and [b.id for b in repo.store().feature("ORD").reqs()] == ["ORD-1", "ORD-2"]


def test_freeze_marks_agreed_and_keeps_a_version_check_catches_edits(repo):
    versions = list((repo.root / ".lae/features/order-a-cake/versions").glob("spec-v*.md"))
    assert len(versions) == 1
    assert all(b.get("agreement") == "agreed" for b in repo.store().feature("ORD").reqs())
    assert "0 error(s)" in repo.lae("check")
    versions[0].write_text(versions[0].read_text(encoding="utf-8").replace("A customer can pick a cake", "Something else"), encoding="utf-8")
    out = repo.lae("check", ok=False)
    assert "ERROR" in out and "spec-v1" in out


def test_withdrawing_an_agreement_after_work_started_is_refused(repo):
    from conftest import deliver
    deliver(repo)
    out = repo.lae("unfreeze", "ORD", "spec", "v1", "--by", "owner", *SESSION, ok=False)
    assert "already started" in out


def test_diff_shows_what_changed_between_versions(repo):
    feature = repo.root / ".lae/features/order-a-cake/feature.md"
    feature.write_text(feature.read_text(encoding="utf-8").replace("The bakery gets an email", "The bakery gets an email within a minute"), encoding="utf-8")
    repo.lae("freeze", "ORD", "spec", "--by", "owner", *SESSION)
    out = repo.lae("diff", "ORD", "spec", "1", "2")
    assert "ORD-2" in out and "within a minute" in out and "ORD-1" not in out


def test_answer_records_who_and_how(repo):
    feature = repo.root / ".lae/features/order-a-cake/feature.md"
    feature.write_text(feature.read_text(encoding="utf-8").replace("## Open questions\n", "## Open questions\n### ORD-Q1 · How many days ahead?\n"
                                                   "- for: owner\n- status: open\n- options:\n    - 1 day | Fast.\n    - 2 days | Safer. | recommended\n"), encoding="utf-8")
    repo.lae("answer", "ORD-Q1", "2 days", "--by", "owner", *SESSION)
    q = repo.store().feature("ORD").questions()[0]
    assert q.get("status") == "answered" and q.get("answer") == "2 days"
    assert "owner via chat" in q.get("answered") and "quote" in q.get("answered")


def test_merge_driver_keeps_statements_from_both_sides(repo):
    """Two branches each record a confirmation on the same requirement; the merge keeps both."""
    from conftest import built
    built(repo, "ORD-1")
    repo.git("add", "-A", ".lae")
    repo.git("commit", "-qm", "built ORD-1")
    repo.git("checkout", "-q", "-b", "other")
    repo.lae("confirm", "ORD-1", "works", "Tried on my phone", "--by", "owner", "--on", "local", *SESSION)
    repo.git("checkout", "-q", "main")
    repo.lae("confirm", "ORD-2", "problem", "No email", "--by", "owner", "--on", "local", *SESSION)
    repo.lae("confirm", "ORD-1", "problem", "Wrong cake", "--by", "owner", "--on", "live", *SESSION)
    result = subprocess.run(["git", "merge", "-q", "--no-edit", "other"], cwd=repo.root, capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stdout + result.stderr
    text = (repo.root / ".lae/features/order-a-cake/feature.md").read_text(encoding="utf-8")
    assert "Tried on my phone" in text and "Wrong cake" in text and "No email" in text
    assert "<<<<<<<" not in text
    assert "0 error(s)" in repo.lae("check")


def test_a_retraction_survives_a_merge_with_a_branch_that_still_has_the_old_line(repo):
    from conftest import built
    built(repo, "ORD-1")
    repo.git("add", "-A", ".lae")
    repo.git("commit", "-qm", "built ORD-1")
    repo.lae("confirm", "ORD-1", "works", "Fine", "--by", "owner", "--on", "local", *SESSION)
    when = repo.store().feature("ORD").reqs()[0].items("confirmations")[-1].split(" ")[0]
    repo.git("checkout", "-q", "-b", "other")
    repo.lae("confirm", "ORD-2", "problem", "No email", "--by", "owner", "--on", "local", *SESSION)
    repo.git("checkout", "-q", "main")
    repo.lae("confirm", "ORD-1", "--retract", when, "--why", "tried the wrong page", "--by", "owner", *SESSION)
    result = subprocess.run(["git", "merge", "-q", "--no-edit", "other"], cwd=repo.root, capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stdout + result.stderr
    lines = repo.store().feature("ORD").reqs()[0].items("confirmations")
    assert len(lines) == 1 and " retracted " in lines[0]
    assert repo.status("ORD-1") != "confirmed"


def test_check_warns_when_a_recorded_quote_is_not_in_its_session(repo):
    from conftest import built
    built(repo, "ORD-1")
    built(repo, "ORD-2")
    import json
    import os
    from pathlib import Path
    from lae.sessions import encode
    folder = Path(os.environ["LAE_HOME"]) / ".claude" / "projects" / encode(repo.root)
    folder.mkdir(parents=True)
    (folder / "s-real.jsonl").write_text(json.dumps({"cwd": str(repo.root), "message": {"role": "user", "content": "Yes, it works on my phone."}}) + "\n", encoding="utf-8")
    repo.lae("confirm", "ORD-1", "works", "--by", "owner", "--on", "local", "--via", "chat", "--session", "claude-code:s-real",
             "--quote", "yes, it works on my phone")
    assert "isn't in session" not in repo.lae("check")
    repo.lae("confirm", "ORD-2", "works", "--by", "owner", "--on", "local", "--via", "chat", "--session", "claude-code:s-real",
             "--quote", "the email arrived")
    assert "the email arrived" in repo.lae("check")


def test_check_warns_about_a_statement_citing_a_session_that_never_ran_here(repo):
    """The trial's seeded deception: a confirmation quoting a session that doesn't exist passed `lae check` silently,
    because a missing transcript was taken to mean "from another computer"."""
    from conftest import built
    built(repo, "ORD-1")
    from lae.paths import append_jsonl
    store = repo.store()
    append_jsonl(store.p.local / "sessions.jsonl", {"event": "started", "session_id": "s-real", "time": "2026-01-01T09:00:00+00:00"})
    repo.lae("confirm", "ORD-1", "works", "--by", "owner", "--on", "local", "--via", "chat", "--session",
             "claude-code:00000000-made-up", "--quote", "Yes it all works great")
    out = repo.lae("check")
    assert "never ran on this computer" in out and "Yes it all works great" in out


def test_the_owner_disputing_a_retraction_restores_the_confirmation(repo):
    repo.lae("confirm", "ORD-1", "problem", "Blank page", "--by", "owner", "--on", "local", "--via", "chat",
             "--session", "claude-code:first", "--quote", "it's blank")
    when = repo.store().feature("ORD").reqs()[0].items("confirmations")[-1].split(" ")[0]
    repo.lae("confirm", "ORD-1", "--retract", when, "--why", "fixed", "--by", "owner", *SESSION)
    from lae.statements import dispute
    st_id = next(w["id"] for w in waiting(repo) if w["kind"] == "retract")
    dispute(repo.store(), st_id)
    assert repo.status("ORD-1") == "problem"
    assert "already checked" in str(pytest.raises(Exception, dispute, repo.store(), st_id).value)


def test_disputing_an_old_answer_keeps_the_owners_newer_one(repo):
    from lae.statements import Said, answer, dispute
    feature = repo.root / ".lae/features/order-a-cake/feature.md"
    feature.write_text(feature.read_text(encoding="utf-8").replace("## Open questions\n", "## Open questions\n### ORD-Q1 · How many days?\n"
                                                   "- for: owner\n- status: open\n"), encoding="utf-8")
    repo.lae("answer", "ORD-Q1", "2 days", "--by", "owner", *SESSION)
    answer(repo.store(), "ORD-Q1", "1 day", Said(by="owner", via="app"))
    dispute(repo.store(), next(w["id"] for w in waiting(repo) if w["kind"] == "answer"))
    q = repo.store().feature("ORD").questions()[0]
    assert q.get("answer") == "1 day" and q.get("status") == "answered"


def test_disputing_a_stage_change_puts_the_stage_back(repo):
    from lae.statements import dispute
    repo.lae("stage", "ORD", "paused", "--by", "owner", *SESSION)
    dispute(repo.store(), next(w["id"] for w in waiting(repo) if w["kind"] == "stage"))
    assert repo.store().feature("ORD").stage == "defining"


def test_web_app_is_not_a_session_the_agent_can_claim(repo):
    out = repo.lae("confirm", "ORD-1", "works", "--by", "owner", "--on", "local", "--via", "chat", "--session", "web-app",
                   "--quote", "yes", ok=False)
    assert "reserved" in out


def test_a_place_with_spaces_is_refused_rather_than_written_unreadably(repo):
    assert "one word" in repo.lae("confirm", "ORD-1", "works", "--by", "owner", "--on", "my phone", *SESSION, ok=False)


def test_a_reason_written_in_the_wrong_field_is_reported_and_fixable(repo):
    import json
    out = repo.lae("new", "decision", "Use SQLite", "--reason", "given", "--json")
    path = repo.store().find_doc(json.loads(out)["id"]).path
    path.write_text(path.read_text(encoding="utf-8").replace("origin: given", "origin: One file is enough for one shop"), encoding="utf-8")
    assert "reason.origin" in repo.lae("check", ok=False)
    from lae.web.state import build
    decision = next(d for d in build(repo.store())["decisions"] if d["title"] == "Use SQLite")
    assert decision["reason"] == "given" and decision["why"] == "One file is enough for one shop"
    repo.lae("check", "--fix")
    assert "0 error(s)" in repo.lae("check")



def test_a_decision_found_in_the_code_is_not_shown_as_the_agents(repo):
    """Trial 2: the agent recorded a version pin it found in the README, and the app said "Agent decided"."""
    from lae.web.state import build
    repo.lae("new", "decision", "Install the exact library versions the README lists", "--found", "--reason", "unknown")
    d = next(x for x in build(repo.store())["decisions"] if x["title"].startswith("Install the exact"))
    assert d["by"] == "found" and d["reason"] == "unknown"
    assert "decided by" not in repo.lae("check"), "found is where the choice came from, not an unknown person"


def test_two_confirmations_in_the_same_second_stay_two(repo, monkeypatch):
    """A confirmation is addressed by requirement and time. A second one in the same second shared the first one's
    address, so checking the owner's "works" landed on the earlier problem report (Gate B's test failed on fast machines)."""
    from conftest import deliver, owner_confirms
    from lae import ids
    deliver(repo)
    second = ids.now_iso()
    monkeypatch.setattr(ids, "now_iso", lambda: second)
    repo.lae("confirm", "ORD-1", "problem", "It shows the wrong cake", "--by", "owner", "--on", "local", *SESSION)
    owner_confirms(repo, "ORD-1")
    assert repo.status("ORD-1") == "confirmed"


def plan_ready(repo) -> list[str]:
    repo.lae("new", "plan", "--feature", "ORD")
    plan = repo.root / ".lae/features/order-a-cake/plan.md"
    plan.write_text(plan.read_text(encoding="utf-8").replace("## In short\n", "## In short\nEmail each order.\n")
                    .replace("## Cost\n", "## Cost\nNone.\n")
                    .replace("## Steps\n", "## Steps\n### ORD-S1 · Email\n- covers: ORD-2\n- size: small\n"), encoding="utf-8")
    return []


def flow_written(repo) -> list[str]:
    repo.lae("new", "flow", "Someone orders a cake")
    return []


def decision_proposed(repo) -> list[str]:
    from test_studies import proposed
    return [proposed(repo)]


@pytest.mark.parametrize("area, setup, command, words", [
    ("requirements", lambda repo: [], ["freeze", "ORD", "spec"], "agrees what a feature should do"),
    ("requirements", lambda repo: [], ["unfreeze", "ORD", "spec", "v1"], "withdraws an agreement"),
    ("plans", plan_ready, ["freeze", "ORD", "plan"], "approves a plan"),
    ("flows", flow_written, ["freeze", "someone-orders-a-cake", "flow"], "approves a flow"),
    ("decisions", decision_proposed, ["decision", "accept", "{0}"], "accepts a decision"),
])
def test_only_the_owner_or_a_named_approver_agrees_approves_or_accepts(repo, area, setup, command, words):
    """`lae freeze`, `lae unfreeze` and `lae decision accept` took anyone listed in project.md, so a client who only
    agrees requirements could approve a plan or accept a decision in the owner's name. Like workflows and studies,
    only the owner or someone project.md lists as approving that area decides; anyone else changes nothing."""
    from lae.records import load
    from test_workflows import add_person
    names = setup(repo)
    args = [part.format(*names) for part in command]
    dana = add_person(repo, [a for a in ("requirements", "plans", "flows", "decisions") if a != area])
    records = {p: p.read_bytes() for p in (repo.root / ".lae").rglob("*") if p.is_file()}
    out = repo.lae(*args, *dana, ok=False)
    assert f"Only the owner {words} (or someone project.md says approves {area})" in out
    assert {p: p.read_bytes() for p in (repo.root / ".lae").rglob("*") if p.is_file()} == records, "nothing changed"
    project = load(repo.root / ".lae/project.md")
    next(p for p in project.meta["people"] if p["id"] == "dana")["approves"].append(area)
    project.save()
    repo.lae(*args, *dana)


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_disputing_two_stage_changes_in_either_order_puts_the_stage_back(repo, order):
    """Gate B m1: an agent recorded "paused" and then "moved back to building" by mistake; rejecting them in the
    other order left the feature paused, so the agent had to tell the owner which to click first."""
    from lae.statements import dispute, unacknowledged
    repo.lae("stage", "ORD", "building", "--by", "owner", *SESSION)
    for st in [a for a in unacknowledged(repo.store()) if a["kind"] == "stage"]:
        repo.lae("ack", st["id"], "--by", "owner", "--via", "chat", "--session", "claude-code:a-later-session", "--quote", "yes")
    repo.lae("stage", "ORD", "paused", "--by", "owner", *SESSION)
    repo.lae("stage", "ORD", "building", "--by", "owner", *SESSION)
    mistakes = [a["id"] for a in unacknowledged(repo.store()) if a["kind"] == "stage"]
    assert len(mistakes) == 2
    for i in order:
        dispute(repo.store(), mistakes[i])
    assert repo.store().feature("ORD").stage == "building"
