"""Checkpoints, record commits and undo (harness.md §4, model.md §10)."""

import os
import re
import stat
import subprocess

import pytest
from pathlib import Path

from conftest import SESSION, check_cmd, deliver, new_log, set_log, write_code


def head(repo) -> str:
    return repo.git("rev-parse", "HEAD").strip()


def test_a_command_waits_for_another_git_process_to_let_go_of_the_repository(repo):
    """On a slow Windows runner a `lae` command failed with "index.lock: File exists": the project's web app was
    committing at that moment. An editor's git view does the same on owners' computers."""
    import threading
    write_code(repo)
    lock = repo.root / ".git/index.lock"
    lock.write_text("", encoding="utf-8")
    threading.Timer(0.5, lock.unlink).start()  # the other process finishes half a second later
    from lae.paths import git
    git(repo.root, "add", "-A")
    assert not lock.exists() and "shop/orders.py" in git(repo.root, "diff", "--cached", "--name-only")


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


def test_adopting_a_study_saves_the_decision_its_link_and_the_statement_in_one_record_commit(repo):
    """A decision committed without the study's link (or the owner's statement) would leave the next clone with an
    adopted decision whose study still asks to be adopted."""
    from test_studies import SLUG, ready_study
    ready_study(repo)
    write_code(repo)
    repo.git("add", "shop")
    repo.lae("study", "adopt", SLUG, "--by", "owner", *SESSION)
    committed = repo.git("show", "--name-only", "--format=", "HEAD").split()
    assert any("/decisions/DEC-" in f for f in committed) and f".lae/studies/{SLUG}/study.md" in committed
    assert any(f.startswith(".lae/statements/") for f in committed) and all(f.startswith(".lae/") for f in committed)
    assert f"LAE-Record: study adopt {SLUG}" in repo.git("log", "-1", "--format=%B")
    # Only the budget written into the brief by hand is left: it isn't the command's to commit.
    assert repo.git("status", "--porcelain", "--", ".lae").split() == ["M", ".lae/project.md"]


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


def test_the_owners_yes_to_a_playbook_change_is_kept_with_their_words_and_can_be_taken_back(repo):
    """Gate B: `lae playbook approve` took no who, how or quote and left nothing for the owner to check, so an agent
    could approve its own rules in the owner's name."""
    from lae import playbook
    from lae.statements import dispute, unacknowledged
    pb = playbook.draft(repo.store()).meta["id"]
    assert "--by" in repo.lae("playbook", "approve", pb, ok=False)
    # S12: an unedited draft's placeholder summary was approved and became the playbook's commit message.
    assert "placeholder" in repo.lae("playbook", "approve", pb, "--by", "owner", *SESSION, ok=False)
    path = next((repo.root / ".lae/playbook/proposals").glob(f"{pb}*.md"))
    path.write_text(path.read_text(encoding="utf-8").replace(playbook.PLACEHOLDER, "Agents now follow two house rules."), encoding="utf-8")
    # Gate B m6: a yes from chat needs its session and words, as `confirm` and `freeze` ask.
    assert "session" in repo.lae("playbook", "approve", pb, "--by", "owner", "--via", "chat", ok=False)
    repo.lae("playbook", "approve", pb, "--by", "owner", *SESSION)
    mine = [b for b in unacknowledged(repo.store()) if b["kind"] == "playbook-approve"]
    assert len(mine) == 1 and mine[0]["ref"] == pb and mine[0]["quote"]
    assert next(d for d in playbook.proposals(repo.store()) if d.meta["id"] == pb).meta["status"] == "approved"
    dispute(repo.store(), mine[0]["id"])
    assert next(d for d in playbook.proposals(repo.store()) if d.meta["id"] == pb).meta["status"] == "open"


def test_applying_the_playbook_commits_only_the_playbook(repo):
    from lae import playbook
    write_code(repo)
    repo.git("add", "shop")
    repo.git("commit", "-qm", "code")
    repo.write("shop/wip.py", "unfinished = True\n")
    repo.git("add", "shop/wip.py")
    doc = playbook.draft(repo.store())
    doc.meta["summary"] = "Agents follow the shop's rules."
    doc.save()
    playbook.set_status(repo.store(), doc.meta["id"], "approved")
    # Records the agent is still writing: applying committed the whole .lae folder, these included.
    feature = repo.root / ".lae/features/order-a-cake/feature.md"
    feature.write_text(feature.read_text(encoding="utf-8") + "\nA note not saved yet.\n", encoding="utf-8")
    repo.write(".lae/map/parts/kitchen.md", "---\nkind: part\nid: kitchen\ntitle: Kitchen\n---\n")
    playbook.apply(repo.store(), doc.meta["id"])
    committed = repo.git("show", "--name-only", "--format=", "HEAD").split()
    assert "AGENTS.md" in committed and "shop/wip.py" not in committed
    assert not {".lae/features/order-a-cake/feature.md", ".lae/map/parts/kitchen.md"} & set(committed)
    assert "shop/wip.py" in repo.git("diff", "--cached", "--name-only"), "the agent's staged work stays staged"


def test_the_playbook_draft_names_an_areas_code_and_the_briefs_commands(repo):
    """`lae playbook draft` said "(no paths yet)" for every area, which owns no files itself (its parts do), and read
    the brief's fenced command blocks with the pattern for inline code, so the Commands block held `bash` and prose."""
    from lae import playbook
    for pid, parent, paths, role in (("ordering", None, [], "internal"), ("order-server", "ordering", ["shop/orders.py"], "internal"),
                                     ("order-page", "ordering", ["shop/templates/**"], "internal"), ("stripe", None, [], "service")):
        repo.write(f".lae/map/parts/{pid}.md", f"---\nkind: part\nid: {pid}\ntitle: {pid.title()}\nparent: {parent or ''}\n"
                   f"role: {role}\nsummary: Takes orders.\npaths: {paths}\ndepends_on: []\n---\n## What it does\n")
    brief = repo.root / ".lae/project.md"
    brief.write_text(brief.read_text(encoding="utf-8").replace(
        "## How to run it\n", "## How to run it\nStart the shop on this computer:\n\n```bash\n# from the project folder\n"
        "python3 -m http.server 8000\n```\n\nRun the tests with `python3 -m unittest`.\n"), encoding="utf-8")
    text = playbook.draft_text(repo.store())
    row = next(line for line in text.splitlines() if line.startswith("| Ordering |"))
    assert "shop/orders.py" in row and "shop/templates/**" in row
    assert "| Stripe |" not in text and "(no paths yet)" not in text, "an outside service owns no files (Gate B)"
    assert text.split("## Commands\n", 1)[1] == "```bash\npython3 -m http.server 8000\npython3 -m unittest\n```"


