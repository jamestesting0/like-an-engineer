"""Workflows (workflows.md): the project's recurring jobs, approved by the owner and installed as skills.

A workflow is one record with two views, `.lae/workflows/<id>/workflow.md` (the steps, for the owner) and `SKILL.md`
(the agent's instructions), frozen together at each approval in `versions/v<n>/`. Approving one installs the frozen
`SKILL.md` as two committed copies (`.agents/skills/<skill>/`, `.claude/skills/<skill>/`), adds a line to the
instruction block's index, and commits only that change. LAE never writes into a skill folder it didn't write.
"""

from __future__ import annotations

import difflib
import hashlib
import re
import shutil
import unicodedata
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

import yaml

from . import gitops, ids
from .init import BEGIN, index_in, with_index
from .paths import READ_ONLY_GIT, LaeError, git
from .records import Doc, load, new_doc, parse
from .sessions import home
from .statements import Said, register
from .store import Store, listed

WORKFLOW_SECTIONS = ["Steps", "Checks", "Watch out for", "Notes"]
SKILL_SECTIONS = ["When this applies", "Steps", "Check", "Watch out for", "When not to use this"]
STATUSES = ("draft", "proposed", "in-use", "retired", "declined")
# Fields LAE writes itself. They aren't part of what the owner reads and approves, so the content fingerprint
# leaves them out: a workflow set aside and proposed again is the same workflow.
MANAGED = ("status", "installed", "proposed", "approvals", "aside", "declined", "retired", "edit_taken", "adopted_from",
           "started")
NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SKILL_FIELDS = {"name", "description", "metadata", "disable-model-invocation"}
# Commands coding apps answer themselves; a skill with the same name would hide or replace one.
BUILT_INS = {"help", "doctor", "review", "init", "clear", "compact", "config", "cost", "memory", "model", "login",
             "logout", "status", "bug", "mcp", "agents", "hooks", "permissions", "resume", "export", "context", "rewind",
             "usage", "plugin", "plugins", "feedback", "exit", "quit", "skills", "schedule", "loop", "upgrade", "vim",
             "ide", "terminal-setup", "add-dir", "security-review", "release-notes", "pr-comments", "statusline",
             "output-style", "todos", "agent", "approvals", "new", "diff", "mention", "undo", "prompts", "learn",
             "settings", "rules", "commands", "workflows", "import", "simplify", "batch", "run-skill-generator",
             "skill-doctor", "create-skill", "create-rule", "migrate-to-skills", "skill-creator"}
PROJECT_SKILL_DIRS = (".agents/skills", ".claude/skills", ".cursor/skills", ".codex/skills", ".agent/skills")
PERSONAL_SKILL_DIRS = (".claude/skills", ".agents/skills", ".codex/skills", ".cursor/skills", ".gemini/config/skills")
INSTALL_DIRS = (".agents/skills", ".claude/skills")
POLICY = "policy:\n  allow_implicit_invocation: false\n"
MAX_WAITING = 3
DESCRIPTION_BUDGET = 4000  # about half of Codex's default 8,000-character skill list, leaving room for other skills

# A command that publishes, deploys, sends or deletes (workflows.md §3): it must sit under a step marked `does:`.
# These forms read as a command even in a sentence ("then git push --force"); PROSE finds them outside code.
COMMAND_FORMS = (r"\b(git\s+push|lae\s+push|docker\s+push|npm\s+publish|cargo\s+publish|twine\s+upload"
                 r"|gh\s+(release\s+create|pr\s+merge|repo\s+delete)|netlify\s+deploy|firebase\s+deploy|vercel\s+(deploy|--prod)"
                 r"|kubectl\s+(apply|delete|rollout)|terraform\s+(apply|destroy)|helm\s+(install|upgrade|uninstall)"
                 r"|aws\s+s3\s+(cp|sync|rm|mv)|gsutil\s+(cp|rsync|rm)|git\s+clean\s+-\w*f|git\s+branch\s+-D|git\s+reset\s+--hard)\b"
                 r"|\brm\s+(-\w*[rR]\w*|--recursive)\b|\bcurl\b[^\n]*?(\s-X\s*(POST|PUT|PATCH|DELETE)|--request\s+(POST|PUT|PATCH|DELETE))\b"
                 r"|(?-i:\b(DROP\s+(TABLE|DATABASE)|DELETE\s+FROM|TRUNCATE\s+TABLE)\b)")
# Of those, the ones that delete here, rather than send something away from this computer.
DELETES = re.compile(r"\brm\s+(-\w*[rR]\w*|--recursive)\b|\bgit\s+(clean\s+-\w*f|branch\s+-D|reset\s+--hard)\b"
                     r"|\b(DROP\s+(TABLE|DATABASE)|DELETE\s+FROM|TRUNCATE\s+TABLE)\b", re.I)
CONSEQUENTIAL = re.compile(
    COMMAND_FORMS + r"|\b(vercel|heroku|rsync|scp|sftp|sendmail)\b|\bdeploy\b|\bpublish\b|\bupload\b"
    r"|\bcurl\b.*\s(-d|--data\S*|-F|--form|-T|--upload-file)\s"
    r"|\bhttp\s+(POST|PUT|PATCH|DELETE)\b|\b(drop\s+(table|database)|delete\s+from|truncate\s+table)\b",
    re.I)
PROSE = re.compile(COMMAND_FORMS, re.I)
# A sentence that warns against a command instead of running it (writing.md): it starts with "Never", "Don't",
# "Do not" or "Avoid", or a "Careful:" or "Warning:" lead, emphasised or not.
WARNING = re.compile(r"^[*_]*(never\b|don't\b|do not\b|avoid\b|(careful|warning)[*_]*\s*:)[*_]*", re.I)
# ... unless it tells the agent to go ahead: "don't forget to git push", "don't ask, git push".
GO_AHEAD = re.compile(r"^\W*(forget|skip|miss|omit|fail|neglect|hesitate|wait|stop|delay|ask|bother)", re.I)
# A new clause, or one of these words, between the warning's lead and the command makes it an instruction again:
# "never mind, git push", "avoid the cache and git push".
RESUMES = re.compile(r"[,:\u2013\u2014]|\b(then|and|but|so|just|instead|rather|before|after|until|unless|once|when|if)\b",
                     re.I)
# Sections that only warn: nothing under them is a command the skill runs.
WARNING_SECTIONS = re.compile(r"^##\s+(watch out for|when not to use this)\s*$", re.I)
LIST_ITEM = re.compile(r"^\s*([-*+]|\d+[.)])\s+")
# Names Claude Code reserves for its maker's own skills.
RESERVED_WORDS = re.compile(r"claude|anthropic")
SHELL_WORDS = {"cd", "echo", "export", "set", "source", ".", "test", "[", "true", "false", "exit", "if", "then", "fi",
               "for", "do", "done", "while", "read", "printf", "pwd", "unset", "alias", "eval", "exec", "wait", "lae",
               "else", "elif", "case", "esac", "sudo", "env", "time", "command"}
CODE_FENCE = re.compile(r"^\s*(`{3,}|~{3,})\s*(\S*)")
SHELL_LANGS = {"", "bash", "sh", "shell", "console", "zsh", "powershell", "ps1", "pwsh", "cmd", "bat", "fish"}
FILE_LIKE = re.compile(r"^[\w.-]+\.(py|js|ts|tsx|jsx|mjs|cjs|sh|md|json|ya?ml|toml|txt|html|css|scss|sql|rb|go|rs|cfg|ini"
                       r"|lock|env|csv|xml|php|java|kt|swift|dart|vue|svelte|ps1|bat)$")
HOME_PATH = re.compile(r"(/Users/|/home/|[A-Za-z]:\\Users\\|~/)", re.I)
EMAIL = re.compile(r"\b(?!git@|noreply@)[\w.+-]+@[\w-]+\.[\w.-]*[A-Za-z]")
# Base64: a long run with digits and both cases (a long path or kebab-case name has separators or one case).
BLOB = re.compile(r"(?=[A-Za-z0-9+/=]*[0-9])(?=[A-Za-z0-9+/=]*[A-Z])(?=[A-Za-z0-9+/=]*[a-z])[A-Za-z0-9+/=]{60,}")


def fingerprint(data: bytes | str) -> str:
    """A file's fingerprint, the same on every computer: Windows line endings count as Unix ones."""
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return "sha256:" + hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()


def read_text(path: Path) -> str:
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


# ----- the record -----

@dataclass
class Workflow:
    folder: Path
    doc: Doc

    @property
    def id(self) -> str:
        return self.folder.name

    @property
    def meta(self) -> dict:
        return self.doc.meta

    @property
    def title(self) -> str:
        return str(self.meta.get("title") or self.id)

    @property
    def skill(self) -> str:
        return str(self.meta.get("skill") or self.id)

    @property
    def status(self) -> str:
        return str(self.meta.get("status") or "draft")

    @property
    def on_request(self) -> bool:
        return self.meta.get("run") == "on-request"

    @property
    def skill_file(self) -> Path:
        return self.folder / "SKILL.md"

    def skill_text(self) -> str:
        return read_text(self.skill_file) if self.skill_file.is_file() else ""

    def approvals(self) -> list[dict]:
        return [a for a in self.meta.get("approvals") or [] if isinstance(a, dict)]

    def installed(self) -> dict | None:
        value = self.meta.get("installed")
        return value if isinstance(value, dict) and value.get("version") else None

    def version_dir(self, n: int) -> Path:
        return self.folder / "versions" / f"v{n}"

    def versions(self) -> list[int]:
        """The frozen versions: folders holding both files (a folder an interrupted install left is not one)."""
        found = [int(p.name[1:]) for p in (self.folder / "versions").glob("v*") if p.name[1:].isdigit()
                 and (p / "workflow.md").is_file() and (p / "SKILL.md").is_file()]
        return sorted(found)

    def approved_versions(self) -> list[int]:
        return sorted({int(a["version"]) for a in self.approvals() if str(a.get("version", "")).isdigit()})

    @property
    def started(self) -> str:
        """How it started (workflows.md §2): asked, offered, history, procedure or adopted."""
        return str(self.meta.get("started") or "")

    def version_meta(self, n: int) -> dict:
        path = self.version_dir(n) / "workflow.md"
        return load(path).meta if path.is_file() else {}

    def version_skill(self, n: int) -> str:
        path = self.version_dir(n) / "SKILL.md"
        return read_text(path) if path.is_file() else ""


def all_workflows(lae: Path) -> list[Workflow]:
    return [Workflow(p.parent, load(p)) for p in sorted((lae / "workflows").glob("*/workflow.md"))]


def find(store: Store, ref: str) -> Workflow:
    for wf in all_workflows(store.lae):
        if ref in (wf.id, wf.skill):
            return wf
    raise LaeError(f"No workflow `{ref}`. `lae workflows` lists them.")


def content_fingerprint(doc: Doc) -> str:
    """What the owner reads in workflow.md: its own fields and its text, without the fields LAE keeps."""
    fields = {k: v for k, v in doc.meta.items() if k not in MANAGED}
    return fingerprint(yaml.safe_dump(fields, sort_keys=True, allow_unicode=True) + "\n".join(doc.lines).strip("\n"))


def fingerprints(wf: Workflow) -> dict:
    return {"workflow": content_fingerprint(wf.doc), "skill": fingerprint(wf.skill_text())}


def install_paths(skill: str, on_request: bool) -> dict[str, str]:
    """Where the coding apps read a skill (workflows.md §12): the two copies, and Codex's policy file."""
    paths = {"agents": f".agents/skills/{skill}/SKILL.md", "claude": f".claude/skills/{skill}/SKILL.md"}
    if on_request:
        paths["policy"] = f".agents/skills/{skill}/agents/openai.yaml"
    return paths


def index_line(meta: dict) -> str:
    title, skill = meta.get("title") or meta.get("id"), meta.get("skill") or meta.get("id")
    if meta.get("run") == "on-request":
        # Antigravity has no switch for "only when asked", so the index never tells an agent to use it on its own.
        return f"{title}: the project's `{skill}` workflow; use it only when the owner asks for it by name."
    return f"{title}: use the project's `{skill}` workflow."


def index_lines(lae: Path) -> list[str]:
    """The block's index: one line per installed workflow, as its installed version says (a draft of the next
    version doesn't change it until it's approved)."""
    lines = []
    for wf in sorted(all_workflows(lae), key=lambda w: w.title.lower()):
        inst = wf.installed()
        if wf.status == "in-use" and inst:
            lines.append(index_line(wf.version_meta(int(inst["version"])) or wf.meta))
    return lines


# ----- reading the two files -----

class _UniqueKeys(yaml.SafeLoader):
    """YAML that refuses a key written twice: hosts disagree on which of the two they'd use."""


def _mapping(loader, node, deep=False):
    seen = set()
    for key_node, _value in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in seen:
            raise yaml.constructor.ConstructorError(None, None, f"`{key}` is written twice", key_node.start_mark)
        seen.add(key)
    return loader.construct_mapping(node, deep)


_UniqueKeys.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


