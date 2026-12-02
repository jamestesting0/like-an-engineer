"""Git merge driver for `.lae/` records (model.md §18): merges block by block instead of line by line."""

from __future__ import annotations

import os

import subprocess
from pathlib import Path

import yaml

from .paths import LaeError
from .records import Block, load, outside_fences

APPEND_ONLY = {"history", "confirmations"}


class Conflict(Exception):
    pass


def _three(base, ours, theirs):
    if ours == theirs:
        return ours
    if ours == base:
        return theirs
    if theirs == base:
        return ours
    raise Conflict


def _merge_confirmations(ours: list[str], theirs: list[str]) -> list[str]:
    """Both sides' confirmations, one per (time, person). Markers only get appended (`retracted …`, `seen …`), so
    when both sides have the same confirmation, the annotations from both are kept: a retraction on one side is
    never undone by the other side's older copy."""
    def key(line: str) -> str:
        return " ".join(line.split(" ")[:2])
    merged: dict[str, str] = {}
    for line in ours + theirs:
        k = key(line)
        current = merged.get(k)
        if current is None or line.startswith(current):
            merged[k] = line
        elif not current.startswith(line):
            cut = os.path.commonprefix([current, line]).rfind(" ")
            merged[k] = current + " " + line[cut + 1:]
    return list(merged.values())


def _merge_block(base: Block | None, ours: Block, theirs: Block) -> Block:
    fields = {}
    base_fields = base.fields if base else {}
    for name in list(ours.fields) + [n for n in theirs.fields if n not in ours.fields]:
        o, t, b = ours.fields.get(name), theirs.fields.get(name), base_fields.get(name)
        if name == "confirmations":
            fields[name] = _merge_confirmations(ours.items(name) if o is not None else [],
                                                theirs.items(name) if t is not None else [])
        elif name in APPEND_ONLY:
            items = ours.items(name) if o is not None else []
            items = items + [x for x in (theirs.items(name) if t is not None else []) if x not in items]
            fields[name] = items
        elif o is None:
            fields[name] = t
        elif t is None:
            fields[name] = o
        else:
            fields[name] = _three(b, o, t)
    title = _three(base.title if base else None, ours.title, theirs.title)
    notes = _three(base.notes if base else None, ours.notes, theirs.notes)
    return Block(ours.id, title, fields, notes)


def _sections(lines: list[str]) -> list[tuple[str, list[str]]]:
    out, name, current = [], "", []
    headings = {i for i, line in outside_fences(lines) if line.startswith("## ")}
    for i, line in enumerate(lines):
        if i in headings:
            out.append((name, current))
            name, current = line, []
        else:
            current.append(line)
    out.append((name, current))
    return out


def _split(doc_lines: list[str], path: Path) -> list[tuple[str, list[str], list[Block]]]:
    """Each section as (heading, text that isn't a block, blocks in order)."""
    from .records import Doc
    result = []
    for heading, body in _sections(doc_lines):
        tmp = Doc(path, {}, body)
        blocks = tmp.blocks()
        covered = set()
        for b in blocks:
            covered.update(range(b.start, b.end))
        text = [line for i, line in enumerate(body) if i not in covered]
        result.append((heading, text, blocks))
    return result


def merge_text(base_path: Path, ours_path: Path, theirs_path: Path) -> str:
    base, ours, theirs = load(base_path), load(ours_path), load(theirs_path)
    meta = {}
    for key in list(ours.meta) + [k for k in theirs.meta if k not in ours.meta]:
        if key not in ours.meta:
            meta[key] = theirs.meta[key]
        elif key not in theirs.meta:
            meta[key] = ours.meta[key]
        else:
            meta[key] = _three(base.meta.get(key), ours.meta[key], theirs.meta[key])
    b_secs = {h: (t, bl) for h, t, bl in _split(base.lines, base_path)}
    t_secs = _split(theirs.lines, theirs_path)
    t_map = {h: (t, bl) for h, t, bl in t_secs}
    out_lines: list[str] = []
    headings = [h for h, _, _ in _split(ours.lines, ours_path)]
    headings += [h for h, _, _ in t_secs if h not in headings]
    o_map = {h: (t, bl) for h, t, bl in _split(ours.lines, ours_path)}
    for heading in headings:
        o_text, o_blocks = o_map.get(heading, (None, []))
        t_text, t_blocks = t_map.get(heading, (None, []))
        b_text, b_blocks = b_secs.get(heading, (None, []))
        text = _three(b_text, o_text, t_text) if o_text is not None and t_text is not None else (o_text if o_text is not None else t_text)
        b_by = {b.id: b for b in b_blocks}
        t_by = {b.id: b for b in t_blocks}
        merged = []
        for blk in o_blocks:
            merged.append(_merge_block(b_by.get(blk.id), blk, t_by[blk.id]) if blk.id in t_by else blk)
        merged += [blk for blk in t_blocks if blk.id not in {b.id for b in o_blocks} and blk.id not in b_by]
        if heading:
            out_lines.append(heading)
        body = list(text or [])
        while body and not body[-1].strip():
            body.pop()
        out_lines += body
        for blk in merged:
            out_lines += [""] + blk.render()
        out_lines.append("")
    head = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True, width=1000).strip()
    body = "\n".join(out_lines).strip("\n")
    return f"---\n{head}\n---\n{body}\n" if meta else body + "\n"


def driver(base: str, ours: str, theirs: str) -> int:
    """Called by git as `lae merge-driver %O %A %B`; writes the result into %A, exit 0 when clean."""
    try:
        merged = merge_text(Path(base), Path(ours), Path(theirs))
    except Conflict:
        return subprocess.run(["git", "merge-file", "-L", "yours", "-L", "base", "-L", "theirs", ours, base, theirs]).returncode or 1
    except (LaeError, yaml.YAMLError, ValueError, KeyError):
        # Anything unreadable is left to git's own line merge, which marks conflicts for `lae check` to explain.
        return subprocess.run(["git", "merge-file", ours, base, theirs]).returncode or 1
    Path(ours).write_text(merged, encoding="utf-8")
    return 0
