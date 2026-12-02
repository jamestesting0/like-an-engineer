"""The delivery status table (model.md §6.2): each row, and the proofs that must not count."""

import sys

import pytest

from conftest import SESSION, deliver, new_log, check_cmd, set_log, write_code


def test_not_started_then_planned(repo):
    assert repo.status("ORD-2") == "notstarted"
    repo.lae("new", "plan", "--feature", "ORD")
    plan = repo.root / ".lae/features/order-a-cake/plan.md"
    plan.write_text(plan.read_text(encoding="utf-8").replace("## Steps\n", "## Steps\n### ORD-S1 · Email\n- covers: ORD-2\n- size: small\n"), encoding="utf-8")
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
    deliver(repo)
    repo.lae("confirm", "ORD-1", "works", "--by", "owner", "--on", "local", *SESSION)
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


def test_feature_is_not_done_on_automated_checks_alone(repo):
    from lae.web.state import build
    repo.lae("stage", "ORD", "building", "--by", "owner", *SESSION)
    deliver(repo, "ORD-1")
    deliver(repo, "ORD-2", title="Email")
    feature = next(f for f in build(repo.store())["features"] if f["key"] == "ORD")
    assert feature["status"] != "done", "Done needs a person's confirmation"
    repo.lae("confirm", "ORD-2", "works", "--by", "owner", "--on", "local", *SESSION)
    feature = next(f for f in build(repo.store())["features"] if f["key"] == "ORD")
    assert feature["status"] == "done"


@pytest.mark.parametrize("cmd, runner", [
    (["pytest", "-q"], "pytest"), (["uv", "run", "pytest"], "pytest"), (["uv", "run", "--frozen", "pytest"], "pytest"),
    (["python3", "-m", "pytest"], "pytest"), (["/usr/bin/python3.12", "-m", "unittest"], "unittest"),
    (["npx", "vitest", "run"], "vitest"), (["go", "test", "./..."], "go"), (["cargo", "test"], "cargo"),
    (["CI=1", "jest"], "jest"),
    (["echo", "===== 3 passed in 0.01s ====="], None), (["sh", "-c", "true; echo pytest"], None),
    (["bash", "-c", "pytest"], None), (["true"], None), (["python3", "-c", "print('Ran 3 tests in 0.1s')"], None),
])
def test_a_test_runner_is_recognised_from_the_command_never_from_its_output(cmd, runner):
    from lae.verify import detect_runner
    assert detect_runner(cmd) == runner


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
