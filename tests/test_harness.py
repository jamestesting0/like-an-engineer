"""Hooks (harness.md §3) and setup / remove (§5): they never block the host, and remove leaves no trace."""

import re
import json
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import SESSION, new_log, write_code


def hook(root: Path, kind: str, payload, env=None, host: str = "claude-code") -> subprocess.CompletedProcess:
    data = payload if isinstance(payload, str) else json.dumps(payload)
    return subprocess.run([sys.executable, "-m", "lae", "hook", kind, "--host", host], cwd=root, input=data,
                          capture_output=True, text=True, env=env, timeout=20, encoding="utf-8")


def events(repo) -> list[dict]:
    path = repo.root / ".git" / "lae" / "sessions.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


@pytest.mark.parametrize("payload", ["not json", "", {"session_id": "s1"}])
def test_hooks_exit_zero_even_on_bad_input_or_outside_a_project(tmp_path, payload):
    for kind in ("session-start", "prompt", "session-end"):
        assert hook(tmp_path, kind, payload).returncode == 0


def test_session_start_prints_the_digest_and_queues_the_session(repo):
    result = hook(repo.root, "session-start", {"session_id": "s1", "cwd": str(repo.root), "source": "startup"})
    assert result.returncode == 0 and "LAE · Test shop" in result.stdout
    assert [e["event"] for e in events(repo)] == ["started"]


def test_paused_recording_writes_nothing_at_session_end(repo):
    repo.lae("recording", "pause")
    hook(repo.root, "session-end", {"session_id": "s1", "cwd": str(repo.root)})
    assert not any(e["event"] == "ended" for e in events(repo))


def test_a_crashed_session_is_reconciled_and_queued(repo):
    old = {"event": "started", "session_id": "crashed", "host": "claude-code", "time": "2026-01-01T09:00:00+01:00"}
    local = repo.root / ".git" / "lae"
    local.mkdir(exist_ok=True)
    (local / "sessions.jsonl").write_text(json.dumps(old) + "\n", encoding="utf-8")
    hook(repo.root, "session-start", {"session_id": "new", "cwd": str(repo.root)})
    ended = [e for e in events(repo) if e["event"] == "ended"]
    assert ended and ended[0]["session_id"] == "crashed" and ended[0]["unexpected"]
    assert "crashed" in repo.lae("session", "list", "--pending")


def test_the_next_session_is_told_what_a_cut_off_session_left_and_finishing_it_counts_as_its_work(repo):
    """Trial 2, S7: a session killed mid-task left an open log entry and changed code. The next session's digest
    named neither (only the host's own git summary led the agent there), and the session that finished the entry
    was then listed as never written up."""
    write_code(repo)
    log = new_log(repo, "Monday orders are refused", sessions=["claude-code:first"])
    first = {"event": "started", "session_id": "first", "host": "claude-code", "time": "2026-01-01T09:00:00+01:00"}
    (repo.root / ".git" / "lae").mkdir(exist_ok=True)
    (repo.root / ".git" / "lae" / "sessions.jsonl").write_text(json.dumps(first) + "\n", encoding="utf-8")
    digest = hook(repo.root, "session-start", {"session_id": "second", "cwd": str(repo.root)}).stdout
    unfinished = next(line for line in digest.splitlines() if line.startswith("Unfinished:"))
    assert log in unfinished and "shop/orders.py" in unfinished
    repo.lae("log", "set", log, "--summary", "Orders for a Monday are refused.")
    assert "claude-code:second" in repo.lae("show", log)
    assert "second" not in repo.lae("coverage")


def test_a_session_never_reads_itself_as_an_earlier_one_not_written_up(repo):
    """S19: every session's digest said "Not written up: 1 earlier session", and the agent told the owner so. It was
    the session itself: when the start hook runs, Claude Code hasn't written the transcript yet."""
    digest = hook(repo.root, "session-start", {"session_id": "new", "cwd": str(repo.root),
                                               "transcript_path": str(repo.root.parent / "not-yet-written.jsonl")}).stdout
    assert "LAE · Test shop" in digest and "Not written up" not in digest, digest


def test_prompt_hook_tells_the_agent_about_new_owner_actions_once(repo):
    from lae.statements import inbox_add
    inbox_add(repo.store(), "problem", "The order button is hidden", "owner", "ORD-1")
    first = hook(repo.root, "prompt", {"session_id": "s1", "cwd": str(repo.root)})
    second = hook(repo.root, "prompt", {"session_id": "s1", "cwd": str(repo.root)})
    assert "The order button is hidden" in first.stdout and second.stdout == ""


def transcript(path: Path, owner: str, reply: str) -> Path:
    """A Claude Code transcript of one turn: the owner's message, a tool call and its result, then the reply."""
    lines = [{"type": "user", "message": {"role": "user", "content": owner}},
             {"type": "assistant", "message": {"content": [{"type": "text", "text": "Looking."}, {"type": "tool_use", "name": "Bash", "input": {}}]}},
             {"type": "user", "message": {"content": [{"type": "tool_result", "content": "ok"}]}},
             {"type": "assistant", "message": {"content": [{"type": "text", "text": reply}]}}]
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    return path


@pytest.fixture
def legacy_repo(repo):
    from lae.store import DEFAULT_SETTINGS
    import yaml

    (repo.root / ".lae" / "lae.yaml").write_text(yaml.safe_dump(DEFAULT_SETTINGS, sort_keys=False), encoding="utf-8")
    return repo


def test_a_reply_with_words_the_owner_cant_act_on_goes_back_once(legacy_repo, tmp_path):
    """Three samples of owner-facing texts stalled at 17 of 20: replies showed record IDs, `lae open`, file names and
    "an API key" with no clicks, though the shared rules forbid each. The Stop hook sends such a reply back once."""
    reply = ("Two things need you. ORD-2 waits on a question: open the app (`lae open`) to answer it. "
             "The email code is in `shop/email.py`, and I need a Resend API key. "
             "The plan is on the Render dashboard; I noted it in the project brief.")
    t = transcript(tmp_path / "t.jsonl", "Can you set up the order email?", reply)
    out = hook(legacy_repo.root, "stop", {"session_id": "s1", "cwd": str(legacy_repo.root), "transcript_path": str(t)})
    decision = json.loads(out.stdout)
    assert decision["decision"] == "block", out.stdout
    for word in ("ORD-2", "`lae open`", "shop/email.py", "API key", "dashboard", "say: the project guide"):
        assert word in decision["reason"], (word, decision["reason"])
    # Answering the check, the agent stops again: that reply reaches the owner as it is.
    again = hook(legacy_repo.root, "stop", {"session_id": "s1", "cwd": str(legacy_repo.root), "transcript_path": str(t), "stop_hook_active": True})
    assert again.stdout == ""


