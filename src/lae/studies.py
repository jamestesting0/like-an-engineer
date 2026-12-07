"""Studies (studies.md): the agent researches one question and lays out its answer for the owner. A ready choice is
adopted as a decision; an explain study is marked as read. The record format is the lae-study skill's record.md."""

from __future__ import annotations

import hashlib
import os
import posixpath
import re
import shlex
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from . import ids
from .paths import LaeError
from .records import Block, Doc, new_doc, one_line, quote
from .statements import Said, _plan_name, inbox_add, inbox_done, register, statement_docs
from .store import DECISION_SECTIONS, STUDY_SECTIONS, Store, listed

SIZES = ("light", "standard", "deep")
SHAPES = ("choice", "explain", "method", "rewrite")
CHOICES = ("choice", "method", "rewrite")  # a method or rewrite study is a choice whose baseline is fixed
STATES = ("draft", "ready", "adopted", "read", "aside")
ROWS = ("get", "money", "time", "effort", "risk", "undo")
KINDS = ("docs", "measured", "reasoning", "unknown")
UNDO = {"easy": "Easy to change later", "work": "Takes work", "hard": "Hard to undo"}
BASELINE = {"choice": "keeping things as they are (for a new project, the simplest thing that works)",
            "method": "the simple baseline to beat (a simple model or rule)",
            "rewrite": "keeping the code and changing it in steps"}
# Written by the commands as the study moves on, not by the agent's research: left out of the fingerprint, so
# adopting or re-checking a study doesn't make it a different study.
LIFECYCLE = ("status", "decision", "set_aside", "set_aside_by", "read", "answers_checked")
VOLATILE_DAYS = 30
OPTION_NAME_WORDS = 8  # an option's name labels the table and the Adopt button (presenting.md)
# A likelihood word with no number beside it ("likely (about 70 %)" is fine): presenting.md asks for uncertainty to
# be said once, in the confidence, not scattered through the text.
HEDGE = re.compile(r"\b(maybe|perhaps|possibly|probably|likely|unlikely|might|arguably|potentially|presumably|"
                   r"seems?|apparently)\b(?![^.;]{0,20}\d)", re.I)
# Money (studies.md §4): its period and the volume it assumes, so options compare at the owner's volume.
# A period word, alone or halved or doubled ("monthly", "bi-weekly", "semi-annually", "half-yearly").
PERIODIC = r"((bi|semi|half|tri)[-\s]?)?(hourly|daily|nightly|weekly|fortnightly|monthly|quarterly|yearly|annual|annually)"
RECURRING = re.compile(r"\b(a|an|per|each|every)\s+(day|week|fortnight|month|quarter|year)\b|\b" + PERIODIC + r"\b"
                       r"|/\s*(day|week|month|mo|year|yr)\b", re.I)
ONE_OFF = re.compile(r"\b(one-off|one-time|once)\b", re.I)
PER_UNIT = re.compile(r"%|\b(per|each|every)\s+(?!(day|week|fortnight|month|quarter|year)\b)[a-z]", re.I)
# A number with what it counts ("40 orders", "2 GB", "10k visits", "5 extra seats"), not an amount, a rate, a period
# ("€9 monthly", "€15 bi-weekly") or a length of time; or a cost that doesn't change with volume ("at any volume").
# A word such as "extra" or "net" right after an amount ("€9 extra a month") is part of the amount, not a volume.
VOLUME = re.compile(r"\b\d[\d,.]*\s*(k|thousand|million)?\s*((more|extra|total|net|additional)\s+)?"
                    r"(?!(a|an|and|or|to|then|in|on|of|for|if|with|from|plus|per|each|every|once|k|m|euros?|eur|cents?|"
                    r"ct|c|dollars?|usd|pounds?|gbp|percent|days?|weeks?|fortnights?|months?|quarters?|years?|yrs?|mo|"
                    r"hours?|hrs?|minutes?|mins?|seconds?|secs?|" + PERIODIC + r"|p|pa|pm|at|billed|net|vat|incl|excl|"
                    r"including|excluding|total|flat|extra|more|additional|upfront)\b)[a-z]"
                    r"|\b(at any|any number of|whatever the|regardless of|no matter|however many|unlimited)\b", re.I)
NOTHING = ("none", "nothing", "free", "free of charge", "no cost", "costs nothing", "zero", "0", "€0", "$0", "£0")
# Words that make "Free" something less than free: "Free for a month, then …", "None, plus fees".
LATER_COST = re.compile(r"\d|[€$£]|\b(paid|fees?|charges?|subscriptions?|later|after|until|trial|then|plus)\b", re.I)
# A walkthrough step's picture (presenting.md): a flow, parts of the map, what changes, or a picture file in the
# study's `figures/` folder. Only types a browser shows as an image, never one that can carry a script (SVG).
PICTURE_FORMS = re.compile(r"^(flow\s+\S.*|parts\s+\S.*|changes|image\s+(?P<file>\S.*))$", re.I)
PICTURE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}


# ----- the record, read -----

@dataclass
class Criterion:
    id: str
    title: str
    source: str
    must: bool


@dataclass
class Option:
    id: str
    title: str
    rows: dict[str, str]        # get, money, time, effort, risk, undo
    evidence: list[str]         # evidence IDs in this study
    recommended: bool
    baseline: bool
    ruled_out: str              # the must it fails; empty for an option on the page
    revisit_if: list[str]       # when to look at it again if it's adopted (see signs())
    choose_if: str              # with `strength: depends`, the answer to the priority that points to it


@dataclass
class Step:
    n: int
    title: str
    picture: str
    text: str                   # the plain sentences
    technical: str              # the technical detail, after the first blank line


@dataclass
class Evidence:
    id: str
    title: str
    kind: str                   # docs | measured | reasoning | unknown, or what the agent wrote
    source: str
    url: str                    # older studies kept the link here and a description in `source`
    checked_on: str
    volatile: bool
    log: str                    # a measurement's experiment log entry
    receipt: str                # a measurement's test receipt: the run that tests exactly this claim
    legacy: bool                # written as `kind: checked`, before dated sources: read as docs with no date
    tests: list[str]            # what a measurement rests on: requirement IDs or tests, which its receipt must cover


@dataclass
class Study:
    doc: Doc
    criteria: list[Criterion]
    options: list[Option]
    steps: list[Step]
    evidence: list[Evidence]

    @property
    def meta(self) -> dict:
        return self.doc.meta

    @property
    def shape(self) -> str:
        return str(self.meta.get("shape") or "")

    @property
    def shown(self) -> list[Option]:
        """The options compared on the page; ruled-out ones get one line each."""
        return [o for o in self.options if not o.ruled_out]

    @property
    def recommended(self) -> Option | None:
        return next((o for o in self.shown if o.recommended), None)


def yes(value) -> bool:
    # Older studies wrote `recommended: true`; the format says `yes`.
    return str(value or "").strip().lower() in ("yes", "true")


def parse(doc: Doc) -> Study:
    criteria = [Criterion(b.id, b.title, str(b.get("source") or ""), yes(b.get("must"))) for b in doc.blocks("Criteria")]
    options = [Option(b.id, b.title, {row: str(b.get(row) or "").strip() for row in ROWS}, b.items("evidence"),
                      yes(b.get("recommended")), yes(b.get("baseline")), str(b.get("ruled_out") or "").strip(),
                      _sign_list(b.get("revisit_if")), str(b.get("choose_if") or "").strip())
               for b in doc.blocks("Options")]
    steps = [_step(doc, b) for b in doc.blocks("Walkthrough")]
    evidence = []
    for b in doc.blocks("Evidence"):
        kind = str(b.get("kind") or "")
        evidence.append(Evidence(b.id, b.title, "docs" if kind == "checked" else kind, str(b.get("source") or ""),
                                 str(b.get("url") or ""), str(b.get("checked_on") or ""), yes(b.get("volatile")),
                                 str(b.get("log") or ""), str(b.get("receipt") or ""), kind == "checked", b.items("tests")))
    return Study(doc, criteria, options, steps, evidence)


def _sign_list(value) -> list[str]:
    # One sign written on the field's own line stays whole, commas and all; several are indented items.
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    return [str(value).strip()] if value and str(value).strip() else []