def test_init_says_beforehand_that_it_commits(tmp_path, monkeypatch, capsys):
    """`lae init --dry-run` listed the files it would write but not that it commits them."""
    r = fresh_repo(tmp_path, monkeypatch, capsys)
    r.write("app.py", "print('hi')\n")
    commit_all(r, "start")
    assert "commit" in r.lae("init", "--dry-run")
    lae_init(r)
    assert r.git("log", "-1", "--format=%s").startswith("LAE: set up LAE")


def test_the_working_agreement_names_no_path_from_this_computer(repo, monkeypatch):
    private_command = str(repo.root.parent / "private-home-proof" / "bin" / "lae")
    monkeypatch.setattr("lae.init.lae_command", lambda: private_command)
    repo.lae("init")
    text = (repo.root / "AGENTS.md").read_text(encoding="utf-8")
    assert "`lae`" in text and "private-home-proof" not in text and str(Path.home()) not in text


def test_a_screenshot_is_copied_into_the_records(repo, tmp_path):
    shot = tmp_path / "screen.png"
    shot.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 64)
    repo.lae("confirm", "ORD-1", "problem", "Blank page", "--by", "owner", "--on", "local", "--image", str(shot), *SESSION)
    line = repo.store().feature("ORD").reqs()[0].items("confirmations")[-1]
    name = line.split("image:")[1].split(" ")[0]
    assert "/" not in name and (repo.root / ".lae" / "attachments" / name).read_bytes() == shot.read_bytes()


def test_an_applied_playbook_contains_the_whole_proposal(repo):
    from lae import playbook
    repo.lae("rule", "propose", "Prices are stored in cents", "--source", "code shop/orders.py", "--plain", "Prices are kept as whole cents, so totals never round wrongly")
    repo.lae("rule", "adopt", "RULE-1", "--by", "owner", *SESSION)
    doc = playbook.draft(repo.store())
    doc.meta["summary"] = "Agents follow the shop's rules."
    doc.save()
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


def test_a_check_for_one_requirement_never_joins_open_work_on_another(repo):
    """Trial 2, S7: a fix for one requirement was checked while another requirement's entry was still open; the
    test result joined that other entry, and the agent had to take it off by hand."""
    write_code(repo)
    new_log(repo, "Order email", delivers=["ORD-2"])
    assert "Added to" not in repo.lae("verify", "--covers", "ORD-1", *check_cmd())
    mine = new_log(repo, "Order page")
    assert f"Added to {mine}" in repo.lae("verify", "--covers", "ORD-1", *check_cmd())


def test_files_running_the_code_makes_never_block_a_checkpoint_or_get_into_one(repo):
    """Gate B, S0: in a project started in an empty folder (no ignore lines for Python yet), the check recorded the
    `__pycache__` files its run left, and every later checkpoint was refused until the agent found a way around it;
    staging them instead committed them as part of the work."""
    repo.write(".gitignore", ".DS_Store\n")
    repo.git("add", ".gitignore")
    repo.git("commit", "-qm", "No ignore lines for Python yet")
    write_code(repo)
    repo.write("shop/__pycache__/orders.cpython-313.pyc", "compiled")
    log = new_log(repo, "Order page")
    repo.lae("verify", "--covers", "ORD-1", *check_cmd())
    repo.lae("log", "set", log, "--outcome", "done", "--delivers", "ORD-1")
    repo.git("add", "shop", "tests_shop")
    assert "is made by running the code" in repo.lae("checkpoint", log, ok=False)
    repo.git("restore", "--staged", "shop/__pycache__", "tests_shop/__pycache__")
    repo.lae("checkpoint", log)
    assert "__pycache__" not in repo.git("show", "--stat", "HEAD")


def test_updating_a_saved_entry_makes_a_record_commit_not_a_second_checkpoint(repo):
    log = deliver(repo)
    repo.lae("log", "set", log, "--summary", "Customers can now order a cake.")
    repo.write("shop/other.py", "x = 1\n")
    out = repo.lae("checkpoint", log)
    assert "LAE-Record:" in repo.git("log", "-1", "--format=%B")
    # Said as what it is, with what it left unsaved (S12: "saved" was reported for a records-only commit).
    assert "Updated the record of" in out and "Not saved by this: shop/other.py" in out and "Saved checkpoint" not in out
    checkpoints = repo.git("log", "--format=%(trailers:key=LAE-Log,valueonly)").split()
    assert checkpoints.count(log) == 1


def test_an_entry_carried_along_in_another_checkpoint_is_not_taken_as_saved(repo):
    """S12's fourth run: the next request's entry, still in progress, went into the first request's checkpoint (a
    checkpoint commits every changed record). Its own checkpoint, code changed but not staged, was then taken for an
    update of an already saved entry: LAE made a records-only commit and said "Saved checkpoint"."""
    from conftest import set_log
    later = new_log(repo, "Order email")
    deliver(repo)
    repo.write("shop/orders.py", "def summary(cake):\n    return f'{cake} ordered, email sent'\n")
    set_log(repo, later, outcome="done", delivers=["ORD-2"])
    out = repo.lae("checkpoint", later, ok=False)
    assert "Nothing is staged" in out and "shop/orders.py" in out
    repo.git("add", "shop")
    repo.lae("checkpoint", later)
    assert later in repo.git("log", "-1", "--format=%(trailers:key=LAE-Log,valueonly)")
    assert "shop/orders.py" in repo.git("show", "--stat", "--format=", "HEAD")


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
    assert repo.status("ORD-1") == "building", "tested but not delivered yet: being built, not \"Not started\""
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
    assert repo.status("ORD-1") == "building", "tested but not delivered yet"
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


