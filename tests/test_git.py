"""Checkpoints, record commits and undo (harness.md §4, model.md §10)."""

import os
import stat
import subprocess

import pytest
from pathlib import Path

from conftest import SESSION, check_cmd, deliver, new_log, set_log, write_code


def head(repo) -> str:
    return repo.git("rev-parse", "HEAD").strip()


def test_checkpoint_commits_code_and_record_together_with_trailers(repo):
    log = deliver(repo)
    message = repo.git("log", "-1", "--format=%B")
    assert f"LAE-Log: {log}" in message and "LAE-Delivers: ORD-1" in message and "LAE-Evidence: EV-" in message
    files = repo.git("show", "--name-only", "--format=", "HEAD").split()
    assert "shop/orders.py" in files and any(f.startswith(".lae/log/") for f in files)
    assert repo.git("status", "--porcelain", "--", ".lae").strip() == ""


def test_checkpoint_refuses_when_nothing_is_staged_and_lists_the_changes(repo):
    write_code(repo)
    log = new_log(repo, "Order page", outcome="done", delivers=["ORD-1"])
    out = repo.lae("checkpoint", log, ok=False)
    assert "Nothing is staged" in out and "shop/orders.py" in out


def test_checkpoint_refuses_unfinished_work(repo):
    write_code(repo)
    log = new_log(repo, "Order page", delivers=["ORD-1"])
    repo.git("add", "shop")
    assert "still `in-progress`" in repo.lae("checkpoint", log, ok=False)


def test_checkpoint_refuses_a_secret_until_the_owner_allows_it_once(repo):
    write_code(repo)
    repo.write(".env", "API_KEY=sk-live-0123456789abcdefghijklmnop\n")
    log = new_log(repo, "Order page", outcome="done", delivers=["ORD-1"])
    repo.git("add", "-f", "shop", ".env")
    before = head(repo)
    out = repo.lae("checkpoint", log, ok=False)
    assert ".env" in out and head(repo) == before
    repo.lae("allow-once", ".env", "--by", "owner")
    repo.lae("checkpoint", log)
    assert "LAE-Allowed: .env" in repo.git("log", "-1", "--format=%B")


def test_a_failing_commit_leaves_no_stamp_behind(repo):
    write_code(repo)
    log = new_log(repo, "Order page", outcome="done", delivers=["ORD-1"], checked=["ORD-1"])
    hook = repo.root / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\necho 'lint failed: line too long' >&2\nexit 1\n", encoding="utf-8")
    hook.chmod(hook.stat().st_mode | stat.S_IEXEC)
    repo.git("add", "shop", "tests_shop")
    before = head(repo)
    out = repo.lae("checkpoint", log, ok=False)
    assert "lint failed" in out and head(repo) == before
    entry = next((repo.root / ".lae/log").rglob(f"{log}*.md")).read_text(encoding="utf-8")
    assert "stamp:" not in entry
    assert "paths:" not in (repo.root / ".lae/features/order-a-cake/feature.md").read_text(encoding="utf-8")


def test_record_commits_never_take_the_agents_staged_code(repo):
    write_code(repo)
    repo.git("add", "shop")
    repo.lae("confirm", "ORD-2", "problem", "No email", "--by", "owner", "--on", "local", *SESSION)
    committed = repo.git("show", "--name-only", "--format=", "HEAD").split()
    assert committed and all(f.startswith(".lae/") for f in committed)
    assert "shop/orders.py" in repo.git("diff", "--cached", "--name-only"), "the agent's staged work is still staged"


def test_undo_refuses_a_dirty_tree(repo):
    log = deliver(repo)
    repo.write("shop/orders.py", "def summary(cake):\n    return 'edited, not saved'\n")
    assert "aren't saved yet" in repo.lae("undo", log, ok=False)


def test_undo_that_would_conflict_changes_nothing_and_offers_and_later(repo):
    first = deliver(repo)
    repo.write("shop/orders.py", "def summary(cake):\n    return f'{cake} ordered, thank you'\n")
    second = new_log(repo, "Friendlier wording", outcome="done", type=["quality-of-life"])
    repo.git("add", "shop/orders.py")
    repo.lae("checkpoint", second)
    before = head(repo)
    out = repo.lae("undo", first, ok=False)
    assert "--and-later" in out and head(repo) == before
    assert repo.git("status", "--porcelain").strip() == ""
    repo.lae("undo", first, "--and-later")
    assert not (repo.root / "shop/orders.py").exists()
    assert "LAE-Reverts:" in repo.git("log", "-1", "--format=%B")


