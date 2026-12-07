"""The map (model.md §11): parts and flows, their freshness against the code, and coverage."""

from __future__ import annotations

import bisect
import os
import re

from . import gitops, ids
from .paths import LaeError
from .records import Doc
from .store import Store


STEP = re.compile(r"^\s*\d+\.\s*(?:\[([^\]]*)\]\s*)?(.*)$")
BRANCH = re.compile(r"^\s*[-*]\s+(?:if\s+(.*?)|(otherwise))\s*(?:→|->)\s*(?:\[([^\]]*)\]\s*)?(.*)$", re.I)
BACK = re.compile(r"^back to (?:step )?(\d+)\s*\.?$", re.I)


def flow_steps(text: str) -> tuple[list[dict], list[dict], list[str]]:
    """A flow's **Steps** section (model.md §11): numbered `1. [part] what happens` lines, and branches written as
    `- if <condition> → [part] what happens` or `- otherwise → [part] what happens` under the step they leave from. A
    branch to `back to <n>` (or `back to step <n>`) loops back to step n (`back`).

    Agents write these by hand, so the grammar is read leniently (`->` for `→`, any capitals, any indent, no space
    after the number or the tag). A step or branch without a tag keeps an empty tag (`c: ""`), which the diagram
    shows in its own row. Steps are numbered by position, as the diagram shows them. Lines that are neither come
    back as `unread`, for `lae check` to name."""
    steps: list[dict] = []
    branches: list[dict] = []
    unread: list[str] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        if (m := BRANCH.match(line)) and steps:
            tag, text = (m.group(3) or "").strip(), m.group(4).strip()
            back = None if tag else BACK.match(text)
            branches.append({"after": len(steps) - 1, "c": tag, "label": "otherwise" if m.group(2) else m.group(1).strip(),
                             "t": text, "back": int(back.group(1)) if back else None})
        elif m := STEP.match(line):
            steps.append({"c": (m.group(1) or "").strip(), "t": m.group(2).strip()})
        else:
            unread.append(line.strip())
    return steps, branches, unread


def flow_recovery(doc: Doc, step_count: int) -> tuple[list[dict], list[str]]:
    cases, problems, keys = [], [], set()
    try:
        blocks = doc.blocks("Recovery")
    except LaeError as error:
        return cases, [str(error)]
    for block in blocks:
        step = str(block.get("step") or "")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", block.id) or block.id in keys:
            problems.append(f"Recovery case `{block.id}` needs a unique lowercase key.")
            continue
        keys.add(block.id)
        if not (re.fullmatch(r"[0-9]{1,5}", step) and 1 <= int(step) <= step_count):
            problems.append(f"Recovery case `{block.id}` needs a `step:` number from the flow.")
            continue
        fields = {key: block.get(key) if isinstance(block.get(key), str) else ""
                  for key in ("signal", "state", "next", "source", "test")}
        if not (fields["signal"] and fields["state"] and fields["next"] and (fields["source"] or fields["test"])):
            problems.append(f"Recovery case `{block.id}` needs `signal:`, `state:`, `next:` and a `source:` or `test:`.")
            continue
        cases.append({"key": block.id, "title": block.title, "step": int(step), **fields})
    return cases, problems


def connections(part: Doc) -> list[tuple[str, str | None]]:
    """A part's `depends_on` (model.md §11): `{id: database, label: saves bookings in}` entries, or a bare id, which
    has no label yet (`lae check` asks for one)."""
    out = []
    for dep in part.meta.get("depends_on") or []:
        if isinstance(dep, dict) and dep.get("id"):
            out.append((str(dep["id"]), str(dep.get("label") or "").strip() or None))
        elif isinstance(dep, str) and dep.strip():
            out.append((dep.strip(), None))
    return out


