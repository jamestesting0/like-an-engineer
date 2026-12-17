"""The project's records, loaded from `.lae/` (model.md §1–§3), and creation of new ones."""

from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import yaml

from . import ids
from .paths import LaeError, Project
from .records import Block, Doc, frontmatter, load, new_doc, save_cache, use_cache


def listed(value) -> list[str]:
    """A frontmatter list as the agent may have written it: `[a, b]`, a single `a`, or `a, b` without brackets.
    Odd entries (a nested list, a mapping) come back as text, so `lae check` can name them instead of crashing."""
    if value is None:
        return []
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    items = value if isinstance(value, list) else [value]
    return [item if isinstance(item, str) else str(item) for item in items if item is not None]

DEFAULT_SETTINGS = {
    "schema": 1,
    "workflow": {"checkpoints": "auto", "push": False, "plan_for": "medium", "guard_git": True},
    "recording": {"mode": "assisted", "digest_max_chars": 2500},
    # The Stop hook's plain-words check on each reply (plain.py); false for an owner who reads code.
    "chat": {"plain_words": True},
    "staleness": {
        "global_paths": ["**/*.lock", "pyproject.toml", "package.json", "**/migrations/**", "**/settings.*"],
        "confirm_max_age_days": 180,
    },
    "places": [],
    "digest": {"rules": "project"},
    "history": {"keep_in_feature": 20},
    "playbook": {"auto_update": "none", "max_root_chars": 12000},
    "limits": {"large_file_mb": 10, "evidence_keep_days": 90},
    "map": {"ignore": ["**/*.lock", "dist/**", "node_modules/**", ".lae/**"]},
    "privacy": {"raw_sources": "local"},
    "canonical": [],
}

# An existing settings file without this marker keeps the setup and hook defaults it was created with.
RECORDS_MODE = "records"


def new_settings() -> dict:
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    settings["workspace_mode"] = RECORDS_MODE
    settings["workflow"].update(checkpoints="ask", plan_for="off", guard_git=False, guard_records=True)
    settings["chat"]["plain_words"] = False
    return settings


FEATURE_SECTIONS = ["Why", "How people will use it", "What it should do", "Not included", "Open questions", "Change log"]
PLAN_SECTIONS = ["In short", "What will change for users", "Goals", "Cost", "Approach", "Steps",
                 "Decisions in this plan", "Risks", "Open questions", "Change log"]
LOG_SECTIONS = ["What changed", "Try it yourself", "How it was checked", "Technical details", "Problems and follow-ups"]
INCIDENT_SECTIONS = ["What happened", "Who was affected and for how long", "Why it happened", "Evidence for the cause",
                     "What we did", "How it was checked", "How we'll stop it happening again", "Problems and follow-ups"]
DECISION_SECTIONS = ["Why", "Options we considered", "What it means later", "Revisit if", "Technical details"]
SOURCE_SECTIONS = ["Summary", "What was said", "Requirements from this", "Questions raised"]
PART_SECTIONS = ["What it does", "What people can do here", "How it works", "Key files", "Watch out for"]
FLOW_SECTIONS = ["Steps", "Notes"]
STUDY_SECTIONS = ["Criteria", "Options", "Walkthrough", "What changes", "Evidence", "Questions"]
PROJECT_SECTIONS = ["In one sentence", "Who it's for", "What success looks like", "Must-haves and limits", "Not doing",
                    "What it needs to run", "How to run it", "Going live", "If something breaks", "Accounts and costs", "Words we use",
                    "Standing preferences and house rules"]
LOG_TYPES = {"feature", "quality-of-life", "bug-fix", "performance", "refactor", "migration", "research", "experiment",
             "incident", "security", "operations", "docs-and-tests", "data-ml", "release", "undo"}
OUTCOMES = {"in-progress", "done", "partial", "abandoned", "inconclusive", "no-code-change"}
STAGES = {"idea", "defining", "agreed", "planned", "building", "paused", "dropped", "done"}
CHANNELS = {"app", "chat", "email", "call", "message", "in-person"}


def is_client(person: dict) -> bool:
    """Whether a person in project.md is the client. Agents write the role in their own words ("client (owner of
    Corner Bakery)"), and an exact match missed it in both Gate B S0 runs: the client's questions read as the owner's."""
    return bool(re.match(r"\s*client\b", str(person.get("role") or ""), re.IGNORECASE))