def test_undo_keeps_the_records_and_says_what_git_cannot_undo(repo):
    write_code(repo)
    repo.write("migrations/001_orders.sql", "CREATE TABLE orders (id INTEGER);\n")
    log = new_log(repo, "Orders table", outcome="done", delivers=["ORD-1"])
    repo.git("add", "shop", "tests_shop", "migrations")
    repo.lae("checkpoint", log)
    preview = repo.lae("undo", log, "--dry-run")
    assert "data already changed in a database" in preview
    repo.lae("undo", log)
    assert list((repo.root / ".lae/log").rglob(f"{log}*.md")), "the undone work's log entry stays"


def test_checkpoints_off_never_commits(repo):
    store = repo.store()
    settings = store.settings
    settings["workflow"]["checkpoints"] = "off"
    store.save_settings(settings)
    write_code(repo)
    log = new_log(repo, "Order page", outcome="done", delivers=["ORD-1"], checked=["ORD-1"])
    before = head(repo)
    repo.lae("checkpoint", log)
    repo.lae("confirm", "ORD-2", "problem", "Blank page", "--by", "owner", "--on", "local", *SESSION)
    assert head(repo) == before
    assert repo.status("ORD-1") == "unsaved"


def test_record_commit_waits_during_a_merge(repo):
    deliver(repo)
    repo.git("checkout", "-q", "-b", "other")
    repo.write("shop/orders.py", "def summary(cake):\n    return 'other branch'\n")
    repo.git("commit", "-qam", "other change")
    repo.git("checkout", "-q", "main")
    repo.write("shop/orders.py", "def summary(cake):\n    return 'main branch'\n")
    repo.git("commit", "-qam", "main change")
    subprocess.run(["git", "merge", "-q", "other"], cwd=repo.root, capture_output=True)  # conflicts, by design
    assert (repo.root / ".git" / "MERGE_HEAD").exists()
    before = head(repo)
    repo.lae("confirm", "ORD-2", "problem", "No email", "--by", "owner", "--on", "local", *SESSION)
    assert head(repo) == before, "no commit in the middle of someone's merge"
    assert (repo.root / ".git" / "lae" / "pending-records.json").exists()


def test_records_are_tracked_even_when_the_projects_gitignore_names_their_folders(repo):
    """GitHub's Python template ignores `build/` and `lib/`; many projects ignore `log/` or `parts/`."""
    (repo.root / ".gitignore").write_text("__pycache__/\nlog/\nparts/\nbuild/\n", encoding="utf-8")
    repo.git("commit", "-qam", "stricter ignores")
    repo.lae("new", "part", "Order server")
    log = deliver(repo)
    committed = repo.git("ls-files", ".lae").split()
    assert any(f.startswith(".lae/log/") for f in committed) and any(f.startswith(".lae/map/parts/") for f in committed)
    assert log in repo.git("log", "-1", "--format=%B")
    (repo.root / ".lae/.gitignore").unlink()
    repo.lae("new", "part", "Email sender")
    assert "Git ignores these records" in repo.lae("check", ok=False)


def test_a_failed_undo_commit_leaves_nothing_behind(repo):
    log = deliver(repo)
    hook = repo.root / ".git" / "hooks" / "pre-commit"
    hook.write_text("#!/bin/sh\necho 'blocked by a check' >&2\nexit 1\n", encoding="utf-8")
    hook.chmod(hook.stat().st_mode | stat.S_IEXEC)
    before = head(repo)
    out = repo.lae("undo", log, ok=False)
    assert "blocked by a check" in out and head(repo) == before
    assert repo.git("status", "--porcelain").strip() == "", "no half-undone code, no stray log entry"
    assert not (repo.root / ".git" / "REVERT_HEAD").exists()


def test_applying_the_playbook_commits_only_the_playbook(repo):
    from lae import playbook
    write_code(repo)
    repo.git("add", "shop")
    repo.git("commit", "-qm", "code")
    repo.write("shop/wip.py", "unfinished = True\n")
    repo.git("add", "shop/wip.py")
    doc = playbook.draft(repo.store())
    playbook.set_status(repo.store(), doc.meta["id"], "approved")
    playbook.apply(repo.store(), doc.meta["id"])
    committed = repo.git("show", "--name-only", "--format=", "HEAD").split()
    assert "AGENTS.md" in committed and "shop/wip.py" not in committed
    assert "shop/wip.py" in repo.git("diff", "--cached", "--name-only"), "the agent's staged work stays staged"


