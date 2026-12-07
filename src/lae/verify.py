"""Evidence receipts (model.md §10): run a check, record what it proved, keep the output locally."""

from __future__ import annotations

import hashlib
import json
import re
import shlex
import subprocess
import time
from pathlib import Path

from . import __version__, gitops, ids
from .paths import LaeError, write_json
from .status import changed_since, project_wide, receipt_order, text_hash
from .store import Store

SECRET_ARG = re.compile(r"((?:--?[\w-]*(?:token|key|secret|password|pass)[\w-]*[= ])|(?:\b[A-Z_]*(?:TOKEN|KEY|SECRET|PASSWORD)[A-Z_]*=))(\S+)", re.I)


# Commands that run another command: `uv run pytest`, `npx vitest`, `poetry run pytest` and the like.
WRAPPERS = [("uv", "run"), ("poetry", "run"), ("pipenv", "run"), ("pdm", "run"), ("hatch", "run"), ("rye", "run"),
            ("pnpm", "exec"), ("npx",), ("bunx",), ("yarn",), ("pnpm",)]
DIRECT = {"pytest": "pytest", "py.test": "pytest", "vitest": "vitest", "jest": "jest"}


def installed_tool(path: Path, root: Path) -> bool:
    """A runner given by path counts if it lives outside the project, or in an installed environment inside it
    (a virtualenv's bin folder, node_modules/.bin), not if it's a file the project itself contains."""
    full = (root / path).resolve() if not path.is_absolute() else path.resolve()
    if not full.is_relative_to(root.resolve()):
        return True
    if "node_modules" in full.parts:
        return True
    return any((parent / "pyvenv.cfg").is_file() for parent in full.parents if parent.is_relative_to(root.resolve()))


def detect_runner(cmd: list[str], root: Path | None = None) -> str | None:
    """The test runner a command runs, judged from the command itself, never from its output: a script can print
    anything, so only a real runner's own count of tests can become evidence."""
    args = list(cmd)
    while args and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", args[0]):  # leading VAR=value assignments
        args.pop(0)
    while args:
        names = [Path(a).name.lower().removesuffix(".exe") for a in args]
        wrapper = next((w for w in WRAPPERS if tuple(names[:len(w)]) == w), None)
        if not wrapper:
            break
        args = args[len(wrapper):]
        while args and args[0].startswith("-"):
            args.pop(0)
    if not args:
        return None
    if root and ("/" in args[0] or "\\" in args[0]) and not installed_tool(Path(args[0]), root):
        return None  # `./pytest` could be any script the project contains
    exe = Path(args[0]).name.lower().removesuffix(".exe")
    if exe in DIRECT:
        return DIRECT[exe]
    if re.fullmatch(r"python(3(\.\d+)?)?|py", exe) and len(args) > 2 and args[1] == "-m":
        return {"pytest": "pytest", "unittest": "unittest"}.get(args[2])
    if exe == "go" and args[1:2] == ["test"]:
        return "go"
    # JavaScript runners built into the runtime (Gate B: a plain Node project's 23 passing tests counted as a report).
    if exe == "node" and "--test" in args[1:]:
        return "node"
    if exe in ("bun", "deno") and args[1:2] == ["test"]:
        return exe
    if exe == "cargo" and args[1:2] == ["test"]:
        return "cargo"
    if exe in ("npm", "pnpm", "yarn", "bun") and args[1:] in (["test"], ["run", "test"]) and root:
        # `npm test` runs the project's own script; it counts only when that script is a runner by itself.
        try:
            script = json.loads((root / "package.json").read_text(encoding="utf-8"))["scripts"]["test"]
        except (OSError, ValueError, KeyError, TypeError):
            return None
        if not re.search(r"[;&|`$]", script):
            return detect_runner(shlex.split(script))
    return None


