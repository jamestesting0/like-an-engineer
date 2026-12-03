"""What the code lets people do, and what it needs to run, read from the project's files (model.md §11, §3).

A map can give every file a part and still leave out a whole command: the entry points found here are what each part's
"What people can do here" must name. The environment found here is what the brief's "What it needs to run" must say.
Both are found with patterns for common stacks, so they are a floor, not the whole truth: the agent still reads the
code. Settings are found by name only; a value is never read from code or printed."""

from __future__ import annotations

import json
import os
import re
import tomllib
from pathlib import Path

from . import gitops

CODE = (".py", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx")
SKIP = re.compile(r"(^|/)(node_modules|vendor|dist|build|\.venv|venv|site-packages|__pycache__)/|^\.lae/")
NOTE = ("Found with patterns for common stacks: slash and text commands (interactions.py, discord.py, py-cord), web "
        "routes and pages (Flask, FastAPI, Django, Express, Next.js), command-line commands (click, typer, argparse), "
        "scheduled jobs, buttons and forms, and package scripts. Read the code for anything else people or other "
        "systems start: message or event handlers, webhooks in other frameworks, queues.")


def sources(root: Path, files: list[str] | None = None) -> dict[str, str]:
    """The text of each tracked file worth reading for entry points and settings (code, package.json, .env examples)."""
    out = {}
    for rel in files if files is not None else gitops.tracked_files(root):
        name = rel.rsplit("/", 1)[-1]
        if SKIP.search(rel) or not (rel.endswith(CODE) or name == "package.json" or name.startswith(".env.")):
            continue
        path = root / rel
        try:
            if path.stat().st_size > 1_000_000:
                continue
            out[rel] = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
    return out


# ----- entry points -----

def _line(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def _args(text: str, open_paren: int) -> tuple[str, int]:
    """The text inside the call whose `(` is at `open_paren`, and the index after its `)`; quotes are skipped."""
    depth, i, quote = 0, open_paren, ""
    while i < len(text):
        c = text[i]
        if quote:
            if c == "\\":
                i += 1
            elif c == quote:
                quote = ""
        elif c in "\"'`":
            quote = c
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
            if depth == 0:
                return text[open_paren + 1:i], i + 1
        i += 1
    return text[open_paren + 1:], len(text)


def _kw(args: str, *names: str) -> str | None:
    for name in names:
        m = re.search(rf"\b{name}\s*=\s*[rf]?[\"']([^\"']+)[\"']", args)
        if m:
            return m.group(1)
    return None


def _first(args: str) -> str | None:
    """The call's first argument when it is a string, or the string inside a first `re.compile(…)`."""
    m = re.match(r"\s*(?:re\.compile\(\s*)?[rf]?[\"']([^\"']+)[\"']", args)
    return m.group(1) if m else None


def _def_after(text: str, index: int) -> str | None:
    m = re.compile(r"(?:async\s+)?def\s+(\w+)").search(text, index)
    return m.group(1) if m else None


def _groups(text: str) -> dict[str, tuple[str, str | None, int]]:
    """Command groups held in variables: `base = SlashCommand(name="data")`, `edit = base.group(name="edit")`,
    `stock = app_commands.Group(name="stock")`, `deliveries = SlashCommandGroup("deliveries")`: each variable's
    command path, the variable it hangs from, and where."""
    groups: dict[str, tuple[str, str | None, int]] = {}
    for m in re.finditer(r"^[ \t]*(\w+)\s*=\s*(?:([\w.]+)\.)?(SlashCommand|Group|SlashCommandGroup|group|create_group)\(",
                         text, re.M):
        var, owner, call = m.group(1), m.group(2) or "", m.group(3)
        args, _end = _args(text, m.end() - 1)
        name = _kw(args, "name") or _first(args)
        if not name:
            continue
        if call == "group" and owner in groups:
            groups[var] = (f"{groups[owner][0]} {name}", owner, m.start(1))
        elif call != "group":
            groups[var] = (f"/{name}", None, m.start(1))
    return groups


def _imported(rel: str, text: str, groups_of: dict[str, dict]) -> dict[str, tuple[str, str]]:
    """The command groups this file imports from another file (`from shop.commands.groups import base, admin_group`):
    each local name → (the defining file, its name there). A group defined once and used across files is common."""
    package = rel.rsplit("/", 1)[0].split("/") if "/" in rel else []
    out = {}
    for m in re.finditer(r"^[ \t]*from\s+(\.*)([\w.]*)\s+import\s+(\([^)]*\)|[^\n]+)", text, re.M):
        dots, module, names = len(m.group(1)), m.group(2), m.group(3).strip("()")
        base = package[:len(package) - dots + 1] if dots else []
        stem = "/".join(base + (module.split(".") if module else []))
        # An absolute import may start below the repository's top (`src/shop/…` imported as `shop.…`).
        source = next((c for c in groups_of for end in (f"{stem}.py", f"{stem}/__init__.py")
                       if c == end or (not dots and c.endswith("/" + end))), None)
        if not source:
            continue
        for item in names.split(","):
            words = item.split("#")[0].split()
            if words and words[0] in groups_of[source]:
                out[words[-1] if len(words) == 3 and words[1] == "as" else words[0]] = (source, words[0])
    # `import shop.commands.groups as groups`, then `@groups.base.subcommand(…)` or `base = groups.base`.
    for m in re.finditer(r"^[ \t]*import\s+([\w.]+)\s+as\s+(\w+)", text, re.M):
        stem = m.group(1).replace(".", "/")
        source = next((c for c in groups_of if c in (f"{stem}.py", f"{stem}/__init__.py")
                       or c.endswith((f"/{stem}.py", f"/{stem}/__init__.py"))), None)
        if source:
            out |= {f"{m.group(2)}.{var}": (source, var) for var in groups_of[source]}
    for m in re.finditer(r"^[ \t]*(\w+)\s*=\s*(\w+\.\w+)\s*$", text, re.M):
        if m.group(2) in out:
            out[m.group(1)] = out[m.group(2)]
    return out


def _python(rel: str, text: str, groups_of: dict[str, dict], used: set[tuple[str, str]]) -> list[dict]:
    found: list[dict] = []

    def add(kind: str, name: str, at: int) -> None:
        found.append({"kind": kind, "name": name, "file": rel, "line": _line(text, at)})

    # Each name a decorator can hang from: this file's groups, and those it imports. (file, name) marks one used.
    groups = {var: (rel, var) for var in groups_of.get(rel, {})} | _imported(rel, text, groups_of)

    def path_of(var: str) -> str:
        source, name = groups[var]
        return groups_of[source][name][0]

    def mark(var: str) -> None:
        source, name = groups[var]
        while name:
            used.add((source, name))
            name = groups_of[source][name][1]

    typer_apps = {m.group(1) for m in re.finditer(r"^[ \t]*(\w+)\s*=\s*typer\.Typer\(", text, re.M)}
    # A click group is the function under `@click.group()`; its commands are `@<that function>.command()`.
    click_groups = {m.group(1) for m in re.finditer(r"@(?:click|\w+)\.group\([^)]*\)\s*\n(?:\s*@.*\n)*\s*def\s+(\w+)", text)}

    for m in re.finditer(r"^[ \t]*@([\w.]+)\(", text, re.M):
        deco = m.group(1)
        args, end = _args(text, m.end() - 1)
        head, _, last = deco.rpartition(".")
        if last == "subcommand" and head in groups:
            group = _kw(args, "group_name")
            sub = _kw(args, "sub_cmd_name", "name") or _first(args) or _def_after(text, end)
            add("command", " ".join(x for x in (path_of(head), group, sub) if x), m.start())
            mark(head)
        elif last == "command" and head in groups:
            add("command", f"{path_of(head)} {_kw(args, 'name') or _first(args) or _def_after(text, end)}", m.start())
            mark(head)
        elif last == "slash_command" or deco.endswith("app_commands.command") or deco.endswith("tree.command"):
            name = _kw(args, "name") or _first(args) or _def_after(text, end)
            add("command", " ".join(x for x in (f"/{name}", _kw(args, "group_name"), _kw(args, "sub_cmd_name")) if x), m.start())
        elif last in ("command", "hybrid_command") and head in ("commands", "bot", "client"):
            add("command", _kw(args, "name") or _first(args) or _def_after(text, end), m.start())
        elif (deco == "click.command" or (last == "command" and (head in click_groups or head in typer_apps))):
            add("cli", _kw(args, "name") or _first(args) or (_def_after(text, end) or "").replace("_", "-"), m.start())
        elif last in ("component_callback", "modal_callback") and _first(args):
            add("button", _first(args), m.start())
        elif deco.endswith("Task.create") or deco == "tasks.loop" or last in ("scheduled_job",) or \
                (last == "task" and head.endswith("scheduler")):
            add("job", _def_after(text, end) or deco, m.start())
        elif last in ("route", "get", "post", "put", "patch", "delete", "websocket", "api_route") and (path := _first(args)) \
                and path.startswith("/"):
            if last == "route":
                methods = re.search(r"methods\s*=\s*[\[(]\s*[\"'](\w+)", args)
                method = methods.group(1).upper() if methods else "GET"
            else:
                method = "WEBSOCKET" if last == "websocket" else "GET" if last == "api_route" else last.upper()
            add("route", f"{method} {path}", m.start())
    if rel.rsplit("/", 1)[-1] == "urls.py":
        for m in re.finditer(r"\b(?:re_)?path\(\s*r?[\"']([^\"']*)[\"']", text):
            add("route", "/" + m.group(1).lstrip("^").rstrip("$"), m.start())
    for m in re.finditer(r"\.add_parser\(\s*[\"']([^\"']+)[\"']", text):
        add("cli", m.group(1), m.start())
    for m in re.finditer(r"\.add_job\(\s*([A-Za-z_][\w.]*)", text):
        add("job", m.group(1).rsplit(".", 1)[-1], m.start())
    return found


ROUTER = r"(?:app|router|server|fastify|routes|\w*Router|\w*App)"


def _javascript(rel: str, text: str) -> list[dict]:
    found = []
    for m in re.finditer(rf"\b{ROUTER}\.(get|post|put|patch|delete|all)\(\s*[\"'`](/[^\"'`]*)[\"'`]", text):
        found.append({"kind": "route", "name": f"{m.group(1).upper().replace('ALL', 'ANY')} {m.group(2)}", "file": rel,
                      "line": _line(text, m.start())})
    return found


def _files_as_routes(rel: str) -> dict | None:
    """A Next.js page or route given by where its file is: `pages/menu.tsx` is /menu, `app/orders/[id]/page.tsx`
    /orders/[id], `pages/api/…` and `app/…/route.ts` are routes."""
    if m := re.search(r"(?:^|/)pages/(.+)\.(?:jsx?|tsx?)$", rel):
        path = m.group(1)
        if any(seg.startswith("_") for seg in path.split("/")):
            return None
        path = "/" + re.sub(r"(^|/)index$", "", path)
        return {"kind": "route" if path.startswith("/api/") or path == "/api" else "page", "name": path.rstrip("/") or "/",
                "file": rel, "line": 1}
    if m := re.search(r"(?:^|/)app/((?:[^/]+/)*)(page|route)\.(?:jsx?|tsx?)$", rel):
        segments = [s for s in m.group(1).split("/") if s and not (s.startswith("(") and s.endswith(")"))]
        return {"kind": "page" if m.group(2) == "page" else "route", "name": "/" + "/".join(segments), "file": rel, "line": 1}
    return None


def find_entry_points(texts: dict[str, str], files: list[str]) -> list[dict]:
    found: list[dict] = []
    groups_of = {rel: _groups(text) for rel, text in texts.items() if rel.endswith(".py")}
    used: set[tuple[str, str]] = set()
    for rel, text in texts.items():
        if rel.endswith(".py"):
            found += _python(rel, text, groups_of, used)
        elif rel.endswith(CODE):
            found += _javascript(rel, text)
        elif rel.rsplit("/", 1)[-1] == "package.json":
            try:
                scripts = json.loads(text).get("scripts") or {}
            except (json.JSONDecodeError, AttributeError):
                continue
            for key in scripts:
                found.append({"kind": "script", "name": f"npm run {key}", "file": rel,
                              "line": _line(text, max(text.find(f'"{key}"'), 0))})
    # A command nothing hangs a subcommand from is a command itself.
    for rel, groups in groups_of.items():
        for var, (path, parent, at) in groups.items():
            if parent is None and (rel, var) not in used:
                found.append({"kind": "command", "name": path, "file": rel, "line": _line(texts[rel], at)})
    for rel in files:
        if not SKIP.search(rel) and (entry := _files_as_routes(rel)):
            found.append(entry)
    unique = {(e["kind"], e["name"], e["file"]): e for e in found}
    return sorted(unique.values(), key=lambda e: (e["file"], e["line"], e["name"]))


def _key(entry: dict) -> str:
    """What a part page's line names an entry point by: its command, path, script, job or button id."""
    return entry["name"].split(" ", 1)[1] if entry["kind"] == "route" and " " in entry["name"] else entry["name"]


def _normal(text: str) -> str:
    return " ".join(text.replace("`", " ").lower().split())


def is_named(entry: dict, text: str) -> bool:
    return bool(re.search(rf"(?<![\w/-]){re.escape(_normal(_key(entry)))}(?![\w-])", text))


def entry_points(store, texts: dict[str, str] | None = None) -> list[dict]:
    """Every entry point found in the code, each with the part that owns its file and whether any part page's
    "What people can do here" names it."""
    from .mapping import owners
    root = store.p.root
    files = gitops.tracked_files(root)
    ignore = store.settings["map"]["ignore"]
    files = [f for f in files if not gitops.matches(f, ignore)]
    texts = sources(root, files) if texts is None else {k: v for k, v in texts.items() if k in set(files)}
    owner = {f: claim[0] for f, claim in owners(store).items()}
    named = _normal(" ".join(p.section("What people can do here") for p in store.parts))
    found = find_entry_points(texts, files)
    for e in found:
        e["part"] = owner.get(e["file"])
        e["named"] = is_named(e, named)
    return found


# ----- environment -----

ENV_FILES = re.compile(r"^(setup\.py|setup\.cfg)$|(^|/)(pyproject\.toml|Pipfile(\.lock)?|poetry\.lock|uv\.lock|environment\.ya?ml"
                       r"|requirements[^/]*\.txt|package\.json|package-lock\.json|yarn\.lock|pnpm-lock\.yaml|\.python-version"
                       r"|\.nvmrc|\.node-version|\.tool-versions|runtime\.txt|Procfile|fly\.toml|render\.yaml|vercel\.json"
                       r"|netlify\.toml|app\.yaml|go\.mod|Cargo\.toml|Gemfile|Dockerfile[^/]*|(docker-)?compose[^/]*\.ya?ml"
                       r"|\.gitlab-ci\.yml|\.env\.(example|sample|template))$|^\.github/(workflows/[^/]+|actions/.+/action)\.ya?ml$")
# Libraries that talk to an outside service, by the service's name.
SERVICES = {"pymongo": "MongoDB", "motor": "MongoDB", "beanie": "MongoDB", "mongoengine": "MongoDB", "mongoose": "MongoDB",
            "mongodb": "MongoDB", "psycopg": "PostgreSQL", "psycopg2": "PostgreSQL", "psycopg2-binary": "PostgreSQL",
            "asyncpg": "PostgreSQL", "pg": "PostgreSQL", "mysqlclient": "MySQL", "pymysql": "MySQL", "mysql2": "MySQL",
            "redis": "Redis", "ioredis": "Redis", "boto3": "AWS", "stripe": "Stripe", "openai": "OpenAI",
            "anthropic": "Anthropic", "@anthropic-ai/sdk": "Anthropic", "sendgrid": "SendGrid", "@sendgrid/mail": "SendGrid",
            "twilio": "Twilio", "resend": "Resend", "supabase": "Supabase", "@supabase/supabase-js": "Supabase",
            "firebase-admin": "Firebase", "firebase": "Firebase", "sentry-sdk": "Sentry", "@sentry/node": "Sentry",
            "discord.py": "Discord", "py-cord": "Discord", "discord-py-interactions": "Discord", "nextcord": "Discord",
            "disnake": "Discord", "discord.js": "Discord", "python-telegram-bot": "Telegram", "slack-sdk": "Slack",
            "slack_bolt": "Slack", "google-cloud-storage": "Google Cloud"}
HINTS = [("MONGO", "MongoDB"), ("POSTGRES", "PostgreSQL"), ("REDIS", "Redis"), ("DATABASE_URL", "a database"),
         ("DB_URL", "a database"), ("STRIPE", "Stripe"), ("SENTRY", "Sentry"), ("AWS_", "AWS"), ("OPENAI", "OpenAI"),
         ("ANTHROPIC", "Anthropic"), ("SMTP", "an email service"), ("DISCORD", "Discord"), ("TELEGRAM", "Telegram"),
         ("SLACK", "Slack")]
# Set by the system or the CI service, not by whoever runs the project.
SYSTEM = {"PATH", "HOME", "USER", "USERNAME", "USERPROFILE", "PWD", "SHELL", "TERM", "LANG", "TMPDIR", "TEMP", "TMP",
          "CI", "GITHUB_ACTIONS", "PYTHONPATH", "APPDATA", "LOCALAPPDATA"}
READS = [re.compile(r"\b(?:os\.)?getenv\(\s*(f?)[\"']([A-Za-z_][A-Za-z0-9_]*)(\{?)"),
         re.compile(r"\benviron\.get\(\s*(f?)[\"']([A-Za-z_][A-Za-z0-9_]*)(\{?)"),
         re.compile(r"\benviron\[\s*(f?)[\"']([A-Za-z_][A-Za-z0-9_]*)(\{?)[^\]]*\](?!\s*=[^=])"),
         re.compile(r"\b(?:process|import\.meta)\.env\.()([A-Za-z_][A-Za-z0-9_]*)()"),
         re.compile(r"\bprocess\.env\[\s*()[\"'`]([A-Za-z_][A-Za-z0-9_]*)()"),
         re.compile(r"\bDeno\.env\.get\(\s*()[\"']([A-Za-z_][A-Za-z0-9_]*)()")]


def _package(spec: str) -> str | None:
    m = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9_.\-]*)", spec)
    return m.group(1).lower() if m else None


