"""What a fresh agent adopting a real project ran into with LAE itself (adoption.md, playbook.md): history entries
dated today, steps marked done before the owner answered, a playbook draft listing every file and repeating the
project's own instructions, one commit per proposed rule, and rules the agent only met after writing the pages."""

from __future__ import annotations

import json

import yaml

from conftest import new_log, set_log, write_code


def commit(repo, message: str, when: str | None = None) -> str:
    repo.git("add", "-A")
    env_args = ["-c", "user.name=Test Owner"]
    if when:
        import os
        os.environ["GIT_AUTHOR_DATE"] = os.environ["GIT_COMMITTER_DATE"] = when
    try:
        repo.git(*env_args, "commit", "-qm", message)
    finally:
        import os
        os.environ.pop("GIT_AUTHOR_DATE", None)
        os.environ.pop("GIT_COMMITTER_DATE", None)
    return repo.git("rev-parse", "--short", "HEAD").strip()


def test_history_entries_carry_the_date_of_the_work(repo):
    """Every history entry showed the day adoption ran: a commit list ("a1b2c3d, e4f5a6b") gave no date, and there
    was no way to say one. An entry takes the newest listed commit's date, or `--date`."""
    from lae.web.state import build
    repo.write("shop/menu.py", "MENU = []\n")
    first = commit(repo, "menu", "2024-03-01T10:00:00+01:00")
    repo.write("shop/menu.py", "MENU = ['tart']\n")
    second = commit(repo, "tart", "2024-03-05T10:00:00+01:00")
    listed = new_log(repo, "The menu was added", origin="history", outcome="done", type=["feature"])
    path = next((repo.root / ".lae/log").rglob(f"{listed}*.md"))
    path.write_text(path.read_text(encoding="utf-8").replace(
        "## Technical details\n", f"## Technical details\n- Commits: {first}, {second} (2 commits).\n"), encoding="utf-8")
    dated = json.loads(repo.lae("new", "log", "The shop opened", "--type", "feature", "--date", "2024-02-20", "--json"))["id"]
    log = {e["id"]: e for e in build(repo.store())["log"]}
    assert log[listed]["date"].startswith("2024-03-05")
    assert log[dated]["date"].startswith("2024-02-20")
    # Gate B (m11): the skill had the agent set `origin: history` by hand; a dated entry is one.
    assert repo.store().find_doc(dated).meta["origin"] == "history" and log[dated].get("origin") == "From project history"


def test_the_baseline_leaves_open_the_steps_still_waiting_for_the_owner(repo):
    """`lae checkpoint --adopt` marked "review" and "playbook" done while the owner hadn't answered the learned items
    and the playbook proposal was still waiting."""
    from lae import playbook
    repo.lae("survey")
    repo.lae("adopt", "plan", "quick")
    repo.lae("new", "learned", "Orders keep their price", "--type", "map", "--origin", "code",
             "--plain", "An order keeps the price it was placed at")
    playbook.draft(repo.store())
    log = new_log(repo, "LAE learned this project")
    set_log(repo, log, outcome="no-code-change", type=["research"])
    repo.lae("checkpoint", log, "--adopt")
    status = repo.lae("adopt", "status")
    done = status.split("Done:", 1)[1].split("\n", 1)[0]
    assert "baseline" in done and "review" not in done and "playbook" not in done
    # Gate B m2: "Next: review" with nothing left for the agent; it names what waits for the owner instead.
    assert "Waiting for the owner: LEARN-1 to confirm or correct" in status and "Next: review" not in status


