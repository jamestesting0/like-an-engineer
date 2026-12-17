"""A new LAE workspace records work without selecting how it is done."""

import yaml

from lae.init import instruction_block
from lae.store import DEFAULT_SETTINGS
from lae.web import actions, state
from lae.workflows import inventory

from test_harness import hook
from test_workflows import WF, approved


def test_new_workspace_does_not_replace_project_instructions_or_route_ordinary_work(repo):
    custom = "# Project directions\n\nUse the independent-builder skill for changes.\n"
    agents = repo.root / "AGENTS.md"
    agents.write_text(custom + agents.read_text(encoding="utf-8"), encoding="utf-8")
    independent = repo.write(".agents/skills/independent-builder/SKILL.md",
                             "---\nname: independent-builder\ndescription: The project's way to build.\n---\n")
    third_party = independent.read_bytes()

    repo.lae("init")
    block = agents.read_text(encoding="utf-8")
    assert block.startswith(custom)
    assert "Project records" in block
    assert not any(term in block for term in ("lae-engineer", "lae-workflows", "lae-study", "lae-draft",
                                             "lae checkpoint", "lae verify"))

    git_payload = {"tool_input": {"command": "git stash push -- shop/working-notes.txt"}}
    assert hook(repo.root, "pre-tool", git_payload).stdout == ""
    assert hook(repo.root, "stop", {"last_assistant_message": "Changed `shop/orders.py`."}).stdout == ""

    # Actually commit independent work. LAE should see it in history, not demand a plan or claim it was verified.
    repo.write("shop/working-notes.txt", "Independent implementation.\n")
    repo.git("add", "shop/working-notes.txt")
    repo.git("commit", "-m", "Independent implementation")
    head = repo.git("rev-parse", "HEAD")
    assert "Independent implementation" in repo.lae("history", "outside")
    assert repo.git("rev-parse", "HEAD") == head
    assert independent.read_bytes() == third_party
    assert any(row["name"] == "independent-builder" and row["origin"] == "hand-written"
               for row in inventory(repo.store()))


def test_records_workspace_hooks_report_owner_actions_without_reordering_work(repo):
    from lae.statements import inbox_add

    inbox_add(repo.store(), "problem", "The order button is hidden", "owner", "ORD-1")
    payload = {"session_id": "s1"}
    start = hook(repo.root, "session-start", payload)
    prompt = hook(repo.root, "prompt", payload)
    for result in (start, prompt):
        assert result.returncode == 0
        assert "The order button is hidden" in result.stdout
        assert "Handle these" not in result.stdout
    assert hook(repo.root, "prompt", payload).stdout == ""
    guarded = hook(repo.root, "pre-tool", {"tool_input": {"command": "printf note > .lae/project.md"}})
    assert "deny" in guarded.stdout  # direct writes to LAE records are still protected


def test_lae_tools_stay_available_without_becoming_requirements(repo):
    build = state.build(repo.store())
    assert build["settings"]["planFor"] == "off" and build["settings"]["checkpoints"] == "ask"
    assert actions.run(repo.store(), {"action": "settings", "name": "planFor", "value": "large"})
    assert state.build(repo.store())["settings"]["planFor"] == "large"
    actions.run(repo.store(), {"action": "settings", "name": "planFor", "value": "off"})
    assert state.build(repo.store())["settings"]["planFor"] == "off"
    assert repo.lae("map", "entrypoints").strip()
    assert "check" in repo.lae("quality").lower()


def test_reconnecting_existing_workspace_preserves_workflows_settings_and_hooks(repo):
    settings = repo.root / ".lae" / "lae.yaml"
    settings.write_text(yaml.safe_dump(DEFAULT_SETTINGS, sort_keys=False), encoding="utf-8")
    agents = repo.root / "AGENTS.md"
    agents.write_text("## Local policy\nKeep release evidence.\n\n" + instruction_block(records_only=False) + "\n",
                      encoding="utf-8")
    repo.git("add", ".lae/lae.yaml", "AGENTS.md")
    repo.git("commit", "-m", "Existing workspace")
    approved(repo)
    installed = [repo.root / directory / WF / "SKILL.md" for directory in (".claude/skills", ".agents/skills")]
    files = [agents, settings, *installed]
    before = {p: p.read_bytes() for p in files}
    head = repo.git("rev-parse", "HEAD")

    repo.lae("init")
    assert repo.git("rev-parse", "HEAD") == head
    assert {p: p.read_bytes() for p in files} == before
    assert any(row["title"] == "Put a new version live" for row in state.build(repo.store())["workflows"])
    guarded = hook(repo.root, "pre-tool", {"tool_input": {"command": "git stash push -- shop/working-notes.txt"}})
    assert "deny" in guarded.stdout
    assert "block" in hook(repo.root, "stop", {"last_assistant_message": "Changed `shop/orders.py`."}).stdout


def test_stop_hook_honors_inline_yaml_without_changing_guard_preferences(repo):
    settings = repo.root / ".lae/lae.yaml"
    settings.write_text("chat: {plain_words: false}\nworkflow: {guard_git: true, guard_records: false}\n", encoding="utf-8")
    assert not hook(repo.root, "stop", {"last_assistant_message": "Changed `shop/orders.py`."}).stdout
    git_cmd = {"tool_input": {"command": "git stash push -- shop/working-notes.txt"}}
    assert "deny" in hook(repo.root, "pre-tool", git_cmd).stdout
