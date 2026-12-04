from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True, encoding="utf-8").stdout


@dataclass
class Repo:
    root: Path
    capsys: pytest.CaptureFixture

    def lae(self, *args: str, ok: bool = True) -> str:
        """Run `lae` in-process; returns stdout (stderr appended), and checks the exit code."""
        from lae.cli import main
        self.capsys.readouterr()
        try:
            code = main(list(args))
        except SystemExit as e:  # argparse rejects bad arguments by exiting
            code = e.code
        out = self.capsys.readouterr()
        text = out.out + out.err
        if ok and code != 0:
            raise AssertionError(f"lae {' '.join(args)} exited {code}:\n{text}")
        if not ok and code == 0:
            raise AssertionError(f"lae {' '.join(args)} should have failed:\n{text}")
        return text

    def write(self, rel: str, text: str) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def git(self, *args: str) -> str:
        return git(self.root, *args)

    def store(self):
        from lae.paths import Project
        from lae.store import Store
        return Store(Project(self.root))

    def status(self, rid: str) -> str:
        from lae.status import Engine
        store = self.store()
        feature, block = next((f, b) for f, b in store.all_reqs() if b.id == rid)
        return Engine(store).status(feature, block).key


SESSION = ["--via", "chat", "--session", "claude-code:test-session", "--quote", "yes"]
REQS = """### ORD-1 · A customer can pick a cake
- agreement: draft
- priority: must
- source: agent
- check:
    1. Open the order page.
    2. Pick a cake.
### ORD-2 · The bakery gets an email
- agreement: draft
- priority: must
- source: agent
- check:
    1. Place an order.
"""


@pytest.fixture(autouse=True)
def chrome_left_behind(request, tmp_path_factory, monkeypatch):
    """A browser test's script stops its Chrome and removes the profile however it ends (tests/browser/chrome.mjs),
    unless it is killed outright, as a test's timeout does. Its profiles go into this test's own folder, and after the
    test any Chrome still running from there is stopped and the folder removed: leaked profiles once filled 42 GB."""
    if not request.node.get_closest_marker("browser"):
        yield
        return
    folder = tmp_path_factory.mktemp("chrome")
    monkeypatch.setenv("LAE_CHROME_PROFILES", str(folder))
    yield
    if sys.platform == "win32":
        pattern = str(folder).replace("'", "''")
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        f"Get-CimInstance Win32_Process | Where-Object {{ $_.CommandLine -like '*{pattern}*' }} | "
                        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"],
                       capture_output=True)
    else:
        subprocess.run(["pkill", "-KILL", "-f", str(folder)], capture_output=True)
    shutil.rmtree(folder, ignore_errors=True)


@pytest.fixture
def repo(tmp_path, monkeypatch, capsys) -> Repo:
    """A git repository with LAE set up, one feature with two requirements, and the spec agreed."""
    root = tmp_path / "project"
    root.mkdir()
    monkeypatch.setenv("LAE_HOME", str(tmp_path / "home"))
    monkeypatch.chdir(root)
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.name", "Test Owner")
    git(root, "config", "user.email", "owner@example.com")
    git(root, "config", "commit.gpgsign", "false")
    (root / "README.md").write_text("# Test\n", encoding="utf-8")
    (root / ".gitignore").write_text("__pycache__/\n.pytest_cache/\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-qm", "start")
    r = Repo(root, capsys)
    r.lae("init", "--name", "Test shop", "--summary", "A test project", "--owner", "Sam")
    r.lae("new", "feature", "Order a cake", "--key", "ORD")
    feature = root / ".lae" / "features" / "order-a-cake" / "feature.md"
    feature.write_text(feature.read_text(encoding="utf-8").replace("## What it should do\n", "## What it should do\n" + REQS), encoding="utf-8")
    r.lae("freeze", "ORD", "spec", "--by", "owner", *SESSION)
    return r


def new_log(repo: Repo, title: str, **meta) -> str:
    """A log entry, filled in the way the agent does it: frontmatter fields set by hand."""
    import json
    import yaml
    out = repo.lae("new", "log", title, "--feature", "ORD", "--json")
    info = json.loads(out)
    path = Path(info["path"])
    text = path.read_text(encoding="utf-8")
    _, front, body = text.split("---\n", 2)
    data = yaml.safe_load(front)
    data.update(meta)
    path.write_text("---\n" + yaml.safe_dump(data, sort_keys=False) + "---\n" + body, encoding="utf-8")
    return info["id"]


def set_log(repo: Repo, log_id: str, **meta) -> None:
    import yaml
    path = next((repo.root / ".lae" / "log").rglob(f"{log_id}*.md"))
    _, front, body = path.read_text(encoding="utf-8").split("---\n", 2)
    data = yaml.safe_load(front)
    data.update(meta)
    path.write_text("---\n" + yaml.safe_dump(data, sort_keys=False) + "---\n" + body, encoding="utf-8")


def write_code(repo: Repo, body: str = "def summary(cake):\n    return f'{cake} ordered'\n") -> None:
    repo.write("shop/__init__.py", "")
    repo.write("shop/orders.py", body)
    repo.write("tests_shop/test_orders.py", "from shop.orders import summary\n\n\ndef test_summary():\n"
               "    assert summary('Tart').endswith('ordered')\n")


def check_cmd() -> list[str]:
    return ["--", sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests_shop"]


def deliver(repo: Repo, rid: str = "ORD-1", checked: bool = True, evidence: bool = True, title: str = "Order page") -> str:
    """One finished piece of work for `rid`, verified and checkpointed, like the working agreement says."""
    write_code(repo)
    log = new_log(repo, title)
    ev = repo.lae("verify", "--covers", rid, *check_cmd()).split(":")[0] if evidence else None
    set_log(repo, log, outcome="done", delivers=[rid], checked=[rid] if checked else [], evidence=[ev] if ev else [])
    repo.git("add", "shop", "tests_shop")
    repo.lae("checkpoint", log)
    return log


def built(repo: Repo, rid: str) -> str:
    """A finished piece of work that built `rid` (no checkpoint): enough for "it works" to be recordable."""
    log = new_log(repo, f"Built {rid}")
    set_log(repo, log, outcome="done", delivers=[rid])
    return log


def owner_confirms(repo: Repo, rid: str, *extra: str) -> None:
    """The owner says it works in a chat, the agent records it, and the owner checks the record later (model.md §16)."""
    from lae.statements import unacknowledged
    repo.lae("confirm", rid, "works", *extra, "--by", "owner", "--on", "local", *SESSION)
    st = [a for a in unacknowledged(repo.store()) if a["kind"] == "confirm" and a["ref"].startswith(rid + "@")][-1]
    repo.lae("ack", st["id"], "--by", "owner", "--via", "chat", "--session", "claude-code:a-later-session", "--quote", "yes, that's right")


def pytest_collection_modifyitems(config, items):
    """LAE_SPLIT="i/n" runs every n-th test starting at the i-th: CI spreads one slow file over n jobs (git on Windows
    made the workflows file alone take over five minutes)."""
    split = os.environ.get("LAE_SPLIT")
    if not split:
        return
    i, n = map(int, split.split("/"))
    keep = [t for k, t in enumerate(items) if k % n == i - 1]
    config.hook.pytest_deselected(items=[t for t in items if t not in keep])
    items[:] = keep
