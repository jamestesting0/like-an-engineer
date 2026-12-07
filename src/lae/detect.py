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
        "systems start: message or event handlers, webhooks in other frameworks, queues. Routes show their full address "
        "where the prefix they're mounted under is written out (Flask's url_prefix, Express's app.use('/api', …)); "
        "one built while the app runs isn't, so check an address that looks short and write the full one on the page.")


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


def _first(args: str) -> str | None:
    """The call's first argument when it is a string, or the string inside a first `re.compile(…)`."""
    m = re.match(r"\s*(?:re\.compile\(\s*)?[rf]?[\"']([^\"']+)[\"']", args)
    return m.group(1) if m else None


def _value(args: str, consts: dict[str, str], *names: str, first: bool = False) -> tuple[str | None, bool]:
    """A keyword argument's text (or the first argument's, with `first`): a string, or a constant this file defines or
    imports (`name=OPEN_DAY`). Anything else is (its name, True): LAE can't read it, so it isn't asked for."""
    for name in names:
        if m := re.search(rf"\b{name}\s*=\s*(?:[rf]?[\"']([^\"']+)[\"']|([A-Za-z_][\w.]*))", args):
            if m.group(1):
                return m.group(1), False
            ident = m.group(2).rsplit(".", 1)[-1]
            return (consts[ident], False) if ident in consts else (ident, True)
    if first:
        if text := _first(args):
            return text, False
        if m := re.match(r"\s*([A-Z_][A-Z0-9_]*)\s*[,)]?", args):
            return (consts[m.group(1)], False) if m.group(1) in consts else (m.group(1), True)
    return None, False


def _def_after(text: str, index: int) -> str | None:
    m = re.compile(r"(?:async\s+)?def\s+(\w+)").search(text, index)
    return m.group(1) if m else None


def _constants(text: str) -> dict[str, str]:
    """Module-level string constants (`OPEN_DAY = "open-day"`), which commands are often named by."""
    return {m.group(1): m.group(2) for m in
            re.finditer(r"^([A-Z_][A-Z0-9_]*)\s*(?::[^=\n]+)?=\s*[\"']([^\"'\n]+)[\"']\s*$", text, re.M)}


def _groups(text: str, consts: dict[str, str]) -> dict[str, list[tuple[int, str, str | None]]]:
    """Command groups held in variables: `base = SlashCommand(name="data")`, `edit = base.group(name="edit")`,
    `stock = app_commands.Group(name="stock")`, `deliveries = SlashCommandGroup("deliveries")`. A variable can be
    reused for the next group (`g = base.group(name="delete")`, later `g = base.group(name="export")`), so each keeps
    every definition: (where, command path, the variable it hangs from)."""
    groups: dict[str, list[tuple[int, str, str | None]]] = {}
    for m in re.finditer(r"^[ \t]*(\w+)\s*=\s*(?:([\w.]+)\.)?(SlashCommand|Group|SlashCommandGroup|group|create_group)\(",
                         text, re.M):
        var, owner, call = m.group(1), m.group(2) or "", m.group(3)
        args, _end = _args(text, m.end() - 1)
        name, _unread = _value(args, consts, "name", first=True)
        if not name:
            continue
        if call == "group" and owner in groups:
            above = [d for d in groups[owner] if d[0] < m.start()] or groups[owner]
            groups.setdefault(var, []).append((m.start(), f"{above[-1][1]} {name}", owner))
        elif call != "group":
            groups.setdefault(var, []).append((m.start(), f"/{name}", None))
    return groups


