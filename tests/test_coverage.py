"""`lae coverage`: everything that happened since LAE joined is either accounted for or listed, counted from git and
the hosts' own session files rather than from what an agent wrote down (harness.md §8)."""

import json
import os
from pathlib import Path

import pytest


def transcript(repo, session_id: str, edits: bool) -> Path:
    from lae.sessions import encode
    folder = Path(os.environ["LAE_HOME"]) / ".claude" / "projects" / encode(repo.root)
    folder.mkdir(parents=True, exist_ok=True)
    lines = [{"cwd": str(repo.root), "message": {"role": "user", "content": "Please change the order page."}}]
    if edits:
        lines.append({"message": {"role": "assistant", "content": [{"type": "tool_use", "name": "Edit", "input": {}}]}})
    path = folder / f"{session_id}.jsonl"
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    return path


@pytest.fixture
def report(repo, monkeypatch):
    from lae import coverage
    monkeypatch.setattr(coverage, "RUNNING_S", 0)  # the test's transcripts were all just written
    return lambda: coverage.report(repo.store())


def test_a_session_no_hook_saw_is_still_found_and_listed_until_written_up(repo, report):
    """A host without LAE's hooks (Codex in the trial) left a session nobody accounted for; it must not be invisible."""
    transcript(repo, "s-edit", edits=True)
    transcript(repo, "s-talk", edits=False)
    conv = report()["conversations"]
    assert [s["session_id"] for s in conv["open"]] == ["s-edit"]
    assert [s["session_id"] for s in conv["talk"]] == ["s-talk"]
    from conftest import new_log
    log = new_log(repo, "Order page tweaks")
    repo.lae("session", "mark", "s-edit", "recorded", "--records", log)
    assert not report()["conversations"]["open"]


def test_a_change_made_outside_lae_clears_once_a_log_entry_names_it(repo, report):
    """Written-up outside changes used to stay "not written up" forever, because nothing checked the write-ups."""
    repo.write("notes.txt", "by hand\n")
    repo.git("add", "notes.txt")
    repo.git("commit", "-qm", "Changed by hand")
    sha = repo.git("rev-parse", "--short", "HEAD").strip()
    assert [c.subject for c in report()["commits"]["not_written_up"]] == ["Changed by hand"]
    assert "made outside LAE" in repo.lae("digest")
    from conftest import new_log, set_log
    log = new_log(repo, "Notes changed by hand", origin="history")
    set_log(repo, log, outcome="done")
    entry = next((repo.root / ".lae/log").rglob(f"{log}*.md"))
    entry.write_text(entry.read_text(encoding="utf-8").replace("## Technical details", f"## Technical details\nCommit {sha}."), encoding="utf-8")
    r = report()
    assert not r["commits"]["not_written_up"] and len(r["commits"]["written_up"]) == 1
    assert "made outside LAE" not in repo.lae("digest")


def test_unsaved_files_unmapped_files_and_work_without_requirements_are_listed(repo, report):
    from conftest import new_log, set_log, write_code
    repo.lae("new", "part", "Order pages")
    write_code(repo)
    assert "shop/orders.py" in report()["unsaved"]
    log = new_log(repo, "Tidy the order code")
    set_log(repo, log, outcome="done", type=["refactor"])
    repo.git("add", "shop", "tests_shop")
    repo.lae("checkpoint", log)
    r = report()
    assert not r["unsaved"] and [w["id"] for w in r["no_requirement"]] == [log]
    assert "shop/orders.py" in r["unmapped"] and "README.md" not in r["unmapped"]
    assert repo.lae("coverage", "--strict", ok=False).count("To account for") == 1


def test_a_fully_accounted_project_says_so(repo, report):
    out = repo.lae("coverage")
    assert "Nothing is unaccounted for." in out and "0 not written up" in out


def test_a_session_without_hooks_is_named_by_its_write_up(repo, report):
    """Codex ran without LAE's hooks, so its log entry named no session and coverage couldn't link the two."""
    transcript(repo, "codex-like", edits=True)
    from conftest import new_log
    log = new_log(repo, "Launcher guard")
    entry = next((repo.root / ".lae/log").rglob(f"{log}*.md"))
    assert "claude-code:codex-like" in entry.read_text(encoding="utf-8")
    assert not report()["conversations"]["open"]
