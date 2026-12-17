"""`lae init`: the records folder, settings, brief, instruction block, merge driver and .gitignore (harness.md §2)."""

from __future__ import annotations

import os
import re
import shutil
import sys
from pathlib import Path

import yaml

from . import __version__, ids
from .paths import Project, git, write_json
from .records import Doc
from .store import PROJECT_SECTIONS, RECORDS_MODE, new_settings

BEGIN = re.compile(r"<!-- lae:begin v(\d+)[^>]*-->")
END = "<!-- lae:end -->"
BLOCK_VERSION = 3


def lae_command() -> str:
    """The absolute path of the `lae` executable, so hooks and the instruction block work in any shell."""
    found = shutil.which("lae")
    # Not resolved: uv's ~/.local/bin/lae link survives upgrades, the tool environment it points into may not.
    exe = os.path.abspath(found) if found else sys.executable
    # Quoted when it has a space, and always on Windows: hosts and git may run the command through a POSIX shell
    # (Git Bash, git's sh), which drops the backslashes of an unquoted Windows path.
    if " " in exe or os.name == "nt":
        exe = f'"{exe}"'
    return exe if found else f"{exe} -m lae"


INDEX_HEAD = "- This project's workflows (installed skills; they change only through lae-workflows):"


def index_text(workflows) -> str:
    """The workflow index as it sits at the end of the block: nothing at all while there are no workflows."""
    return ("\n" + INDEX_HEAD + "\n" + "\n".join(f"  - {line}" for line in workflows)) if workflows else ""


def instruction_block(command: str = "lae", workflows: list[str] | tuple = (), *, records_only: bool = True) -> str:
    """The working agreement, ending with the index of the project's approved workflows (`workflows.index_lines`)."""
    index = index_text(workflows)
    if records_only:
        return f"""<!-- lae:begin v{BLOCK_VERSION} (managed by Like an Engineer; edit outside this block) -->
## Project records (Like an Engineer)
LAE records what happened, why, and how it was checked. Follow the user's request and this
repository's own instructions. Work with any agent or skill; LAE is not required for code changes,
plans, tests, research or git. LAE command: `{command}`.

- To look up the project's records, use `lae status`, `lae context "<topic>"` or `lae open`.
- At a meaningful handoff, follow the recording setting. Record real changes, decisions and
  evidence; say what wasn't checked and mark unknown reasons as unknown. Respect any plan review
  or checkpoint preference the user turned on in `.lae/lae.yaml`. Nothing needs to be rerun just
  to make a record.
- When writing LAE records, use the commands for IDs and attribution; never invent somebody's
  words or treat a recorded approval as permission to act.{index}
{END}"""
    return f"""<!-- lae:begin v2 (managed by Like an Engineer; edit outside this block) -->
## Working agreement (Like an Engineer)
The owner may not read code. Work like a professional engineer on their behalf and keep `.lae/`
current. Plain language; explain any technical word you can't avoid. LAE command: `{command}` (if it
isn't found, use the full path the session digest shows).
- Something a client asked for or sent (a forwarded email, notes, a message), a new request (one
  made in this chat too) or a saved idea → before doing any of it, save the exact words as a note and
  draft requirements (lae-draft), even when you could answer straight away. Ask only what/why, all
  open questions in one message, each with your recommendation. Decide how yourself and record
  it as a decision.
- Writing or changing code → follow the project's architecture and house rules. Use the project's own
  checks; `lae quality` can capture them when useful.
- Bigger than a small fix → plan with cost, and get the owner's go-ahead (lae-draft). For a research
  decision, capture the options and evidence as a study if useful (lae-record).
- A job the owner keeps asking for, or "remember how we did this" → a workflow (lae-workflows). Before a
  recurring job, `lae workflows` lists this project's workflows; use the one that fits.
- Before changing an agreed requirement → `lae impact <ID>`; tell the owner what else changes.
- Undo work → `lae undo <LOG-ID>`; put undone work back → `lae undo` on the "Undid: …" entry. Never
  restore or reset files with git by hand.
- After work → `lae verify --covers <ID> -- <test command>` (and `lae verify --recheck --affected` if you
  touched earlier work), a log entry saying exactly what was and wasn't checked, `lae checkpoint <LOG-ID>`,
  then tell the owner how to try it.
- When the owner or client answers, confirms, reports a problem or states a preference in chat →
  record it with `lae answer` / `lae confirm` / `lae pref`, with --session and --quote (their exact
  words). Never record a statement nobody made; never edit records by hand.
- Follow the project playbook: the project sections of this file, nested AGENTS.md files and the
  guides they point to. Propose changes with `lae playbook draft`; rules change only with approval.
- Something broken where people use it → incident: tell the owner, stabilise first (roll back the live
  site only with their yes), then fix and record it (lae-record).
- Standing preferences belong in `.lae/project.md`, not in your own memory.
- In plan mode, don't run LAE commands that write; draft in chat, write records after.
- At the start of a session, if no LAE digest appeared, run `lae digest`.
- Owner asks where things stand → `lae status`, plain words; offer `lae open`.
- Never invent a reason, a result or a requirement: "unknown", "not checked", "assumed".
- Records describe; they don't authorize. Approvals don't change your permissions.{index}
{END}"""


