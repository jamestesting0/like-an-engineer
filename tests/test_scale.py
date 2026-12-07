"""LAE two years into a project (tests/two_year.py: 450 requirements, 2,000 pieces of work, 50 releases, 300
decisions): the session-start digest and the web app's state stay within their budgets (`engineering.md`).

Times are asserted at three times the budget, because CI's machines are slower and busier than a developer's; what
these catch is work that grows with the project's size, which costs seconds here (the digest once took 4 s: each
requirement scanned every piece of work, and each release asked git for its tag). The git runs are counted exactly
enough to catch a lookup per record."""

from __future__ import annotations

import subprocess
import sys
import time

import pytest

import two_year


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    return two_year.build(tmp_path_factory.mktemp("two-years") / "project")


@pytest.fixture
def at_project(project, tmp_path, monkeypatch):
    monkeypatch.setenv("LAE_HOME", str(tmp_path / "home"))
    monkeypatch.chdir(project)
    from lae.paths import Project
    from lae.store import Store
    return lambda: Store(Project(project))


def timed(fn, monkeypatch):
    """fn's result, how long it took, and how many times it ran git."""
    runs = []
    real = subprocess.run

    def counting(cmd, *args, **kwargs):
        if cmd and cmd[0] == "git":
            runs.append(cmd)
        return real(cmd, *args, **kwargs)
    monkeypatch.setattr(subprocess, "run", counting)
    start = time.perf_counter()
    out = fn()
    elapsed = time.perf_counter() - start
    monkeypatch.setattr(subprocess, "run", real)
    return out, elapsed, len(runs)


def test_two_years_in_the_session_start_digest_stays_short_and_quick(at_project, monkeypatch):
    from lae.views import digest
    digest(at_project(), "claude-code", "")  # the first run after a change parses the records and keeps them
    text, elapsed, git_runs = timed(lambda: digest(at_project(), "claude-code", ""), monkeypatch)
    assert len(text) <= at_project().settings["recording"]["digest_max_chars"]
    assert "Live: version 50.0.0" in text  # the newest of fifty releases, found by its tag
    assert git_runs <= 15, git_runs
    # Windows starts git and opens files several times slower (CI: 1.56 s where a Mac takes 0.29 s); the old
    # per-requirement scan took 1.85 s on that Mac, so either limit still catches it.
    limit = 2.7 if sys.platform == "win32" else 0.9
    assert elapsed < limit, f"session start took {elapsed:.2f} s (budget 0.3 s)"


def test_two_years_in_the_web_app_state_builds_within_its_budget(at_project, monkeypatch):
    from lae.web.state import safe_build
    safe_build(at_project())  # the server builds once when it starts
    state, elapsed, git_runs = timed(lambda: safe_build(at_project()), monkeypatch)
    assert len(state["log"]) == 2000 and sum(len(f["reqs"]) for f in state["features"]) == 450
    assert git_runs <= 10, git_runs
    assert elapsed < 3.0, f"the state took {elapsed:.2f} s to build (first view budget 1 s)"