def _step(doc: Doc, block: Block) -> Step:
    # Read from the file's lines, not the parsed block: the block drops blank lines, and the blank line is what
    # separates the plain sentences from the technical detail.
    body: list[str] = []
    for line in doc.lines[block.start + 1:block.end]:
        if not body and (not line.strip() or re.match(r"^- [a-z][a-z_]*:", line)):
            continue
        body.append(line.rstrip())
    plain, _, technical = "\n".join(body).strip().partition("\n\n")
    number = re.search(r"\d+", block.id)
    return Step(int(number.group()) if number else 0, block.title, str(block.get("picture") or ""), plain.strip(),
                technical.strip())


def _figure_name(picture: str) -> tuple[bool, str]:
    """Whether a picture is an `image` one, and the file's name in `figures/` ("" when it names no such file)."""
    m = PICTURE_FORMS.match(picture.strip())
    file = (m.group("file") or "").strip() if m else ""
    name = file[len("figures/"):] if file.startswith("figures/") else ""
    return bool(file), "" if "/" in name or "\\" in name or name in (".", "..") else name


def figure(folder: Path, name: str) -> Path | None:
    """The picture `name` in a study's `figures/` folder, if the page may show it: a plain file (not a link) of a
    picture type, directly in that folder."""
    figures = folder / "figures"
    path = figures / name
    if (not name or "/" in name or "\\" in name or name in (".", "..") or path.suffix.lower() not in PICTURE_TYPES
            or path.is_symlink() or not path.is_file() or path.resolve().parent != figures.resolve()):
        return None
    return path


def step_figure(folder: Path, picture: str) -> Path | None:
    """The file a step's `picture: image figures/<file>` shows, if the page can show it."""
    return figure(folder, _figure_name(picture)[1])


def picture_problem(store: Store, folder: Path, n: int, picture: str) -> str | None:
    """Why a step's picture can't be shown, in words the agent can act on; None when it can, or there is none."""
    picture = picture.strip()
    if not picture or (PICTURE_FORMS.match(picture) and not _figure_name(picture)[0]):
        return None
    if not PICTURE_FORMS.match(picture):
        return (f"Step {n}'s picture `{picture}` isn't one LAE can show: use `flow <id> step <n>`, "
                "`parts <scope> highlight <part>`, `changes` or `image figures/<file>`.")
    name = _figure_name(picture)[1]
    if not name:
        return f"Step {n}'s picture must be a file in the study's `figures/` folder: `picture: image figures/<file>`."
    path = folder / "figures" / name
    if path.suffix.lower() not in PICTURE_TYPES:
        kind = f"a {path.suffix} file" if path.suffix else "a file without an extension"
        return f"Step {n}'s picture `figures/{name}` is {kind}; use a PNG, JPEG, GIF or WebP picture."
    if path.is_symlink():
        return f"Step {n}'s picture `figures/{name}` is a link to another file; copy the picture itself into `{store.p.rel(path.parent)}/`."
    if not figure(folder, name):
        return f"Step {n}'s picture `figures/{name}` isn't in the study's folder: save it as `{store.p.rel(path)}`, or remove the `picture:` line."
    return None


def evidence_label(store: Store, ev: Evidence) -> str:
    """How the page labels an item (studies.md §4): never surer than what backs it."""
    if ev.kind == "docs":
        return f"From the docs · opened {ev.checked_on}" if ev.checked_on else "From the docs · date not recorded"
    if ev.kind == "measured":
        return "Measured" if _receipt_backs(store, ev) else "Measured · reported"
    if ev.kind == "unknown":
        return "Not known yet"
    return "Agent's reasoning"


def _receipt_backs(store: Store, ev: Evidence) -> bool:
    """A measurement reads as Measured only for the claim its own test tests: the item names that run in `receipt:`,
    a passing run of a recognised test runner (D28), and in `tests:` the requirements or tests it rests on, every one
    of which that run covered. A passing run that tested something else proves nothing about this claim."""
    r = store.receipt(ev.receipt) if ev.receipt else None
    return bool(r and r.get("runner") and r.get("tests") and r.get("exit") == 0 and ev.tests
                and not _not_covered(store, r, ev.tests))


# Options that run only some of the tests a command names: by name or marker (pytest's -k, -m and --deselect, jest's
# and vitest's -t, go's -run, mocha's and playwright's --grep), by leaving files out, or only the last failures.
FILTERS = {"-k", "-m", "--deselect", "--ignore", "--ignore-glob", "--lf", "--last-failed", "--sw", "--stepwise", "-t",
           "--testNamePattern", "--testPathPattern", "--testPathIgnorePatterns", "--onlyChanged", "-o", "--changedSince",
           "-run", "-skip", "--skip", "--grep", "-g", "--grep-invert"}
FILTER_SWITCHES = {"--lf", "--last-failed", "--sw", "--stepwise", "--onlyChanged", "-o"}


def _not_covered(store: Store, receipt: dict, names: list[str]) -> list[str]:
    """Of the requirements or tests an item names, the ones the receipt didn't cover. A receipt covers the requirements
    it was run for (`covers`) and the tests its command ran: a file, a folder or a test it named by its ID, and a test
    that exists inside a file or folder it named. A run that picked only some tests (`-k`, `-m`, `-t`, `--grep` and
    the like) covers only the tests its saved output lists by ID. A run of the whole suite names no test, so it covers
    only its requirements."""
    root = store.p.root
    try:
        words = shlex.split(str(receipt.get("command") or ""))
    except ValueError:
        words = []
    runner = str(receipt.get("runner") or "")
    filtered, paths = False, []
    args = iter(_runner_args(words, runner))
    for word in args:
        flag = word.partition("=")[0]
        if flag in FILTERS or (runner == "pytest" and re.fullmatch(r"-[km].+", word)) \
                or (runner == "cargo" and not word.startswith("-")):
            filtered = True
            if word == flag and flag in FILTERS - FILTER_SWITCHES:
                next(args, None)  # its value: a name or an expression, not a path
        elif not word.startswith("-") and not Path(word.split("::")[0]).is_absolute() \
                and os.path.exists(root / word.split("::")[0]):  # False, not an error, for a name too long to be a file
            paths.append(_test_id(word))
    from .verify import output_of
    output = (output_of(store, str(receipt.get("id") or "")) or "") if filtered else ""
    out = []
    for name in names:
        if name in (receipt.get("covers") or {}):
            continue
        test_id = _test_id(name)
        file, _sep, test = test_id.partition("::")
        if filtered:
            if not (test and re.search(rf"(?:^|\s){re.escape(test_id)}(?=[\s\[]|$)", output, re.M)):
                out.append(name)
        elif test_id not in paths and not (any(_inside(file, test, path) for path in paths)
                                           and _test_exists(root, file, test)):
            out.append(name)
    return out


def _runner_args(words: list[str], runner: str) -> list[str]:
    """The words after the test runner in a command (`python -m pytest -k x` → `-k x`), or after `test` for go and
    cargo, so a wrapper's own options aren't read as the runner's."""
    for i, word in enumerate(words):
        name = Path(word).name.lower().removesuffix(".exe")
        if word == "-m" and words[i + 1:i + 2] == [runner]:
            return words[i + 2:]
        if name == runner or (runner == "pytest" and name == "py.test"):
            return words[i + 2:] if runner in ("go", "cargo") and words[i + 1:i + 2] == ["test"] else words[i + 1:]
    return words


def _test_exists(root: Path, file: str, test: str) -> bool:
    """Whether the file or folder exists and, for a test in a file (`file::test`), the file still has that test."""
    if not test:
        return os.path.exists(root / file)
    if not os.path.isfile(root / file):
        return False
    name = test.split("::")[-1].split("[")[0]
    text = (root / file).read_text(encoding="utf-8", errors="replace")
    return bool(name) and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text) is not None


def _test_id(name: str) -> str:
    file, sep, test = name.strip().partition("::")
    return posixpath.normpath(file.replace("\\", "/")) + sep + test


def _inside(file: str, test: str, path: str) -> bool:
    """Whether the test `file::test` is one the selection `path` (a folder, a file, or a test by its ID) runs."""
    path_file, _sep, path_test = path.partition("::")
    if path_test:
        return file == path_file and test.startswith(path_test + "::")
    return path_file == "." or file == path_file or file.startswith(path_file + "/")


def gives_up(study: Study, option: Option) -> str:
    """What the owner accepts with this option: the study's own words for its recommendation, otherwise that they
    chose against the recommendation, and what could go wrong."""
    rec = study.recommended
    if rec and option.id == rec.id:
        return str(study.meta.get("give_up") or "")
    instead = f"Instead of the study's recommendation ({rec.title}: {rec.rows['get']}). " if rec else ""
    return f"{instead}What could go wrong: {option.rows['risk']}"


# ----- creating and finding -----