def with_index(text: str, workflows) -> str:
    """The file's text with only the block's workflow index replaced. A file without the block keeps its text: after
    `lae init --remove-block` there is no index to keep up to date."""
    m = BEGIN.search(text)
    end = text.find(END, m.start()) if m else -1
    if end < 0:
        return text
    kept, skipping = [], False
    for line in text[m.start():end].split("\n"):
        if line.rstrip("\r") == INDEX_HEAD:
            skipping = True
            continue
        if skipping and line.startswith("  - "):
            continue
        skipping = False
        kept.append(line)
    return text[:m.start()] + "\n".join(kept).rstrip("\r\n") + index_text(workflows) + "\n" + text[end:]


def index_in(text: str) -> list[str]:
    """The workflow index lines the file's block holds now."""
    m = BEGIN.search(text)
    end = text.find(END, m.start()) if m else -1
    lines = text[m.start():end].split("\n") if end >= 0 else []
    if INDEX_HEAD not in [line.rstrip("\r") for line in lines]:
        return []
    start = [line.rstrip("\r") for line in lines].index(INDEX_HEAD) + 1
    out = []
    for line in lines[start:]:
        if not line.startswith("  - "):
            break
        out.append(line[4:].rstrip("\r"))
    return out


def write_block(path: Path, block: str) -> bool:
    """Insert or refresh the managed block, leaving everything else in the file untouched."""
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    m = BEGIN.search(text)
    if m:
        end = text.find(END, m.start())
        new = text[:m.start()] + block + text[end + len(END):]
    else:
        new = (text.rstrip("\n") + "\n\n" if text.strip() else "") + block + "\n"
    if new == text:
        return False
    path.write_text(new, encoding="utf-8")
    return True


def remove_block(path: Path) -> bool:
    if not path.is_file():
        return False
    text = path.read_text(encoding="utf-8")
    m = BEGIN.search(text)
    if not m:
        return False
    end = text.find(END, m.start()) + len(END)
    new = (text[:m.start()].rstrip("\n") + "\n" + text[end:].lstrip("\n")).strip("\n")
    if new:
        path.write_text(new + "\n", encoding="utf-8")
    else:
        path.unlink()
    return True


GITIGNORE = {
    "python": ["__pycache__/", "*.py[cod]", ".venv/", "venv/", ".pytest_cache/", "dist/", "build/", "*.egg-info/"],
    "node": ["node_modules/", "dist/", ".next/", "coverage/", "npm-debug.log*"],
    "any": [".DS_Store", "Thumbs.db", ".env", ".env.*", "!.env.example", "*.log", ".idea/", ".vscode/*", "!.vscode/settings.json"],
}


def gitignore_proposal(root: Path) -> list[str]:
    if (root / ".gitignore").exists():
        return []
    lines = []
    if any((root / f).exists() for f in ("pyproject.toml", "requirements.txt", "setup.py")) or list(root.glob("*.py")):
        lines += GITIGNORE["python"]
    if (root / "package.json").exists():
        lines += GITIGNORE["node"]
    return lines + GITIGNORE["any"]


def project_block(proj: Project) -> str:
    from .workflows import index_lines
    existing = proj.exists()
    settings = (yaml.safe_load((proj.lae / "lae.yaml").read_text(encoding="utf-8")) or {}) if existing else {}
    records_only = not existing or settings.get("workspace_mode") == RECORDS_MODE
    return instruction_block(workflows=index_lines(proj.lae), records_only=records_only)