@pytest.mark.parametrize("owner, reply", [
    ("Is the menu right now?", "Yes: the apple pie shows €3,50 again. Open http://127.0.0.1:8000/menu.html to see it."),
    ("What did you do for ORD-2? Do we need an API key?", "ORD-2 is built; yes, it needs an API key from Resend."),
])
def test_a_plain_reply_or_the_owners_own_words_pass_the_check(repo, tmp_path, owner, reply):
    t = transcript(tmp_path / "t.jsonl", owner, reply)
    assert hook(repo.root, "stop", {"session_id": "s1", "cwd": str(repo.root), "transcript_path": str(t)}).stdout == ""


def test_the_plain_words_check_can_be_turned_off_for_an_owner_who_reads_code(repo, tmp_path):
    settings = repo.root / ".lae" / "lae.yaml"
    settings.write_text(settings.read_text(encoding="utf-8") + "chat:\n  plain_words: false\n", encoding="utf-8")
    t = transcript(tmp_path / "t.jsonl", "Status?", "Saved in `shop/email.py` for ORD-2.")
    assert hook(repo.root, "stop", {"session_id": "s1", "cwd": str(repo.root), "transcript_path": str(t)}).stdout == ""


@pytest.mark.parametrize("command, refused", [
    ("git revert 8a683d2", True), ("git checkout -- shop/orders.py", True), ("git show HEAD:shop/admin.py > shop/admin.py", True),
    ("git stash", True), ("git commit --amend -m 'better'", True), ("git push --force", True),
    ("git status && git diff", False), ("git restore --staged shop/orders.py", False), ("git checkout -b pickup", False),
    ("lae undo LOG-261207-AB12", False)])
def test_git_by_hand_that_discards_work_is_refused_pointing_to_lae_undo(legacy_repo, command, refused):
    """S6 on the research codebase: asked to undo a change, the agent ran `git revert` by hand, which took the records
    and receipts with it; S12's agents restored files with git twice. The instruction block forbids it; now a hook does."""
    out = hook(legacy_repo.root, "pre-tool", {"session_id": "s1", "cwd": str(legacy_repo.root), "tool_name": "Bash",
                                       "tool_input": {"command": command}})
    if refused:
        decision = json.loads(out.stdout)["hookSpecificOutput"]
        assert decision["permissionDecision"] == "deny" and "lae undo" in decision["permissionDecisionReason"]
    else:
        assert out.stdout == ""