def _imported(rel: str, text: str, known: dict[str, dict]) -> dict[str, tuple[str, str]]:
    """What this file imports from another file whose names `known` holds (command groups, constants): each local
    name → (the defining file, its name there). Groups and names are often defined once and used across files."""
    package = rel.rsplit("/", 1)[0].split("/") if "/" in rel else []
    out = {}
    for m in re.finditer(r"^[ \t]*from\s+(\.*)([\w.]*)\s+import\s+(\([^)]*\)|[^\n]+)", text, re.M):
        dots, module, names = len(m.group(1)), m.group(2), m.group(3).strip("()")
        base = package[:len(package) - dots + 1] if dots else []
        stem = "/".join(base + (module.split(".") if module else []))
        # An absolute import may start below the repository's top (`src/shop/…` imported as `shop.…`).
        source = next((c for c in known for end in (f"{stem}.py", f"{stem}/__init__.py")
                       if c == end or (not dots and c.endswith("/" + end))), None)
        if not source:
            continue
        for item in names.split(","):
            words = item.split("#")[0].split()
            if words and words[0] in known[source]:
                out[words[-1] if len(words) == 3 and words[1] == "as" else words[0]] = (source, words[0])
    # `import shop.commands.groups as groups`, then `@groups.base.subcommand(…)` or `base = groups.base`.
    for m in re.finditer(r"^[ \t]*import\s+([\w.]+)\s+as\s+(\w+)", text, re.M):
        stem = m.group(1).replace(".", "/")
        source = next((c for c in known if c in (f"{stem}.py", f"{stem}/__init__.py")
                       or c.endswith((f"/{stem}.py", f"/{stem}/__init__.py"))), None)
        if source:
            out |= {f"{m.group(2)}.{var}": (source, var) for var in known[source]}
    for m in re.finditer(r"^[ \t]*(\w+)\s*=\s*(\w+\.\w+)\s*$", text, re.M):
        if m.group(2) in out:
            out[m.group(1)] = out[m.group(2)]
    return out


def _event(name: str) -> str:
    """`on_member_add` or `MemberAdd` as words: "member add"."""
    name = re.sub(r"^on_", "", name.rsplit(".", 1)[-1])
    return " ".join(re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).replace("_", " ").lower().split())