# A path in backticks is taken whole first, since it may contain spaces (`rates/holiday rate.py`).
KEY_FILE = re.compile(r"^\s*(?:[-*]\s+)?(?:`([^`]+)`|([^`\s]+?))\s*(?:—|–|-|:)\s+(.+)$")


def key_files(part: Doc) -> list[tuple[str, str]]:
    """A part's **Key files**, each with what it is responsible for: `- path — what it does` lines (also `–`, `-` or
    `:` and a path in backticks). A folder ends with `/`. An older page may list paths on one line, separated by
    commas and with no roles; those come back with an empty role."""
    out = []
    for line in part.section("Key files").splitlines():
        if not line.strip():
            continue
        if m := KEY_FILE.match(line):
            out.append((m.group(1) or m.group(2), m.group(3).strip()))
        else:
            out += [(x.strip(" `-*"), "") for x in line.split(",") if x.strip(" `-*")]
    return out


def claims(glob: str, path: str) -> bool:
    """Whether a part's `paths:` glob names `path` (model.md §11). `*` and `**` both cross folders (`server/*` is
    everything under server/). A name with no folder and no wildcard (`main.py`) is that file at the top of the project
    only; a name pattern with no folder (`*.png`, `test_*.py`) matches in every folder."""
    if "/" not in glob and not re.search(r"[*?\[]", glob):
        return path == glob
    return gitops.matches(path, [glob])


def effective_paths(store: Store, part: Doc) -> list[str]:
    """A part's `paths:` and those of every part inside it: an area that has none of its own still covers the code
    of its parts, for freshness and for the features linked to it."""
    children: dict[str, list[Doc]] = {}
    for p in store.parts:
        if p.meta.get("parent"):
            children.setdefault(p.meta["parent"], []).append(p)
    out, seen, todo = [], set(), [part]
    while todo:
        p = todo.pop(0)
        if p.meta.get("id") in seen:  # a parent loop (`lae check` reports it) still ends
            continue
        seen.add(p.meta.get("id"))
        out += [g for g in p.meta.get("paths") or [] if g not in out]
        todo += children.get(p.meta.get("id"), [])
    return out


# Each glob's files, for one list of tracked files: building the web app's state asks for every part's files several
# times (fingerprints, owners, coverage), on every page load.
_CLAIMS: dict[str, tuple[tuple[str, ...], list[tuple[str, str]], dict[str, list[str]]]] = {}


def claimed(store: Store, glob: str) -> list[str]:
    """The tracked files one `paths:` glob names, matched once for each list of tracked files."""
    files = gitops.tracked(store.p.root)
    kept = _CLAIMS.get(str(store.p.root))
    if kept is None or (kept[0] is not files and kept[0] != files):
        kept = _CLAIMS[str(store.p.root)] = (files, sorted((os.path.normcase(f), f) for f in files), {})
    if glob in kept[2]:
        return list(kept[2][glob])
    wild = re.search(r"[*?\[]", glob)
    fixed = glob[:wild.start()] if wild else glob
    if "/" in fixed:  # only paths starting with the fixed part can match: a slice of the sorted list
        start = os.path.normcase(fixed)
        normed = kept[1]
        lo = bisect.bisect_left(normed, (start,))
        hi = lo
        while hi < len(normed) and normed[hi][0].startswith(start):
            hi += 1
        hit = {f for _n, f in normed[lo:hi] if claims(glob, f)}
        found = [f for f in files if f in hit]
    else:
        found = [f for f in files if claims(glob, f)]
    kept[2][glob] = found
    return list(found)


def files_of(store: Store, globs: list[str]) -> list[str]:
    """The tracked files these `paths:` globs name."""
    hit = {f for g in globs for f in claimed(store, g)}
    return [f for f in gitops.tracked_files(store.p.root) if f in hit]


OWNED = "owned:"


def file_owner(store: Store) -> dict[str, str]:
    """Each tracked file's part, the most specific one claiming it (`owners`), worked out once per store."""
    if "_file_owners" not in store.__dict__:
        store.__dict__["_file_owners"] = {f: claim[0] for f, claim in owners(store).items()}
    return store.__dict__["_file_owners"]