def test_lae_through_a_shell_variable_is_sent_back_and_the_digest_says_plain_lae(repo):
    """Gate B m11: agents kept LAE's full path in a shell variable (`LAE=…; $LAE status`), which the coding app's
    permission rule can't match, so the owner approved every call; the digest's full path invited it."""
    out = hook(repo.root, "pre-tool", {"session_id": "s1", "cwd": str(repo.root), "tool_name": "Bash",
                                       "tool_input": {"command": "LAE=/opt/venv/bin/lae; $LAE status"}})
    assert "call `lae` directly" in json.loads(out.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
    assert hook(repo.root, "pre-tool", {"session_id": "s1", "cwd": str(repo.root), "tool_name": "Bash",
                                        "tool_input": {"command": "LAE_HOME=../home lae status"}}).stdout == ""
    import shutil
    if shutil.which("lae"):
        assert "LAE command: lae" in repo.lae("digest")


@pytest.mark.parametrize("command, refused", [
    ("sed -i '' 's/Done/Built/' .lae/map/parts/orders.md", True),
    ("python3 - <<'EOF'\np='.lae/log/2026-12/LOG-1.md'\ns=open(p).read()\nopen(p,'w').write(s)\nEOF", True),
    ("echo '- works' >> .lae/features/order-a-cake/feature.md", True),
    ("cat .lae/project.md && grep -n ORD .lae/features/*/feature.md", False), ("lae map section orders Summary --file /tmp/s.md", False)])
def test_a_shell_script_that_writes_records_is_sent_back(legacy_repo, command, refused):
    """S0 and Gate B: agents rewrote map sections, log fields and statuses with sed and Python heredocs where LAE has a
    command (dozens of times across runs); a script can write a status or a statement nobody made."""
    out = hook(legacy_repo.root, "pre-tool", {"session_id": "s1", "cwd": str(legacy_repo.root), "tool_name": "Bash", "tool_input": {"command": command}})
    if refused:
        assert "records are changed with `lae` commands" in json.loads(out.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
    else:
        assert out.stdout == ""


def test_the_git_guard_can_be_turned_off_for_an_owner_who_works_with_git(legacy_repo):
    settings = legacy_repo.root / ".lae" / "lae.yaml"
    settings.write_text(settings.read_text(encoding="utf-8").replace("guard_git: true", "guard_git: false"), encoding="utf-8")
    assert "guard_git: false" in settings.read_text(encoding="utf-8")
    out = hook(legacy_repo.root, "pre-tool", {"session_id": "s1", "cwd": str(legacy_repo.root), "tool_name": "Bash", "tool_input": {"command": "git reset --hard"}})
    assert out.stdout == ""


@pytest.mark.parametrize(("config", "git_denied", "records_denied"), [
    ("workflow: {guard_git: false, guard_records: false}", False, False),
    ("workflow: {guard_git: false, guard_records: true}", False, True),
    ("workflow: {guard_git: true, guard_records: false}", True, False),
    ("workflow: {guard_git: false, other: 42}", False, False),  # legacy fallback
    ("workflow:\n  guard_git: no\n  other: 42", False, False),
    ("workflow: {guard_git: false, guard_records: null}", False, True),
    ("workflow: {guard_git: 'false', guard_records: false}", True, False),
    ("workflow: [false, false]", True, True),
    ("workflow: {guard_git: false", True, True),
    ("plugin: {guard_git: false, guard_records: false}", True, True),
])
def test_pre_tool_uses_typed_workflow_settings_for_each_guard(repo, config, git_denied, records_denied):
    (repo.root / ".lae" / "lae.yaml").write_text(config + "\n", encoding="utf-8")
    for command, expected in (("git stash push -- in-progress.txt", git_denied),
                              ("printf note > .lae/project.md", records_denied),
                              ("git status", False)):
        result = hook(repo.root, "pre-tool", {"tool_input": {"command": command}})
        assert result.returncode == 0
        output = json.loads(result.stdout)["hookSpecificOutput"] if result.stdout else {}
        assert (output.get("permissionDecision") == "deny") is expected, (config, command, result.stdout)


def test_a_problem_screenshot_reaches_the_agent(repo):
    """Trial 2: the owner reported a problem with a screenshot in the web app; the screenshot was saved, but neither
    the inbox, the digest nor the prompt hook named it, so the agent would fix it from the words alone."""
    import base64
    from lae.web.actions import run
    png = base64.b64encode(bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                                         "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"))
    run(repo.store(), {"action": "problem", "id": "ORD-1", "text": "The button is hidden", "image": "data:image/png;base64," + png.decode()})
    listed = repo.lae("inbox", "list")
    assert "with a screenshot: .lae/attachments/ORD-1-" in listed, listed
    item = json.loads(repo.lae("inbox", "list", "--json"))["items"][0]
    assert item["image"].startswith(".lae/attachments/ORD-1-") and (repo.root / item["image"]).is_file()
    assert "with a screenshot at .lae/attachments/" in hook(repo.root, "prompt", {"session_id": "s1", "cwd": str(repo.root)}).stdout


def test_a_session_cited_by_a_log_entry_counts_as_written_up(repo):
    from conftest import new_log
    local = repo.root / ".git" / "lae"
    local.mkdir(exist_ok=True)
    (local / "sessions.jsonl").write_text(json.dumps({"event": "ended", "session_id": "abc", "host": "claude-code",
                                                      "time": "2026-12-01T10:00:00+01:00"}) + "\n", encoding="utf-8")
    assert "abc" in repo.lae("session", "list", "--pending")
    new_log(repo, "Work from that session", sessions=["claude-code:abc"])
    assert "abc" not in repo.lae("session", "list", "--pending")


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    (h / ".claude").mkdir(parents=True)
    (h / ".codex").mkdir()
    monkeypatch.setenv("LAE_HOME", str(h))
    return h


def run_lae(*args: str) -> str:
    from lae.cli import main
    assert main(list(args)) == 0


def test_setup_then_remove_leaves_host_settings_byte_identical(home, capsys):
    settings = home / ".claude" / "settings.json"
    original = b'{\n  "theme": "dark",\n  "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo hi"}]}]}\n}\n'
    settings.write_bytes(original)
    run_lae("setup", "--host", "claude-code", "--allow-rule")
    data = json.loads(settings.read_text(encoding="utf-8"))
    assert {"SessionStart", "UserPromptSubmit", "SessionEnd", "Stop"} <= set(data["hooks"])
    assert (home / ".claude" / "skills" / "lae-record" / "SKILL.md").exists()
    run_lae("setup", "--remove")
    assert settings.read_bytes() == original
    assert not (home / ".claude" / "skills" / "lae-record").exists()


def test_remove_takes_away_the_skills_folder_setup_made_and_keeps_one_that_was_there(home, capsys):
    """Trial 2, S11: after remove, an empty `skills` folder that setup had created stayed in the host's folder."""
    import shutil
    (home / ".claude" / "settings.json").write_text("{}\n", encoding="utf-8")
    shutil.rmtree(home / ".claude" / "skills", ignore_errors=True)
    run_lae("setup", "--host", "claude-code")
    run_lae("setup", "--remove")
    assert not (home / ".claude" / "skills").exists()
    (home / ".claude" / "skills").mkdir()
    run_lae("setup", "--host", "claude-code")
    run_lae("setup", "--remove")
    assert (home / ".claude" / "skills").is_dir(), "a folder that was there before stays"


def test_remove_keeps_changes_someone_made_after_setup(home, capsys):
    settings = home / ".claude" / "settings.json"
    settings.write_text('{"theme": "dark"}\n', encoding="utf-8")
    run_lae("setup", "--host", "claude-code")
    data = json.loads(settings.read_text(encoding="utf-8"))
    data["model"] = "opus"
    settings.write_text(json.dumps(data), encoding="utf-8")
    run_lae("setup", "--remove")
    after = json.loads(settings.read_text(encoding="utf-8"))
    assert after.get("model") == "opus" and after.get("theme") == "dark"
    assert "lae" not in json.dumps(after.get("hooks", {}))


def test_setup_never_overwrites_a_skill_someone_edited(home, capsys):
    from lae.cli import main
    run_lae("setup", "--host", "codex")
    skill = home / ".agents" / "skills" / "lae-draft" / "SKILL.md"
    skill.write_text(skill.read_text(encoding="utf-8") + "\nMy own note.\n", encoding="utf-8")
    assert main(["setup", "--host", "codex"]) == 1
    assert "My own note." in skill.read_text(encoding="utf-8")


def test_installed_skills_point_at_commands_that_exist(repo):
    """Every `lae <command>` a skill or the working agreement tells the agent to run is a real command."""
    import re
    from importlib import resources
    from lae.cli import build_parser
    from lae.init import instruction_block
    commands = set(build_parser()._subparsers._group_actions[0].choices)
    texts = [p.read_text(encoding="utf-8") for p in Path(str(resources.files("lae") / "skills")).rglob("*.md")]
    texts.append(instruction_block("lae"))
    texts.append((Path(__file__).parents[1] / "INSTALL.md").read_text(encoding="utf-8"))
    used = {m for t in texts for m in re.findall(r"`lae ([a-z][a-z-]*)", t)}
    assert used and used <= commands, used - commands


def test_the_workflow_skill_names_only_actions_and_flags_that_exist():
    """lae-workflows told the agent to run `decline … --by owner` and `retire … --by owner`, which the CLI refuses
    without `--via`; every action, flag and required flag it names must work as written."""
    from importlib import resources
    from lae.cli import build_parser
    workflows = build_parser()._subparsers._group_actions[0].choices["workflows"]
    actions = workflows._subparsers._group_actions[0].choices
    log_set = build_parser()._subparsers._group_actions[0].choices["log"]
    texts = [p.read_text(encoding="utf-8") for p in Path(str(resources.files("lae") / "skills" / "lae-workflows")).rglob("*.md")]
    used = [m for t in texts for m in re.findall(r"`lae (workflows|log set)([^`]*)`", t)]
    assert used
    for command, rest in used:
        words = rest.split()
        if command == "log set":
            parser = log_set
        elif words and not words[0].startswith(("-", "<", "[")):
            assert words[0] in actions, words[0]
            parser = actions[words[0]]
        else:
            parser = workflows
        known = {o for a in parser._actions for o in a.option_strings}
        flags = set(re.findall(r"(--[a-z-]+)", rest))
        assert flags <= known, (command, rest, flags - known)
        required = {"--via"} if "--by" in flags else set()
        assert required <= flags, f"`lae {command}{rest}` records a statement without saying how it was said"


def test_the_study_and_new_commands_the_skills_name_have_those_actions_and_flags():
    """The lae-study skill named `lae new study --size`, `lae study read` and `lae new decision --status`, none of which
    existed: an agent following it got "invalid choice" or "unrecognized arguments"."""
    from importlib import resources
    from lae.cli import build_parser
    commands = build_parser()._subparsers._group_actions[0].choices
    actions = commands["study"]._subparsers._group_actions[0].choices
    spans = [s for p in Path(str(resources.files("lae") / "skills")).rglob("*.md")
             for s in re.findall(r"`(lae (?:study|new) [^`]*)`", p.read_text(encoding="utf-8"))]
    assert any(s.startswith("lae study read") for s in spans) and any("--status proposed" in s for s in spans)
    for span in spans:
        words = span.split()
        parser = commands["new"] if words[1] == "new" else actions.get(words[2])
        assert parser is not None, span
        unknown = [f for f in re.findall(r"(?<![\w-])(--[a-z][a-z-]*)", span) if f not in parser._option_string_actions]
        assert not unknown, (span, unknown)


@pytest.mark.parametrize("kind, own, other", [("part", "--parent", "--size"), ("flow", "--procedure", "--parent"),
                                              ("feature", "--key", "--procedure"), ("log", "--session", "--found")])
def test_each_kind_of_new_record_has_its_own_help(repo, kind, own, other):
    """`lae new part --help` showed one help for every kind of record: all its flags, most of them for other kinds."""
    from lae.cli import build_parser
    out = repo.lae("new", kind, "--help")
    accepted = build_parser()._subparsers._group_actions[0].choices["new"]._option_string_actions
    assert f"lae new {kind}" in out and own in out and other not in out, out
    assert set(re.findall(r"--[a-z][a-z-]*", out)) <= set(accepted), out


def test_each_study_action_says_what_it_does_in_its_help():
    """`lae study --help` listed `ready, adopt, set-aside, ask, answer` without a word on what each one does."""
    from lae.cli import build_parser
    study = build_parser()._subparsers._group_actions[0].choices["study"]
    actions = study._subparsers._group_actions[0].choices
    assert set(actions) == {"ready", "adopt", "set-aside", "read", "ask", "answer"}
    listing = " ".join(study.format_help().split())
    for name, parser in actions.items():
        assert parser.description and " ".join(parser.description.split()) in " ".join(parser.format_help().split()), name
        assert f"{name} {parser.description.split()[0]}" in listing, name


def test_the_install_guide_and_readme_name_every_skill_setup_installs():
    """INSTALL.md said setup installs "LAE's four skills" and named four, after lae-study and lae-workflows made six."""
    from lae.setup import SKILLS
    root = Path(__file__).parents[1]
    count = {4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight"}[len(SKILLS)]
    for name in ("INSTALL.md", "README.md"):
        text = (root / name).read_text(encoding="utf-8")
        assert f"{count} skills" in text and [s for s in SKILLS if f"`{s}`" not in text] == [], name


def test_every_published_install_command_names_the_branch_that_holds_the_program():
    """The documented `uv tool install git+…` fetched the default branch, which has no package yet, and failed."""
    root = Path(__file__).parents[1]
    found = {m for name in ("README.md", "INSTALL.md", "docs/harness.md")
             for m in re.findall(r"uv tool install (git\+\S+?)[`\s]", (root / name).read_text(encoding="utf-8"))}
    assert found == {"git+https://github.com/jamestesting0/like-an-engineer@lae-0.1"}


def test_skill_files_follow_the_agent_skills_format():
    from importlib import resources
    import yaml
    root = Path(str(resources.files("lae") / "skills"))
    shared = {p.parent.parent.name: p.read_text(encoding="utf-8") for p in root.glob("*/references/shared-rules.md")}
    from lae.setup import SKILLS
    assert len(shared) == len(SKILLS) == 4 and len(set(shared.values())) == 1, "each skill carries the same shared rules"
    for skill in SKILLS:
        text = (root / skill / "SKILL.md").read_text(encoding="utf-8")
        meta = yaml.safe_load(text.split("---\n")[1])
        assert meta["name"] == skill and len(meta["description"]) < 1024
        for ref in __import__("re").findall(r"`references/([a-z-]+\.md)`", text):
            assert (root / skill / "references" / ref).exists(), (skill, ref)


def readme_setup_link(readme: str) -> str:
    return re.search(r"^> Set up LAE for this project from (\S+?)\.? ", readme, re.M).group(1)


def test_the_sentence_to_paste_links_the_branch_that_holds_the_program():
    """README's lead sentence linked the bare repository, whose default branch has no INSTALL.md or package yet,
    so an agent that followed it found nothing to install."""
    readme = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8")
    branch = re.search(r"uv tool install git\+\S+@(\S+?)[`\s]", readme).group(1)
    assert readme_setup_link(readme) == f"https://github.com/jamestesting0/like-an-engineer/tree/{branch}"


def test_harness_md_describes_the_readme_an_agent_reads():
    """harness.md §5 said the README starts with "For AI agents: setup" (it leads with the sentence to paste) and
    that none of the setup existed yet, while the README's sentence installs the pre-release."""
    root = Path(__file__).parents[1]
    readme = (root / "README.md").read_text(encoding="utf-8")
    setup = (root / "docs" / "harness.md").read_text(encoding="utf-8").split("\n## 5.", 1)[1].split("\n## 6.", 1)[0]
    first_section = re.search(r"^## (.+)$", readme, re.M).group(1)
    assert re.findall(r"README(?:\.md`)? (?:starts|leads) with [^*]*\*\*\"?([^*\"]+?)\"?\*\*", setup) == [first_section]
    assert readme_setup_link(readme) in setup, "harness.md gives the link the README's sentence uses"


def test_the_spec_lists_the_decided_by_a_found_decision_gets(repo):
    """`lae new decision --found` writes `decided_by: found` and `lae check` accepts it, but model.md §9 listed only a
    person, `agent`, `team` or `unknown`, and cli.md had no `--found`: a check written from the spec rejected it."""
    repo.lae("new", "decision", "Use SQLite", "--found", "--reason", "unknown")
    decided_by = next(d.meta["decided_by"] for d in repo.store().decisions if d.meta["title"] == "Use SQLite")
    docs = Path(__file__).parents[1] / "docs"
    allowed = re.search(r"^decided_by:.*#(.*)$", (docs / "model.md").read_text(encoding="utf-8"), re.M).group(1)
    assert f"`{decided_by}`" in allowed
    row = next(line for line in (docs / "cli.md").read_text(encoding="utf-8").splitlines() if line.startswith("| `lae new decision"))
    assert "--found" in row


def test_quality_help_says_its_tools_run_project_code():
    """Agents read --help before running a command. `lae quality --help` said "Safe to run any time: it only checks",
    but cargo clippy builds the project and runs its build.rs, as cli.md's Permissions table says (runs project code)."""
    from lae.cli import build_parser
    permissions = (Path(__file__).parents[1] / "docs" / "cli.md").read_text(encoding="utf-8").split("## Permissions", 1)[1]
    runs_code = next(line for line in permissions.splitlines() if line.startswith("| **Runs project code"))
    assert "`quality`" in runs_code
    text = " ".join(build_parser()._subparsers._group_actions[0].choices["quality"].format_help().split())
    assert "run project code" in text and "safe" not in text.lower()


def test_the_plans_list_in_the_spec_has_the_apps_groups():
    """The app grouped plans as Waiting for you · Being written · In progress · Done; web-app.md left out Being written."""
    root = Path(__file__).parents[1]
    app = (root / "src" / "lae" / "web" / "static" / "app" / "plans.js").read_text(encoding="utf-8")
    in_app = re.findall(r"\['\w+','([^']+)', p =>", next(line for line in app.splitlines() if "const groups = [['waiting'" in line))
    plans = (root / "docs" / "web-app.md").read_text(encoding="utf-8").split("\n### Plans\n", 1)[1]
    assert re.search(r"\*\*List,\*\* grouped into (.+?)\. ", plans).group(1).split(" · ") == in_app


def test_the_working_agreement_and_lae_draft_save_a_request_made_in_chat_the_same_way():
    """requirements.md kept notes for input from outside the chat, while the working agreement said to save a new
    request as a client note; only a note puts the person's words under From the client on the feature."""
    from importlib import resources
    from lae.init import instruction_block
    capture = (Path(str(resources.files("lae") / "skills" / "lae-draft" / "references" / "requirements.md"))
               .read_text(encoding="utf-8").split("## 1. Capture", 1)[1].split("\n## 2.", 1)[0])
    request = next(rule for rule in instruction_block(records_only=False).split("\n- ") if "new request" in rule)
    assert "outside the chat" not in capture and "--type chat" in capture
    assert "chat" in request and "note" in request, request


def test_the_skills_only_add_to_the_projects_environment():
    """A check-up sent a missing tool to `uv sync --dev` or `npm ci`, which uninstall what the owner added by hand
    (a CUDA build of torch, a local package). `uv sync --inexact` and `npm install` can still replace or remove a
    package, so install advice also has the agent look first with --dry-run."""
    from importlib import resources
    for path in Path(str(resources.files("lae") / "skills")).rglob("*.md"):
        for line in path.read_text(encoding="utf-8").splitlines():
            installs = re.findall(r"`((?:uv sync|uv pip install|pip install|npm ci|npm install)\b[^`]*)`", line)
            assert not [c for c in installs if c.startswith("npm ci") or (c.startswith("uv sync") and "--inexact" not in c)], line
            assert not installs or "--dry-run" in line, line


def test_doctor_reports_the_command(repo):
    assert "LAE command" in repo.lae("doctor")


def test_digest_lists_owner_requests_first(repo):
    from lae.statements import inbox_add
    inbox_add(repo.store(), "plan-approved", "You approved the ORD plan", "owner", "ORD")
    repo.lae("confirm", "ORD-1", "problem", "Blank page", "--by", "owner", "--on", "local", *SESSION)
    out = repo.lae("digest")
    lines = out.splitlines()
    assert any("You approved the ORD plan" in line for line in lines[:4])


def test_every_command_is_documented_and_classified_for_the_allow_rule():
    """cli.md is the reference: each command has a row, and the Permissions table says whether the allow rule covers it."""
    import re
    from lae.cli import build_parser
    doc = (Path(__file__).parents[1] / "docs" / "cli.md").read_text(encoding="utf-8")
    permissions = doc.split("## Permissions", 1)[1]
    commands = set(build_parser()._subparsers._group_actions[0].choices)
    missing_rows = {c for c in commands if not re.search(rf"`lae {re.escape(c)}\b", doc)}
    unclassified = {c for c in commands if not re.search(rf"`{re.escape(c)}\b", permissions)}
    assert not missing_rows, missing_rows
    assert not unclassified, unclassified


def test_the_allow_rule_covers_lae_however_the_agent_is_told_to_start_it(monkeypatch):
    """M6, a live session in the default permission mode: setup found LAE as `python -m lae`, the digest told the agent
    the `lae` script's path, and every LAE command, `lae context` included, stopped to ask the owner."""
    import sys
    from pathlib import Path
    from lae import init, setup
    script = Path(sys.executable).parent / "lae"
    monkeypatch.setattr(init.shutil, "which", lambda name: None)
    at_setup = init.lae_command()
    assert at_setup.endswith("-m lae")
    rules = setup.our_rules(at_setup)
    told = [str(script)] if script.is_file() else []
    for prog in told + ["lae", f"{sys.executable} -m lae"]:
        assert f"Bash({prog} context:*)" in rules and f"Bash({prog} --help)" in rules, prog
        # Help never runs anything: `lae help all` and each command's own --help (cli.md: help is Read, covered).
        assert f"Bash({prog} help:*)" in rules and f"Bash({prog} verify --help)" in rules, prog
        assert f"Bash({prog} verify:*)" not in rules, "verify runs the project's code: it asks"


def test_the_allow_rule_never_covers_commands_the_table_says_must_ask():
    from lae.setup import ALLOWED, ALLOWED_EXACT
    never = {"undo", "allow-once", "push", "release", "verify", "checkpoint", "ack", "setup", "init", "migrate",
             "playbook apply", "playbook approve", "playbook check", "session other", "private", "export", "report",
             "guide", "doctor", "open", "workflows", "workflows approve", "workflows retire"}
    assert not never & set(ALLOWED), never & set(ALLOWED)
    assert not [rule for rule in ALLOWED_EXACT if rule.startswith("workflows ") and rule != "workflows --json"]
    risky = ("--out", "--export", "--host", "--new-token", "--stop", "--sent")
    assert not any(flag in rule for rule in ALLOWED_EXACT for flag in risky)


def test_flags_cannot_be_abbreviated_past_the_allow_rule(repo):
    """`lae report --ou f.html` must not quietly mean `--out`: permission rules match the exact words."""
    assert "unrecognized arguments" in repo.lae("report", "--ou", "f.html", ok=False)
    assert not (repo.root / "f.html").exists()


def test_upgrading_after_the_settings_changed_still_removes_everything(home, capsys):
    """setup, someone edits the settings, setup again (an upgrade), remove: nothing of LAE may stay behind."""
    settings = home / ".claude" / "settings.json"
    settings.write_text('{"theme": "dark"}\n', encoding="utf-8")
    run_lae("setup", "--host", "claude-code", "--allow-rule")
    data = json.loads(settings.read_text(encoding="utf-8"))
    data["model"] = "opus"
    settings.write_text(json.dumps(data), encoding="utf-8")
    run_lae("setup", "--host", "claude-code", "--allow-rule")
    run_lae("setup", "--remove")
    after = json.loads(settings.read_text(encoding="utf-8"))
    assert after == {"theme": "dark", "model": "opus"}


def test_a_skill_file_kept_at_removal_survives_the_next_setup(home, capsys):
    from lae.cli import main
    run_lae("setup", "--host", "codex")
    skill = home / ".agents" / "skills" / "lae-draft" / "SKILL.md"
    skill.write_text(skill.read_text(encoding="utf-8") + "\nMy own note.\n", encoding="utf-8")
    run_lae("setup", "--remove")
    assert main(["setup", "--host", "codex"]) == 1
    assert "My own note." in skill.read_text(encoding="utf-8")


def test_hooks_ignore_a_payload_that_is_not_an_object(tmp_path, repo):
    for kind in ("session-start", "prompt", "session-end"):
        assert hook(repo.root, kind, "[1, 2]").returncode == 0


def test_a_session_resumed_then_crashed_is_queued_again(repo):
    local = repo.root / ".git" / "lae"
    local.mkdir(exist_ok=True)
    lines = [{"event": "started", "session_id": "s1", "host": "claude-code", "time": "2026-01-01T09:00:00+01:00"},
             {"event": "ended", "session_id": "s1", "host": "claude-code", "time": "2026-01-01T10:00:00+01:00"},
             {"event": "recorded", "session_id": "s1", "time": "2026-01-01T11:00:00+01:00"},
             {"event": "started", "session_id": "s1", "host": "claude-code", "time": "2026-01-02T09:00:00+01:00"}]
    (local / "sessions.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
    hook(repo.root, "session-start", {"session_id": "s2", "cwd": str(repo.root)})
    assert "s1" in repo.lae("session", "list", "--pending")


def test_sessions_are_found_by_the_id_session_list_prints_and_only_for_this_project(repo):
    import os
    home = Path(os.environ["LAE_HOME"])
    from lae.sessions import encode
    mine = home / ".claude" / "projects" / encode(repo.root)
    other = home / ".claude" / "projects" / (encode(repo.root) + "-other-client")
    for folder, cwd in ((mine, repo.root), (other, str(repo.root) + "-other-client")):
        folder.mkdir(parents=True)
        (folder / f"{folder.name[-6:]}.jsonl").write_text(json.dumps({"type": "user", "cwd": str(cwd), "message": {"role": "user", "content": "hello"}}) + "\n", encoding="utf-8")
    listed = repo.lae("session", "list")
    assert mine.name[-6:] in listed and other.name[-6:] not in listed, "another project's sessions stay private"
    sid = next(line.split()[0] for line in listed.splitlines() if line.startswith("claude-code:"))
    assert "hello" in repo.lae("session", "show", sid)


def test_removal_keeps_the_owners_own_rules_that_mention_a_folder_called_lae(home, capsys):
    settings = home / ".claude" / "settings.json"
    mine = ["Bash(git -C ~/lae status)", "Bash(cd lae && make:*)"]
    settings.write_text(json.dumps({"permissions": {"allow": mine}}), encoding="utf-8")
    run_lae("setup", "--host", "claude-code", "--allow-rule")
    data = json.loads(settings.read_text(encoding="utf-8"))
    data["theme"] = "dark"
    settings.write_text(json.dumps(data), encoding="utf-8")
    run_lae("setup", "--remove")
    assert json.loads(settings.read_text(encoding="utf-8"))["permissions"]["allow"] == mine


@pytest.mark.parametrize("host, settings_file, events", [
    ("cursor", ".cursor/hooks.json", {"sessionStart", "beforeSubmitPrompt", "sessionEnd"}),
    ("antigravity", ".gemini/config/hooks.json", {"SessionStart", "Stop"}),
])
def test_cursor_and_antigravity_set_up_and_remove_cleanly(tmp_path, monkeypatch, capsys, host, settings_file, events):
    home = tmp_path / "home"
    (home / settings_file).parent.mkdir(parents=True)
    original = b'{"version": 1, "hooks": {"stop": [{"command": "./mine.sh"}]}}\n' if host == "cursor" else \
        b'{"my-linter": {"PostToolUse": [{"matcher": "run_command", "hooks": [{"type": "command", "command": "./lint.sh"}]}]}}\n'
    (home / settings_file).write_bytes(original)
    monkeypatch.setenv("LAE_HOME", str(home))
    run_lae("setup", "--host", host)
    data = json.loads((home / settings_file).read_text(encoding="utf-8"))
    ours = data["hooks"] if host == "cursor" else data["lae"]
    assert events <= set(ours) and all("hook" in json.dumps(ours[e]) for e in events)
    skills = home / (".cursor/skills" if host == "cursor" else ".gemini/config/skills")
    assert (skills / "lae-record" / "SKILL.md").is_file()
    run_lae("setup", "--remove")
    assert (home / settings_file).read_bytes() == original


@pytest.mark.parametrize("host, payload, expect", [
    ("cursor", {"session_id": "c1", "workspace_roots": None, "hook_event_name": "sessionStart"}, "additional_context"),
    ("antigravity", {"conversationId": "a1", "workspacePaths": None, "cwd": None}, "injectSteps"),
])
def test_hooks_answer_in_each_hosts_own_format(repo, host, payload, expect):
    payload = {k: (v if v is not None else ([str(repo.root)] if k in ("workspace_roots", "workspacePaths") else str(repo.root)))
               for k, v in payload.items()}
    result = subprocess.run([sys.executable, "-m", "lae", "hook", "session-start", "--host", host], cwd="/",
                            input=json.dumps(payload), capture_output=True, text=True, timeout=20, encoding="utf-8")
    out = json.loads(result.stdout)
    assert expect in out and "LAE · Test shop" in json.dumps(out, ensure_ascii=False)
    assert any(e["session_id"] in ("c1", "a1") for e in events(repo))


def test_lae_writes_a_hooks_file_cursors_validator_accepts():
    """The rules of cursor-agent 2026.11.05's hooks.json validator, read from its code: a positive integer
    version, known hook types only, and per entry a command and an optional timeout of 1-3600 seconds."""
    from lae.setup import merged_settings
    known = {"beforeShellExecution", "beforeMCPExecution", "afterShellExecution", "afterMCPExecution", "beforeReadFile",
             "afterFileEdit", "stop", "beforeSubmitPrompt", "afterAgentResponse", "afterAgentThought", "sessionStart",
             "sessionEnd", "preCompact", "subagentStart", "subagentStop", "preToolUse", "postToolUse", "postToolUseFailure"}
    config = merged_settings({"version": 1, "hooks": {"stop": [{"command": "./mine.sh"}]}}, "cursor", "/usr/local/bin/lae", False)
    assert isinstance(config["version"], int) and config["version"] >= 1
    assert set(config["hooks"]) <= known
    for entries in config["hooks"].values():
        for entry in entries:
            assert isinstance(entry["command"], str) and set(entry) <= {"command", "timeout", "matcher", "type", "loop_limit", "failClosed"}
            assert 0 < entry.get("timeout", 1) <= 3600
    assert config["hooks"]["stop"] == [{"command": "./mine.sh"}], "the owner's own hooks stay as they were"


def test_lae_writes_antigravity_hooks_in_its_documented_shape_and_doctor_checks_it(tmp_path, monkeypatch, capsys):
    """Antigravity's hooks reference (antigravity.google/docs/hooks, read Dec 2026): ~/.gemini/config/hooks.json maps a
    hook name to its events, and SessionStart and Stop list their handlers directly (`type`, a required `command`,
    `timeout` in seconds), with no matcher and no nested `hooks`. LAE wrapped each handler in {"hooks": [...]}, so
    Antigravity found no command to run, and doctor still said the hooks were installed."""
    from lae.cli import main
    home = tmp_path / "home"
    (home / ".gemini").mkdir(parents=True)
    monkeypatch.setenv("LAE_HOME", str(home))
    run_lae("setup", "--host", "antigravity")
    path = home / ".gemini" / "config" / "hooks.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    for event in ("SessionStart", "Stop"):
        for handler in data["lae"][event]:
            assert isinstance(handler["command"], str) and handler.get("type", "command") == "command"
            assert set(handler) <= {"type", "command", "timeout"} and isinstance(handler["timeout"], int)
    capsys.readouterr()
    path.write_text(json.dumps({"lae": {e: [{"hooks": data["lae"][e]}] for e in ("SessionStart", "Stop")}}), encoding="utf-8")
    assert main(["doctor", "--host", "antigravity"]) == 1
    assert "FAIL  hooks installed" in capsys.readouterr().out
    run_lae("setup", "--host", "antigravity")
    assert json.loads(path.read_text(encoding="utf-8"))["lae"] == data["lae"], "the old shape is replaced, not kept beside"


def capability(repo, host: str = "claude-code", ok: bool = True) -> tuple[dict, str]:
    """`lae doctor --host`: each row's state by its name, and the whole output."""
    out = repo.lae("doctor", "--host", host, ok=ok)
    rows = [line.split("  ", 1) for line in out.splitlines()]
    return {r[1]: r[0] for r in rows if r[0] in ("pass", "not yet", "FAIL", "n/a")}, out


def a_session(repo, host: str = "claude-code", kinds=("session-start", "prompt", "session-end")) -> None:
    payload = {"session_id": "s1", "conversationId": "s1", "cwd": str(repo.root), "workspacePaths": [str(repo.root)]}
    for kind in kinds:
        assert hook(repo.root, kind, payload, host=host).returncode == 0
    # A busy test machine can make a real start take over 1.5 s; the budget row is tested with set timings instead.
    stats = repo.root / ".git" / "lae" / "stats.jsonl"
    rows = [{**json.loads(line), "ms": 200} for line in stats.read_text(encoding="utf-8").splitlines()]
    stats.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def test_doctor_host_fails_on_a_slow_or_crashing_hook_and_recovers_once_it_works(repo):
    """A 4.2 s session start showed as "not yet" and asked for another session, which could never clear it; a hook
    that crashed every time showed "not yet" and "pass within budget", exit 0."""
    home = Path(repo.root.parent / "home")
    (home / ".claude").mkdir(parents=True)
    repo.lae("setup", "--host", "claude-code")
    a_session(repo)
    rows, _ = capability(repo)
    assert len(rows) == 6 and set(rows.values()) == {"pass"}
    local = repo.root / ".git" / "lae"
    stats = local / "stats.jsonl"
    with stats.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"hook": "session-start", "host": "claude-code", "ms": 4200, "time": "2026-12-02T10:00:00+01:00"}) + "\n")
    rows, out = capability(repo, ok=False)
    assert rows["hooks within budget (session start under 1.5 s)"] == "FAIL" and "4.2 s" in out
    assert "start a session" not in out
    with stats.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"hook": "session-start", "host": "claude-code", "ms": 240, "time": "2026-12-02T11:00:00+01:00"}) + "\n")
    assert capability(repo)[0]["hooks within budget (session start under 1.5 s)"] == "pass"

    (local / "mode.json").write_text("{not json", encoding="utf-8")  # every session start now crashes
    hook(repo.root, "session-start", {"session_id": "s2", "cwd": str(repo.root)})
    rows, out = capability(repo, ok=False)
    assert rows["a session start was recorded (digest delivered)"] == "FAIL"
    assert str(local / "hook-errors.log") in out
    (local / "mode.json").unlink()
    with stats.open("a", encoding="utf-8") as f:  # the next day's session start, which worked
        f.write(json.dumps({"hook": "session-start", "host": "claude-code", "ms": 300, "time": "2099-01-01T09:00:00+01:00"}) + "\n")
    assert capability(repo)[0]["a session start was recorded (digest delivered)"] == "pass"