def test_the_working_agreement_names_no_path_from_this_computer(repo):
    import getpass
    text = (repo.root / "AGENTS.md").read_text(encoding="utf-8")
    assert "`lae`" in text and getpass.getuser() not in text and str(Path.home()) not in text


def test_a_screenshot_is_copied_into_the_records(repo, tmp_path):
    shot = tmp_path / "screen.png"
    shot.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 64)
    repo.lae("confirm", "ORD-1", "problem", "Blank page", "--by", "owner", "--on", "local", "--image", str(shot), *SESSION)
    line = repo.store().feature("ORD").reqs()[0].items("confirmations")[-1]
    name = line.split("image:")[1].split(" ")[0]
    assert "/" not in name and (repo.root / ".lae" / "attachments" / name).read_bytes() == shot.read_bytes()


def test_an_applied_playbook_contains_the_whole_proposal(repo):
    from lae import playbook
    repo.lae("rule", "propose", "Prices are stored in cents", "--source", "code shop/orders.py")
    repo.lae("rule", "adopt", "RULE-1", "--by", "owner", *SESSION)
    doc = playbook.draft(repo.store())
    playbook.set_status(repo.store(), doc.meta["id"], "approved")
    playbook.apply(repo.store(), doc.meta["id"])
    agents = (repo.root / "AGENTS.md").read_text(encoding="utf-8")
    assert "## Overview" in agents and "Prices are stored in cents" in agents
    assert not any("missing" in line for line in playbook.status(repo.store()))


def test_new_work_must_say_what_it_delivers(repo):
    write_code(repo)
    log = new_log(repo, "Order page", outcome="done")
    repo.git("add", "shop", "tests_shop")
    out = repo.lae("checkpoint", log, ok=False)
    assert "--delivers" in out
    repo.lae("log", "set", log, "--delivers", "ORD-1")
    repo.lae("checkpoint", log)
    assert repo.status("ORD-1") == "built"


def test_a_passing_check_joins_the_open_log_entry(repo):
    write_code(repo)
    log = new_log(repo, "Order page")
    out = repo.lae("verify", "--covers", "ORD-1", *check_cmd())
    assert f"Added to {log}" in out
    repo.lae("log", "set", log, "--outcome", "done", "--delivers", "ORD-1")
    repo.git("add", "shop", "tests_shop")
    repo.lae("checkpoint", log)
    assert repo.status("ORD-1") == "evidence"


def test_updating_a_saved_entry_makes_a_record_commit_not_a_second_checkpoint(repo):
    log = deliver(repo)
    repo.lae("log", "set", log, "--summary", "Customers can now order a cake.")
    repo.lae("checkpoint", log)
    assert "LAE-Record:" in repo.git("log", "-1", "--format=%B")
    checkpoints = repo.git("log", "--format=%(trailers:key=LAE-Log,valueonly)").split()
    assert checkpoints.count(log) == 1


def test_a_decision_reason_given_in_words_is_kept_as_the_reason(repo):
    import json
    out = repo.lae("new", "decision", "Use SQLite", "--reason", "One file is enough for one shop", "--json")
    doc = repo.store().find_doc(json.loads(out)["id"])
    assert doc.meta["reason"]["origin"] == "given" and "One file is enough" in doc.section("Why")
    assert "--why" in repo.lae("new", "decision", "Use Render", ok=False)


def test_filling_in_a_saved_entry_afterwards_gives_its_requirements_their_proof(repo):
    """What the live trial agent did: checkpoint first, then fill in what the work delivered."""
    write_code(repo)
    log = new_log(repo, "Order page", type=["quality-of-life"])
    repo.lae("verify", "--covers", "ORD-1", *check_cmd())
    repo.lae("log", "set", log, "--outcome", "done", "--checked", "", "--evidence", "")
    ev = repo.lae("list", "evidence", "--json")
    repo.git("add", "shop", "tests_shop")
    repo.lae("checkpoint", log)
    assert repo.status("ORD-1") == "notstarted"
    import json
    ev_id = json.loads(ev)[0]["id"]
    repo.lae("log", "set", log, "--delivers", "ORD-1", "--checked", "ORD-1", "--evidence", ev_id)
    repo.lae("checkpoint", log)
    assert repo.status("ORD-1") == "evidence"