def launch(cmd: list[str]) -> str:
    """How a command starts its test runner, without the tests and options it passes: `uv run pytest`,
    `python3 -m pytest`, `npm test`. Two commands that start it differently may not both work on this computer."""
    words = list(cmd)
    while words and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0]):
        words.pop(0)
    for i, word in enumerate(words):
        name = Path(word).name.lower().removesuffix(".exe")
        after = words[i + 1:i + 2]
        if name in DIRECT:
            return shlex.join(words[:i + 1])
        if word == "-m" and after and after[0] in ("pytest", "unittest"):
            return shlex.join(words[:i + 2])
        if name == "node" and "--test" in words[i + 1:]:
            return shlex.join(words[:i + 1] + ["--test"])
        if name in ("go", "cargo", "npm", "pnpm", "yarn", "bun", "deno") and after == ["test"]:
            return shlex.join(words[:i + 2])
        if name in ("npm", "pnpm", "yarn", "bun") and words[i + 1:i + 3] == ["run", "test"]:
            return shlex.join(words[:i + 3])
    return shlex.join(words)


def summarise(runner: str | None, output: str, exit_code: int) -> tuple[int, str]:
    """(number of tests that ran, plain summary)."""
    passed = failed = 0
    if runner == "pytest":
        passed = sum(int(x) for x in re.findall(r"(\d+) passed", output[-4000:]))
        failed = sum(int(x) for x in re.findall(r"(\d+) (?:failed|errors?)\b", output[-4000:]))
        if not passed and not failed:
            # Run quietly twice over (`-qq`, or `-q` on top of a project's own `addopts = "-q"`), pytest prints only its
            # progress lines (".F.s [100%]"), no summary: each dot passed, each F or E failed.
            marks = "".join(m.group(1) for m in re.finditer(r"^([.FEsxX]+)\s*\[\s*\d+%\]\s*$", output, re.M))
            passed, failed = marks.count("."), marks.count("F") + marks.count("E")
    elif runner == "unittest":
        m = re.search(r"Ran (\d+) tests?", output)
        ran = int(m.group(1)) if m else 0
        fm = re.search(r"FAILED \((?:failures=(\d+))?(?:, )?(?:errors=(\d+))?", output)
        failed = sum(int(x or 0) for x in fm.groups()) if fm else 0
        passed = ran - failed
    elif runner in ("jest", "vitest"):
        m = re.search(r"Tests:?\s+(?:(\d+) failed[,| ]+)?(\d+) passed", output)
        if m:
            failed, passed = int(m.group(1) or 0), int(m.group(2))
    elif runner == "node":
        p = re.findall(r"^(?:ℹ|#)\s*pass (\d+)", output, re.M)
        f = re.findall(r"^(?:ℹ|#)\s*fail (\d+)", output, re.M)
        passed, failed = int(p[-1]) if p else 0, int(f[-1]) if f else 0
    elif runner == "bun":
        p = re.findall(r"^\s*(\d+) pass\b", output, re.M)
        f = re.findall(r"^\s*(\d+) fail\b", output, re.M)
        passed, failed = int(p[-1]) if p else 0, int(f[-1]) if f else 0
    elif runner == "deno":
        m = re.findall(r"\|\s*(\d+) passed\b[^|\n]*\|\s*(\d+) failed", output)
        if m:
            passed, failed = int(m[-1][0]), int(m[-1][1])
    elif runner == "go":
        passed = len(re.findall(r"^\s*--- PASS", output, re.M))
        failed = len(re.findall(r"^\s*--- FAIL", output, re.M))
        if not passed and not failed and exit_code == 0:
            passed = len(re.findall(r"^ok\s", output, re.M))
    elif runner == "cargo":
        for p, f in re.findall(r"test result: \w+\. (\d+) passed; (\d+) failed", output):
            passed, failed = passed + int(p), failed + int(f)
    tests = passed + failed
    if runner and tests:
        if exit_code == 0:
            return tests, f"{passed} automated test{'s' if passed != 1 else ''} passed"
        if failed > tests:  # unittest counts each failing subtest; "2 ran, 3 failed" read as nonsense
            return tests, (f"{tests} automated test{'s' if tests != 1 else ''} ran; {failed} checks inside them failed "
                           "(subtests counted)")
        return tests, f"{tests} automated test{'s' if tests != 1 else ''} ran, {failed or 'some'} failed"
    return 0, "Check command succeeded" if exit_code == 0 else "Check command failed"


