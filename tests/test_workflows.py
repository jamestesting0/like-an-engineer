"""Workflows (workflows.md): the record, the rules LAE checks, approval and install, upkeep, and the history report."""

from __future__ import annotations

import json
import os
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
    repo.lae("workflows", "new", "Put a new version live", "--when", "You ask to release or put the latest version live",
             "--skill", WF, *(["--on-request"] if on_request else []), *flags)
    write_workflow(repo, on_request=on_request)


def approved(repo, on_request: bool = False) -> None:
    new_workflow(repo, on_request=on_request)
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION)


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
])
def test_each_rule_in_section_3_is_checked(repo, skill, expected):
    """Each case breaks one rule of workflows.md §3; without the rule, the bad workflow would install."""
    new_workflow(repo)
    write_workflow(repo, skill=skill)
    assert any(expected in e for e in errors_of(repo)), errors_of(repo)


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
        repo.lae("workflows", "new", f"Job {i}", "--when", "You ask", "--skill", WF)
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


def test_approve_installs_two_copies_and_the_index_and_commits_only_lae_changes(repo):
    """Someone's unsaved edit to AGENTS.md and the agent's staged code stay as they were: the commit holds only the
    new copies, the records and the index line, built from the committed AGENTS.md."""
    new_workflow(repo)
    repo.lae("workflows", "propose", WF)
    agents = repo.root / "AGENTS.md"
    agents.write_text("# My notes, not saved yet\n\n" + agents.read_text(encoding="utf-8"), encoding="utf-8")
    repo.write("shop/orders.py", "x = 1\n")
    repo.git("add", "shop/orders.py")
    repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION)
    message = repo.git("log", "-1", "--format=%B")
    assert f"LAE-Workflow: {WF}@v1" in message
    files = set(repo.git("show", "--name-only", "--format=", "HEAD").split())
    assert {f".agents/skills/{WF}/SKILL.md", f".claude/skills/{WF}/SKILL.md", "AGENTS.md",
            f".lae/workflows/{WF}/versions/v1/SKILL.md", f".lae/workflows/{WF}/versions/v1/workflow.md"} <= files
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
    assert result["version"] == 1 and (repo.root / ".claude" / "skills" / WF / "SKILL.md").is_file()


def test_an_install_that_fails_halfway_leaves_nothing_installed(repo, monkeypatch):
    """A half-written install would leave copies the coding apps already read, without a commit or a record."""
    new_workflow(repo)
    repo.lae("workflows", "propose", WF)
    agents_before = (repo.root / "AGENTS.md").read_bytes()
    record_before = (lae_dir(repo) / "workflow.md").read_bytes()
    before = head(repo)
    from lae import gitops
    from lae.paths import LaeError

    def failing_commit(*_a, **_k):
        raise LaeError("simulated: the commit failed")
    monkeypatch.setattr(gitops, "commit_files", failing_commit)
    assert "simulated" in repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION, ok=False)
    assert head(repo) == before
    assert not (repo.root / ".claude").exists() and not (repo.root / ".agents").exists()
    assert not (lae_dir(repo) / "versions").exists()
    assert (repo.root / "AGENTS.md").read_bytes() == agents_before
    assert (lae_dir(repo) / "workflow.md").read_bytes() == record_before
    from lae.statements import unacknowledged
    assert not [a for a in unacknowledged(repo.store()) if a["kind"] == "workflow-approve"]


def test_files_that_disagree_with_the_commit_take_the_commit_back(repo, monkeypatch):
    """Installed is said only when the commit and the files on disk agree."""
    new_workflow(repo)
    repo.lae("workflows", "propose", WF)
    before = head(repo)
    from lae import workflows
    monkeypatch.setattr(workflows, "_agrees", lambda *_a: False)
    assert "nothing was installed" in repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION, ok=False)
    assert head(repo) == before and not (repo.root / ".claude").exists()
    assert repo.git("diff", "--cached", "--name-only").strip() == ""