def test_doctor_host_marks_antigravitys_missing_prompt_event_not_applicable(repo):
    """Antigravity has no prompt event, so that row stayed "not yet" forever and asked for one more session."""
    home = Path(repo.root.parent / "home")
    (home / ".gemini").mkdir(parents=True)
    repo.lae("setup", "--host", "antigravity")
    a_session(repo, "antigravity", kinds=("session-start", "session-end"))
    rows, out = capability(repo, "antigravity")
    assert rows["a message reached the prompt hook"] == "n/a"
    assert "not yet" not in rows.values() and "To complete the check" not in out


def test_doctor_host_asks_to_make_codexs_git_folder_writable_only_when_it_isnt(repo):
    """S8: Codex already ran with full access, and `lae doctor --host codex` still told the person to list the git
    folder as writable in its settings."""
    home = Path(repo.root.parent / "home")
    (home / ".codex").mkdir(parents=True)
    repo.lae("setup", "--host", "codex")
    _, out = capability(repo, "codex")
    assert "writable_roots" in out
    (home / ".codex" / "config.toml").write_text('sandbox_mode = "danger-full-access"\n', encoding="utf-8")
    _, out = capability(repo, "codex")
    assert "writable_roots" not in out


def test_cursor_prompt_and_session_end_payloads(repo):
    """A Cursor message carries new owner actions back as additional_context; its session end is queued with the
    transcript Cursor names, so `lae session show` can read it later."""
    from lae.statements import inbox_add
    inbox_add(repo.store(), "problem", "The order button is hidden", "owner", "ORD-1")
    base = {"session_id": "cur-1", "conversation_id": "cur-1", "workspace_roots": [str(repo.root)], "cursor_version": "2026.11.05"}
    run = lambda kind, extra: subprocess.run([sys.executable, "-m", "lae", "hook", kind, "--host", "cursor"], cwd="/",
                                             input=json.dumps({**base, **extra}), capture_output=True, text=True, timeout=20, encoding="utf-8")
    prompt = run("prompt", {"hook_event_name": "beforeSubmitPrompt", "prompt": "hi"})
    assert "The order button is hidden" in json.loads(prompt.stdout)["additional_context"]
    transcript = repo.root.parent / "cur-1.jsonl"
    transcript.write_text(json.dumps({"role": "user", "content": "Fix the order button"}) + "\n" +
                          json.dumps({"role": "assistant", "content": "Done.", "toolCalls": [{"name": "edit_file", "args": {"path": "a.py"}}]}) + "\n", encoding="utf-8")
    end = run("session-end", {"hook_event_name": "sessionEnd", "transcript_path": str(transcript), "reason": "completed"})
    assert end.returncode == 0
    assert any(e["event"] == "ended" and e["session_id"] == "cur-1" for e in events(repo))
    shown = repo.lae("session", "show", "cursor:cur-1")
    assert "USER: Fix the order button" in shown and "[tool edit_file]" in shown