def fingerprint(store: Store, part: Doc) -> str:
    """The files this part owns, hashed (model.md §11). Only its own: a change to a file a more specific part owns,
    or to a part inside it, leaves this page as it was, so a small change flags the one page it touches."""
    pid = part.meta.get("id")
    return OWNED + gitops.tree_hash(store.p.root, sorted(f for f, owner in file_owner(store).items() if owner == pid))


def is_fresh(store: Store, part: Doc) -> bool | None:
    """Whether a part's page was reviewed against its code as it is now; None when it never was. A page stamped
    before pages followed only their own files keeps that older comparison until it is stamped again."""
    reviewed = (part.meta.get("reviewed") or {}).get("fingerprint")
    if not reviewed:
        return None
    if reviewed.startswith(OWNED):
        return reviewed == fingerprint(store, part)
    return reviewed == gitops.tree_hash(store.p.root, files_of(store, effective_paths(store, part)))


def stale(store: Store) -> list[tuple[Doc, str]]:
    out = []
    for part in store.parts:
        fresh = is_fresh(store, part)
        if fresh is None:
            out.append((part, "never reviewed against the code"))
        elif not fresh:
            out.append((part, "its code changed since the page was last reviewed"))
    return out


def stamp(store: Store, part_ids: list[str] | None) -> list[str]:
    """Mark these parts' pages (all of them with None) as reviewed against the code as it is now."""
    known = {p.meta.get("id") for p in store.parts}
    unknown = [pid for pid in part_ids or [] if pid not in known]
    if unknown:
        raise LaeError(f"No part {', '.join(f'`{x}`' for x in unknown)} (`lae list parts`); nothing was stamped.")
    head = gitops.git(store.p.root, "rev-parse", "--verify", "-q", "HEAD", check=False).strip()[:12]
    done = []
    for part in store.parts:
        if part_ids and part.meta.get("id") not in part_ids:
            continue
        part.meta["reviewed"] = {"commit": head, "at": ids.now_iso(), "fingerprint": fingerprint(store, part)}
        part.save()
        done.append(part.meta["id"])
    return done


# A part's or flow's id: it names the page's file and every link to it, so it never changes (`lae map rename`).
PART_ID = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
# Words the web app's map addresses use for its own pages (`#/map/root`, `#/map/files`, `#/map/flows`), which a part's
# address (`#/map/<id>`) would collide with.
RESERVED_IDS = ("root", "files", "flows", "part")


def refuse_part_id(store: Store, pid: str, renaming: str | None = None) -> None:
    """Refuse an id a new part, or the part `renaming`, can't take: a word the map's addresses use, or another part's
    old id, which older records still name and which leads to that part."""
    from .store import listed
    if pid in RESERVED_IDS:
        raise LaeError(f"`{pid}` can't be a part's id: the map's pages use the words {', '.join(RESERVED_IDS)} in their "
                       "addresses. Choose another id.")
    for p in store.parts:
        if p.meta.get("id") != renaming and pid in listed(p.meta.get("aliases")):
            raise LaeError(f"`{pid}` was the id of `{p.meta.get('id')}` before it was renamed, and older records still "
                           "name it that way. Choose another id.")


# A part's `role` (model.md §11). The page draws service and support parts quietly, beside the areas.
ROLES = {
    "internal": "a piece of this project's own code (the default)",
    "service": "an outside service the project uses, named in `service:`; it owns no files",
    "planned": "something not built yet",
    "support": "tests, docs, guides, assets or tooling: what helps build the project rather than what it does",
}
# A top-level part's `layer` (map.md, Shape): which lane of the whole-system picture it sits in, from the top. The
# parts inside it are in its lane too.
LAYERS = {
    "entry": "the ways in: commands, pages, API routes, command-line commands, the jobs that start by themselves",
    "logic": "what it does: its features, and the rules and calculations they share",
    "data": "storage and connections: what keeps its records, and its own code that talks to outside services",
    "service": "an outside service it uses (the default for `role: service`)",
    "setup": "behind the scenes: startup, settings and maintenance scripts",
    "support": "behind the scenes: tests, docs, assets and tooling (the default for `role: support`)",
}
LANES = ("entry", "logic", "data", "service")  # top to bottom; setup and support sit apart, under them


