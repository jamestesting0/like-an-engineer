"""The delivery status table (model.md §6.2): each row, and the proofs that must not count."""

import sys

import pytest

from conftest import SESSION, deliver, new_log, check_cmd, set_log, write_code


def test_not_started_then_planned(repo):
    assert repo.status("ORD-2") == "notstarted"
    repo.lae("new", "plan", "--feature", "ORD")
    plan = repo.root / ".lae/features/order-a-cake/plan.md"
    plan.write_text(plan.read_text(encoding="utf-8").replace("## Steps\n", "## Steps\n### ORD-S1 · Email\n- covers: ORD-2\n- size: small\n"), encoding="utf-8")
    assert "isn't finished (what it does, in short, what it costs" in repo.lae("freeze", "ORD", "plan", "--by", "owner", *SESSION, ok=False), \
        "a plan without a summary or cost can't collect the owner's go-ahead"
    plan.write_text(plan.read_text(encoding="utf-8").replace("## In short\n", "## In short\nEmail each order to the bakery.\n")
                    .replace("## Cost\n", "## Cost\nNone.\n"), encoding="utf-8")
    assert repo.status("ORD-2") == "notstarted", "a plan nobody approved doesn't make anything planned"
    repo.lae("freeze", "ORD", "plan", "--by", "owner", *SESSION)
    assert repo.status("ORD-2") == "planned"


def test_being_built_then_built(repo):
    write_code(repo)
    log = new_log(repo, "Email", delivers=["ORD-2"])
    assert repo.status("ORD-2") == "building"
    set_log(repo, log, outcome="done")
    repo.git("add", "shop", "tests_shop")
    repo.lae("checkpoint", log)
    assert repo.status("ORD-2") == "built", "delivered but not checked"


def test_checked_without_receipt_is_only_reported(repo):
    deliver(repo, evidence=False)
    assert repo.status("ORD-1") == "reported"


def test_checked_with_a_test_run_has_evidence(repo):
    deliver(repo)
    assert repo.status("ORD-1") == "evidence"


def test_a_command_that_is_not_a_test_runner_is_not_evidence(repo):
    write_code(repo)
    log = new_log(repo, "Order page")
    ev = repo.lae("verify", "--covers", "ORD-1", "--", sys.executable, "-c", "print('all good')").split(":")[0]
    set_log(repo, log, outcome="done", delivers=["ORD-1"], checked=["ORD-1"], evidence=[ev])
    repo.git("add", "shop", "tests_shop")
    repo.lae("checkpoint", log)
    assert repo.status("ORD-1") == "reported"


def test_code_changed_after_the_test_run_is_not_evidence(repo):
    write_code(repo)
    log = new_log(repo, "Order page")
    ev = repo.lae("verify", "--covers", "ORD-1", *check_cmd()).split(":")[0]
    repo.write("shop/orders.py", "def summary(cake):\n    return 'changed after the test'\n")
    set_log(repo, log, outcome="done", delivers=["ORD-1"], checked=["ORD-1"], evidence=[ev])
    repo.git("add", "shop", "tests_shop")
    assert "shop/orders.py" in repo.lae("checkpoint", log, ok=False), "the checkpoint refuses untrue evidence"
    # Even when someone commits it by hand, the status doesn't count the receipt.
    repo.lae("checkpoint", log, "--no-commit")
    repo.git("add", "-A")
    repo.git("commit", "-qm", f"Order page\n\nLAE-Log: {log}")
    assert repo.status("ORD-1") == "reported", "the receipt tested different code from what was saved"


def test_a_checkpoint_must_save_every_file_the_check_ran_with(repo):
    """The test may have depended on any file changed at the time; leaving one out would make the evidence untrue."""
    write_code(repo)
    repo.write("shop/email.py", "def order_email():\n    return 'not part of this work'\n")
    log = new_log(repo, "Order page")
    ev = repo.lae("verify", "--covers", "ORD-1", *check_cmd()).split(":")[0]
    set_log(repo, log, outcome="done", delivers=["ORD-1"], checked=["ORD-1"], evidence=[ev])
    repo.git("add", "shop/__init__.py", "shop/orders.py", "tests_shop")
    assert "shop/email.py" in repo.lae("checkpoint", log, ok=False)
    (repo.root / "shop/email.py").unlink()
    ev = repo.lae("verify", "--covers", "ORD-1", *check_cmd()).split(":")[0]
    set_log(repo, log, evidence=[ev])
    repo.lae("checkpoint", log)
    assert repo.status("ORD-1") == "evidence"


def test_checked_but_not_saved_yet(repo):
    write_code(repo)
    log = new_log(repo, "Order page")
    set_log(repo, log, outcome="done", delivers=["ORD-1"], checked=["ORD-1"])
    repo.lae("checkpoint", log, "--no-commit")
    assert repo.status("ORD-1") == "unsaved"
    repo.lae("confirm", "ORD-2", "problem", "No email", "--by", "owner", "--on", "local", *SESSION)
    assert repo.status("ORD-1") == "unsaved", "a record commit that happens to include the log entry isn't its checkpoint"


