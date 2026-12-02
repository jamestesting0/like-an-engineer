"""Studies (studies.md): the agent's explanation of one technical question, adopted as a decision."""

from __future__ import annotations

from . import ids
from .paths import LaeError
from .records import Block, Doc, new_doc
from .statements import Said
from .store import DECISION_SECTIONS, STUDY_SECTIONS, Store, create_dated


def create(store: Store, question: str, feature: str | None) -> Doc:
    slug = ids.slugify(question, "study")
    path = store.lae / "studies" / slug / "study.md"
    if path.exists():
        raise LaeError(f"A study `{slug}` already exists.")
    meta = {"id": ids.dated("STU"), "kind": "study", "title": question, "status": "draft", "written": ids.now_iso(),
            "feature": store.feature(feature).slug if feature else None, "requirements": [], "depends_on": [],
            "short": "", "decision": None, "demo": False}
    doc = new_doc(path, meta, STUDY_SECTIONS)
    doc.save()
    return doc


def find(store: Store, ref: str) -> Doc:
    for d in store.studies:
        if ref in (d.meta.get("id"), d.path.parent.name):
            return d
    raise LaeError(f"No study `{ref}`.")


def steps(doc: Doc) -> list[Block]:
    return doc.blocks("Walkthrough")


def ready(store: Store, ref: str) -> Doc:
    doc = find(store, ref)
    if not doc.meta.get("short"):
        raise LaeError("Write the short answer (`short:` in the study) before marking it ready.")
    if not steps(doc):
        raise LaeError("Add the walkthrough steps (### Step 1 · … blocks under ## Walkthrough) before marking it ready.")
    for b in doc.blocks("Evidence"):
        if b.get("kind") not in ("checked", "measured", "reasoning", "unknown"):
            raise LaeError(f"Evidence {b.id} needs `kind: checked | measured | reasoning | unknown`.")
        if b.get("kind") == "checked" and not b.get("source"):
            raise LaeError(f"Evidence {b.id} is marked checked but has no source.")
    if (doc.path.parent / "demo.html").is_file():
        text = (doc.path.parent / "demo.html").read_text(encoding="utf-8")
        if len(text.encode()) > 1_000_000 or any(x in text for x in ("http://", "https://", "fetch(", "XMLHttpRequest")):
            raise LaeError("demo.html must be self-contained, under 1 MB, and load nothing from outside its own file.")
        doc.meta["demo"] = True
    doc.meta["status"] = "ready"
    doc.save()
    return doc


def blocking_questions(store: Store, doc: Doc) -> list[str]:
    open_ = []
    for qid in doc.meta.get("depends_on") or []:
        try:
            _d, q = store.find_block(qid)
        except LaeError:
            continue
        if q.get("status") == "open":
            open_.append(qid)
    return open_


def adopt(store: Store, ref: str, said: Said) -> Doc:
    said.check(store)
    doc = find(store, ref)
    waiting = blocking_questions(store, doc)
    if waiting:
        raise LaeError(f"This study depends on {', '.join(waiting)}, which isn't answered yet. A study decides how; "
                       "the answer to that question decides what.")
    decision = create_dated(store, "DEC", "decisions", doc.meta["title"].rstrip("?"),
                            {"kind": "decision", "status": "accepted", "decided_by": said.by, "decided_at": ids.now_iso(),
                             "learned_from": f"study {doc.meta['id']}",
                             "reason": {"origin": "given", "by": said.by, "at": ids.now_iso(), "reviewed_by": None},
                             "summary": doc.meta.get("short", ""), "for_you": "", "features": [doc.meta["feature"]] if doc.meta.get("feature") else [],
                             "parts": [], "sessions": [], "replaces": [], "replaced_by": []}, DECISION_SECTIONS)
    decision.set_section("Why", f"Adopted from the study {doc.meta['id']}: {doc.meta.get('short', '')}")
    decision.save()
    doc.meta["status"] = "adopted"
    doc.meta["decision"] = decision.meta["id"]
    doc.save()
    from .statements import register
    register(store, said, "study-adopt", doc.meta["id"], f"adopted the study: {doc.meta['title']}")
    return decision


def set_aside(store: Store, ref: str, why: str) -> Doc:
    doc = find(store, ref)
    doc.meta["status"] = "aside"
    doc.meta["set_aside"] = why
    doc.save()
    return doc


def ask(store: Store, ref: str, step: int, question: str, said: Said) -> Doc:
    said.check(store)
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