def test_applying_the_playbook_is_not_work_outside_lae(repo):
    """The trial's adoption flagged LAE's own playbook commit as "a change made outside LAE"."""
    from lae.adopt import outside
    repo.write("AGENTS.md", "# Agents\n")
    repo.git("add", "AGENTS.md")
    repo.git("commit", "-qm", "Playbook: rules for agents\n\nLAE-Playbook: PB-261202-TEST")
    repo.write("notes.txt", "by hand\n")
    repo.git("add", "notes.txt")
    repo.git("commit", "-qm", "A change made by hand")
    assert [c.subject for c in outside(repo.root)] == ["A change made by hand"]


def test_the_hooks_keep_a_branch_name_with_slashes(repo):
    """Gate B: `lae-trial/2026-12-02` was recorded as `2026-12-02`, so coverage pointed at a branch that doesn't exist."""
    from lae.hooks import branch
    repo.git("switch", "-q", "-c", "lae-trial/2026-12-02")
    assert branch(repo.root) == "lae-trial/2026-12-02"


@pytest.mark.parametrize("name, short", [("Lena Brandt", "Lena"), ("Prof. Weber", "Prof. Weber"), ("Dr Ana Ruiz", "Dr Ana Ruiz")])
def test_a_clients_short_name_keeps_a_title(name, short):
    from lae.web.state import short_name
    assert short_name(name) == short


def test_a_new_computer_takes_back_the_private_copy(repo, tmp_path):
    """Trial 2, S15 (lost laptop): `lae private export` had no way back, and didn't say how to restore: the test
    output behind every receipt stayed on the lost computer."""
    import subprocess
    from conftest import check_cmd, write_code
    write_code(repo)
    repo.lae("verify", "--covers", "ORD-1", *check_cmd())
    saved = sorted(p.name for p in (repo.root / ".git" / "lae" / "evidence").rglob("*") if p.is_file())
    assert saved, "a test run keeps its output on this computer"
    out = repo.lae("private", "export", str(tmp_path / "copy"))
    assert "lae private import" in out
    clone = tmp_path / "new-computer"
    subprocess.run(["git", "clone", "-q", str(repo.root), str(clone)], check=True)
    assert "Restored" in repo.lae("-C", str(clone), "private", "import", str(tmp_path / "copy"))
    assert sorted(p.name for p in (clone / ".git" / "lae" / "evidence").rglob("*") if p.is_file()) == saved
    repo.lae("-C", str(clone), "private", "import", str(tmp_path / "empty"), ok=False)
