"""What an agent doing real changes with LAE ran into (a feature extended, a bug fixed test-first): commits of
partial state, claims nobody made, agreement that didn't follow the owner's yes, paths overwritten, and lookups and
labels that pointed the wrong way."""

from __future__ import annotations

import json
import sys

import pytest
import yaml

from conftest import SESSION, check_cmd, deliver, new_log, set_log, write_code

DRAFT = """### ORD-3 · A customer sees how long their order waited
- agreement: draft
- priority: must
- source: chat claude-code:test-session "show how long it waited" owner
- check:
    1. Place an order and open it later.
"""
QUESTION = """### ORD-Q1 · How should the wait be shown?
- for: owner
- status: open
- affects: ORD-3
- options:
    - Hours and minutes | Easy to read. | recommended
    - Minutes only | Exact.
"""


def feature_md(repo):
    return repo.root / ".lae/features/order-a-cake/feature.md"


def add_draft(repo, question=False):
    path = feature_md(repo)
    text = path.read_text(encoding="utf-8").replace("## What it should do\n", "## What it should do\n" + DRAFT)
    if question:
        text = text.replace("## Open questions\n", "## Open questions\n" + QUESTION)
    path.write_text(text, encoding="utf-8")


def agreement(repo, rid):
    return next(b for b in repo.store().feature("ORD").reqs() if b.id == rid).get("agreement")


def head_files(repo):
    return set(repo.git("show", "--name-only", "--format=", "HEAD").split())


# 1 · record commands commit only what they wrote; a health item is fixed by a piece of work
def test_an_answer_commits_only_the_records_it_wrote(repo):
    add_draft(repo, question=True)
    repo.git("add", "-A")
    repo.git("commit", "-qm", "draft")
    repo.write(".lae/decisions/DEC-261204-AAAA-unsaved.md", "---\nid: DEC-261204-AAAA\nkind: decision\n---\n")
    repo.write("shop/wip.py", "x = 1\n")
    repo.lae("answer", "ORD-Q1", "Hours and minutes", "--by", "owner", *SESSION)
    committed = head_files(repo)
    assert ".lae/features/order-a-cake/feature.md" in committed
    assert not committed & {".lae/decisions/DEC-261204-AAAA-unsaved.md", "shop/wip.py"}


def test_a_health_item_is_marked_fixed_only_by_a_piece_of_work_and_waits_for_its_checkpoint(repo):
    """`lae health set HEALTH-1 fixed` was committed before the fix existed."""
    repo.lae("new", "health", "Orders can be lost", "--plan", "Keep a nightly copy.")
    before = repo.git("rev-parse", "HEAD").strip()
    assert "--log" in repo.lae("health", "set", "HEALTH-1", "fixed", ok=False)
    log = new_log(repo, "Nightly copies of the orders")
    repo.lae("health", "set", "HEALTH-1", "fixed", "--log", log)
    repo.lae("health", "edit", "HEALTH-1", "--detail", "A cron job copies the database.")
    assert repo.git("rev-parse", "HEAD").strip() == before, "the fix's checkpoint saves it"
    block = repo.store().adoption().block("HEALTH-1")
    assert block.get("state") == "fixed" and block.get("fixed_by") == log
    assert any(" fixed " in line for line in block.items("history"))


# 2 · a passing test counts by itself; "checked" is what someone checked by hand
def test_verify_adds_evidence_not_a_by_hand_check(repo):
    write_code(repo)
    log = new_log(repo, "Order page", delivers=["ORD-1"], outcome="in-progress")
    repo.lae("verify", "--covers", "ORD-1", *check_cmd())
    meta = repo.store().find_doc(log).meta
    assert meta["evidence"] and not meta.get("checked")
    set_log(repo, log, outcome="done")
    repo.git("add", "shop", "tests_shop")
    repo.lae("checkpoint", log)
    assert not repo.store().find_doc(log).meta.get("checked")
    assert repo.status("ORD-1") == "evidence", "the passing test counts by itself"


