"""The map (model.md §11): parts and flows, their freshness against the code, and coverage."""

from __future__ import annotations

import re

from . import gitops, ids
from .paths import LaeError
from .records import Doc
from .store import Store


STEP = re.compile(r"^\s*(\d+)\.\s+(?:\[([^\]]*)\]\s*)?(.*)$")
BRANCH = re.compile(r"^\s*[-*]\s+if\s+(.*?)\s*(?:→|->)\s*(?:\[([^\]]*)\]\s*)?(.*)$", re.I)


def flow_steps(text: str) -> tuple[list[dict], list[dict]]:
    """A flow's **Steps** section (model.md §11): numbered `1. [part] what happens` lines, and branches written as
    `- if <condition> → [part] what happens` under the step they leave from.

    Agents write these by hand, so the grammar is read leniently (`->` for `→`, any capitals, any indent, no space
    after the tag) and nothing is dropped: a step or branch without a tag keeps an empty tag (`c: ""`), which the
    diagram shows in its own row and `lae check` reports."""
    steps: list[dict] = []
    branches: list[dict] = []
    for line in text.splitlines():
        if m := BRANCH.match(line):
            if steps:
                branches.append({"after": len(steps) - 1, "c": (m.group(2) or "").strip(), "label": m.group(1).strip(),
                                 "t": m.group(3).strip()})
        elif m := STEP.match(line):
            steps.append({"n": int(m.group(1)), "c": (m.group(2) or "").strip(), "t": m.group(3).strip()})
    return steps, branches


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


def coverage(store: Store) -> list[str]:
    ignore = store.settings["map"]["ignore"]
    covered = set()
    for part in store.parts:
        covered |= set(gitops.expand(store.p.root, part.meta.get("paths") or []))
    return [f for f in gitops.tracked_files(store.p.root) if f not in covered and not gitops.matches(f, ignore)
            and not f.startswith((".lae/", ".git"))]