def create(store: Store, question: str, size: str | None, shape: str, feature: str | None) -> Doc:
    if size not in SIZES:
        raise LaeError("Say how much research it needs: --size light, standard or deep (the lae-study skill's method.md).")
    if shape not in SHAPES:
        raise LaeError(f"--shape is one of {', '.join(SHAPES)}.")
    slug = ids.slugify(question, "study")
    path = store.lae / "studies" / slug / "study.md"
    if path.exists():
        raise LaeError(f"A study `{slug}` already exists.")
    meta = {"id": ids.dated("STU"), "kind": "study", "title": question, "status": "draft", "size": size, "shape": shape,
            "feature": store.feature(feature).slug if feature else None, "requirements": [], "depends_on": [], "short": ""}
    if shape in CHOICES:
        meta.update({"strength": "", "confidence": "", "confidence_why": "", "give_up": "", "undo": "", "undo_how": "",
                     "revisit_if": [], "decided_by_criterion": "", "against": ""})
    if size == "deep":  # the log entry of the fresh reviewer's check (method.md step 9)
        meta["review"] = ""
    meta.update({"reach": "", "not_researched": "", "written": ids.now_iso(), "decision": None})
    sections = [s for s in STUDY_SECTIONS if shape in CHOICES or s not in ("Criteria", "Options")]
    doc = new_doc(path, meta, sections)
    doc.save()
    return doc


def find(store: Store, ref: str) -> Doc:
    for d in store.studies:
        if ref in (d.meta.get("id"), d.path.parent.name):
            return d
    raise LaeError(f"No study `{ref}`. `lae list studies` shows them.")


# ----- the rules (studies.md §4) -----

def problems(store: Store, study: Study) -> tuple[list[str], list[str]]:
    """What `lae study ready` refuses a study for, and the softer rules it only warns about."""
    m = study.meta
    errors: list[str] = []
    if m.get("size") not in SIZES:
        errors.append("Say how much research it got: `size: light`, `standard` or `deep`.")
    if study.shape not in SHAPES:
        errors.append("Say what kind of question it answers: `shape: choice`, `explain`, `method` or `rewrite`.")
    if not listed(m.get("requirements")) and not m.get("goal"):
        errors.append("Name what it serves: `requirements: [<requirement IDs>]`, or `goal: \"brief: What success looks "
                      "like\"` (a section of the project brief).")
    if m.get("goal"):
        errors += _goal_problems(store, str(m["goal"]))
    errors += reference_problems(store, study)
    if study.shape == "explain" and study.options:
        errors.append("An explain study walks through how things work and has no options: remove the blocks under "
                      "## Options, or make it `shape: choice`.")
    # A study with no shape is an older one, and those were all choices: list everything a choice still needs.
    if study.shape != "explain":
        errors += _criteria_problems(store, study) + _option_problems(study) + _recommendation_problems(study)
    errors += _walkthrough_problems(store, study) + _evidence_problems(store, study)
    if m.get("size") == "deep":
        errors += _deep_problems(study)
    if m.get("reach") not in ("web", "index", "none"):
        errors.append("Say how you researched it: `reach: web` (pages opened live), `index` (a search index or cached "
                      "results only) or `none`.")
    if not str(m.get("not_researched") or "").strip():
        errors.append("Say what wasn't researched in `not_researched:`, in plain words.")
    return errors, _style_warnings(study) + _measured_warnings(store, study)


def reference_problems(store: Store, study: Study) -> list[str]:
    """IDs the study cites that don't resolve. `lae study ready` refuses them; `lae check` reports them later."""
    out = []
    requirements = {b.id for _f, b in store.all_reqs()}
    for rid in listed(study.meta.get("requirements")):
        kind = ids.split_keyed(rid)
        if not _exists(store, rid):
            out.append(f"`requirements:` names {rid}, which isn't in the records (`lae list requirements`).")
        elif rid not in requirements and not (kind and kind[1] == "G"):
            out.append(f"`requirements:` names {rid}, which isn't a requirement or a plan goal.")
    for qid in listed(study.meta.get("depends_on")):
        kind = ids.split_keyed(qid)
        if not _exists(store, qid):
            out.append(f"`depends_on:` names {qid}, which isn't in the records (`lae questions`).")
        elif not kind or kind[1] != "Q":
            out.append(f"`depends_on:` names {qid}, which isn't a question.")
    for c in study.criteria:
        source = c.source.strip()
        if not source or source == "agent" or source.lower().startswith("brief "):
            continue
        problem = ("isn't in the records" if not _exists(store, source) else
                   "isn't a requirement, a house rule, a decision or a saved note" if not _criterion_source(store, source) else "")
        if problem:
            out.append(f"{c.id}'s source `{source}` {problem}: cite a requirement, `brief <section>`, a house rule "
                       "(RULE-n), a decision, the note with the owner's words (SRC-…), or `agent` for your own assumption.")
    evidence = {ev.id for ev in study.evidence}
    for o in study.options:
        missing = [e for e in o.evidence if e not in evidence]
        if missing:
            out.append(f"{o.id} cites {', '.join(missing)}, which {'isn' if len(missing) == 1 else 'aren'}'t under ## Evidence.")
    for ev in study.evidence:
        if ev.kind != "measured":
            continue
        if ev.log and not (ev.log.startswith("LOG-") and _exists(store, ev.log)):
            out.append(f"{ev.id}'s `log:` {ev.log} isn't a log entry in the records.")
        elif ev.log and "experiment" not in listed(store.find_doc(ev.log).meta.get("type")):
            out.append(f"{ev.id}'s `log:` {ev.log} isn't an experiment: record what you ran with "
                       "`lae new log \"<what you tried>\" --type experiment`.")
        if ev.receipt and not store.receipt(ev.receipt):
            out.append(f"{ev.id}'s `receipt:` {ev.receipt} isn't a receipt in the records (`lae list evidence`).")
    review = str(study.meta.get("review") or "").strip()
    if review and not (review.startswith("LOG-") and _exists(store, review)):
        out.append(f"`review:` {review} isn't a log entry in the records.")
    return out


def _criterion_source(store: Store, source: str) -> bool:
    """A criterion comes from a requirement (or a system plan's goal), a house rule, a decision, or a saved note of
    what the owner or client said (a budget said in chat)."""
    if source.startswith("SRC-"):
        return any(d.meta.get("id") == source for d in store.sources)
    if source.startswith("RULE-"):
        return any(b.id == source for b in store.prefs())
    if source.startswith("DEC-"):
        return any(d.meta.get("id") == source for d in store.decisions)
    kind = ids.split_keyed(source)
    return source in {b.id for _f, b in store.all_reqs()} or bool(kind and kind[1] == "G")


def _exists(store: Store, ref: str) -> bool:
    try:
        store.find_doc(ref) if ids.DATED.match(ref) else store.find_block(ref)
    except LaeError:
        return False
    return True


def _brief_section(store: Store, name: str) -> str:
    """A section of the project brief by its exact heading, or "" when it's missing or empty."""
    headings = [line[3:].strip() for line in store.project_doc.lines if line.startswith("## ")]
    exact = next((h for h in headings if h.lower() == name.strip().lower()), None)
    return store.project_doc.section(exact) if exact else ""


def _goal_problems(store: Store, goal: str) -> list[str]:
    m = re.match(r"^brief:\s*(.+)$", goal.strip())
    if not m:
        return ["`goal:` takes a section of the project brief: `goal: \"brief: What success looks like\"`."]
    if not _brief_section(store, m.group(1)):
        return [f"`goal:` cites the brief's “{m.group(1).strip()}”, which is missing or empty in the project brief."]
    return []


def _criteria_problems(store: Store, study: Study) -> list[str]:
    out = []
    if not 3 <= len(study.criteria) <= 5:
        out.append(f"Set 3 to 5 criteria under ## Criteria (now {len(study.criteria)}): `### C1 · <what matters>` with "
                   "`source:` and `must: yes` for the musts.")
    for c in study.criteria:
        source = c.source.strip()
        if not source:
            out.append(f"{c.id} needs `source:`: a requirement ID, `brief <section>`, a house rule, a decision, or "
                       "`agent` for your own assumption.")
        elif source.lower().startswith("brief ") and not _brief_section(store, source[6:]):
            out.append(f"{c.id} cites the brief's “{source[6:].strip()}”, which is missing or empty in the project brief.")
    return out


