"""Record files: YAML frontmatter, `##` sections and `### ID · title` blocks (model.md §4).

Edits are surgical: a block or section is replaced in place, so text people wrote around it survives.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .paths import LaeError, replace_file

# libyaml's loader when PyYAML was built with it: the pure-Python one took 2 ms a record, 0.3 s for an adopted
# project's records on every page load. Same YAML, same values.
YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
# Frontmatter already read, by its exact text: the web app reads every record on every page load, most unchanged.
_FRONTMATTER: dict[str, object] = {}


def frontmatter(text: str):
    """A record's frontmatter as values, parsed once for each distinct text (a fresh copy every time, so a caller
    can change it)."""
    if text not in _FRONTMATTER:
        if len(_FRONTMATTER) > 4096:
            _FRONTMATTER.clear()
        _FRONTMATTER[text] = yaml.load(text, Loader=YAML_LOADER)  # noqa: S506 - a safe loader
    return copy.deepcopy(_FRONTMATTER[text])


# IDs are single tokens (BK-4, RULE-2); study walkthrough steps are "Step <n>".
BLOCK_HEAD = re.compile(r"^### (Step \d+|\S+) · (.+?)\s*$")
FIELD = re.compile(r"^- ([a-z][a-z_]*):(?: (.*))?$")
ITEM = re.compile(r"^\s{2,}(?:- |\d+\. )(.*)$")
# Fields written as numbered steps rather than bullets.
NUMBERED = {"check"}


@dataclass
class Block:
    id: str
    title: str
    fields: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    start: int = 0
    end: int = 0

    def get(self, name: str, default=None):
        return self.fields.get(name, default)

    def items(self, name: str) -> list[str]:
        """A list field, whether written as indented items or as a comma-separated value."""
        value = self.fields.get(name)
        if value is None or value == "":
            return []
        if isinstance(value, list):
            return value
        return [part.strip() for part in str(value).split(",") if part.strip()]

    def render(self) -> list[str]:
        out = [f"### {self.id} · {one_line(self.title)}"]
        for name, value in self.fields.items():
            if isinstance(value, list):
                out.append(f"- {name}:")
                for i, item in enumerate(value, 1):
                    out.append(f"    {i}. {one_line(item)}" if name in NUMBERED else f"    - {one_line(item)}")
            else:
                out.append(f"- {name}: {one_line(value)}".rstrip())
        out.extend(safe_body(self.notes))
        return out


@dataclass
class Doc:
    path: Path
    meta: dict
    lines: list[str]

    # ----- sections -----
    def _section_span(self, name: str) -> tuple[int, int] | None:
        start = None
        for i, line in outside_fences(self.lines):
            if line.startswith("## "):
                if start is not None:
                    return start, i
                if line[3:].strip().lower().startswith(name.lower()):
                    start = i
        return (start, len(self.lines)) if start is not None else None

    def section(self, name: str) -> str:
        span = self._section_span(name)
        if not span:
            return ""
        return "\n".join(self.lines[span[0] + 1:span[1]]).strip()

    def set_section(self, name: str, text: str, heading: str | None = None, order: list[str] | tuple = ()) -> None:
        """Create or replace a section. A new one goes before the first section that `order` (the record's template)
        puts after it, else at the end."""
        span = self._section_span(name)
        body = ([""] + safe_body(text.strip().splitlines()) + [""]) if text.strip() else [""]
        if span:
            self.lines[span[0] + 1:span[1]] = body
            return
        names = [s.lower() for s in order]
        later = order[names.index(name.lower()) + 1:] if name.lower() in names else []
        before = next((span for s in later if (span := self._section_span(s))), None)
        if before:
            self.lines[before[0]:before[0]] = [f"## {heading or name}"] + body
        else:
            if self.lines and self.lines[-1].strip():
                self.lines.append("")
            self.lines += [f"## {heading or name}"] + body

    def append_to_section(self, name: str, line: str) -> None:
        current = self.section(name)
        self.set_section(name, (current + "\n" + line) if current else line)

    # ----- blocks -----
    def blocks(self, section: str | None = None) -> list[Block]:
        lo, hi = 0, len(self.lines)
        if section:
            span = self._section_span(section)
            if not span:
                return []
            lo, hi = span
        found: list[Block] = []
        fenced = {i for i in range(len(self.lines))} - {i for i, _ in outside_fences(self.lines)}
        i = lo
        while i < hi:
            m = BLOCK_HEAD.match(self.lines[i]) if i not in fenced else None
            if not m:
                i += 1
                continue
            j = i + 1
            while j < hi and (j in fenced or not self.lines[j].startswith(("## ", "### "))):
                j += 1
            block = parse_block(m.group(1), m.group(2), self.lines[i + 1:j], self.path, i + 1)
            block.start, block.end = i, j
            found.append(block)
            i = j
        return found

    def block(self, block_id: str) -> Block | None:
        return next((b for b in self.blocks() if b.id == block_id), None)

    def put_block(self, block: Block, section: str | None = None, heading: str | None = None) -> None:
        """Replace the block with the same ID, or append it to the end of `section`."""
        current = self.block(block.id)
        rendered = block.render()
        trailing = [""]
        if current:
            self.lines[current.start:current.end] = rendered + trailing
            return
        if section is None:
            raise LaeError(f"No block {block.id} in {self.path.name}")
        span = self._section_span(section)
        if not span:
            self.set_section(section, "", heading)
            span = self._section_span(section)
        end = span[1]
        while end > span[0] + 1 and not self.lines[end - 1].strip():
            end -= 1
        self.lines[end:end] = ([""] if self.lines[end - 1].strip() else []) + rendered + trailing

    # ----- file -----
    def text(self) -> str:
        head = yaml.safe_dump(self.meta, sort_keys=False, allow_unicode=True, width=1000).strip()
        body = "\n".join(self.lines).strip("\n")
        return f"---\n{head}\n---\n{body}\n"

    def save(self) -> None:
        # Written to a temporary file and moved into place, so a reader never sees half a record.
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(self.text(), encoding="utf-8")
        replace_file(tmp, self.path)


def parse_block(block_id: str, title: str, lines: list[str], path: Path, lineno: int) -> Block:
    block = Block(block_id, title)
    current: str | None = None
    for offset, line in enumerate(lines):
        if not line.strip():
            continue
        m = FIELD.match(line)
        if m:
            current = m.group(1)
            value = (m.group(2) or "").strip()
            block.fields[current] = value if value else []
            continue
        m = ITEM.match(line)
        if m and current is not None and isinstance(block.fields[current], list):
            block.fields[current].append(m.group(1).strip())
            continue
        if line.startswith("- ") and current is not None:
            raise LaeError(f"{path}:{lineno + offset}: `{line.strip()}` isn't a valid field (expected `- name: value`)")
        block.notes.append(line)
        current = None
    # An empty list field that never received items is an empty value.
    for name, value in list(block.fields.items()):
        if value == []:
            block.fields[name] = ""
    return block


# Frontmatter kept between LAE's runs, in the project's local folder: the session-start digest reads every record,
# and parsing two years of them (2,400 files) took half a second each time. Keyed by the record's path, used only
# while the hash of its frontmatter text matches, so an edit by anyone is simply parsed again.
_DISK: dict[str, list] = {}
_DISK_FILE: Path | None = None
_DISK_DIRTY = False


def use_cache(file: Path) -> None:
    global _DISK, _DISK_FILE, _DISK_DIRTY
    if file == _DISK_FILE:
        return
    _DISK_FILE, _DISK_DIRTY = file, False
    try:
        _DISK = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # not written yet, or cut short: it is rebuilt as records are read
        _DISK = {}


def save_cache() -> None:
    global _DISK_DIRTY
    if not (_DISK_DIRTY and _DISK_FILE):
        return
    keep = {k: v for k, v in _DISK.items() if Path(k).is_file()}
    tmp = _DISK_FILE.with_name(_DISK_FILE.name + ".tmp")
    try:
        tmp.write_text(json.dumps(keep, ensure_ascii=False), encoding="utf-8")
        replace_file(tmp, _DISK_FILE)
    except OSError:  # only speed is lost: the next run parses again
        return
    _DISK_DIRTY = False


def _cacheable(value) -> bool:
    """Values JSON gives back unchanged (an unquoted date in YAML is a date object, which JSON can't hold)."""
    try:
        return json.loads(json.dumps(value)) == value
    except (TypeError, ValueError):
        return False


def load(path: Path) -> Doc:
    global _DISK_DIRTY
    text = path.read_text(encoding="utf-8")
    end = text.find("\n---", 4) if _DISK_FILE and text.startswith("---\n") else -1
    if end < 0:
        return parse(path, text)
    head, key = text[4:end], str(path)
    digest = hashlib.sha1(head.encode("utf-8")).hexdigest()
    hit = _DISK.get(key)
    if hit and hit[0] == digest:
        _FRONTMATTER.setdefault(head, hit[1])
    doc = parse(path, text)
    if not (hit and hit[0] == digest) and _cacheable(_FRONTMATTER.get(head)):
        _DISK[key] = [digest, _FRONTMATTER[head]]
        _DISK_DIRTY = True
    return doc


def parse(path: Path, text: str) -> Doc:
    """A record from its text: a file, or the file as it was at an earlier commit."""
    if not text.startswith("---\n"):
        return Doc(path, {}, text.splitlines())
    end = text.find("\n---", 4)
    if end < 0:
        raise LaeError(f"{path}: the frontmatter isn't closed with `---`")
    try:
        meta = frontmatter(text[4:end]) or {}
    except yaml.YAMLError as e:
        raise LaeError(f"{path}: unreadable frontmatter: {e}") from e
    if not isinstance(meta, dict):
        raise LaeError(f"{path}: the frontmatter must be a set of `name: value` lines")
    rest = text[end + 4:]
    if rest.startswith("\n"):
        rest = rest[1:]
    return Doc(path, meta, rest.splitlines())


def new_doc(path: Path, meta: dict, sections: list[str]) -> Doc:
    lines: list[str] = []
    for heading in sections:
        lines += [f"## {heading}", ""]
    return Doc(path, meta, lines)


QUOTED = re.compile(r'"((?:[^"\\]|\\.)*)"')


def outside_fences(lines: list[str]):
    """(index, line) for lines outside fenced code blocks: a `## ` inside a fence is content, not a heading."""
    fence = None
    for i, line in enumerate(lines):
        m = re.match(r"^(`{3,}|~{3,})", line)
        if m:
            if fence is None:
                fence = m.group(1)
                continue
            if line.strip().startswith(fence) and not line.strip()[len(fence):].strip():
                fence = None
                continue
        if fence is None:
            yield i, line


def one_line(value) -> str:
    """Field values and titles are single lines: a person's multi-line note must not become record syntax."""
    return " ".join(str(value).split()) if isinstance(value, str) and ("\n" in value or "\r" in value) else str(value)


def safe_body(lines: list[str]) -> list[str]:
    """Free text inside a section or block: a line that would read as a heading is escaped, so it stays text."""
    return ["\\" + line if re.match(r"^#{1,6}\s", line) else line for line in lines]


def quote(text: str) -> str:
    return '"' + one_line(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def mask_quotes(text: str) -> str:
    """The text with every quoted string blanked out (same length), so markers are only found outside quotes."""
    return QUOTED.sub(lambda m: '"' + "x" * (len(m.group(0)) - 2) + '"', text)


def unquote_all(text: str) -> list[str]:
    return [m.group(1).replace('\\"', '"').replace("\\\\", "\\") for m in QUOTED.finditer(text)]
