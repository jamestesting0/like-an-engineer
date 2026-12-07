"""`lae quality`: run the project's own code-quality tools and say plainly what they found (skills.md, lae-engineer).

LAE doesn't reinvent formatters, linters, type checkers or architecture checks: professional projects already use
them (ruff, eslint, mypy, tsc, import-linter, dependency-cruiser, gofmt, clippy …). This finds the ones the project
has set up, runs them from the project's own environment without installing anything, and reports each check as
passing, finding problems, set up but not available here, or not set up, which is what the agent proposes adding.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from .paths import write_json

TIMEOUT_S = 300
KINDS = {"format": "Formatting", "lint": "Code problems", "types": "Types", "architecture": "Architecture rules",
         "dependencies": "Dependency safety"}


@dataclass
class Tool:
    kind: str
    name: str
    configured: callable      # root -> bool: the project has set this tool up
    command: list[str]
    ecosystem: str


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def _pyproject(root: Path) -> str:
    return _read(root / "pyproject.toml")


def _package(root: Path) -> dict:
    try:
        return json.loads(_read(root / "package.json") or "{}")
    except ValueError:
        return {}


def _js_dep(root: Path, name: str) -> bool:
    pkg = _package(root)
    return any(name in (pkg.get(k) or {}) for k in ("dependencies", "devDependencies"))


def _py_dep(root: Path, name: str) -> bool:
    text = _pyproject(root) + " ".join(_read(p) for p in root.glob("requirements*.txt"))
    return re.search(rf"(^|[\s\"',\[]){re.escape(name)}([\s\"',<>=~\]]|$)", text, re.M | re.I) is not None


TOOLS = [
    Tool("format", "ruff format", lambda r: "[tool.ruff" in _pyproject(r) or (r / "ruff.toml").is_file(), ["ruff", "format", "--check", "."], "python"),
    Tool("format", "black", lambda r: "[tool.black]" in _pyproject(r), ["black", "--check", "."], "python"),
    Tool("lint", "ruff check", lambda r: "[tool.ruff" in _pyproject(r) or (r / "ruff.toml").is_file(), ["ruff", "check", "."], "python"),
    Tool("lint", "flake8", lambda r: (r / ".flake8").is_file() or "[flake8]" in _read(r / "setup.cfg"), ["flake8"], "python"),
    Tool("types", "mypy", lambda r: "[tool.mypy]" in _pyproject(r) or (r / "mypy.ini").is_file(), ["mypy", "."], "python"),
    Tool("types", "pyright", lambda r: "[tool.pyright]" in _pyproject(r) or (r / "pyrightconfig.json").is_file(), ["pyright"], "python"),
    Tool("architecture", "import-linter", lambda r: "[tool.importlinter]" in _pyproject(r) or (r / ".importlinter").is_file(), ["lint-imports"], "python"),
    Tool("dependencies", "pip-audit", lambda r: _py_dep(r, "pip-audit"), ["pip-audit"], "python"),
    Tool("format", "prettier", lambda r: _js_dep(r, "prettier") or any(r.glob(".prettierrc*")), ["prettier", "--check", "."], "js"),
    Tool("lint", "eslint", lambda r: _js_dep(r, "eslint") or any(r.glob("eslint.config.*")) or any(r.glob(".eslintrc*")), ["eslint", "."], "js"),
    Tool("types", "tsc", lambda r: (r / "tsconfig.json").is_file(), ["tsc", "--noEmit"], "js"),
    Tool("architecture", "dependency-cruiser", lambda r: any(r.glob(".dependency-cruiser.*")), ["depcruise", "--config", ".dependency-cruiser.js", "."], "js"),
    Tool("format", "gofmt", lambda r: (r / "go.mod").is_file(), ["gofmt", "-l", "."], "go"),
    Tool("lint", "go vet", lambda r: (r / "go.mod").is_file(), ["go", "vet", "./..."], "go"),
    Tool("format", "cargo fmt", lambda r: (r / "Cargo.toml").is_file(), ["cargo", "fmt", "--check"], "rust"),
    Tool("lint", "cargo clippy", lambda r: (r / "Cargo.toml").is_file(), ["cargo", "clippy", "--quiet", "--", "-D", "warnings"], "rust"),
]


def ecosystems(root: Path) -> set[str]:
    """The languages the project is written in: by its manifest, or by its source files when it has none (a small
    Python project with no pyproject.toml is still Python; Gate B)."""
    from . import gitops
    code = {Path(f).suffix for f in gitops.tracked_files(root)} if (root / ".git").exists() else set()
    found = set()
    if (root / "pyproject.toml").is_file() or any(root.glob("requirements*.txt")) or (root / "setup.py").is_file() \
            or ".py" in code:
        found.add("python")
    if (root / "package.json").is_file() or code & {".js", ".ts", ".jsx", ".tsx", ".mjs"}:
        found.add("js")
    if (root / "go.mod").is_file():
        found.add("go")
    if (root / "Cargo.toml").is_file():
        found.add("rust")
    return found


def resolve(root: Path, tool: Tool) -> list[str] | None:
    """The tool from the project's own environment, never installed by LAE: its virtualenv (`.venv`, which uv
    and most Python setups use) or node_modules first, then the PATH."""
    exe = tool.command[0]
    for local in (root / ".venv" / "bin" / exe, root / ".venv" / "Scripts" / f"{exe}.exe", root / "node_modules" / ".bin" / exe):
        if local.is_file():
            return [str(local)] + tool.command[1:]
    found = shutil.which(exe)
    return [found] + tool.command[1:] if found else None


# A house rule turning a kind of check down ("No type checker", "Don't add mypy"): never proposed as missing.
REJECTS = {"format": r"format(ter|ting)?|black|prettier|ruff format", "lint": r"lint(er|ing)?|flake8|eslint|ruff check",
           "types": r"type[- ]?check(er|ing)?|type hints?|mypy|pyright|tsc", "architecture": r"import[- ]linter|architecture",
           "dependencies": r"pip-audit|dependency (audit|scan)"}


def rejected_by(rules: list[str]) -> set[str]:
    """The kinds of check the project's own rules turn down: a rule saying no, never or don't about that kind."""
    out = set()
    for rule in rules:
        if re.search(r"(?i)\b(no|never|don't|do not|without|not use|avoid)\b", rule):
            out |= {kind for kind, words in REJECTS.items() if re.search(rf"(?i)\b({words})\b", rule)}
    return out


def run(root: Path, local: Path, rejected: set[str] | None = None) -> dict:
    eco = ecosystems(root)
    rejected = rejected or set()
    results = []
    covered: set[str] = set()
    for tool in TOOLS:
        if tool.ecosystem not in eco or not tool.configured(root):
            continue
        covered.add(tool.kind)
        cmd = resolve(root, tool)
        if not cmd:
            results.append({"kind": tool.kind, "tool": tool.name, "state": "unavailable"})
            continue
        start = time.monotonic()
        try:
            r = subprocess.run(cmd, cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT_S)
            output, code = (r.stdout + r.stderr).strip(), r.returncode
        except subprocess.TimeoutExpired:
            output, code = f"stopped after {TIMEOUT_S} s", -1
        lines = [line for line in output.splitlines() if line.strip()]
        # gofmt lists files that need formatting and still exits 0.
        failed = code != 0 or (tool.name == "gofmt" and lines)
        # Set up, but the project leaves every file out of it: nothing was checked, so it doesn't "pass".
        unused = not failed and re.search(r"(?i)no (python )?files (found|are present)|nothing to do|\b0 files?\b", output)
        state = "problems" if failed else "unused" if unused else "ok"
        results.append({"kind": tool.kind, "tool": tool.name, "state": state, "exit": code,
                        "seconds": round(time.monotonic() - start, 1), "summary": lines[-1][:200] if lines else "",
                        "output": output[-6000:]})
    missing = [k for k in ("format", "lint") if eco and k not in covered]
    if eco & {"python"} and "types" not in covered:
        missing.append("types")
    missing = [k for k in missing if k not in rejected]  # never proposed against the project's own rules
    report = {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "ecosystems": sorted(eco), "checks": results,
              "not_set_up": missing, "rejected": sorted(rejected)}
    write_json(local / "quality.json", report)
    return report


def text(report: dict) -> str:
    if not report["ecosystems"]:
        return "No code here that LAE knows how to check yet (Python, JavaScript/TypeScript, Go or Rust)."
    if not report["checks"]:
        return ("No checks ran: nothing checks this code automatically yet (no formatter, linter or type checker is set "
                "up). lae-engineer says what to propose adding.")
    lines = ["Code health, from the project's own tools:"]
    words = {"ok": "passes", "problems": "found problems", "unavailable": "set up, but the tool isn't installed here",
             "unused": "not used here (the project leaves every file out of it)"}
    for c in report["checks"]:
        lines.append(f"  {KINDS[c['kind']]:<19} {c['tool']}: {words[c['state']]}" + (f" ({c['summary']})" if c["state"] == "problems" and c.get("summary") else ""))
    for k in report["not_set_up"]:
        lines.append(f"  {KINDS[k]:<19} not set up")
    for k in report.get("rejected") or []:
        if k not in {c["kind"] for c in report["checks"]}:
            lines.append(f"  {KINDS[k]:<19} not used here (a house rule says so)")
    if report["not_set_up"]:
        lines.append("Not set up means nothing checks it automatically; lae-engineer says what to propose adding.")
    return "\n".join(lines)
