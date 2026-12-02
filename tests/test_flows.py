"""Flows (model.md §11): what the diagram is drawn from, and what `lae check` says about flows it can't draw well.

Every case here came from flows an agent wrote while adopting a real project, or from the review of that trial.
"""

import json

import pytest

from conftest import SESSION


def write_flow(repo, title, steps, *, parts=None, procedure=False):
    from lae.ids import slugify
    repo.lae("new", "flow", title, *(["--procedure"] if procedure else []))
    path = repo.root / ".lae/map/flows" / f"{slugify(title)}.md"
    text = path.read_text(encoding="utf-8").replace("## Steps\n", "## Steps\n" + steps)
    if parts is not None:
        text = text.replace("parts: []", f"parts: [{', '.join(parts)}]")
    path.write_text(text, encoding="utf-8")
    return path


def flow_of(repo, title):
    from lae.web.state import build
    return next(f for f in build(repo.store())["flows"] if f["title"] == title)


def test_hand_written_steps_are_read_however_the_agent_spaced_and_spelled_them():
    from lae.mapping import flow_steps
    steps, branches = flow_steps("1. [web] Opens it.\n2. [api]Checks.\n   - If closed -> [web] Shows closed.\n3. Saves.\n"
                                 "- if late → Emails.\n")
    assert [(s["c"], s["t"]) for s in steps] == [("web", "Opens it."), ("api", "Checks."), ("", "Saves.")], \
        "a step without a tag is kept, so the numbering on the diagram stays the owner's"
    assert [(b["after"], b["c"], b["label"]) for b in branches] == [(1, "web", "closed"), (2, "", "late")]


@pytest.mark.parametrize("step, label", [
    ("`record_match` (src/results/recording.py) reads the stars.", "record_match reads the stars"),
    ("Checks e.g. the pickup date.", "Checks e.g. the pickup date"),
    ("Saves (to the database (SQLite)) the order.", "Saves the order"),
    ("Ships version 1.5.", "Ships version 1.5"),
    ("Loads...", "Loads..."),
])
def test_a_box_shows_the_step_without_code_marks_or_asides(step, label):
    from lae.web.state import box_label
    assert box_label(step) == label


def test_every_tag_gets_a_lane_even_when_parts_leaves_it_out(repo):
    """A tag missing from `parts:` used to be drawn above the diagram, out of sight."""
    write_flow(repo, "Someone orders", "1. [order-page] Picks a cake.\n   - if closed → [notice] Says so.\n2. Saves it.\n",
               parts=["order-page"])
    flow = flow_of(repo, "Someone orders")
    assert flow["lanes"] == ["order-page", "notice", ""]
    assert flow["branch"]["c"] == "notice" and [s["c"] for s in flow["steps"]] == ["order-page", ""]


def test_an_older_version_is_drawn_from_what_was_approved(repo):
    write_flow(repo, "Someone orders", "1. [order-page] Picks a cake.\n2. [order-page] Pays.\n")
    repo.lae("freeze", "someone-orders", "flow", "--by", "owner", *SESSION)
    path = repo.root / ".lae/map/flows/someone-orders.md"
    path.write_text(path.read_text(encoding="utf-8").replace("2. [order-page] Pays.\n",
                                                             "2. [order-page] Picks a day.\n3. [order-page] Pays.\n"), encoding="utf-8")
    flow = flow_of(repo, "Someone orders")
    assert [s["t"] for s in flow["versions"][0]["steps"]] == ["Picks a cake.", "Pays."]
    assert [s.get("added") for s in flow["steps"]] == [None, 2, None], "only the new step is marked new in the draft"


def test_a_feature_key_where_a_folder_name_belongs_is_reported_fixed_and_never_breaks_the_page(repo):
    """The adoption trial wrote `features: [RS]`; the decision page then crashed looking the key up as a feature."""
    from lae.web.state import build
    out = json.loads(repo.lae("new", "decision", "Use a file for orders", "--reason", "unknown", "--json"))
    path = repo.store().find_doc(out["id"]).path
    path.write_text(path.read_text(encoding="utf-8").replace("features: []", "features: [ORD]"), encoding="utf-8")
    assert next(d for d in build(repo.store())["decisions"] if d["id"] == out["id"])["feature"] is None
    assert "ORD → order-a-cake" in repo.lae("check", ok=False)
    repo.lae("check", "--fix")
    assert repo.store().find_doc(out["id"]).meta["features"] == ["order-a-cake"]
    assert "0 error(s)" in repo.lae("check")


@pytest.mark.parametrize("line, ok", [("features: order-a-cake", True), ("features: [~]", False), ("features: [7]", False)])
def test_check_reads_any_features_value_without_crashing(repo, line, ok):
    """A single name written without brackets is one name, not a list of letters; an empty or odd entry is reported."""
    out = json.loads(repo.lae("new", "decision", "Use a file for orders", "--reason", "unknown", "--json"))
    path = repo.store().find_doc(out["id"]).path
    path.write_text(path.read_text(encoding="utf-8").replace("features: []", line), encoding="utf-8")
    text = repo.lae("check", ok=ok)
    assert ok or "takes a list of feature folder names" in text


def test_check_names_what_a_flow_diagram_cannot_show(repo):
    repo.lae("new", "part", "Order page")
    write_flow(repo, "Someone orders", "1. [order-page] Picks a cake.\n   - if closed → Says so.\n   - if sold out → [order-page] Says so.\n"
               "2. Saves it.\n3. [kitchen] Bakes it.\n")
    write_flow(repo, "Lena packs the orders", "1. Opens the list.\n", procedure=True)
    write_flow(repo, "Someone cancels", "")
    out = repo.lae("check")
    assert "step 2 has no [part] tag" in out
    assert "the branch after step 1 has no [part] tag" in out
    assert "the diagram draws one branch per flow" in out
    assert "kitchen is not a part" in out
    assert "step 1 has no [person or tool] tag" in out, "a procedure's steps name people and tools"
    assert "someone-cancels.md: has no steps yet" in out