def merge_defaults(defaults: dict, actual: dict) -> dict:
    out = copy.deepcopy(defaults)
    for key, value in (actual or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = merge_defaults(out[key], value)
        else:
            out[key] = value
    return out


@dataclass
class Feature:
    doc: Doc

    @property
    def slug(self) -> str:
        return self.doc.path.parent.name

    @property
    def key(self) -> str:
        return self.doc.meta["key"]

    @property
    def title(self) -> str:
        return self.doc.meta.get("title", self.slug)

    @property
    def stage(self) -> str:
        return self.doc.meta.get("stage", "idea")

    @property
    def folder(self) -> Path:
        return self.doc.path.parent

    def reqs(self) -> list[Block]:
        return self.doc.blocks("What it should do")

    def questions(self) -> list[Block]:
        return self.doc.blocks("Open questions")

    def plan(self) -> Doc | None:
        path = self.folder / "plan.md"
        return load(path) if path.is_file() else None

    def versions(self, kind: str) -> list[Doc]:
        return sorted((load(p) for p in (self.folder / "versions").glob(f"{kind}-v*.md")),
                      key=lambda d: d.meta["version"])


class Store:
    """Everything in `.lae/`, read on demand. Cheap enough to build per command."""

    def __init__(self, proj: Project):
        self.p = proj.require()
        self.lae = proj.lae
        use_cache(self.p.local / "records.json")

    # ----- settings and project -----
    @cached_property
    def settings(self) -> dict:
        raw = frontmatter((self.lae / "lae.yaml").read_text(encoding="utf-8")) or {}
        if raw.get("schema", 1) > DEFAULT_SETTINGS["schema"]:
            raise LaeError("This project was updated by a newer LAE. Update LAE on this computer to make changes "
                           "(`uv tool upgrade like-an-engineer`).")
        return merge_defaults(DEFAULT_SETTINGS, raw)

    def save_settings(self, settings: dict) -> None:
        (self.lae / "lae.yaml").write_text(yaml.safe_dump(settings, sort_keys=False, allow_unicode=True), encoding="utf-8")
        self.__dict__.pop("settings", None)

    @cached_property
    def project_doc(self) -> Doc:
        return load(self.lae / "project.md")

    def people(self) -> dict[str, dict]:
        return {p["id"]: p for p in self.project_doc.meta.get("people", []) or []}

    def prefs(self) -> list[Block]:
        return [b for b in self.project_doc.blocks("Standing preferences") if b.id.startswith(("PREF-", "RULE-"))]

    # ----- collections -----
    @cached_property
    def features(self) -> list[Feature]:
        return [Feature(load(p)) for p in sorted((self.lae / "features").glob("*/feature.md"))]

    def feature(self, ref: str) -> Feature:
        for f in self.features:
            if ref in (f.slug, f.key):
                return f
        raise LaeError(f"No feature `{ref}`. `lae list features` shows them.")

    def feature_of(self, item_id: str) -> Feature | None:
        parts = ids.split_keyed(item_id)
        if not parts:
            return None
        return next((f for f in self.features if f.key == parts[0]), None)

    def system_plans(self) -> list[Doc]:
        return [load(p) for p in sorted((self.lae / "plans").glob("*/plan.md"))]

    def plans(self) -> list[Doc]:
        feature_plans = [f.plan() for f in self.features]
        return [d for d in feature_plans if d] + self.system_plans()

    def plan(self, key: str) -> Doc:
        for d in self.plans():
            if d.meta.get("key") == key:
                return d
        raise LaeError(f"No plan with key `{key}`.")

    def _docs(self, pattern: str) -> list[Doc]:
        docs = [load(p) for p in sorted(self.lae.glob(pattern))]
        save_cache()
        return docs

    @cached_property
    def decisions(self) -> list[Doc]:
        return self._docs("decisions/DEC-*.md")

    @cached_property
    def log(self) -> list[Doc]:
        return sorted(self._docs("log/**/LOG-*.md"), key=lambda d: str(d.meta.get("started", "")), reverse=True)

    @cached_property
    def sources(self) -> list[Doc]:
        return self._docs("sources/SRC-*.md")

    @cached_property
    def receipts(self) -> list[dict]:
        out = []
        for path in sorted(self.lae.glob("evidence/**/EV-*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            data["_path"] = path
            out.append(data)
        return out

    @cached_property
    def parts(self) -> list[Doc]:
        return self._docs("map/parts/*.md")

    @cached_property
    def flows(self) -> list[Doc]:
        return self._docs("map/flows/*.md")

    @cached_property
    def studies(self) -> list[Doc]:
        return self._docs("studies/*/study.md")

    @cached_property
    def inbox(self) -> list[Doc]:
        return self._docs("inbox/IN-*.md")

    @cached_property
    def reports(self) -> list[Doc]:
        # By time, not by text: a report written with another UTC offset must still sort where it belongs. One kept
        # without its `sent` date (hand-written; `lae check` reports it) goes last, by file name, which starts with a date.
        def newest(d: Doc) -> tuple:
            sent = d.meta.get("sent")
            return (bool(sent), ids.parse_time(str(sent)) if sent else None, d.path.name)
        return sorted(self._docs("reports/REP-*.md"), key=newest, reverse=True)

    def adoption(self) -> Doc | None:
        path = self.lae / "adoption.md"
        return load(path) if path.is_file() else None

    # ----- lookup -----
    def find_doc(self, item_id: str) -> Doc:
        prefix = item_id.split("-")[0]
        pool = {"DEC": self.decisions, "LOG": self.log, "SRC": self.sources, "STU": self.studies,
                "IN": self.inbox, "REP": self.reports}.get(prefix)
        if pool is not None:
            for d in pool:
                if d.meta.get("id") == item_id:
                    return d
        raise LaeError(f"No record `{item_id}`.")

    def find_block(self, item_id: str) -> tuple[Doc, Block]:
        """Requirements, questions, steps, goals, preferences, rules, learned items and health findings."""
        if item_id.startswith(("PREF-", "RULE-")):
            b = self.project_doc.block(item_id)
            if b:
                return self.project_doc, b
        if item_id.startswith(("LEARN-", "HEALTH-")):
            doc = self.adoption()
            if doc and doc.block(item_id):
                return doc, doc.block(item_id)
        parts = ids.split_keyed(item_id)
        if parts:
            feature = self.feature_of(item_id)
            if feature and parts[1] in ("", "Q"):
                b = feature.doc.block(item_id)
                if b:
                    return feature.doc, b
            for plan in self.plans():
                if plan.meta.get("key") == parts[0] and plan.block(item_id):
                    return plan, plan.block(item_id)
        raise LaeError(f"No `{item_id}` in the records.")

    def all_reqs(self) -> list[tuple[Feature, Block]]:
        return [(f, b) for f in self.features for b in f.reqs()]

    def receipt(self, ev_id: str) -> dict | None:
        return next((r for r in self.receipts if r["id"] == ev_id), None)

    # ----- numbering -----
    def next_id(self, key: str, kind: str = "") -> str:
        """The next free number for a key: requirements, or Q (questions), S (steps), G (goals)."""
        used = set()
        # Approved plan versions too: a new plan for a change must not reuse an earlier plan's step numbers.
        docs = [f.doc for f in self.features if f.key == key] + [d for d in self.plans() if d.meta.get("key") == key] + \
            [v for f in self.features if f.key == key for v in f.versions("plan")]
        for doc in docs:
            for b in doc.blocks():
                parts = ids.split_keyed(b.id)
                if parts and parts[0] == key and parts[1] == kind:
                    used.add(parts[2])
        n = 1
        while n in used:
            n += 1
        return f"{key}-{kind}{n}"

    def next_numbered(self, prefix: str, doc: Doc) -> str:
        used = {int(b.id.split("-")[1]) for b in doc.blocks() if b.id.startswith(prefix + "-") and b.id.split("-")[1].isdigit()}
        n = 1
        while n in used:
            n += 1
        return f"{prefix}-{n}"


# ----- creating records -----

def create_feature(store: Store, name: str, key: str, summary: str = "", stage: str = "defining", source: str = "",
                   *, idea_receipt: tuple[str, str] | None = None) -> Feature:
    if not ids.KEY.match(key):
        raise LaeError("A feature key is 2–4 capital letters, such as BK.")
    if any(f.key == key for f in store.features) or any(d.meta.get("key") == key for d in store.system_plans()):
        raise LaeError(f"The key {key} is already used.")
    slug = ids.slugify(name, key.lower())
    folder = store.lae / "features" / slug
    if folder.exists():
        raise LaeError(f"A feature folder `{slug}` already exists.")
    meta = {"kind": "feature", "key": key, "title": name, "summary": summary, "stage": stage, "priority": "must",
            "for": [], "parts": [], "sources": [], "created": ids.now_iso()}
    if source:
        meta["origin"] = source
    if idea_receipt:
        # Keep the originating request with the first feature write, never in a later write that can be interrupted.
        meta["idea_submission"], meta["idea_submission_hash"] = idea_receipt
    doc = new_doc(folder / "feature.md", meta, FEATURE_SECTIONS)
    doc.save()
    store.__dict__.pop("features", None)
    return Feature(doc)


def create_dated(store: Store, prefix: str, folder: str, title: str, meta: dict, sections: list[str], monthly: bool = False) -> Doc:
    item_id = ids.dated(prefix)
    sub = store.lae / folder
    if monthly:
        sub = sub / f"20{item_id.split('-')[1][:2]}-{item_id.split('-')[1][2:4]}"
    path = sub / f"{item_id}-{ids.slugify(title)}.md"
    doc = new_doc(path, {"id": item_id, **meta, "title": title}, sections)
    doc.save()
    for name in ("decisions", "log", "sources", "studies", "inbox", "reports"):
        store.__dict__.pop(name, None)
    return doc