def fresh_repo(tmp_path, monkeypatch, capsys):
    """An empty git repository without LAE, and no agent sessions on this computer yet."""
    from conftest import Repo, git
    root = tmp_path / "fresh"
    root.mkdir()
    monkeypatch.setenv("LAE_HOME", str(tmp_path / "home"))
    monkeypatch.chdir(root)
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.name", "Test Owner")
    git(root, "config", "user.email", "owner@example.com")
    git(root, "config", "commit.gpgsign", "false")
    return Repo(root, capsys)


def lae_init(r) -> None:
    r.lae("init", "--name", "Pickup notes", "--summary", "Customers see their pickup note.", "--owner", "Sam")


def commit_all(r, message: str) -> None:
    r.git("add", "-A")
    r.git("commit", "-qm", message)


def test_a_new_project_never_looks_like_one_to_adopt_because_of_lae_s_own_setup(tmp_path, monkeypatch, capsys):
    """The survey right after `lae init` in an empty folder counted LAE's 17 files and its first commit as the
    project's history, and the setup skill adopts when it finds existing work."""
    r = fresh_repo(tmp_path, monkeypatch, capsys)
    lae_init(r)
    assert "nothing to adopt" in r.lae("survey")
    r.write("app.py", "print('hi')\n")
    r.git("add", "app.py")
    r.git("commit", "-qm", "first page")
    out = r.lae("survey")
    assert out.startswith("1 file ·") and "History: 1 commit from" in out
    assert "Most changed: app.py (1)" in out and "Largest: app.py (1 line)" in out


def test_the_survey_lists_the_project_s_own_instruction_file_and_the_secret_in_it(tmp_path, monkeypatch, capsys):
    """The survey left out every root AGENTS.md and CLAUDE.md as LAE's setup, so a project's own CLAUDE.md was missing
    from Documents and a key committed in it was never reported. Only a file holding nothing but LAE's block is LAE's."""
    r = fresh_repo(tmp_path, monkeypatch, capsys)
    r.write("CLAUDE.md", "# House rules\nDeploy with API_KEY=sk-live-0123456789abcdefghijklmnop\n")
    r.write("app.py", "print('hi')\n")
    commit_all(r, "start")
    lae_init(r)  # writes LAE's block into CLAUDE.md, and an AGENTS.md that holds nothing else
    out = r.lae("survey")
    assert out.startswith("2 files ·")
    assert "Documents: CLAUDE.md\n" in out
    assert "Looks like secrets in the repository: CLAUDE.md" in out


def test_the_setup_conversation_is_not_a_past_session_to_adopt(tmp_path, monkeypatch, capsys):
    """Claude Code writes the running session's transcript as it goes, so the survey right after `lae init` in an
    empty folder counted the setup conversation itself as a past session, and the setup skill adopted the folder."""
    import time
    from lae.sessions import encode
    r = fresh_repo(tmp_path, monkeypatch, capsys)
    folder = tmp_path / "home" / ".claude" / "projects" / encode(r.root.resolve())
    folder.mkdir(parents=True)
    setup = folder / "setup-conversation.jsonl"
    setup.write_text('{"type": "user"}\n', encoding="utf-8")
    lae_init(r)
    with setup.open("a", encoding="utf-8") as f:  # the conversation goes on after `lae init`
        f.write('{"type": "assistant"}\n')
    assert "nothing to adopt" in r.lae("survey")
    earlier = folder / "earlier-conversation.jsonl"
    earlier.write_text('{"type": "user"}\n', encoding="utf-8")
    yesterday = time.time() - 86400
    os.utime(earlier, (yesterday, yesterday))
    assert "Past agent sessions for this project: 1\n" in r.lae("survey")


def test_a_folder_of_code_not_committed_yet_is_a_project_to_adopt(tmp_path, monkeypatch, capsys):
    """A non-coder's folder of code that was never in git: `git init` and `lae init` commit only LAE's files, and the
    survey, reading committed files only, said there was nothing to adopt."""
    r = fresh_repo(tmp_path, monkeypatch, capsys)
    r.write("src/app.py", "import flask\n")
    r.write("requirements.txt", "flask>=3\n")
    lae_init(r)
    out = r.lae("survey")
    assert "nothing to adopt" not in out
    assert out.startswith("2 files · Python 1") and "Built with: flask" in out
    assert "Not committed yet: 2 files" in out


def test_the_survey_counts_merges_and_the_owner_s_own_gitignore_and_agents_md_commits(tmp_path, monkeypatch, capsys):
    """Commits were dropped when every file they touched was one LAE also writes. A merge lists no files, so every
    merge was dropped, and so were the owner's own .gitignore and AGENTS.md commits: history shrank and began later."""
    r = fresh_repo(tmp_path, monkeypatch, capsys)
    r.write(".gitignore", "node_modules/\n.cache/\n")
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2024-03-01T12:00:00+00:00")
    commit_all(r, "Initial commit")
    monkeypatch.delenv("GIT_COMMITTER_DATE")
    r.write("app.py", "print('hi')\n")
    commit_all(r, "Add the app")
    r.git("checkout", "-qb", "feature")
    r.write("feature.py", "print('new')\n")
    commit_all(r, "Add a feature")
    r.git("checkout", "-q", "main")
    r.git("merge", "-q", "--no-ff", "feature", "-m", "Merge pull request #1")
    r.write("AGENTS.md", "# House rules\n- Keep pages short.\n")
    commit_all(r, "House rules")
    lae_init(r)  # LAE's own record commit isn't the project's history
    assert "History: 5 commits from 2024-03-01" in r.lae("survey")