def _option_problems(study: Study) -> list[str]:
    out = []
    options, waiting = study.options, str(study.meta.get("waiting") or "").strip()
    if len(options) < 2:
        out.append("Compare at least two options under ## Options, counting the baseline. An option ruled out early "
                   "counts, with `ruled_out:` saying which must it fails.")
    baselines = [o.id for o in options if o.baseline]
    if len(baselines) != 1:
        out.append(f"Mark {BASELINE.get(study.shape, BASELINE['choice'])} with `baseline: yes`, on exactly one option"
                   + (f" (now: {', '.join(baselines)})" if baselines else "") + ". If it can't work here, keep it and "
                   "say why in `ruled_out:`.")
    if len(study.shown) > 4:
        out.append(f"Show at most 4 options side by side (now {len(study.shown)}); rule out the weakest with "
                   "`ruled_out: <the must it fails>`.")
    recommended = [o for o in options if o.recommended]
    for o in recommended:
        if o.ruled_out:
            out.append(f"{o.id} is recommended but ruled out; recommend an option that passes every must.")
    if len(recommended) > 1 or (len(recommended) != 1 and not waiting):
        out.append("Mark exactly one option `recommended: yes`" + (f" (now: {', '.join(o.id for o in recommended)})"
                   if recommended else "") + ". If you can't recommend one yet, say what the study waits for in "
                   "`waiting:`.")
    for o in study.shown:
        missing = [row for row in ROWS if not o.rows[row]]
        if missing:
            out.append(f"{o.id} ({o.title}) needs every row; missing: {', '.join(missing)}.")
        elif problem := money_problem(o.rows["money"]):
            out.append(f"{o.id}'s money {problem}")
        if not signs(study, o):
            out.append("Add at least one sign that would change the answer under `revisit_if:`." if o.recommended else
                       f"{o.id} ({o.title}) needs `revisit_if:`: at least one sign that would make the owner look at "
                       "this choice again if they adopt it.")
        if study.meta.get("strength") == "depends" and not o.choose_if:
            out.append(f"{o.id} ({o.title}) needs `choose_if:`: the answer to the priority in `turns_on:` that points to "
                       "it (“Your customers want to pay when they order.”), so the owner can choose.")
    return out


def money_problem(money: str) -> str | None:
    """What the money row lacks: its period, and the volume it assumes unless it's a one-off. "None" or "Free" (and
    nothing paid after it) needs neither."""
    first, _sep, rest = _first_clause(money)
    if first.lower() in NOTHING and not LATER_COST.search(rest):
        return None
    if not (RECURRING.search(money) or ONE_OFF.search(money)):
        return ("doesn't say its period: write the cost a month, a year or once, at the volume it assumes (“about €9 a "
                "month at 40 orders”), or “None” when it costs nothing.")
    if (RECURRING.search(money) or PER_UNIT.search(money)) and not VOLUME.search(money):
        return ("doesn't say the volume it assumes: add it to the cost (“about €9 a month at 40 orders”), or say the "
                "cost stays the same at any volume (“€20 a month at any volume”).")
    return None


def _first_clause(text: str) -> tuple[str, str, str]:
    """("None", ":", " it runs on what you have") for "None: it runs on what you have"."""
    m = re.match(r"^\W*(.*?)\s*([.:;,(—–]|$)(.*)$", text.strip(), re.S)
    return (m.group(1), m.group(2), m.group(3)) if m else ("", "", "")


def signs(study: Study, option: Option) -> list[str]:
    """When to look at this choice again, if the owner adopts this option: its own `revisit_if`, or for the
    recommended option the study's `revisit_if` (the recommendation's "Would change if…")."""
    if option.revisit_if:
        return option.revisit_if
    rec = study.recommended
    return listed(study.meta.get("revisit_if")) if rec and option.id == rec.id else []


# Abbreviations that never end a sentence: "e.g. for cards", "St. Pauli", "Dr. Weber".
ABBREVIATIONS = {"e.g", "i.e", "eg", "ie", "vs", "cf", "ca", "approx", "incl", "excl", "esp", "st", "dr", "mr", "mrs",
                 "ms", "prof", "jr", "sr", "mt", "nr", "fig"}


def sentences(text: str) -> list[str]:
    """The sentences of a text. A full stop after an abbreviation, or before a word in lower case, doesn't end one."""
    out: list[str] = []
    for piece in re.split(r"(?<=[.!?])\s+", text.strip()):
        if out and out[-1].endswith(".") and _continues(out[-1], piece):
            out[-1] += " " + piece
        elif piece:
            out.append(piece)
    return out


def _continues(before: str, after: str) -> bool:
    last = before.split()[-1].rstrip(".").lstrip("(“\"'‘").lower()
    return last in ABBREVIATIONS or after[:1].islower()


def _recommendation_problems(study: Study) -> list[str]:
    m, out = study.meta, []
    short = str(m.get("short") or "").strip()
    if not short:
        # A waiting choice with nothing to recommend yet has no recommendation to write (_option_problems requires
        # `waiting:` when no option is recommended).
        if study.recommended is not None:
            out.append("Write the recommendation in `short:`: one sentence naming the option and the main reason.")
    elif re.match(r"^\W*it\s+depends\b", short, re.I):
        out.append("`short:` opens with “it depends”: name the option you recommend, and put the one priority it "
                   "turns on in `turns_on:` with `strength: depends`.")
    elif len(sentences(short)) > 1:
        out.append(f"`short:` has {len(sentences(short))} sentences; make it one.")
    if m.get("strength") == "depends" and not str(m.get("turns_on") or "").strip():
        out.append("`strength: depends` needs `turns_on:`, the one priority the answer turns on, in plain words.")
    if study.recommended is None:  # waiting, with nothing to recommend yet (_option_problems requires `waiting:`)
        return out
    if m.get("strength") not in ("clear", "depends"):
        out.append("Say `strength: clear`, or `strength: depends` with `turns_on:` naming the one priority it turns on.")
    if m.get("confidence") not in ("high", "moderate", "low"):
        out.append("Say how sure you are: `confidence: high`, `moderate` or `low`.")
    if not str(m.get("confidence_why") or "").strip():
        out.append("Give the reason for that confidence in `confidence_why:`.")
    if not str(m.get("give_up") or "").strip():
        out.append("Say what the recommendation gives up in `give_up:`, in the owner's terms.")
    if m.get("undo") not in UNDO:
        out.append("Say how easy it is to undo: `undo: easy`, `work` or `hard`.")
    if not str(m.get("undo_how") or "").strip():
        out.append("Say what undoing it would take in `undo_how:`.")
    if m.get("decided_by_criterion") not in [c.id for c in study.criteria]:
        out.append("Name the criterion that decided it in `decided_by_criterion:` (a C-ID under ## Criteria).")
    if not str(m.get("against") or "").strip():
        out.append("Give the strongest point against the recommendation in `against:`, in one plain sentence.")
    return out


def _walkthrough_problems(store: Store, study: Study) -> list[str]:
    waiting_without_answer = study.shape != "explain" and study.recommended is None and study.meta.get("waiting")
    if not study.steps and waiting_without_answer:
        return []
    out = []
    if not 3 <= len(study.steps) <= 7:
        out.append(f"The walkthrough has {len(study.steps)} step(s); it needs 3 to 7 (`### Step 1 · <title>` blocks "
                   "under ## Walkthrough).")
    for s in study.steps:
        if not s.text:
            out.append(f"Step {s.n} ({s.title}) has no text; write one to three plain sentences under its title.")
        problem = picture_problem(store, study.doc.path.parent, s.n, s.picture)
        if problem:
            out.append(problem)
    return out


def _evidence_problems(store: Store, study: Study) -> list[str]:
    if not study.evidence:
        return ["Add the evidence under ## Evidence: one `### E1 · <the claim>` block per source, each with its `kind:`."]
    out = []
    for ev in study.evidence:
        if ev.legacy:
            out.append(f"{ev.id} uses the older `kind: checked`. Open the source again, then write `kind: docs`, the "
                       "deep link in `source:` and the date you opened it in `checked_on:`.")
        elif ev.kind not in KINDS:
            out.append(f"{ev.id} needs `kind: docs`, `measured`, `reasoning` or `unknown`.")
        elif ev.kind == "docs":
            if not _deep_link_or_file(store, ev.source):
                out.append(f"{ev.id}'s `source:` must be a deep link to the page you read (not a site's home page) or "
                           f"a file in the project" + (f"; it's “{ev.source}”." if ev.source else "."))
            opened = _date(ev.checked_on)
            if opened is None:
                out.append(f"{ev.id} needs `checked_on:`, the date you opened it (YYYY-MM-DD).")
            elif opened > date.today():
                out.append(f"{ev.id}'s `checked_on:` {ev.checked_on} is in the future.")
        elif ev.kind == "measured" and not (ev.log or ev.receipt):
            out.append(f"{ev.id} is a measurement: name its experiment log entry in `log:` "
                       "(`lae new log \"<what you tried>\" --type experiment`), or the receipt of the test that measures "
                       "exactly this claim in `receipt:`.")
    return out