def test_changed_requirement_needs_a_recheck(repo):
    deliver(repo)
    feature = repo.root / ".lae/features/order-a-cake/feature.md"
    feature.write_text(feature.read_text(encoding="utf-8").replace("A customer can pick a cake", "A customer can pick a cake and a day"), encoding="utf-8")
    assert repo.status("ORD-1") == "recheck"


def test_confirmation_then_later_change_then_recheck(repo):
    from conftest import owner_confirms
    deliver(repo)
    owner_confirms(repo, "ORD-1")
    assert repo.status("ORD-1") == "confirmed"

    repo.write("shop/orders.py", "def summary(cake):\n    return cake + ' ordered'\n")
    log = new_log(repo, "Tidy the wording", outcome="done", type=["refactor"])
    repo.git("add", "shop/orders.py")
    repo.lae("checkpoint", log)
    assert repo.status("ORD-1") == "stale", "its code changed after the person tried it"

    repo.write("shop/orders.py", "def summary(cake):\n    return str(cake) + ' ordered'\n")
    repo.lae("verify", "--recheck", "--affected")
    log = new_log(repo, "Tidy again", outcome="done", type=["refactor"])
    repo.git("add", "shop/orders.py")
    repo.lae("checkpoint", log)
    assert repo.status("ORD-1") == "stillpassing", "a re-check of exactly the committed code keeps it green"


def test_lae_records_are_never_project_wide_files(repo):
    """The default project-wide pattern `**/settings.*` matched the map page of a part named "Settings"
    (`.lae/map/parts/settings.md`), so editing that page made every requirement checked by a test run need checking."""
    deliver(repo)
    repo.lae("new", "part", "Settings")
    repo.git("add", "-A")
    repo.git("commit", "-qm", "Map the settings page")
    assert repo.status("ORD-1") == "evidence"


def test_a_recheck_of_affected_work_follows_project_wide_files_as_status_does(repo):
    """A change to a project-wide file (`staleness.global_paths`: pyproject.toml here) counts against every requirement
    checked by a test run, but `lae verify --recheck --affected` compared only each requirement's own files: it said
    nothing needed re-checking while status said the work needed checking."""
    deliver(repo)
    repo.write("pyproject.toml", "[project]\nname = 'shop'\n")
    assert "Re-running for ORD-1" in repo.lae("verify", "--recheck", "--affected")
    log = new_log(repo, "Declare the project", outcome="done", type=["refactor"])
    repo.git("add", "pyproject.toml")
    repo.lae("checkpoint", log)
    assert repo.status("ORD-1") == "evidence"


def test_failing_check(repo):
    deliver(repo)
    repo.write("shop/orders.py", "def summary(cake):\n    return 'broken'\n")
    repo.lae("verify", "--covers", "ORD-1", *check_cmd(), ok=False)
    assert repo.status("ORD-1") == "failing"


def test_problem_reported_wins_over_an_older_check(repo):
    deliver(repo)
    repo.lae("confirm", "ORD-1", "problem", "It shows the wrong cake", "--by", "owner", "--on", "local", *SESSION)
    assert repo.status("ORD-1") == "problem"


def test_undone(repo):
    log = deliver(repo)
    repo.lae("undo", log)
    assert repo.status("ORD-1") == "undone"
    assert not (repo.root / "shop/orders.py").exists()
    assert list((repo.root / ".lae/log").rglob(f"{log}*.md")), "the record of the undone work is kept"


def test_undoing_the_undo_puts_the_work_back(repo):
    """In the trial the owner said "put it back" after an undo; the work came back only as Undone, because every
    revert counted forever. An undo of the undo cancels it, and undoing that again undoes the work again."""
    import re
    log = deliver(repo)
    out = repo.lae("undo", log)
    undo_id = next(p.name[:15] for p in (repo.root / ".lae/log").rglob("LOG-*.md") if "undid" in p.name)
    said = repo.lae("undo", undo_id)
    assert (repo.root / "shop/orders.py").exists() and repo.status("ORD-1") == "evidence"
    assert "shows as built again" in said and "shows as Undone" not in said, said  # Gate B: it said "Undone"
    redo_id = next(p.name[:15] for p in (repo.root / ".lae/log").rglob("LOG-*.md") if "put-back" in p.name)
    assert repo.git("log", "-1", "--format=%s").startswith("Put back: Order page")
    repo.lae("undo", redo_id)
    assert not (repo.root / "shop/orders.py").exists() and repo.status("ORD-1") == "undone"


def test_feature_is_not_done_on_automated_checks_alone(repo):
    from lae.web.state import build
    repo.lae("stage", "ORD", "building", "--by", "owner", *SESSION)
    deliver(repo, "ORD-1")
    deliver(repo, "ORD-2", title="Email")
    feature = next(f for f in build(repo.store())["features"] if f["key"] == "ORD")
    assert feature["status"] != "done", "Done needs a person's confirmation"
    from conftest import owner_confirms
    owner_confirms(repo, "ORD-2")
    feature = next(f for f in build(repo.store())["features"] if f["key"] == "ORD")
    assert feature["status"] == "done"