def _python(rel: str, text: str, groups_of: dict[str, dict], consts_of: dict[str, dict],
            used: set[tuple[str, str]], prefixes: dict[tuple[str, str], str] | None = None) -> list[dict]:
    found: list[dict] = []
    prefixes = prefixes or {}
    # A route's blueprint, defined here or imported, and the prefix it's mounted under.
    mounted = {var: (rel, var) for (source, var) in prefixes if source == rel} | \
        _imported(rel, text, {source: {var: 1} for (source, var) in prefixes})
    consts = dict(consts_of.get(rel, {}))
    consts |= {local: consts_of[source][name] for local, (source, name) in _imported(rel, text, consts_of).items()}

    def add(kind: str, name: str, at: int, unread: bool = False, **extra) -> None:
        found.append({"kind": kind, "name": name, "file": rel, "line": _line(text, at), **extra,
                      **({"unresolved": True} if unread else {})})

    def value(args: str, *names: str, first: bool = False) -> tuple[str | None, bool]:
        return _value(args, consts, *names, first=first)

    # Each name a decorator can hang from: this file's groups, and those it imports. (file, name) marks one used.
    groups = {var: (rel, var) for var in groups_of.get(rel, {})} | _imported(rel, text, groups_of)

    def path_of(var: str, at: int) -> str:
        source, name = groups[var]
        defs = groups_of[source][name]
        if source == rel:  # the definition above this line: a reused variable names the latest group
            defs = [d for d in defs if d[0] < at] or defs
        return defs[-1][1]

    def mark(var: str) -> None:
        source, name = groups[var]
        while name:
            used.add((source, name))
            name = groups_of[source][name][-1][2]

    typer_apps = {m.group(1) for m in re.finditer(r"^[ \t]*(\w+)\s*=\s*typer\.Typer\(", text, re.M)}
    # A click group is the function under `@click.group()`; its commands are `@<that function>.command()`.
    click_groups = {m.group(1) for m in re.finditer(r"@(?:click|\w+)\.group\([^)]*\)\s*\n(?:\s*@.*\n)*\s*def\s+(\w+)", text)}
    # Flask's own commands (`@app.cli.command()`, `@bp.cli.group()`) run as `flask <name>`: maintainers' scripts.
    flask_groups = {m.group(2): f"flask {m.group(1) or m.group(2)}".replace("_", "-") for m in re.finditer(
        r"@[\w.]*\bcli\.group\(\s*(?:[\"']([\w-]+)[\"'])?[^)]*\)\s*\n(?:\s*@.*\n)*\s*def\s+(\w+)", text)}

    for m in re.finditer(r"^[ \t]*@([\w.]+)\(", text, re.M):
        deco = m.group(1)
        args, end = _args(text, m.end() - 1)
        head, _, last = deco.rpartition(".")
        if last == "subcommand" and head in groups:
            group, unread_group = value(args, "group_name")
            sub, unread_sub = value(args, "sub_cmd_name", "name", first=True)
            add("command", " ".join(x for x in (path_of(head, m.start()), group, sub or _def_after(text, end)) if x),
                m.start(), unread_group or unread_sub)
            mark(head)
        elif last == "command" and head in groups:
            name, unread = value(args, "name", first=True)
            add("command", f"{path_of(head, m.start())} {name or _def_after(text, end)}", m.start(), unread)
            mark(head)
        elif last == "slash_command" or deco.endswith("app_commands.command") or deco.endswith("tree.command"):
            name, unread = value(args, "name", first=True)
            group, unread_group = value(args, "group_name")
            sub, unread_sub = value(args, "sub_cmd_name")
            add("command", " ".join(x for x in (f"/{name or _def_after(text, end)}", group, sub) if x), m.start(),
                unread or unread_group or unread_sub)
        elif last in ("message_context_menu", "user_context_menu", "context_menu", "message_command", "user_command"):
            name, unread = value(args, "name", first=True)
            add("menu", name or _def_after(text, end) or last, m.start(), unread)
        elif last in ("command", "hybrid_command") and head in ("commands", "bot", "client"):
            name, unread = value(args, "name", first=True)
            add("command", name or _def_after(text, end), m.start(), unread)
        elif last == "command" and (head in flask_groups or head.endswith(".cli")):
            name, unread = value(args, "name", first=True)
            name = f"{flask_groups.get(head, 'flask')} {name or (_def_after(text, end) or '').replace('_', '-')}"
            add("cli", name, m.start(), unread, key=name)
        elif (deco == "click.command" or (last == "command" and (head in click_groups or head in typer_apps))):
            name, unread = value(args, "name", first=True)
            add("cli", name or (_def_after(text, end) or "").replace("_", "-"), m.start(), unread)
        elif last in ("component_callback", "modal_callback") and _first(args):
            add("button", _first(args), m.start())
        elif last == "listen" or deco.endswith("Cog.listener"):
            what = re.match(r"\s*[\"']?([A-Za-z_][\w.]*)", args)
            add("event", _event(what.group(1) if what else _def_after(text, end) or "event"), m.start())
        elif deco.endswith("Task.create") or deco == "tasks.loop" or last in ("scheduled_job",) or \
                (last == "task" and head.endswith("scheduler")):
            add("job", _def_after(text, end) or deco, m.start())
        elif last in ("route", "get", "post", "put", "patch", "delete", "websocket", "api_route") and (path := _first(args)) \
                and path.startswith("/"):
            if last == "route":
                methods = re.search(r"methods\s*=\s*[\[(]([^\])]*)", args)
                method = "/".join(re.findall(r"[\"'](\w+)", methods.group(1))).upper() if methods else ""
                method = method or "GET"
            else:
                method = "WEBSOCKET" if last == "websocket" else "GET" if last == "api_route" else last.upper()
            prefix = prefixes.get(mounted.get(head), "")
            add("route", f"{method} {prefix}{path}", m.start(), **({"declared": path} if prefix else {}))
    for m in re.finditer(r"^[ \t]*@(\w+)\.event\s*$", text, re.M):  # discord.py: `@bot.event` over `async def on_…`
        add("event", _event(_def_after(text, m.end()) or "event"), m.start())
    if rel.rsplit("/", 1)[-1] == "urls.py":
        for m in re.finditer(r"\b(?:re_)?path\(\s*r?[\"']([^\"']*)[\"']", text):
            add("route", "/" + m.group(1).lstrip("^").rstrip("$"), m.start())
    parsers = list(re.finditer(r"\.add_parser\(\s*[\"']([^\"']+)[\"']", text))
    for m in parsers:
        add("cli", m.group(1), m.start())
    if not parsers and (m := re.search(r"\bArgumentParser\(", text)):
        # A script with options and no subcommands is one command itself; pages name it by its path.
        add("cli", f"python {rel}", m.start(), key=rel)
    for m in re.finditer(r"\.add_job\(\s*([A-Za-z_][\w.]*)", text):
        add("job", m.group(1).rsplit(".", 1)[-1], m.start())
    return found


