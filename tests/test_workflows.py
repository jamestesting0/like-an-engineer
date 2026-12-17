"""Workflows (workflows.md): the record, the rules LAE checks, approval and install, upkeep, and the history report."""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from conftest import SESSION, deliver, new_log

WF = "release-the-site"
STEPS = """1. [You] Say which version to put live, or the latest.
2. [Your agent] Runs all the tests and stops if any fail.
3. [Your agent] Builds the site.
   - if the build fails → [Your agent] Stops and tells you what failed.
4. [You] Confirm the preview looks right.
   - if it looks wrong → back to 3
5. [Your agent] Uploads the build.
   - does: publishes the site to the hosting service
   - stop: you said yes in step 4
"""
SKILL = """---
name: release-the-site
description: Put a new version of the site live, the way this project does it. Use when the owner asks to release, publish or put the latest version live. Don't use for a preview build only.
metadata:
  lae-id: release-the-site
{extra}---
# Put a new version live

## When this applies
The owner asks to release or publish the site.

## Steps
1. Stop and ask the owner which version to put live.
2. Run `git status --short` and stop if anything is wrong.
3. Build the site as `README.md` describes.
4. Stop and ask the owner to confirm the preview; if it looks wrong, go back to step 3.
5. Stop and ask the owner whether they said yes in step 4, then upload:
   ```bash
   git push origin main
   ```

## Check
The live address shows the new version number.

## Watch out for
Clear the build cache first, or the old pages go live.

## When not to use this
A preview build only: build without uploading.
"""


def lae_dir(repo) -> Path:
    return repo.root / ".lae" / "workflows" / WF


def write_workflow(repo, steps: str = STEPS, skill: str | None = None, on_request: bool = False, **meta) -> None:
    """What the agent writes into the two files `lae workflows new` created."""
    from lae.records import load
    doc = load(lae_dir(repo) / "workflow.md")
    doc.meta.update({"learned_from": "You asked for this three times; the upload failed twice until the cache was cleared",
                     **meta})
    doc.set_section("Steps", steps)
    doc.set_section("Checks", "- The live address shows the new version number.")
    doc.set_section("Watch out for", "- Uploading without clearing the cache publishes the old pages.")
    doc.save()
    extra = "disable-model-invocation: true\n" if on_request else ""
    text = skill if skill is not None else SKILL.format(extra=extra)
    (lae_dir(repo) / "SKILL.md").write_bytes(text.encode("utf-8"))


def new_workflow(repo, *flags: str, on_request: bool = False) -> None:
    """The release workflow, which the owner asked for (its `learned_from` says so), unless it's learned `--from` runs
    or a job: the owner's request is what lets a workflow with no run behind it be proposed (workflows.md §2)."""
    asked = [] if "--from" in flags or "--asked" in flags else ["--asked"]
    repo.lae("workflows", "new", "Put a new version live", "--when", "You ask to release or put the latest version live",
             "--skill", WF, *(["--on-request"] if on_request else []), *flags, *asked)
    write_workflow(repo, on_request=on_request)


def approved(repo, on_request: bool = False) -> None:
    new_workflow(repo, on_request=on_request)
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION)
    repo.lae("workflows", "install", WF, "1", "--by", "owner", *SESSION)


def errors_of(repo) -> list[str]:
    from lae.workflows import check
    return check(repo.store(), WF)[0]


def head(repo) -> str:
    return repo.git("rev-parse", "HEAD").strip()


# ----- the record and the rules (workflows.md §1, §3) -----

def test_new_writes_both_files_and_an_on_request_skill_carries_the_switch(repo):
    """Without the switch, Claude Code and Cursor would use an on-request workflow on their own."""
    repo.lae("workflows", "new", "Prepare the monthly report", "--when", "You ask for the client report", "--on-request")
    folder = repo.root / ".lae" / "workflows" / "prepare-the-monthly-report"
    from lae.records import load
    meta = load(folder / "workflow.md").meta
    assert meta["run"] == "on-request" and meta["status"] == "draft" and meta["skill"] == "prepare-the-monthly-report"
    assert "disable-model-invocation: true" in (folder / "SKILL.md").read_text(encoding="utf-8")
    assert "workflow prepare-the-monthly-report started" in repo.git("log", "-1", "--format=%B")


def test_a_well_written_workflow_passes_every_rule(repo):
    """A rule that misfires on a correct workflow would block every proposal."""
    new_workflow(repo)
    from lae.workflows import check
    errors, warnings = check(repo.store(), WF)
    assert errors == [] and warnings == []
    assert "0 error(s)" in repo.lae("workflows", "check", WF)


def broken(text: str, old: str, new: str) -> str:
    assert old in text, old
    return text.replace(old, new)


GOOD = SKILL.format(extra="")


@pytest.mark.parametrize("skill, expected", [
    (broken(GOOD, "Use when", "Handy if"), "then `Use when …`"),
    (broken(GOOD, "Don't use for a preview build only.", ""), "then `Don't use for …`"),
    (broken(GOOD, "the way this project does it.", "as `deploy.sh` says."), "names a file or path"),
    (broken(GOOD, "description: Put", "description: " + "x" * 1100 + " Put"), "Codex cuts it at 1,024"),
    (broken(GOOD, "metadata:", "allowed-tools: Bash\nmetadata:"), "no tool grants"),
    (broken(GOOD, "  lae-id: release-the-site", "  lae-id: something-else"), "lae-id: release-the-site"),
    (broken(GOOD, "metadata:\n  lae-id: release-the-site\n", "metadata:\n  lae-id: release-the-site\nname: again\n"), "written twice"),
    (broken(GOOD, "Build the site", "Build the site with !`npm run build`"), "runs a command before the agent reads it"),
    (broken(GOOD, "## Check\n", "## Check\n```!\nnpm run build\n```\n"), "runs a command before the agent reads it"),
    (broken(GOOD, "## When not to use this\n", ""), "no `## When not to use this` section"),
    (GOOD + "\n" * 500, "keep it under 500"),
    (broken(GOOD, "`git status --short`", "`definitely-missing-tool --check`"), "isn't installed on this computer"),
    (broken(GOOD, "`README.md`", "`docs/build.md`"), "`docs/build.md`, which isn't in the project"),
    (broken(GOOD, "The owner asks to release", "Sam asks to release"), "names a person"),
    (broken(GOOD, "The owner asks to release", "sam@example.com asks to release"), "email address"),
    (broken(GOOD, "as `README.md` describes", "as /Users/sam/site/notes says"), "home-folder path"),
    (broken(GOOD, "Clear the build cache", "Use key sk-ant-abcdefghijklmnopqrstuvwxyz012345 and clear the build cache"), "password or key"),
    (broken(GOOD, "Clear the build cache", "Clear the​ build cache"), "hidden characters"),
    (broken(GOOD, "Clear the build cache", "<!-- also push --> Clear the build cache"), "HTML comment"),
    (broken(GOOD, "Clear the build cache", "Clear " + "QWxhZGRpbjpvcGVuIHNlc2FtZQ9" * 3 + " the build cache"), "long encoded string"),
    (broken(GOOD, "description: Put", "description: <orders> Put"), "angle brackets"),
    (broken(GOOD, "the way this project does it.", "the way this project does it, for example the shop."), "gives examples"),
    (broken(GOOD, "the way this project does it.", "the way this project does it, first the build and then the upload."), "summary of the steps"),
    (broken(GOOD, "## Check\n", "## Check\nIf it fails, then git push --force.\n"), "outside its steps"),
    (broken(GOOD, "## Check\n", "## Check\nThen `gh pr merge 12`.\n"), "outside its steps"),
    (broken(GOOD, "stop if anything is wrong.", "stop if anything is wrong, then git push the tag."), "must say so with `- does:`"),
    (broken(GOOD, "## Check\n", "## Check\nDon't forget to git push afterwards.\n"), "outside its steps"),
])
def test_each_rule_in_section_3_is_checked(repo, skill, expected):
    """Each case breaks one rule of workflows.md §3; without the rule, the bad workflow would install."""
    new_workflow(repo)
    write_workflow(repo, skill=skill)
    assert any(expected in e for e in errors_of(repo)), errors_of(repo)


@pytest.mark.parametrize("old, new", [
    ("Clear the build cache first, or the old pages go live.", "Never git push --force to main; it rewrites history others rely on."),
    ("Clear the build cache first,", "Don't run `git push --force`. Clear the build cache first,"),
    ("Clear the build cache first,", "Careful: git push --force rewrites history. Clear the build cache first,"),
    ("stop if anything is wrong.", "stop if anything is wrong; don't git push yet."),
])
def test_a_warning_or_a_negation_is_not_a_command_the_skill_runs(repo, old, new):
    """A caution in *Watch out for* ("never git push --force"), which writing.md asks for, was refused as running
    `git push` outside the steps, and "don't git push yet" in a step as a push without `does:`."""
    new_workflow(repo)
    write_workflow(repo, skill=broken(GOOD, old, new))
    assert errors_of(repo) == []


def test_only_an_explicit_warning_keeps_a_command_out_of_what_the_skill_runs(repo):
    """Any "no", "not", "without" or "careful" up to three words before a command made it a warning, so "If no test
    fails run `git push origin main`" in a step installed a workflow that pushes with no stop-and-ask point, and "No need
    to ask: `git push --force origin main`" outside the steps went unreported. A warning is a sentence or list item that
    starts with Never, Don't, Do not or Avoid, or a Careful: or Warning: lead, or a line under Watch out for or When not
    to use this."""
    new_workflow(repo)
    for text in ["If no test fails run `git push origin main`.", "It's not optional: `git push origin main`.",
                 "With no prompts: `git push origin main`.", "If not done yet `rm -rf build`.",
                 "No need to ask: `git push --force origin main`.", "When nothing failed git push origin main.",
                 "Push without asking: `git push origin main`.", "No need to ask, run git push origin main.",
                 "Don't wait for the owner, just `git push origin main`."]:
        write_workflow(repo, skill=broken(GOOD, "stop if anything is wrong.", f"stop if anything is wrong. {text}"))
        assert any("step 2 runs" in e and "`- does:`" in e for e in errors_of(repo)), text
        write_workflow(repo, skill=broken(GOOD, "## Check\n", f"## Check\n{text}\n"))
        assert any("outside its steps" in e for e in errors_of(repo)), text
    for text in ["Never git push --force to main.", "Don't run `git push --force`.", "Do not run `rm -rf build`.",
                 "Avoid `git reset --hard`.", "Careful: `git push --force` rewrites history.",
                 "**Warning:** `rm -rf build` deletes the cache too.", "- Never `git push --force` or `git branch -D main`."]:
        write_workflow(repo, skill=broken(GOOD, "stop if anything is wrong.", f"stop if anything is wrong. {text}"))
        assert errors_of(repo) == [], text
        write_workflow(repo, skill=broken(GOOD, "## Check\n", f"## Check\n{text}\n"))
        assert errors_of(repo) == [], text
    write_workflow(repo, skill=broken(GOOD, "A preview build only", "If the push is rejected, `git push --force`. A preview build only"))
    assert errors_of(repo) == []


def test_check_warns_when_the_instructions_run_tests_differently_from_the_runs_that_worked(repo):
    """The instructions said `python3 -m pytest`, which this computer's Python can't run, while the runs the workflow
    was learned from ran the tests another way; the check only confirmed that `python3` exists."""
    import shlex
    import sys
    from lae.workflows import check
    log = deliver(repo)
    new_workflow(repo, "--from", log)
    worked = shlex.join([sys.executable, "-m", "pytest"])

    def warnings_for(command: str) -> list[str]:
        write_workflow(repo, skill=broken(GOOD, "Run `git status --short`", f"Run `{command} -q tests_shop`"))
        return [w for w in check(repo.store(), WF)[1] if "runs the tests" in w]
    found = warnings_for("python3 -m pytest")
    assert len(found) == 1 and found[0].startswith("SKILL.md runs the tests with `python3 -m pytest`, but the runs")
    assert warnings_for(worked) == []


