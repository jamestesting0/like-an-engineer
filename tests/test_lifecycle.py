"""Managing LAE the way a person does (D36): short help, setup that finds the coding apps, `lae skills`,
`lae update --local`, `lae uninstall`, `lae version`; and `lae quality` running the project's own tools (D35)."""

import json
import os
import stat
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


def test_skills_notices_a_changed_copy_and_shows_how(machine, capsys):
    lae(capsys, "setup", "--host", "claude-code")
    skill = machine / ".claude" / "skills" / "lae-draft" / "SKILL.md"
    skill.write_text(skill.read_text(encoding="utf-8") + "\nAlways ask about the budget first.\n", encoding="utf-8")
    assert "lae-draft    changed (SKILL.md)" in lae(capsys, "skills", "--host", "claude-code")
    assert "+Always ask about the budget first." in lae(capsys, "skills", "diff", "lae-draft", "--host", "claude-code")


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