ROUTER = r"(?:app|router|server|fastify|routes|\w*Router|\w*App)"


def _javascript(rel: str, text: str, prefix: str = "") -> list[dict]:
    found = []
    for m in re.finditer(rf"\b{ROUTER}\.(get|post|put|patch|delete|all)\(\s*[\"'`](/[^\"'`]*)[\"'`]", text):
        path = m.group(2)
        found.append({"kind": "route", "name": f"{m.group(1).upper().replace('ALL', 'ANY')} {prefix}{path}", "file": rel,
                      "line": _line(text, m.start()), **({"declared": path} if prefix else {})})
    return found


PREFIX_ARG = re.compile(r"url_prefix\s*=\s*[\"']([^\"']*)[\"']")


def _flask_prefixes(python: dict[str, str]) -> dict[tuple[str, str], str]:
    """Each Flask blueprint mounted under a prefix: (its file, its name) → `/auth`. Set where the blueprint is made
    (`Blueprint(…, url_prefix=…)`) or, overriding it, where it's registered (`app.register_blueprint(bp, url_prefix=…)`),
    usually in another file that imports it."""
    made = {rel: {m.group(1): m for m in re.finditer(r"^[ \t]*(\w+)\s*=\s*(?:flask\.)?Blueprint\(", text, re.M)}
            for rel, text in python.items()}
    out = {}
    for rel, found in made.items():
        for var, m in found.items():
            if p := PREFIX_ARG.search(_args(python[rel], m.end() - 1)[0]):
                out[(rel, var)] = p.group(1).rstrip("/")
    known = {rel: found for rel, found in made.items() if found}
    for rel, text in python.items():
        names = {var: (rel, var) for var in made[rel]} | _imported(rel, text, known)
        for m in re.finditer(r"\.register_blueprint\(\s*([\w.]+)", text):
            if (p := PREFIX_ARG.search(_args(text, text.index("(", m.start()))[0])) and m.group(1) in names:
                out[names[m.group(1)]] = p.group(1).rstrip("/")
    return out


JS_IMPORT = re.compile(r"""(?:\bimport\s+(\w+)[^'"\n]*\bfrom\s*|\b(?:const|let|var)\s+(\w+)\s*=\s*require\(\s*)["'](\.[^"'\n]+)["']""")