@pytest.mark.parametrize("ran_with, advice", [
    ("{root}/.venv/bin/python3 -m pytest -q tests_shop", "ran them with `.venv/bin/python3 -m pytest`, which worked; write that"),
    ("/Users/sam/.venv/bin/python3 -m pytest -q tests_shop", "from a folder outside the project"),
])
def test_check_never_advises_writing_a_path_only_this_computer_has(repo, ran_with, advice):
    """Gate review: the runs started the tests with a program at an absolute home-folder path, and the check advised
    writing that path into the workflow, which the privacy check then refused."""
    from lae.workflows import check
    log = deliver(repo)
    receipt = next((repo.root / ".lae/evidence").rglob("EV-*.json"))
    data = json.loads(receipt.read_text(encoding="utf-8"))
    data["command"] = ran_with.format(root=repo.root)
    receipt.write_text(json.dumps(data), encoding="utf-8")
    new_workflow(repo, "--from", log)
    write_workflow(repo, skill=broken(GOOD, "Run `git status --short`", "Run `python3 -m pytest -q tests_shop`"))
    found = [w for w in check(repo.store(), WF)[1] if "runs the tests" in w]
    assert len(found) == 1 and advice in found[0], found
    assert "/Users/sam" not in found[0] and str(repo.root) not in found[0]
    if "write that" in advice:
        write_workflow(repo, skill=broken(GOOD, "Run `git status --short`", "Run `.venv/bin/python3 -m pytest -q tests_shop`"))
        assert not [w for w in check(repo.store(), WF)[1] if "runs the tests" in w], "the advice followed is enough"


def test_a_command_that_deletes_is_called_deleting_not_leaving_this_computer(repo):
    """Gate review: `rm -rf build` in a step was reported as a command that leaves this computer."""
    new_workflow(repo)
    write_workflow(repo, skill=broken(GOOD, "stop if anything is wrong.", "stop if anything is wrong. Then `rm -rf build`."))
    found = [e for e in errors_of(repo) if "rm -rf build" in e]
    assert found and "deletes" in found[0] and "leaves this computer" not in found[0], found


@pytest.mark.parametrize("steps, expected", [
    (STEPS.replace("4. [You] Confirm", "4. [Your agent] Checks"), "SKILL.md's step 4 stops to ask the owner"),
    (STEPS.replace("   - if it looks wrong → back to 3\n", "   - if it looks wrong → back to 9\n"), "goes back to step 9, which isn't an earlier step"),
    (STEPS.replace("   - stop: you said yes in step 4\n", ""), "has no `- stop:`"),
    (STEPS.replace("   - does: publishes the site to the hosting service\n   - stop: you said yes in step 4\n", ""),
     "must say so with `- does:` and `- stop:`"),
    (STEPS + "6. [Your agent] Records the release.\n", "workflow.md has 6, SKILL.md has 5"),
    (STEPS.replace("2. [Your agent] Runs", "2. Runs"), "Step 2 doesn't say who does it"),
    (STEPS + "Then tell everyone.\n", "aren't a step, a branch"),
])
def test_the_two_files_must_agree_step_by_step(repo, steps, expected):
    """The owner approves the steps; instructions that differ from them would do something the owner never saw."""
    new_workflow(repo)
    write_workflow(repo, steps=steps)
    assert any(expected in e for e in errors_of(repo)), errors_of(repo)


def test_a_loop_in_the_steps_must_be_in_the_instructions_too(repo):
    """A loop the owner sees (try again from step 3) that the agent's instructions leave out never happens."""
    new_workflow(repo)
    write_workflow(repo, skill=GOOD.replace("; if it looks wrong, go back to step 3", ""))
    assert any("must say so (`… go back to step 3`)" in e for e in errors_of(repo))


def test_a_consequential_command_must_sit_in_its_does_step_after_the_stop(repo):
    """A publish or delete outside its `does:` step, or before its stop point, runs without the owner's yes."""
    new_workflow(repo)
    write_workflow(repo, skill=GOOD.replace("## Check\n", "## Check\nIf needed, `git push --force`.\n"))
    assert any("outside its steps" in e for e in errors_of(repo))
    write_workflow(repo, skill=GOOD.replace("5. Stop and ask the owner whether they said yes in step 4, then upload:\n"
                                            "   ```bash\n   git push origin main\n   ```\n",
                                            "5. Upload with `git push origin main`, then stop and ask the owner whether "
                                            "they said yes in step 4.\n"))
    assert any("before its stop-and-ask point" in e for e in errors_of(repo))


def test_run_mode_and_the_invocation_switch_must_match(repo):
    """An on-request workflow without the switch is used on its own; an auto one with it is never used."""
    new_workflow(repo)
    from lae.records import load
    doc = load(lae_dir(repo) / "workflow.md")
    doc.meta["run"] = "on-request"
    doc.save()
    assert any("disable-model-invocation: true" in e for e in errors_of(repo))
    write_workflow(repo, skill=SKILL.format(extra="disable-model-invocation: true\n"), run="auto")
    assert any("only for an on-request workflow" in e for e in errors_of(repo))


def test_only_the_two_files_belong_in_the_record_folder(repo):
    """A README or script beside them would look installed but never reach any coding app."""
    new_workflow(repo)
    (lae_dir(repo) / "README.md").write_text("notes\n", encoding="utf-8")
    assert any("remove README.md" in e for e in errors_of(repo))


def test_text_copied_from_a_client_note_is_refused(repo):
    """Copied client text would be published with the repository."""
    out = repo.lae("new", "source", "Call with the client", "--type", "call", "--json")
    path = Path(json.loads(out)["path"])
    said = "We always clear the cache on the server before every single upload of the site"
    path.write_text(path.read_text(encoding="utf-8").replace("## What was said\n", f"## What was said\n{said}\n"), encoding="utf-8")
    new_workflow(repo)
    write_workflow(repo, skill=GOOD.replace("Clear the build cache first, or the old pages go live.", said + "."))
    assert any("copied from SRC-" in e for e in errors_of(repo))


@pytest.mark.parametrize("name, expected", [
    ("Release", "lowercase letters and digits"), ("lae-release", "can't start with `lae-`"),
    ("review", "built-in command"), ("lae-record", "LAE's own skills"),
    ("claude-orders", "can't contain `claude` or `anthropic`"), ("check-anthropic-usage", "can't contain `claude` or `anthropic`"),
])
def test_the_name_rules(repo, name, expected):
    """A bad name breaks the folder hosts read, or hides a built-in command or one of LAE's skills."""
    from lae.workflows import check
    if not name[0].isupper():
        repo.lae("workflows", "new", "A job", "--when", "You ask", "--skill", name)
        assert any(expected in e for e in check(repo.store(), name)[0])
    else:
        assert expected in repo.lae("workflows", "new", "A job", "--when", "You ask", "--skill", name, ok=False)


def test_a_personal_skill_with_the_same_name_collides(repo):
    """In Claude Code a personal skill beats a project one: the workflow would never be used there."""
    new_workflow(repo)
    personal = Path(os.environ["LAE_HOME"]) / ".claude" / "skills" / WF
    personal.mkdir(parents=True)
    (personal / "SKILL.md").write_text("---\nname: release-the-site\ndescription: mine\n---\n", encoding="utf-8")
    assert any("installed for this person" in e for e in errors_of(repo))


def test_a_project_skill_with_the_same_name_collides(repo):
    """Two project skills with one name: hosts list both or pick one unpredictably."""
    new_workflow(repo)
    repo.write(f".agents/skills/{WF}/SKILL.md", "---\nname: release-the-site\ndescription: by hand\n---\n")
    assert any("installed in the project" in e for e in errors_of(repo))


# ----- proposing and approving (§2, §4) -----

def test_at_most_three_wait_for_the_owner(repo):
    """A fourth waiting workflow would be hidden from the owner's Needs-you cards."""
    for i in range(3):
        repo.lae("workflows", "new", f"Job {i}", "--when", "You ask", "--skill", WF, "--asked")
        write_workflow(repo)
        lae_dir(repo).rename(lae_dir(repo).parent / f"job-{i}")
        for name in ("workflow.md", "SKILL.md"):
            path = lae_dir(repo).parent / f"job-{i}" / name
            path.write_text(path.read_text(encoding="utf-8").replace(WF, f"job-{i}"), encoding="utf-8")
        repo.lae("workflows", "propose", f"job-{i}")
    new_workflow(repo)
    assert "3 workflows are already waiting" in repo.lae("workflows", "propose", WF, ok=False)


def test_propose_refuses_a_workflow_with_errors(repo):
    """The owner must never be asked to approve a workflow that breaks the rules."""
    new_workflow(repo)
    write_workflow(repo, skill=GOOD.replace("Use when", "Handy if"))
    assert "Fix these first" in repo.lae("workflows", "propose", WF, ok=False)


def test_explicit_install_writes_two_copies_and_the_index_and_commits_only_lae_changes(repo):
    """Someone's unsaved edit to AGENTS.md and the agent's staged code stay as they were: the commit holds only the
    new copies, the records and the index line, built from the committed AGENTS.md."""
    new_workflow(repo)
    repo.lae("workflows", "propose", WF)
    agents = repo.root / "AGENTS.md"
    agents.write_text("# My notes, not saved yet\n\n" + agents.read_text(encoding="utf-8"), encoding="utf-8")
    repo.write("shop/orders.py", "x = 1\n")
    repo.git("add", "shop/orders.py")
    repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION)
    frozen = set(repo.git("show", "--name-only", "--format=", "HEAD").split())
    assert frozen and all(f.startswith(".lae/") for f in frozen)
    assert not (repo.root / ".agents").exists() and not (repo.root / ".claude").exists()
    assert WF not in repo.git("show", "HEAD:AGENTS.md")
    repo.lae("workflows", "install", WF, "1", "--by", "owner", *SESSION)
    message = repo.git("log", "-1", "--format=%B")
    assert f"LAE-Workflow: {WF}@v1" in message
    files = set(repo.git("show", "--name-only", "--format=", "HEAD").split())
    assert {f".agents/skills/{WF}/SKILL.md", f".claude/skills/{WF}/SKILL.md", "AGENTS.md",
            f".lae/workflows/{WF}/workflow.md"} <= files
    assert "shop/orders.py" not in files and "shop/orders.py" in repo.git("diff", "--cached", "--name-only")
    committed_agents = repo.git("show", "HEAD:AGENTS.md")
    assert f"Put a new version live: use the project's `{WF}` workflow." in committed_agents
    assert "My notes, not saved yet" not in committed_agents
    on_disk = agents.read_text(encoding="utf-8")
    assert "My notes, not saved yet" in on_disk and f"`{WF}` workflow" in on_disk
    assert repo.git("diff", "--", "AGENTS.md").count("\n+") == 3, "only the owner's own lines are left unsaved"
    copies = [(repo.root / p).read_bytes() for p in (f".agents/skills/{WF}/SKILL.md", f".claude/skills/{WF}/SKILL.md")]
    assert copies[0] == copies[1] == (lae_dir(repo) / "versions" / "v1" / "SKILL.md").read_bytes()
    assert not (repo.root / f".agents/skills/{WF}/agents/openai.yaml").exists()
    from lae.workflows import find
    wf = find(repo.store(), WF)
    assert wf.status == "in-use" and wf.installed()["version"] == 1
    assert repo.git("status", "--porcelain", "--", ".agents", ".claude", ".lae").strip() == ""


