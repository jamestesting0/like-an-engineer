"""Managing LAE the way a person does (D36): short help, setup that finds the coding apps, `lae skills`,
`lae update --local`, `lae uninstall`, `lae version`; and `lae quality` running the project's own tools (D35)."""

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A computer with Claude Code and Codex installed (their folders exist) and only git on the PATH."""
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".codex").mkdir()
    monkeypatch.setenv("LAE_HOME", str(home))
    import shutil
    git_dir = str(Path(shutil.which("git")).parent)
    empty = tmp_path / "bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty) + os.pathsep + git_dir)
    return home


def lae(capsys, *args, ok=True):
    from lae.cli import main
    code = main(list(args))
    out = capsys.readouterr()
    assert (code == 0) == ok, out.out + out.err
    return out.out + out.err


def test_the_short_help_shows_what_a_person_runs(capsys):
    out = lae(capsys)
    for command in ("setup", "doctor", "open", "status", "update", "uninstall", "skills", "version"):
        assert f"  {command} " in out
    assert "verify" not in out and "lae help all" in out


def test_setup_finds_the_coding_apps_and_uninstall_puts_everything_back(machine, capsys):
    settings = machine / ".claude" / "settings.json"
    original = b'{\n  "theme": "dark"\n}\n'
    settings.write_bytes(original)
    out = lae(capsys, "setup")
    assert "claude-code, codex" in out and "cursor" not in out.split("found here:")[1].split("\n")[0]
    assert (machine / ".claude" / "skills" / "lae-engineer" / "SKILL.md").is_file()
    assert "Claude Code, Codex" in lae(capsys, "version")
    listed = lae(capsys, "skills")
    assert listed.count("as shipped") == 8 and "lae-engineer" in listed
    out = lae(capsys, "uninstall")
    assert settings.read_bytes() == original and not (machine / ".claude" / "skills" / "lae-init").exists()
    assert "records stay" in out


def test_uninstall_leaves_a_permission_rule_the_person_already_had(machine, capsys):
    """They allowed `lae status` themselves before setup; setup added LAE's rules; then they changed their theme, so
    uninstall edits the file instead of restoring it. Only what setup inserted may go."""
    settings = machine / ".claude" / "settings.json"
    settings.write_text(json.dumps({"permissions": {"allow": ["Bash(lae status:*)", "Bash(git status)"]}, "theme": "dark"}), encoding="utf-8")
    lae(capsys, "setup", "--host", "claude-code", "--allow-rule")
    data = json.loads(settings.read_text(encoding="utf-8"))
    assert "Bash(lae show:*)" in data["permissions"]["allow"]
    settings.write_text(json.dumps({**data, "theme": "light"}), encoding="utf-8")
    lae(capsys, "uninstall")
    after = json.loads(settings.read_text(encoding="utf-8"))
    assert after == {"permissions": {"allow": ["Bash(lae status:*)", "Bash(git status)"]}, "theme": "light"}


def test_doctor_reads_each_apps_own_hook_format_and_fails_when_something_needs_fixing(machine, capsys, tmp_path, monkeypatch):
    """Right after a good setup, doctor said Cursor's and Antigravity's hooks were missing (it looked for Claude Code's
    event names), still exited 0, and `--host` outside a project crashed."""
    (machine / ".cursor").mkdir()
    (machine / ".gemini").mkdir()
    lae(capsys, "setup")
    monkeypatch.chdir(tmp_path)
    out = lae(capsys, "doctor")
    assert "cursor: hooks installed" in out and "antigravity: hooks installed" in out and "FIX" not in out
    assert "pass  hooks installed" in lae(capsys, "doctor", "--host", "antigravity")
    (machine / ".cursor" / "hooks.json").write_text("{}", encoding="utf-8")
    assert "FIX   cursor: hooks missing" in lae(capsys, "doctor", ok=False)
    assert "FAIL  hooks installed" in lae(capsys, "doctor", "--host", "cursor", ok=False)


def test_doctor_before_lae_init_passes_on_a_healthy_install(machine, capsys, tmp_path, monkeypatch):
    """INSTALL.md and lae-init run doctor before the project is set up. A CLAUDE.md there, or `--repo`, made it exit 1,
    and `--host` asked for session after session, though hooks record nothing until the project has LAE."""
    project = tmp_path / "shop"
    project.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    (project / "CLAUDE.md").write_text("# My notes for Claude\n", encoding="utf-8")
    monkeypatch.chdir(project)
    lae(capsys, "setup", "--host", "claude-code")
    assert "FIX" not in lae(capsys, "doctor")
    assert "lae init" in lae(capsys, "doctor", "--repo")
    out = lae(capsys, "doctor", "--host", "claude-code")
    assert "pass  hooks installed" in out and "not yet" not in out and "start a session" not in out
    assert "once LAE is set up in this project" in out


@pytest.mark.skipif(os.name == "nt", reason="the stand-in tool is a shell-executable script")
def test_doctor_warns_without_failing_about_what_the_owner_cant_clear(machine, repo):
    """An old hook error kept doctor failing forever; so did an old Claude Code after CLAUDE.md imported AGENTS.md,
    and even when only Codex was connected."""
    fake_tool(machine.parent / "bin", "claude", 0, "2.1.200 (Claude Code)")
    repo.lae("setup", "--host", "claude-code")
    repo.write("CLAUDE.md", "@AGENTS.md\n")
    errors = repo.root / ".git" / "lae" / "hook-errors.log"
    errors.write_text("2026-11-30T09:00:00+01:00 session-start claude-code\nTraceback (most recent call last):\n  ...\n", encoding="utf-8")
    out = repo.lae("doctor")
    assert "warn  Claude Code 2.1.200" in out and "warn  Hooks logged 1 error" in out and str(errors) in out
    assert "FIX" not in out
    repo.lae("uninstall")
    repo.lae("setup", "--host", "codex")
    assert "2.1.200" not in repo.lae("doctor")


def test_skills_notices_a_changed_copy_and_shows_how(machine, capsys):
    lae(capsys, "setup", "--host", "claude-code")
    skill = machine / ".claude" / "skills" / "lae-draft" / "SKILL.md"
    skill.write_text(skill.read_text(encoding="utf-8") + "\nAlways ask about the budget first.\n", encoding="utf-8")
    assert "lae-draft    changed (SKILL.md)" in lae(capsys, "skills", "--host", "claude-code")
    assert "+Always ask about the budget first." in lae(capsys, "skills", "diff", "lae-draft", "--host", "claude-code")


def test_a_note_added_to_a_skill_is_shown_kept_on_update_and_left_on_uninstall(machine, capsys):
    """`skills` said changed, `skills diff` said exactly as shipped, and `update` refused to refresh anything."""
    lae(capsys, "setup", "--host", "claude-code")
    note = machine / ".claude" / "skills" / "lae-engineer" / "owner-note.md"
    note.write_text("We deploy on Fridays only.\n", encoding="utf-8")
    assert "owner-note.md" in lae(capsys, "skills", "diff", "lae-engineer", "--host", "claude-code")
    assert "kept the files you added to lae-engineer in Claude Code: owner-note.md" in lae(capsys, "update", "--local")
    lae(capsys, "uninstall")
    assert note.read_text(encoding="utf-8") == "We deploy on Fridays only.\n"


def receipt_says(machine, host: str, path: Path, text: str) -> None:
    """Make the receipt say LAE installed `path` with this content: what an older LAE version shipped."""
    import hashlib
    receipt_path = machine / ".lae" / "receipts" / f"{host}.json"
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    receipt["files"][str(path)] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")


def test_a_refused_update_changes_nothing_and_says_where_to_move_the_edited_skill(machine, capsys):
    """An update stopped at an edited skill after replacing the skills before it, so uninstall later blamed the
    person for LAE's own new files and left them installed. The advice to rename the edited folder left two skills
    called lae-draft that the app would both load, and uninstall never removed the renamed one."""
    lae(capsys, "setup")
    older = machine / ".claude" / "skills" / "lae-init" / "SKILL.md"
    older.write_text("lae-init as an older LAE shipped it\n", encoding="utf-8")
    receipt_says(machine, "claude-code", older, "lae-init as an older LAE shipped it\n")
    edited = machine / ".agents" / "skills" / "lae-draft"
    (edited / "SKILL.md").write_text("my own rules\n", encoding="utf-8")
    out = lae(capsys, "update", "--local", ok=False)
    assert older.read_text(encoding="utf-8") == "lae-init as an older LAE shipped it\n", "a refused update changes nothing"
    assert (edited / "SKILL.md").read_text(encoding="utf-8") == "my own rules\n"
    assert "lae skills diff lae-draft --host codex" in out and "Codex" in out and str(edited) in out
    assert "rename" not in out
    (machine / "Documents").mkdir()
    edited.rename(machine / "Documents" / "lae-draft")  # what the message says to do
    lae(capsys, "update", "--local")
    for skills in (machine / ".claude" / "skills", machine / ".agents" / "skills"):
        assert sorted(p.name for p in skills.iterdir()) == sorted(["lae-init", "lae-draft", "lae-record", "lae-engineer"])
    assert (machine / "Documents" / "lae-draft" / "SKILL.md").read_text(encoding="utf-8") == "my own rules\n"


def test_an_edited_file_from_an_older_lae_counts_as_an_edit_and_an_unedited_one_goes(machine, capsys):
    """Both were called "files you added": the edited one is LAE's file someone changed, the other is LAE's to remove."""
    lae(capsys, "setup", "--host", "claude-code")
    folder = machine / ".claude" / "skills" / "lae-record" / "references"
    legacy = folder / "legacy.md"
    legacy.write_text("from an older LAE\n", encoding="utf-8")
    receipt_says(machine, "claude-code", legacy, "from an older LAE\n")
    out = lae(capsys, "update", "--local")
    assert not legacy.exists() and "legacy.md" not in out
    edited = folder / "legacy2.md"
    edited.write_text("from an older LAE, then changed here\n", encoding="utf-8")
    receipt_says(machine, "claude-code", edited, "from an older LAE\n")
    assert "Added here" not in lae(capsys, "skills", "diff", "lae-record", "--host", "claude-code")
    out = lae(capsys, "update", "--local", ok=False)
    assert "Someone changed LAE's lae-record skill" in out and "references/legacy2.md" in out
    assert "files you added" not in out and edited.is_file()


def test_kept_files_are_only_the_persons_own_and_name_the_app(machine, capsys):
    """The update printed "kept the files you added to lae-engineer: owner-note.md" twice without saying which app,
    and called Finder's .DS_Store a file the person added."""
    lae(capsys, "setup")
    for skills in (machine / ".claude" / "skills", machine / ".agents" / "skills"):
        (skills / "lae-engineer" / "owner-note.md").write_text("We deploy on Fridays only.\n", encoding="utf-8")
    (machine / ".claude" / "skills" / "lae-record" / ".DS_Store").write_bytes(b"\x00\x01")
    assert ".DS_Store" not in lae(capsys, "skills", "diff", "lae-record", "--host", "claude-code")
    out = lae(capsys, "update", "--local")
    assert "kept the files you added to lae-engineer in Claude Code: owner-note.md" in out
    assert "kept the files you added to lae-engineer in Codex: owner-note.md" in out
    assert ".DS_Store" not in out
    lae(capsys, "uninstall")
    assert not (machine / ".claude" / "skills" / "lae-record").exists()