def layer_of(meta: dict) -> str | None:
    """A part's layer as written, or what its role implies (an outside service, support); None when neither says."""
    return meta.get("layer") or {"service": "service", "support": "support"}.get(meta.get("role"))


# Files that aren't code (pictures, fonts, sound, video, archives, data): they don't make a part too big to read.
ASSETS = {"png", "jpg", "jpeg", "gif", "webp", "svg", "ico", "bmp", "tif", "tiff", "avif", "heic", "psd",
          "ttf", "otf", "woff", "woff2", "eot", "mp3", "wav", "ogg", "flac", "m4a", "aac", "mp4", "mov", "webm", "avi",
          "mkv", "zip", "tar", "gz", "tgz", "bz2", "xz", "7z", "rar", "jar", "whl", "pdf", "bin", "dat", "db", "sqlite",
          "sqlite3", "pkl", "pickle", "npy", "npz", "parquet", "feather", "arrow", "h5", "hdf5", "pt", "pth", "onnx",
          "ckpt", "safetensors"}


def is_source(path: str) -> bool:
    """A file that counts toward a part's size: anything but the assets above."""
    name = path.rsplit("/", 1)[-1]
    return "." not in name or name.rsplit(".", 1)[-1].lower() not in ASSETS


def _only_reexports(text: str) -> bool:
    """A package file (`__init__.py`) that is empty or only imports and re-exports: it does nothing to describe."""
    text = re.sub(r'^\s*(?:"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\')', "", text)
    return all(not line.strip() or line.lstrip().startswith(("#", "from ", "import ", "__all__", ")", "]")) or line[:1] in " \t"
               for line in text.splitlines())


# Files that need a Key files line: code, by extension, and scripts without one that start with `#!`. Config, data,
# docs and pictures may be described, but aren't required to be.
CODE = {"py", "pyi", "ipynb", "js", "mjs", "cjs", "jsx", "ts", "tsx", "vue", "svelte", "astro", "html", "css", "scss",
        "sass", "less", "go", "rs", "rb", "java", "kt", "kts", "scala", "swift", "m", "mm", "php", "cs", "fs", "c", "h",
        "cc", "cpp", "cxx", "hpp", "cu", "dart", "lua", "r", "jl", "ex", "exs", "erl", "hs", "clj", "pl", "sql", "sh",
        "bash", "zsh", "fish", "ps1", "bat", "cmd"}