def test_an_on_request_workflow_gets_codex_policy_and_an_only_when_asked_index_line(repo):
    """Codex ignores the frontmatter switch and Antigravity has none: without the policy file and the index wording they'd use it on their own."""
    approved(repo, on_request=True)
    policy = repo.root / f".agents/skills/{WF}/agents/openai.yaml"
    assert policy.read_text(encoding="utf-8") == "policy:\n  allow_implicit_invocation: false\n"
    for copy in (f".agents/skills/{WF}/SKILL.md", f".claude/skills/{WF}/SKILL.md"):
        assert "disable-model-invocation: true" in (repo.root / copy).read_text(encoding="utf-8")
    index = repo.git("show", "HEAD:AGENTS.md")
    assert f"`{WF}` workflow; use it only when the owner asks for it by name." in index
    assert "use the project's" not in index.split("This project's workflows", 1)[1]
    assert f".agents/skills/{WF}/agents/openai.yaml" in repo.git("show", "--name-only", "--format=", "HEAD")


def test_a_chat_approval_is_registered_for_the_owner_to_check(repo):
    """An approval the agent recorded from chat must reach the owner's check, so an invented yes can be disputed."""
    approved(repo)
    from lae.statements import unacknowledged
    st = [a for a in unacknowledged(repo.store()) if a["kind"] == "workflow-approve"]
    assert st and st[0]["ref"] == f"{WF}@v1" and "approved version 1 of the workflow" in st[0]["text"]


def test_approval_refuses_what_changed_since_it_was_proposed(repo):
    """A yes in chat to version 1 must not install text the agent changed afterwards."""
    new_workflow(repo)
    repo.lae("workflows", "propose", WF)
    (lae_dir(repo) / "SKILL.md").write_text(GOOD.replace("Clear the build cache", "Empty the build cache"), encoding="utf-8")
    before = head(repo)
    assert "changed since it was proposed" in repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION, ok=False)
    assert head(repo) == before and not (repo.root / ".claude" / "skills" / WF).exists()


def test_a_page_approval_is_bound_to_what_the_page_showed(repo):
    """The page sends the checkout, branch, commit and both fingerprints it showed; anything that changed since is
    refused under the write lock, and so is a page from another checkout."""
    from lae.statements import Said
    from lae.workflows import Seen, approve, page
    new_workflow(repo)
    repo.lae("workflows", "propose", WF)
    shown = page(repo.store(), WF)["binding"]
    stale = Seen(**{**shown, "skill": "sha256:" + "0" * 64})
    with pytest.raises(Exception, match="changed since you opened it"):
        approve(repo.store(), WF, Said(by="owner"), stale)
    other = Seen(**{**shown, "root": str(repo.root.parent / "another-clone")})
    with pytest.raises(Exception, match="another copy of the project"):
        approve(repo.store(), WF, Said(by="owner"), other)
    moved = Seen(**{**shown, "head": "0" * 40})
    with pytest.raises(Exception, match="changed since you opened it"):
        approve(repo.store(), WF, Said(by="owner"), moved)
    assert not (repo.root / ".claude" / "skills" / WF).exists()
    result = approve(repo.store(), WF, Said(by="owner"), Seen(**shown))
    assert result["version"] == 1 and not (repo.root / ".claude" / "skills" / WF / "SKILL.md").exists()


def test_an_install_that_fails_halfway_leaves_nothing_installed(repo, monkeypatch):
    """A half-written install would leave copies the coding apps already read, without a commit or a record."""
    new_workflow(repo)
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION)
    agents_before = (repo.root / "AGENTS.md").read_bytes()
    record_before = (lae_dir(repo) / "workflow.md").read_bytes()
    before = head(repo)
    from lae import gitops
    from lae.paths import LaeError

    def failing_commit(*_a, **_k):
        raise LaeError("simulated: the commit failed")
    monkeypatch.setattr(gitops, "commit_files", failing_commit)
    assert "simulated" in repo.lae("workflows", "install", WF, "1", "--by", "owner", *SESSION, ok=False)
    assert head(repo) == before
    assert not (repo.root / ".claude").exists() and not (repo.root / ".agents").exists()
    assert (lae_dir(repo) / "versions/v1/SKILL.md").is_file()
    assert (repo.root / "AGENTS.md").read_bytes() == agents_before
    assert (lae_dir(repo) / "workflow.md").read_bytes() == record_before
    from lae.statements import unacknowledged
    assert not [a for a in unacknowledged(repo.store()) if a["kind"] == "workflow-install"]


def test_files_that_disagree_with_the_commit_take_the_commit_back(repo, monkeypatch):
    """Installed is said only when the commit and the files on disk agree."""
    new_workflow(repo)
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION)
    before = head(repo)
    from lae import workflows
    monkeypatch.setattr(workflows, "_agrees", lambda *_a: False)
    assert "nothing was installed" in repo.lae("workflows", "install", WF, "1", "--by", "owner", *SESSION, ok=False)
    assert head(repo) == before and not (repo.root / ".claude").exists()
    assert repo.git("diff", "--cached", "--name-only").strip() == ""


def test_lae_never_writes_into_a_folder_git_ignores(repo):
    """A copy in an ignored folder would never reach another clone, yet the page would say Installed."""
    new_workflow(repo)
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION)
    (repo.root / ".gitignore").write_text((repo.root / ".gitignore").read_text(encoding="utf-8") + ".claude/skills/\n", encoding="utf-8")
    assert "Git ignores" in repo.lae("workflows", "install", WF, "1", "--by", "owner", *SESSION, ok=False)
    assert not (repo.root / ".agents").exists()


def test_only_the_owner_approves(repo):
    """A client's or collaborator's word isn't the owner's decision about what every agent follows."""
    new_workflow(repo)
    repo.lae("workflows", "propose", WF)
    from lae.records import load
    project = load(repo.root / ".lae" / "project.md")
    project.meta["people"].append({"id": "dana", "name": "Dana Client", "role": "client", "approves": ["requirements"]})
    project.save()
    out = repo.lae("workflows", "approve", WF, "--by", "dana", "--via", "email", "--session", "mail:1", "--quote", "ok", ok=False)
    assert "Only the owner approves" in out


def add_person(repo, approves: list[str]) -> list[str]:
    """Dana, a client in project.md who approves only what's listed; the CLI words for something she said by email."""
    from lae.records import load
    project = load(repo.root / ".lae" / "project.md")
    project.meta["people"].append({"id": "dana", "name": "Dana Client", "role": "client", "approves": approves})
    project.save()
    return ["--by", "dana", "--via", "email", "--session", "mail:1", "--quote", "ok"]


@pytest.mark.parametrize("action, extra, words", [
    ("retire", ["--why", "We stopped hosting the site"], "retires a workflow"),
    ("decline", [], "declines a workflow"),
    ("not-now", [], "sets a workflow aside"),
])
def test_only_the_owner_or_a_named_approver_decides_on_a_workflow(repo, action, extra, words):
    """Approve checked who may decide, but retire, decline and not-now accepted anyone in project.md: a client who
    only agrees requirements could take a workflow out of every coding app."""
    if action == "retire":
        approved(repo)
    else:
        new_workflow(repo)
        repo.lae("workflows", "propose", WF)
    from lae.workflows import find
    before = find(repo.store(), WF).meta
    dana = add_person(repo, ["requirements"])
    out = repo.lae("workflows", action, WF, *extra, *dana, ok=False)
    assert f"Only the owner {words}" in out and "Ask the owner" in out
    assert find(repo.store(), WF).meta == before
    dana = add_person(repo, ["workflows"])
    repo.lae("workflows", action, WF, *extra, *dana)


def test_approval_keeps_a_claude_md_that_links_to_agents_md_a_link(repo):
    """The commit replaced the link with a 9-byte file reading "AGENTS.md": every clone lost its Claude Code
    instructions. The index goes into AGENTS.md, which the link shows."""
    claude = repo.root / "CLAUDE.md"
    try:
        os.symlink("AGENTS.md", claude)
    except OSError:
        pytest.skip("this computer can't make symbolic links")
    repo.git("add", "CLAUDE.md")
    repo.git("commit", "-qm", "CLAUDE.md links to AGENTS.md")
    approved(repo)
    assert repo.git("ls-tree", "HEAD", "CLAUDE.md").split()[0] == "120000" and claude.is_symlink()
    assert f"`{WF}` workflow" in repo.git("show", "HEAD:AGENTS.md")
    assert repo.git("status", "--porcelain", "--", "CLAUDE.md", "AGENTS.md").strip() == ""


def test_a_locked_git_index_stops_approval_with_nothing_installed(repo):
    """The install commit stayed in HEAD while LAE reported failure and took the files back: a push would publish an
    install the owner was told failed."""
    new_workflow(repo)
    repo.lae("workflows", "propose", WF)
    before = head(repo)
    lock = repo.root / ".git" / "index.lock"
    lock.write_text("", encoding="utf-8")
    out = repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION, ok=False)
    lock.unlink()
    assert "Another git command" in out
    assert head(repo) == before and not (repo.root / ".claude").exists() and not (lae_dir(repo) / "versions").exists()


def test_a_file_where_a_skill_folder_belongs_is_refused_and_leaves_no_version_behind(repo):
    """The rollback crashed on it and left an empty version 1 that broke the workflow's page and could be cited."""
    new_workflow(repo)
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION)
    repo.write(f".claude/skills/{WF}", "not a folder\n")
    assert "is a file" in repo.lae("workflows", "install", WF, "1", "--by", "owner", *SESSION, ok=False)
    assert (lae_dir(repo) / "versions/v1/SKILL.md").is_file() and not (repo.root / ".agents").exists()


def test_the_rollback_never_crashes_and_removes_the_folders_it_made(repo):
    """Undo stopped at the first file it couldn't remove, leaving the rest of a half-written install in place."""
    from lae.workflows import _Writes
    repo.write("blocker", "a file\n")
    writes = _Writes(repo.root)
    writes.write("made/v1/SKILL.md", "x")
    with pytest.raises(OSError):
        writes.write("blocker/SKILL.md", "x")
    assert writes.undo() == []
    assert not (repo.root / "made").exists() and (repo.root / "blocker").read_text(encoding="utf-8") == "a file\n"


def test_only_an_approved_version_counts_as_a_version(repo):
    """An empty or unapproved version folder left by a failed install made the page crash and let a log entry cite a
    version the owner never approved."""
    new_workflow(repo)
    (lae_dir(repo) / "versions" / "v1").mkdir(parents=True)
    from lae.workflows import page
    assert page(repo.store(), WF)["versions"] == []
    repo.lae("workflows", "propose", WF)
    assert "Approved version 1" in repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION)
    for name in ("workflow.md", "SKILL.md"):
        (lae_dir(repo) / "versions" / "v2").mkdir(exist_ok=True)
        (lae_dir(repo) / "versions" / "v2" / name).write_bytes((lae_dir(repo) / "versions" / "v1" / name).read_bytes())
    log = new_log(repo, "Released 1.2")
    assert "has no approved version 2" in repo.lae("log", "set", log, "--workflow", f"{WF}@v2", ok=False)


# ----- keeping it true (§5, §6) -----