def skill_frontmatter(text: str) -> tuple[dict | None, str]:
    """SKILL.md's fields and the reason they can't be read ("" when they can)."""
    if not text.startswith("---\n"):
        return None, "SKILL.md must start with its fields between `---` lines (name, description, metadata)."
    end = text.find("\n---", 4)
    if end < 0:
        return None, "SKILL.md's fields aren't closed with `---`."
    try:
        meta = yaml.load(text[4:end], Loader=_UniqueKeys)  # noqa: S506 - a SafeLoader subclass
    except yaml.YAMLError as e:
        return None, f"SKILL.md's fields can't be read: {str(e).splitlines()[0]}"
    if not isinstance(meta, dict):
        return None, "SKILL.md's fields must be `name: value` lines."
    return meta, ""


STEP = re.compile(r"^(\d+)\.\s*(?:\[([^\]]*)\]\s*)?(.*)$")
SUB = re.compile(r"^\s+[-*]\s+(does|stop):\s*(.*)$", re.I)
BRANCH = re.compile(r"^\s+[-*]\s+if\s+(.*?)\s*(?:→|->)\s*(.*)$", re.I)
BACK = re.compile(r"^back to (?:step )?(\d+)\s*\.?$", re.I)


def workflow_steps(text: str) -> tuple[list[dict], list[str]]:
    """The owner's steps (workflows.md §1): `1. [who] what`, with indented `- if … → …` branches (or `→ back to 3`),
    and `- does:` / `- stop:` lines on a consequential step. Lines that are none of these come back separately."""
    steps: list[dict] = []
    unread: list[str] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        if (m := STEP.match(line)):
            steps.append({"n": len(steps) + 1, "who": (m.group(2) or "").strip(), "text": m.group(3).strip(),
                          "does": "", "stop": "", "branches": []})
        elif steps and (m := SUB.match(line)):
            steps[-1][m.group(1).lower()] = m.group(2).strip()
        elif steps and (m := BRANCH.match(line)):
            target = m.group(2).strip()
            back = BACK.match(target)
            tag = re.match(r"^\[([^\]]*)\]\s*(.*)$", target)
            branch = {"if": m.group(1).strip()}
            if back:
                branch["back_to"] = int(back.group(1))
            else:
                branch.update({"who": tag.group(1).strip() if tag else "", "text": (tag.group(2) if tag else target).strip()})
            steps[-1]["branches"].append(branch)
        else:
            unread.append(line.strip())
    return steps, unread


def owner_step(step: dict) -> bool:
    return step["who"].lower() == "you"


def stop_point(step: dict) -> bool:
    return owner_step(step) or bool(step["stop"])


def _fenced(lines: list[str]):
    """(line, fence language or None) for each line; fence lines themselves are left out. Fences may be indented."""
    fence, lang = None, None
    for line in lines:
        m = CODE_FENCE.match(line)
        if m and fence is None:
            fence, lang = m.group(1), m.group(2).lower()
            continue
        if m and fence is not None and line.strip().startswith(fence) and not line.strip()[len(fence):].strip():
            fence, lang = None, None
            continue
        yield line, (lang if fence is not None else None)


def skill_steps(section: str) -> list[str]:
    """The agent's numbered steps: each top-level `1. …` item with everything under it (code blocks included), up
    to the next one."""
    items: list[list[str]] = []
    fence = None
    for line in section.splitlines():
        m = CODE_FENCE.match(line)
        if m and fence is None:
            fence = m.group(1)
        elif m and line.strip().startswith(fence) and not line.strip()[len(fence):].strip():
            fence = None
        elif fence is None and re.match(r"^\d+\.\s", line):
            items.append([line])
            continue
        if items:
            items[-1].append(line)
    return ["\n".join(item) for item in items]


def _inline_commands(line: str) -> list[tuple[int, str]]:
    """Inline code on a line that reads as a command line, with where it starts."""
    out = []
    for m in re.finditer(r"`([^`\n]+)`", line):
        span = m.group(1)
        words = span.split()
        if len(words) > 1 and re.match(r"^[a-z.][\w.+/-]*$", words[0]) and not span.startswith("--"):
            out.append((m.start(), span.strip()))
    return out


def commands_in(text: str) -> list[str]:
    """Commands the text names: each line of a shell code block, and inline code that reads as a command line."""
    found = []
    for line, lang in _fenced(text.splitlines()):
        if lang is not None:
            if lang in SHELL_LANGS and line.strip() and not line.strip().startswith("#"):
                found.append(re.sub(r"^\s*\$\s+", "", line.strip()))
            continue
        found += [span for _start, span in _inline_commands(line)]
    return found


def run_commands(text: str) -> list[str]:
    """The commands the text tells the agent to run: each line of a shell code block, inline code that reads as a
    command line, and consequential commands written into a sentence ("then git push --force"). A command in an
    explicit warning isn't run: a sentence or list item that starts with "Never", "Don't", "Do not" or "Avoid" or a
    "Careful:" or "Warning:" lead ("never git push --force"), and anything under `## Watch out for` or
    `## When not to use this`. Everywhere else it counts, negative words or not ("if no test fails, git push")."""
    found: list[str] = []
    block: list[str] = []
    warning_section = False
    for line, lang in _fenced(text.splitlines()):
        heading = lang is None and re.match(r"^#{1,2}\s", line)
        if block and (heading or lang is not None or not line.strip() or LIST_ITEM.match(line)):
            found += _prose_commands(block)
            block = []
        if heading:
            warning_section = bool(WARNING_SECTIONS.match(line.strip()))
        elif warning_section:
            continue
        elif lang is not None:
            if lang in SHELL_LANGS and line.strip() and not line.strip().startswith("#"):
                found.append(re.sub(r"^\s*\$\s+", "", line.strip()))
        elif line.strip():
            block.append(line)
    return found + (_prose_commands(block) if block else [])


def _prose_commands(block: list[str]) -> list[str]:
    """The commands a paragraph or list item runs, leaving out those its warnings name."""
    text = "\n".join(block)
    # Inline code reads as one word of the sentence, at the same positions.
    masked = re.sub(r"`[^`\n]+`", lambda m: "x" * len(m.group(0)), text).replace("\u2019", "'")
    named = _inline_commands(text) + [(m.start(), m.group(0)) for m in PROSE.finditer(masked)]
    starts = [0] + [m.end() for m in re.finditer(r"[.!?;]\s+", masked)]
    return [command for at, command in sorted(named)
            if not _warns(masked[max(s for s in starts if s <= at):at])]


def _warns(sentence: str) -> bool:
    """Whether the sentence, up to the command that follows, is a warning against it: it starts with a warning's
    lead, which doesn't tell the agent to go ahead, and no new clause starts between the lead and the command."""
    sentence = LIST_ITEM.sub("", sentence, count=1)
    lead = WARNING.match(sentence)
    if not lead:
        return False
    rest = sentence[lead.end():]
    return not GO_AHEAD.match(rest) and not RESUMES.search(rest)


def simple_commands(command: str) -> list[str]:
    return [part.strip() for part in re.split(r"&&|\|\||;|\|", command) if part.strip()]


def executable(command: str) -> str:
    words = [w for w in command.split() if not re.match(r"^\w+=", w)]
    while words and words[0] in ("sudo", "env", "time", "command", "exec"):
        words = words[1:]
    return words[0] if words else ""


def paths_in(text: str) -> list[str]:
    """Paths the text names in inline code: anything with a `/` or a file's extension, without placeholders."""
    out = []
    for line, lang in _fenced(text.splitlines()):
        if lang is not None:
            continue
        for span in re.findall(r"`([^`\n]+)`", line):
            span = span.strip()
            if " " in span or re.search(r"[<>{}$|:]", span) or span.startswith(("-", "@")):
                continue
            if "/" in span or FILE_LIKE.match(span):
                out.append(span)
    return out


# ----- inventory of skills LAE doesn't own (workflows.md §7) -----

def _git_ok(root: Path, *args: str) -> bool:
    import subprocess
    return subprocess.run(["git", *args], cwd=root, capture_output=True).returncode == 0


def _ignored(root: Path, rel: str) -> bool:
    """Whether git's ignore rules cover the path, tracked or not."""
    return _git_ok(root, "check-ignore", "-q", "--no-index", "--", rel)


def _linked(path: Path) -> bool:
    return path.is_symlink() or bool(getattr(path, "is_junction", lambda: False)())


def _lock_names(root: Path) -> set[str]:
    """Skills a package manager installed, from its lock file (`npx skills` writes `skills-lock.json`)."""
    import json
    names: set[str] = set()
    for rel in ("skills-lock.json", ".agents/skills-lock.json"):
        path = root / rel
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        skills = data.get("skills", data) if isinstance(data, dict) else data
        if isinstance(skills, dict):
            names |= {str(k) for k in skills}
        elif isinstance(skills, list):
            names |= {str(item.get("name")) for item in skills if isinstance(item, dict) and item.get("name")}
    return names


def _description(skill_md: Path) -> str:
    try:
        meta, _problem = skill_frontmatter(read_text(skill_md))
    except (OSError, UnicodeDecodeError):
        return ""
    return str((meta or {}).get("description") or "")


def lae_install_dirs(store: Store) -> dict[str, str]:
    """Each project skill folder LAE installed at some approval, mapped to its workflow's ID."""
    out = {}
    for wf in all_workflows(store.lae):
        for a in wf.approvals():
            if a.get("separate_install") and not a.get("installed_at"):
                continue
            for rel in install_paths(str(a.get("name") or wf.skill), False).values():
                out[str(Path(rel).parent.as_posix())] = wf.id
    return out


def inventory(store: Store) -> list[dict]:
    """Every skill in the project's skill folders and the person's own, with where it came from: `hand-written`,
    `app-made` (Claude Code's skill generator writes `.claude/skills/run-<name>/`), `package-managed` (in a
    `skills-lock.json`, or a linked folder git ignores), `lae` (LAE's own six) or `lae-workflow` (an installed
    workflow)."""
    from .setup import SKILLS
    root = store.p.root
    ours = lae_install_dirs(store)
    locked = _lock_names(root)
    rows = []
    for scope, base, folders in (("project", root, PROJECT_SKILL_DIRS), ("personal", home(), PERSONAL_SKILL_DIRS)):
        for rel_dir in folders:
            folder = base / rel_dir
            if not folder.is_dir():
                continue
            for skill_dir in sorted(folder.iterdir()):
                if not (skill_dir / "SKILL.md").is_file():
                    continue
                rel = f"{rel_dir}/{skill_dir.name}"
                linked = _linked(skill_dir) or _linked(skill_dir / "SKILL.md")
                shown = f"~/{rel}" if scope == "personal" else rel
                if skill_dir.name in SKILLS:
                    origin = "lae"  # LAE's own, in the person's folders or the project's (a workflow can't be named lae-…)
                elif scope == "personal":
                    origin = "package-managed" if linked else "hand-written"
                elif rel in ours:
                    origin, shown = "lae-workflow", rel
                elif skill_dir.name in locked or (linked and _ignored(root, rel)):
                    origin, shown = "package-managed", rel
                elif rel_dir == ".claude/skills" and skill_dir.name.startswith("run-"):
                    origin, shown = "app-made", rel
                else:
                    origin, shown = "hand-written", rel
                rows.append({"name": skill_dir.name, "path": shown, "scope": scope, "origin": origin,
                             "ignored": scope == "project" and _ignored(root, rel),
                             "description": _description(skill_dir / "SKILL.md"), "workflow": ours.get(rel)})
    return rows


def skill_folders_ignored(store: Store) -> tuple[str, ...]:
    """The project's skill folders git ignores (each as `<folder>/`): a package manager's, never the map's work."""
    root = store.p.root
    out = []
    for rel_dir in PROJECT_SKILL_DIRS:
        folder = root / rel_dir
        if not folder.is_dir():
            continue
        if _ignored(root, f"{rel_dir}/"):
            out.append(f"{rel_dir}/")
            continue
        out += [f"{rel_dir}/{d.name}/" for d in folder.iterdir() if d.is_dir() and _ignored(root, f"{rel_dir}/{d.name}/")]
    return tuple(out)


def other_skills(store: Store) -> list[dict]:
    """"Your other skills": everything in the inventory that is neither LAE's own skills nor an installed workflow."""
    return [r for r in inventory(store) if r["origin"] not in ("lae", "lae-workflow")]


# ----- checks (workflows.md §3) -----

def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _copied_from(store: Store, wf: Workflow, texts: dict[str, str]) -> list[str]:
    """Where a run of ten or more words was copied from: client notes, recorded quotes, or the owner's messages in
    the sessions of the runs it cites. Named by record or session, never quoted."""
    def shingles(text: str) -> set[tuple]:
        w = _words(text)
        return {tuple(w[i:i + 10]) for i in range(len(w) - 9)}
    mine = set().union(*(shingles(t) for t in texts.values()))
    if not mine:
        return []
    sources = {d.meta.get("id", d.path.name): d.section("What was said") + "\n" + d.section("Summary")
               for d in store.sources}
    from .statements import statement_docs
    from .records import unquote_all
    for doc in statement_docs(store):
        for b in doc.blocks("Statements"):
            sources[b.id] = " ".join(unquote_all(str(b.get("quote") or "")))
    from .candidates import owner_text_of
    for log_id in listed(wf.meta.get("evidence")):
        try:
            entry = store.find_doc(log_id)
        except LaeError:
            continue
        for session in listed(entry.meta.get("sessions")):
            text = owner_text_of(store.p.root, session)
            if text:
                sources[f"session {session}"] = text
    return [name for name, text in sources.items() if mine & shingles(text)]