def _deep_problems(study: Study) -> list[str]:
    """A deep study (studies.md §3) rests on more than reasoning: a measurement of the deciding unknown (or an
    explicit record that it couldn't be measured) and a fresh reviewer's check, recorded in a log entry."""
    out = []
    kinds = {ev.kind for ev in study.evidence}
    if study.evidence and not kinds & {"docs", "measured"}:
        out.append("A deep study can't rest on reasoning alone: add the pages you read (`kind: docs`) or what you "
                   "measured (`kind: measured`).")
    if study.shape != "explain" and not kinds & {"measured", "unknown"}:
        out.append("A deep study measures the deciding unknown: add a `kind: measured` item. If it can't be measured, "
                   "add a `kind: unknown` item saying what's missing, how it could be found out and what's safe meanwhile.")
    if not str(study.meta.get("review") or "").strip():
        out.append("A deep study has a fresh reviewer (a new session that hasn't seen your reasoning) check each claim "
                   "against its source and look for a missed option: record it in a log entry and name it in "
                   "`review: <LOG-ID>`.")
    return out


# A path that is only a language, with or without its region ("/en", "/en-de", "/de_DE/"), is a site's home page in
# that language. Two letters alone are a language only if sites publish in it: "/os" and "/io" (Go's docs) are pages.
LOCALE = re.compile(r"^([a-z]{2})([-_][a-z]{2,4})?$", re.I)
LANGUAGES = set("af am ar az be bg bn bs ca cs cy da de el en eo es et eu fa fi fr ga gl gu he hi hr hu hy id is it "
                "ja ka kk km kn ko lo lt lv mk ml mn mr ms mt my nb ne nl nn no pa pl pt ro ru si sk sl sq sr sv sw ta te "
                "th tl tr uk ur uz vi zh zu".split())
HOME_PAGES = ("index.html", "index.htm", "index.php", "home", "default.aspx")


def _deep_link_or_file(store: Store, source: str) -> bool:
    """A link to the page itself, not a site's home page (the root, or a language's root, or its index page); or a
    file inside the project, by its path from the root."""
    if re.match(r"^https?://", source, re.I):
        segments = [s for s in urlsplit(source).path.lower().split("/") if s]
        locale = LOCALE.match(segments[0]) if segments else None
        if locale and (locale.group(2) or locale.group(1) in LANGUAGES):
            segments = segments[1:]
        return bool(segments) and not (len(segments) == 1 and segments[0] in HOME_PAGES)
    if not source or Path(source).is_absolute() or re.match(r"^[a-z]:[\\/]|^~", source, re.I):
        return False
    root = store.p.root.resolve()
    path = (root / source).resolve()
    return path.is_relative_to(root) and path.is_file() and ".git" not in path.relative_to(root).parts


def _date(text: str) -> date | None:
    try:
        return date.fromisoformat(text.strip())
    except ValueError:
        return None


def _owner_text(study: Study) -> list[tuple[str, str]]:
    """(where, text) for everything the owner reads on the page; technical detail is left out."""
    m = study.meta
    out = [(name, str(m[name])) for name in ("short", "give_up", "against", "undo_how", "turns_on", "waiting",
                                             "confidence_why", "not_researched") if m.get(name)]
    out += [("revisit_if", item) for item in listed(m.get("revisit_if"))]
    out += [(f"{c.id}", c.title) for c in study.criteria]
    for o in study.options:
        out += [(f"{o.id} {row}", o.rows[row]) for row in ROWS if o.rows[row]]
        out += [(f"{o.id} ruled_out", o.ruled_out)] if o.ruled_out else []
        out += [(f"{o.id} choose_if", o.choose_if)] if o.choose_if else []
    out += [(f"Step {s.n}", s.text) for s in study.steps if s.text]
    return out


def _style_warnings(study: Study) -> list[str]:
    out, hedged = [], []
    for where, text in _owner_text(study):
        longest = max((len(s.split()) for s in sentences(text)), default=0)
        if longest >= 25:
            out.append(f"{where}: a sentence of {longest} words; keep sentences under 25 words.")
        words = HEDGE.findall(text) if where != "confidence_why" else []
        if words:
            hedged.append(f"{where} (“{words[0]}”)")
    if hedged:
        out.append("Hedging words in " + ", ".join(hedged[:5]) + (" and more" if len(hedged) > 5 else "") + ": say how "
                   "sure you are once, in `confidence:`, or put a number beside the word (“likely (about 70 %)”).")
    for o in study.shown:
        if len(o.title.split()) > OPTION_NAME_WORDS:
            out.append(f"{o.id}'s name is {len(o.title.split())} words; name it in a few words (it labels the table "
                       "and the Adopt button) and put the detail in `get:`.")
    return out


def _measured_warnings(store: Store, study: Study) -> list[str]:
    """Why a measurement that names its receipt still reads “Measured · reported”."""
    out = []
    for ev in study.evidence:
        r = store.receipt(ev.receipt) if ev.kind == "measured" and ev.receipt else None
        if not r:
            continue
        missing = _not_covered(store, r, ev.tests)
        if not ev.tests:
            out.append(f"{ev.id} reads “Measured · reported”: name the requirement or test it rests on in `tests:`, "
                       f"one its receipt {ev.receipt} covered.")
        elif missing:
            out.append(f"{ev.id} reads “Measured · reported”: its receipt {ev.receipt} didn't test {', '.join(missing)}.")
    return out


def _stale(study: Study) -> list[tuple[Evidence, int]]:
    """Volatile facts (prices, limits, versions) checked more than 30 days ago, with their age in days."""
    out = []
    for ev in study.evidence:
        opened = _date(ev.checked_on)
        age = (date.today() - opened).days if opened else 0
        if ev.kind == "docs" and ev.volatile and age > VOLATILE_DAYS:
            out.append((ev, age))
    return out


def _volatile_warnings(study: Study, adopted: bool = False) -> list[str]:
    """Before adoption: re-check them first (a deep study can't be adopted until then). After: they may have changed."""
    deep = study.meta.get("size") == "deep"
    then = ("" if adopted else " Re-check it before the owner adopts" + (": a deep study can't be adopted until then."
                                                                          if deep else "."))
    return [f"{ev.id} ({ev.title}) was checked on {ev.checked_on}, {age} days ago; prices and versions may have changed "
            f"since.{then}" for ev, age in _stale(study)]


# ----- what adoption is bound to -----

def _answer_mark(store: Store, qid: str) -> str:
    """A question's current answer, as a short mark: it changes whenever the answer does."""
    try:
        _doc, q = store.find_block(qid)
    except LaeError:
        return "missing"
    said = f"{q.get('status')}|{q.get('answer')}|{q.get('answered')}"
    return f"{q.get('status') or 'open'} {hashlib.sha256(said.encode()).hexdigest()[:12]}"


def fingerprint(store: Store, doc: Doc) -> str:
    """The study as the owner sees it: its research, its demonstration and the current answers to the questions it
    depends on. The web app passes back the fingerprint it showed, so adopting refuses a study that changed since."""
    h = hashlib.sha256()
    meta = {k: v for k, v in doc.meta.items() if k not in LIFECYCLE}
    h.update(yaml.safe_dump(meta, sort_keys=True, allow_unicode=True).encode())
    h.update("\n".join(doc.lines).strip().encode())
    demo = doc.path.parent / "demo.html"
    if demo.is_file():
        h.update(demo.read_bytes())
    for step in parse(doc).steps:  # the pictures its walkthrough shows
        path = step_figure(doc.path.parent, step.picture)
        if path:
            h.update(path.name.encode() + b"\0" + path.read_bytes())
    for qid in listed(doc.meta.get("depends_on")):
        h.update(f"\n{qid}={_answer_mark(store, qid)}".encode())
    return h.hexdigest()[:16]


@dataclass
class Review:
    status: str                 # draft | ready | adopted | read | aside
    errors: list[str]           # what `lae study ready` refuses it for now
    warnings: list[str]         # softer rules, and (while ready) volatile evidence older than 30 days
    fingerprint: str            # pass it back to adopt() as `expected_fingerprint`
    blockers: list[str]         # why it can't be adopted now; empty when it can
    adoptable: list[str]        # the option IDs the owner may adopt now: those that pass every must
    decision: str | None        # the decision it was adopted as