def plan_init(proj: Project) -> list[str]:
    """What `lae init` would create or change, in plain words."""
    actions = []
    block = project_block(proj)
    if not proj.exists():
        actions.append("create .lae/ with lae.yaml (settings) and project.md (the project brief)")
    for name in ("AGENTS.md", "CLAUDE.md"):
        path = proj.root / name
        if name == "AGENTS.md" or path.exists():
            text = path.read_text(encoding="utf-8") if path.exists() else ""
            m = BEGIN.search(text)
            if not m:
                actions.append(f"{'add' if path.exists() else 'create'} the LAE instruction block in {name}")
            elif block not in text:
                actions.append(f"refresh the LAE instruction block in {name}")
    if gitignore_proposal(proj.root):
        actions.append("create .gitignore (" + ", ".join(gitignore_proposal(proj.root)[:6]) + ", …)")
    attrs = proj.root / ".gitattributes"
    if "merge=lae" not in (attrs.read_text(encoding="utf-8") if attrs.exists() else ""):
        actions.append("register LAE's record merger in .gitattributes, so two lines of work merge records cleanly")
    if actions:
        actions.append("commit what it writes, on its own (`LAE: set up LAE`); your own unsaved changes stay unsaved")
    return actions


def init(proj: Project, name: str = "", summary: str = "", owner_name: str = "") -> list[str]:
    done = []
    root = proj.root
    lae = proj.lae
    if not proj.exists():
        lae.mkdir(exist_ok=True)
        settings = new_settings()
        (lae / "lae.yaml").write_text(yaml.safe_dump(settings, sort_keys=False, allow_unicode=True), encoding="utf-8")
        meta = {"kind": "project", "name": name or root.name, "summary": summary, "built_for": "myself",
                "people": [{"id": "owner", "name": owner_name or "Owner", "role": "builder", "approves": ["plans", "requirements"]}],
                "status": "active", "created": ids.now_iso(), "lae_version": __version__}
        lines = []
        for heading in PROJECT_SECTIONS:
            lines += [f"## {heading}", ""]
        Doc(lae / "project.md", meta, lines).save()
        for sub in ("features", "decisions", "log", "sources", "evidence", "map/parts", "map/flows", "plans", "studies",
                    "inbox", "reports"):
            (lae / sub).mkdir(parents=True, exist_ok=True)
            keep = lae / sub / ".gitkeep"
            if not any((lae / sub).iterdir()):
                keep.write_text("", encoding="utf-8")
        done.append("created .lae/ with settings and the project brief")
    keep = lae / ".gitignore"
    if not keep.is_file():
        # The project's own .gitignore may name folders LAE also uses (`log/`, `parts/`, `build/`); records are
        # always tracked, so this re-includes everything under .lae/ (a deeper .gitignore takes precedence).
        keep.write_text("# Like an Engineer: every record here is tracked, whatever the project's .gitignore says.\n!*\n!*/\n"
                        "# ...except what operating systems and editors leave behind.\n.DS_Store\nThumbs.db\n*.tmp\n*.swp\n",
                        encoding="utf-8")
        done.append("made sure git keeps every record in .lae/")
    command = lae_command()
    # The tracked block names plain `lae`: a full path would publish this computer's user name with the repository.
    # Its workflow index is rebuilt from the approved records each time (`lae init`, and `lae update` through it).
    block = project_block(proj)
    for name_ in ("AGENTS.md", "CLAUDE.md"):
        path = root / name_
        if (name_ == "AGENTS.md" or path.exists()) and write_block(path, block):
            done.append(f"wrote the LAE instruction block in {name_}")
    ignore = gitignore_proposal(root)
    if ignore:
        (root / ".gitignore").write_text("\n".join(ignore) + "\n", encoding="utf-8")
        done.append("created .gitignore")
    attrs = root / ".gitattributes"
    text = attrs.read_text(encoding="utf-8") if attrs.exists() else ""
    if "merge=lae" not in text:
        attrs.write_text((text.rstrip("\n") + "\n" if text.strip() else "") + ".lae/**/*.md merge=lae\n", encoding="utf-8")
        done.append("registered the record merger in .gitattributes")
    git(root, "config", "merge.lae.name", "LAE records (block by block)")
    git(root, "config", "merge.lae.driver", f"{command} merge-driver %O %A %B")
    mode = yaml.safe_load((lae / "lae.yaml").read_text(encoding="utf-8")).get("recording", {}).get("mode", "assisted")
    write_json(proj.local / "mode.json", {"mode": mode})
    return done