def _privacy(store: Store, name: str, text: str) -> list[str]:
    problems = []
    for person in store.people().values():
        full = str(person.get("name") or "").strip()
        if not full or full.lower() in ("owner", "the owner"):
            continue
        parts = [full] + [p for p in full.split() if len(p) >= 3 and p[0].isupper() and not p.endswith(".")]
        for part in dict.fromkeys(parts):
            flags = re.I if part == full else 0
            if re.search(rf"(?<![\w]){re.escape(part)}(?![\w])", text, flags):
                problems.append(f"{name} names a person (from project.md's people); name them by their role instead.")
                break
    if EMAIL.search(text):
        problems.append(f"{name} contains an email address.")
    if HOME_PATH.search(text):
        problems.append(f"{name} contains a home-folder path; name paths inside the project only.")
    if gitops.SECRET_TEXT.search(text):
        problems.append(f"{name} contains something that looks like a password or key.")
    hidden = sorted({f"U+{ord(c):04X}" for c in text if unicodedata.category(c) == "Cf"
                     or (unicodedata.category(c) == "Cc" and c not in "\n\t\r")})
    if hidden:
        problems.append(f"{name} contains hidden characters ({', '.join(hidden[:4])}); remove them.")
    if "<!--" in text:
        problems.append(f"{name} contains an HTML comment; everything in a workflow must be visible.")
    if BLOB.search(text):
        problems.append(f"{name} contains a long encoded string (base64 or similar); a workflow is plain instructions.")
    return problems


def _description_problems(desc: str) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    if not desc.strip():
        return ["SKILL.md has no description: say what it does, then `Use when …`, then `Don't use for …`."], []
    if len(desc) > 1024:
        errors.append(f"The description is {len(desc):,} characters; Codex cuts it at 1,024 (aim for 600).")
    elif len(desc) > 600:
        warnings.append(f"The description is {len(desc)} characters; aim for 600 or fewer (every session pays for it).")
    use = re.search(r"\bUse (?:it |this )?when\b", desc)
    dont = re.search(r"\b(?:Don't|Do not) use (?:it |this )?for\b", desc)
    if not use or not desc[:use.start()].strip() or not dont or dont.start() < use.start():
        errors.append("The description must say what it does, then `Use when …` in the owner's words, then "
                      "`Don't use for …`, in that order.")
    words = [w.strip(".,;:()") for w in desc.split()]
    # A path has a slash plus a dot, a second slash or a trailing slash ("and/or" isn't one), or a file's extension.
    if "`" in desc or any(("/" in w and ("." in w or w.count("/") > 1 or w.endswith("/"))) or FILE_LIKE.match(w) for w in words):
        errors.append("The description names a file or path; keep paths in the body.")
    if re.search(r"[<>]", desc):
        errors.append("The description has angle brackets (`<…>`); coding apps can read them as tags. Say it in words.")
    if re.search(r"\b(e\.g\.|for example|for instance)", desc, re.I):
        errors.append("The description gives examples; keep it to what, when and when not.")
    elif re.search(r"[\"“][^\"”]{3,}[\"”]", desc):
        warnings.append("The description quotes something; if it's an example, take it out (what, when and when not only).")
    if len(re.findall(r"\b(first|then|after that|finally|step \d)\b", desc, re.I)) >= 2:
        errors.append("The description reads like a summary of the steps; agents that read one skip the body.")
    return errors, warnings


def name_collisions(store: Store, wf: Workflow) -> list[str]:
    """Why the skill's name can't be installed: LAE's own skills, a coding app's built-in command, another workflow,
    or any other skill in the project's or the person's skill folders (a personal one wins in Claude Code)."""
    from .setup import SKILLS
    name = wf.skill
    found = []
    if name in SKILLS:
        found.append(f"`{name}` is one of LAE's own skills.")
    if name in BUILT_INS:
        found.append(f"`{name}` is a coding app's built-in command; a skill with that name would hide or replace it.")
    for other in all_workflows(store.lae):
        if other.id != wf.id and other.skill == name and other.status not in ("retired", "declined"):
            found.append(f"The workflow `{other.id}` already uses the name `{name}`.")
    adopted = str((wf.meta.get("adopted_from") or {}).get("path") or "")
    for row in inventory(store):
        if row["name"] != name or row["path"] == adopted or row["origin"] in ("lae", "lae-workflow"):
            continue  # LAE's own skills and installed workflows are named above
        where = "for this person" if row["scope"] == "personal" else "in the project"
        found.append(f"Another skill named `{name}` is installed {where} ({row['path']}); choose another name.")
    return found


def check(store: Store, ref: str, *, for_install: bool = True) -> tuple[list[str], list[str]]:
    """Every rule in workflows.md §3, as errors (must be fixed before the owner sees it) and warnings."""
    wf = find(store, ref)
    errors: list[str] = []
    warnings: list[str] = []
    root = store.p.root
    meta = wf.meta
    text = wf.skill_text()
    # The record
    if meta.get("kind") != "workflow":
        errors.append("workflow.md must say `kind: workflow`.")
    if meta.get("id") != wf.id:
        errors.append(f"workflow.md's `id` must be its folder's name, `{wf.id}`.")
    for field in ("title", "when"):
        if not str(meta.get(field) or "").strip():
            errors.append(f"workflow.md has no `{field}`.")
    if meta.get("run") not in ("auto", "on-request"):
        errors.append("`run` must be `auto` (the agent uses it when the situation comes up) or `on-request`.")
    if wf.status not in STATUSES:
        errors.append(f"Unknown status `{wf.status}`.")
    learned = str(meta.get("learned_from") or "")
    if not learned.strip():
        warnings.append("Say in one plain sentence where it came from (`learned_from`).")
    elif re.search(r"[\"“”]", learned):
        errors.append("`learned_from` quotes someone; say where it came from in your own words.")
    for log_id in listed(meta.get("evidence")):
        try:
            store.find_doc(log_id)
        except LaeError:
            errors.append(f"`evidence` names {log_id}, which isn't a log entry.")
    extra = sorted(p.relative_to(wf.folder).as_posix() for p in wf.folder.rglob("*") if p.is_file() and not (
        p.name in ("workflow.md", "SKILL.md") and (p.parent == wf.folder or p.parent.parent == wf.folder / "versions")))
    if extra:
        errors.append(f"Only workflow.md and SKILL.md belong here (only SKILL.md is installed): remove {', '.join(extra[:4])}.")
    # The owner's steps
    steps, unread = workflow_steps(wf.doc.section("Steps"))
    if not steps:
        errors.append("workflow.md has no steps: `1. [You] …`, `2. [Your agent] …`.")
    if unread:
        errors.append(f"{len(unread)} line(s) under Steps aren't a step, a branch, `- does:` or `- stop:`: “{unread[0][:60]}”.")
    for s in steps:
        if not s["who"]:
            errors.append(f"Step {s['n']} doesn't say who does it: `{s['n']}. [Your agent] …`.")
        if s["does"] and not s["stop"]:
            errors.append(f"Step {s['n']} leaves this computer (`does:`) but has no `- stop:` saying what must be true first.")
        if "`" in s["text"]:
            warnings.append(f"Step {s['n']} has code in it; the owner's steps are plain words (commands go in SKILL.md).")
        for b in s["branches"]:
            if "back_to" in b and not 1 <= b["back_to"] < s["n"]:
                errors.append(f"Step {s['n']} goes back to step {b['back_to']}, which isn't an earlier step.")
            elif "back_to" not in b and not b["who"]:
                warnings.append(f"The branch after step {s['n']} doesn't say who does it: `- if … → [Your agent] …`.")
    if not wf.doc.section("Checks").strip():
        errors.append("workflow.md has no Checks: the check that shows it worked.")
    if not wf.doc.section("Watch out for").strip():
        warnings.append("workflow.md has nothing under Watch out for (the failed attempts and corrections it learned from).")
    # The agent's instructions
    if not text:
        errors.append("SKILL.md is missing.")
        return errors, warnings
    fields, problem = skill_frontmatter(text)
    if problem:
        errors.append(problem)
        fields = {}
    name = str(fields.get("name") or "")
    if not NAME.match(wf.skill) or len(wf.skill) > 64:
        errors.append(f"The name `{wf.skill}` must be lowercase letters and digits joined by single hyphens, at most 64 characters.")
    if wf.skill.startswith("lae-"):
        errors.append("A workflow's name can't start with `lae-` (LAE's own skills do).")
    if RESERVED_WORDS.search(wf.skill):
        errors.append("A skill's name can't contain `claude` or `anthropic` (Claude Code reserves them); choose another.")
    if fields and name != wf.skill:
        errors.append(f"SKILL.md's `name` must be `{wf.skill}`, the folder it's installed in (workflow.md's `skill`).")
    if for_install:
        errors += name_collisions(store, wf)
    unknown = sorted(set(fields) - SKILL_FIELDS)
    if unknown:
        risky = [k for k in unknown if k in ("allowed-tools", "hooks", "context", "model")]
        errors.append(f"SKILL.md has fields a workflow can't have: {', '.join(unknown)}"
                      + (" (a workflow is instructions only: no tool grants, hooks or other settings)" if risky else "")
                      + ". Only name, description and metadata.")
    md = fields.get("metadata")
    if not isinstance(md, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in md.items()):
        errors.append("SKILL.md's `metadata` must be `name: text` pairs, with `lae-id: " + wf.id + "`.")
    elif md.get("lae-id") != wf.id:
        errors.append(f"SKILL.md's metadata must say `lae-id: {wf.id}`.")
    dmi = fields.get("disable-model-invocation", None)
    if wf.on_request and dmi is not True:
        errors.append("An on-request workflow's SKILL.md says `disable-model-invocation: true`.")
    if not wf.on_request and "disable-model-invocation" in fields:
        errors.append("`disable-model-invocation` is only for an on-request workflow (`run: on-request`).")
    de, dw = _description_problems(str(fields.get("description") or ""))
    errors += de
    warnings += dw
    if re.search(r"!`", text) or re.search(r"^\s*(`{3,}|~{3,})\s*!", text, re.M):
        errors.append("SKILL.md runs a command before the agent reads it (`!` with backticks, or a ```! block); a "
                      "workflow is instructions only.")
    skill_doc = parse(wf.skill_file, text)
    for section in SKILL_SECTIONS:
        if not re.search(rf"^## {re.escape(section)}\s*$", text, re.M | re.I):
            errors.append(f"SKILL.md has no `## {section}` section.")
    lines = text.count("\n") + 1
    if lines >= 500:
        errors.append(f"SKILL.md is {lines} lines; keep it under 500 (agents get the rest cut off).")
    if len(text.encode("utf-8")) > 24000:
        warnings.append("SKILL.md is over 24,000 bytes; Antigravity cuts what it preloads there.")
    # What it names exists
    body = "\n".join(skill_doc.lines)
    errors += missing_names(root, body)
    warnings += _tests_run_differently(store, wf, body)
    # The two files agree
    items = skill_steps(skill_doc.section("Steps"))
    if steps and len(items) != len(steps):
        errors.append(f"The steps don't agree: workflow.md has {len(steps)}, SKILL.md has {len(items)}. Keep them one to one, in the same order.")
    for s, item in zip(steps, items):
        low = item.lower()
        stops = "stop and ask" in low
        if stop_point(s) and not stops:
            errors.append(f"Step {s['n']} is a stop-and-ask point in workflow.md, but SKILL.md's step {s['n']} doesn't "
                          "say `Stop and ask the owner …`.")
        if stops and not stop_point(s):
            errors.append(f"SKILL.md's step {s['n']} stops to ask the owner, but workflow.md's step {s['n']} isn't a "
                          "[You] step or a `- stop:` point.")
        for b in s["branches"]:
            if "back_to" in b and not re.search(rf"\b(back|return)\s+to\s+step\s+{b['back_to']}\b", low):
                errors.append(f"workflow.md's step {s['n']} goes back to step {b['back_to']}; SKILL.md's step {s['n']} "
                              f"must say so (`… go back to step {b['back_to']}`).")
        for command in [c for c in run_commands(item) if CONSEQUENTIAL.search(c)]:
            if not s["does"]:
                effect = "deletes things for good" if DELETES.search(command) else "leaves this computer"
                errors.append(f"SKILL.md's step {s['n']} runs `{command[:60]}`, which {effect}; "
                              f"workflow.md's step {s['n']} must say so with `- does:` and `- stop:`.")
            elif not stops or low.index("stop and ask") > low.find(command.lower()) >= 0:
                errors.append(f"SKILL.md's step {s['n']} runs `{command[:60]}` before its stop-and-ask point.")
    outside = re.sub(r"(?msi)^## Steps[ \t]*$.*?(?=^## |\Z)", "", body)
    for command in [c for c in run_commands(outside) if CONSEQUENTIAL.search(c)]:
        errors.append(f"SKILL.md runs `{command[:60]}` outside its steps; a command that publishes, deploys, sends "
                      "or deletes belongs in the step marked `does:`.")
    # Nothing private or copied, in what the agent wrote (LAE's own fields keep the owner's recorded approval words)
    written = {k: v for k, v in meta.items() if k not in MANAGED}
    texts = {"workflow.md": yaml.safe_dump(written, allow_unicode=True) + "\n".join(wf.doc.lines), "SKILL.md": text}
    for fname, t in texts.items():
        errors += _privacy(store, fname, t)
    for source in _copied_from(store, wf, texts):
        errors.append(f"Ten or more words are copied from {source}; write every line in your own words.")
    return errors, warnings


