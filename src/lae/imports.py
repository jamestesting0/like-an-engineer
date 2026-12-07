"""What the code imports from itself (map.md, Shape): the evidence for the map's layers and its connections.

Python (`import a.b`, `from .a import b`) and JavaScript or TypeScript (`import … from './a'`, `require('../b')`,
`import('./c')`) imports are resolved to the project's tracked files. An import of an outside library is kept by its
name, so the folders and parts that talk to an outside service (a database, a payment service, a chat service) show.

`lae map imports` reads it two ways:
- by folder, before the map exists or to rework it: the folders as layers, each below every folder that imports it,
  with what each holds (entry points, outside services) and the imports between them;
- by part (`--parts`), once the map exists: which parts import which, the connections the map doesn't have yet, and
  connections that run up the layers."""
from __future__ import annotations

import ast
import re
import sys
from collections import Counter
from pathlib import PurePosixPath

from . import gitops

PY = (".py",)
JS = (".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx")
JS_TRY = ("", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", "/index.ts", "/index.tsx", "/index.js", "/index.jsx")
SPEC = re.compile(r"""(?:\bfrom\s*|\bimport\s*\(?\s*|\brequire\s*\(\s*)["']([^"'\n]+)["']""")
# `import type {…} from "…"` brings in names for the type checker only: nothing runs, so it isn't a dependency.
TYPE_IMPORT = re.compile(r"""\b(?:import|export)\s+type\b[^;'"]*?\bfrom\s*["'][^"'\n]+["']""")
# A TypeScript file that only declares types (`export interface Article {…}`) has nothing that runs either.
RUNS = re.compile(r"\b(?:function|class|const|let|var|enum)\b|=>|\bexport\s+default\b")
# What an outside library's import name says about the service behind it (detect.SERVICES names them by package).
SERVICE_IMPORTS = {
    "pymongo": "MongoDB", "motor": "MongoDB", "beanie": "MongoDB", "mongoengine": "MongoDB", "mongoose": "MongoDB",
    "mongodb": "MongoDB", "psycopg": "PostgreSQL", "psycopg2": "PostgreSQL", "asyncpg": "PostgreSQL", "pg": "PostgreSQL",
    "sqlalchemy": "a database", "sqlite3": "a database file", "prisma": "a database", "@prisma/client": "a database",
    "pymysql": "MySQL", "MySQLdb": "MySQL", "mysql2": "MySQL", "redis": "Redis", "ioredis": "Redis", "boto3": "AWS",
    "stripe": "Stripe", "openai": "OpenAI", "anthropic": "Anthropic", "@anthropic-ai/sdk": "Anthropic",
    "sendgrid": "SendGrid", "@sendgrid/mail": "SendGrid", "twilio": "Twilio", "resend": "Resend", "supabase": "Supabase",
    "@supabase/supabase-js": "Supabase", "firebase_admin": "Firebase", "firebase-admin": "Firebase",
    "firebase": "Firebase", "sentry_sdk": "Sentry", "@sentry/node": "Sentry", "discord": "Discord",
    "interactions": "Discord", "hikari": "Discord", "nextcord": "Discord", "disnake": "Discord", "discord.js": "Discord",
    "aiogram": "Telegram", "telegram": "Telegram", "twitchio": "Twitch", "tweepy": "X (Twitter)", "praw": "Reddit",
    "googleapiclient": "Google APIs", "gspread": "Google Sheets", "elasticsearch": "Elasticsearch", "pika": "RabbitMQ",
    "kafka": "Kafka", "celery": "a task queue", "slack_sdk": "Slack", "slack_bolt": "Slack", "@slack/bolt": "Slack",
    "requests": "the web (HTTP)", "httpx": "the web (HTTP)", "aiohttp": "the web (HTTP)", "axios": "the web (HTTP)",
    "node-fetch": "the web (HTTP)", "smtplib": "an email server", "nodemailer": "an email server",
    "flask_mail": "an email server", "flask_sqlalchemy": "a database", "rq": "a task queue", "bullmq": "Redis",
}
STDLIB = set(getattr(sys, "stdlib_module_names", ())) - {"sqlite3", "smtplib"}
# Folders that hold tests, docs or examples: listed apart, and never what the code is read by.
SUPPORT_UNIT = re.compile(r"(^|/)(tests?|specs?|__tests__|e2e|docs?|examples?|benchmarks?|fixtures)(/|$)")
NODE_BUILTIN = re.compile(r"^(node:|fs$|path$|os$|url$|http$|https$|crypto$|child_process$|util$|events$|stream$)")


def _modules(files: list[str]) -> dict[str, str]:
    """Each Python module name the project's files answer to. A file under a folder that isn't a package (`src/`)
    answers to its name from below that folder too (`src/shop/orders.py`: `shop.orders` as well)."""
    packages = {f.rsplit("/", 1)[0] for f in files if f.endswith("/__init__.py")}
    out: dict[str, str] = {}
    for f in files:
        if not f.endswith(".py"):
            continue
        parts = f[:-3].split("/")
        if parts[-1] == "__init__":
            parts = parts[:-1]
        for start in range(len(parts)):
            if start and "/".join(parts[:start]) in packages:
                break  # inside a package, only its full name resolves
            out.setdefault(".".join(parts[start:]), f)
    return out


def _python(rel: str, text: str, modules: dict[str, str]) -> tuple[Counter, set[str]]:
    found: Counter = Counter()
    outside: set[str] = set()
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return found, outside
    package = rel[:-3].split("/")[:-1]  # the package a relative import starts from (for __init__.py, its own)

    def resolve(name: str) -> str | None:
        while name:
            if name in modules:
                return modules[name]
            name = name.rpartition(".")[0]
        return None
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                target = resolve(alias.name)
                if target:
                    found[target] += 1
                elif alias.name.split(".")[0] not in STDLIB or alias.name.split(".")[0] in SERVICE_IMPORTS:
                    outside.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package[:len(package) - node.level + 1] if node.level <= len(package) + 1 else []
                stem = ".".join(base + ([node.module] if node.module else []))
            else:
                stem = node.module or ""
            # `from shop import orders` imports the module shop/orders.py when there is one, else names from shop.
            targets = {resolve(f"{stem}.{a.name}" if stem else a.name) for a in node.names} - {None}
            targets = {t for t in targets if t != modules.get(stem)} or ({resolve(stem)} - {None} if stem else set())
            for target in targets:
                found[target] += 1
            if not targets and not node.level and stem:
                top = stem.split(".")[0]
                if top not in STDLIB or top in SERVICE_IMPORTS:
                    outside.add(top)
    found.pop(rel, None)
    return found, outside


def _javascript(rel: str, text: str, tracked: set[str]) -> tuple[Counter, set[str]]:
    found: Counter = Counter()
    outside: set[str] = set()
    folder = PurePosixPath(rel).parent
    for spec in SPEC.findall(TYPE_IMPORT.sub("", text)):
        if spec.startswith((".", "/", "@/", "~/")):
            if spec.startswith(("@/", "~/")):
                bases = [f"src/{spec[2:]}", spec[2:]]
            else:
                bases = [str(PurePosixPath(*_normal((folder / spec).parts)))]
            hit = next((b + x for b in bases for x in JS_TRY if b + x in tracked), None)
            if hit and hit != rel:
                found[hit] += 1
        elif not NODE_BUILTIN.match(spec):
            outside.add("/".join(spec.split("/")[:2]) if spec.startswith("@") else spec.split("/")[0])
    return found, outside


def _normal(parts: tuple[str, ...]) -> list[str]:
    out: list[str] = []
    for p in parts:
        if p == "..":
            if out:
                out.pop()
        elif p not in (".", ""):
            out.append(p)
    return out or ["."]


def graph(root, files: list[str] | None = None) -> tuple[dict[str, Counter], dict[str, set[str]]]:
    """Each code file's imports of the project's own files (with how many import statements), and the outside
    libraries it imports. Imports for types alone, and a package's wiring of its own files, are left out."""
    from .detect import SKIP
    files = [f for f in (files if files is not None else gitops.tracked_files(root)) if not SKIP.search(f)]
    tracked = set(files)
    modules = _modules(files)
    edges: dict[str, Counter] = {}
    outside: dict[str, set[str]] = {}
    types_only: set[str] = set()
    for rel in files:
        if not rel.endswith(PY + JS):
            continue
        try:
            path = root / rel
            if path.stat().st_size > 1_000_000:
                continue
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        edges[rel], outside[rel] = (_python(rel, text, modules) if rel.endswith(PY) else _javascript(rel, text, tracked))
        if rel.endswith((".ts", ".tsx")) and not RUNS.search(re.sub(r"//.*|/\*[\s\S]*?\*/", "", text)):
            types_only.add(rel)
    for targets in edges.values():
        for t in types_only & set(targets):
            del targets[t]
    _drop_wiring(edges)
    return edges, outside


def _drop_wiring(edges: dict[str, Counter]) -> None:
    """A package's `__init__.py` that imports files inside its package which import it back is wiring: an app factory
    registering its blueprints (`from app.main import bp`, while they import `db` from it), a package loading its
    own modules. Its imports of those files are left out, so it reads as the shared module they rely on, not as a
    layer above them all."""
    for init in [f for f in edges if f == "__init__.py" or f.endswith("/__init__.py")]:
        package = init[:-len("__init__.py")]
        inside = {f for f in edges if f.startswith(package) and f != init}
        if any(init in edges[f] for f in inside):
            for t in [t for t in edges[init] if t in inside]:
                del edges[init][t]


def services_of(libraries: set[str]) -> list[str]:
    return sorted({SERVICE_IMPORTS[x] for x in libraries if x in SERVICE_IMPORTS})


# ----- by folder -----

def units(code: list[str]) -> dict[str, str]:
    """Each code file's folder for the report: the folders at the top, and while one folder holds more than half of
    the code, its own folders in its place (a project whose code all sits in `shop/` is read as `shop/orders`,
    `shop/payments`…). A file directly inside a split folder keeps that folder."""
    unit = {f: (f.split("/")[0] if "/" in f else "(top)") for f in code}
    main = [f for f in code if not SUPPORT_UNIT.search(f)]  # tests don't decide how the code is read
    for _ in range(4):
        sizes = Counter(unit[f] for f in main)
        big, n = sizes.most_common(1)[0] if sizes else (None, 0)
        if not big or big == "(top)" or n * 2 <= len(main):
            break
        depth = big.count("/") + 1
        split = {f: "/".join(f.split("/")[:depth + 1]) if f.count("/") > depth else big for f in code if unit[f] == big}
        # Into a readable number of folders: one folder of 18 topics stays one folder. A folder holding one folder
        # (`src/` holding `src/shop/`) gives way to it.
        if len(set(unit.values()) - {big} | set(split.values())) > 14:
            break
        unit.update(split)
    # A small project whose code sits in one or two folders is read file by file: its modules are its layers.
    if len({unit[f] for f in main}) < 3 and len(main) <= 60:
        unit.update({f: f for f in main})
    return unit


def layers(nodes: list[str], edges: dict[tuple[str, str], int]) -> tuple[list[list[str]], list[list[str]]]:
    """The folders in layers, each below every folder that imports it (the longest chain of imports from the top),
    and the groups of folders that import each other (each such group shares one layer)."""
    index = {n: i for i, n in enumerate(nodes)}
    out = {n: [b for (a, b) in edges if a == n and b != n] for n in nodes}
    # Tarjan's strongly connected components, iteratively.
    order, low, stack, on, comps, counter = {}, {}, [], set(), [], [0]
    for start in nodes:
        if start in order:
            continue
        work = [(start, iter(out[start]))]
        order[start] = low[start] = counter[0]
        counter[0] += 1
        stack.append(start)
        on.add(start)
        while work:
            v, it = work[-1]
            w = next(it, None)
            if w is None:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[v])
                if low[v] == order[v]:
                    comp = []
                    while True:
                        x = stack.pop()
                        on.discard(x)
                        comp.append(x)
                        if x == v:
                            break
                    comps.append(sorted(comp, key=index.get))
            elif w not in order:
                order[w] = low[w] = counter[0]
                counter[0] += 1
                stack.append(w)
                on.add(w)
                work.append((w, iter(out[w])))
            elif w in on:
                low[v] = min(low[v], order[w])
    comp_of = {n: i for i, c in enumerate(comps) for n in c}
    level = [0] * len(comps)
    # Tarjan finds components in reverse topological order: the last found has nothing importing it from above.
    for i in reversed(range(len(comps))):
        for n in comps[i]:
            for m in out[n]:
                j = comp_of[m]
                if j != i:
                    level[j] = max(level[j], level[i] + 1)
    rows: list[list[str]] = [[] for _ in range(max(level, default=-1) + 1)]
    for i, comp in enumerate(comps):
        rows[level[i]] += comp
    return [sorted(r, key=index.get) for r in rows], [c for c in comps if len(c) > 1]