def review(store: Store, doc: Doc) -> Review:
    study = parse(doc)
    errors, warnings = problems(store, study)
    status = str(doc.meta.get("status") or "draft")
    if status == "ready" and study.shape in CHOICES:
        warnings += _volatile_warnings(study)
    earlier = _decision_of(store, doc) if status == "ready" else None
    if earlier:  # an adoption was interrupted: adopting again finishes it, with the option already chosen
        return Review(status, errors, warnings, fingerprint(store, doc), [], [str(earlier.meta.get("study_option"))],
                      earlier.meta["id"])
    blockers = adoption_blockers(store, study, errors)
    return Review(status, errors, warnings, fingerprint(store, doc), blockers,
                  [] if blockers else [o.id for o in study.shown], doc.meta.get("decision"))


def adoption_blockers(store: Store, study: Study, errors: list[str]) -> list[str]:
    """Why the owner can't adopt the study now, in the owner's words: the web app shows these as they are, so they
    name no command or field (`adopt` adds the details for the agent). Every question it depends on must exist (a
    mistyped ID is never skipped), be answered, and have been answered before the agent last checked the study."""
    m = study.meta
    if study.shape == "explain":
        return ["It explains how something works, so there's nothing to adopt: you mark it as read."]
    status = str(m.get("status") or "draft")
    if status != "ready":
        return [{"draft": "Your agent is still writing it.", "adopted": "It's adopted already.",
                 "aside": "It was set aside."}.get(status, "It can't be adopted as it stands.")]
    if errors:
        older = any(ev.legacy for ev in study.evidence) or not m.get("shape")
        return ["It was written in an older format, so your agent brings it up to date before it can be adopted."
                if older else "Your agent has to fix it before it can be adopted: it no longer meets the rules for a study."]
    if not study.shown:
        return ["Every option fails a must, so there's nothing to adopt yet."]
    out = []
    if m.get("size") == "deep" and _stale(study):
        out.append("Some prices or versions in it were checked more than 30 days ago; your agent checks them again "
                   "before you adopt it.")
    checked = m.get("answers_checked") if isinstance(m.get("answers_checked"), dict) else {}
    for qid in listed(m.get("depends_on")):  # each one exists: a missing one is among the errors above
        _doc, q = store.find_block(qid)
        if q.get("status") in (None, "", "open", "kept-open"):
            out.append(f"It waits for the answer to “{q.title}”: a study decides how; that answer decides what.")
        elif checked.get(qid) != _answer_mark(store, qid):
            out.append(f"“{q.title}” was answered after your agent last checked the study; your agent checks the "
                       "recommendation against the answer first.")
    return out


def agent_details(store: Store, ref: str) -> str:
    """For the agent, after adoption was refused: what to fix, which the owner's blockers leave out."""
    doc = find(store, ref)
    study = parse(doc)
    errors, _warnings = problems(store, study)
    todo = list(errors)
    if doc.meta.get("size") == "deep":
        todo += [f"{ev.id} ({ev.title}): open it again and update `checked_on:`." for ev, _age in _stale(study)]
    checked = doc.meta.get("answers_checked") if isinstance(doc.meta.get("answers_checked"), dict) else {}
    for qid in listed(doc.meta.get("depends_on")):
        if not _exists(store, qid):
            continue  # among the errors
        status = store.find_block(qid)[1].get("status")
        if status not in (None, "", "open", "kept-open") and checked.get(qid) != _answer_mark(store, qid):
            todo.append(f"Check the recommendation against the answer to {qid}, then run `lae study ready "
                        f"{doc.path.parent.name}` again.")
    return ("\nWhat to fix:\n- " + "\n- ".join(todo)) if todo else ""


# ----- lifecycle -----

def ready(store: Store, ref: str) -> list[str]:
    """Check the study (studies.md §4) and put it in front of the owner. Returns the warnings."""
    doc = find(store, ref)
    finished = {"adopted": "adopted", "read": "marked as read", "aside": "set aside"}
    status = str(doc.meta.get("status") or "draft")
    if status in finished:
        raise LaeError(f"This study is {finished[status]} already; write a new study for a new question.")
    study = parse(doc)
    errors, warnings = problems(store, study)
    if errors:
        raise LaeError("Not ready yet. Fix these in the study, then run `lae study ready` again:\n- " + "\n- ".join(errors))
    if doc.meta.get("size") == "deep":  # these hold adoption back until re-checked, so say so now
        warnings += _volatile_warnings(study)
    doc.meta["status"] = "ready"
    # The answers the agent checked the recommendation against: one answered later means checking again first.
    answers = {qid: _answer_mark(store, qid) for qid in listed(doc.meta.get("depends_on"))}
    doc.meta.pop("answers_checked", None)
    if answers:
        doc.meta["answers_checked"] = answers
    doc.save()
    return warnings


@dataclass
class Adoption:
    decision: Doc
    option: str
    warnings: list[str]
    earlier: bool               # it finished (or found) an adoption made before, instead of making a new one


def adopt(store: Store, ref: str, said: Said, option: str | None = None, expected_fingerprint: str | None = None) -> Adoption:
    """The owner adopts an option of a ready choice study: the recommended one unless they chose another that passes
    every must. Possible once: run again after an interruption, it finishes the same decision instead of writing a
    second. `expected_fingerprint` is the one the web app showed (`review()`); a study that changed since is refused."""
    said.check(store)
    said.may_decide(store, "decisions", "adopts a study")
    doc = find(store, ref)
    study = parse(doc)
    status = str(doc.meta.get("status") or "draft")
    earlier = _decision_of(store, doc)
    if earlier and status in ("ready", "adopted"):
        return _finish(store, study, earlier, said, option, earlier=True)
    if status == "adopted":
        raise LaeError(f"This study is marked adopted, but its decision {doc.meta.get('decision')} isn't in the records "
                       "or no longer stands; `lae check` shows it.")
    errors, _warnings = problems(store, study)
    blockers = adoption_blockers(store, study, errors)
    if blockers:
        for_agent = "\nFix these, then run `lae study ready` again:\n- " + "\n- ".join(errors) if errors else ""
        raise LaeError(" ".join(blockers) + for_agent)
    if expected_fingerprint is not None and expected_fingerprint != fingerprint(store, doc):
        raise LaeError("The study changed since it was shown (its research, or the answer to a question it depends on). "
                       "Read it again before adopting.")
    chosen = _chosen(study, option)
    return _finish(store, study, _write_decision(store, study, chosen, said), said, chosen.id, earlier=False)


def _chosen(study: Study, option: str | None) -> Option:
    if option is None:
        if study.recommended is None:
            raise LaeError("The study recommends no option yet; say which one the owner chose: --option <O-ID>.")
        return study.recommended
    match = next((o for o in study.options if o.id == option), None)
    if match is None:
        raise LaeError(f"No option {option} in this study ({', '.join(o.id for o in study.options)}).")
    if match.ruled_out:
        raise LaeError(f"{option} was ruled out ({match.ruled_out}); the owner can adopt an option that passes every must.")
    return match


def _decision_of(store: Store, doc: Doc) -> Doc | None:
    """The accepted decision this study was adopted as, if any: the one it links to, or one written from it before
    an interruption kept the link from being saved."""
    linked = doc.meta.get("decision")
    for d in store.decisions:
        came_from = d.meta.get("learned_from") == f"study {doc.meta.get('id')}"
        if (d.meta.get("id") == linked or came_from) and d.meta.get("status") == "accepted":
            return d
    return None