def test_a_dry_run_says_what_the_real_run_would_keep_or_refuse(machine, capsys):
    """The dry run listed an install the real run refused, and never said which files would be kept."""
    lae(capsys, "setup")
    (machine / ".claude" / "skills" / "lae-engineer" / "owner-note.md").write_text("We deploy on Fridays only.\n", encoding="utf-8")
    out = lae(capsys, "setup", "--dry-run")
    assert "keep the files you added to lae-engineer in Claude Code: owner-note.md" in out
    (machine / ".agents" / "skills" / "lae-draft" / "SKILL.md").write_text("my own rules\n", encoding="utf-8")
    out = lae(capsys, "setup", "--dry-run", ok=False)
    assert "Someone changed LAE's lae-draft skill in Codex" in out and "install the" not in out


@pytest.mark.parametrize("host, settings_file", [("claude-code", ".claude/settings.json"),
                                                 ("antigravity", ".gemini/config/hooks.json")])
def test_a_hook_the_person_added_inside_laes_group_survives_update_and_uninstall(machine, capsys, host, settings_file):
    """Claude Code's /hooks adds a new hook to the first group with the same matcher, which can be LAE's; update and
    uninstall then dropped the whole group, the person's hook with it."""
    (machine / ".gemini").mkdir()
    settings = machine / settings_file
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text('{"theme": "dark"}', encoding="utf-8")
    lae(capsys, "setup", "--host", host)
    data = json.loads(settings.read_text(encoding="utf-8"))
    mine = {"type": "command", "command": "/opt/me/my-start.sh"}
    if host == "claude-code":
        data["hooks"]["SessionStart"][0]["hooks"].append(mine)
    else:
        data["lae"]["SessionStart"].append(mine)
    settings.write_text(json.dumps(data), encoding="utf-8")
    lae(capsys, "update", "--local")
    after = json.dumps(json.loads(settings.read_text(encoding="utf-8")))
    assert after.count("my-start.sh") == 1 and after.count("hook session-start") == 1
    lae(capsys, "uninstall")
    expected = ({"hooks": {"SessionStart": [{"matcher": "startup|resume|clear|compact", "hooks": [mine]}]}}
                if host == "claude-code" else {"lae": {"SessionStart": [mine]}})
    assert json.loads(settings.read_text(encoding="utf-8")) == {"theme": "dark", **expected}