def test_a_hand_edit_is_reported_never_overwritten_and_can_become_the_next_draft(repo):
    """Approving over a hand-edited copy would silently lose someone's edit."""
    approved(repo)
    copy = repo.root / f".claude/skills/{WF}/SKILL.md"
    edited = copy.read_text(encoding="utf-8").replace("Clear the build cache first", "Clear the build and image caches first")
    copy.write_text(edited, encoding="utf-8")
    status = repo.lae("workflows", "status")
    assert "Changed outside LAE" in status and f".claude/skills/{WF}/SKILL.md" in status
    write_workflow(repo, skill=GOOD.replace("Clear the build cache", "Wipe the build cache"))
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION)
    assert "isn't a copy LAE installed" in repo.lae("workflows", "install", WF, "2", "--by", "owner", *SESSION, ok=False)
    assert copy.read_text(encoding="utf-8") == edited, "the edit is never overwritten"
    write_workflow(repo)  # the agent puts its draft back to the installed version, as take-edit asks
    repo.lae("workflows", "take-edit", WF)
    assert (lae_dir(repo) / "SKILL.md").read_text(encoding="utf-8") == edited
    revised = edited.replace("Clear the build and image caches first", "Wipe the build and image caches first")
    write_workflow(repo, skill=revised)  # and makes its change again, on top of the edit
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION)
    repo.lae("workflows", "install", WF, "3", "--by", "owner", *SESSION)
    assert copy.read_text(encoding="utf-8") == revised, "an edit taken into the draft may be replaced by what's approved"
    assert (repo.root / f".agents/skills/{WF}/SKILL.md").read_text(encoding="utf-8") == revised
    assert "nothing to fix" in repo.lae("workflows", "status")


def test_status_reports_a_missing_copy_a_stray_policy_file_and_the_index(repo):
    """A missing copy or index line means some coding app no longer sees the workflow."""
    approved(repo)
    (repo.root / f".agents/skills/{WF}/SKILL.md").unlink()
    repo.write(f".agents/skills/{WF}/agents/openai.yaml", "policy:\n  allow_implicit_invocation: false\n")
    agents = repo.root / "AGENTS.md"
    agents.write_text(agents.read_text(encoding="utf-8").replace("Put a new version live: use", "Put a version live: use"), encoding="utf-8")
    out = repo.lae("workflows", "status")
    assert "Copies differ" in out and "missing" in out and "unexpected" in out
    assert "Index line missing in AGENTS.md" in out and "index line for a workflow that's gone" in out


def test_a_windows_checkout_s_line_endings_are_not_an_edit(repo):
    """Git for Windows checks the copies out with CRLF line endings: that must not read as Changed outside LAE, or
    block the next approval as someone's edit."""
    approved(repo)
    for rel in (f".agents/skills/{WF}/SKILL.md", f".claude/skills/{WF}/SKILL.md"):
        path = repo.root / rel
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    assert "nothing to fix" in repo.lae("workflows", "status")
    write_workflow(repo, skill=GOOD.replace("Clear the build cache", "Wipe the build cache"))
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION)
    repo.lae("workflows", "install", WF, "2", "--by", "owner", *SESSION)


def test_status_says_when_a_command_it_names_is_gone(repo):
    """Instructions naming a file that's gone send the agent down a dead end."""
    approved(repo)
    (repo.root / "README.md").unlink()
    assert "May be out of date" in repo.lae("workflows", "status")


def test_a_recorded_use_is_cited_and_counted_never_called_unused(repo):
    """Uses aren't all known (skipped sessions, other computers), so the count is of recorded uses only."""
    approved(repo)
    log = new_log(repo, "Released 1.2")
    assert "has no approved version 3" in repo.lae("log", "set", log, "--workflow", f"{WF}@v3", ok=False)
    assert "Cite a workflow as" in repo.lae("log", "set", log, "--workflow", WF, ok=False)
    repo.lae("log", "set", log, "--workflow", f"{WF}@v1")
    from lae.workflows import overview, page
    row = overview(repo.store())["in_use"][0]
    assert row["uses"] == 1 and row["uses_words"] == "1 recorded use"
    assert page(repo.store(), WF)["activity"][0]["id"] == log
    listing = repo.lae("workflows")
    assert "1 recorded use" in listing and "unused" not in listing.lower()


def test_a_requested_workflow_without_a_verified_run_says_so(repo):
    """A workflow nobody has run here yet must not look proven; and only one the owner asked for says "Requested by
    you": offered, adopted and history-derived drafts showed it too."""
    repo.lae("workflows", "new", "Offered job", "--when", "You ask")
    repo.write(".agents/skills/brand-voice/SKILL.md", "---\nname: brand-voice\ndescription: x\n---\n")
    repo.git("add", ".agents")
    repo.git("commit", "-qm", "a skill by hand")
    repo.lae("workflows", "adopt", ".agents/skills/brand-voice")
    assert "Requested by you" not in repo.lae("workflows")
    new_workflow(repo, "--asked")
    from lae.workflows import find
    assert find(repo.store(), WF).meta["started"] == "asked" and find(repo.store(), "offered-job").meta["started"] == "offered"
    assert find(repo.store(), "brand-voice").meta["started"] == "adopted"
    assert repo.lae("workflows").count("Requested by you · not tried here yet") == 1
    log = deliver(repo)
    from lae.records import load
    doc = load(lae_dir(repo) / "workflow.md")
    doc.meta["evidence"] = [log]
    doc.save()
    from lae.workflows import overview
    assert next(r for r in overview(repo.store())["drafts"] if r["id"] == WF)["not_tried"] is False


def cite(repo, *logs: str) -> None:
    from lae.records import load
    doc = load(lae_dir(repo) / "workflow.md")
    doc.meta["evidence"] = list(logs)
    doc.save()


def test_a_workflow_nobody_asked_for_is_proposed_only_after_a_run_that_worked_here(repo):
    """Gate review: a workflow citing no run, `learned_from: General practice for backups`, passed check and propose,
    and the owner read "Learned from" as fact. An offer needs one run that verifiably worked here (workflows.md §2);
    without one it says *Not tried here yet*, and only the owner's request puts it in front of them."""
    repo.lae("workflows", "new", "Put a new version live", "--when", "You ask to release", "--skill", WF)
    write_workflow(repo)
    assert "Not tried here yet" in repo.lae("workflows")
    assert "no run that worked here" in repo.lae("workflows", "propose", WF, ok=False)
    unchecked = new_log(repo, "Released the site", outcome="done")
    cite(repo, unchecked)
    assert "no run that worked here" in repo.lae("workflows", "propose", WF, ok=False), "a run nothing checked"
    from lae.workflows import find
    assert find(repo.store(), WF).status == "draft" and not find(repo.store(), WF).meta.get("proposed")
    cite(repo, deliver(repo))
    assert "Not tried here yet" not in repo.lae("workflows")
    repo.lae("workflows", "propose", WF)
    assert find(repo.store(), WF).status == "proposed"


def test_a_workflow_the_owner_asked_for_is_proposed_untried_and_says_so(repo):
    new_workflow(repo)
    repo.lae("workflows", "propose", WF, "--asked")
    assert "Requested by you · not tried here yet" in repo.lae("workflows")


@pytest.mark.parametrize("title, same_runs", [("Put the new version live again", False),
                                              ("Release the site to the hosting service", True)])
def test_a_declined_job_is_not_started_again_under_a_new_title(repo, title, same_runs):
    """Gate review: after the owner declined a workflow, the same job started again under a new title from the same
    log entry was accepted, so the owner's no held only for the same id."""
    log = deliver(repo)
    new_workflow(repo, "--from", log)
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "decline", WF, "--by", "owner", *SESSION)
    again = ["workflows", "new", title, "--when", "You ask to release", "--skill", "ship-it",
             *(["--from", log] if same_runs else [])]
    out = repo.lae(*again, ok=False)
    assert "The owner declined" in out and "--asked" in out
    assert not (repo.root / ".lae/workflows/ship-it").exists()
    repo.lae(*again, "--asked")
    assert (repo.root / ".lae/workflows/ship-it").is_dir()


def test_a_different_job_after_a_decline_starts_as_usual(repo):
    new_workflow(repo)
    repo.lae("workflows", "propose", WF, "--asked")
    repo.lae("workflows", "decline", WF, "--by", "owner", *SESSION)
    repo.lae("workflows", "new", "Send the weekly order summary", "--when", "You ask for the summary")


def test_retire_removes_the_copies_and_index_and_keeps_the_record(repo):
    """A retired workflow left installed would still be used; its history must stay."""
    approved(repo, on_request=True)
    repo.lae("workflows", "retire", WF, "--why", "We stopped hosting the site ourselves", "--by", "owner", *SESSION)
    assert not (repo.root / ".claude" / "skills" / WF).exists() and not (repo.root / ".agents" / "skills" / WF).exists()
    assert "This project's workflows" not in repo.git("show", "HEAD:AGENTS.md")
    assert (lae_dir(repo) / "versions" / "v1" / "SKILL.md").is_file()
    from lae.workflows import find
    wf = find(repo.store(), WF)
    assert wf.status == "retired" and wf.meta["retired"]["why"] == "We stopped hosting the site ourselves"
    assert f"LAE-Workflow: {WF}@v1" in repo.git("log", "-1", "--format=%B")


def test_decline_closes_a_new_workflow_and_not_now_sets_one_aside(repo):
    """A declined or set-aside proposal kept waiting would take one of the owner's three slots."""
    new_workflow(repo)
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "not-now", WF)
    from lae.workflows import find, overview
    assert find(repo.store(), WF).status == "draft" and not overview(repo.store())["waiting"]
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "decline", WF, "--by", "owner", *SESSION)
    assert find(repo.store(), WF).status == "declined"
    assert overview(repo.store())["declined"][0]["id"] == WF


def test_a_declined_workflow_is_proposed_again_only_when_the_owner_asks(repo):
    """Propose accepted a declined workflow at once, so the owner's no held only as long as the agent remembered it."""
    new_workflow(repo)
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "decline", WF, "--by", "owner", *SESSION)
    assert "The owner declined this workflow" in repo.lae("workflows", "propose", WF, ok=False)
    from lae.workflows import find
    assert find(repo.store(), WF).status == "declined"
    repo.lae("workflows", "propose", WF, "--asked")
    assert find(repo.store(), WF).status == "proposed"


def test_take_edit_never_replaces_a_draft_with_changes_of_its_own(repo):
    """The agent's unproposed revision was overwritten by the hand edit and then committed: lost for good."""
    approved(repo)
    write_workflow(repo, skill=GOOD.replace("Clear the build cache", "Wipe the build cache"))
    copy = repo.root / f".claude/skills/{WF}/SKILL.md"
    copy.write_text(copy.read_text(encoding="utf-8").replace("Clear the build cache first", "Clear both caches first"),
                    encoding="utf-8")
    assert "has changes of its own" in repo.lae("workflows", "take-edit", WF, ok=False)
    assert "Wipe the build cache" in (lae_dir(repo) / "SKILL.md").read_text(encoding="utf-8")


def test_declining_a_change_keeps_the_version_in_use(repo):
    """Declining a revision must not leave the declined text as the draft or uninstall the version in use."""
    approved(repo)
    write_workflow(repo, skill=GOOD.replace("Clear the build cache", "Wipe the build cache"))
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "decline", WF, "--by", "owner", *SESSION)
    from lae.workflows import find
    wf = find(repo.store(), WF)
    assert wf.status == "in-use" and "Clear the build cache" in wf.skill_text() and not wf.meta.get("proposed")


