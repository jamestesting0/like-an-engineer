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


@pytest.mark.parametrize("lines, edited", [
    # Claude Code lists its tools, Edit included, in every session: that alone is not an edit.
    ([{"tools": [{"name": "Edit", "description": "Performs exact string replacement"}]},
      {"message": {"content": [{"type": "tool_use", "name": "Read", "input": {"file_path": "a.py"}}]}}], False),
    ([{"message": {"content": [{"type": "tool_use", "name": "Edit", "input": {"file_path": "a.py"}}]}}], True),
    ([{"message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "sed -i 's/a/b/' a.py"}}]}}], True),
    ([{"message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "cat a.py | head -5; lae status"}}]}}], False),
    ([{"message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "echo hi > notes.txt"}}]}}], True),
    # Codex edits through apply_patch inside its exec tool.
    ([{"type": "response_item", "payload": {"type": "custom_tool_call", "name": "exec",
       "input": "text(await tools.apply_patch(`*** Begin Patch\n*** Update File: a.py`))"}}], True),
    ([{"type": "response_item", "payload": {"type": "custom_tool_call", "name": "exec",
       "input": "text(await tools.exec_command({cmd: 'git log --oneline -3'}))"}}], False),
])
def test_a_session_counts_as_changing_files_only_when_a_tool_call_did(tmp_path, lines, edited):
    """Matching "Edit" anywhere in the transcript made every Claude Code session look like it changed files, so
    conversations that only talked were reported as not written up."""
    from lae.sessions import edited_files
    path = tmp_path / "s.jsonl"
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    assert edited_files("codex" if "payload" in json.dumps(lines) else "claude-code", path) is edited


def test_the_guide_shows_what_this_branch_has_that_main_does_not(repo):
    """Trial 2: from the web app alone the owner couldn't say what changed on their branch compared with main."""
    from lae.web.state import build
    assert build(repo.store())["guide"]["branch"] is None  # on main: nothing to compare
    repo.git("switch", "-q", "-c", "experiments")
    repo.write("notes.txt", "x\n")
    repo.git("add", "notes.txt")
    repo.git("commit", "-qm", "Add the variant comparison notes")
    repo.lae("pref", "add", "Keep notes short", "--by", "owner", "--via", "chat", "--session", "claude-code:t", "--quote", "short")
    branch = build(repo.store())["guide"]["branch"]
    assert branch["name"] == "experiments" and branch["base"] == "main"
    assert branch["here"] == ["Add the variant comparison notes"] and branch["thereN"] == 0


def test_a_finished_adoption_reads_as_finished_on_a_second_computer(repo, tmp_path):
    """Gate B: in a fresh clone, `lae adopt status` said to run the survey, because progress lived only in local state."""
    from conftest import new_log, set_log
    import shutil
    repo.lae("adopt", "plan", "standard")
    log = new_log(repo, "LAE learned this project")
    set_log(repo, log, outcome="no-code-change", type=["research"])
    repo.lae("checkpoint", log, "--adopt")
    shutil.rmtree(repo.store().p.local / ".." / "lae", ignore_errors=True)  # a new computer has no local state
    from lae.paths import local_dir
    local_dir.cache_clear()
    out = repo.lae("adopt", "status")
    assert "10 of 10 steps done" in out and "Adoption is finished" in out


def test_after_the_app_deletes_a_transcript_lae_judges_the_session_by_the_copy_it_kept(repo, report):
    """S16, six weeks away: once the transcripts were gone, a Codex session that only answered a question was listed
    as having changed files, and both sessions as from an "unknown host", though LAE had kept a condensed copy of
    each and the session log names its host."""
    from lae import coverage
    local = repo.store().p.local
    (local / "sessions").mkdir(parents=True, exist_ok=True)
    (local / "sessions" / "talked.txt").write_text("USER: Is it done yet?\nAGENT: Not yet.\n  [tool exec_command] git status\n", encoding="utf-8")
    (local / "sessions" / "edited.txt").write_text("USER: Change the button.\n  [tool Edit] {\"file_path\": \"a.html\"}\n", encoding="utf-8")
    events = [{"event": e, "session_id": sid, "host": "codex", "time": "2026-10-26T10:00:00+01:00",
               "transcript_path": f"/gone/{sid}.jsonl"} for sid in ("talked", "edited", "lost") for e in ("started", "ended")]
    (local / "sessions.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
    conv = coverage.conversations(repo.store(), 0)
    assert [s["session_id"] for s in conv["talk"]] == ["talked"]
    assert sorted(s["session_id"] for s in conv["open"]) == ["edited", "lost"]
    text = repo.lae("coverage")
    assert "codex:edited changed files" in text and "unknown host" not in text
    assert "codex:lost isn't linked to a write-up, and the coding app has deleted it with no copy kept" in text


def test_bytecode_and_caches_are_neither_unsaved_work_nor_unmapped(repo):
    """Gate B m8: a new Python project with no .gitignore lines for Python called __pycache__ "unsaved work" and
    printed "Code -4 of 3 files belong to a part of the map"."""
    from lae import coverage
    repo.write("shop/__pycache__/orders.cpython-312.pyc", "x")
    repo.write(".pytest_cache/v/cache/lastfailed", "{}")
    (repo.root / ".gitignore").write_text("", encoding="utf-8")
    r = coverage.report(repo.store())
    assert not any("__pycache__" in f or ".pytest_cache" in f for f in r["unsaved"] + r["unmapped"]), r
    assert "Code           -" not in coverage.text(r)