def _write_decision(store: Store, study: Study, chosen: Option, said: Said) -> Doc:
    m, now = study.meta, ids.now_iso()
    rec = study.recommended
    is_rec = rec is not None and chosen.id == rec.id
    meta = {"kind": "decision", "status": "accepted", "decided_by": said.by, "decided_at": now,
            "learned_from": f"study {m['id']}", "study_option": chosen.id, "study_fingerprint": fingerprint(store, study.doc),
            "reason": {"origin": "study", "by": said.by, "at": now, "reviewed_by": None},
            "summary": str(m.get("short")) if is_rec else f"{chosen.title}: {chosen.rows['get']}",
            "for_you": gives_up(study, chosen)}
    if is_rec:  # the agent's confidence is in its recommendation, not in another option
        meta.update({"confidence": m.get("confidence"), "confidence_why": m.get("confidence_why")})
    meta.update({"requirements": listed(m.get("requirements")), "features": [m["feature"]] if m.get("feature") else [],
                 "parts": [], "sessions": [said.session] if said.session else [], "replaces": [], "replaced_by": []})
    dec_id = ids.dated("DEC")
    # Written whole, in one save: an interruption leaves either no decision or a complete one.
    doc = new_doc(store.lae / "decisions" / f"{dec_id}-{ids.slugify(chosen.title)}.md",
                  {"id": dec_id, **meta, "title": chosen.title}, DECISION_SECTIONS)
    if is_rec:
        criterion = next(c for c in study.criteria if c.id == m.get("decided_by_criterion"))
        why = (f"From the study “{m['title']}”: {m.get('short')}\n\nWhat decided it: {criterion.title}. "
               f"The strongest point against it: {m.get('against')}")
    elif rec:
        why = f"Chosen instead of the recommendation of the study “{m['title']}”, which was: {m.get('short')}"
    else:
        why = f"Chosen while the study “{m['title']}” was waiting: {m.get('waiting')}"
    doc.set_section("Why", why)
    lines = []
    for o in study.options:
        tags = [t for t, on in (("chosen", o.id == chosen.id), ("recommended", o.recommended),
                                ("keeping things as they are", o.baseline)) if on]
        label = f"{o.title}" + (f" ({', '.join(tags)})" if tags else "")
        lines.append(f"- {label}: ruled out: {o.ruled_out}" if o.ruled_out else
                     f"- {label}: {o.rows['get']} Money: {o.rows['money']} What could go wrong: {o.rows['risk']}")
    doc.set_section("Options we considered", "\n".join(lines))
    later = f"{UNDO[m['undo']]}: {m.get('undo_how')}" if is_rec else chosen.rows["undo"]
    # Never surer than the weakest load-bearing claim: the oldest price or version the chosen option rests on.
    dated = sorted(ev.checked_on for ev in study.evidence
                   if ev.id in chosen.evidence and ev.kind == "docs" and ev.volatile and ev.checked_on)
    if dated:
        later += f"\n\nResearched on {dated[0]}; prices and versions may have changed since."
    doc.set_section("What it means later", later)
    doc.set_section("Revisit if", "\n".join(f"- {item}" for item in signs(study, chosen)))
    doc.save()
    store.__dict__.pop("decisions", None)
    return doc


def _finish(store: Store, study: Study, decision: Doc, said: Said, option: str | None, earlier: bool) -> Adoption:
    """Link the study to its decision and register the owner's statement, each only if not done yet."""
    doc, m = study.doc, decision.meta
    wanted = option or (study.recommended.id if study.recommended else None)
    if m.get("study_option") is None or (wanted and wanted != m.get("study_option")) or m.get("decided_by") != said.by:
        raise LaeError(f"This study was adopted once already, as “{m.get('title')}”, and adoption happens once. If the "
                       "owner changed their mind, set the study aside (--decision withdraw) and record the new choice.")
    if doc.meta.get("status") != "adopted" or doc.meta.get("decision") != m["id"]:
        doc.meta["status"] = "adopted"
        doc.meta["decision"] = m["id"]
        doc.save()
    registered = any(b.get("kind") == "study-adopt" and b.get("ref") == m["id"]
                     for sd in statement_docs(store) for b in sd.blocks("Statements"))
    if not registered:
        register(store, said, "study-adopt", m["id"], f"adopted “{m.get('title')}” from the study “{doc.meta.get('title')}”")
    return Adoption(decision, m["study_option"], _volatile_warnings(study, adopted=True), earlier)


def read(store: Store, ref: str, said: Said) -> Doc:
    """The owner read an explain study (they say so in chat, or click in the web app)."""
    said.check(store)
    doc = find(store, ref)
    if doc.meta.get("shape") != "explain":
        raise LaeError("Only an explain study is marked as read; a choice is adopted or set aside.")
    if doc.meta.get("status") == "read":
        raise LaeError("This study is marked as read already.")
    if doc.meta.get("status") != "ready":
        raise LaeError("Only a ready study is marked as read: run `lae study ready` on it first.")
    doc.meta["status"] = "read"
    doc.meta["read"] = f"{ids.now_iso()} {said.by}"
    doc.save()
    register(store, said, "study-read", doc.meta["id"], f"read the study “{doc.meta.get('title')}”")
    return doc


def set_aside(store: Store, ref: str, why: str, decision: str | None = None, said: Said | None = None) -> list[str]:
    """Set a study aside, with the reason. An adopted study's decision is the owner's: say whether it stays (`keep`)
    or is withdrawn (`withdraw`), as that person said. Returns the plans flagged because their decision was withdrawn."""
    doc = find(store, ref)
    if not why.strip():
        raise LaeError('Say why it is set aside: --why "<the reason>".')
    status = str(doc.meta.get("status") or "draft")
    if status == "aside":
        raise LaeError("This study is already set aside.")
    if status == "adopted":
        if decision not in ("keep", "withdraw"):
            title = _decision_title(store, doc)
            raise LaeError(f"This study was adopted as the decision “{title}”. Say whether it stays: --decision keep or "
                           "--decision withdraw, as the owner says.")
        if said is None:
            raise LaeError("Setting aside an adopted study is the owner's call: add --by <person> --via <channel> (and "
                           "--session and --quote from a chat).")
    elif decision:
        raise LaeError("--decision is only for a study that was adopted; this one wasn't.")
    if said:
        said.check(store)
        said.may_decide(store, "decisions", "sets a study aside")
    flagged = []
    if decision == "withdraw" and doc.meta.get("decision"):
        flagged = withdraw_decision(store, store.find_doc(doc.meta["decision"]), said.by, why)
    doc.meta["status"] = "aside"
    doc.meta["set_aside"] = one_line(why)
    doc.meta["set_aside_by"] = f"{ids.now_iso()} {said.by if said else 'agent'}"
    doc.save()
    if said:  # `was`: the status it had, which the owner's "That's not right" puts back
        register(store, said, "study-set-aside", doc.meta["id"], f"set aside the study “{doc.meta.get('title')}”: {why}"
                 + (" (its decision withdrawn)" if decision == "withdraw" else " (its decision stays)" if decision else ""),
                 was=status)
    return flagged


def _decision_title(store: Store, doc: Doc) -> str:
    try:
        return store.find_doc(str(doc.meta.get("decision"))).meta.get("title") or ""
    except LaeError:
        return str(doc.meta.get("decision"))


def _plans_citing(store: Store, decision: Doc) -> list[Doc]:
    dec_id = decision.meta["id"]
    return [plan for plan in store.plans()
            if dec_id in "\n".join(plan.lines) or plan.meta.get("key") in listed(decision.meta.get("plans"))]


def withdraw_decision(store: Store, decision: Doc, by: str, why: str) -> list[str]:
    """Withdraw a decision and flag the plans that cite it, for the owner to check: they are never changed or
    unapproved silently. The flag goes in each plan's frontmatter (`flagged:`), outside the text the owner approved,
    and an inbox item gives the owner the reason among what's waiting for the agent. Returns the flagged plans' keys.
    Withdrawing twice changes nothing."""
    if decision.meta.get("status") != "accepted":
        return []
    now, dec_id, title = ids.now_iso(), decision.meta["id"], decision.meta.get("title")
    decision.meta["status"] = "withdrawn"
    decision.meta["withdrawn"] = f"{now} {by} {quote(why)}"
    decision.save()
    flagged = []
    for plan in _plans_citing(store, decision):
        key = plan.meta.get("key")
        plan.meta["flagged"] = listed(plan.meta.get("flagged")) + [
            f"{now} {dec_id} “{title}”, which this plan builds on, was withdrawn ({one_line(why)}); check it with the owner"]
        plan.save()
        plan_name = _plan_name(store, key)
        _owner_item(store, "plan-flagged", f"“{title}” withdrawn: check {plan_name}",
                    f"“{title}” was withdrawn, and {plan_name} builds on it: check the plan with the owner. "
                    f"The reason: {one_line(why)}", by, key, decision=dec_id)  # putting the decision back closes it
        flagged.append(key)
    return flagged


def _owner_item(store: Store, request: str, title: str, text: str, by: str, ref: str, **meta) -> None:
    """An inbox item the owner sees among what's waiting for the agent: the app shows its title, at most 59 letters,
    so the title is written to read whole; the text holds the rest."""
    item = inbox_add(store, request, text, by, ref)
    item.meta.update({"title": title if len(title) < 60 else title[:58].rsplit(" ", 1)[0] + "…", **meta})
    item.save()