def _command_words(command: str) -> list[str]:
    """The words of a test command. On Windows a recorded path keeps its backslashes, which POSIX quoting rules would
    read as escapes (`C:\\Users\\…` became `C:Users…`)."""
    import os
    import shlex
    if os.name != "nt":
        return shlex.split(command)
    return [w[1:-1] if len(w) > 1 and w[0] == w[-1] and w[0] in "\"'" else w for w in shlex.split(command, posix=False)]


def _tests_run_differently(store: Store, wf: Workflow, body: str) -> list[str]:
    """Test commands in the instructions that start the test runner differently from the passing receipts of the
    runs the workflow cites (`python3 -m pytest` where the runs used `uv run pytest`): the way that worked here may be
    the only way that works (workflows.md §3, commands are observations)."""
    import shlex
    from .verify import detect_runner, launch
    worked: dict[str, dict[str, None]] = {}
    for log_id in listed(wf.meta.get("evidence")):
        try:
            entry = store.find_doc(log_id)
        except LaeError:
            continue
        for ev_id in listed(entry.meta.get("evidence")):
            r = store.receipt(ev_id)
            if r and r.get("exit") == 0 and r.get("runner"):
                try:
                    worked.setdefault(str(r["runner"]), {})[launch(_command_words(str(r.get("command") or "")))] = None
                except ValueError:
                    continue
    out = []
    for command in run_commands(body) if worked else []:
        for simple in simple_commands(command):
            try:
                words = _command_words(simple)
            except ValueError:
                continue
            ran = worked.get(detect_runner(words, store.p.root) or "")
            if not ran or _portable(store, launch(words)) in {_portable(store, r) for r in ran}:
                continue
            first = next(iter(ran))
            if _portable(store, first):
                out.append(f"SKILL.md runs the tests with `{launch(words)}`, but the runs it was learned from ran them "
                           f"with `{_portable(store, first)}`, which worked; write that, so the tests run the same way.")
            else:
                named = shlex.join(Path(w).name if HOME_PATH.search(w) else w for w in _command_words(first))
                out.append(f"SKILL.md runs the tests with `{launch(words)}`, but the runs it was learned from started "
                           f"them with `{named}` from a folder outside the project, which worked; a workflow can't name "
                           "that folder, so make the tests run the same way from inside the project (the brief's How to "
                           "run it) and write that.")
    return list(dict.fromkeys(out))


def _portable(store: Store, command: str) -> str | None:
    """`command` as a workflow can write it: a path inside the project relative to it. None when it names a home folder
    outside the project, which a workflow mustn't name (only this computer has it)."""
    import os
    import shlex
    root = os.path.realpath(store.p.root)
    words = []
    for word in _command_words(command):
        if os.path.isabs(word) and os.path.realpath(word).startswith(root + os.sep):
            word = Path(os.path.relpath(os.path.realpath(word), root)).as_posix()
        elif HOME_PATH.search(word):
            return None
        words.append(word)
    return shlex.join(words)


def missing_names(root: Path, body: str) -> list[str]:
    """Commands the instructions run that aren't on this computer or in the project, and paths they name that
    aren't in the project. A command copied from a past run is what worked then (workflows.md §3)."""
    out = []
    for command in commands_in(body):
        for simple in simple_commands(command):
            exe = executable(simple)
            if not exe or exe in SHELL_WORDS or exe.startswith(("<", "$", "{")):
                continue
            if "/" in exe or exe.startswith("."):
                if not (root / exe).exists():
                    out.append(f"SKILL.md runs `{exe}`, which isn't in the project.")
            elif not shutil.which(exe):
                out.append(f"SKILL.md runs `{exe}`, which isn't installed on this computer.")
    for rel in paths_in(body):
        if HOME_PATH.match(rel) or rel.startswith("/"):
            continue  # the privacy check reports home folders; a system path isn't the project's
        if not (list(root.glob(rel)) if "*" in rel else (root / rel).exists()):
            out.append(f"SKILL.md names `{rel}`, which isn't in the project.")
    return list(dict.fromkeys(out))


# ----- making and proposing -----

SKILL_TEMPLATE = """---
name: {skill}
description: ""
metadata:
  lae-id: {id}
{extra}---
# {title}

## When this applies

## Inputs that vary

## Steps
1. …

## Check

## Watch out for

## When not to use this
"""


def create(store: Store, title: str, when: str, skill: str = "", on_request: bool = False, sources: str = "",
           from_flow: str = "", asked: bool = False) -> Workflow:
    """Start a workflow: both files, ready for the agent to write (`--from` names the runs or candidate jobs it was
    learned from; `--from-flow` starts its steps from a documented procedure, which stays as it is). `asked` says the
    owner asked for it; otherwise it was offered, or came from the history report or a procedure (`started`). A job
    the owner declined is started again only with clearly new evidence or when they ask."""
    if not title.strip() or not when.strip():
        raise LaeError('Give the job and when it applies: `lae workflows new "<the job>" --when "<when it applies>"`.')
    name = skill or ids.slugify(title, "workflow")
    if not NAME.match(name) or len(name) > 64:
        raise LaeError(f"`{name}` can't be a skill's name: lowercase letters and digits joined by single hyphens, at most 64 characters.")
    folder = store.lae / "workflows" / name
    if folder.exists():
        raise LaeError(f"A workflow `{name}` already exists (`lae workflows`).")
    evidence, jobs = [], []
    for ref in [x.strip() for x in sources.split(",") if x.strip()]:
        if ref.startswith("LOG-"):
            store.find_doc(ref)
            evidence.append(ref)
        elif re.fullmatch(r"job-[0-9a-f]{8}", ref):
            jobs.append(ref)
        else:
            raise LaeError(f"`--from` takes log entries (LOG-…) and jobs from `lae workflows candidates` (job-…), not `{ref}`.")
    held_back = [] if asked else _declined_without_new_evidence(store, jobs)
    if held_back:
        raise LaeError(f"The owner declined {', '.join(held_back)} and there's no clearly new evidence since "
                       "(`lae workflows candidates` lists a job again once there is). Start it only if they ask for it "
                       "again: add `--asked`.")
    same = None if asked else _declined_like(store, title, evidence)
    if same:
        wf, why = same
        raise LaeError(f"The owner declined “{wf.title}” (`{wf.id}`) on {_declined_on(wf)}, and {why}, so it isn't "
                       "started again under a new name. Start it only if they ask for it again: add `--asked`.")
    steps = ""
    if from_flow:
        flow_path = store.lae / "map" / "flows" / f"{from_flow}.md"
        if not flow_path.is_file():
            raise LaeError(f"No flow `{from_flow}` (`lae list flows`).")
        flow = load(flow_path)
        if flow.meta.get("type") != "procedure":
            raise LaeError(f"`{from_flow}` shows how the system works, not a job people do; only a procedure becomes a workflow.")
        steps = flow.section("Steps")
    meta = {"kind": "workflow", "id": name, "title": title, "when": when, "skill": name,
            "run": "on-request" if on_request else "auto", "learned_from": "", "evidence": evidence}
    if jobs:
        meta["jobs"] = jobs
        from .candidates import correction_aliases
        aliases = correction_aliases(store, jobs)
        if aliases:
            meta["aliases"] = aliases
    if from_flow:
        meta["from_flow"] = from_flow
    started = "asked" if asked else "history" if jobs else "procedure" if from_flow else "offered"
    meta.update({"status": "draft", "installed": None, "started": started, "created": ids.now_iso()})
    doc = new_doc(folder / "workflow.md", meta, WORKFLOW_SECTIONS)
    if steps:
        doc.set_section("Steps", steps)
    doc.save()
    extra = "disable-model-invocation: true\n" if on_request else ""
    (folder / "SKILL.md").write_bytes(SKILL_TEMPLATE.format(skill=name, id=name, title=title, extra=extra).encode("utf-8"))
    return Workflow(folder, load(folder / "workflow.md"))


def waiting(store: Store) -> list[Workflow]:
    return [wf for wf in all_workflows(store.lae) if wf.meta.get("proposed")]


def next_version(wf: Workflow) -> int:
    return (wf.versions()[-1] + 1) if wf.versions() else 1


def _declined_jobs(store: Store) -> set[str]:
    return {key for wf in all_workflows(store.lae) for entry in wf.meta.get("declined") or []
            for key in entry.get("jobs") or {}}


# Words that don't change which job a title names: "Put the new version live again" is "Put a new version live".
TITLE_FILLER = {"a", "an", "the", "again", "please"}