def by_folder(store) -> dict:
    """`lae map imports`: the project's folders as layers by their imports, each with its files, entry points and the
    outside services it talks to, and the imports between folders."""
    from .detect import counted, entry_points
    root = store.p.root
    ignore = store.settings["map"]["ignore"]
    files = [f for f in gitops.tracked_files(root) if not gitops.matches(f, ignore)]
    edges, outside = graph(root, files)
    code = sorted(edges)
    unit = units(code)
    links: Counter = Counter()
    for a, targets in edges.items():
        for b, n in targets.items():
            if b in unit and unit[a] != unit[b]:
                links[(unit[a], unit[b])] += n
    entry: dict[str, Counter] = {}
    for e in entry_points(store):
        if counted(e) and e["file"] in unit:
            entry.setdefault(unit[e["file"]], Counter())[e["group"]] += 1
    names = sorted(set(unit.values()), key=lambda u: (u == "(top)", u))
    support = [u for u in names if SUPPORT_UNIT.search(u)]
    main = [u for u in names if u not in support]
    rows, loops = layers(main, {k: v for k, v in links.items() if k[0] in main and k[1] in main})
    info = {u: {"files": sum(unit[f] == u for f in code), "entry": dict(entry.get(u, {})),
                "services": services_of(set().union(*[outside[f] for f in code if unit[f] == u] or [set()])),
                "imports": {b: n for (a, b), n in links.most_common() if a == u},
                "importedBy": sum(n for (a, b), n in links.items() if b == u)} for u in names}
    # Folders that import each other often do so through one file nothing imports: a script, such as a database seed
    # importing the app's services. Named with the folders it alone pulls into the loop, the agent can map it apart;
    # a folder name doesn't show it (Express trial).
    imported = {b for targets in edges.values() for b in targets}
    scripts = []
    for loop in loops:
        inside = set(loop)
        crossing = {a for a, targets in edges.items() if unit.get(a) in inside and a not in imported
                    and any(unit.get(b) in inside and unit[b] != unit[a] for b in targets)}
        rest = Counter()
        for a, targets in edges.items():
            for b, n in targets.items():
                if a not in crossing and unit.get(a) in inside and unit.get(b) in inside and unit[a] != unit[b]:
                    rest[(unit[a], unit[b])] += n
        still = {u for c in layers(loop, rest)[1] for u in c}
        freed = sorted({unit[f] for f in crossing} - still, key=loop.index)
        scripts.append({"files": sorted(f for f in crossing if unit[f] in freed), "freed": freed})
    return {"layers": rows, "support": support, "loops": loops, "scripts": scripts, "folders": info}