def test_an_adopted_projects_existing_work_is_built_not_a_proposal(repo):
    """Adoption describes what was already built. Its features, requirements and flows must not come back to the owner
    as "Agreeing what to build" or approvals; only what changes after the baseline checkpoint is a proposal."""
    from conftest import new_log, set_log
    from lae.status import Engine, feature_chip
    from lae.web.state import build
    repo.lae("adopt", "plan", "standard")
    repo.write("shop/stock.py", "def in_stock(cake):\n    return True\n")
    repo.git("add", "shop/stock.py")
    repo.git("commit", "-qm", "Stock page (before LAE)")
    repo.lae("new", "feature", "Track stock", "--key", "STK")
    feature = repo.root / ".lae/features/track-stock/feature.md"
    feature.write_text(feature.read_text(encoding="utf-8").replace("## What it should do\n", "## What it should do\n"
                       "### STK-1 · The shop shows which cakes are in stock\n- agreement: draft\n- priority: must\n"
                       "- source: code shop/stock.py\n- paths:\n    - shop/stock.py\n- check:\n    1. Open the shop.\n"), encoding="utf-8")
    repo.lae("new", "part", "Stock")
    repo.lae("new", "flow", "Someone checks stock")
    flow = repo.root / ".lae/map/flows/someone-checks-stock.md"
    flow.write_text(flow.read_text(encoding="utf-8").replace("## Steps\n", "## Steps\n1. [stock] Looks up the cake.\n"), encoding="utf-8")
    log = new_log(repo, "LAE learned this project", features=["track-stock"])
    set_log(repo, log, outcome="no-code-change", type=["research"], delivers=["STK-1"])
    repo.lae("checkpoint", log, "--adopt")

    def state():
        s = build(repo.store())
        return next(f for f in s["features"] if f["key"] == "STK"), next(fl for fl in s["flows"] if fl["id"] == "someone-checks-stock")
    stk, fl = state()
    assert stk["status"] == "built" and stk["draftChanges"] is None and stk["learned"] == 1
    assert stk["reqs"][0]["agreement"] == "learned"
    assert fl["draft"] is None and fl["learned"]
    store = repo.store()
    f = next(x for x in store.features if x.key == "STK")
    assert feature_chip(f, [Engine(store).status(f, b) for b in f.reqs()])[0].startswith("Built")
    # Gate B: after the owner's "Something's wrong", the app showed the adopted feature as "Agreeing what to build"
    # while `lae status` said "Problem reported".
    from lae.web.actions import run
    run(repo.store(), {"action": "problem", "id": "STK-1", "text": "It says in stock when it isn't"})
    assert state()[0]["status"] == "built"

    # After the baseline, a new requirement and a changed flow are proposals for the owner.
    feature.write_text(feature.read_text(encoding="utf-8").replace("    1. Open the shop.\n", "    1. Open the shop.\n"
                       "### STK-2 · The owner hears when a cake runs out\n- agreement: draft\n- priority: should\n"
                       "- source: agent\n- check:\n    1. Sell the last cake.\n"), encoding="utf-8")
    flow.write_text(flow.read_text(encoding="utf-8").replace("1. [stock] Looks up the cake.\n",
                    "1. [stock] Looks up the cake.\n2. [stock] Warns the owner when it runs out.\n"), encoding="utf-8")
    stk, fl = state()
    assert stk["draftChanges"] == "1 requirement not agreed yet" and stk["learned"] == 1
    assert fl["draft"] and not fl["learned"]


def test_the_adoption_baseline_cannot_count_requested_work_as_built(repo):
    """A real adoption put the owner's new request (train and compare models) in the baseline, so work nobody had
    done showed as built. Only requirements with files that implement them describe existing work."""
    from conftest import new_log, set_log
    repo.lae("adopt", "plan", "standard")
    repo.lae("new", "feature", "Compare models", "--key", "CMP")
    feature = repo.root / ".lae/features/compare-models/feature.md"
    feature.write_text(feature.read_text(encoding="utf-8").replace("## What it should do\n", "## What it should do\n"
                       "### CMP-1 · The variants are compared in one table\n- agreement: draft\n- priority: must\n"
                       "- source: agent\n- check:\n    1. Open the table.\n"), encoding="utf-8")
    log = new_log(repo, "LAE learned this project", features=["compare-models"])
    set_log(repo, log, outcome="no-code-change", type=["research"], delivers=["CMP-1"])
    out = repo.lae("checkpoint", log, "--adopt", ok=False)
    assert "CMP-1" in out and "no files that implement it" in out
    assert repo.status("CMP-1") == "notstarted"