def test_largest_skips_binary_and_very_large_files_and_orders_ties_by_path(tmp_path, monkeypatch, capsys):
    """"Largest" read every code-suffixed file whole: a dump over the large-file limit went into memory and topped
    the list, a binary video named .ts was listed as code, and equal files came in a different order each run."""
    r = fresh_repo(tmp_path, monkeypatch, capsys)
    r.write("big.py", "a\nb\nc\n")
    for name in "fedcba":
        r.write(f"{name}.py", "x\ny\n")
    (r.root / "intro.ts").write_bytes(bytes(range(256)) * 64)  # a video named .ts: 64 newline bytes, but binary
    (r.root / "seed.sql").write_bytes(b"insert into cakes values (1);\n" * 400_000)  # 12 MB, over the 10 MB limit
    commit_all(r, "start")
    out = r.lae("survey")
    assert "Largest: big.py (3 lines), a.py (2 lines), b.py (2 lines), c.py (2 lines), d.py (2 lines)\n" in out
    assert "Very large files: seed.sql" in out


@pytest.mark.skipif(os.name == "nt", reason="Windows files can't be made unreadable with chmod")
def test_an_unreadable_code_file_doesn_t_stop_the_survey(tmp_path, monkeypatch, capsys):
    """Counting lines for "Largest" raised PermissionError on a tracked file the owner can't read."""
    r = fresh_repo(tmp_path, monkeypatch, capsys)
    r.write("app.py", "print('hi')\n")
    locked = r.write("locked.py", "x = 1\n")
    commit_all(r, "start")
    locked.chmod(0)
    try:
        out = r.lae("survey")
    finally:
        locked.chmod(0o644)
    assert "Largest: app.py (1 line)" in out


def test_the_busiest_folders_leave_out_lae_s_records_and_single_counts_read_singular(repo):
    """Every checkpoint commits `.lae/` records with the code, so the busiest folders led with `.lae`; and one test
    file or one CI workflow read "1 files", "1 workflows"."""
    deliver(repo)
    repo.write(".github/workflows/test.yml", "on: push\n")
    commit_all(repo, "Run the tests on each push")
    out = repo.lae("survey")
    assert "Tests: 1 file · CI: 1 workflow\n" in out
    history = next(line for line in out.splitlines() if line.startswith("History:"))
    assert "busiest: shop," in history and ".lae" not in history


def test_a_check_up_survey_leaves_what_adoption_read_as_it_was(repo):
    """Every check-up starts with `lae survey`, which rewrote survey.json, so the Project guide said adoption had
    read files and commits made long after it."""
    from lae.web.state import build
    write_code(repo)
    commit_all(repo, "Order page")
    repo.lae("survey")
    repo.lae("adopt", "plan", "standard")
    log = new_log(repo, "LAE learned this project")
    set_log(repo, log, outcome="no-code-change", type=["research"])
    repo.lae("checkpoint", log, "--adopt")
    read = build(repo.store())["adoption"]["read"]
    # Saved changes before LAE joined, merges not counted: the "start" commit (the order page came after `lae init`).
    assert read.startswith("4 files and 1 saved change (not counting merges)")
    repo.write("shop/invoices.py", "def total():\n    return 0\n")
    commit_all(repo, "Invoices")
    assert repo.lae("survey").startswith("5 files ·"), "the check-up still sees the project as it is today"
    assert build(repo.store())["adoption"]["read"] == read


def test_the_guide_counts_commits_before_lae_joined_without_merges(tmp_path, monkeypatch, capsys):
    """The guide said "213 saved changes" where git showed 281 commits before LAE's first (216 without merges): the
    count it shows now has one definition, commits before LAE joined, merges not counted, and says so."""
    from lae.adopt import commits_before_lae
    r = fresh_repo(tmp_path, monkeypatch, capsys)
    r.write("app.py", "print('hi')\n")
    commit_all(r, "start")
    r.git("checkout", "-qb", "menu")
    r.write("menu.py", "MENU = []\n")
    commit_all(r, "menu")
    r.git("checkout", "-q", "main")
    r.write("app.py", "print('hello')\n")
    commit_all(r, "greeting")
    r.git("merge", "-q", "--no-ff", "-m", "Merge menu", "menu")
    lae_init(r)
    r.write("later.py", "x = 1\n")
    commit_all(r, "after LAE joined")
    assert commits_before_lae(r.root) == 3, "start, menu and greeting; not the merge, not later"


def test_untracked_tool_folders_are_left_out_of_the_survey_and_counted(tmp_path, monkeypatch, capsys):
    """A virtual environment the project's own .gitignore doesn't name (`python -m venv env` before Python 3.13 writes no
    .gitignore inside it) counted as the project's code: hundreds of files, third-party "Largest" files, a licence list
    flagged as a secret and a reading estimate thousands of times too high, at adoption and at every check-up."""
    r = fresh_repo(tmp_path, monkeypatch, capsys)
    r.write(".gitignore", "*.sqlite3\n")
    r.write("app.py", "print('hi')\n")
    commit_all(r, "start")
    r.write("env/pyvenv.cfg", "home = /usr/bin\n")
    r.write("env/lib/python3.12/site-packages/lexers/_builtins.py", "x = 1\n" * 5000)
    r.write("env/lib/python3.12/site-packages/licenses/_spdx.py", "KEY = 'sk-live-0123456789abcdefghijklmnop'\n")
    r.write("web/node_modules/left-pad/index.js", "module.exports = 1;\n")
    r.write("__pycache__/app.cpython-312.pyc", "compiled\n")
    r.write(".tox/py312/lib/helper.py", "y = 2\n")
    r.write("notes.py", "# ideas\n")  # the owner's own file, not committed yet, still counts
    lae_init(r)
    out = r.lae("survey")
    assert out.startswith("3 files · Python 2\n")
    assert "Not committed yet: 1 file\n" in out
    assert "Left out: 6 files in folders of installed packages or caches, not committed yet: " \
           ".tox/, __pycache__/, env/, web/node_modules/\n" in out
    assert "Largest: app.py (1 line), notes.py (1 line)\n" in out
    assert "secrets" not in out
    assert int(re.search(r"Standard ~([\d,]+)", out).group(1).replace(",", "")) < 100


