"""Windows-only code paths, simulated on any system (the CI workflow runs the whole suite on Windows too).

Each test names what would break for a Windows user: a user name with a space in its path, a file another
process has open, the double-click launcher, Claude Code's folder names for Windows paths.
"""

import json
import os
from pathlib import Path

import pytest


def test_the_lae_command_is_quoted_when_its_path_has_a_space(monkeypatch):
    from lae import init
    monkeypatch.setattr(init.shutil, "which", lambda name: r"C:\Users\Sam Baker\.local\bin\lae.exe")
    command = init.lae_command()
    assert command.startswith('"') and command.endswith('lae.exe"')


@pytest.mark.parametrize("command", [
    r'"C:\Users\Sam Baker\.local\bin\lae.exe" hook session-start --host claude-code',
    r'C:\Users\sam\.local\bin\lae.exe hook prompt --host codex',
    r'"C:\Program Files\Python313\python.exe" -m lae hook session-end --host cursor',
])
def test_lae_recognises_its_own_hooks_with_windows_paths(command):
    """Otherwise removal would leave Windows hooks behind, or a re-install would add them twice."""
    from lae.setup import is_ours
    assert is_ours({"hooks": [{"type": "command", "command": command}]})
    assert is_ours({"command": command})


def test_saving_waits_for_a_file_another_process_has_open(tmp_path, monkeypatch):
    """Windows refuses to replace a file while the web app or a hook is reading it; saving retries briefly."""
    from lae import paths
    monkeypatch.setattr(paths.os, "name", "nt")
    monkeypatch.setattr(paths.time, "sleep", lambda s: None)
    target, tmp = tmp_path / "lae.yaml", tmp_path / "lae.yaml.tmp"
    target.write_text("old", encoding="utf-8")
    tmp.write_text("new", encoding="utf-8")
    real_replace, calls = Path.replace, []

    def busy_twice(self, other):
        calls.append(self)
        if len(calls) < 3:
            raise PermissionError(32, "The process cannot access the file because it is being used by another process")
        return real_replace(self, other)
    monkeypatch.setattr(Path, "replace", busy_twice)
    paths.replace_file(tmp, target)
    assert target.read_text(encoding="utf-8") == "new" and len(calls) == 3


def test_the_windows_launcher_is_a_batch_file_kept_out_of_git(repo):
    from lae.web import server
    path = server.make_launcher(repo.store(), windows=True)
    text = path.read_bytes()
    assert path.name == "Open LAE.bat" and b"\r\n" in text and b"open\r\n" in text
    assert "/Open LAE.bat" in (repo.root / ".git" / "info" / "exclude").read_text(encoding="utf-8")
    assert "Open LAE.bat" not in repo.git("status", "--porcelain")


def test_claude_code_folder_names_for_windows_paths():
    """Claude Code stores a Windows project's sessions under the path with every non-alphanumeric as `-`."""
    from lae.sessions import encode
    assert encode(r"C:\Users\Sam Baker\bakery_site") == "C--Users-Sam-Baker-bakery-site"


def test_every_git_and_test_run_reads_its_output_as_utf8():
    """Windows' default code page would garble records, commit messages and test output with "·" or accents."""
    import ast
    offenders = []
    for path in (Path(__file__).parents[1] / "src" / "lae").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            keywords = {k.arg for k in node.keywords}
            name = getattr(node.func, "attr", getattr(node.func, "id", ""))
            owner = getattr(getattr(node.func, "value", None), "id", "")
            if name in ("read_text", "write_text", "open") and isinstance(node.func, ast.Attribute) and "encoding" not in keywords \
                    and owner not in ("os", "webbrowser"):
                if name != "open" or not any(isinstance(a, ast.Constant) and "b" in str(a.value) for a in node.args):
                    offenders.append(f"{path.name}:{node.lineno} {name}")
            if any(k.arg == "text" for k in node.keywords) and "encoding" not in keywords:
                offenders.append(f"{path.name}:{node.lineno} subprocess")
    assert not offenders, offenders


def test_detached_processes_use_windows_flags(monkeypatch):
    import importlib
    from lae import hooks
    monkeypatch.setattr(os, "name", "nt")
    try:
        flags = importlib.reload(hooks).DETACHED
        assert flags == {"creationflags": 0x00000008 | 0x00000200}
    finally:
        monkeypatch.undo()
        importlib.reload(hooks)
        assert ("creationflags" if os.name == "nt" else "start_new_session") in hooks.DETACHED


def test_hook_settings_survive_a_round_trip_with_windows_paths(tmp_path, monkeypatch, capsys):
    """setup and remove with a Windows-style command: the user's own hooks stay, LAE's go."""
    from lae import setup as s
    monkeypatch.setenv("LAE_HOME", str(tmp_path))
    (tmp_path / ".claude").mkdir()
    original = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": r"C:\tools\notify.exe"}]}]}}
    settings = tmp_path / ".claude" / "settings.json"
    settings.write_text(json.dumps(original), encoding="utf-8")
    monkeypatch.setattr(s, "lae_command", lambda: r'"C:\Users\Sam Baker\.local\bin\lae.exe"')
    s.setup("claude-code", allow_rule=True)
    merged = json.loads(settings.read_text(encoding="utf-8"))
    merged["theme"] = "dark"
    settings.write_text(json.dumps(merged), encoding="utf-8")
    s.remove("claude-code")
    assert json.loads(settings.read_text(encoding="utf-8")) == {**original, "theme": "dark"}