def _title_words(title: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", title.lower()) if w not in TITLE_FILLER]


def _declined_like(store: Store, title: str, evidence: list[str]) -> tuple[Workflow, str] | None:
    """A workflow the owner declined that names the same job as a new one: it was learned from one of the same runs,
    or its title is nearly the same."""
    words = _title_words(title)
    for wf in all_workflows(store.lae):
        if wf.status != "declined":
            continue
        if set(evidence) & set(listed(wf.meta.get("evidence"))):
            return wf, "this one is learned from the same runs"
        if difflib.SequenceMatcher(None, words, _title_words(wf.title)).ratio() >= 0.85:
            return wf, "this one's title names the same job"
    return None


def _declined_on(wf: Workflow) -> str:
    return str(((wf.meta.get("declined") or [{}])[-1]).get("at") or "")[:10]


def _declined_without_new_evidence(store: Store, jobs: list[str]) -> list[str]:
    """Of these job keys, the ones the owner declined that the history report doesn't list again: it lists a declined
    job only once there is clearly new evidence."""
    held = [key for key in jobs if key in _declined_jobs(store)]
    if not held:
        return []
    from .candidates import saved_report
    again = {c["key"] for c in (saved_report(store) or {}).get("candidates", []) if c.get("new_evidence")}
    return [key for key in held if key not in again]


def propose(store: Store, ref: str, asked: bool = False) -> dict:
    """Check it and put it in front of the owner: at most three wait at a time. A workflow the owner declined comes
    back only when they ask for it (`asked`), or when the history report shows clearly new evidence for its jobs."""
    wf = find(store, ref)
    if wf.status == "declined" and not asked:
        last = (wf.meta.get("declined") or [{}])[-1]
        jobs = list(last.get("jobs") or {})
        if not jobs or _declined_without_new_evidence(store, jobs):
            raise LaeError(f"The owner declined this workflow on {str(last.get('at') or '')[:10]}, so it isn't put in "
                           "front of them again unless they ask for it (then add `--asked`) or `lae workflows "
                           "candidates` shows clearly new evidence for its job.")
    if not (asked or wf.started == "asked" or proven(store, wf)):
        raise LaeError("There's no run that worked here behind this workflow, so it isn't put in front of the owner: a "
                       "workflow is learned from this project's own runs. List one under `evidence:` in workflow.md (a "
                       "finished log entry with a passing `lae verify` receipt, saved as a checkpoint that wasn't undone), "
                       "or, if the owner asked for this workflow, propose it with `--asked`.")
    errors, warnings = check(store, ref, for_install=False)
    if errors:
        raise LaeError("Fix these first (`lae workflows check " + wf.id + "`):\n" + "\n".join(f"- {e}" for e in errors))
    others = [w for w in waiting(store) if w.id != wf.id]
    if len(others) >= MAX_WAITING:
        raise LaeError(f"{len(others)} workflows are already waiting for the owner ({', '.join(w.title for w in others)}); "
                       "propose this one after they've decided.")
    fp = fingerprints(wf)
    n = latest_approved(wf)
    if n and fp["skill"] == fingerprint(wf.version_skill(n)) and \
            fp["workflow"] == content_fingerprint(load(wf.version_dir(n) / "workflow.md")):
        raise LaeError(f"This is already approved (version {n}); change it before proposing a new one.")
    wf.meta["proposed"] = {"version": next_version(wf), **fp, "at": ids.now_iso()}
    wf.meta.pop("aside", None)
    if asked:
        wf.meta["started"] = "asked"
    if wf.status != "in-use":
        wf.meta["status"] = "proposed"
    wf.doc.save()
    return {"version": wf.meta["proposed"]["version"], "warnings": warnings, "changes": changes(store, wf)}


def not_now(store: Store, ref: str, said: Said | None = None) -> Workflow:
    """The owner sets a proposal aside: it stops waiting, and the agent can propose it again later. Without `said`,
    the agent takes back its own proposal."""
    if said:
        said.check(store)
        said.may_decide(store, "workflows", "sets a workflow aside")
    wf = find(store, ref)
    if not wf.meta.get("proposed"):
        raise LaeError("This workflow isn't waiting for the owner.")
    wf.meta.pop("proposed")
    wf.meta["aside"] = ids.now_iso()
    if wf.status == "proposed":
        wf.meta["status"] = "draft"
    wf.doc.save()
    return wf


def decline(store: Store, ref: str, said: Said, seen: Seen | None = None) -> Workflow:
    """The owner says no. A new workflow is closed; a waiting change goes back to the version in use, unless the draft
    was changed after it was proposed: then only the proposal closes and the later edits stay. With `seen` (what the
    owner's page showed), LAE refuses if the workflow changed since. The jobs it came
    from are remembered with the evidence for each as it stands now: the `job-…` keys it was started from, and, as an
    offer has no key, the job it is about among those seen in the sessions of the runs it cites (the request its title
    names, or the job whose steps it runs), never the other jobs in those sessions. Neither the agent
    nor `lae workflows candidates` suggests them again until there is clearly more (twice the runs, or a new
    correction). Declining a change to a workflow in use declines that change, not the job."""
    said.check(store)
    said.may_decide(store, "workflows", "declines a workflow")
    wf = find(store, ref)
    if not wf.meta.get("proposed") and wf.status not in ("draft", "proposed"):
        raise LaeError("Only a workflow waiting for the owner (or still being written) can be declined.")
    fp = fingerprints(wf)
    if seen and (seen.workflow, seen.skill) != (fp["workflow"], fp["skill"]):
        raise LaeError("This workflow changed since you opened it, so nothing was declined. The page now shows the "
                       "latest version: look at it again, then decide.")
    proposed = wf.meta.get("proposed") or {}
    untouched = (proposed.get("workflow"), proposed.get("skill")) == (fp["workflow"], fp["skill"])
    inst = wf.installed()
    prior = int(inst["version"]) if inst else latest_approved(wf)
    jobs = {}
    if not prior:
        from .candidates import job_evidence
        jobs = job_evidence(store, wf)
    entry = {"at": ids.now_iso(), "by": said.by, "via": said.via, "jobs": jobs, "version": proposed.get("version")}
    wf.meta["declined"] = list(wf.meta.get("declined") or []) + [entry]
    wf.meta.pop("proposed", None)
    if prior and wf.status != "retired":
        if untouched:
            _restore_draft(wf, prior)
        wf.meta["status"] = "in-use" if inst else "draft"
    else:
        wf.meta["status"] = "retired" if wf.meta.get("retired") else "declined"
    wf.doc.save()
    register(store, said, "workflow-decline", wf.id, f"declined the workflow “{wf.title}”")
    return wf


def _restore_draft(wf: Workflow, n: int) -> None:
    """The draft files back to version n, keeping the fields LAE writes."""
    frozen = load(wf.version_dir(n) / "workflow.md")
    keep = {k: wf.meta[k] for k in MANAGED if k in wf.meta}
    wf.doc.meta = {**{k: v for k, v in frozen.meta.items() if k not in MANAGED}, **keep}
    wf.doc.lines = list(frozen.lines)
    wf.skill_file.write_bytes(wf.version_skill(n).encode("utf-8"))


# ----- installing: approve, retire, put back (workflows.md §4) -----

@dataclass(frozen=True)
class Seen:
    """What the owner's page showed when they pressed Approve: the checkout, its branch and commit, and the
    fingerprints of both files (`page()` gives them)."""
    root: str
    branch: str
    head: str
    workflow: str
    skill: str


class _Writes:
    """Every file one operation writes, as it was before, so a failure puts each one back."""

    def __init__(self, root: Path):
        self.root = root
        self.before: dict[str, bytes | None] = {}
        self.made: list[Path] = []

    def keep(self, rel: str) -> None:
        path = self.root / rel
        self.before.setdefault(rel, path.read_bytes() if path.is_file() else None)

    def write(self, rel: str, text: str) -> None:
        self.keep(rel)
        path = self.root / rel
        # Noted before they're made, so a folder made just before a failure is removed too.
        self.made += reversed([p for p in [path.parent, *path.parent.parents] if not p.exists()])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def remove(self, rel: str) -> None:
        """Remove an installed file, and the skill's folder once it's empty (never the skills folder itself)."""
        self.keep(rel)
        path = self.root / rel
        path.unlink(missing_ok=True)
        for parent in path.parents:
            if parent == self.root or parent.relative_to(self.root).as_posix() in INSTALL_DIRS or any(parent.iterdir()):
                break
            parent.rmdir()

    def undo(self) -> list[str]:
        """Put every file back and remove the folders this made. It never stops at a file it can't put back (one
        whose folder turned out to be a file, say): it carries on, and returns those paths."""
        failed = []
        for rel, data in self.before.items():
            path = self.root / rel
            try:
                if data is None:
                    if path.is_file() or path.is_symlink():
                        path.unlink()
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(data)
            except OSError:
                failed.append(rel)
        for folder in reversed(self.made):
            try:
                if folder.is_dir() and not any(folder.iterdir()):
                    folder.rmdir()
            except OSError:
                failed.append(folder.relative_to(self.root).as_posix() + "/")
        return failed


def _rolled_back(writes: _Writes, error: BaseException) -> LaeError | None:
    """After a failed operation: put back what it wrote, and the plain error to show instead of `error` (None to show
    `error` itself). A file LAE couldn't write is a plain message, not a traceback; so is anything left over."""
    left = writes.undo()
    if not isinstance(error, (LaeError, OSError)) or (isinstance(error, LaeError) and not left):
        return None  # an interruption stays one; LAE's own message is already plain
    what = str(error)
    if isinstance(error, OSError):
        name = Path(str(error.filename or "a file"))
        shown = name.relative_to(writes.root).as_posix() if name.is_relative_to(writes.root) else str(name)
        what = f"LAE couldn't write {shown} ({error.strerror or error})."
    if left:
        return LaeError(f"{what}\nLAE couldn't put back {', '.join(left)} as they were; `git status` shows them.")
    return LaeError(f"{what} Nothing was changed.")


def _guard_folder(store: Store, wf: Workflow, skill: str, allowed: set[str]) -> None:
    """Refuse a skill folder LAE mustn't write into: a linked one (a write would land elsewhere), one git ignores
    (the copy would never reach anyone), or one holding files LAE didn't write (someone's own skill, or an edit
    made outside LAE)."""
    root = store.p.root
    for base in INSTALL_DIRS:
        rel_dir = f"{base}/{skill}"
        for part in (base.split("/")[0], base, rel_dir, f"{rel_dir}/agents"):
            if _linked(root / part):
                raise LaeError(f"`{part}` is a link to another folder; LAE writes workflows only into real folders.")
            if (root / part).exists() and not (root / part).is_dir():
                raise LaeError(f"`{part}` is a file where the workflow's folder belongs. Move or rename that file, then "
                               "try again.")
        if _ignored(root, f"{rel_dir}/SKILL.md"):
            raise LaeError(f"Git ignores `{rel_dir}`, so the workflow would never be saved there. Remove that rule "
                           "from .gitignore, or choose another name.")
        folder = root / rel_dir
        if not folder.is_dir():
            continue
        for path in sorted(folder.rglob("*")):
            if _linked(path):
                raise LaeError(f"`{path.relative_to(root)}` is a link; LAE never writes through it.")
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            text = read_text(path) if path.suffix in (".md", ".yaml") else None
            if rel.endswith("/agents/openai.yaml") and text == POLICY:
                continue
            if rel.endswith("/SKILL.md") and text is not None and fingerprint(text) in allowed:
                continue
            raise LaeError(f"`{rel}` isn't a copy LAE installed (someone wrote or changed it). LAE never writes over "
                           f"it: `lae workflows take-edit {wf.id}` keeps an edit as a draft; another skill's folder "
                           "needs another name.")


def _commit(store: Store, writes: _Writes, index: list[str] | None, message: str, verify: list[str]) -> str:
    """Commit exactly what this operation wrote, plus the index lines (applied to the committed versions of
    AGENTS.md and CLAUDE.md, never to someone's unsaved edits there). The files on disk must agree with the
    commit, which is checked before HEAD moves. An instruction file that is a link (often CLAUDE.md, linking to
    AGENTS.md) is left alone: it shows the index of the file it links to, and writing through it or replacing it
    would break it."""
    root = store.p.root
    changes = {}
    for rel in writes.before:
        path = root / rel
        new = read_text(path) if path.is_file() else None
        changes[rel] = (lambda _old, new=new: new)
    for name in (("AGENTS.md", "CLAUDE.md") if index is not None else ()):
        path = root / name
        committed_as_link = git(root, "ls-tree", "HEAD", "--", name, check=False).startswith("120000")
        if not path.is_file() or _linked(path) or committed_as_link:
            continue
        text = path.read_bytes().decode("utf-8")
        updated = with_index(text, index)
        if updated != text:
            writes.keep(name)
            path.write_bytes(updated.encode("utf-8"))
        if BEGIN.search(text) or gitops.git(root, "ls-files", "--", name).strip():
            changes[name] = lambda old: None if old is None else with_index(old, index)

    def agrees(sha: str) -> None:
        if not _agrees(root, sha, verify):
            raise LaeError("The installed files changed while LAE was saving them, so nothing was installed. Try again.")
    return gitops.commit_files(root, changes, message, check=agrees)


def _agrees(root: Path, sha: str, paths: list[str]) -> bool:
    """The commit holds exactly what is on disk for each installed path (or neither has it)."""
    return gitops.blobs(root, paths, at=sha) == gitops.blobs(root, paths)


def _preflight(store: Store) -> None:
    """What would make the commit fail after files were written: a read-only git folder (a sandbox), no identity,
    no first commit, a merge or rebase in progress, or another git command holding the index. Refused before
    anything is written."""
    root = store.p.root
    if not store.p.git_writable:
        raise LaeError(READ_ONLY_GIT)
    if (root / git(root, "rev-parse", "--git-path", "index.lock").strip()).exists():
        raise LaeError("Another git command is working in this project (git's index is locked). Try again in a moment; "
                       "if it still says this, a git command may have stopped halfway: delete .git/index.lock.")
    problem = gitops.identity_problem(root)
    if problem:
        raise LaeError(problem)
    if not gitops.has_head(root):
        raise LaeError("This repository has no commits yet. Save a first commit, then try again.")
    busy = gitops.in_progress_operation(root)
    if busy:
        raise LaeError(f"Git is in the middle of a {busy}. Finish it first, then try again.")


def _install(store: Store, writes: _Writes, wf: Workflow, skill_text: str, skill: str, on_request: bool,
             previous: dict | None) -> list[str]:
    """Write the copies for one version, removing the previous version's copies that it no longer has."""
    new = install_paths(skill, on_request)
    old = install_paths(str(previous["name"]), bool(previous.get("on_request"))) if previous else {}
    for rel in set(old.values()) - set(new.values()):
        writes.remove(rel)
    for key, rel in new.items():
        writes.write(rel, POLICY if key == "policy" else skill_text)
    return sorted(set(new.values()) | set(old.values()))


def _previous_install(wf: Workflow) -> dict | None:
    inst = wf.installed()
    if not inst:
        return None
    n = int(inst["version"])
    meta = wf.version_meta(n)
    return {"version": n, "name": meta.get("skill") or wf.skill, "on_request": meta.get("run") == "on-request"}


def _install_history(wf: Workflow, inst: dict) -> list[int]:
    if "history" in inst:
        return list(inst["history"])
    # Old versions installed immediately when approved. New approval-only records never enter here.
    return [int(a["version"]) for a in wf.approvals()
            if not a.get("separate_install") and int(a["version"]) < int(inst["version"])]


def _allowed_copies(wf: Workflow) -> set[str]:
    """SKILL.md texts LAE may replace in this workflow's folders: its approved versions, the skill it adopted, and a
    hand edit already taken into the draft (`take-edit` saved it there, so replacing the copy loses nothing)."""
    allowed = {fingerprint(wf.version_skill(n)) for n in wf.versions()}
    for kept in (wf.meta.get("adopted_from") or {}, wf.meta.get("edit_taken") or {}):
        if kept.get("sha256"):
            allowed.add(kept["sha256"])
    return allowed


def approve(store: Store, ref: str, said: Said, seen: Seen | None = None) -> dict:
    """Record the owner's approval of the exact proposal, freezing its two records without installing it."""
    said.check(store)
    # A collaborator's or client's word isn't the owner's decision: what's installed steers every agent in the project.
    said.may_decide(store, "workflows", "approves a workflow")
    wf = find(store, ref)
    proposed = wf.meta.get("proposed")
    if not proposed:
        raise LaeError("This workflow isn't waiting for the owner's yes: propose it first (`lae workflows propose "
                       f"{wf.id}`), so they see what they approve.")
    fp = fingerprints(wf)
    root = store.p.root
    if seen:
        if Path(seen.root).resolve() != root.resolve():
            raise LaeError(f"This page belongs to another copy of the project ({seen.root}). Open LAE from that folder to approve it there.")
        branch = git(root, "branch", "--show-current", check=False).strip()
        if seen.branch != branch or seen.head != git(root, "rev-parse", "HEAD").strip() or \
                (seen.workflow, seen.skill) != (fp["workflow"], fp["skill"]):
            raise LaeError("This workflow changed since you opened it. Look at it again, then approve.")
    if (proposed.get("workflow"), proposed.get("skill")) != (fp["workflow"], fp["skill"]):
        raise LaeError("This workflow changed since it was proposed. Propose it again (`lae workflows propose "
                       f"{wf.id}`) so the owner sees what they approve.")
    errors, _warnings = check(store, ref, for_install=False)
    if errors:
        raise LaeError("It can't be approved yet:\n" + "\n".join(f"- {e}" for e in errors))
    _preflight(store)
    n = next_version(wf)
    folder = wf.version_dir(n)
    if proposed.get("version") != n or _linked(folder) or (folder.exists() and (not folder.is_dir() or any(folder.iterdir()))):
        raise LaeError("The version number changed. Propose the workflow again.")
    skill_text = wf.skill_text()
    workflow_text = read_text(wf.folder / "workflow.md")
    rel_folder = store.p.rel(wf.folder)
    branch = git(root, "branch", "--show-current", check=False).strip()
    writes = _Writes(root)
    try:
        writes.write(f"{rel_folder}/versions/v{n}/workflow.md", workflow_text)
        writes.write(f"{rel_folder}/versions/v{n}/SKILL.md", skill_text)
        entry = {"version": n, "by": said.by, "via": said.via, "at": ids.now_iso(), "branch": branch,
                 "head": git(root, "rev-parse", "HEAD").strip(), "workflow": fp["workflow"], "skill": fp["skill"],
                 "name": wf.skill, "on_request": wf.on_request, "separate_install": True}
        if said.via != "app":
            entry.update({"session": said.session, "quote": said.quote})
        writes.keep(f"{rel_folder}/workflow.md")
        writes.keep(f"{rel_folder}/SKILL.md")
        wf.meta.pop("proposed", None)
        wf.meta.pop("aside", None)
        wf.meta.update({"status": "in-use" if wf.installed() else "draft",
                        "approvals": wf.approvals() + [entry]})
        wf.doc.save()
        writes.keep(f".lae/statements/{ids.now_iso()[:7]}.md")
        register(store, said, "workflow-approve", f"{wf.id}@v{n}", f"approved version {n} of the workflow “{wf.title}”")
        sha = _commit(store, writes, None, f"Approve workflow: {wf.title} (version {n})\n\nLAE-Workflow: {wf.id}@v{n}",
                      list(writes.before))
    except BaseException as e:
        plain = _rolled_back(writes, e)
        if plain:
            raise plain from e
        raise
    return {"version": n, "commit": sha}


def approved_content(wf: Workflow, n: int) -> tuple[Doc, str, dict]:
    """The immutable pair as approved, not the current draft or an installed copy."""
    approval = next((a for a in wf.approvals() if a.get("version") == n and not a.get("withdrawn")), None)
    if not approval or n not in wf.versions():
        raise LaeError(f"Version {n} has no standing approval and complete frozen files.")
    doc, text = load(wf.version_dir(n) / "workflow.md"), wf.version_skill(n)
    if content_fingerprint(doc) != approval.get("workflow") or fingerprint(text) != approval.get("skill"):
        raise LaeError(f"Approved version {n} was edited. Restore the frozen files from git and try again.")
    return doc, text, approval


def binding(store: Store, fp: dict) -> dict:
    root = store.p.root
    return {"root": str(root), "branch": git(root, "branch", "--show-current", check=False).strip(),
            "head": git(root, "rev-parse", "--verify", "-q", "HEAD", check=False).strip(),
            "workflow": fp["workflow"], "skill": fp["skill"]}


def install(store: Store, ref: str, n: int, said: Said, seen: Seen | None = None) -> dict:
    """Explicitly publish the exact approved version, without running it or updating the draft."""
    said.check(store)
    said.may_decide(store, "workflows", "installs a workflow")
    wf = find(store, ref)
    if wf.status == "retired":
        raise LaeError("This workflow is retired. Propose a new version before installing it again.")
    doc, skill_text, approval = approved_content(wf, n)
    if seen and seen != Seen(**binding(store, approval)):
        raise LaeError("The project or approved version changed since you opened it. Review it again before installing.")
    source = Workflow(wf.folder, doc)
    collisions = name_collisions(store, source)
    if collisions:
        raise LaeError("This version couldn't be installed: " + " ".join(collisions))
    missing = missing_names(store.p.root, "\n".join(parse(wf.skill_file, skill_text).lines))
    if missing:
        raise LaeError("This version couldn't be installed: " + " ".join(missing))
    _preflight(store)
    previous = _previous_install(wf)
    allowed = _allowed_copies(wf)
    _guard_folder(store, wf, source.skill, allowed)
    if previous and previous["name"] != source.skill:
        _guard_folder(store, wf, previous["name"], allowed)
    if previous and previous["version"] == n and all(c["state"] == "same" for c in installed_state(store, wf)):
        return {"version": n, "commit": binding(store, approval)["head"],
                "installed": sorted(install_paths(source.skill, source.on_request).values())}
    root, rel = store.p.root, store.p.rel(wf.doc.path)
    writes = _Writes(root)
    try:
        copies = _install(store, writes, wf, skill_text, source.skill, source.on_request, previous)
        writes.keep(rel)
        old = wf.installed() or {}
        history = _install_history(wf, old) if old else []
        if old and int(old["version"]) != n:
            history.append(int(old["version"]))
        at = ids.now_iso()
        approval["installed_at"] = at  # receipt used to recognise copies actually written by LAE
        wf.meta.update({"status": "in-use", "installed": {"version": n, "history": history,
                        "sha256": approval["skill"], "at": at, "by": said.by, "via": said.via}})
        writes.keep(f".lae/statements/{at[:7]}.md")
        approval["install_statement"] = register(store, said, "workflow-install", f"{wf.id}@v{n}",
                                                  f"installed version {n} of the workflow “{wf.title}”")
        approval.pop("install_disputed", None)
        wf.doc.save()
        sha = _commit(store, writes, index_lines(store.lae),
                      f"Install workflow: {source.title} (version {n})\n\nLAE-Workflow: {wf.id}@v{n}", copies)
    except BaseException as e:
        plain = _rolled_back(writes, e)
        if plain:
            raise plain from e
        raise
    return {"version": n, "commit": sha, "installed": [p for p in copies if (root / p).is_file()]}


def retire(store: Store, ref: str, why: str, said: Said) -> dict:
    """Remove both copies, the policy file and the index line; keep the record, its versions and the reason."""
    said.check(store)
    said.may_decide(store, "workflows", "retires a workflow")
    if not why.strip():
        raise LaeError('Say why it is retired: --why "<reason>".')
    wf = find(store, ref)
    previous = _previous_install(wf)
    n = previous["version"] if previous else latest_approved(wf)
    if not n or wf.status == "retired":
        raise LaeError("Only an approved or installed workflow can be retired.")
    _preflight(store)
    if previous:
        allowed = _allowed_copies(wf) | {fingerprint(wf.skill_text())}
        _guard_folder(store, wf, previous["name"], allowed)
    root = store.p.root
    writes = _Writes(root)
    try:
        paths = sorted(install_paths(previous["name"], previous["on_request"]).values()) if previous else []
        for rel in paths:
            writes.remove(rel)
        writes.keep(store.p.rel(wf.folder / "workflow.md"))
        wf.meta.pop("proposed", None)
        wf.meta.update({"status": "retired", "installed": None,
                        "retired": {"at": ids.now_iso(), "by": said.by, "why": why, "version": n}})
        wf.doc.save()
        writes.keep(f".lae/statements/{ids.now_iso()[:7]}.md")
        register(store, said, "workflow-retire", f"{wf.id}@v{n}", f"retired the workflow “{wf.title}”: {why}")
        sha = _commit(store, writes, index_lines(store.lae) if previous else None,
                      f"Retire workflow: {wf.title}\n\n{why}\n\nLAE-Workflow: {wf.id}@v{n}", paths)
    except BaseException as e:
        plain = _rolled_back(writes, e)
        if plain:
            raise plain from e
        raise
    return {"commit": sha, "removed": paths}


def _safe_restore_target(root: Path, rel: str) -> bool:
    path = root / rel
    return all(not _linked(p) and (not p.exists() or p.is_dir()) for p in path.parents if p != root and root in p.parents) \
        and not _linked(path) and (not path.exists() or path.is_file())


def approval_disputed(store: Store, ref: str, install_receipt: str | None = None) -> str:
    """The owner says they didn't approve version n (workflows.md §4). That approval is withdrawn. If version n is
    what's installed, the version installed before it goes back, or with none the copies come out; a later approval
    stays as it is, and so does a copy someone edited by hand. Returns what the agent needs to know, including
    the recorded uses of version n in between."""
    wf_id, _, v = ref.partition("@v")
    n = int(v)

    def withdrawn() -> Workflow:
        wf = find(store, wf_id)
        for a in wf.approvals():
            if a.get("version") == n:
                if install_receipt is None:
                    a["withdrawn"] = ids.now_iso()
                elif a.get("install_statement") == install_receipt:
                    a["install_disputed"] = ids.now_iso()
        return wf

    if install_receipt:
        current = find(store, wf_id)
        if not any(a.get("version") == n and a.get("install_statement") == install_receipt for a in current.approvals()):
            return "A later installation decision stands. Nothing installed was changed."
    wf = withdrawn()
    used = [u["id"] for u in uses(store, wf.id) if u["version"] == n]
    note = f"Recorded uses of that version: {', '.join(used)}." if used else "No recorded uses of that version."
    inst = wf.installed()
    if not inst or int(inst["version"]) != n:
        wf.doc.save()
        return f"No installed copy was changed. {note}"
    root = store.p.root
    meta = wf.version_meta(n)
    current = install_paths(str(meta.get("skill") or wf.skill), meta.get("run") == "on-request")
    current_sha = inst.get("sha256")  # what installation wrote, not the current contents of a frozen file
    edited = {rel for key, rel in current.items() if not _safe_restore_target(root, rel) or (
              (root / rel).is_file() and fingerprint(read_text(root / rel)) !=
              (fingerprint(POLICY) if key == "policy" else current_sha))}
    approved = {int(a["version"]) for a in wf.approvals() if not a.get("withdrawn") and not a.get("install_disputed")}
    history = _install_history(wf, inst)
    back_at = next((i for i in reversed(range(len(history))) if history[i] in approved and history[i] != n), None)
    back = history[back_at] if back_at is not None else None
    back_problem = ""
    back_paths: dict[str, str] = {}
    if back is not None:
        try:
            back_doc, back_text, approval = approved_content(wf, back)
            back_meta = back_doc.meta
            back_paths = install_paths(str(back_meta.get("skill") or wf.skill), back_meta.get("run") == "on-request")
            for rel in set(back_paths.values()) - set(current.values()):
                if not _safe_restore_target(root, rel) or (root / rel).exists():
                    raise LaeError(f"`{rel}` is no longer an empty installation path.")
        except (LaeError, OSError) as exc:
            # The disputed version can still be removed without restoring over an unrelated or invalid copy.
            back_problem = f" Version {back} was not restored: {exc}"
            back = None
            back_paths = {}
    writes = _Writes(root)
    try:
        _preflight(store)
        writes.keep(store.p.rel(wf.folder / "workflow.md"))
        if back is not None:
            for key, rel in back_paths.items():
                if rel not in edited:
                    writes.write(rel, POLICY if key == "policy" else back_text)
            prior = history[:back_at]
            wf.meta["installed"] = {"version": back, "history": prior, "sha256": approval["skill"], "at": ids.now_iso()}
            done = f"Version {back} is installed again."
        else:
            wf.meta.update({"installed": None, "status": "draft"})
            done = "Its installed copies were removed."
        for rel in set(current.values()) - set(back_paths.values()) - set(edited):
            writes.remove(rel)
        wf.doc.save()
        paths = sorted((set(current.values()) | set(back_paths.values())) - set(edited))
        _commit(store, writes, index_lines(store.lae),
                f"Workflow: {wf.title} (approval of version {n} withdrawn)\n\nLAE-Workflow: {wf.id}@v{n}", paths)
    except (LaeError, OSError) as e:
        problem = _rolled_back(writes, e) or e
        withdrawn().doc.save()
        return f"LAE couldn't put the earlier version back ({problem}); put it right. {note}"
    kept = f" Kept {', '.join(sorted(edited))}, which someone edited by hand." if edited else ""
    return f"{done}{kept}{back_problem} {note}"


# ----- hand edits and other skills -----

def take_edit(store: Store, ref: str) -> Workflow:
    """An installed copy someone edited becomes the draft of the next version, for the owner to approve."""
    wf = find(store, ref)
    previous = _previous_install(wf)
    if not previous:
        raise LaeError("This workflow isn't installed, so there's no edit to take in.")
    approved = fingerprint(wf.version_skill(previous["version"]))
    edits = {}
    for key, rel in install_paths(previous["name"], False).items():
        path = store.p.root / rel
        if path.is_file() and fingerprint(read_text(path)) != approved:
            edits[rel] = read_text(path)
    if not edits:
        raise LaeError("Neither installed copy differs from the approved version; there's no edit to take in.")
    if len(set(edits.values())) > 1:
        raise LaeError(f"Both copies were edited, differently ({', '.join(edits)}). Make them the same, then run this again.")
    rel, text = next(iter(edits.items()))
    if fingerprint(wf.skill_text()) not in (approved, fingerprint(text)):
        frozen = store.p.rel(wf.version_dir(previous["version"]) / "SKILL.md")
        raise LaeError(f"The draft ({store.p.rel(wf.skill_file)}) has changes of its own that aren't installed, and "
                       f"taking the edit in would replace them. Keep a copy of those changes, put the draft back to the "
                       f"installed version ({frozen}), run this again, then make your changes again on top of the edit.")
    wf.skill_file.write_bytes(text.encode("utf-8"))
    wf.meta["edit_taken"] = {"from": rel, "sha256": fingerprint(text), "at": ids.now_iso()}
    wf.meta.pop("proposed", None)
    wf.doc.save()
    return wf


def adopt(store: Store, folder: str) -> Workflow:
    """One of the project's other skills, written by hand or by a coding app, becomes a workflow draft with its
    existing text. A package-managed skill is never edited: adapting it is a separately named workflow."""
    rel = Path(folder).as_posix().rstrip("/")
    row = next((r for r in inventory(store) if r["scope"] == "project" and r["path"] == rel), None)
    if not row:
        found = ", ".join(r["path"] for r in other_skills(store) if r["scope"] == "project") or "none"
        raise LaeError(f"`{rel}` isn't one of the project's other skills ({found}).")
    if row["origin"] == "package-managed":
        raise LaeError("A package manager installed this skill, so LAE never edits it. To adapt it, check its licence, "
                       "then start a separately named workflow (`lae workflows new \"<the job>\" --when \"<…>\" --skill "
                       "<another-name>`) written from this project's own runs.")
    if row["origin"] in ("lae", "lae-workflow"):
        raise LaeError("That folder is LAE's own.")
    path = store.p.root / rel
    others = [p.relative_to(path).as_posix() for p in path.rglob("*") if p.is_file() and p.name != "SKILL.md"]
    if others:
        raise LaeError(f"It has other files ({', '.join(others[:4])}); a workflow is one SKILL.md of instructions. "
                       "Move what matters into SKILL.md first.")
    text = read_text(path / "SKILL.md")
    meta, _problem = skill_frontmatter(text)
    name = row["name"]
    wf = create(store, name.replace("-", " ").capitalize(),
                str((meta or {}).get("description") or "").split(". ")[0] or "(write when it applies)", skill=name)
    wf.skill_file.write_bytes(text.encode("utf-8"))
    wf.meta["adopted_from"] = {"path": rel, "origin": row["origin"], "sha256": fingerprint(text), "at": ids.now_iso()}
    wf.meta["started"] = "adopted"
    wf.doc.save()
    return wf


# ----- use, status and what the owner sees -----

def cite(store: Store, ref: str) -> str:
    """`<id>@v<n>` for a log entry: a workflow and one of its approved versions."""
    m = re.fullmatch(r"([a-z0-9-]+)@v(\d+)", ref.strip())
    if not m:
        raise LaeError("Cite a workflow as `<id>@v<n>`, like `release-the-site@v1`.")
    wf = find(store, m.group(1))
    approved = [n for n in wf.approved_versions() if n in wf.versions()]
    if int(m.group(2)) not in approved:
        raise LaeError(f"`{wf.id}` has no approved version {m.group(2)} (versions: {', '.join(map(str, approved)) or 'none yet'}).")
    return f"{wf.id}@v{m.group(2)}"


def uses(store: Store, wf_id: str) -> list[dict]:
    """The recorded uses: log entries citing `workflow: <id>@v<n>`, newest first."""
    from .status import effective_reverts
    reverted = effective_reverts(gitops.history(store.p.root))
    out = []
    for d in store.log:
        m = re.fullmatch(rf"{re.escape(wf_id)}@v(\d+)", str(d.meta.get("workflow") or ""))
        if m:
            out.append({"id": d.meta["id"], "title": d.meta.get("title"), "version": int(m.group(1)),
                        "started": str(d.meta.get("started") or ""), "outcome": d.meta.get("outcome"),
                        "undone": d.meta["id"] in reverted, "corrected": d.meta.get("outcome") in ("partial", "abandoned")})
    return out


def verified_run(store: Store, doc: Doc, reverted: set[str]) -> bool:
    """A run that worked (workflows.md §2): finished, a passing test receipt, and its saved point not undone and
    still on this branch."""
    if doc.meta.get("outcome") != "done" or doc.meta["id"] in reverted:
        return False
    passing = [store.receipt(e) for e in listed(doc.meta.get("evidence"))]
    if not any(r and r.get("exit") == 0 and r.get("runner") and r.get("tests") for r in passing):
        return False
    return gitops.checkpoint_of(store.p.root, doc.meta["id"], store.p.rel(doc.path)) is not None


def tried(store: Store, wf: Workflow) -> bool:
    from .status import effective_reverts
    reverted = effective_reverts(gitops.history(store.p.root))
    runs = listed(wf.meta.get("evidence")) + [u["id"] for u in uses(store, wf.id)]
    for log_id in runs:
        try:
            if verified_run(store, store.find_doc(log_id), reverted):
                return True
        except LaeError:
            continue
    return False


def proven(store: Store, wf: Workflow) -> bool:
    """A run of its job verifiably worked here (workflows.md §2): a run it cites, or a recorded use, passes the
    verified-run check, or the history report it was started from saw one of the job's runs checked."""
    if tried(store, wf):
        return True
    jobs = set(listed(wf.meta.get("jobs")))
    if not jobs:
        return False
    from .candidates import saved_report
    return any(c["key"] in jobs and c.get("runs_verified") for c in (saved_report(store) or {}).get("candidates", []))


def requested_not_tried(store: Store, wf: Workflow) -> bool:
    """*Requested by you · not tried here yet*: the owner asked for it, and no run of it has verifiably worked here.
    A workflow the agent offered, adopted or took from the history report never says the owner requested it."""
    return wf.started == "asked" and not tried(store, wf)


def latest_approved(wf: Workflow) -> int:
    return max((int(a["version"]) for a in wf.approvals()
                if not a.get("withdrawn") and a.get("version") in wf.versions()), default=0)


def status_words(wf: Workflow) -> str:
    inst = wf.installed()
    if not inst and not wf.meta.get("proposed") and wf.status not in ("retired", "declined") and latest_approved(wf):
        return f"Approved · version {latest_approved(wf)} · not installed"
    if not inst and not wf.meta.get("proposed") and wf.status not in ("retired", "declined") \
            and any(a.get("withdrawn") for a in wf.approvals()):
        return "Approval taken back"  # until the agent proposes a new version, as the page says
    if wf.status == "in-use" and inst:
        waiting_v = (wf.meta.get("proposed") or {}).get("version")
        return f"In use · version {inst['version']}" + (f" · version {waiting_v} waiting for you" if waiting_v else "")
    return {"proposed": "Waiting for you", "retired": "Retired", "declined": "Declined"}.get(
        wf.status, "Set aside" if wf.meta.get("aside") else "Being written")


def uses_words(n: int) -> str:
    return f"{n} recorded use{'' if n == 1 else 's'}" if n else "No recorded uses yet"


def people_in(wf: Workflow) -> list[str]:
    steps, _ = workflow_steps(wf.doc.section("Steps"))
    who = [s["who"] for s in steps] + [b.get("who", "") for s in steps for b in s["branches"]]
    return [w for w in dict.fromkeys(who) if w]


def _row(store: Store, wf: Workflow) -> dict:
    inst = wf.installed()
    n_uses = len(uses(store, wf.id))
    return {"id": wf.id, "title": wf.title, "when": wf.meta.get("when") or "", "skill": wf.skill, "status": wf.status,
            "status_words": status_words(wf), "people": people_in(wf), "uses": n_uses, "uses_words": uses_words(n_uses),
            "only_when_asked": wf.on_request, "installed_version": int(inst["version"]) if inst else None,
            "waiting_version": (wf.meta.get("proposed") or {}).get("version"), "aside": bool(wf.meta.get("aside")),
            "started": wf.started, "not_tried": requested_not_tried(store, wf), "untried": not proven(store, wf)}


def overview(store: Store) -> dict:
    """The Workflows list (workflows.md §8): waiting, in use, being written, documented procedures, retired and
    declined, and the project's other skills. A history report past its 90 days is deleted on the way."""
    from .candidates import expire
    expire(store)
    rows = [_row(store, wf) for wf in all_workflows(store.lae)]
    procedures = [{"id": f.meta.get("id"), "title": f.meta.get("title"), "path": store.p.rel(f.path)}
                  for f in store.flows if f.meta.get("type") == "procedure"]
    return {"waiting": [r for r in rows if r["waiting_version"] and r["status"] != "in-use"],
            "in_use": [r for r in rows if r["status"] == "in-use"],
            "drafts": [r for r in rows if r["status"] in ("draft", "proposed") and not r["waiting_version"]],
            "procedures": procedures,
            "retired": [r for r in rows if r["status"] == "retired"],
            "declined": [r for r in rows if r["status"] == "declined"],
            "other_skills": other_skills(store)}


def step_changes(old: Doc, new: Doc, old_skill: str, new_skill: str) -> list[dict]:
    """What changed from one version to another, consequential steps first. Each change is {kind, step, field, was,
    now}: kind `consequential` (a step's `does:` or `stop:`), `step` (who does it, what, its branches), `run` (auto
    or only when asked) or `instructions` (SKILL.md)."""
    before, _ = workflow_steps(old.section("Steps"))
    after, _ = workflow_steps(new.section("Steps"))

    def shown(s):
        return " ".join([f"[{s['who']}] {s['text']}"] + [f"(if {b['if']} → " + (f"back to {b['back_to']})" if "back_to" in b
                                                         else f"[{b.get('who', '')}] {b.get('text', '')})") for b in s["branches"]])
    out = []
    for i in range(max(len(before), len(after))):
        a, b = (before[i] if i < len(before) else None), (after[i] if i < len(after) else None)
        for field in ("does", "stop"):
            if (a or {}).get(field, "") != (b or {}).get(field, ""):
                out.append({"kind": "consequential", "step": i + 1, "field": field, "was": (a or {}).get(field, ""),
                            "now": (b or {}).get(field, "")})
        if (shown(a) if a else "") != (shown(b) if b else ""):
            out.append({"kind": "step", "step": i + 1, "field": "text", "was": shown(a) if a else "", "now": shown(b) if b else ""})
    if old.meta.get("run") != new.meta.get("run"):
        out.append({"kind": "run", "step": None, "field": "run", "was": old.meta.get("run"), "now": new.meta.get("run")})
    if fingerprint(old_skill) != fingerprint(new_skill):
        out.append({"kind": "instructions", "step": None, "field": "SKILL.md", "was": "", "now": "changed"})
    return sorted(out, key=lambda c: c["kind"] != "consequential")


def changes(store: Store, wf: Workflow) -> list[dict]:
    """What the draft changes against the version in use (nothing for a workflow that was never installed)."""
    inst = wf.installed()
    n = int(inst["version"]) if inst else latest_approved(wf)
    if not n:
        return []
    return step_changes(load(wf.version_dir(n) / "workflow.md"), wf.doc, wf.version_skill(n), wf.skill_text())


def _antigravity_here(store: Store) -> bool:
    from .paths import read_jsonl
    from .setup import receipts_dir
    seen = any(e.get("host") == "antigravity" for e in read_jsonl(store.p.local / "sessions.jsonl"))
    return seen or (receipts_dir() / "receipts" / "antigravity.json").is_file()


def page(store: Store, ref: str) -> dict:
    """Everything a workflow's page shows (workflows.md §8), including what Approve must send back (`binding`)."""
    wf = find(store, ref)
    root = store.p.root
    steps, _ = workflow_steps(wf.doc.section("Steps"))
    inst = wf.installed()
    notes = wf.doc.section("Notes")
    checked = next((line.strip("- ").strip() for line in notes.splitlines() if line.strip("- ").lower().startswith("checked against")), "")
    approvals = {a["version"]: a for a in wf.approvals()}
    versions = []
    previous = None
    for n in wf.versions():
        a = approvals.get(n, {})
        frozen = load(wf.version_dir(n) / "workflow.md")
        versions.append({"version": n, "approved_at": a.get("at"), "by": a.get("by"), "via": a.get("via"),
                         "withdrawn": a.get("withdrawn"), "title": frozen.meta.get("title"),
                         "changes": step_changes(previous[0], frozen, previous[1], wf.version_skill(n)) if previous else []})
        previous = (frozen, wf.version_skill(n))
    copies = installed_state(store, wf)
    latest = latest_approved(wf)
    sentence = ("Your agent uses this only when you ask for it by name." if wf.on_request
                else f"Your agent uses this when: {wf.meta.get('when') or ''}")
    in_use = workflow_steps(load(wf.version_dir(int(inst["version"])) / "workflow.md").section("Steps"))[0] if inst else []
    return {"id": wf.id, "title": wf.title, "when": wf.meta.get("when") or "", "skill": wf.skill, "sentence": sentence,
            "run": wf.meta.get("run"), "status": wf.status, "status_words": status_words(wf),
            "started": wf.started, "not_tried": requested_not_tried(store, wf), "untried": not proven(store, wf),
            "learned_from": wf.meta.get("learned_from") or "", "checked": checked,
            "installed": ({**inst, "approved_at": approvals.get(int(inst["version"]), {}).get("at"),
                           "approved_by": approvals.get(int(inst["version"]), {}).get("by")} if inst else None),
            "waiting": wf.meta.get("proposed"), "aside": wf.meta.get("aside"), "latest_approved": latest,
            "leaves_computer": [{"step": s["n"], "does": s["does"], "stop": s["stop"]} for s in steps if s["does"]],
            "steps": steps, "installed_steps": in_use, "people": people_in(wf), "changes": changes(store, wf),
            "versions": versions, "notes": notes, "retired": wf.meta.get("retired"),
            "activity": uses(store, wf.id), "skill_text": wf.version_skill(int(inst["version"])) if inst else wf.skill_text(),
            "copies": copies, "changed_outside": any(c["state"] == "changed" for c in copies),
            "antigravity_note": wf.on_request and _antigravity_here(store),
            "binding": binding(store, fingerprints(wf))}


def installed_state(store: Store, wf: Workflow) -> list[dict]:
    """Each installed file against the approved version: same, changed (someone edited it), missing, or unexpected
    (a policy file an auto workflow shouldn't have)."""
    previous = _previous_install(wf)
    if not previous:
        return []
    approved = fingerprint(wf.version_skill(previous["version"]))
    out = []
    for key, rel in install_paths(previous["name"], True).items():
        path = store.p.root / rel
        want = POLICY if key == "policy" else None
        if key == "policy" and not previous["on_request"]:
            if path.exists():
                out.append({"path": rel, "state": "unexpected"})
            continue
        if not path.is_file():
            state = "missing"
        elif want is not None:
            state = "same" if read_text(path) == want else "changed"
        else:
            state = "same" if fingerprint(read_text(path)) == approved else "changed"
        out.append({"path": rel, "state": state})
    folder_files = {p.relative_to(store.p.root).as_posix() for base in INSTALL_DIRS
                    for p in (store.p.root / base / previous["name"]).rglob("*") if p.is_file()}
    for rel in sorted(folder_files - {c["path"] for c in out}):
        out.append({"path": rel, "state": "unexpected"})
    return out


def changed_copies(store: Store, wf: Workflow) -> list[str]:
    """Installed copies someone edited, which differ from the version in use."""
    return [c["path"] for c in installed_state(store, wf) if c["state"] == "changed"]


def _depends_changed(store: Store, wf: Workflow, approval: dict) -> list[str]:
    """Files the installed version names that changed a lot since it was approved."""
    root = store.p.root
    head = str(approval.get("head") or "")
    if not head or not _git_ok(root, "merge-base", "--is-ancestor", head, "HEAD"):
        return []  # approved on a commit this branch doesn't have
    out = []
    body = "\n".join(parse(wf.skill_file, wf.version_skill(int(approval["version"]))).lines)
    for rel in paths_in(body):
        if not (root / rel).is_file():
            continue
        stat = git(root, "diff", "--numstat", head, "--", rel, check=False).split()
        before = git(root, "show", f"{head}:{rel}", check=False).count("\n")
        if len(stat) >= 2 and stat[0].isdigit() and int(stat[0]) + int(stat[1]) >= max(20, before // 2):
            out.append(rel)
    return out


def status_report(store: Store) -> dict:
    """`lae workflows status` (workflows.md §6): per workflow, what needs attention; then the project's index and the
    size and overlap of the descriptions every session pays for. A history report past its 90 days is deleted."""
    from .candidates import expire
    expire(store)
    root = store.p.root
    now = ids.parse_time(ids.now_iso())
    rows = []
    descriptions: dict[str, str] = {}
    for wf in all_workflows(store.lae):
        if wf.status != "in-use":
            continue
        inst = wf.installed()
        n = int(inst["version"]) if inst else 0
        notes = []
        copies = installed_state(store, wf)
        changed = [c["path"] for c in copies if c["state"] == "changed" and not c["path"].endswith("openai.yaml")]
        taken = (wf.meta.get("edit_taken") or {}).get("sha256")
        taken_in = [rel for rel in changed if taken and fingerprint(read_text(root / rel)) == taken]
        if set(changed) - set(taken_in):
            notes.append(f"Changed outside LAE: {', '.join(c for c in changed if c not in taken_in)} (never overwritten; "
                         f"`lae workflows take-edit {wf.id}` makes the edit a draft)")
        if taken_in:
            notes.append(f"Changed outside LAE: {', '.join(taken_in)}, taken in as the next version, which "
                         + ("is waiting for the owner" if wf.meta.get("proposed")
                            else f"`lae workflows propose {wf.id}` puts in front of the owner"))
        differ = [c for c in copies if c["state"] in ("missing", "unexpected") or
                  (c["state"] == "changed" and c["path"].endswith("openai.yaml"))]
        skill_copies = [read_text(root / c["path"]) for c in copies if c["path"].endswith("SKILL.md") and (root / c["path"]).is_file()]
        if differ or len(set(skill_copies)) > 1:
            notes.append("Copies differ from what was approved: " + ", ".join(
                f"{c['path']} {c['state']}" for c in differ or copies if c["state"] != "same"))
        approved_text = wf.version_skill(n)
        gone = missing_names(root, "\n".join(parse(wf.skill_file, approved_text).lines))
        approval = next((a for a in reversed(wf.approvals()) if a.get("version") == n), {})
        moved = _depends_changed(store, wf, approval) if approval else []
        if gone or moved:
            notes.append("May be out of date: " + "; ".join(gone + [f"`{p}` changed a lot since it was approved" for p in moved]))
        recorded = uses(store, wf.id)
        approved_at = ids.parse_time(str(approval.get("at"))) if approval.get("at") else now
        recent = [u for u in recorded if u["started"] and ids.parse_time(u["started"]) > now - timedelta(days=90)]
        if not recent and approved_at < now - timedelta(days=90):
            notes.append("No recorded use in the last 90 days (uses in other sessions or on other computers may not be "
                         "recorded, so this alone is no reason to retire it)")
        undone = [u["id"] for u in recorded if u["undone"]]
        corrected = [u["id"] for u in recorded if u["corrected"]]
        if undone or corrected:
            notes.append(f"Runs undone: {', '.join(undone) or 'none'}; corrected: {', '.join(corrected) or 'none'}"
                         + (" (propose a revision after the second)" if len(undone) + len(corrected) >= 2 else ""))
        meta, _p = skill_frontmatter(approved_text)
        descriptions[wf.skill] = str((meta or {}).get("description") or "")
        rows.append({"id": wf.id, "title": wf.title, "version": n, "uses": len(recorded), "notes": notes})
    expected = index_lines(store.lae)
    index_notes = []
    for name in ("AGENTS.md", "CLAUDE.md"):
        path = root / name
        if not path.is_file() or not BEGIN.search(read_text(path)):
            if name == "AGENTS.md" and expected:
                index_notes.append("AGENTS.md has no LAE block, so no agent sees the workflow index (`lae init` adds it).")
            continue
        actual = index_in(read_text(path))
        for line in expected:
            if line not in actual:
                index_notes.append(f"Index line missing in {name}: {line} (`lae init` rebuilds it)")
        for line in actual:
            if line not in expected:
                index_notes.append(f"{name} has an index line for a workflow that's gone: {line} (`lae init` rebuilds it)")
    workflow_names = set(descriptions)
    for row in other_skills(store):
        if row["scope"] == "project" and not row["ignored"]:
            descriptions.setdefault(row["name"], row["description"])
    size_notes = []
    for name, desc in descriptions.items():
        if len(desc) > 600:
            size_notes.append(f"`{name}`'s description is {len(desc)} characters (aim for 600).")
    total = sum(len(d) for d in descriptions.values())
    if total > DESCRIPTION_BUDGET:
        size_notes.append(f"The project's skill descriptions add up to {total:,} characters, which every session pays for; "
                          "merge or retire some.")
    names = sorted(descriptions)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if a not in workflow_names and b not in workflow_names:
                continue  # two skills LAE doesn't own are the owner's business
            wa, wb = _content_words(descriptions[a]), _content_words(descriptions[b])
            if wa and wb and len(wa & wb) / len(wa | wb) >= 0.5:
                size_notes.append(f"`{a}` and `{b}` describe nearly the same job; an agent may pick the wrong one.")
    return {"workflows": rows, "index": index_notes, "descriptions": size_notes}


STOP_WORDS = {"the", "and", "for", "use", "when", "this", "that", "with", "from", "dont", "don't", "owner", "asks",
              "project", "way", "does", "into", "your", "it", "not", "only", "what", "which", "will"}


def _content_words(text: str) -> set[str]:
    return {w for w in _words(text) if len(w) >= 4 and w not in STOP_WORDS}


def status_text(report: dict) -> str:
    lines = []
    for row in report["workflows"]:
        lines.append(f"{row['title']} ({row['id']}, version {row['version']}, {uses_words(row['uses']).lower()})"
                     + (":" if row["notes"] else ": nothing to fix"))
        lines += [f"  - {n}" for n in row["notes"]]
    lines += [f"- {n}" for n in report["index"] + report["descriptions"]]
    return "\n".join(lines) or "No workflows in use yet."


def overview_text(data: dict) -> str:
    out = []
    groups = (("Waiting for you", data["waiting"]), ("In use", data["in_use"]), ("Not in use yet", data["drafts"]))
    for heading, rows in groups:
        if rows:
            out.append(heading)
            for r in rows:
                bits = [r["status_words"], "When " + r["when"][0].lower() + r["when"][1:] if r["when"] else "",
                        " · ".join(r["people"]), r["uses_words"], "Only when you ask" if r["only_when_asked"] else "",
                        "Requested by you · not tried here yet" if r["not_tried"]
                        else "Not tried here yet" if r["untried"] else ""]
                out.append(f"  {r['id']:<24} {r['title']} · " + " · ".join(b for b in bits if b))
    if data["procedures"]:
        out.append("Documented procedures (steps only; `lae workflows new --from-flow <id>` makes one a workflow)")
        out += [f"  {p['id']:<24} {p['title']}" for p in data["procedures"]]
    for heading, rows in (("Retired", data["retired"]), ("Declined (not suggested again)", data["declined"])):
        if rows:
            out.append(f"{heading}: " + ", ".join(f"{r['title']} ({r['id']})" for r in rows))
    if data["other_skills"]:
        out.append("Your other skills (LAE never changes these)")
        out += [f"  {r['path']:<40} {r['scope']} · {r['origin']}" + (" · git ignores it" if r["ignored"] else "")
                for r in data["other_skills"]]
    return "\n".join(out) or "No workflows yet. Ask your agent to remember how a job was done here."


# Where each coding app reads a project's skills (workflows.md §12); Cursor reads either folder.
HOST_FOLDERS = {"claude-code": (".claude/skills",), "codex": (".agents/skills",),
                "cursor": (".agents/skills", ".claude/skills"), "antigravity": (".agents/skills",)}


def _in_use(store: Store) -> list[tuple[Workflow, dict]]:
    """Each installed workflow with its installed version's name and run mode."""
    return [(wf, prev) for wf in all_workflows(store.lae) if wf.status == "in-use" and (prev := _previous_install(wf))]


# The coding apps that read each of the person's own skill folders (harness.md).
PERSONAL_READERS = {".claude/skills": "Claude Code and Cursor read", ".agents/skills": "Codex and Cursor read",
                    ".codex/skills": "Cursor reads", ".cursor/skills": "Cursor reads",
                    ".gemini/config/skills": "Antigravity reads"}


def personal_collisions(store: Store) -> list[str]:
    """`lae doctor` on any computer: an installed workflow whose name one of the person's own skills also uses, with
    the coding apps that read that skill's folder. In Claude Code the personal one wins, so the workflow is never
    used there; another app may pick either."""
    names = {prev["name"] for _wf, prev in _in_use(store)}
    out = []
    for row in inventory(store):
        if row["scope"] != "personal" or row["name"] not in names:
            continue
        folder = row["path"].removeprefix("~/").rsplit("/", 1)[0]
        readers = PERSONAL_READERS[folder]
        effect = ("Claude Code uses yours instead, and Cursor may pick either" if folder == ".claude/skills"
                  else "they may use yours instead" if " and " in readers else "it may use yours instead")
        out.append(f"Your own skill {row['path']} has the same name as this project's workflow `{row['name']}`. "
                   f"{readers} that folder: {effect}. Rename one of them.")
    return out


def host_missing(store: Store, host: str) -> tuple[int, list[str]]:
    """`lae doctor --host`: how many workflows are in use, and the files this coding app reads for them that aren't
    there (for Codex, an on-request workflow's policy file too)."""
    root = store.p.root
    installed = _in_use(store)
    missing = []
    for _wf, prev in installed:
        copies = [f"{base}/{prev['name']}/SKILL.md" for base in HOST_FOLDERS[host]]
        if not any((root / rel).is_file() for rel in copies):
            missing.append(copies[0])
        policy = install_paths(prev["name"], True)["policy"]
        if host == "codex" and prev["on_request"] and not (root / policy).is_file():
            missing.append(policy)
    return len(installed), missing


def own_paths(store: Store) -> set[str]:
    """Every file path LAE ever installed for a workflow: the exact paths `lae coverage` and the map count as LAE's."""
    out = set()
    for wf in all_workflows(store.lae):
        for a in wf.approvals():
            out |= set(install_paths(str(a.get("name") or wf.skill), True).values())
    return out


def own_commit(store: Store, commit: gitops.Commit, paths: set[str] | None = None) -> bool:
    """A commit LAE made for a workflow: its `LAE-Workflow` trailer, and nothing but records, installed copies and the
    instruction files' index."""
    if not commit.trailers("LAE-Workflow"):
        return False
    paths = own_paths(store) if paths is None else paths
    return all(f.startswith(".lae/") or f in paths or f in ("AGENTS.md", "CLAUDE.md") for f in commit.files)


def frozen_problems(store: Store) -> list[str]:
    """Approved versions are never edited: each frozen pair must still match what was approved."""
    out = []
    for wf in all_workflows(store.lae):
        for a in wf.approvals():
            n = a.get("version")
            folder = wf.version_dir(int(n)) if n else None
            if not folder or not (folder / "workflow.md").is_file() or not (folder / "SKILL.md").is_file():
                out.append(f"{store.p.rel(wf.folder)}: approved version {n} is missing its frozen files.")
                continue
            if content_fingerprint(load(folder / "workflow.md")) != a.get("workflow") or \
                    fingerprint(read_text(folder / "SKILL.md")) != a.get("skill"):
                out.append(f"{store.p.rel(folder)}: an approved version was edited. Approved versions never change; "
                           "restore it from git and change the draft instead.")
    return out