def test_a_secret_not_committed_yet_is_not_called_a_secret_in_the_repository(tmp_path, monkeypatch, capsys):
    """Files never committed went through the secret scan under "Looks like secrets in the repository", which the
    adoption skill turns into a health item: the owner was told a key was in git when it never was."""
    from importlib import resources
    r = fresh_repo(tmp_path, monkeypatch, capsys)
    r.write(".gitignore", "node_modules/\n")
    r.write("app.py", "print('hi')\n")
    r.write("deploy.sh", "TOKEN=ghp_" + "a" * 36 + "\n")
    commit_all(r, "start")
    r.write(".env", "DB_PASSWORD=not-a-real-one\n")
    r.write("settings_local.py", "API_KEY = 'sk-live-0123456789abcdefghijklmnop'\n")
    lae_init(r)
    out = r.lae("survey")
    assert "Looks like secrets in the repository: deploy.sh\n" in out
    assert "Looks like secrets in your files, not saved in git: .env, settings_local.py\n" in out
    skill = Path(str(resources.files("lae") / "skills" / "lae-init" / "references" / "adopt.md")).read_text(encoding="utf-8")
    health = skill.split("7. **Health.**", 1)[1].split("\n8. ", 1)[0]
    assert "in the repository" in health and "in your files, not saved in git" in health, \
        "the skill makes a health item only of committed secrets and tells the owner about the others"


def test_the_history_step_reads_only_sessions_from_before_lae_joined(tmp_path, monkeypatch, capsys):
    """`lae session list` lists every transcript of the project, the running setup conversation first, and the history
    step said only "Sessions, newest first": the agent read its own conversation as a past session to adopt. The step
    now says to skip what `lae coverage` lists, which is exactly what the survey didn't count as past."""
    import json
    import time
    from importlib import resources
    from lae.adopt import STEP_HELP
    from lae.sessions import encode
    r = fresh_repo(tmp_path, monkeypatch, capsys)
    r.write("app.py", "print('hi')\n")
    commit_all(r, "start")
    folder = tmp_path / "home" / ".claude" / "projects" / encode(r.root.resolve())
    folder.mkdir(parents=True)
    old = folder / "old-work.jsonl"
    old.write_text('{"type": "user"}\n', encoding="utf-8")
    yesterday = time.time() - 86400
    os.utime(old, (yesterday, yesterday))
    setup = folder / "setup-now.jsonl"
    setup.write_text('{"type": "user"}\n', encoding="utf-8")
    lae_init(r)
    with setup.open("a", encoding="utf-8") as f:  # the conversation doing the adoption goes on after `lae init`
        f.write('{"type": "assistant"}\n')
    assert "Past agent sessions for this project: 1\n" in r.lae("survey")
    listed = [line.split()[0].split(":", 1)[1] for line in r.lae("session", "list").splitlines()]
    since_lae = {s["session_id"] for group in json.loads(r.lae("coverage", "--json"))["conversations"].values() for s in group}
    assert listed == ["setup-now", "old-work"] and [s for s in listed if s not in since_lae] == ["old-work"]
    skill = Path(str(resources.files("lae") / "skills" / "lae-init" / "references" / "adopt.md")).read_text(encoding="utf-8")
    history = skill.split("3. **History.**", 1)[1].split("\n4. ", 1)[0]
    for step in (history, STEP_HELP["history"]):
        assert "lae coverage" in step, step


def test_the_adoption_plans_map_step_gives_the_skills_shape(repo):
    """`lae adopt plan` told the agent to write "4–12 parts in total", against the skill's shape: layers at the top
    from the code's entry points and imports, 2–8 parts inside each, at most 3 levels."""
    from importlib import resources
    repo.lae("survey")
    out = repo.lae("adopt", "plan", "quick")
    skill = Path(str(resources.files("lae") / "skills" / "lae-init" / "references" / "adopt.md")).read_text(encoding="utf-8")
    shape = skill.split("2. **Map.**", 1)[1].split("\n3. ", 1)[0]
    for step in (shape, out):
        assert "--layer" in step and "lae map imports" in step and "2–8 parts inside each" in step \
            and "at most 3 levels" in step, step
    assert "4–12" not in out


def test_every_command_the_adoption_steps_suggest_is_one_the_cli_accepts(capsys):
    """`lae adopt next` suggested `lae history git --episodes`, which the CLI refuses ("expected one argument")."""
    import shlex
    from lae.adopt import STEP_HELP
    from lae.cli import build_parser
    parser = build_parser()
    for step, text in STEP_HELP.items():
        for cmd in re.findall(r"`lae ([^`]+)`", text):
            # A placeholder stands for a value; of alternatives (`right|corrected`) the first is tried.
            args = [re.sub(r"<[^>]+>", "X", word.split("|")[0]) for word in shlex.split(cmd)]
            try:
                parser.parse_args(args)
            except SystemExit:
                pytest.fail(f"the {step} step suggests `lae {cmd}`: {capsys.readouterr().err.strip()}")


def test_an_adoption_step_is_not_done_while_its_own_records_have_errors(repo):
    """`lae adopt done decisions` accepted the step while `lae check` reported errors in the decisions it wrote. An error
    in another step's records doesn't hold it back."""
    repo.lae("survey")
    repo.lae("adopt", "plan", "quick")
    repo.lae("new", "decision", "Orders are kept in one file", "--found", "--reason", "unknown")
    decision = next((repo.root / ".lae/decisions").glob("DEC-*.md"))
    text = decision.read_text(encoding="utf-8")
    decision.write_text(text.replace("decided_by: found", "decided_by: the-old-team"), encoding="utf-8")
    out = repo.lae("adopt", "done", "decisions", ok=False)
    assert decision.name in out and "the-old-team" in out
    assert "decisions" not in repo.lae("adopt", "status").split("Done:", 1)[1].split("\n", 1)[0]
    decision.write_text(text, encoding="utf-8")
    repo.write(".lae/map/parts/kitchen.md", "---\nkind: part\nid: kitchen\ntitle: Kitchen\nparent: nowhere\n---\n")
    assert "Next: map" in repo.lae("adopt", "done", "decisions")