def test_the_playbook_draft_is_short_by_area_and_repeats_nothing_the_project_says(repo):
    """A draft ran to 43 KB: every file path of every part, the "Read its AGENTS.md" note on the wrong rows, and the
    project's own rules again. It lists each area's folders, notes a nested AGENTS.md on the area holding it, and
    leaves out what AGENTS.md already says."""
    from lae import playbook
    for i in range(40):
        repo.write(f"shop/orders/step{i}.py", "x = 1\n")
    repo.write("shop/orders/AGENTS.md", "Read me first.\n")
    repo.write("kitchen/oven.py", "x = 1\n")
    agents = repo.root / "AGENTS.md"
    agents.write_text("Prices are stored in cents.\n\n" + agents.read_text(encoding="utf-8"), encoding="utf-8")
    commit(repo, "shop")
    for pid, paths in (("ordering", [f"shop/orders/step{i}.py" for i in range(40)]), ("kitchen", ["kitchen/oven.py"])):
        meta = {"kind": "part", "id": pid, "title": pid.title(), "parent": None, "role": "internal", "summary": "x.",
                "paths": paths, "depends_on": [], "reviewed": {}}
        repo.write(f".lae/map/parts/{pid}.md", "---\n" + yaml.safe_dump(meta, sort_keys=False) + "---\n## What it does\n")
    repo.lae("rule", "propose", "Prices are stored in cents", "--source", "docs AGENTS.md", "--plain", "Totals never round wrongly")
    repo.lae("rule", "adopt", "RULE-1", "--by", "owner", "--via", "chat", "--session", "claude-code:s", "--quote", "yes")
    text = playbook.draft_text(repo.store())
    assert "step17.py" not in text and len(text) < 2500
    rows = {line.split("|")[1].strip(): line for line in text.splitlines() if line.startswith("| ") and "---" not in line}
    assert "shop/orders/" in rows["Ordering"] and "AGENTS.md" in rows["Ordering"] and "AGENTS.md" not in rows["Kitchen"]
    assert "Prices are stored in cents" not in text, "AGENTS.md says it already"


def test_proposing_a_rule_waits_for_the_next_commit(repo):
    """Each `lae rule propose` made its own commit: 28 rules, 28 commits. A proposal is the agent's draft and goes in
    with the next commit of records (the checkpoint); what people say is still committed at once."""
    before = repo.git("rev-list", "--count", "HEAD").strip()
    repo.lae("rule", "propose", "Prices are stored in cents", "--source", "code shop/orders.py", "--plain", "Totals never round wrongly")
    repo.lae("rule", "propose", "Times are kept in UTC", "--source", "code shop/orders.py", "--plain", "Times read right everywhere")
    assert repo.git("rev-list", "--count", "HEAD").strip() == before
    assert "RULE-2" in (repo.root / ".lae/project.md").read_text(encoding="utf-8")


def test_a_new_log_without_a_session_warns_and_still_succeeds(repo):
    out = repo.lae("new", "log", "Tried a thing", "--type", "research")  # ok=True: exit code 0
    assert "No session recorded" in out


def test_the_playbook_budget_leaves_out_lae_s_own_block_and_names_what_to_trim(repo):
    """AGENTS.md was "over its 12,000-character budget", partly with LAE's own working agreement."""
    from lae import playbook
    agents = repo.root / "AGENTS.md"
    own = "## Deploying\n" + "Steps to deploy. " * 500 + "\n\n## Style\nShort.\n"
    agents.write_text(own + "\n" + agents.read_text(encoding="utf-8"), encoding="utf-8")
    notes = " ".join(playbook.status(repo.store()))
    assert "too long" not in notes, "the project's own text is under the budget once LAE's block is left out"
    agents.write_text(own.replace("Steps to deploy. " * 500, "Steps to deploy. " * 800) + agents.read_text(encoding="utf-8"),
                      encoding="utf-8")
    notes = " ".join(playbook.status(repo.store()))
    assert "too long" in notes and "Deploying" in notes and "not counting LAE's working agreement" in notes


def test_a_decision_names_its_feature_by_key_or_folder(repo):
    """`features:` took folder names only, and `lae new feature --key` gives keys."""
    from lae.web.state import build
    repo.lae("new", "decision", "Email each order", "--found", "--reason", "unknown")
    path = next((repo.root / ".lae/decisions").glob("DEC-*.md"))
    path.write_text(path.read_text(encoding="utf-8").replace("features: []", "features: [ORD]"), encoding="utf-8")
    assert "features:" not in repo.lae("check")
    d = next(x for x in build(repo.store())["decisions"] if x["title"] == "Email each order")
    assert d["feature"] == "order-a-cake"


def test_new_part_says_the_name_and_size_limits_before_the_pages_are_written(repo):
    out = repo.lae("new", "part", "Order taking and kitchen planning")
    assert "1–4 words" in out and "5 words" in out and "25 source files" in out
    assert "25 source files" in repo.lae("new", "part", "--help")


def test_the_survey_says_how_to_choose_the_reading(repo):
    write_code(repo)
    commit(repo, "shop")
    assert "lae adopt plan quick|standard|deep" in repo.lae("survey")