# 3 · agreement follows what the owner said
def test_agreement_follows_the_owners_yes_and_never_spreads_to_other_requirements(repo):
    add_draft(repo, question=True)
    repo.lae("answer", "ORD-Q1", "Hours and minutes", "--by", "owner", *SESSION)
    assert agreement(repo, "ORD-3") == "agreed", "the question it affects was answered"


def test_an_approved_plan_agrees_what_it_covers(repo):
    add_draft(repo)
    repo.lae("new", "plan", "--feature", "ORD", "--summary", "Show how long an order waited")
    plan = repo.root / ".lae/features/order-a-cake/plan.md"
    plan.write_text(plan.read_text(encoding="utf-8").replace("## Steps\n", "## Steps\n### ORD-S1 · Show the wait\n- covers: ORD-3\n- size: small\n")
                    .replace("## Cost\n", "## Cost\nNone.\n").replace("## In short\n", "## In short\nShow the wait.\n"), encoding="utf-8")
    repo.lae("freeze", "ORD", "plan", "--by", "owner", *SESSION)
    assert agreement(repo, "ORD-3") == "agreed"


def test_a_spec_can_be_agreed_for_some_requirements_only(repo):
    add_draft(repo)
    path = feature_md(repo)
    path.write_text(path.read_text(encoding="utf-8").replace("### ORD-3", "### ORD-4 · Staff see the waits\n- agreement: draft\n"
                    "- priority: must\n- source: agent\n- check:\n    1. Open the list.\n### ORD-3"), encoding="utf-8")
    repo.lae("freeze", "ORD", "spec", "--only", "ORD-3", "--by", "owner", *SESSION)
    assert agreement(repo, "ORD-3") == "agreed" and agreement(repo, "ORD-4") == "draft"


# 4 · the checkpoint keeps a requirement's paths
def test_the_checkpoint_keeps_paths_and_adds_only_its_parts_files(repo):
    write_code(repo)
    repo.write("shop/seasons.py", "x = 1\n")
    repo.git("add", "-A")
    repo.git("commit", "-qm", "code")
    meta = {"kind": "part", "id": "orders", "title": "Orders", "parent": None, "role": "internal", "summary": "x.",
            "paths": ["shop/orders.py", "shop/order_wait.py"], "depends_on": [], "reviewed": {}}
    repo.write(".lae/map/parts/orders.md", "---\n" + yaml.safe_dump(meta, sort_keys=False) + "---\n## What it does\n")
    path = feature_md(repo)
    path.write_text(path.read_text(encoding="utf-8").replace("### ORD-2 · The bakery gets an email\n",
                    "### ORD-2 · The bakery gets an email\n- paths: shop/orders.py\n- parts: orders\n"), encoding="utf-8")
    repo.write("shop/order_wait.py", "WAIT = 0\n")
    repo.write("shop/seasons.py", "x = 2\n")
    log = new_log(repo, "Show the wait", delivers=["ORD-2"], outcome="done", type=["feature"])
    repo.git("add", "shop")
    repo.lae("checkpoint", log)
    block = repo.store().feature("ORD").doc.block("ORD-2")
    assert block.fields["paths"] == ["shop/order_wait.py", "shop/orders.py"], "a list, and not the seasons file"


# 5 · every paragraph of "Not included" reaches the page
def test_every_paragraph_of_not_included_reaches_the_page(repo):
    from lae.web.state import build
    path = feature_md(repo)
    path.write_text(path.read_text(encoding="utf-8").replace("## Not included\n", "## Not included\nNo delivery.\n\n"
                    "Orders already waiting keep the old message.\n"), encoding="utf-8")
    f = next(x for x in build(repo.store())["features"] if x["key"] == "ORD")
    assert f["notIncluded"] == ["No delivery.", "Orders already waiting keep the old message."]