def _express_prefixes(js: dict[str, str]) -> dict[str, str]:
    """Each file's routes' prefix from where its router is mounted (`app.use('/api', api)`), along the chain of files
    mounting each other's routers. A file mounted in two places, or under a prefix built at run time, gets none."""
    def resolve(rel: str, spec: str) -> str | None:
        base = "/".join(p for p in (rel.rsplit("/", 1)[0] if "/" in rel else "", spec) if p)
        parts: list[str] = []
        for seg in base.split("/"):
            if seg == "..":
                if parts:
                    parts.pop()
            elif seg not in (".", ""):
                parts.append(seg)
        stem = "/".join(parts)
        return next((stem + x for x in ("", ".ts", ".js", ".mjs", ".tsx", ".jsx", "/index.ts", "/index.js") if stem + x in js), None)

    mounts: dict[str, set[tuple[str, str]]] = {}  # child file → {(parent file, prefix)}
    for rel, text in js.items():
        imported = {m.group(1) or m.group(2): f for m in JS_IMPORT.finditer(text) if (f := resolve(rel, m.group(3)))}
        uses = [(m.group(1) or "", m.group(2)) for m in
                re.finditer(r"\.use\(\s*(?:[\"'`](/[^\"'`$]*)[\"'`]\s*,\s*)?(?:[\w.]+\s*,\s*)*(\w+)\s*\)", text)]
        # A router built in this file and mounted under a prefix here (`Router().use('/api', api)`) carries the
        # file's imported routers with it.
        local = next((p for p, name in uses if p and name not in imported), "")
        for p, name in uses:
            if name in imported:
                mounts.setdefault(imported[name], set()).add((rel, (p or local).rstrip("/")))
    prefix: dict[str, str] = {}

    def of(rel: str, seen: frozenset = frozenset()) -> str | None:
        if rel in prefix:
            return prefix[rel]
        parents = mounts.get(rel)
        if not parents:
            return ""
        found = {(of(parent, seen | {rel}) if parent not in seen else None, p) for parent, p in parents}
        whole = {None if above is None else above + p for above, p in found}
        prefix[rel] = whole.pop() if len(whole) == 1 and None not in whole else None
        return prefix[rel]
    return {rel: p for rel in js if (p := of(rel))}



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
    python = {rel: text for rel, text in texts.items() if rel.endswith(".py")}
    consts_of = {rel: _constants(text) for rel, text in python.items()}
    groups_of = {rel: _groups(text, consts_of[rel] | {local: consts_of[source][name] for local, (source, name)
                                                       in _imported(rel, text, consts_of).items()})
                 for rel, text in python.items()}
    used: set[tuple[str, str]] = set()
    flask = _flask_prefixes(python)
    express = _express_prefixes({rel: text for rel, text in texts.items() if rel.endswith(CODE) and not rel.endswith(".py")})
    for rel, text in texts.items():
        if rel.endswith(".py"):
            found += _python(rel, text, groups_of, consts_of, used, flask)
        elif rel.endswith(CODE):
            found += _javascript(rel, text, express.get(rel, ""))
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
        for var, defs in groups.items():
            for at, path, parent in defs:
                if parent is None and (rel, var) not in used:
                    found.append({"kind": "command", "name": path, "file": rel, "line": _line(texts[rel], at)})
    for rel in files:
        if not SKIP.search(rel) and (entry := _files_as_routes(rel)):
            found.append(entry)
    unique = {(e["kind"], e["name"], e["file"]): e for e in found}
    return sorted(unique.values(), key=lambda e: (e["file"], e["line"], e["name"]))


def _key(entry: dict) -> str:
    """What a part page's line names an entry point by: its command, path, script, job or menu name."""
    if entry.get("key"):
        return entry["key"]
    return entry["name"].split(" ", 1)[1] if entry["kind"] == "route" and " " in entry["name"] else entry["name"]


def _normal(text: str) -> str:
    return " ".join(text.replace("`", " ").lower().split())


def is_named(entry: dict, text: str) -> bool:
    keys = {_normal(_key(entry))} | ({_normal(entry["declared"])} if entry.get("declared") else set())
    # A route's prefix may be added where it's mounted in ways LAE doesn't read, so a page that writes a longer
    # address (`/api/articles`) names it too; one written before LAE read the prefix (`/articles`) still does.
    for key in keys:
        prefix = r"(?:/[^\s/]+)*" if key.startswith("/") and len(key) > 1 else ""
        if re.search(rf"(?<![\w/-]){prefix}{re.escape(key)}(?![\w-])", text):
            return True
    return False


# Who starts an entry point, the order a part page lists them in: commands people use (and the buttons and forms they
# open), jobs that run by themselves (on a timer, or when something happens), scripts maintainers run by hand.
GROUPS = {"command": "People use", "job": "Runs by itself", "script": "Maintainers run by hand"}
MAINTAINER_FOLDERS = re.compile(r"(^|/)(scripts?|tools|bin|dev|devtools|maintenance)/")