def by_folder_text(report: dict) -> str:
    info = report["folders"]

    def line(u: str) -> str:
        i = info[u]
        bits = [f"{i['files']} code file{'s' * (i['files'] != 1)}"]
        if i["entry"]:
            words = {"command": "people use", "job": "job{s}", "script": "script{s}"}
            bits.append("entry points: " + ", ".join(f"{n} {words.get(g, g).format(s='s' * (n != 1))}"
                                                     for g, n in i["entry"].items()))
        if i["services"]:
            bits.append("talks to " + ", ".join(i["services"]))
        uses = ", ".join(f"{b} {n}" for b, n in list(i["imports"].items())[:6])
        more = len(i["imports"]) - 6
        return (f"    {u}  ({'; '.join(bits)})" + (f"\n      imports {uses}{f' and {more} more' if more > 0 else ''}"
                                                  if uses else ""))
    out = ["The project's folders as layers, from its imports: each folder sits below every folder that imports it.",
           "Map them by kind (map.md, Shape): where the ways in are, what it does, storage and connections, outside "
           "services; startup and settings, scripts and tests behind the scenes."]
    for i, row in enumerate(report["layers"], 1):
        out.append(f"  Layer {i}:")
        out += [line(u) for u in row]
    if report["support"]:
        out.append("  Tests, docs and examples:")
        out += [line(u) for u in report["support"]]
    for loop, script in zip(report["loops"], report["scripts"]):
        line = f"  These import each other, so they share a layer: {', '.join(loop)}."
        if script["files"]:
            files = script["files"]
            line += (f" {' and '.join(script['freed'])} {'is' if len(script['freed']) == 1 else 'are'} in it only through "
                     f"{', '.join(files[:3])}{' …' if len(files) > 3 else ''}, which nothing imports (a starting file, a "
                     f"script or tests): map {'it' if len(files) == 1 else 'them'} apart, as setup, a script or tests.")
        out.append(line + " Say which folder the other relies on when you map them.")
    return "\n".join(out)