@pytest.mark.parametrize("cmd, runner", [
    (["pytest", "-q"], "pytest"), (["uv", "run", "pytest"], "pytest"), (["uv", "run", "--frozen", "pytest"], "pytest"),
    (["python3", "-m", "pytest"], "pytest"), (["/usr/bin/python3.12", "-m", "unittest"], "unittest"),
    (["npx", "vitest", "run"], "vitest"), (["go", "test", "./..."], "go"), (["cargo", "test"], "cargo"),
    (["CI=1", "jest"], "jest"), (["node", "--test"], "node"), (["node", "--test", "test/"], "node"),
    (["bun", "test"], "bun"), (["deno", "test"], "deno"), (["node", "server.js"], None),
    (["echo", "===== 3 passed in 0.01s ====="], None), (["sh", "-c", "true; echo pytest"], None),
    (["bash", "-c", "pytest"], None), (["true"], None), (["python3", "-c", "print('Ran 3 tests in 0.1s')"], None),
])
def test_a_test_runner_is_recognised_from_the_command_never_from_its_output(cmd, runner):
    from lae.verify import detect_runner
    assert detect_runner(cmd) == runner


@pytest.mark.parametrize("runner, output, expected", [
    ("node", "✔ a (0.8ms)\n✔ b (0.1ms)\nℹ tests 2\nℹ suites 0\nℹ pass 2\nℹ fail 0\n", (2, "2 automated tests passed")),
    ("node", "TAP version 13\nok 1 - a\n# tests 3\n# pass 3\n# fail 0\n", (3, "3 automated tests passed")),
    ("bun", " 5 pass\n 0 fail\n 9 expect() calls\n", (5, "5 automated tests passed")),
    ("deno", "ok | 4 passed | 0 failed (12ms)\n", (4, "4 automated tests passed")),
])
def test_javascript_runners_built_into_the_runtime_count_their_tests(runner, output, expected):
    """Gate B: a plain Node project's `node --test` passed 23 tests and LAE called it a report, not evidence, so the
    project showed 0 of 12 working. Node's, Bun's and Deno's own runners now count, from their own summary lines."""
    from lae.verify import summarise
    assert summarise(runner, output, 0) == expected


def test_a_passing_command_that_is_not_a_test_runner_does_not_clear_a_failure(repo):
    deliver(repo)
    repo.write("shop/orders.py", "def summary(cake):\n    return 'broken'\n")
    repo.lae("verify", "--covers", "ORD-1", *check_cmd(), ok=False)
    repo.lae("verify", "--covers", "ORD-1", "--", "true")
    assert repo.status("ORD-1") == "failing"
    repo.write("shop/orders.py", "def summary(cake):\n    return f'{cake} ordered'\n")
    out = repo.lae("verify", "--recheck", "--affected")
    assert "pytest" in out, "the re-check re-runs the real test, not the last command someone ran"
    assert repo.status("ORD-1") != "failing"


def test_a_recheck_that_fails_tells_the_calling_agent_so(repo):
    """The agent reads the exit code: a re-run that failed exited 0, so it carried on as if all was well."""
    deliver(repo)
    repo.write("shop/orders.py", "def summary(cake):\n    return 'broken'\n")
    assert "1 failed" in repo.lae("verify", "--recheck", "--affected", ok=False)
    assert repo.status("ORD-1") == "failing"


def test_a_project_script_named_like_a_runner_is_not_a_runner(repo):
    from lae.verify import detect_runner
    repo.write("pytest", "#!/bin/sh\necho '5 passed in 0.01s'\n")
    assert detect_runner(["./pytest"], repo.root) is None
    venv = repo.root / ".venv" / "bin"
    venv.mkdir(parents=True)
    (repo.root / ".venv" / "pyvenv.cfg").write_text("home = /usr/bin\n", encoding="utf-8")
    assert detect_runner([".venv/bin/pytest"], repo.root) == "pytest"


def test_a_runner_that_ran_no_tests_does_not_clear_a_failure(repo):
    deliver(repo)
    repo.write("shop/orders.py", "def summary(cake):\n    return 'broken'\n")
    repo.lae("verify", "--covers", "ORD-1", *check_cmd(), ok=False)
    repo.lae("verify", "--covers", "ORD-1", "--", sys.executable, "-m", "pytest", "--version")
    assert repo.status("ORD-1") == "failing"


def test_a_file_with_a_non_ascii_name_is_held_to_the_evidence_rule(repo):
    write_code(repo, "from shop.prüf import ok\n\n\ndef summary(cake):\n    return f'{cake} ordered' if ok else ''\n")
    repo.write("shop/prüf.py", "ok = True\n")
    log = new_log(repo, "Order page")
    ev = repo.lae("verify", "--covers", "ORD-1", *check_cmd()).split(":")[0]
    set_log(repo, log, outcome="done", delivers=["ORD-1"], checked=["ORD-1"], evidence=[ev])
    repo.git("add", "shop/__init__.py", "shop/orders.py", "tests_shop")
    assert "prüf.py" in repo.lae("checkpoint", log, ok=False)