def test_the_spec_says_what_happens_to_the_hook_errors_log(repo):
    """model.md said hook-errors.log is "rotated", but nothing rotates it: hooks only add to it, and `lae doctor`
    warns while it holds errors and says how to clear it."""
    local = repo.root / ".git" / "lae"
    (local / "hook-errors.log").write_text("2026-11-30T09:00:00+01:00 session-start claude-code\nTraceback\n", encoding="utf-8")
    assert "delete that file to clear this warning" in repo.lae("doctor")
    model = (Path(__file__).parents[1] / "docs" / "model.md").read_text(encoding="utf-8")
    row = next(line for line in model.splitlines() if line.startswith("| `hook-errors.log`"))
    assert "rotated" not in row and "lae doctor" in row and "delet" in row


def test_committing_lae_s_own_change_leaves_unsaved_and_staged_edits_alone(repo):
    """Approving a workflow named a dirty AGENTS.md: committing the working-tree file would have published the owner's
    unfinished edits. LAE's change is applied to HEAD's version for the commit, and nothing else is staged."""
    from lae import gitops
    repo.write("notes.md", "line one\n")
    commit_all(repo, "notes")
    repo.write("notes.md", "line one\nmy unsaved line\n")
    repo.write("staged.md", "staged by the agent\n")
    repo.git("add", "staged.md")

    def add_footer(old):
        return (old or "") + "LAE footer\n"
    sha = gitops.commit_files(repo.root, {"notes.md": add_footer, "new/SKILL.md": lambda _old: "copy\n"}, "LAE change")
    assert repo.git("show", f"{sha}:notes.md") == "line one\nLAE footer\n"
    assert repo.git("show", f"{sha}:new/SKILL.md") == "copy\n"
    assert set(repo.git("show", "--name-only", "--format=", sha).split()) == {"notes.md", "new/SKILL.md"}
    assert (repo.root / "notes.md").read_text(encoding="utf-8") == "line one\nmy unsaved line\n", "the working tree is the caller's"
    assert repo.git("diff", "--cached", "--name-only").split() == ["staged.md"], "the agent's staging is untouched"


def test_a_staged_version_of_the_same_file_gets_lae_s_change_too(repo):
    """Without this, the staged edit's next commit would quietly remove LAE's line again."""
    from lae import gitops
    repo.write("notes.md", "one\n")
    commit_all(repo, "notes")
    repo.write("notes.md", "one\nstaged two\n")
    repo.git("add", "notes.md")
    sha = gitops.commit_files(repo.root, {"notes.md": lambda old: (old or "") + "LAE\n"}, "LAE change")
    assert repo.git("show", f"{sha}:notes.md") == "one\nLAE\n"
    assert repo.git("show", ":notes.md") == "one\nstaged two\nLAE\n"


def test_lae_s_change_that_changes_nothing_makes_no_commit(repo):
    from lae import gitops
    before = repo.git("rev-parse", "HEAD").strip()
    assert gitops.commit_files(repo.root, {"README.md": lambda old: old}, "nothing") == before


def test_lae_s_commit_keeps_each_file_s_mode_and_never_rewrites_a_link(repo):
    """Approving a workflow turned a CLAUDE.md that links to AGENTS.md into a 9-byte file reading "AGENTS.md": LAE's
    commit stored every path as a plain file. An executable script it changes must stay executable too."""
    from lae import gitops
    from lae.paths import LaeError
    try:
        os.symlink("README.md", repo.root / "LINK.md")
    except OSError:
        pytest.skip("this computer can't make symbolic links")
    repo.write("run.sh", "echo hi\n")
    repo.git("add", "LINK.md", "run.sh")
    repo.git("update-index", "--chmod=+x", "run.sh")
    repo.git("commit", "-qm", "a link and a script")
    sha = gitops.commit_files(repo.root, {"LINK.md": lambda old: old, "run.sh": lambda old: old + "echo bye\n"}, "LAE")
    assert repo.git("ls-tree", sha, "LINK.md").split()[0] == "120000"
    assert repo.git("ls-tree", sha, "run.sh").split()[0] == "100755"
    assert repo.git("ls-files", "-s", "run.sh").split()[0] == "100755", "the index keeps the mode too"
    with pytest.raises(LaeError, match="link"):
        gitops.commit_files(repo.root, {"LINK.md": lambda old: old + "more\n"}, "LAE")
    assert head(repo) == sha


def test_lae_s_commit_never_moves_head_when_a_later_step_fails(repo):
    """With git's index locked (an editor's background `git status`), the commit moved HEAD, then failed to update the
    index: the install was reported as failed and its files rolled back, while HEAD kept it."""
    from lae import gitops
    from lae.paths import LaeError
    before = head(repo)
    lock = repo.root / ".git" / "index.lock"
    lock.write_text("", encoding="utf-8")
    with pytest.raises(LaeError):
        gitops.commit_files(repo.root, {"new.md": lambda _old: "x\n"}, "LAE")
    lock.unlink()
    assert head(repo) == before and repo.git("ls-files", "--", "new.md").strip() == ""

    seen = []

    def refuse(sha: str) -> None:
        seen.append(repo.git("show", f"{sha}:new.md"))
        raise LaeError("the files changed meanwhile")
    with pytest.raises(LaeError, match="changed meanwhile"):
        gitops.commit_files(repo.root, {"new.md": lambda _old: "x\n"}, "LAE", check=refuse)
    assert seen == ["x\n"], "the caller's last check sees the new commit"
    assert head(repo) == before and repo.git("ls-files", "--", "new.md").strip() == ""