def test_uninstall_removes_laes_rules_even_after_its_receipt_was_lost(machine, capsys):
    """~/.lae was deleted (or the settings came from another computer): setup counted LAE's 110 allow rules as the
    person's, and uninstall left them all while saying it had removed LAE's entries."""
    import shutil
    settings = machine / ".claude" / "settings.json"
    settings.write_text('{"theme": "dark"}', encoding="utf-8")
    lae(capsys, "setup", "--host", "claude-code", "--allow-rule")
    shutil.rmtree(machine / ".lae")
    lae(capsys, "setup", "--host", "claude-code", "--allow-rule")
    out = lae(capsys, "uninstall")
    assert json.loads(settings.read_text(encoding="utf-8")) == {"theme": "dark"}
    assert "changed after" not in out


def test_a_settings_file_that_isnt_valid_json_stops_everything_before_any_change(machine, capsys):
    """A trailing comma: setup installed the skills, then crashed with a traceback and no receipt; after a good setup,
    uninstall deleted the skills and then crashed, update showed a traceback, and doctor said "hooks missing"."""
    settings = machine / ".claude" / "settings.json"
    settings.write_text('{"theme": "dark",}', encoding="utf-8")
    out = lae(capsys, "setup", "--host", "claude-code", ok=False)
    assert str(settings) in out and "isn't valid JSON (line 1)" in out
    assert not (machine / ".claude" / "skills" / "lae-init").exists()
    settings.write_text('{"theme": "dark"}', encoding="utf-8")
    lae(capsys, "setup", "--host", "claude-code")
    settings.write_text(settings.read_text(encoding="utf-8").replace('"theme": "dark"', '"theme": "dark",'), encoding="utf-8")
    out = lae(capsys, "doctor", ok=False)
    assert "isn't valid JSON" in out and "hooks missing" not in out
    assert "isn't valid JSON" in lae(capsys, "doctor", "--host", "claude-code", ok=False)
    out = lae(capsys, "update", "--local", ok=False)
    assert "isn't valid JSON" in out and "Traceback" not in out
    out = lae(capsys, "uninstall", ok=False)
    assert str(settings) in out and (machine / ".claude" / "skills" / "lae-init" / "SKILL.md").is_file()
    assert (machine / ".lae" / "receipts" / "claude-code.json").is_file()