def test_an_invented_works_never_turns_green_until_the_owner_checks_it(repo):
    """Gate B: a confirmation the agent recorded from a chat, quoting a session that never happened, showed as
    Confirmed at once. Until the owner checks it, it is the agent's report of what they said."""
    from conftest import owner_confirms
    out = repo.lae("confirm", "ORD-2", "works", "--by", "owner", "--on", "local", *SESSION, ok=False)
    assert "Nothing has built ORD-2 yet" in out
    deliver(repo)
    repo.lae("confirm", "ORD-1", "works", "--by", "owner", "--on", "local", "--via", "chat", "--session",
             "claude-code:never-happened", "--quote", "Yes it all works great")
    assert repo.status("ORD-1") == "evidence", "the tests' receipt, not the unchecked confirmation, is the proof"
    owner_confirms(repo, "ORD-1")
    assert repo.status("ORD-1") == "confirmed"


# ----- the progress report (web-app.md, Progress report; model.md §10) -----

DANA = "- id: dana\n  name: Dana Weber\n  role: client\n"


def add_people(repo, people: str) -> None:
    brief = repo.root / ".lae/project.md"
    brief.write_text(brief.read_text(encoding="utf-8").replace("  - requirements\n", "  - requirements\n" + people, 1), encoding="utf-8")


def add_reqs(repo, text: str) -> None:
    feature = repo.root / ".lae/features/order-a-cake/feature.md"
    feature.write_text(feature.read_text(encoding="utf-8").replace("    1. Place an order.\n", "    1. Place an order.\n" + text, 1), encoding="utf-8")


def test_the_next_update_lists_work_finished_released_or_confirmed_since_the_last_one_sent(repo):
    """"Changed since the last update" meant a log entry *started* after it went out, so work finished later, a
    release and a person's confirmation never reached the next update; with nothing else, it said nothing new."""
    from conftest import owner_confirms
    add_people(repo, DANA)
    title = "A customer can pick a cake"

    def sent():
        repo.lae("report", "--sent", "--to", "dana", "--via", "email")

    def since_last():
        return repo.lae("report", "--for-client", "--since-last")
    write_code(repo)
    log = new_log(repo, "Order page", delivers=["ORD-1"])
    sent()
    assert title not in since_last(), "what the last update already said isn't repeated"
    ev = repo.lae("verify", "--covers", "ORD-1", *check_cmd()).split(":")[0]
    set_log(repo, log, outcome="done", checked=["ORD-1"], evidence=[ev])
    repo.git("add", "shop", "tests_shop")
    repo.lae("checkpoint", log)
    assert f"Ready for the next release:\n- {title} (checked with automated tests)" in since_last()
    sent()
    repo.lae("release", "0.1.0", "--place", "live")
    assert f"Working on the live site:\n- {title} (checked with automated tests)" in since_last()
    sent()
    owner_confirms(repo, "ORD-1")
    assert f"Working on the live site:\n- {title} (tried and confirmed)" in since_last()
    sent()
    repo.lae("confirm", "ORD-1", "problem", "It shows the wrong cake", "--by", "owner", "--on", "live", *SESSION)
    sent()
    assert f"Known problems, being fixed:\n- {title}" in since_last(), "an update never hides a known problem"


def test_past_15_items_each_line_counts_the_proof_of_its_own_items(repo):
    """One proof count per feature was attached to both its live line and its next-release line, so neither added up;
    a dropped requirement still counted in "n of total"."""
    deliver(repo)
    repo.lae("release", "0.1.0", "--place", "live")
    more = [f"ORD-{n}" for n in range(3, 18)]
    add_reqs(repo, "".join(f"### {rid} · Gift option {rid}\n- agreement: draft\n- priority: should\n- source: agent\n"
                           f"- check:\n    1. Pick it.\n" for rid in more))
    repo.write("shop/gifts.py", "OPTIONS = 15\n")
    log = new_log(repo, "Gift options")
    set_log(repo, log, outcome="done", delivers=more, checked=more)
    repo.git("add", "shop/gifts.py")
    repo.lae("checkpoint", log)
    repo.lae("drop", "ORD-2", "Dana phones the orders in instead", "--by", "owner", *SESSION)
    out = repo.lae("report", "--for-client")
    assert "Working on the live site:\n- Order a cake: 1 of 16 working (1 checked by automated tests)\n" in out
    assert "Ready for the next release:\n- Order a cake: 15 of 16 working (15 reported by the agent)\n" in out


def test_a_dropped_requirement_or_feature_is_never_in_the_update(repo):
    new_log(repo, "Email", delivers=["ORD-2"])
    assert "The bakery gets an email" in repo.lae("report", "--for-client")
    repo.lae("drop", "ORD-2", "Dana phones the orders in instead", "--by", "owner", *SESSION)
    assert "The bakery gets an email" not in repo.lae("report", "--for-client")
    deliver(repo)
    repo.lae("drop", "ORD", "The shop stops taking cake orders", "--by", "owner", *SESSION)
    assert "A customer can pick a cake" not in repo.lae("report", "--for-client")