def group_of(entry: dict) -> str:
    """`command`, `job` or `script` (GROUPS) for an entry point. A command-line command is a script when it is a
    script run by its path, a package script, or one kept in a scripts or tools folder; otherwise the project is a
    command-line tool and its commands are what people use."""
    kind = entry["kind"]
    if kind in ("job", "event"):
        return "job"
    if kind == "script" or (kind == "cli" and (entry.get("key") or MAINTAINER_FOLDERS.search(entry["file"]))):
        return "script"
    return "command"


# What maintainers type: an interpreter or package runner, a framework's own command-line tool, or a script's path.
SCRIPT_LINE = re.compile(r"^`(?:python3?|uv|pip|poetry|npm|npx|node|pnpm|yarn|bun|deno|bash|sh|make|\./|flask|django-admin|"
                         r"celery|rq|alembic|gunicorn|uvicorn|pytest|prisma|docker|docker-compose|kubectl|rails|rake|"
                         r"bundle|php artisan|cargo|go run|dotnet|mvn|gradle)\b|^`[^`]*\.(?:py|sh|js|ts)\b")
JOB_LINE = re.compile(r"(?i)^(?:every|each|daily|hourly|weekly|monthly|nightly|at |when |whenever|once |on |after |before )")


def line_group(line: str) -> str | None:
    """Which group a line under "What people can do here" is about, from its words: a script when it opens with a
    command maintainers type (`python scripts/backup.py`), a job when it says when it runs ("every morning — …",
    "when someone joins — …"), a command when it opens with what people type or click; None when it can't tell."""
    text = re.sub(r"^\s*[-*]\s+", "", line).strip()
    if not text:
        return None
    if SCRIPT_LINE.search(text):
        return "script"
    if JOB_LINE.search(text):
        return "job"
    return "command" if text.startswith("`") else None


def counted(entry: dict) -> bool:
    """Whether a part page must name it: what people run. A button or form goes with the command that shows it, the
    software's own reactions to events are described in words, and a name LAE couldn't read isn't asked for."""
    return entry["kind"] not in ("button", "event") and not entry.get("unresolved")


def entry_points(store, texts: dict[str, str] | None = None) -> list[dict]:
    """Every entry point found in the code, each with the part that owns its file and whether that part's page names
    it under "What people can do here" (`elsewhere`: the other pages that do). A button or form counts as named when
    a command in its file is, or, in a file with no command, when the owner's page lists what people can do."""
    from .mapping import owners
    root = store.p.root
    files = gitops.tracked_files(root)
    ignore = store.settings["map"]["ignore"]
    files = [f for f in files if not gitops.matches(f, ignore)]
    texts = sources(root, files) if texts is None else {k: v for k, v in texts.items() if k in set(files)}
    owner = {f: claim[0] for f, claim in owners(store).items()}
    pages = {p.meta.get("id"): _normal(p.section("What people can do here")) for p in store.parts}
    # A scheduled job is said in plain words on its line ("every morning — …"); its function's name, which the owner
    # needn't read, goes under How it works, and that is where it is looked for.
    how = {p.meta.get("id"): _normal(p.section("How it works")) for p in store.parts}
    found = find_entry_points(texts, files)
    for e in found:
        e["group"] = group_of(e)
        e["part"] = owner.get(e["file"])
        e["named"] = bool(e["part"]) and (is_named(e, pages.get(e["part"], ""))
                                          or (e["kind"] == "job" and is_named(e, how.get(e["part"], ""))))
        e["elsewhere"] = [pid for pid, text in pages.items() if pid != e["part"] and is_named(e, text)]
    for e in found:
        if e["kind"] == "button":
            beside = [x for x in found if x["file"] == e["file"] and counted(x)]
            e["with"] = [x["name"] for x in beside]
            e["named"] = any(x["named"] for x in beside) if beside else bool(pages.get(e["part"]))
            e["elsewhere"] = []
    return found