# ----- by part -----

def by_part(store) -> dict:
    """`lae map imports --parts`: how many imports run from each leaf part to each other, the connections the map
    doesn't have yet (none between the two parts or the parts around them), and connections that run up the layers."""
    from .mapping import LANES, connections, layer_of, owners
    root = store.p.root
    parts = {p.meta["id"]: p for p in store.parts}
    owner = {f: claim[0] for f, claim in owners(store).items()}
    edges, outside = graph(root, list(owner))

    def chain(pid: str) -> list[str]:
        seen: list[str] = []
        while pid in parts and pid not in seen:
            seen.append(pid)
            pid = parts[pid].meta.get("parent")
        return seen
    counts: Counter = Counter()
    # Tests and other support parts need no connections (map.md), so their imports aren't listed.
    quiet = {pid for pid, p in parts.items() if layer_of(p.meta) == "support"
             or any(layer_of(parts[x].meta) == "support" for x in chain(pid))}
    for a, targets in edges.items():
        for b, n in targets.items():
            pa, pb = owner.get(a), owner.get(b)
            if pa and pb and pa != pb and pa not in quiet:
                counts[(pa, pb)] += n
    said = {(pid, to) for pid, p in parts.items() for to, _ in connections(p)}

    def lane(pid: str) -> int | None:
        top = chain(pid)[-1] if chain(pid) else pid
        layer = layer_of(parts[top].meta) if top in parts else None
        return LANES.index(layer) if layer in LANES else None

    def covered(a: str, b: str) -> bool:
        return any((x, y) in said for x in chain(a) for y in chain(b))
    missing = [{"from": a, "to": b, "imports": n} for (a, b), n in counts.most_common() if not covered(a, b)]
    upward = [{"from": a, "to": b, "imports": counts.get((a, b), 0)} for (a, b) in sorted(said)
              if a in parts and b in parts and lane(a) is not None and lane(b) is not None and lane(b) < lane(a)]
    services = {}
    for f, libs in outside.items():
        for s in services_of(libs):
            if owner.get(f):
                services.setdefault(owner[f], set()).add(s)
    return {"imports": [{"from": a, "to": b, "imports": n} for (a, b), n in counts.most_common()],
            "missing": missing, "upward": upward, "services": {k: sorted(v) for k, v in sorted(services.items())}}


def by_part_text(report: dict, titles: dict) -> str:
    name = lambda pid: f"{titles.get(pid) or pid} ({pid})"  # noqa: E731
    out = [f"{len(report['imports'])} pairs of parts with imports between them."]
    if report["missing"]:
        out.append("Imports the map has no connection for (between these parts or the parts around them). Add one where "
                   "the part relies on the other to do its job; leave out settings, logging and small helpers:")
        out += [f"  {name(m['from'])} imports {name(m['to'])}: {m['imports']}" for m in report["missing"][:40]]
        if len(report["missing"]) > 40:
            out.append(f"  and {len(report['missing']) - 40} more (--json lists them all)")
    else:
        out.append("Every import between parts has a connection on the map.")
    if report["upward"]:
        out.append("Connections that run up the layers (from a lower lane to a higher one); check the code, and the "
                   "part's layer:")
        out += [f"  {name(u['from'])} → {name(u['to'])} ({u['imports']} imports)" for u in report["upward"]]
    if report["services"]:
        out.append("Outside services each part's code talks to (from the libraries it imports):")
        out += [f"  {name(pid)}: {', '.join(s)}" for pid, s in report["services"].items()]
    return "\n".join(out)