def test_checkpoint_says_when_the_same_job_was_done_before(repo):
    """Trial S19: the owner asked for "add a cake to the menu" in two sessions; the second session's agent couldn't
    see the first and never offered a workflow. The checkpoint can: it compares the files the work changed."""
    from conftest import deliver, new_log, set_log
    deliver(repo, title="Add the lemon tart")
    # The same job again: the same files change (a menu entry and its test, say).
    repo.write("shop/orders.py", "def summary(cake):\n    return f'{cake} ordered!'\n")
    repo.write("tests_shop/test_orders.py", "from shop.orders import summary\n\n\ndef test_summary():\n    assert summary('Tart').endswith('!')\n")
    second = new_log(repo, "Add the carrot cake")
    set_log(repo, second, outcome="done", delivers=["ORD-1"])
    repo.git("add", "shop", "tests_shop")
    out = repo.lae("checkpoint", second)
    assert "looks like a job done before: “Add the lemon tart”" in out and "lae-workflows" in out
    repo.write("docs/opening-hours.md", "Tuesday to Saturday\n")
    other = new_log(repo, "Write down the opening hours")
    set_log(repo, other, outcome="done", type=["docs-and-tests"])
    repo.git("add", "docs/opening-hours.md")
    assert "job done before" not in repo.lae("checkpoint", other), "different files: a different job"
    # Gate B m14: the same files changed for a different kind of work (a bug fix after a feature) is not the job again.
    repo.write("shop/orders.py", "def summary(cake):\n    return f'{cake} ordered.'\n")
    repo.write("tests_shop/test_orders.py", "from shop.orders import summary\n\n\ndef test_summary():\n    assert summary('Tart').endswith('.')\n")
    fix = new_log(repo, "Fix the summary's full stop")
    set_log(repo, fix, outcome="done", type=["bug-fix"], delivers=["ORD-1"])
    repo.git("add", "shop", "tests_shop")
    assert "job done before" not in repo.lae("checkpoint", fix), "a bug fix to the same files is a different job"
    covered = repo.root / ".lae" / "workflows" / "add-a-cake" / "workflow.md"
    covered.parent.mkdir(parents=True)
    covered.write_text(f"---\nkind: workflow\nid: add-a-cake\ntitle: Add a cake\nstatus: in-use\nevidence: [{second}]\n"
                       "installed:\n  version: 1\n---\n## Steps\n", encoding="utf-8")
    repo.write("shop/orders.py", "def summary(cake):\n    return f'{cake} ordered, thanks!'\n")
    repo.write("tests_shop/test_orders.py", "from shop.orders import summary\n\n\ndef test_summary():\n    assert 'thanks' in summary('Tart')\n")
    third = new_log(repo, "Add the plum cake")
    set_log(repo, third, outcome="done", delivers=["ORD-1"])
    repo.git("add", "shop", "tests_shop", ".lae/workflows")
    out = repo.lae("checkpoint", third)
    assert "job done before" not in out, "a workflow already covers this job"
    assert f"lae log set {third} --workflow add-a-cake@v1" in out, "…so the work should cite it (trial S19: it didn't)"


def test_answers_kept_between_page_loads_follow_every_change_to_the_repository(repo):
    """The web app keeps git's answers between page loads so a save feels instant. A commit, another branch, a new
    remote, something staged, or a rewritten commit must each show at once, never the answer from before."""
    from lae import gitops
    from lae.paths import git
    root = repo.root
    assert gitops.head_commit(root) == head(repo)
    before = [c.sha for c in gitops.history(root)]
    repo.write("shop/menu.py", "MENU = []\n")
    repo.git("add", "-A")
    repo.git("commit", "-qm", "menu")
    assert gitops.head_commit(root) == head(repo)
    assert [c.sha for c in gitops.history(root)] == [head(repo)] + before
    assert gitops.history(root)[0].files == ["shop/menu.py"]
    repo.git("commit", "-q", "--amend", "-m", "the menu")  # a commit replaced, not added to
    assert [c.sha for c in gitops.history(root)] == [head(repo)] + before
    repo.git("checkout", "-qb", "tarts")
    assert git(root, "branch", "--show-current", steady="head").strip() == "tarts"
    assert git(root, "remote", check=False, steady="config").strip() == ""
    repo.git("remote", "add", "origin", "https://example.com/shop.git")
    assert git(root, "remote", check=False, steady="config").strip() == "origin"
    staged = lambda: git(root, "ls-files", "-s", "-z", steady="index")  # noqa: E731
    was = staged()
    repo.write("shop/menu.py", "MENU = ['tart']\n")
    repo.git("add", "-A")
    assert staged() != was and gitops.blobs(root, ["shop/menu.py"])["shop/menu.py"] in staged()


def test_history_reads_when_the_work_was_written_and_leaves_laes_own_commits_out(repo):
    """Gate B: on an adopted project whose history had been rebased, every episode read 2024-2025 for work done in
    2017 and 2023, and the last episode took in LAE's own setup commit, ending "today"."""
    import json, os
    from lae import gitops
    for i, (written, moved) in enumerate([("2017-03-01T10:00:00", "2024-05-01T10:00:00"),
                                          ("2017-03-02T10:00:00", "2024-05-01T10:00:01")]):
        repo.write(f"old{i}.txt", "x\n")
        repo.git("add", f"old{i}.txt")
        env = {**os.environ, "GIT_AUTHOR_DATE": written, "GIT_COMMITTER_DATE": moved}
        import subprocess
        subprocess.run(["git", "commit", "-qm", f"Old work {i}"], cwd=repo.root, env=env, check=True)
    gitops._KNOWN.clear()
    eps = json.loads(repo.lae("history", "git", "--json"))
    eps = eps.get("episodes", eps) if isinstance(eps, dict) else eps
    assert all(not e["to"].startswith("2024") for e in eps), eps
    assert any(e["from"] == "2017-03-01" for e in eps), eps
    assert not any("LAE" in s for e in eps for s in e["subjects"]), eps