def test_lae_never_writes_into_a_folder_git_ignores(repo):
    """A copy in an ignored folder would never reach another clone, yet the page would say Installed."""
    new_workflow(repo)
    repo.lae("workflows", "propose", WF)
    (repo.root / ".gitignore").write_text((repo.root / ".gitignore").read_text(encoding="utf-8") + ".claude/skills/\n", encoding="utf-8")
    assert "Git ignores" in repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION, ok=False)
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
    assert "isn't a copy LAE installed" in repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION, ok=False)
    assert copy.read_text(encoding="utf-8") == edited, "the edit is never overwritten"
    repo.lae("workflows", "take-edit", WF)
    assert (lae_dir(repo) / "SKILL.md").read_text(encoding="utf-8") == edited
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "approve", WF, "--by", "owner", *SESSION)
    assert (repo.root / f".agents/skills/{WF}/SKILL.md").read_text(encoding="utf-8") == edited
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
    """A workflow nobody has run here yet must not look proven."""
    new_workflow(repo)
    assert "Requested by you · not tried here yet" in repo.lae("workflows")
    log = deliver(repo)
    from lae.records import load
    doc = load(lae_dir(repo) / "workflow.md")
    doc.meta["evidence"] = [log]
    doc.save()
    from lae.workflows import overview
    assert overview(repo.store())["drafts"][0]["not_tried"] is False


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


def test_declining_a_change_keeps_the_version_in_use(repo):
    """Declining a revision must not leave the declined text as the draft or uninstall the version in use."""
    approved(repo)
    write_workflow(repo, skill=GOOD.replace("Clear the build cache", "Wipe the build cache"))
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "decline", WF, "--by", "owner", *SESSION)
    from lae.workflows import find
    wf = find(repo.store(), WF)
    assert wf.status == "in-use" and "Clear the build cache" in wf.skill_text() and not wf.meta.get("proposed")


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


def test_disputing_a_later_approval_puts_the_earlier_version_back_and_keeps_a_hand_edit(repo):
    """The version approved before stays the owner's; a hand edit is never thrown away."""
    approved(repo)
    write_workflow(repo, skill=GOOD.replace("Clear the build cache", "Wipe the build cache"))
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "approve", WF, "--by", "owner", "--via", "chat", "--session", "claude-code:s2", "--quote", "yes v2")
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
                            "retire", "take-edit", "adopt"}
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


def test_candidates_reports_recurring_jobs_with_pointers_not_quotes(repo):
    """The report must find recurring jobs and keep the owner's words out of local state."""
    enough_history(repo)
    data = json.loads(repo.lae("workflows", "candidates", "--json"))
    assert data["enough"]
    kinds = {(c["kind"], c["label"]) for c in data["candidates"]}
    assert ("request", "release site") in kinds and ("routine", "git push") in kinds
    request = next(c for c in data["candidates"] if c["label"] == "release site")
    assert request["sessions"] == 10 and request["steps"] == ["npm run build", "git push"]
    assert all(set(e) <= {"session", "line", "commit"} for c in data["candidates"] for e in c["evidence"])
    saved = (repo.root / ".git" / "lae" / "workflow-candidates.json").read_text(encoding="utf-8")
    assert "please release the site" not in saved, "the report keeps pointers, never the owner's words"
    assert "workflow-candidates" not in repo.git("ls-files")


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
    request = next(c for c in data["candidates"] if c["label"] == "release site")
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
    start = enough_history(repo)
    data = json.loads(repo.lae("workflows", "candidates", "--json"))
    job = next(c["key"] for c in data["candidates"] if c["label"] == "release site")
    new_workflow(repo, "--from", job)
    repo.lae("workflows", "propose", WF)
    repo.lae("workflows", "decline", WF, "--by", "owner", *SESSION)
    again = json.loads(repo.lae("workflows", "candidates", "--json"))
    assert job not in {c["key"] for c in again["candidates"]} and again["declined_hidden"] >= 1
    for i in range(10):
        release_session(repo, f"more{i:02d}", start + timedelta(days=i, hours=6))
    later = json.loads(repo.lae("workflows", "candidates", "--json"))
    back = next(c for c in later["candidates"] if c["key"] == job)
    assert back["sessions"] == 20 and back["new_evidence"]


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