def couldnt_run(root: Path, runner: str | None, output: str, exit_code: int) -> str | None:
    """Why a check couldn't run here at all, or None: the command or a library it needs isn't installed, or the runner
    found no tests. Such a run proves nothing either way, so it mustn't read as "Check now fails" (Gate B: an adopted
    project whose libraries aren't installed showed red on the owner's first visit). Only when no test passed, and a
    missing module counts only when it isn't one of the project's own (a broken import of its own code is a failure)."""
    if exit_code == 0 or re.search(r"\b[1-9]\d* passed\b", output):
        return None
    if exit_code in (126, 127) or re.search(r"command not found|is not recognized as an internal or external command", output):
        return "the command isn't installed here"
    for name in re.findall(r"No module named '?([\w.]+)'?", output):
        top = name.split(".")[0]
        if not any((base / top).is_dir() or (base / f"{top}.py").is_file() for base in (root, root / "src")):
            return f"a library it needs isn't installed here ({top})"
    if m := re.search(r"Cannot find module '([^'./][^']*)'", output):
        return f"a library it needs isn't installed here ({m.group(1)})"
    if runner == "pytest" and exit_code == 5:
        return "the test runner found no tests"
    return None


def interpreter(cmd: list[str]) -> str | None:
    """What ran the tests, with its version ("Python 3.12.4", "Node v20.11.0"): a result can depend on it, and the
    project's CI may use another one."""
    import shutil
    exe = cmd[0] if cmd else ""
    name = Path(exe).name.lower()
    if name.startswith(("python", "py.exe")) or name == "py":
        probe = [exe, "--version"]
    elif name in ("pytest", "py.test"):
        found = shutil.which(exe)
        first = Path(found).read_text(encoding="utf-8", errors="replace").splitlines()[:1] if found and Path(found).is_file() else []
        shebang = first[0][2:].strip().split() if first and first[0].startswith("#!") else []
        probe = shebang + ["--version"] if shebang else None
    elif name in ("node", "npm", "npx", "jest", "vitest", "yarn", "pnpm"):
        probe = ["node", "--version"]
    else:
        probe = None
    if not probe:
        return None
    try:
        r = subprocess.run(probe, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    said = (r.stdout or r.stderr).strip().splitlines()
    return (("Node " if probe[0] == "node" else "") + said[0]) if said else None


def redact(cmd: list[str]) -> str:
    return SECRET_ARG.sub(lambda m: m.group(1) + "[hidden]", shlex.join(cmd))


def run_check(store: Store, covers: list[str], cmd: list[str], steps: list[int] | None = None, on: str = "local",
              recheck: bool = False) -> dict:
    if not cmd:
        raise LaeError("Give the check command after `--`, for example `lae verify --covers BK-4 -- pytest tests/test_cancel.py`.")
    root = store.p.root
    # A requirement gets its paths at its first checkpoint, after this check runs, so the receipt also keeps the
    # content of every changed file: status then compares exactly the files that were committed (status.py).
    changed = [f for f in gitops.staged_files(root) + gitops.unstaged_changes(root)
               if not f.startswith(".lae/") and not gitops.generated(f)]
    covered = {}
    for rid in covers:
        doc, block = store.find_block(rid)
        files = gitops.blobs(root, block.items("paths") + changed)
        covered[rid] = {"hash": text_hash(block), "files": files, "steps": steps or []}
    started = ids.now_iso()
    t0 = time.monotonic()
    try:
        proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError as e:
        raise LaeError(f"Couldn't run `{cmd[0]}`: {e.strerror}") from e
    output = (proc.stdout or "") + (proc.stderr or "")
    runner = detect_runner(cmd, root)
    tests, summary = summarise(runner, output, proc.returncode)
    unrun = couldnt_run(root, runner, output, proc.returncode)
    if unrun:
        tests, summary = 0, f"Couldn't run here: {unrun}"
    ev_id = ids.dated("EV")
    month = f"20{ev_id.split('-')[1][:2]}-{ev_id.split('-')[1][2:4]}"
    receipt = {
        "id": ev_id, "command": redact(cmd), "cwd": ".", "runner": runner, "tests": tests,
        "started": started, "started_ns": time.time_ns(), "ended": ids.now_iso(), "seconds": round(time.monotonic() - t0, 2),
        "exit": proc.returncode, "summary": summary, **({"unrun": unrun} if unrun else {}),
        # Where it ran, never who: a git user name in a tracked receipt would publish it with the repository.
        "on": on if on != "local" else "this computer", "interpreter": interpreter(cmd),
        "covers": covered,
        "head": gitops.git(root, "rev-parse", "--verify", "-q", "HEAD", check=False).strip() or None,
        "lae_version": __version__, "output_sha256": hashlib.sha256(output.encode()).hexdigest(),
        "output_bytes": len(output.encode()), "recheck": recheck, "superseded_by": None,
    }
    write_json(store.lae / "evidence" / month / f"{ev_id}.json", receipt)
    (store.p.local / "evidence").mkdir(parents=True, exist_ok=True)
    (store.p.local / "evidence" / f"{ev_id}.txt").write_text(output, encoding="utf-8")
    store.__dict__.pop("receipts", None)
    return receipt


def _affected(store: Store, receipt: dict, rid: str, doc, block, changed: list[str]) -> bool:
    """Whether a requirement's code changed since its receipt ran, counting what status counts. `changed`: the files
    changed since the receipt's commit, in a commit or not yet, deleted and moved files included (today's file list
    no longer names those). A project-wide file (`staleness.global_paths`) that changed affects every requirement. Its
    own `paths:` are compared file by file. One with none follows the parts it's linked to: any path their globs claim
    that changed."""
    root = store.p.root
    wide = sorted({f for f in changed if project_wide(f, store.settings["staleness"]["global_paths"])})
    if wide and changed_since(root, receipt, rid, wide):
        return True
    paths = block.items("paths")
    if paths:
        return changed_since(root, receipt, rid, paths)
    from .mapping import claims, effective_paths
    linked = set(doc.meta.get("parts") or []) | set(block.items("parts"))
    globs = [g for part in store.parts if part.meta.get("id") in linked for g in effective_paths(store, part)]
    return any(claims(g, f) for f in changed for g in globs)


def recheck(store: Store, affected_only: bool, allow_any: bool) -> list[dict]:
    """Re-run the newest receipt of each requirement; affected-only keeps those whose files changed since."""
    root = store.p.root
    latest: dict[str, dict] = {}
    for r in store.receipts:
        # Only a recognised runner's receipt is re-run (or stands for a requirement) unless --allow-any.
        if r.get("superseded_by") or not (r.get("runner") or allow_any):
            continue
        for rid in r.get("covers", {}):
            if rid not in latest or receipt_order(r) > receipt_order(latest[rid]):
                latest[rid] = r
    todo: dict[str, tuple[dict, list[str]]] = {}
    # Asked once per receipt commit, not once per requirement: a project has hundreds of requirements.
    uncommitted: list[str] = gitops.unstaged_changes(root, check=False) if affected_only else []
    since: dict[str, list[str]] = {}
    for rid, r in latest.items():
        try:
            _doc, block = store.find_block(rid)
        except LaeError:
            continue
        if affected_only:
            head = r.get("head")
            if head and head not in since:
                since[head] = [f for f in gitops.git(root, "diff", "--name-only", "--no-renames", head, check=False).split("\n")
                               + uncommitted if f]
            if not _affected(store, r, rid, _doc, block, since.get(head, [])):
                continue
        todo.setdefault(r["id"], (r, []))[1].append(rid)
    results = []
    for ev_id, (r, rids) in todo.items():
        cmd = shlex.split(r["command"])
        if "[hidden]" in r["command"]:
            print(f"Skipped {ev_id}: its command contains a hidden secret; run it again with `lae verify`.")
            continue
        if not allow_any and not detect_runner(cmd, root):
            print(f"Skipped {ev_id}: `{r['command']}` isn't a recognised test runner (use --allow-any to run it).")
            continue
        print(f"Re-running for {', '.join(rids)}: {r['command']}")
        new = run_check(store, rids, cmd, steps=next(iter(r["covers"].values())).get("steps"), on="local", recheck=True)
        r["superseded_by"] = new["id"]
        path = r.pop("_path")
        path.write_text(json.dumps(r, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        results.append(new)
    return results


def output_of(store: Store, ev_id: str) -> str | None:
    path = store.p.local / "evidence" / f"{ev_id}.txt"
    return path.read_text(encoding="utf-8") if path.is_file() else None


def prune_old_output(store: Store) -> None:
    keep_days = store.settings["limits"]["evidence_keep_days"]
    cutoff = time.time() - keep_days * 86400
    for path in (store.p.local / "evidence").glob("*.txt"):
        if path.stat().st_mtime < cutoff:
            path.unlink()