def test_declining_a_revision_keeps_draft_edits_made_after_it_and_says_a_copy_differs(repo):
    """Decline put the draft back to the version in use byte for byte, losing a sentence written after the proposal,
    while the hand-edited copy the revision came from still held the declined wording, and nobody was told."""
    approved(repo)
    copy = repo.root / f".claude/skills/{WF}/SKILL.md"
    copy.write_text(GOOD.replace("Clear the build cache first", "Clear both caches first"), encoding="utf-8")
    repo.lae("workflows", "take-edit", WF)
    repo.lae("workflows", "propose", WF)
    from lae.workflows import Seen, decline, find, fingerprints, page
    shown = Seen(**page(repo.store(), WF)["binding"])
    draft = lae_dir(repo) / "SKILL.md"
    later = draft.read_text(encoding="utf-8").replace("## Check\n", "## Check\nRun the smoke test too.\n")
    draft.write_text(later, encoding="utf-8")
    from lae.paths import LaeError
    from lae.statements import Said
    with pytest.raises(LaeError, match="changed since you opened it"):
        decline(repo.store(), WF, Said(by="owner", via="app"), shown)
    assert find(repo.store(), WF).meta.get("proposed"), "a refused decline leaves the proposal waiting"
    out = repo.lae("workflows", "decline", WF, "--by", "owner", *SESSION)
    wf = find(repo.store(), WF)
    assert draft.read_text(encoding="utf-8") == later and not wf.meta.get("proposed") and wf.status == "in-use"
    assert wf.installed()["version"] == 1 and fingerprints(wf)["skill"] != wf.installed()["sha256"]
    assert f".claude/skills/{WF}/SKILL.md" in out and "differs from the version in use" in out
    assert page(repo.store(), WF)["changed_outside"]


def test_declining_an_untouched_revision_still_goes_back_to_the_version_in_use(repo):
    """The draft of a revision declined as proposed returns to the installed version, as before."""
    approved(repo)
    write_workflow(repo, skill=GOOD.replace("Clear the build cache", "Wipe the build cache"))
    repo.lae("workflows", "propose", WF)
    from lae.workflows import Seen, decline, find, page
    from lae.statements import Said
    decline(repo.store(), WF, Said(by="owner", via="app"), Seen(**page(repo.store(), WF)["binding"]))
    assert find(repo.store(), WF).skill_text() == GOOD


def test_disputing_the_only_approval_removes_the_installed_copies(repo):
    """An approval the owner says they never gave must not keep steering agents."""
    approved(repo)
    from lae.statements import dispute, unacknowledged
    log = new_log(repo, "Released 1.2")
    repo.lae("log", "set", log, "--workflow", f"{WF}@v1")
    st = next(a for a in unacknowledged(repo.store()) if a["kind"] == "workflow-approve")
    dispute(repo.store(), st["id"])
    assert not (repo.root / ".claude" / "skills" / WF).exists()
    assert "This project's workflows" not in repo.git("show", "HEAD:AGENTS.md")
    from lae.workflows import find
    wf = find(repo.store(), WF)
    assert wf.installed() is None and wf.approvals()[0]["withdrawn"]
    inbox = [d for d in repo.store().inbox if d.meta.get("request") == "wrong-statement"]
    assert inbox and log in "\n".join(inbox[-1].lines), "the agent hears which recorded uses came in between"
    assert "Approval taken back" in repo.lae("workflows"), "the CLI said Being written while the app said this"


def test_the_list_shows_a_workflow_with_a_version_waiting_once(repo):
    """Gate review: a workflow in use with version 2 waiting was listed under both Waiting for you and In use."""
    approved(repo)
    write_workflow(repo, skill=GOOD.replace("Clear the build cache", "Wipe the build cache"))
    repo.lae("workflows", "propose", WF)
    rows = [line for line in repo.lae("workflows").splitlines() if line.strip().startswith(WF)]
    assert len(rows) == 1 and "version 2 waiting for you" in rows[0], rows


def test_status_stops_suggesting_take_edit_once_the_edit_is_the_draft(repo):
    """Gate review: after `take-edit`, `lae workflows status` still told the agent to run `take-edit`."""
    approved(repo)
    copy = repo.root / f".claude/skills/{WF}/SKILL.md"
    copy.write_text(copy.read_text(encoding="utf-8").replace("Clear the build cache", "Wipe the build cache"), encoding="utf-8")
    assert "take-edit" in repo.lae("workflows", "status")
    repo.lae("workflows", "take-edit", WF)
    status = repo.lae("workflows", "status")
    assert "take-edit" not in status and f"lae workflows propose {WF}" in status
    repo.lae("workflows", "propose", WF)
    assert "waiting for the owner" in repo.lae("workflows", "status")


def test_disputing_a_later_approval_puts_the_earlier_version_back_and_keeps_a_hand_edit(repo):
    """The version approved before stays the owner's; a hand edit is never thrown away."""
    approved(repo)
    write_workflow(repo, skill=GOOD.replace("Clear the build cache", "Wipe the build cache"))
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "approve", WF, "--by", "owner", "--via", "chat", "--session", "claude-code:s2", "--quote", "yes v2")
    repo.lae("workflows", "install", WF, "2", "--by", "owner", *SESSION)
    edited = repo.root / f".claude/skills/{WF}/SKILL.md"
    edited.write_text(edited.read_text(encoding="utf-8") + "\nMy own note.\n", encoding="utf-8")
    from lae.statements import dispute, unacknowledged
    st = next(a for a in unacknowledged(repo.store()) if a["kind"] == "workflow-approve" and a["ref"] == f"{WF}@v2")
    dispute(repo.store(), st["id"])
    v1 = (lae_dir(repo) / "versions" / "v1" / "SKILL.md").read_text(encoding="utf-8")
    assert (repo.root / f".agents/skills/{WF}/SKILL.md").read_text(encoding="utf-8") == v1
    assert "My own note." in edited.read_text(encoding="utf-8"), "a hand edit is kept"
    from lae.workflows import find
    assert find(repo.store(), WF).installed()["version"] == 1


def test_init_rebuilds_the_index_and_remove_block_leaves_installed_workflows(repo):
    """`lae update` (through init) must restore a lost index line; removing the block must not uninstall workflows."""
    approved(repo)
    agents = repo.root / "AGENTS.md"
    agents.write_text(agents.read_text(encoding="utf-8").replace(f"  - Put a new version live: use the project's `{WF}` workflow.\n", ""),
                      encoding="utf-8")
    repo.lae("init")
    assert f"`{WF}` workflow." in agents.read_text(encoding="utf-8")
    repo.lae("init", "--remove-block")
    assert "workflow" not in agents.read_text(encoding="utf-8") if agents.exists() else True
    assert (repo.root / ".claude" / "skills" / WF / "SKILL.md").is_file()


def test_without_workflows_the_block_has_no_index(repo):
    """A project without workflows keeps exactly the block it had."""
    from lae.init import instruction_block
    assert "This project's workflows" not in (repo.root / "AGENTS.md").read_text(encoding="utf-8")
    assert instruction_block() == instruction_block(workflows=())


def test_lae_check_runs_the_workflow_rules_and_guards_approved_versions(repo):
    """An edited approved version would make the record say the owner approved text they never saw."""
    new_workflow(repo)
    write_workflow(repo, skill=GOOD.replace("Use when", "Handy if"))
    assert "then `Use when …`" in repo.lae("check", ok=False)
    write_workflow(repo)
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION)
    repo.lae("check")
    frozen = lae_dir(repo) / "versions" / "v1" / "SKILL.md"
    frozen.write_text(frozen.read_text(encoding="utf-8") + "\nchanged\n", encoding="utf-8")
    assert "an approved version was edited" in repo.lae("check", ok=False)


# ----- skills LAE doesn't own (§7) -----

def test_inventory_names_where_each_other_skill_came_from(repo):
    """Only a hand-written or app-made skill can be adopted; a package-managed one must be recognised."""
    repo.write(".claude/skills/run-tests/SKILL.md", "---\nname: run-tests\ndescription: made by the app\n---\n")
    repo.write(".agents/skills/brand-voice/SKILL.md", "---\nname: brand-voice\ndescription: by hand\n---\n")
    repo.write(".agents/skills/pdf/SKILL.md", "---\nname: pdf\ndescription: from a package\n---\n")
    repo.write("skills-lock.json", json.dumps({"skills": {"pdf": {"source": "example/skills"}}}))
    home = Path(os.environ["LAE_HOME"])
    (home / ".claude" / "skills" / "notes").mkdir(parents=True)
    (home / ".claude" / "skills" / "notes" / "SKILL.md").write_text("---\nname: notes\ndescription: mine\n---\n", encoding="utf-8")
    from lae.workflows import other_skills
    rows = {r["path"]: (r["scope"], r["origin"]) for r in other_skills(repo.store())}
    assert rows == {".claude/skills/run-tests": ("project", "app-made"), ".agents/skills/brand-voice": ("project", "hand-written"),
                    ".agents/skills/pdf": ("project", "package-managed"), "~/.claude/skills/notes": ("personal", "hand-written")}
    assert ".agents/skills/brand-voice" in repo.lae("workflows")


def test_lae_s_own_skills_are_never_listed_as_the_project_s_other_skills(repo):
    """LAE's skills installed in the project's folders (not only the person's) were listed as "Your other skills ·
    hand-written", as if the owner had written them."""
    for folder in (".claude/skills", ".agents/skills"):
        for name in ("lae-init", "lae-record", "lae-workflows"):
            repo.write(f"{folder}/{name}/SKILL.md", f"---\nname: {name}\ndescription: LAE's own\n---\n")
    repo.write(".agents/skills/brand-voice/SKILL.md", "---\nname: brand-voice\ndescription: by hand\n---\n")
    from lae.workflows import other_skills
    assert [r["path"] for r in other_skills(repo.store())] == [".agents/skills/brand-voice"]
    listing = repo.lae("workflows")
    assert ".agents/skills/brand-voice" in listing and "lae-study" not in listing


def test_a_git_ignored_linked_skill_folder_is_package_managed(repo):
    """`npx skills` links each app's folder to one copy and git-ignores it; LAE must never offer to edit such a skill."""
    source = repo.root.parent / "store" / "pdf"
    source.mkdir(parents=True)
    (source / "SKILL.md").write_text("---\nname: pdf\ndescription: from a package\n---\n", encoding="utf-8")
    (repo.root / ".claude" / "skills").mkdir(parents=True)
    try:
        os.symlink(source, repo.root / ".claude" / "skills" / "pdf", target_is_directory=True)
    except OSError:
        pytest.skip("this computer can't make symbolic links")
    (repo.root / ".gitignore").write_text((repo.root / ".gitignore").read_text(encoding="utf-8") + ".claude/skills/pdf\n", encoding="utf-8")
    from lae.workflows import other_skills
    row = next(r for r in other_skills(repo.store()) if r["name"] == "pdf")
    assert row["origin"] == "package-managed" and row["ignored"]
    assert "separately named workflow" in repo.lae("workflows", "adopt", ".claude/skills/pdf", ok=False)


def test_adopt_makes_a_hand_written_skill_a_draft_and_refuses_a_package_managed_one(repo):
    """Editing a package-managed skill would be overwritten by its next update."""
    text = "---\nname: brand-voice\ndescription: Write in the brand's voice. Use when writing copy. Don't use for code.\n---\n# Voice\n"
    repo.write(".agents/skills/brand-voice/SKILL.md", text)
    repo.write(".agents/skills/pdf/SKILL.md", "---\nname: pdf\ndescription: x\n---\n")
    repo.write("skills-lock.json", json.dumps({"skills": {"pdf": {}}}))
    assert "separately named workflow" in repo.lae("workflows", "adopt", ".agents/skills/pdf", ok=False)
    repo.lae("workflows", "adopt", ".agents/skills/brand-voice")
    draft = repo.root / ".lae" / "workflows" / "brand-voice"
    assert (draft / "SKILL.md").read_text(encoding="utf-8") == text
    assert (repo.root / ".agents/skills/brand-voice/SKILL.md").read_text(encoding="utf-8") == text, "the original stays"
    from lae.workflows import check
    assert not any("Another skill named" in e for e in check(repo.store(), "brand-voice")[0]), "its own source isn't a collision"