# 6 · lae quality says what the project doesn't use, and receipts say what ran the test
def test_quality_respects_what_the_project_turned_off_or_rejected(repo, tmp_path):
    from lae import quality
    repo.write("pyproject.toml", '[project]\nname = "shop"\n\n[tool.ruff.format]\nexclude = ["*.py"]\n')
    repo.write("shop/a.py", "x=1\n")
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    import os
    # A stand-in for the formatter that finds no files to check: a batch file on Windows, a shell script elsewhere.
    if os.name == "nt":
        (bin_ / "ruff.cmd").write_text('@echo off\r\nif "%1"=="format" echo warning: No Python files found under the given path(s)\r\nexit /b 0\r\n')
    else:
        ruff = bin_ / "ruff"
        ruff.write_text("#!/bin/sh\nif [ \"$1\" = format ]; then echo 'warning: No Python files found under the given path(s)'; fi\nexit 0\n")
        ruff.chmod(0o755)
    os.environ["PATH"] = f"{bin_}{os.pathsep}{os.environ['PATH']}"
    try:
        report = quality.run(repo.root, repo.store().p.local, rejected={"types"})
    finally:
        os.environ["PATH"] = os.environ["PATH"].split(os.pathsep, 1)[1]
    fmt = next(c for c in report["checks"] if c["kind"] == "format")
    assert fmt["state"] == "unused" and "not used here" in quality.text(report)
    assert "types" not in report["not_set_up"]
    from lae.web.state import quality_state
    q = quality_state(repo.store())
    assert q["notUsed"] == ["Types"] and next(c for c in q["checks"] if c["what"] == "Formatting")["state"] == "unused"


def test_a_receipt_records_the_interpreter_not_the_git_user(repo):
    write_code(repo)
    out = repo.lae("verify", "--covers", "ORD-1", *check_cmd())
    receipt = next(iter(repo.store().receipts))
    assert receipt["on"] == "this computer" and "Test Owner" not in json.dumps({k: v for k, v in receipt.items() if k != "_path"})
    assert receipt["interpreter"].startswith("Python 3")
    assert out


# 7 · the session to cite
def test_session_current_names_the_session_to_cite(repo):
    local = repo.store().p.local
    (local / "sessions.jsonl").write_text(json.dumps({"session_id": "abc", "host": "claude-code", "event": "started",
                                                      "time": "2026-12-04T10:00:00+01:00"}) + "\n", encoding="utf-8")
    assert repo.lae("session", "current").strip() == "claude-code:abc"


# 8 · lae context finds the thing named, by whole words, in a bounded answer
def test_context_resolves_keys_exactly_and_matches_whole_words(repo):
    meta = {"kind": "part", "id": "recordings", "title": "Order recordings", "parent": None, "role": "internal",
            "summary": "Keeps recordings.", "paths": [], "depends_on": [], "reviewed": {}}
    repo.write(".lae/map/parts/recordings.md", "---\n" + yaml.safe_dump(meta, sort_keys=False) + "---\n## What it does\n")
    meta.update({"id": "summary", "title": "Summary pages"})
    repo.write(".lae/map/parts/summary.md", "---\n" + yaml.safe_dump(meta, sort_keys=False) + "---\n## What it does\n")
    out = repo.lae("context", "ORD")
    assert out.startswith("## Feature: Order a cake (ORD)") and "ORD-1" in out and "recordings" not in out
    assert "Summary pages" not in repo.lae("context", "sum"), "whole words, not parts of words"
    assert repo.lae("context", "recordings").startswith("## Part: Order recordings (recordings)")
    path = feature_md(repo)
    path.write_text(path.read_text(encoding="utf-8").replace("## What it should do\n", "## What it should do\n" + "".join(
        f"### ORD-{i} · Cake option {i}\n- agreement: draft\n- priority: must\n- source: agent\n- check:\n    1. Look.\n" for i in range(10, 40))),
        encoding="utf-8")
    out = repo.lae("context", "cake")
    assert "more" in out and out.count("\n- ORD-") <= 12


# 9 · staleness counts a change against the part that owns the file; new files are named
def test_a_change_marks_only_the_part_that_owns_the_file(repo):
    write_code(repo)
    repo.git("add", "-A")
    repo.git("commit", "-qm", "code")
    for pid, parent, paths in (("shop", None, ["shop/**"]), ("orders", "shop", ["shop/orders.py"])):
        meta = {"kind": "part", "id": pid, "title": pid.title(), "parent": parent, "role": "internal", "summary": "x.",
                "paths": paths, "depends_on": [], "reviewed": {}}
        repo.write(f".lae/map/parts/{pid}.md", "---\n" + yaml.safe_dump(meta, sort_keys=False) + "---\n## What it does\n")
    repo.lae("map", "stamp", "--all")
    repo.write("shop/orders.py", "def summary(cake):\n    return 'changed'\n")
    status = repo.lae("map", "status")
    assert "orders: may be out of date" in status and "shop: may be out of date" not in status
    repo.write("kitchen/oven.py", "x = 1\n")  # new, not added to git yet
    assert "kitchen/oven.py" in repo.lae("map", "coverage") and "belong to no part" in repo.lae("check")


