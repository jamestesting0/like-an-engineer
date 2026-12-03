"""A `lae` command that records something commits the records it wrote, and nothing else (harness.md §4)."""

from __future__ import annotations

import json

import pytest

from conftest import SESSION
from test_studies import SLUG, ready_study
from test_workflows import WF, new_workflow

UNRELATED = ".lae/studies/should-the-shop-open-on-sundays/study.md"


def proposed_workflow(repo) -> list[str]:
    new_workflow(repo, "--asked")
    repo.lae("workflows", "propose", WF)
    return []


def proposed_decision(repo) -> list[str]:
    dec = json.loads(repo.lae("new", "decision", "Keep orders in one file", "--status", "proposed", "--why", "It is small",
                              "--json"))["id"]
    repo.git("add", ".lae")
    repo.git("commit", "-qm", "the proposed decision")
    return [dec]


def study_ready(repo) -> list[str]:
    ready_study(repo)
    return []


@pytest.mark.parametrize("setup, command", [
    (proposed_workflow, ["workflows", "decline", WF, "--by", "owner", *SESSION]),
    (proposed_workflow, ["workflows", "not-now", WF]),
    (study_ready, ["study", "adopt", SLUG, "--by", "owner", *SESSION]),
    (study_ready, ["study", "set-aside", SLUG, "--why", "Not now", "--by", "owner", *SESSION]),
    (proposed_decision, ["decision", "accept", "{0}", "--by", "owner", *SESSION]),
    (lambda repo: [], ["confirm", "ORD-1", "problem", "The button is hidden", "--by", "owner", "--on", "local", *SESSION]),
], ids=["workflow decline", "workflow not-now", "study adopt", "study set-aside", "decision accept", "confirm"])
def test_a_command_commits_only_the_records_it_wrote(repo, setup, command):
    """Every command committed the whole `.lae` folder, so someone's unsaved sentence in another study, and a line
    they had staged in the brief, went into the command's commit. They stay as they were, outside it."""
    names = setup(repo)
    repo.lae("new", "study", "Should the shop open on Sundays?", "--size", "light")
    repo.git("add", ".lae")
    repo.git("commit", "-qm", "an unrelated study")
    other = repo.root / UNRELATED
    other.write_text(other.read_text(encoding="utf-8") + "\nAn unsaved sentence.\n", encoding="utf-8")
    brief = repo.root / ".lae/project.md"
    brief.write_text(brief.read_text(encoding="utf-8") + "\nA staged line.\n", encoding="utf-8")
    repo.git("add", ".lae/project.md")
    before = repo.git("rev-parse", "HEAD").strip()

    repo.lae(*[part.format(*names) for part in command])

    committed = repo.git("diff", "--name-only", before, "HEAD").split()
    assert committed and UNRELATED not in committed and ".lae/project.md" not in committed, committed
    assert repo.git("diff", "--name-only").split() == [UNRELATED]
    assert repo.git("diff", "--cached", "--name-only").split() == [".lae/project.md"]
    assert "An unsaved sentence." in other.read_text(encoding="utf-8")


def test_log_set_says_what_it_set(repo):
    """`lae log set … --parts … --summary …` answered with the entry's outcome only, so the agent couldn't tell
    whether the parts and summary had been taken."""
    log = json.loads(repo.lae("new", "log", "Order page", "--json"))["id"]
    out = repo.lae("log", "set", log, "--parts", "order-page, order-server", "--summary", "Customers can order.")
    assert "parts order-page, order-server" in out and "summary “Customers can order.”" in out
    assert "outcome" not in out, "only what this call set"


def test_new_log_says_when_it_couldnt_tell_which_session_this_is(repo):
    """log.md said `lae new log` records the session by itself, but without hooks or a session file of this project
    being written it records none, silently."""
    out = repo.lae("new", "log", "Order page")
    assert "--session" in out
    out = repo.lae("new", "log", "Order form", "--session", "claude-code:abc", "--json")
    assert repo.store().find_doc(json.loads(out)["id"]).meta["sessions"] == ["claude-code:abc"]