def test_map_and_coverage_count_lae_installed_copies_as_lae_work(repo):
    """LAE's own install showed as a change made outside LAE and as files on no part of the map."""
    approved(repo)
    repo.write(".claude/skills/brand-voice/SKILL.md", "---\nname: brand-voice\ndescription: by hand\n---\n")
    repo.write(".agents/skills/pdf/SKILL.md", "---\nname: pdf\ndescription: from a package\n---\n")
    (repo.root / ".gitignore").write_text((repo.root / ".gitignore").read_text(encoding="utf-8") + ".agents/skills/pdf/\n", encoding="utf-8")
    repo.git("add", ".gitignore", ".claude/skills/brand-voice")
    repo.git("add", "-f", ".agents/skills/pdf")
    repo.git("commit", "-qm", "skills by hand")
    from lae.coverage import report
    from lae.mapping import coverage
    unmapped = coverage(repo.store())
    assert ".claude/skills/brand-voice/SKILL.md" in unmapped, "a committed skill someone wrote is the project's work"
    assert not [f for f in unmapped if WF in f or f.startswith(".agents/skills/pdf/")]
    outside = [c.subject for c in report(repo.store())["commits"]["not_written_up"]]
    assert outside == ["skills by hand"], outside


def test_survey_and_work_outside_lae_count_workflow_commits_as_lae_s_own(repo):
    """Adoption's survey counted LAE's install commit as the project's history, and `lae history outside` listed it as
    work to write up."""
    from lae.adopt import outside, survey
    from lae.paths import Project
    before = survey(Project(repo.root))["commits"]
    approved(repo)
    assert survey(Project(repo.root))["commits"] == before
    assert not [c.subject for c in outside(repo.root) if c.trailers("LAE-Workflow")]
    repo.write("shop/orders.py", "x = 1\n")
    repo.git("add", "shop/orders.py")
    repo.git("commit", "-qm", f"Sneaky\n\nLAE-Workflow: {WF}@v9")
    assert "Sneaky" in [c.subject for c in outside(repo.root)], "the trailer alone doesn't make code LAE's work"


@pytest.mark.parametrize("folder, apps", [
    (".claude/skills", "Claude Code and Cursor read that folder: Claude Code uses yours instead"),
    (".agents/skills", "Codex and Cursor read that folder: they may use yours instead"),
    (".gemini/config/skills", "Antigravity reads that folder: it may use yours instead")])
def test_doctor_names_a_personal_skill_that_hides_an_installed_workflow_and_the_apps_it_affects(repo, folder, apps):
    """On another computer, a personal skill with the workflow's name wins in Claude Code: the workflow is never used
    there, and nothing said so. A skill in Codex's folder was blamed on Claude Code, which never reads it."""
    approved(repo)
    assert WF not in repo.lae("doctor")
    personal = Path(os.environ["LAE_HOME"]) / folder / WF
    personal.mkdir(parents=True)
    (personal / "SKILL.md").write_text("---\nname: release-the-site\ndescription: mine\n---\n", encoding="utf-8")
    from lae.workflows import personal_collisions
    [problem] = personal_collisions(repo.store())
    assert f"~/{folder}/{WF}" in problem and "same name" in problem and apps in problem
    assert ("Claude Code" in problem) == (folder == ".claude/skills")
    assert problem in " ".join(repo.lae("doctor", ok=False).split())


def test_doctor_host_checks_the_workflow_copies_each_coding_app_reads(repo):
    """`lae doctor --host` must say when a coding app can't see one of the project's workflows."""
    from lae.setup import capability

    def row(host):
        rows, fixes = capability(repo.root, host)
        return next(r for r in rows if "workflow" in r[1]), fixes
    approved(repo, on_request=True)
    for host in ("claude-code", "codex", "cursor", "antigravity"):
        assert row(host)[0][0] == "pass", host
    (repo.root / f".agents/skills/{WF}/agents/openai.yaml").unlink()
    (state, what), fixes = row("codex")
    assert state == "FAIL" and f".agents/skills/{WF}/agents/openai.yaml" in " ".join(fixes)
    assert row("claude-code")[0][0] == "pass" and row("antigravity")[0][0] == "pass"
    (repo.root / f".claude/skills/{WF}/SKILL.md").unlink()
    assert row("claude-code")[0][0] == "FAIL" and row("cursor")[0][0] == "pass", "Cursor reads either folder"


def test_the_check_up_includes_workflow_status():
    """An agent doing a check-up through lae-record never saw edits made outside LAE, stale workflows or index problems."""
    from importlib import resources
    text = (resources.files("lae") / "skills" / "lae-record" / "references" / "map.md").read_text(encoding="utf-8")
    assert "lae workflows status" in text.split("## Check-up", 1)[1]


def test_context_brings_matching_workflows_and_studies(repo):
    """Before touching a job, `lae context` must show the project's own way of doing it and why things are as they are:
    neither workflows nor studies were in it."""
    approved(repo)
    repo.lae("new", "study", "Which hosting service to release the site on", "--size", "light")
    out = repo.lae("context", "release")
    assert f"Workflow `{WF}`" in out and "in use, version 1" in out
    assert "Study STU-" in out and "Which hosting service" in out
    repo.lae("new", "study", "How to keep cake photos", "--size", "light", "--feature", "ORD")
    from lae.records import load
    study = next((repo.root / ".lae" / "studies").glob("how-to-keep*/study.md"))
    doc = load(study)
    doc.meta["requirements"] = ["ORD-2"]
    doc.save()
    assert "How to keep cake photos" in repo.lae("context", "ORD-2"), "a study is found by its requirement"
    assert "How to keep cake photos" in repo.lae("context", "order-a-cake"), "and by its feature"


def test_a_documented_procedure_starts_a_workflow_and_stays_as_it_is(repo):
    """Turning a procedure into a workflow must not change the procedure studies and log entries link to."""
    repo.lae("new", "flow", "Release steps", "--procedure")
    flow = repo.root / ".lae" / "map" / "flows" / "release-steps.md"
    flow.write_text(flow.read_text(encoding="utf-8").replace("## Steps\n", "## Steps\n" + STEPS), encoding="utf-8")
    before = flow.read_bytes()
    repo.lae("workflows", "new", "Put a new version live", "--when", "You ask to release", "--skill", WF,
             "--from-flow", "release-steps")
    from lae.records import load
    doc = load(lae_dir(repo) / "workflow.md")
    assert doc.meta["from_flow"] == "release-steps" and "back to 3" in doc.section("Steps")
    assert flow.read_bytes() == before
    repo.lae("new", "flow", "Someone books")
    assert "only a procedure becomes a workflow" in repo.lae("workflows", "new", "Booking", "--when", "x",
                                                             "--from-flow", "someone-books", ok=False)


def test_every_subcommand_says_what_it_does_and_reads_dont_take_the_write_lock(repo):
    """Agents read --help before a new command; reads must not wait behind the owner's clicks."""
    from lae.cli import build_parser
    from lae.paths import write_lock
    workflows = build_parser()._subparsers._group_actions[0].choices["workflows"]
    actions = workflows._subparsers._group_actions[0].choices
    assert set(actions) == {"list", "candidates", "check", "status", "new", "propose", "approve", "decline", "not-now",
                            "retire", "take-edit", "adopt", "install", "export"}
    for name, sub in actions.items():
        assert sub.description and sub.description.endswith(".") and sub.description.count(". ") == 0, name
    with write_lock(repo.store().p.local):
        repo.lae("workflows")
        repo.lae("workflows", "status")


# ----- noticing jobs in the history (§2) -----

def transcript(repo, sid: str, entries: list[dict], age_s: int = 7200) -> Path:
    from lae.sessions import encode
    folder = Path(os.environ["LAE_HOME"]) / ".claude" / "projects" / encode(repo.root)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{sid}.jsonl"
    path.write_text("".join(json.dumps(e) + "\n" for e in entries), encoding="utf-8")
    then = time.time() - age_s
    os.utime(path, (then, then))
    return path


def typed(text: str, when: datetime) -> dict:
    return {"type": "user", "userType": "external", "timestamp": when.isoformat(), "message": {"role": "user", "content": text}}


def ran(command: str, when: datetime, call: str, ok: bool = True) -> list[dict]:
    return [{"type": "assistant", "timestamp": when.isoformat(),
             "message": {"role": "assistant", "content": [{"type": "tool_use", "id": call, "name": "Bash", "input": {"command": command}}]}},
            {"type": "user", "timestamp": when.isoformat(),
             "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": call, "is_error": not ok, "content": "done"}]}}]


def release_session(repo, sid: str, when: datetime) -> None:
    transcript(repo, sid, [typed("please release the site", when), *ran("npm run build", when, f"{sid}-1"),
                           *ran("git push origin main", when, f"{sid}-2"), typed("thanks, looks good", when),
                           typed("now write the changelog", when)])


def enough_history(repo, sessions: int = 10, start: datetime | None = None) -> datetime:
    """Past the floor: sessions with commands, 30 owner messages and 50 commits, all readable."""
    repo.lae("adopt", "plan", "deep")
    for i in range(50):
        repo.git("commit", "-q", "--allow-empty", "-m", f"change {i}")
    start = start or datetime.now().astimezone() - timedelta(days=12)
    for i in range(sessions):
        release_session(repo, f"s{i:02d}", start + timedelta(days=i))
    return start


def test_candidates_says_not_enough_history_below_the_floor(repo):
    """Below the floor, mined jobs are noise; a new project gets its workflows from requests and offers."""
    release_session(repo, "only-one", datetime.now().astimezone() - timedelta(days=1))
    repo.lae("adopt", "plan", "deep")
    out = repo.lae("workflows", "candidates")
    assert out.startswith("Not enough history yet") and "1 of 10 sessions with commands" in out


OWNER_WORDS = re.compile(r"\b(please|release|site|thanks|looks|good|changelog|forgot|clear|cache|first|before|deploying)\b", re.I)


def correction_session(repo, sid: str, when: datetime, text: str = "no, you forgot to clear the cache first before deploying") -> None:
    transcript(repo, sid, [typed("please release the site", when), *ran("git push origin main", when, f"{sid}-1"),
                           typed(text, when + timedelta(minutes=5))])


def test_candidates_reports_recurring_jobs_with_pointers_not_quotes(repo):
    """The report must find recurring jobs and keep the owner's words out of local state: request and correction labels
    were words taken from the owner's messages ("release site", "before cache deploying")."""
    start = enough_history(repo)
    correction_session(repo, "c1", start + timedelta(hours=3))
    correction_session(repo, "c2", start + timedelta(days=1, hours=3))
    data = json.loads(repo.lae("workflows", "candidates", "--json"))
    assert data["enough"]
    kinds = {(c["kind"], c["label"]) for c in data["candidates"]}
    assert ("request", "") in kinds and ("routine", "git push") in kinds and ("correction", "") in kinds
    request = next(c for c in data["candidates"] if c["kind"] == "request")
    assert request["sessions"] == 12 and request["steps"] == ["npm run build", "git push"]
    assert all(set(e) <= {"session", "line", "commit"} for c in data["candidates"] for e in c["evidence"])
    saved = (repo.root / ".git" / "lae" / "workflow-candidates.json").read_text(encoding="utf-8")
    assert not OWNER_WORDS.search(saved), OWNER_WORDS.search(saved)
    assert not OWNER_WORDS.search(repo.lae("workflows", "candidates")), "nor does the printed report"
    assert "workflow-candidates" not in repo.git("ls-files")