def test_what_the_live_agent_did_now_ends_with_proof(repo):
    """Live trial: tests ran first, the entry was written later, evidence listed but `checked` left empty, and
    several requirements given to --covers with commas. Delivered and tested must show as tested."""
    write_code(repo)
    ev = repo.lae("verify", "--covers", "ORD-1,ORD-2", *check_cmd()).split(":")[0]
    log = new_log(repo, "Order page")
    repo.lae("log", "set", log, "--outcome", "done", "--delivers", "ORD-1,ORD-2", "--evidence", ev)
    repo.git("add", "shop", "tests_shop")
    repo.lae("checkpoint", log)
    assert repo.status("ORD-1") == "evidence" and repo.status("ORD-2") == "evidence"


def test_log_set_alone_repairs_already_saved_work(repo):
    write_code(repo)
    ev = repo.lae("verify", "--covers", "ORD-1", *check_cmd()).split(":")[0]
    log = new_log(repo, "Order page", type=["quality-of-life"], outcome="done")
    repo.git("add", "shop", "tests_shop")
    repo.lae("checkpoint", log)
    assert repo.status("ORD-1") == "notstarted"
    repo.lae("log", "set", log, "--delivers", "ORD-1", "--evidence", ev)
    assert repo.status("ORD-1") == "evidence"
    assert repo.git("status", "--porcelain", "--", ".lae").strip() == "", "the repair is committed as a record"


@pytest.mark.skipif(os.name == "nt", reason="Windows folders can't be made read-only with chmod")
def test_a_read_only_git_folder_never_crashes_lae(repo):
    """Codex's workspace-write sandbox keeps .git read-only: records still work, commits ask for approval."""
    import os
    from lae.paths import local_dir
    write_code(repo)
    git_dir, lae_local = repo.root / ".git", repo.root / ".git" / "lae"
    lae_local.mkdir(exist_ok=True)
    modes = {p: p.stat().st_mode for p in (git_dir, lae_local)}
    for p in modes:
        os.chmod(p, 0o555)
    local_dir.cache_clear()
    try:
        before = head(repo)
        log = new_log(repo, "Order page")
        out = repo.lae("verify", "--covers", "ORD-1", *check_cmd())
        assert "automated test" in out
        repo.lae("confirm", "ORD-2", "problem", "No email", "--by", "owner", "--on", "local", *SESSION)
        repo.lae("log", "set", log, "--outcome", "done", "--delivers", "ORD-1")
        assert "outside the sandbox" in repo.lae("checkpoint", log, ok=False)
        assert head(repo) == before and repo.status("ORD-2") == "problem"
    finally:
        for p, mode in modes.items():
            os.chmod(p, mode)
        local_dir.cache_clear()


def test_saving_a_client_note_and_requirement_free_work_point_to_requirements(repo):
    """In the trial the agent saved the client's note, then built without requirements, so nothing could be
    verified or shown as checked. LAE's own output now names the next step at both moments."""
    from conftest import new_log, set_log, write_code
    out = repo.lae("new", "source", "Supervisor's config request", "--type", "email")
    assert "requirements before building" in out and "source: note SRC-" in out
    write_code(repo)
    log = new_log(repo, "Config check")
    set_log(repo, log, outcome="done", type=["operations"])
    repo.git("add", "shop", "tests_shop")
    assert "delivers no requirement" in repo.lae("checkpoint", log)


def test_a_new_project_never_looks_like_one_to_adopt_because_of_lae_s_own_setup(tmp_path, monkeypatch, capsys):
    """The survey right after `lae init` in an empty folder counted LAE's 17 files and its first commit as the
    project's history, and the setup skill adopts when it finds existing work."""
    from conftest import Repo, git
    root = tmp_path / "fresh"
    root.mkdir()
    monkeypatch.setenv("LAE_HOME", str(tmp_path / "home"))
    monkeypatch.chdir(root)
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.name", "Test Owner")
    git(root, "config", "user.email", "owner@example.com")
    r = Repo(root, capsys)
    r.lae("init", "--name", "Pickup notes", "--summary", "Customers see their pickup note.", "--owner", "Sam")
    assert "nothing to adopt" in r.lae("survey")
    r.write("app.py", "print('hi')\n")
    r.git("add", "app.py")
    r.git("commit", "-qm", "first page")
    out = r.lae("survey")
    assert out.startswith("1 file ·") and "History: 1 commit from" in out
    assert "Most changed: app.py (1)" in out and "Largest: app.py (1 line)" in out
