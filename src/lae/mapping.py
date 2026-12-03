"""The map (model.md §11): parts and flows, their freshness against the code, and coverage."""

from __future__ import annotations

import re

from . import gitops, ids
from .paths import LaeError
from .records import Doc
from .store import Store


STEP = re.compile(r"^\s*\d+\.\s*(?:\[([^\]]*)\]\s*)?(.*)$")
BRANCH = re.compile(r"^\s*[-*]\s+if\s+(.*?)\s*(?:→|->)\s*(?:\[([^\]]*)\]\s*)?(.*)$", re.I)


def flow_steps(text: str) -> tuple[list[dict], list[dict], list[str]]:
    """A flow's **Steps** section (model.md §11): numbered `1. [part] what happens` lines, and branches written as
    `- if <condition> → [part] what happens` under the step they leave from.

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
            branches.append({"after": len(steps) - 1, "c": (m.group(2) or "").strip(), "label": m.group(1).strip(),
                             "t": m.group(3).strip()})
        elif m := STEP.match(line):
            steps.append({"c": (m.group(1) or "").strip(), "t": m.group(2).strip()})
        else:
            unread.append(line.strip())
    return steps, branches, unread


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


KEY_FILE = re.compile(r"^\s*(?:[-*]\s+)?`?([^`\s]+?)`?\s*(?:—|–|-|:)\s+(.+)$")


def key_files(part: Doc) -> list[tuple[str, str]]:
    """A part's **Key files**, each with what it is responsible for: `- path — what it does` lines (also `–`, `-` or
    `:` and a path in backticks). A folder ends with `/`. An older page may list paths on one line, separated by
    commas and with no roles; those come back with an empty role."""
    out = []
    for line in part.section("Key files").splitlines():
        if not line.strip():
            continue
        if m := KEY_FILE.match(line):
            out.append((m.group(1), m.group(2).strip()))
        else:
            out += [(x.strip(" `-*"), "") for x in line.split(",") if x.strip(" `-*")]
    return out


def fingerprint(store: Store, part: Doc) -> str:
    files = gitops.expand(store.p.root, part.meta.get("paths") or [])
    return gitops.tree_hash(store.p.root, files)


def stale(store: Store) -> list[tuple[Doc, str]]:
    out = []
    for part in store.parts:
        reviewed = part.meta.get("reviewed") or {}
        if not reviewed.get("fingerprint"):
            out.append((part, "never reviewed against the code"))
        elif reviewed["fingerprint"] != fingerprint(store, part):
            out.append((part, "its code changed since the page was last reviewed"))
    return out


def stamp(store: Store, part_id: str | None) -> list[str]:
    head = gitops.git(store.p.root, "rev-parse", "--verify", "-q", "HEAD", check=False).strip()[:12]
    done = []
    for part in store.parts:
        if part_id and part.meta.get("id") != part_id:
            continue
        part.meta["reviewed"] = {"commit": head, "at": ids.now_iso(), "fingerprint": fingerprint(store, part)}
        part.save()
        done.append(part.meta["id"])
    if part_id and not done:
        raise LaeError(f"No part `{part_id}`.")
    return done


# A part's or flow's id: it names the page's file and every link to it, so it never changes (`lae map rename`).
PART_ID = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
# A part's `role` (model.md §11). The page draws service and support parts quietly, beside the areas.
ROLES = {
    "internal": "a piece of this project's own code (the default)",
    "service": "an outside service the project uses, named in `service:`; it owns no files",
    "planned": "something not built yet",
    "support": "tests, docs, guides, assets or tooling: what helps build the project rather than what it does",
}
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


def owners(store: Store) -> dict[str, list[str]]:
    """Each tracked file a part's `paths:` claim, with the part whose most specific glob matches it (model.md §11);
    two parts only when their globs are equally specific."""
    files = gitops.tracked_files(store.p.root)
    best: dict[str, tuple[tuple[int, int, int], list[str]]] = {}
    for part in store.parts:
        for glob in part.meta.get("paths") or []:
            for f in files:
                if not gitops.matches(f, [glob]):
                    continue
                score = specificity(glob, f)
                held = best.get(f)
                if held is None or score > held[0]:
                    best[f] = (score, [part.meta["id"]])
                elif score == held[0] and part.meta["id"] not in held[1]:
                    held[1].append(part.meta["id"])
    return {f: claim for f, (_score, claim) in best.items()}


def coverage(store: Store) -> list[str]:
    from .workflows import own_paths, skill_folders_ignored
    ignore = store.settings["map"]["ignore"] + PROJECT_FILES
    covered = set(owners(store))
    # LAE's own installed workflow copies (their exact paths) are LAE's work, like its records; a skill folder git
    # ignores belongs to a package manager. Other committed skills are the project's work and stay on the map.
    lae_owned = own_paths(store)
    ignored = skill_folders_ignored(store)
    # Hidden files at the top (.env.example, .editorconfig, tool settings) configure the project; they're no part of it.
    return [f for f in gitops.tracked_files(store.p.root) if f not in covered and not gitops.matches(f, ignore)
            and not f.startswith((".lae/", ".git")) and not (f.startswith(".") and "/" not in f)
            and f not in lae_owned and not f.startswith(ignored)]