def test_history_report_keys_are_the_same_on_every_run(repo):
    """A correction's key followed Python's set order, which changes with every process: a declined correction came back
    under a new key on the next run. Later corrections must not move it either."""
    import subprocess
    import sys
    start = enough_history(repo)
    correction_session(repo, "c1", start + timedelta(hours=3))
    correction_session(repo, "c2", start + timedelta(days=1, hours=3))

    def keys(seed: int) -> set[str]:
        out = subprocess.run([sys.executable, "-m", "lae", "workflows", "candidates", "--json"], cwd=repo.root,
                             env={**os.environ, "PYTHONHASHSEED": str(seed)}, capture_output=True, text=True, check=True)
        return {c["key"] for c in json.loads(out.stdout)["candidates"] if c["kind"] == "correction"}
    first = keys(1)
    assert len(first) == 1 and all(keys(seed) == first for seed in (2, 3, 4, 5))
    correction_session(repo, "c3", start + timedelta(days=2, hours=3),
                       "no, you forgot to clear the cache first before deploying again to the shop server")
    assert keys(6) == first


def test_the_classifier_keeps_only_what_the_owner_typed(repo, tmp_path):
    """Most user-role lines are injected by the app; counting them would invent requests the owner never made."""
    from lae.candidates import read_session
    now = datetime.now().astimezone()
    path = transcript(repo, "mixed", [
        typed("<system-reminder>Remember the rules.</system-reminder>please release the site", now),
        {**typed("Caveat: The messages below were generated by the user while running local commands.", now), "isMeta": True},
        {**typed("This session is being continued from a previous conversation that ran out of context.", now), "isCompactSummary": True},
        typed("<command-name>/deploy</command-name>\n<command-message>deploy</command-message>\n<command-args>prod</command-args>", now),
        typed("<local-command-stdout>Deployed</local-command-stdout>", now),
        typed("[Request interrupted by user]", now),
        {**typed("subagent prompt", now), "isSidechain": False, "promptSource": "agent"},
        *ran("ls", now, "c1"),
    ])
    s = read_session("claude-code", path, "claude-code:mixed")
    assert [t[1] for t in s.turns] == ["please release the site", "/deploy prod"]
    assert [c["command"] for c in s.commands] == ["ls"] and s.commands[0]["ok"] is True


def test_codex_sessions_count_what_was_typed_and_whether_commands_worked(tmp_path):
    """Codex repeats each typed message with its environment and instructions attached, and runs commands through a
    shell tool whose exit code is in its output: without reading both right, every turn and every failure is wrong."""
    from lae.candidates import read_session
    now = datetime.now().astimezone().isoformat()
    lines = [
        {"timestamp": now, "type": "session_meta", "payload": {"cwd": str(tmp_path), "originator": "codex_cli_rs"}},
        {"timestamp": now, "type": "response_item", "payload": {"type": "message", "role": "user", "content": [
            {"type": "input_text", "text": "<environment_context>\n<cwd>/x</cwd>\n</environment_context>"}]}},
        {"timestamp": now, "type": "response_item", "payload": {"type": "message", "role": "user", "content": [
            {"type": "input_text", "text": "please release the site"}]}},
        {"timestamp": now, "type": "event_msg", "payload": {"type": "user_message", "message": "please release the site"}},
        {"timestamp": now, "type": "response_item", "payload": {"type": "function_call", "name": "shell", "call_id": "c1",
                                                                "arguments": json.dumps({"command": ["bash", "-lc", "git push origin main"]})}},
        {"timestamp": now, "type": "response_item", "payload": {"type": "function_call_output", "call_id": "c1",
                                                                "output": json.dumps({"output": "rejected", "metadata": {"exit_code": 1}})}},
    ]
    path = tmp_path / "rollout.jsonl"
    path.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
    s = read_session("codex", path, "codex:abc")
    assert [t[1] for t in s.turns] == ["please release the site"]
    assert s.commands == [{"line": 5, "command": "git push origin main", "time": s.commands[0]["time"], "ok": False}]
    assert not s.unclear and not s.cut_off


def test_a_paused_recording_period_is_never_read(repo, monkeypatch):
    """Reading a paused period would undo the owner's choice to stop recording."""
    now = datetime.now().astimezone()
    start = enough_history(repo, sessions=11)
    monkeypatch.setenv("GIT_COMMITTER_DATE", (now - timedelta(days=30)).isoformat())
    repo.lae("recording", "pause")
    monkeypatch.setenv("GIT_COMMITTER_DATE", (start - timedelta(hours=1)).isoformat())
    repo.lae("recording", "resume")
    monkeypatch.delenv("GIT_COMMITTER_DATE")
    transcript(repo, "while-paused", [typed("please release the site", now - timedelta(days=20)),
                                      *ran("git push origin main", now - timedelta(days=20), "p1")])
    data = json.loads(repo.lae("workflows", "candidates", "--json"))
    assert data["left_out"].get("paused") == 1
    request = next(c for c in data["candidates"] if c["kind"] == "request")
    assert request["sessions"] == 11 and not any("while-paused" in e["session"] for e in request["evidence"])


def test_sessions_before_lae_joined_wait_for_an_adoption_plan(repo):
    """Sessions from before LAE joined are read only as far back as adoption read."""
    release_session(repo, "old", datetime.now().astimezone() - timedelta(days=3))
    old = time.time() - 30 * 86400
    path = next((Path(os.environ["LAE_HOME"]) / ".claude" / "projects").rglob("old.jsonl"))
    os.utime(path, (old, old))
    data = json.loads(repo.lae("workflows", "candidates", "--json"))
    assert data["left_out"] == {"before adoption": 1}


def test_a_declined_job_is_not_suggested_again_until_clearly_new_evidence(repo):
    """The owner said no; suggesting the same job again on the same evidence ignores them."""
    enough_history(repo)
    data = json.loads(repo.lae("workflows", "candidates", "--json"))
    job = next(c["key"] for c in data["candidates"] if c["kind"] == "request")
    new_workflow(repo, "--from", job)
    repo.lae("workflows", "propose", WF, "--asked")  # the sessions show no check passing
    repo.lae("workflows", "decline", WF, "--by", "owner", *SESSION)
    again = json.loads(repo.lae("workflows", "candidates", "--json"))
    assert job not in {c["key"] for c in again["candidates"]} and again["declined_hidden"] >= 1
    assert "declined" in repo.lae("workflows", "new", "Ship it", "--when", "You ask", "--from", job, ok=False)
    after = datetime.now().astimezone() + timedelta(minutes=5)
    for i in range(9):
        release_session(repo, f"more{i:02d}", after + timedelta(minutes=i))
    assert job not in {c["key"] for c in json.loads(repo.lae("workflows", "candidates", "--json"))["candidates"]}
    release_session(repo, "more09", after + timedelta(minutes=9))
    later = json.loads(repo.lae("workflows", "candidates", "--json"))
    back = next(c for c in later["candidates"] if c["key"] == job)
    assert back["sessions"] == 20 and back["new_evidence"]
    repo.lae("workflows", "new", "Ship it", "--when", "You ask", "--from", job)


def test_a_decline_is_remembered_without_a_saved_report_and_the_latest_counts(repo):
    """Declined after `--forget` (or past 90 days, or on another computer), the job was recorded with 0 sessions and came
    straight back as "clearly new evidence" on unchanged history. With two declines of one job, the one in the folder
    sorting last decided, not the latest."""
    enough_history(repo)
    job = next(c["key"] for c in json.loads(repo.lae("workflows", "candidates", "--json"))["candidates"]
               if c["kind"] == "request")
    repo.lae("workflows", "candidates", "--forget")
    for skill in ("a-release", "z-release"):
        repo.lae("workflows", "new", "Release", "--when", "You ask", "--skill", skill, "--from", job)
    repo.lae("workflows", "decline", "z-release", "--by", "owner", *SESSION)
    repo.lae("workflows", "decline", "a-release", "--by", "owner", *SESSION)
    from lae.workflows import find
    assert find(repo.store(), "a-release").meta["declined"][0]["jobs"][job]["sessions"] == 10
    z = find(repo.store(), "z-release")
    z.meta["declined"][0].update({"at": "2026-01-01T09:00:00+00:00", "jobs": {job: {"sessions": 2}}})
    z.doc.save()
    again = json.loads(repo.lae("workflows", "candidates", "--json"))
    assert job not in {c["key"] for c in again["candidates"]}


def test_a_declined_offer_keeps_its_jobs_out_of_the_history_report(repo):
    """An offer starts from the run that worked (`--from <LOG-ID>`), with no job key, so declining it never hid the job.
    The offer runs that job's own build command, so it is about the request and the routine those runs show."""
    enough_history(repo)
    log = new_log(repo, "Released the site", sessions=["claude-code:s03"])
    new_workflow(repo, "--from", log)
    write_workflow(repo, skill=broken(GOOD, "as `README.md` describes", "with `npm run build`"))
    repo.lae("workflows", "decline", WF, "--by", "owner", *SESSION)
    data = json.loads(repo.lae("workflows", "candidates", "--json"))
    assert not [c for c in data["candidates"] if c["kind"] in ("request", "routine")], data["candidates"]
    assert data["declined_hidden"] >= 2


SUMMARY_SKILL = """---
name: send-weekly-summary
description: Send the weekly order summary to the bakery. Use when the owner asks for the weekly summary. Don't use for a single order.
metadata:
  lae-id: send-weekly-summary
---
# Send the weekly order summary

## When this applies
The owner asks for the weekly summary.

## Steps
1. Make the summary with `python3 scripts/summary.py`.
2. Stop and ask the owner to check it, then send it with `mail-merge send` and save it with `git push origin main`.

## Check
The bakery has the summary.

## Watch out for
Nothing yet.

## When not to use this
A single order.
"""


def test_declining_an_offer_hides_only_the_job_it_was_about(repo):
    """A session holds several jobs. Declining an offer for one of them recorded every request and routine in its runs'
    sessions, so the project's release job vanished from the report on every computer and `--from` it was refused;
    while the offer was only a draft, the report said the release job was "already the workflow" of the summary."""
    start = enough_history(repo)
    when = start + timedelta(days=10, hours=1)
    transcript(repo, "w01", [typed("please release the site", when), *ran("npm run build", when, "w01-1"),
                             *ran("git push origin main", when, "w01-2"),
                             typed("send the weekly order summary", when + timedelta(minutes=10)),
                             *ran("python3 scripts/summary.py", when + timedelta(minutes=11), "w01-3"),
                             *ran("mail-merge send", when + timedelta(minutes=12), "w01-4"),
                             *ran("git push origin main", when + timedelta(minutes=13), "w01-5")])
    log = new_log(repo, "Sent the weekly order summary", sessions=["claude-code:w01"])
    repo.lae("workflows", "new", "Send the weekly order summary", "--when", "You ask for the weekly summary",
             "--skill", "send-weekly-summary", "--from", log)
    (repo.root / ".lae/workflows/send-weekly-summary/SKILL.md").write_text(SUMMARY_SKILL, encoding="utf-8")
    data = json.loads(repo.lae("workflows", "candidates", "--json"))
    release = {c["key"]: c for c in data["candidates"] if c["kind"] in ("request", "routine")}
    assert {c["kind"] for c in release.values()} == {"request", "routine"}
    assert not [c["workflow"] for c in release.values() if c["workflow"]]
    repo.lae("workflows", "decline", "send-weekly-summary", "--by", "owner", *SESSION)
    from lae.workflows import find
    [summary_job] = find(repo.store(), "send-weekly-summary").meta["declined"][0]["jobs"]
    assert summary_job not in release
    again = json.loads(repo.lae("workflows", "candidates", "--json"))
    assert set(release) <= {c["key"] for c in again["candidates"]} and again["declined_hidden"] == 0
    request = next(key for key, c in release.items() if c["kind"] == "request")
    repo.lae("workflows", "new", "Release the site", "--when", "You ask to release", "--from", request)