# 10 · the owner's own request is labelled as theirs
def test_the_owners_own_request_is_labelled_your_request(repo):
    from lae.web.state import build
    out = json.loads(repo.lae("new", "source", "Show how long an order waited", "--type", "chat", "--json"))
    doc = repo.store().find_doc(out["id"])
    doc.meta["people"] = ["owner"]
    doc.save()
    src = next(s for s in build(repo.store())["sources"] if s["id"] == out["id"])
    assert src["label"] == "Your request"


# 11 · a plan per change
def test_a_new_change_gets_its_own_plan_titled_from_its_summary(repo):
    repo.lae("new", "plan", "--feature", "ORD", "--summary", "Email each order")
    plan = repo.root / ".lae/features/order-a-cake/plan.md"
    assert "## Goals" not in plan.read_text(encoding="utf-8"), "goals are for system plans"
    plan.write_text(plan.read_text(encoding="utf-8").replace("## Steps\n", "## Steps\n### ORD-S1 · Email\n- covers: ORD-2\n- size: small\n")
                    .replace("## Cost\n", "## Cost\nNone.\n").replace("## In short\n", "## In short\nEmail.\n"), encoding="utf-8")
    repo.lae("freeze", "ORD", "plan", "--by", "owner", *SESSION)
    repo.lae("new", "plan", "--feature", "ORD", "--summary", "Show how long an order waited")
    doc = repo.store().feature("ORD").plan()
    assert doc.meta["title"] == "Show how long an order waited" and not doc.blocks("Steps")
    assert repo.store().feature("ORD").versions("plan")[0].meta["version"] == 1, "the approved plan stays as approved"


# 12 · questions are stamped when asked, and the owner's message reads as the owner's
def test_asking_stamps_the_time_and_the_owners_message_offers_keep_open(repo):
    add_draft(repo, question=True)
    repo.lae("ask", "ORD-Q1")
    block = repo.store().feature("ORD").doc.block("ORD-Q1")
    assert block.get("asked", "").endswith(" chat") and block.get("asked")[:4] == "20" + block.get("asked")[2:4]
    msg = repo.lae("questions", "--as-message")
    assert not msg.startswith("Hi ") and "Thanks!" not in msg and "keep it open" in msg.lower()


# 13 · counts and an interim status
def test_subtests_are_counted_consistently():
    from lae.verify import summarise
    tests, text = summarise("unittest", "Ran 2 tests in 0.01s\n\nFAILED (failures=3)\n", 1)
    assert tests == 2 and text == "2 automated tests ran; 3 checks inside them failed (subtests counted)"


def test_pytest_run_quietly_twice_over_still_counts_its_tests():
    """`-q` on top of a project's `addopts = "-q"` prints only pytest's progress line, no "2 passed": the run counted
    no tests, so it proved nothing and a workflow built on it was refused. A stray "..." is not a test run."""
    from lae.verify import summarise
    assert summarise("pytest", "..                                   [100%]\n", 0) == (2, "2 automated tests passed")
    assert summarise("pytest", ".F.                                  [100%]\n", 1) == (3, "3 automated tests ran, 1 failed")
    assert summarise("pytest", "loading...\n...\n", 0)[0] == 0


def test_a_requirement_tested_before_it_is_built_is_being_built(repo):
    """A failing test written first showed "Check now fails", and a passing one "Not started", until the checkpoint."""
    write_code(repo, "def summary(cake):\n    return 'nothing'\n")
    repo.lae("verify", "--covers", "ORD-1", *check_cmd(), ok=False)
    assert repo.status("ORD-1") == "building"
    write_code(repo)
    repo.lae("verify", "--covers", "ORD-1", *check_cmd())
    assert repo.status("ORD-1") == "building"