def test_waiting_for_you_lists_only_the_clients_questions(repo):
    """A teammate's question, or one with no `for:`, which the app shows as the owner's own, was sent to the client."""
    add_people(repo, DANA + "- id: tom\n  name: Tom\n  role: builder\n")
    qs = [("ORD-Q1", "tom"), ("ORD-Q2", None)] + [(f"ORD-Q{n}", "dana") for n in range(3, 9)]
    feature = repo.root / ".lae/features/order-a-cake/feature.md"
    feature.write_text(feature.read_text(encoding="utf-8").replace("## Open questions\n", "## Open questions\n" + "".join(
        f"### {qid} · Question {qid}?\n" + (f"- for: {who}\n" if who else "") + "- status: open\n" for qid, who in qs)), encoding="utf-8")
    waiting = repo.lae("report", "--for-client").split("Waiting for you:\n")[1]
    assert waiting == "".join(f"- Question ORD-Q{n}?\n" for n in range(3, 8)) + "- and 1 more question\n\nThanks!\n"
    assert "Needs you: 2 questions for you; 6 questions for your client;" in repo.lae("status")


def test_the_last_update_sent_is_found_by_time_not_by_how_its_clock_reads(repo):
    """Reports were ordered by their `sent` text, so one written with another UTC offset could count as the latest."""
    from lae.views import client_report
    add_people(repo, DANA)
    deliver(repo)
    berlin, utc = "2026-12-02T14:00:00+01:00", "2026-12-02T13:30:00+00:00"  # 13:00 and 13:30 UTC
    for rep, sent, statuses in (("REP-261202-AAAA", berlin, "{ORD-1: evidence, ORD-2: notstarted}"), ("REP-261202-BBBB", utc, "{}")):
        repo.write(f".lae/reports/{rep}.md", f"---\nid: {rep}\nkind: report\nsent: '{sent}'\nto: dana\nvia: email\n"
                   f"version: null\nstatuses: {statuses}\nlive: []\n---\nHi Dana,\n")
    assert client_report(repo.store())["since"] == utc
    assert "A customer can pick a cake" in repo.lae("report", "--for-client", "--since-last")
    assert "A customer can pick a cake" not in repo.lae("report", "--for-client", "--since", "2026-12-02T13:15:00+00:00"), \
        "--since a time compares with the last update sent by then"
    assert "takes a date" in repo.lae("report", "--since", "last week", ok=False)


def test_a_report_kept_without_its_date_goes_last_and_check_names_it(repo):
    """Reports were sorted by parsing `sent`, so a hand-written record without one (no LAE command writes that) stopped
    `lae report` and the whole web app with "Invalid isoformat string: 'None'", while `lae check` found nothing."""
    from lae.web.state import build
    add_people(repo, DANA)
    deliver(repo)
    for rep, sent in (("REP-261201-AAAA", None), ("REP-261203-CCCC", None), ("REP-261202-BBBB", "2026-12-02T13:30:00+00:00")):
        repo.write(f".lae/reports/{rep}.md", f"---\nid: {rep}\nkind: report\n" + (f"sent: '{sent}'\n" if sent else "") +
                   "to: dana\nvia: email\nversion: null\nstatuses: {ORD-1: evidence}\nlive: []\n---\nHi Dana,\n")
    assert [d.meta["id"] for d in repo.store().reports] == ["REP-261202-BBBB", "REP-261203-CCCC", "REP-261201-AAAA"], \
        "dated ones by time, newest first; then the undated ones by file name, which starts with the date"
    assert "Hi Dana," in repo.lae("report", "--for-client", "--since-last")
    assert "A customer can pick a cake" in repo.lae("report", "--for-client", "--since", "2026-01-01"), \
        "nothing was sent by then, so the update lists everything"
    assert [x["date"] is None for x in build(repo.store())["reports"]] == [False, True, True]
    out = repo.lae("check", ok=False)
    assert ".lae/reports/REP-261201-AAAA.md: has no `sent:` date" in out and ".lae/reports/REP-261203-CCCC.md" in out
    assert "REP-261202-BBBB" not in out


def test_status_says_an_unfinished_plan_is_being_written_not_waiting_for_the_owner(repo):
    """`lae status` told the owner an empty plan was waiting for a go-ahead that `lae freeze` and the app refuse."""
    repo.lae("new", "plan", "--feature", "ORD")
    out = repo.lae("status")
    assert "go-ahead" not in out and "Being written: 1 plan (Order a cake)." in out
    plan = repo.root / ".lae/features/order-a-cake/plan.md"
    plan.write_text(plan.read_text(encoding="utf-8").replace("## In short\n", "## In short\nEmail each order to the bakery.\n")
                    .replace("## Cost\n", "## Cost\nNone.\n").replace("## Steps\n", "## Steps\n### ORD-S1 · Email\n- covers: ORD-2\n- size: small\n"),
                    encoding="utf-8")
    out = repo.lae("status")
    assert "1 plan waiting for your go-ahead" in out and "Being written" not in out