def entry_points_text(found: list[dict], titles: dict) -> str:
    """`lae map entrypoints`: each thing people run with whether its part's page names it; buttons and forms counted
    per file under the commands they go with; reactions to events and unreadable names listed apart."""
    shown = [e for e in found if counted(e)]
    lines = [f"{len(shown)} entry point(s) people run; {sum(e['named'] for e in shown)} named on their part's page "
             f"(“What people can do here”), {sum(not e['named'] for e in shown)} not. A page lists them in this order: "
             "what people use, then jobs (no audience: nobody uses them), then maintainers' scripts."]
    for group, heading in GROUPS.items():
        mine = [e for e in shown if e["group"] == group]
        if mine:
            lines.append(f"{heading} ({len(mine)}):")
        for e in mine:
            where = titles.get(e["part"], e["part"]) if e["part"] else "no part"
            other = f"; on {', '.join(e['elsewhere'])}'s page instead" if not e["named"] and e["elsewhere"] else ""
            lines.append(f"  {'named' if e['named'] else 'NOT NAMED'}  {e['kind']:<7} {e['name']}  "
                         f"({e['file']}:{e['line']} · {where}{other})")
    buttons: dict[str, list[dict]] = {}
    for e in found:
        if e["kind"] == "button":
            buttons.setdefault(e["file"], []).append(e)
    for rel, group in buttons.items():
        with_ = group[0]["with"]
        lines.append(f"  {'covered' if group[0]['named'] else 'NOT COVERED'}  {len(group)} buttons and forms in {rel}: "
                     + (f"they go with {', '.join(with_[:3])}{' …' if len(with_) > 3 else ''}" if with_ else
                        "say what they do on the part's page"))
    unread = [e for e in found if e.get("unresolved")]
    if unread:
        lines.append(f"Named by something LAE can't read ({len(unread)}; check the code, not counted):")
        lines += [f"  {e['kind']:<7} {e['name']}  ({e['file']}:{e['line']})" for e in unread]
    events = [e for e in found if e["kind"] == "event"]
    if events:
        lines.append(f"What the software does on its own ({len(events)}; describe the ones people notice, not counted):")
        lines += [f"  reacts to {e['name']}  ({e['file']}:{e['line']})" for e in events]
    return "\n".join(lines)


# ----- environment -----

ENV_FILES = re.compile(r"^(setup\.py|setup\.cfg)$|(^|/)(pyproject\.toml|Pipfile(\.lock)?|poetry\.lock|uv\.lock|environment\.ya?ml"
                       r"|requirements[^/]*\.txt|package\.json|package-lock\.json|yarn\.lock|pnpm-lock\.yaml|\.python-version"
                       r"|\.nvmrc|\.node-version|\.tool-versions|runtime\.txt|Procfile|fly\.toml|render\.yaml|vercel\.json"
                       r"|netlify\.toml|app\.yaml|go\.mod|Cargo\.toml|Gemfile|Dockerfile[^/]*|(docker-)?compose[^/]*\.ya?ml"
                       r"|\.gitlab-ci\.yml|\.env\.(example|sample|template)|[^/]*(setup|install|bootstrap)[^/]*\.(sh|ps1|bat)"
                       r"|Makefile|justfile)$|^\.github/(workflows/[^/]+|actions/.+/action)\.ya?ml$")
# Libraries that talk to an outside service, by the service's name.
SERVICES = {"pymongo": "MongoDB", "motor": "MongoDB", "beanie": "MongoDB", "mongoengine": "MongoDB", "mongoose": "MongoDB",
            "mongodb": "MongoDB", "psycopg": "PostgreSQL", "psycopg2": "PostgreSQL", "psycopg2-binary": "PostgreSQL",
            "asyncpg": "PostgreSQL", "pg": "PostgreSQL", "mysqlclient": "MySQL", "pymysql": "MySQL", "mysql2": "MySQL",
            "redis": "Redis", "ioredis": "Redis", "boto3": "AWS", "stripe": "Stripe", "openai": "OpenAI",
            "anthropic": "Anthropic", "@anthropic-ai/sdk": "Anthropic", "sendgrid": "SendGrid", "@sendgrid/mail": "SendGrid",
            "twilio": "Twilio", "resend": "Resend", "supabase": "Supabase", "@supabase/supabase-js": "Supabase",
            "firebase-admin": "Firebase", "firebase": "Firebase", "sentry-sdk": "Sentry", "@sentry/node": "Sentry",
            "discord.py": "Discord", "py-cord": "Discord", "discord-py-interactions": "Discord", "interactions.py": "Discord",
            "discord.py-self": "Discord", "hikari": "Discord", "aiogram": "Telegram", "twitchio": "Twitch",
            "tweepy": "X (Twitter)", "praw": "Reddit", "google-api-python-client": "Google APIs", "gspread": "Google Sheets",
            "elasticsearch": "Elasticsearch", "pika": "RabbitMQ", "kafka-python": "Kafka", "celery": "a task queue", "nextcord": "Discord",
            "disnake": "Discord", "discord.js": "Discord", "python-telegram-bot": "Telegram", "slack-sdk": "Slack",
            "slack_bolt": "Slack", "google-cloud-storage": "Google Cloud"}