# 14 · History gets what the owner said and health changes
def test_history_events_include_approvals_answers_and_health_changes(repo):
    from lae.web.state import build
    add_draft(repo, question=True)
    repo.lae("answer", "ORD-Q1", "Hours and minutes", "--by", "owner", *SESSION)
    repo.lae("new", "health", "Orders can be lost", "--plan", "Keep a nightly copy.")
    log = new_log(repo, "Nightly copies")
    repo.lae("health", "set", "HEALTH-1", "fixed", "--log", log)
    events = build(repo.store())["historyEvents"]
    kinds = {e["kind"] for e in events}
    assert {"spec-agreed", "answer", "health"} <= kinds
    answer = next(e for e in events if e["kind"] == "answer")
    assert answer["by"] == "owner" and answer["ref"] == "ORD-Q1" and answer["at"]


def test_context_finds_a_topic_in_the_agents_own_words(repo):
    """Long-project check: `lae context "rating calculation"` and `"deploy"` found nothing on a real project, because a
    topic had to match every word exactly and a part only by its name and summary, while its page said "works out
    the rating change" and "beta deployments"."""
    repo.write(".lae/map/parts/results.md", "---\nkind: part\nid: results\ntitle: Results and ratings\nrole: internal\n"
               "summary: Records scores and works out the rating change.\npaths: []\ndepends_on: []\nreviewed: {}\n---\n"
               "## What it does\nRecords match scores.\n\n## Watch out for\n- Beta deployments skip the rating step.\n")
    for topic in ("rating calculation", "deploy", "results"):
        assert "## Part: Results and ratings" in repo.lae("context", topic), topic
    assert "Nothing in the records mentions `sum`" in repo.lae("context", "sum"), "a short word stays whole"


@pytest.mark.parametrize("script, unrun", [
    ("import flask_never_installed\n", "a library it needs isn't installed here (flask_never_installed)"),
    ("import shop.orders\nraise SystemExit(1)\n", None),
], ids=["a missing library", "the project's own code"])
def test_a_check_that_couldnt_run_here_is_said_so_and_isnt_a_failing_check(repo, script, unrun):
    """Gate B: on an adopted project whose libraries weren't installed, `lae verify` recorded the import error as a
    failing check, and the owner's first visit showed "Check now fails" with no way to clear it. A run that couldn't
    start proves nothing either way; a broken import of the project's own code is still a failure."""
    import sys
    from conftest import deliver
    from lae.status import Engine
    deliver(repo)
    repo.write("check.py", script)
    out = repo.lae("verify", "--covers", "ORD-1", "--", sys.executable, "check.py", ok=False)
    store = repo.store()
    f = next(x for x in store.features if x.key == "ORD")
    status = Engine(store).status(f, next(b for b in f.reqs() if b.id == "ORD-1")).key
    if unrun:
        assert f"Couldn't run here: {unrun}" in out and "doesn't count as a failure" in out, out
        assert status == "evidence", status
    else:
        assert "Couldn't run here" not in out and status == "failing", (out, status)


def test_a_runner_that_finds_no_tests_or_a_missing_command_couldnt_run():
    from pathlib import Path
    from lae.verify import couldnt_run
    assert couldnt_run(Path("."), "pytest", "no tests ran in 0.01s", 5) == "the test runner found no tests"
    assert couldnt_run(Path("."), None, "zsh: command not found: npx", 127) == "the command isn't installed here"
    assert couldnt_run(Path("."), "pytest", "1 passed, 1 failed\nNo module named 'x'", 1) is None


def test_a_decision_with_no_known_reason_says_so_in_the_guide_and_in_context(repo):
    """Gate B: the web app labels a decision whose reason nobody recorded; `lae guide` and `lae context` listed it
    like any other, so an agent or owner reading them took it as considered."""
    repo.lae("new", "decision", "Host the shop on Render", "--found", "--reason", "unknown")
    assert "(reason unknown)" in repo.lae("context", "Render")
    assert "Host the shop on Render (reason unknown)" in repo.lae("guide")