def _restore_decision(store: Store, decision: Doc) -> None:
    """Undo a withdrawal the owner says wasn't asked for: the decision stands again, and the plans' flags for it and
    their inbox items are cleared."""
    dec_id = decision.meta["id"]
    decision.meta["status"] = "accepted"
    decision.meta.pop("withdrawn", None)
    decision.save()
    for plan in _plans_citing(store, decision):
        flags = [f for f in listed(plan.meta.get("flagged")) if f" {dec_id} " not in f]
        plan.meta.pop("flagged", None)
        if flags:
            plan.meta["flagged"] = flags
        plan.save()
    for item in store.inbox:
        if item.meta.get("request") == "plan-flagged" and item.meta.get("decision") == dec_id \
                and item.meta.get("status") == "open":
            inbox_done(store, item.meta["id"])


def _study_of(store: Store, decision: Doc) -> Doc | None:
    study_id = str(decision.meta.get("learned_from") or "").removeprefix("study ")
    return next((d for d in store.studies if d.meta.get("id") == study_id), None)


def _adoption_disputed(store: Store, study: Doc, decision: Doc) -> bool:
    return _statement_disputed(store, "study-adopt", (decision.meta["id"], study.meta.get("id")))


def _statement_disputed(store: Store, kind: str, refs: tuple) -> bool:
    return any(b.get("kind") == kind and b.get("ref") in refs and b.get("disputed")
               for sd in statement_docs(store) for b in sd.blocks("Statements"))


def _kept_later(study: Doc | None, decision: Doc) -> str | None:
    """Who said to keep the decision after it was adopted: they set its study aside with the decision kept (only an
    adopted study is set aside that way, so it came later). Denying the adoption doesn't override that."""
    if study is None or decision.meta.get("status") != "accepted" or study.meta.get("status") != "aside" \
            or study.meta.get("decision") != decision.meta["id"]:
        return None
    return str(study.meta.get("set_aside_by") or "").partition(" ")[2] or None


def disputed(store: Store, ref: str) -> str:
    """The owner says they didn't adopt the study (`ref` is the decision, or the study in statements recorded before
    the decision was named). The decision is withdrawn, the study is back in front of them, and plans that cite the
    decision are flagged. If someone said to keep the decision later, it stays: the conflict goes to the owner, and
    the returned note tells the agent."""
    if ref.startswith("STU-"):
        ref = str(find(store, ref).meta.get("decision") or "")
    try:
        decision = store.find_doc(ref)
    except LaeError:
        return ""  # nothing was written from it
    study = _study_of(store, decision)
    kept_by = _kept_later(study, decision)
    if kept_by:
        title = decision.meta.get("title")
        who = "you" if kept_by == "owner" else (store.people().get(kept_by) or {}).get("name", kept_by)
        _owner_item(store, "decision-conflict", f"Choose whether “{title}” stands",
                    f"“{title}” stays until you choose: you say it wasn't adopted, but {who} later said to keep it.",
                    "owner", decision.meta["id"])
        return (f"“{title}” stays: {who} said to keep it after the adoption the owner disputes. Ask the owner which "
                "stands.")
    withdraw_decision(store, decision, "owner", "the owner says they didn't adopt it")
    if study and study.meta.get("status") == "adopted" and study.meta.get("decision") == decision.meta["id"]:
        study.meta["status"] = "ready"
        study.meta["decision"] = None
        study.save()
    return ""


def set_aside_disputed(store: Store, ref: str, was: str | None) -> None:
    """The owner says the study wasn't set aside: while it still is, it goes back to how it was (`was`, its status
    then; read stays read unless the owner disputes that too). A decision that setting it aside withdrew stands again,
    unless the owner also disputes its adoption. One that setting it aside kept, after the owner disputed its adoption,
    no longer has anyone's undisputed word: it's withdrawn, and the question of which stands is closed."""
    try:
        doc = find(store, ref)
    except LaeError:
        return
    if doc.meta.get("status") != "aside":
        return
    status = was if was in ("draft", "ready") else "ready"
    if was == "read" and doc.meta.get("read") and not _statement_disputed(store, "study-read", (doc.meta.get("id"),)):
        status = "read"
    linked = doc.meta.get("decision")
    decision = next((d for d in store.decisions if d.meta.get("id") == linked), None) if linked else None
    if decision is not None:
        adoption_disputed = _adoption_disputed(store, doc, decision)
        if decision.meta.get("status") == "withdrawn" and not adoption_disputed:
            _restore_decision(store, decision)
        elif decision.meta.get("status") == "accepted" and adoption_disputed:
            withdraw_decision(store, decision, "owner", "the owner says they didn't adopt it")
            for item in store.inbox:
                if item.meta.get("request") == "decision-conflict" and item.meta.get("ref") == linked \
                        and item.meta.get("status") == "open":
                    inbox_done(store, item.meta["id"])
        if decision.meta.get("status") == "accepted":
            status = "adopted"
        else:
            doc.meta["decision"] = None
    if status != "read":
        doc.meta.pop("read", None)
    doc.meta["status"] = status
    doc.meta.pop("set_aside", None)
    doc.meta.pop("set_aside_by", None)
    doc.save()


def read_disputed(store: Store, ref: str) -> None:
    """The owner says they didn't read the study: it's back in front of them, if it's still marked as read."""
    try:
        doc = find(store, ref)
    except LaeError:
        return
    if doc.meta.get("status") == "read":
        doc.meta["status"] = "ready"
        doc.meta.pop("read", None)
        doc.save()


def ask(store: Store, ref: str, step: int, question: str, said: Said) -> Doc:
    """A person's question on a step. It isn't a statement for the owner to check, so only who asked is recorded."""
    Said(said.by).check(store)
    doc = find(store, ref)
    n = len(doc.blocks("Questions")) + 1
    block = Block(f"Q{n}", question, {"step": str(step), "by": said.by, "at": ids.now_iso(), "answer": ""})
    doc.put_block(block, section="Questions")
    doc.save()
    return doc


def answer(store: Store, ref: str, n: int, text: str) -> Doc:
    doc = find(store, ref)
    block = doc.block(f"Q{n}")
    if not block:
        raise LaeError(f"No question Q{n} in this study.")
    block.fields["answer"] = text
    doc.put_block(block)
    doc.save()
    return doc


# ----- `lae check` -----

# XML namespace names in inline SVG (`xmlns="http://www.w3.org/2000/svg"`, `createElementNS(…)`, in any quotes,
# backticks too): names, never loaded.
NAMESPACES = re.compile(r"https?://www\.w3\.org/(2000/svg|1999/xlink|1999/xhtml|1998/Math/MathML|XML/1998/namespace|"
                        r"2000/xmlns/?)(?=[\"'`\s])", re.I)


def demo_problem(path) -> str | None:
    data = path.read_bytes()
    text = NAMESPACES.sub("", data.decode("utf-8", errors="replace"))
    if len(data) > 1_000_000 or any(x in text for x in ("http://", "https://", "fetch(", "XMLHttpRequest")):
        return "the demonstration must be self-contained, under 1 MB, and load nothing from outside its own file."
    return None


def lint(store: Store) -> tuple[list[str], list[str]]:
    """`lae check`'s study rules: a demonstration that isn't self-contained (an error: the app runs it), unknown
    values, and links that don't resolve, between studies, what they cite and their decisions (warnings)."""
    errors: list[str] = []
    warnings: list[str] = []
    study_ids = {d.meta.get("id") for d in store.studies}
    for doc in store.studies:
        where = store.p.rel(doc.path)
        demo = doc.path.parent / "demo.html"
        problem = demo_problem(demo) if demo.is_file() else None
        if problem:
            errors.append(f"{store.p.rel(demo)}: {problem}")
        for name, allowed in (("status", STATES), ("size", SIZES), ("shape", SHAPES)):
            value = doc.meta.get(name)
            if value is not None and value not in allowed:
                errors.append(f"{where}: unknown {name} `{value}` ({', '.join(allowed)}).")
        warnings += [f"{where}: {p}" for p in reference_problems(store, parse(doc))]
        linked = doc.meta.get("decision")
        if linked and not _exists(store, str(linked)):
            warnings.append(f"{where}: links to the decision {linked}, which isn't in the records.")
    for d in store.decisions:
        learned = str(d.meta.get("learned_from") or "")
        if learned.startswith("study ") and learned[6:].strip() not in study_ids:
            warnings.append(f"{store.p.rel(d.path)}: says it came from the study {learned[6:].strip()}, which isn't in the records.")
    return errors, warnings