HINTS = [("MONGO", "MongoDB"), ("POSTGRES", "PostgreSQL"), ("REDIS", "Redis"), ("DATABASE_URL", "a database"),
         ("DB_URL", "a database"), ("STRIPE", "Stripe"), ("SENTRY", "Sentry"), ("AWS_", "AWS"), ("OPENAI", "OpenAI"),
         ("ANTHROPIC", "Anthropic"), ("SMTP", "an email service"), ("DISCORD", "Discord"), ("TELEGRAM", "Telegram"),
         ("SLACK", "Slack")]
# Set by the system or the CI service, not by whoever runs the project.
SYSTEM = {"PATH", "HOME", "USER", "USERNAME", "USERPROFILE", "PWD", "SHELL", "TERM", "LANG", "TMPDIR", "TEMP", "TMP",
          "CI", "GITHUB_ACTIONS", "PYTHONPATH", "APPDATA", "LOCALAPPDATA"}
DATABASES = {"MongoDB", "PostgreSQL", "MySQL", "Redis", "Supabase", "Firebase", "Elasticsearch"}


def _service_setting(name: str) -> str | None:
    """A setting that points to an outside service LAE has no name for: `LABELS_API_KEY` and `LABELS_API_BASE_URL`
    are "a service set by LABELS_API_*"; `SHOP_TOKEN` and `SHOP_SECRET` "… by SHOP_*"."""
    upper = name.upper().rstrip("*")
    if "_API" in upper:
        return f"a service set by {upper[:upper.index('_API') + 4]}_*"
    if upper.endswith(("_BASE_URL", "_TOKEN", "_SECRET")):
        return f"a service set by {upper.split('_')[0]}_*"
    return None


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
        elif re.search(r"\.(sh|ps1|bat)$|^(Makefile|justfile)$", name):
            # A setup script installs a version: `uv python install 3.12`, `pyenv install 3.12.4`, `python3.12 -m venv`.
            versions = re.findall(r"(?:python\s+install|pyenv\s+install|python=|python)\s*(\d+\.\d+(?:\.\d+)?)", read(rel))
            runtime += [f"{rel}: python {v}" for v in dict.fromkeys(versions)]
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
        # A bare `environ` is the process's only when imported from os: in a web app it's usually the request's own
        # (WSGI's `environ["PATH_INFO"]`, `request.environ`), which nobody sets (Gate B).
        own_environ = bool(re.search(r"^\s*from\s+os\s+import\s+[^\n]*\benviron\b", text, re.M))
        for pattern in READS:
            for m in pattern.finditer(text):
                if "environ" in pattern.pattern and not own_environ and not text[max(0, m.start() - 3):m.start()] == "os.":
                    continue
                name = m.group(2) + ("*" if m.group(3) else "")
                if name not in SYSTEM:
                    variables.setdefault(name, []).append(f"{rel}:{_line(text, m.start())}")
    libraries = list(dict.fromkeys(libraries))
    services = {SERVICES[lib] for lib in libraries if lib in SERVICES}
    for name in variables:
        hinted = {service for hint, service in HINTS if hint in name.upper()}
        services |= hinted or ({generic} if (generic := _service_setting(name)) else set())
    if services & DATABASES:  # the database the libraries name is the one the settings point to
        services.discard("a database")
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