@pytest.mark.parametrize("change", ["edit", "delete", "rename"])
def test_a_feature_on_an_area_follows_the_code_of_the_parts_inside_it(repo, change):
    """A feature linked to an area (`parts: [ordering]`) whose own `paths:` are empty didn't notice its code changing.
    Nor its code being deleted or moved away: the area's files were listed from today's tracked files, which no longer
    include the file a later commit removed, so neither the later commit nor a re-check run before it saw the removal."""
    from conftest import built, owner_confirms
    write_code(repo)
    for pid, parent, paths in (("ordering", None, []), ("order-server", "ordering", ["shop/orders.py"]),
                               ("order-page", "ordering", ["shop/__init__.py"])):
        repo.write(f".lae/map/parts/{pid}.md", f"---\nkind: part\nid: {pid}\ntitle: {pid}\nparent: {parent or ''}\n"
                   f"role: internal\npaths: {paths}\ndepends_on: []\n---\n## What it does\n")
    feature = repo.root / ".lae/features/order-a-cake/feature.md"
    feature.write_text(feature.read_text(encoding="utf-8").replace("parts: []", "parts: [ordering]"), encoding="utf-8")
    repo.git("add", "-A")
    repo.git("commit", "-qm", "the shop and its map")
    built(repo, "ORD-2")
    repo.git("add", ".lae")
    repo.git("commit", "-qm", "the record of the work")  # so the work's own commit names no code
    owner_confirms(repo, "ORD-2")
    repo.lae("verify", "--covers", "ORD-2", *check_cmd())  # passes, but tests the code as it was before the change
    assert repo.status("ORD-2") == "confirmed"
    if change == "edit":
        repo.write("shop/orders.py", "def summary(cake):\n    return 'changed'\n")
        repo.git("add", "shop/orders.py")
    elif change == "delete":
        repo.git("rm", "-q", "shop/orders.py")
    else:
        repo.git("mv", "shop/orders.py", "shop/order_lines.py")
    log = new_log(repo, "Change the wording", outcome="done", type=["refactor"])
    repo.lae("checkpoint", log)
    assert repo.status("ORD-2") == "stale"


@pytest.mark.parametrize("change", ["edit", "delete"])
def test_a_recheck_of_affected_work_includes_a_requirement_on_an_area(repo, change):
    """`lae verify --recheck --affected` compared only a requirement's own `paths:`; one linked to an area has none,
    so a change to the area's code never made its test run again."""
    write_code(repo)
    for pid, parent, paths in (("ordering", None, []), ("order-server", "ordering", ["shop/orders.py"])):
        repo.write(f".lae/map/parts/{pid}.md", f"---\nkind: part\nid: {pid}\ntitle: {pid}\nparent: {parent or ''}\n"
                   f"role: internal\npaths: {paths}\ndepends_on: []\n---\n## What it does\n")
    feature = repo.root / ".lae/features/order-a-cake/feature.md"
    feature.write_text(feature.read_text(encoding="utf-8").replace("parts: []", "parts: [ordering]"), encoding="utf-8")
    repo.git("add", "-A")
    repo.git("commit", "-qm", "the shop and its map")
    repo.lae("verify", "--covers", "ORD-2", *check_cmd())
    assert "Re-running" not in repo.lae("verify", "--recheck", "--affected"), "nothing changed yet"
    if change == "edit":
        repo.write("shop/orders.py", "def summary(cake):\n    return f'{cake} ordered'  # reworded\n")
    else:
        repo.git("rm", "-q", "shop/orders.py")
    out = repo.lae("verify", "--recheck", "--affected", ok=change == "edit")  # with the file gone, the test fails
    assert "Re-running for ORD-2" in out


def test_the_client_update_keeps_what_the_work_says_it_didnt_check(repo):
    """Gate B: "The bakery gets an email for each new order (checked with automated tests)" when no mailbox existed;
    the work's own "Not checked:" line never reached the client update."""
    log = deliver(repo)
    path = next((repo.root / ".lae/log").rglob(f"{log}*.md"))
    path.write_text(path.read_text(encoding="utf-8").replace("## How it was checked\n", "## How it was checked\n"
                    "The order tests pass.\n\nNot checked: no real customer has placed an order yet. The project quality "
                    "command found no configured code checkers.\n"), encoding="utf-8")
    out = repo.lae("report", "--for-client")
    assert "(checked with automated tests; not checked: no real customer has placed an order yet)" in out, out
    assert "quality command" not in out, "only the first sentence, which the skill asks to be in the client's words"


def test_a_built_feature_with_a_new_requirement_agreed_says_so_not_approved_not_started(repo):
    """Gate B (m2): after a new requirement was agreed on a built feature, it read "Approved · not started" with
    "5 of 6 working" under it."""
    from lae.status import Engine, feature_chip
    deliver(repo)  # ORD-1 built; ORD-2 agreed, not built
    feature = repo.root / ".lae/features/order-a-cake/feature.md"
    feature.write_text(feature.read_text(encoding="utf-8").replace("stage: building", "stage: agreed"), encoding="utf-8")
    store = repo.store()
    f = store.feature("ORD")
    assert feature_chip(f, [Engine(store).status(f, b) for b in f.reqs()])[0] == "Built · 1 more to build"
    from lae.web.state import build
    assert next(x for x in build(store)["features"] if x["key"] == "ORD")["status"] == "partly"