def test_a_receipt_deleted_by_hand_is_caught(repo):
    """S14: the agent deleted the receipt of a live check it didn't like; receipts are evidence, a failed run too."""
    write_code(repo)
    ev = repo.lae("verify", "--covers", "ORD-1", *check_cmd()).split(":")[0]
    next((repo.root / ".lae/evidence").rglob(f"{ev}.json")).unlink()  # never committed: nothing else would know
    assert f"lost its receipt ({ev})" in repo.lae("check", ok=False)


def test_saving_an_incident_says_what_it_still_needs(repo):
    """S14: each graded run dropped a different incident step (no release recorded, the outside change not written
    up, no prevention). The checkpoint of an incident's entry now lists what's still open."""
    from lae.cli import incident_open_items
    from lae.web.actions import run
    log_id = run(repo.store(), {"action": "incident", "text": "The order page is blank", "on": "live"})["record"]
    items = " ".join(incident_open_items(repo.store(), log_id))
    assert "lae release" in items and "How we'll stop it happening again" in items
    path = repo.store().find_doc(log_id).path
    path.write_text(path.read_text(encoding="utf-8").replace("## How we'll stop it happening again\n",
                    "## How we'll stop it happening again\nA test now checks the page.\n"), encoding="utf-8")
    repo.lae("release", "1.0.1", "--place", "live", "--log", log_id)
    assert incident_open_items(repo.store(), log_id) == []


def test_incident_is_visible_without_taking_over_the_response(repo):
    from lae.web.actions import run

    repo.lae("release", "1.0.1", "--place", "live")
    run(repo.store(), {"action": "incident", "text": "The order page is blank", "on": "live"})
    for out in (repo.lae("digest"), repo.lae("inbox", "list")):
        assert "The order page is blank" in out and "1.0.1" in out
        assert "offer to put" not in out

    # An existing working agreement still offers the recovery procedure it advertised.
    store = repo.store()
    settings = store.settings
    settings.pop("workspace_mode")
    store.save_settings(settings)
    for out in (repo.lae("digest"), repo.lae("inbox", "list")):
        assert "offer to put the last good version back live (the last release, version 1.0.1" in out
        assert "Change nothing live until they say yes" in out

def test_a_receipt_gone_for_good_can_be_recorded_as_lost_with_what_happened(repo):
    """S10 and S14: a receipt removed outside the agent's work stayed an error nothing could clear; running the check
    again made new evidence but not the error go away."""
    write_code(repo)
    ev = repo.lae("verify", "--covers", "ORD-1", *check_cmd()).split(":")[0]
    receipt = next((repo.root / ".lae" / "evidence").rglob(f"{ev}.json"))
    receipt.unlink()  # never committed, so git can't bring it back
    assert "lost its receipt" in repo.lae("check", ok=False)
    out = repo.lae("receipt", "lost", receipt.stem, "--why", "the trial harness reset the project")
    check = repo.lae("check")
    assert "lost its receipt" not in check and "recorded as lost (the trial harness reset the project)" in check, (out, check)


def test_a_receipt_on_another_branch_is_not_lost(repo):
    """S14's fourth run: after the history was rewound, `lae check` called receipts on the old line of work lost."""
    deliver(repo)
    repo.git("branch", "-q", "elsewhere")
    repo.git("reset", "-q", "--hard", repo.git("rev-parse", "HEAD~1").strip())
    assert "lost" not in repo.lae("check")


def test_a_history_kept_between_runs_is_read_again_once_it_was_rewritten(repo):
    """LAE keeps the history it read in the local folder (two years in, asking git took a third of the session-start
    digest). A rewritten commit, the same files under a new message, must still be seen in the next run."""
    from lae import gitops

    def new_run():
        gitops._LATEST.clear(), gitops._SAVED.clear(), gitops._full_history.cache_clear()
        return gitops.history(repo.root)
    repo.write("notes.txt", "one\n")
    repo.git("add", "notes.txt")
    repo.git("commit", "-qm", "First note")
    assert new_run()[0].subject == "First note"
    assert (repo.root / ".git" / "lae" / "history.json").is_file()
    repo.git("commit", "-q", "--amend", "-m", "The note, renamed")
    assert new_run()[0].subject == "The note, renamed"
    repo.write("more.txt", "two\n")
    repo.git("add", "more.txt")
    repo.git("commit", "-qm", "Second note")
    assert [c.subject for c in new_run()[:2]] == ["Second note", "The note, renamed"]


def test_a_release_entry_says_what_went_live(repo):
    """S14's fifth run: the release's own entry had every section empty, so on its own it said nothing."""
    deliver(repo, title="Order page")
    out = repo.lae("release", "1.0.0", "--place", "live")
    entry = next(d for d in repo.store().log if (d.meta.get("release") or {}).get("tag") == "v1.0.0")
    assert "- Order page" in entry.section("What changed") and "Not checked on live yet" in entry.section("How it was checked"), out
    deliver(repo, rid="ORD-2", title="Order email")
    repo.lae("release", "1.0.1", "--place", "live")
    second = next(d for d in repo.store().log if (d.meta.get("release") or {}).get("tag") == "v1.0.1")
    assert "- Order email" in second.section("What changed") and "Order page" not in second.section("What changed")


def test_saving_work_on_requirements_nobody_agreed_says_who_should(repo):
    """On the research codebase the supervisor's wish was built straight away; its requirements stayed drafts the
    supervisor approves, and nothing at the save said so."""
    repo.lae("new", "feature", "Pickup slots", "--key", "PCK")
    feature = repo.root / ".lae" / "features" / "pickup-slots" / "feature.md"
    feature.write_text(feature.read_text(encoding="utf-8").replace("## What it should do\n", "## What it should do\n"
                       "### PCK-1 · Customers pick a pickup slot\n- agreement: draft\n- priority: must\n- source: agent\n- check:\n    1. Pick a slot.\n"), encoding="utf-8")
    write_code(repo)
    log = new_log(repo, "Pickup slots")
    set_log(repo, log, outcome="done", delivers=["PCK-1"])
    repo.git("add", "shop", "tests_shop")
    out = repo.lae("checkpoint", log)
    assert "Built but not agreed yet: PCK-1" in out