def environment(root: Path, texts: dict[str, str] | None = None) -> dict:
    """What the project needs to run, as its files show it: dependency, runtime and deployment files, the runtime
    versions they name, the main libraries, the settings read from the environment (by name, with where), and the
    outside services the libraries and setting names point to."""
    files = gitops.tracked_files(root)
    texts = sources(root, files) if texts is None else texts
    found = [f for f in files if ENV_FILES.search(f) and not SKIP.search(f)]

    def read(rel: str) -> str:
        try:
            return (root / rel).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return ""
    runtime: list[str] = []
    libraries: list[str] = []
    # Development and test requirements after the others, so the main libraries come first.
    for rel in sorted(found, key=lambda f: bool(re.search(r"dev|test", f.rsplit("/", 1)[-1]))):
        name = rel.rsplit("/", 1)[-1]
        if rel.startswith(".github/") or name == ".gitlab-ci.yml":
            runtime += [f"{rel}: {m.group(1)} {m.group(2).strip()}" for m in
                        re.finditer(r"\b(python|node)-version:\s*([^\n#]+)", read(rel))]
        elif name in (".python-version", ".nvmrc", ".node-version", "runtime.txt"):
            runtime.append(f"{rel}: {read(rel).strip().splitlines()[0] if read(rel).strip() else '(empty)'}")
        elif name.startswith("Dockerfile"):
            runtime += [f"{rel}: {line.strip()}" for line in read(rel).splitlines() if line.upper().startswith("FROM ")]
        elif name == "pyproject.toml":
            try:
                data = tomllib.loads(read(rel))
            except tomllib.TOMLDecodeError:
                continue
            project = data.get("project") or {}
            if project.get("requires-python"):
                runtime.append(f"{rel} requires-python: {project['requires-python']}")
            libraries += [x for x in map(_package, project.get("dependencies") or []) if x]
            poetry = ((data.get("tool") or {}).get("poetry") or {}).get("dependencies") or {}
            if poetry.get("python"):
                runtime.append(f"{rel} python: {poetry['python']}")
            libraries += [k.lower() for k in poetry if k != "python"]
        elif name.startswith("requirements") and name.endswith(".txt"):
            libraries += [x for x in (_package(line) for line in read(rel).splitlines()
                                      if line.strip() and not line.lstrip().startswith(("#", "-"))) if x]
        elif name == "package.json":
            try:
                data = json.loads(read(rel))
            except json.JSONDecodeError:
                continue
            if (data.get("engines") or {}).get("node"):
                runtime.append(f"{rel} engines.node: {data['engines']['node']}")
            libraries += [k.lower() for k in (data.get("dependencies") or {})]
    variables: dict[str, list[str]] = {}
    for rel, text in texts.items():
        if rel.rsplit("/", 1)[-1].startswith(".env."):
            for i, line in enumerate(text.splitlines(), 1):
                if m := re.match(r"^\s*#?\s*(?:export\s+)?([A-Z][A-Z0-9_]*)\s*=", line):
                    variables.setdefault(m.group(1), []).append(f"{rel}:{i}")
            continue
        for pattern in READS:
            for m in pattern.finditer(text):
                name = m.group(2) + ("*" if m.group(3) else "")
                if name not in SYSTEM:
                    variables.setdefault(name, []).append(f"{rel}:{_line(text, m.start())}")
    libraries = list(dict.fromkeys(libraries))
    services = {SERVICES[lib] for lib in libraries if lib in SERVICES}
    services |= {service for name in variables for hint, service in HINTS if hint in name.upper()}
    return {"files": found, "runtime": runtime, "libraries": libraries,
            "variables": [{"name": n, "places": p} for n, p in sorted(variables.items())], "services": sorted(services)}


def environment_text(env: dict) -> str:
    lines = ["What the project's files say it needs to run (settings by name only; values are never read):", ""]
    lines.append("Files: " + (", ".join(env["files"]) or "none found"))
    lines.append("Runtime: " + ("; ".join(env["runtime"]) or "no version named"))
    libs = env["libraries"]
    lines.append("Libraries: " + (", ".join(libs[:15]) + (f", and {len(libs) - 15} more" if len(libs) > 15 else "") if libs else "none found"))
    lines.append("Outside services (from libraries and setting names): " + (", ".join(env["services"]) or "none found"))
    lines.append(f"Settings read from the environment ({len(env['variables'])}):" if env["variables"] else
                 "Settings read from the environment: none found")
    for v in env["variables"]:
        more = f" and {len(v['places']) - 3} more" if len(v["places"]) > 3 else ""
        lines.append(f"  {v['name']}  ({', '.join(v['places'][:3])}{more})")
    lines += ["", "Write these into the brief's “What it needs to run”: what each setting is for and where it's set, "
              "never its value. Read the code for anything these patterns miss."]
    return "\n".join(lines)