def test_update_refreshes_every_connected_app(machine, capsys):
    lae(capsys, "setup", "--host", "claude-code")
    (machine / ".claude" / "skills" / "lae-engineer" / "references" / "upkeep.md").unlink()  # an old install
    out = lae(capsys, "update", "--local")
    assert "refreshed LAE's skills and hooks in Claude Code" in out
    assert (machine / ".claude" / "skills" / "lae-engineer" / "references" / "upkeep.md").is_file()


def fake_tool(folder: Path, name: str, exit_code: int, output: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(f"#!{sys.executable}\nimport sys\nprint({output!r})\nsys.exit({exit_code})\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


@pytest.mark.skipif(os.name == "nt", reason="the stand-in tools are shell-executable scripts")
def test_quality_runs_the_projects_own_tools_and_says_what_is_missing(repo, monkeypatch, tmp_path):
    """The project set up ruff and import-linter; its virtualenv has ruff (which finds problems) and the PATH has a
    different ruff that would pass; lint-imports isn't installed anywhere; there's no type checker."""
    repo.write("pyproject.toml", "[project]\nname = 'shop'\n\n[tool.ruff]\nline-length = 100\n\n[tool.importlinter]\nroot_package = 'shop'\n")
    fake_tool(repo.root / ".venv" / "bin", "ruff", 1, "shop/orders.py:3:1: F401 unused import\nFound 1 error.")
    path_bin = tmp_path / "pathbin"
    fake_tool(path_bin, "ruff", 0, "All checks passed!")
    monkeypatch.setenv("PATH", str(path_bin) + os.pathsep + os.environ["PATH"])
    from lae import quality
    report = quality.run(repo.root, repo.store().p.local)
    states = {c["tool"]: c["state"] for c in report["checks"]}
    assert states == {"ruff format": "problems", "ruff check": "problems", "import-linter": "unavailable"}
    assert report["not_set_up"] == ["types"]
    text = quality.text(report)
    assert "Found 1 error." in text and "not set up" in text
    assert "Found 1 error." in repo.lae("quality", "--strict", ok=False)


def test_strict_quality_fails_when_nothing_checked_the_code(repo):
    """A Python project with no formatter, linter or type checker set up: nothing ran, so nothing passed."""
    repo.write("pyproject.toml", "[project]\nname = 'shop'\n")
    assert "No checks ran" in repo.lae("quality", "--strict", ok=False)