def needs_line(root, path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    if "." in name.lstrip("."):
        return name.rsplit(".", 1)[-1].lower() in CODE
    return _read(root / path)[:2] == "#!"


def file_roles(store: Store, part: Doc, files: list[str]) -> list[dict]:
    """What a part's Key files say about each of its files (model.md §11): a file's own line, or the line of the
    deepest folder it sits in. Each comes back with its `status`: described, undescribed, package file (an
    `__init__.py` that is empty or only re-exports) or not code (config, data, docs, pictures: a line is welcome, not
    required). A support part (tests, docs, assets) may describe by folder; in other parts a folder line covers a
    folder of at least 3 code files of one kind that isn't the whole part, so one line can't stand for all of it."""
    roles = {path: role for path, role in key_files(part) if role}
    code = [f for f in files if needs_line(store.p.root, f)]
    folders = {}
    for folder in (p for p in roles if p.endswith("/")):
        inside = [f for f in code if f.startswith(folder)]
        kinds = {f.rsplit(".", 1)[-1] if "." in f.rsplit("/", 1)[-1] else "" for f in inside}
        if part.meta.get("role") == "support" or (len(inside) >= 3 and len(kinds) == 1 and len(inside) < len(code)):
            folders[folder] = roles[folder]
    out = []
    for f in files:
        folder = max((p for p in folders if f.startswith(p)), key=len, default=None)
        role = roles.get(f) or (folders[folder] if folder else None)
        if role:
            status = "described"
        elif f not in code:
            status = "not code"
        elif f.rsplit("/", 1)[-1] == "__init__.py" and _only_reexports(_read(store.p.root / f)):
            status = "package file"
        else:
            status = "undescribed"
        out.append({"path": f, "status": status, "role": role or "", **({"by": folder} if folder and not roles.get(f) else {})})
    return out


def undescribed(store: Store) -> list[dict]:
    """Every part with code files its Key files don't describe, and those files: the whole job in one list."""
    owned: dict[str, list[str]] = {}
    for f, claim in owners(store).items():
        owned.setdefault(claim[0], []).append(f)
    out = []
    for part in store.parts:
        rows = file_roles(store, part, sorted(owned.get(part.meta.get("id"), [])))
        todo = [r["path"] for r in rows if r["status"] == "undescribed"]
        if todo:
            out.append({"part": part.meta.get("id"), "undescribed": todo,
                        "code": sum(r["status"] in ("described", "undescribed") for r in rows)})
    return out


def _read(path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def _renamed(value, old: str, new: str):
    """A list of part ids (or a comma-separated one) with `old` replaced; None when it doesn't name `old`."""
    from .store import listed
    ids_ = listed(value)
    if old not in ids_:
        return None
    swapped = [new if x == old else x for x in ids_]
    return swapped if isinstance(value, list) else ", ".join(swapped)


def _tag(pid: str) -> re.Pattern:
    return re.compile(rf"\[\s*{re.escape(pid)}\s*\]")


def system_flows(store: Store) -> list[Doc]:
    """The flows whose tags name parts: a documented procedure's name the people and tools doing the job."""
    return [f for f in store.flows if f.meta.get("type") != "procedure"]


def references(store: Store, pid: str) -> list[str]:
    """The live records that name a part: parts inside it or connecting to it, flows, features (and their
    requirements), plans and decisions. Log entries are history and keep the id they had."""
    from .store import listed
    out = []
    for p in store.parts:
        if p.meta.get("parent") == pid:
            out.append(f"{store.p.rel(p.path)} (sits inside it)")
        if any(target == pid for target, _label in connections(p)):
            out.append(f"{store.p.rel(p.path)} (connects to it)")
    for flow in system_flows(store):
        if pid in listed(flow.meta.get("parts")) or _tag(pid).search(flow.section("Steps")):
            out.append(store.p.rel(flow.path))
    for f in store.features:
        if pid in listed(f.doc.meta.get("parts")) or any(pid in b.items("parts") for b in f.reqs()):
            out.append(store.p.rel(f.doc.path))
    for d in [*store.plans(), *store.decisions]:
        if pid in listed(d.meta.get("parts")):
            out.append(store.p.rel(d.path))
    return out


def rename(store: Store, old: str, new: str, title: str | None = None) -> list[str]:
    """Give a part a new id and update every live record that names it (see `references`). The part keeps the old id
    as an alias, so log entries, which are history, still find it. Approved versions never change. Returns the
    records changed."""
    parts = {p.meta.get("id"): p for p in store.parts}
    if old not in parts:
        raise LaeError(f"No part `{old}` (`lae list parts`).")
    if not PART_ID.match(new):
        raise LaeError(f"`{new}` can't be an id: lowercase letters and digits joined by single hyphens.")
    if new in parts:
        raise LaeError(f"There's already a part `{new}`.")
    refuse_part_id(store, new, renaming=old)
    changed = []
    for p in store.parts:
        touched = False
        if p.meta.get("parent") == old:
            p.meta["parent"], touched = new, True
        deps = p.meta.get("depends_on") or []
        for i, dep in enumerate(deps):
            if isinstance(dep, dict) and dep.get("id") == old:
                dep["id"], touched = new, True
            elif dep == old:
                deps[i], touched = new, True
        if touched:
            p.save()
            changed.append(store.p.rel(p.path))
    for flow in system_flows(store):
        parts_ = _renamed(flow.meta.get("parts"), old, new)
        steps = flow.section("Steps")
        if parts_ is None and not _tag(old).search(steps):
            continue
        if parts_ is not None:
            flow.meta["parts"] = parts_
        flow.set_section("Steps", _tag(old).sub(f"[{new}]", steps))
        flow.save()
        changed.append(store.p.rel(flow.path))
    for f in store.features:
        doc, touched = f.doc, False
        if (parts_ := _renamed(doc.meta.get("parts"), old, new)) is not None:
            doc.meta["parts"], touched = parts_, True
        for block in doc.blocks():
            if old in block.items("parts"):
                block.fields["parts"] = ", ".join(new if x == old else x for x in block.items("parts"))
                doc.put_block(block)
                touched = True
        if touched:
            doc.save()
            changed.append(store.p.rel(doc.path))
    for d in [*store.plans(), *store.decisions]:
        if (parts_ := _renamed(d.meta.get("parts"), old, new)) is not None:
            d.meta["parts"] = parts_
            d.save()
            changed.append(store.p.rel(d.path))
    part = parts[old]
    part.meta["id"] = new
    part.meta["aliases"] = [a for a in [*(part.meta.get("aliases") or []), old] if a != new]
    if title:
        part.meta["title"] = title
    part.save()
    target = part.path.with_name(f"{new}.md")
    part.path.rename(target)
    return [store.p.rel(target)] + changed


def put_section(store: Store, pid: str | None, title: str, text: str) -> tuple[str, str, int | None]:
    """Create or replace one section of a part's page (or, with no part, of the project brief) in its place in the
    template, through the record reader and writer; returns the page written, the section's heading, and how many
    lines it had before (None: it didn't exist)."""
    from .store import PART_SECTIONS, PROJECT_SECTIONS
    order = PROJECT_SECTIONS if pid is None else PART_SECTIONS
    heading = next((s for s in order if s.lower() == title.strip().lower()), None)
    if not heading:
        raise LaeError(f"`{title}` isn't a section of {'the brief' if pid is None else 'a part page'}: "
                       + ", ".join(order) + ".")
    if pid is None:
        doc = store.project_doc
    else:
        doc = next((p for p in store.parts if p.meta.get("id") == pid), None)
        if not doc:
            raise LaeError(f"No part `{pid}` (`lae list parts`).")
    before = doc.section(heading) if any(line.startswith(f"## {heading}") for line in doc.lines) else None
    doc.set_section(heading, text, order=order)
    doc.save()
    return store.p.rel(doc.path), heading, None if before is None else len([x for x in before.splitlines() if x.strip()])


def remove(store: Store, pid: str) -> str:
    """Delete a part's page once no live record names it; returns the page removed."""
    part = next((p for p in store.parts if p.meta.get("id") == pid), None)
    if not part:
        raise LaeError(f"No part `{pid}` (`lae list parts`).")
    named = references(store, pid)
    if named:
        raise LaeError(f"`{pid}` is still named by: " + "; ".join(named) + ". Change those first (or give it another id "
                       "with `lae map rename`), then remove it.")
    part.path.unlink()
    return store.p.rel(part.path)


# Files about the project rather than parts of it: they belong on no part of the map.
PROJECT_FILES = ["README*", "AGENTS.md", "**/AGENTS.md", "CLAUDE.md", "**/CLAUDE.md", "LICENSE*", "CHANGELOG*",
                 ".gitignore", "**/.gitignore", ".gitattributes", "**/.gitkeep"]


def specificity(glob: str, path: str) -> tuple[int, int, int]:
    """How specifically `glob` names `path`, so that of two parts claiming a file the more specific one owns it: the
    exact path first, then the longer fixed start (`server/bookings/**` before `server/**`), then more fixed
    characters (`server/*.py` before `server/**`)."""
    wild = re.search(r"[*?\[]", glob)
    fixed = glob[:wild.start()] if wild else glob
    return (int(glob == path), len(fixed), len(re.sub(r"\[[^\]]*\]|[*?]", "", glob)))


_OWNERS: dict[str, tuple[tuple, dict[str, list[str]]]] = {}


def owners(store: Store) -> dict[str, list[str]]:
    """Which part owns each tracked file the map's `paths:` claim (model.md §11): the part whose glob names it most
    specifically, and of two equally specific globs, the part further inside the map. The owner is the first in each
    list; there's more than one only when two parts tie on both, which `lae check` reports.

    Worked out once for each list of tracked files and set of parts' `paths:` (about 200 ms on a 100-part map): the
    web app asks on every page load, and for every requirement it shows."""
    files = gitops.tracked(store.p.root)
    key = (files, tuple((p.meta.get("id"), p.meta.get("parent"), tuple(p.meta.get("paths") or []))
                               for p in store.parts))
    kept = _OWNERS.get(str(store.p.root))
    if kept is None or kept[0] != key:
        kept = _OWNERS[str(store.p.root)] = (key, _owners(store))
    return {f: list(claim) for f, claim in kept[1].items()}


def _owners(store: Store) -> dict[str, list[str]]:
    parts = {p.meta.get("id"): p for p in store.parts}

    def depth(pid: str) -> int:
        seen: list[str] = []
        while pid in parts and pid not in seen:  # a parent loop (`lae check` reports it) still ends
            seen.append(pid)
            pid = parts[pid].meta.get("parent")
        return len(seen)
    best: dict[str, tuple[tuple[int, ...], list[str]]] = {}
    for pid, part in parts.items():
        level = depth(pid)
        for glob in part.meta.get("paths") or []:
            for f in claimed(store, glob):
                score = (*specificity(glob, f), level)
                held = best.get(f)
                if held is None or score > held[0]:
                    best[f] = (score, [pid])
                elif score == held[0] and pid not in held[1]:
                    held[1].append(pid)
    return {f: sorted(claim) for f, (_score, claim) in best.items()}


def coverage(store: Store) -> list[str]:
    from .workflows import own_paths, skill_folders_ignored
    ignore = store.settings["map"]["ignore"] + PROJECT_FILES
    covered = set(owners(store))
    # LAE's own installed workflow copies (their exact paths) are LAE's work, like its records; a skill folder git
    # ignores belongs to a package manager. Other committed skills are the project's work and stay on the map.
    lae_owned = own_paths(store)
    ignored = skill_folders_ignored(store)
    # Files not added to git yet count too, so a new file without a part shows before its checkpoint, not after it;
    # those a part's `paths:` would claim once added are covered.
    globs = [g for p in store.parts for g in p.meta.get("paths") or []]
    # Generated files (bytecode, caches) are nobody's part, even before `.gitignore` names them (Gate B m8).
    new = [f for f in gitops.git(store.p.root, "ls-files", "--others", "--exclude-standard").splitlines()
           if f and not gitops.generated(f) and not any(claims(g, f) for g in globs)]
    # Hidden files at the top (.env.example, .editorconfig, tool settings) configure the project; they're no part of it.
    return [f for f in gitops.tracked_files(store.p.root) + new if f not in covered and not gitops.matches(f, ignore)
            and not f.startswith((".lae/", ".git")) and not (f.startswith(".") and "/" not in f)
            and f not in lae_owned and not f.startswith(ignored)]