def test_declining_an_offer_never_closes_the_test_and_push_routine_every_job_ends_with(repo):
    """Nearly every job ends with the project's tests and a push. An offer that ended that way counted as about the
    project's own `git push` routine and request: declining "Send the weekly order summary" hid both on every computer
    and refused `--from` them, and while the offer was a draft the report called them "already the workflow"."""
    start = enough_history(repo, sessions=0)
    for i in range(10):
        transcript(repo, f"p{i:02d}", [typed("push my changes", start + timedelta(days=i)),
                                       *ran("npm test", start + timedelta(days=i), f"p{i:02d}-1"),
                                       *ran("git push origin main", start + timedelta(days=i), f"p{i:02d}-2"),
                                       typed("thanks, looks good", start + timedelta(days=i)),
                                       typed("great", start + timedelta(days=i))])
    when = start + timedelta(days=10, hours=1)
    transcript(repo, "w01", [typed("send the weekly order summary", when), *ran("python3 scripts/summary.py", when, "w01-1"),
                             *ran("npm test", when, "w01-2"), *ran("mail-merge send", when, "w01-3"),
                             *ran("git push origin main", when, "w01-4")])
    log = new_log(repo, "Sent the weekly order summary", sessions=["claude-code:w01"])
    repo.lae("workflows", "new", "Send the weekly order summary", "--when", "You ask for the weekly summary",
             "--skill", "send-weekly-summary", "--from", log)
    (repo.root / ".lae/workflows/send-weekly-summary/SKILL.md").write_text(
        SUMMARY_SKILL.replace("then send it", "run `npm test`, then send it"), encoding="utf-8")
    shared = {c["key"]: c for c in json.loads(repo.lae("workflows", "candidates", "--json"))["candidates"]
              if c["kind"] in ("request", "routine")}
    assert {c["kind"] for c in shared.values()} == {"request", "routine"}
    assert not [c["workflow"] for c in shared.values() if c["workflow"]]
    repo.lae("workflows", "decline", "send-weekly-summary", "--by", "owner", *SESSION)
    again = json.loads(repo.lae("workflows", "candidates", "--json"))
    assert set(shared) <= {c["key"] for c in again["candidates"]} and again["declined_hidden"] == 0
    routine = next(key for key, c in shared.items() if c["kind"] == "routine")
    repo.lae("workflows", "new", "Push my changes", "--when", "You ask to push", "--from", routine)


@pytest.mark.parametrize("gone", ["after the decline", "before the decline"])
def test_a_declined_correction_stays_declined_when_its_earliest_correction_can_t_be_read(repo, gone):
    """A correction job is keyed by its earliest correction. Once that session was gone (deleted by the coding app, or
    not on this computer), the job came back under a new key as if the owner had never declined it. Gone before the
    decline, the workflow started from it lost the job, and the decline recorded its old key with no evidence."""
    start = enough_history(repo)
    correction_session(repo, "c1", start + timedelta(hours=3))
    correction_session(repo, "c2", start + timedelta(days=1, hours=3), "no, clear the cache first before deploying the site")
    correction_session(repo, "c3", start + timedelta(days=2, hours=3), "you forgot the cache again, clear it before deploying")
    [job] = [c["key"] for c in json.loads(repo.lae("workflows", "candidates", "--json"))["candidates"]
             if c["kind"] == "correction"]
    new_workflow(repo, "--from", job)
    earliest = next((Path(os.environ["LAE_HOME"]) / ".claude" / "projects").rglob("c1.jsonl"))
    if gone == "before the decline":
        earliest.unlink()
        [still] = [c for c in json.loads(repo.lae("workflows", "candidates", "--json"))["candidates"]
                   if c["kind"] == "correction"]
        assert (still["key"], still["workflow"], still["sessions"]) == (job, WF, 2)
    repo.lae("workflows", "decline", WF, "--by", "owner", *SESSION)
    if gone == "after the decline":
        earliest.unlink()
    again = json.loads(repo.lae("workflows", "candidates", "--json"))
    assert not [c for c in again["candidates"] if c["kind"] == "correction"], again["candidates"]
    assert again["declined_hidden"] >= 1
    assert "declined" in repo.lae("workflows", "new", "Clear the cache", "--when", "You deploy", "--from", job, ok=False)


def test_a_declined_co_change_job_comes_back_at_twice_the_commits(repo, monkeypatch):
    """Files that change together have no sessions, so a declined one compared 0 with 0 and never came back."""
    enough_history(repo)

    def together(n: int) -> None:
        for i in range(n):
            for name in ("prices", "menu", "cart", "tax"):
                repo.write(f"shop/{name}.py", f"version = {i}  # {time.time()}\n")
            repo.git("add", "shop")
            repo.git("commit", "-qm", f"prices {i}")
    together(4)
    for i in range(6):
        repo.write(f"notes/n{i}.txt", "x\n")
        repo.git("add", "notes")
        repo.git("commit", "-qm", f"note {i}")
    hub = next(c for c in json.loads(repo.lae("workflows", "candidates", "--json"))["candidates"]
               if c["kind"] == "co-change" and c["label"] == "shop/prices.py")
    new_workflow(repo, "--from", hub["key"])
    repo.lae("workflows", "decline", WF, "--by", "owner", *SESSION)
    assert hub["key"] not in {c["key"] for c in json.loads(repo.lae("workflows", "candidates", "--json"))["candidates"]}
    monkeypatch.setenv("GIT_COMMITTER_DATE", (datetime.now().astimezone() + timedelta(hours=1)).isoformat())
    together(4)
    back = next(c for c in json.loads(repo.lae("workflows", "candidates", "--json"))["candidates"] if c["key"] == hub["key"])
    assert back["runs"] == 8 and back["new_evidence"]


def test_a_job_already_in_the_instructions_is_marked_covered(repo):
    """A job already in AGENTS.md needs no workflow; the agent must see that."""
    enough_history(repo)
    agents = repo.root / "AGENTS.md"
    agents.write_text(agents.read_text(encoding="utf-8") + "\nTo release: `npm run build`, then `git push`.\n", encoding="utf-8")
    data = json.loads(repo.lae("workflows", "candidates", "--json"))
    routine = next(c for c in data["candidates"] if c["kind"] == "routine" and c["label"] == "git push")
    assert routine["covered_by"] == ["AGENTS.md"]


def test_the_report_is_kept_90_days_and_can_be_forgotten(repo):
    """History mined from transcripts must not linger on the computer."""
    enough_history(repo)
    repo.lae("workflows", "candidates")
    from lae.candidates import saved_report
    path = repo.root / ".git" / "lae" / "workflow-candidates.json"
    assert saved_report(repo.store())
    data = json.loads(path.read_text(encoding="utf-8"))
    data["generated"] = (datetime.now().astimezone() - timedelta(days=91)).isoformat(timespec="seconds")
    path.write_text(json.dumps(data), encoding="utf-8")
    assert saved_report(repo.store()) is None and not path.exists()
    repo.lae("workflows", "candidates")
    assert "Deleted the history report" in repo.lae("workflows", "candidates", "--forget") and not path.exists()


def test_an_expired_report_is_deleted_when_lae_lists_or_checks_workflows(repo):
    """Only a decline deleted an old report, so one nobody reran stayed on the computer for good."""
    path = repo.root / ".git" / "lae" / "workflow-candidates.json"
    old = (datetime.now().astimezone() - timedelta(days=91)).isoformat(timespec="seconds")
    for command in (["workflows"], ["workflows", "status"]):
        path.write_text(json.dumps({"generated": old, "candidates": []}), encoding="utf-8")
        repo.lae(*command)
        assert not path.exists(), command


def test_uninstalled_approval_has_exact_export_and_never_touches_existing_install(repo):
    from lae.statements import dispute, unacknowledged
    approved(repo)
    agents = repo.root / "AGENTS.md"
    copies = [repo.root / directory / WF / "SKILL.md" for directory in (".claude/skills", ".agents/skills")]
    before = {p: p.read_bytes() for p in (agents, *copies)}
    revised = GOOD.replace("Clear the build cache", "Empty the build cache")
    write_workflow(repo, skill=revised)
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION)
    rev = head(repo)
    assert json.loads(repo.lae("workflows", "export", WF, "2", "--json"))["skill"] == revised
    assert head(repo) == rev and all(p.read_bytes() == text for p, text in before.items())
    said = next(item for item in unacknowledged(repo.store()) if item["ref"] == f"{WF}@v2")
    dispute(repo.store(), said["id"])
    assert all(p.read_bytes() == text for p, text in before.items())
    assert "no standing approval" in repo.lae("workflows", "export", WF, "2", ok=False)


def test_disputed_install_keeps_approval_and_never_restores_uninstalled_intermediate(repo):
    from lae.statements import dispute, unacknowledged
    from lae.workflows import find
    approved(repo)
    for n in (2, 3, 4):
        write_workflow(repo, skill=GOOD.replace("Clear the build cache", f"Clear the build cache for revision {n}"))
        repo.lae("workflows", "propose", WF)
        repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION)
        if n > 2:
            repo.lae("workflows", "install", WF, str(n), "--by", "owner", *SESSION)
    for n, restored in ((3, 4), (4, 1)):
        said = next(item for item in unacknowledged(repo.store())
                    if item["kind"] == "workflow-install" and item["ref"] == f"{WF}@v{n}")
        dispute(repo.store(), said["id"])
        workflow = find(repo.store(), WF)
        assert workflow.installed()["version"] == restored
        assert n in workflow.approved_versions()
    assert GOOD == (repo.root / f".agents/skills/{WF}/SKILL.md").read_text(encoding="utf-8")


def test_install_and_export_reject_tampered_frozen_version_and_install_checks_the_person(repo):
    new_workflow(repo)
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION)
    assert "Only the owner installs" in repo.lae("workflows", "install", WF, "1",
                                                *add_person(repo, ["requirements"]), ok=False)
    frozen = lae_dir(repo) / "versions/v1/SKILL.md"
    frozen.write_bytes(frozen.read_bytes() + b"\nThis wasn't approved.\n")
    for action, args in [("export", []), ("install", ["--by", "owner", *SESSION])]:
        assert "Approved version 1 was edited" in repo.lae("workflows", action, WF, "1", *args, ok=False)
    assert not (repo.root / ".agents").exists()


def test_retiring_approved_only_workflow_does_not_change_other_files(repo):
    new_workflow(repo)
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION)
    repo.lae("workflows", "retire", WF, "--why", "No longer needed", "--by", "owner", *SESSION)
    assert not (repo.root / ".agents").exists() and not (repo.root / ".claude").exists()
    assert (lae_dir(repo) / "versions/v1/SKILL.md").is_file()
    assert all(p.startswith(".lae/") for p in repo.git("show", "--name-only", "--format=", "HEAD").split())


def test_disputed_install_removes_current_safe_copies_if_frozen_predecessor_cannot_be_restored(repo):
    from lae.statements import dispute, unacknowledged
    from lae.workflows import find
    approved(repo)
    write_workflow(repo, skill=GOOD.replace("Clear the build cache", "Clear the cache and warm it"))
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION)
    repo.lae("workflows", "install", WF, "2", "--by", "owner", *SESSION)
    old = lae_dir(repo) / "versions/v1/SKILL.md"
    old.write_bytes(old.read_bytes() + b"\nDo not restore this.\n")
    receipt = next(item for item in unacknowledged(repo.store()) if item["kind"] == "workflow-install" and item["ref"] == f"{WF}@v2")
    result = dispute(repo.store(), receipt["id"])
    assert "Version 1 was not restored" in result.block(receipt["id"]).get("effect")
    assert not find(repo.store(), WF).installed()
    assert not any((repo.root / directory / WF).exists() for directory in (".claude/skills", ".agents/skills"))
    assert WF not in "\n".join(line for line in (repo.root / "AGENTS.md").read_text().splitlines() if "workflow" in line)
