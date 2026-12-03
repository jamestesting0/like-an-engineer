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


# Files about the project rather than parts of it: they belong on no part of the map.
PROJECT_FILES = ["README*", "AGENTS.md", "**/AGENTS.md", "CLAUDE.md", "**/CLAUDE.md", "LICENSE*", "CHANGELOG*",
                 ".gitignore", "**/.gitignore", ".gitattributes", "**/.gitkeep"]


def coverage(store: Store) -> list[str]:
    from .workflows import own_paths, skill_folders_ignored
    ignore = store.settings["map"]["ignore"] + PROJECT_FILES
    covered = set()
    for part in store.parts:
        covered |= set(gitops.expand(store.p.root, part.meta.get("paths") or []))
    # LAE's own installed workflow copies (their exact paths) are LAE's work, like its records; a skill folder git
    # ignores belongs to a package manager. Other committed skills are the project's work and stay on the map.
    lae_owned = own_paths(store)
    ignored = skill_folders_ignored(store)
    # Hidden files at the top (.env.example, .editorconfig, tool settings) configure the project; they're no part of it.
    return [f for f in gitops.tracked_files(store.p.root) if f not in covered and not gitops.matches(f, ignore)
            and not f.startswith((".lae/", ".git")) and not (f.startswith(".") and "/" not in f)
            and f not in lae_owned and not f.startswith(ignored)]