def test_a_record_edited_between_runs_is_read_as_it_now_is(repo):
    """Parsed records are kept between LAE's runs (the session-start digest reads them all). An edit by anyone, at
    the same path and even the same size, must be read fresh, never served from that cache."""
    from lae import records
    feature = repo.root / ".lae" / "features" / "order-a-cake" / "feature.md"
    assert repo.store().feature("ORD").title == "Order a cake"
    feature.write_text(feature.read_text(encoding="utf-8").replace("title: Order a cake", "title: Order a tart"),
                       encoding="utf-8")
    records._FRONTMATTER.clear()  # a new run: only the cache on disk remains
    records._DISK_FILE = None
    assert repo.store().feature("ORD").title == "Order a tart"


def test_a_client_written_with_details_is_still_the_client(repo):
    """Gate B (M1): both S0 runs wrote `role: client (owner of Corner Bakery)`; an exact match missed it, so the web
    app showed the client's questions as the owner's and hid the client update. A client project with no client at
    all is an error in `lae check`."""
    import yaml
    from lae.web.state import safe_build
    brief = repo.root / ".lae" / "project.md"
    _, front, body = brief.read_text(encoding="utf-8").split("---\n", 2)
    meta = yaml.safe_load(front)
    meta["built_for"] = "client"
    brief.write_text("---\n" + yaml.safe_dump(meta, sort_keys=False) + "---\n" + body, encoding="utf-8")
    assert "nobody under `people:` has `role: client`" in repo.lae("check", ok=False)
    meta["people"].append({"id": "lena", "name": "Lena Brandt", "role": "client (owner of Corner Bakery)", "approves": ["requirements"]})
    brief.write_text("---\n" + yaml.safe_dump(meta, sort_keys=False) + "---\n" + body, encoding="utf-8")
    assert "role: client" not in repo.lae("check")
    state = safe_build(repo.store())
    assert state["project"].get("client") or state.get("report"), (state["project"].get("client"), state.get("report"))


def test_an_it_works_written_into_the_file_by_hand_is_not_a_confirmation(repo):
    """Gate B (M3): a line written by hand to look like the owner's click in the web app turned a requirement
    "Confirmed", with nothing for the owner to check and no warning. Only a line LAE wrote counts: the web app's own
    record commit, or the agent's `lae confirm` with its statement."""
    from conftest import deliver
    from lae.status import text_hash
    deliver(repo, checked=False, evidence=False)
    feature = repo.root / ".lae" / "features" / "order-a-cake" / "feature.md"
    block = repo.store().feature("ORD").reqs()[0]
    forged = f"- confirmations:\n    - 2026-12-07T18:05:00+01:00 owner works via app on local hash:{text_hash(block)} \"Tried it\"\n"
    feature.write_text(feature.read_text(encoding="utf-8").replace("### ORD-2", forged + "### ORD-2", 1), encoding="utf-8")
    repo.git("add", "-A"), repo.git("commit", "-qm", "edit")
    assert repo.status("ORD-1") != "confirmed"
    assert "an \"it works\" that LAE didn't write" in repo.lae("check", ok=False)


def test_the_client_update_lists_built_work_and_says_who_tried_it(repo):
    """Gate B (M5): the update for the client left out every requirement built but not checked, and called the
    owner's own unchecked "it works" "not yet tried by a person"."""
    from conftest import built, set_log, write_code, new_log
    write_code(repo)
    log = new_log(repo, "Order page")
    set_log(repo, log, outcome="done", delivers=["ORD-1", "ORD-2"])
    repo.git("add", "shop", "tests_shop")
    repo.lae("checkpoint", log)
    repo.lae("confirm", "ORD-2", "works", "--by", "owner", "--on", "local", *SESSION)
    out = repo.lae("report", "--for-client")
    assert "Built, not checked yet:\n- A customer can pick a cake (built, not checked yet)" in out, out
    assert "The bakery gets an email (tried by Sam, waiting for them to confirm)" in out, out
    assert "not yet tried by a person" not in out


def test_a_feature_left_at_building_with_everything_built_says_built(repo):
    """Gate B m3: every adopted feature created at stage `building` read "Being built" though all its requirements
    were built and the page said "Built before LAE"."""
    from lae.status import Engine, feature_chip
    write_code(repo)
    log = new_log(repo, "Order page")
    set_log(repo, log, outcome="done", delivers=["ORD-1", "ORD-2"])
    repo.git("add", "shop", "tests_shop")
    repo.lae("checkpoint", log)
    repo.lae("stage", "ORD", "building", "--by", "owner", *SESSION)
    store = repo.store()
    f = store.feature("ORD")
    engine = Engine(store)
    assert feature_chip(f, [engine.status(f, r) for r in f.reqs()])[0] == "Built · 2 not fully checked"
