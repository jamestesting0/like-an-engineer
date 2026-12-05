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


def test_recovery_is_kept_with_the_flow_version_that_was_approved(repo):
    from lae.web.actions import run

    path = write_flow(repo, "Someone orders", "1. [web] Saves the order.\n2. [web] Sends the email.\n")
    body = path.read_text(encoding="utf-8") + "\n## Recovery\n\n### email-pending · Order saved, email pending\n" \
        "- step: 2\n- signal: The shop sees no email.\n- state: The order is saved.\n- next: Check the email queue.\n" \
        "- test: tests/test_order.py:10\n"
    path.write_text(body, encoding="utf-8")
    run(repo.store(), {"action": "approve-flow", "id": "someone-orders"})
    path.write_text(body.replace("Check the email queue.", "Check the mail provider."), encoding="utf-8")
    flow = flow_of(repo, "Someone orders")
    assert flow["recovery"][0]["next"] == "Check the mail provider."
    assert flow["versions"][0]["recovery"] == [
        {"key": "email-pending", "title": "Order saved, email pending", "step": 2, "signal": "The shop sees no email.",
         "state": "The order is saved.", "next": "Check the email queue.", "source": "", "test": "tests/test_order.py:10"},
    ]


def test_hand_written_steps_are_read_however_the_agent_spaced_and_spelled_them():
    from lae.mapping import flow_steps
    steps, branches, unread = flow_steps("- if early → [web] Too soon.\n1. [web] Opens it.\n2.[api]Checks.\n"
                                         "   - If closed -> [web] Shows closed.\n3. Saves.\n- if late → Emails.\n"
                                         "   - otherwise → [web] Carries on.\n")
    assert [(s["c"], s["t"]) for s in steps] == [("web", "Opens it."), ("api", "Checks."), ("", "Saves.")], \
        "a step without a tag is kept, so the numbering on the diagram stays the owner's"
    assert [(b["after"], b["c"], b["label"]) for b in branches] == [(1, "web", "closed"), (2, "", "late"),
                                                                    (2, "web", "otherwise")]
    assert unread == ["- if early → [web] Too soon."], "lines it can't read are named, not lost"


def test_a_branch_can_go_back_to_an_earlier_step_or_say_what_happens_otherwise():
    """Research for the flows rebuild: a step list needs "otherwise" and loops. A loop was written the workflow way
    (`- if … → back to 2`) but read as a branch to an untagged box, and "otherwise" wasn't read at all."""
    from lae.mapping import flow_steps
    _steps, branches, unread = flow_steps("1. [web] Picks a day.\n2. [api] Checks it's open.\n"
                                          "   - if it's closed → back to 1\n   - otherwise → [api] Saves the order.\n"
                                          "   - Otherwise -> back to step 1.\n")
    assert [(b["label"], b["c"], b["back"]) for b in branches] == [("it's closed", "", 1), ("otherwise", "api", None),
                                                                   ("otherwise", "", 1)]
    assert unread == []


def test_a_parts_connections_and_key_files_are_read_in_every_form_agents_write_them(tmp_path):
    from lae.mapping import connections, key_files
    from lae.records import parse
    page = tmp_path / "part.md"
    page.write_text("---\nid: order-server\ndepends_on:\n- database\n- {id: email-sender, label: sends emails through}\n---\n"
                    "## Key files\n- `shop/orders.py` — takes an order and checks the slot\n- shop/templates/ – the order pages\n"
                    "shop/app.py: starts the server\nshop/old-api.py - the retired endpoints\n"
                    "- `rates/holiday rate.py` — holiday prices\n", encoding="utf-8")
    doc = parse(page, page.read_text(encoding="utf-8"))
    assert connections(doc) == [("database", None), ("email-sender", "sends emails through")]
    assert key_files(doc) == [("shop/orders.py", "takes an order and checks the slot"), ("shop/templates/", "the order pages"),
                              ("shop/app.py", "starts the server"), ("shop/old-api.py", "the retired endpoints"),
                              ("rates/holiday rate.py", "holiday prices")]  # in backticks, a path may have a space
    # Pages written before roles were asked for list paths on one line.
    page.write_text("---\nid: checkout\n---\n## Key files\nshop/checkout/cards/, shop/basket/AGENTS.md\n", encoding="utf-8")
    assert key_files(parse(page, page.read_text(encoding="utf-8"))) == [("shop/checkout/cards/", ""), ("shop/basket/AGENTS.md", "")]


@pytest.mark.parametrize("step, text, tech", [
    ("`save_order` (src/orders/saving.py) checks the pickup day.", "`save_order` checks the pickup day.", ["src/orders/saving.py"]),
    ("Saves (to the database (SQLite)) the order.", "Saves (to the database (SQLite)) the order.", []),
])
def test_a_step_reads_whole_with_a_file_path_aside_as_its_technical_detail(repo, step, text, tech):
    """The diagram cut every aside and the code marks; the step list keeps the sentence whole and moves only a file
    path out of it."""
    write_flow(repo, "Someone orders", f"1. [order-page] {step}\n")
    s = flow_of(repo, "Someone orders")["steps"][0]
    assert (s["text"], s["tech"]) == (text, tech)


def test_every_tag_gets_a_lane_even_when_parts_leaves_it_out(repo):
    """A tag missing from `parts:` used to be drawn above the diagram, out of sight."""
    write_flow(repo, "Someone orders", "1. [order-page] Picks a cake.\n   - if closed → [notice] Says so.\n2. Saves it.\n",
               parts=["order-page"])
    flow = flow_of(repo, "Someone orders")
    assert flow["lanes"] == ["order-page", "notice", ""]
    assert flow["branches"][0]["c"] == "notice" and [s["c"] for s in flow["steps"]] == ["order-page", ""]


def test_parts_written_without_brackets_are_still_a_list(repo):
    write_flow(repo, "Someone orders", "1. [order-page] Picks a cake.\n")
    path = repo.root / ".lae/map/flows/someone-orders.md"
    path.write_text(path.read_text(encoding="utf-8").replace("parts: []", "parts: order-page, kitchen"), encoding="utf-8")
    assert flow_of(repo, "Someone orders")["lanes"] == ["order-page", "kitchen"], "not one row per letter"


def test_an_older_version_is_drawn_from_what_was_approved(repo):
    write_flow(repo, "Someone orders", "1. [order-page] Picks a cake.\n2. [order-page] Pays.\n", parts=["kitchen", "order-page"])
    repo.lae("freeze", "someone-orders", "flow", "--by", "owner", *SESSION)
    path = repo.root / ".lae/map/flows/someone-orders.md"
    path.write_text(path.read_text(encoding="utf-8").replace("2. [order-page] Pays.\n",
                                                             "2. [order-page] Picks a day.\n3. [order-page] Pays.\n"), encoding="utf-8")
    path.write_text(path.read_text(encoding="utf-8").replace("parts: [kitchen, order-page]", "parts: [order-page]"), encoding="utf-8")
    flow = flow_of(repo, "Someone orders")
    assert [s["t"] for s in flow["versions"][0]["steps"]] == ["Picks a cake.", "Pays."]
    assert flow["versions"][0]["lanes"] == ["kitchen", "order-page"], "its rows as approved, unused ones included"
    assert [s.get("added") for s in flow["steps"]] == [None, 2, None], "only the new step is marked new in the draft"


def test_a_feature_key_is_read_as_its_feature_and_fix_writes_the_folder_name(repo):
    """The adoption trial wrote `features: [RS]`; the decision page then crashed looking the key up as a feature. A
    key now names its feature (`lae new feature --key` gives keys), and `lae check --fix` still writes folder names."""
    from lae.web.state import build
    out = json.loads(repo.lae("new", "decision", "Use a file for orders", "--reason", "unknown", "--json"))
    path = repo.store().find_doc(out["id"]).path
    path.write_text(path.read_text(encoding="utf-8").replace("features: []", "features: [ORD]"), encoding="utf-8")
    assert next(d for d in build(repo.store())["decisions"] if d["id"] == out["id"])["feature"] == "order-a-cake"
    assert "features:" not in repo.lae("check")
    repo.lae("check", "--fix")
    assert repo.store().find_doc(out["id"]).meta["features"] == ["order-a-cake"]
    assert "0 error(s)" in repo.lae("check")


@pytest.mark.parametrize("line, ok", [("features: order-a-cake", True), ("features: [~]", True), ("features: [7]", False),
                                      ("features: [[ORD]]", False), ("features: [{slug: order-a-cake}]", False), ("features: {ORD: 1}", False)])
def test_check_reads_any_features_value_without_crashing(repo, line, ok):
    """A single name written without brackets is one name, not a list of letters; an empty or odd entry is reported."""
    out = json.loads(repo.lae("new", "decision", "Use a file for orders", "--reason", "unknown", "--json"))
    path = repo.store().find_doc(out["id"]).path
    path.write_text(path.read_text(encoding="utf-8").replace("features: []", line), encoding="utf-8")
    text = repo.lae("check", ok=ok)
    assert ok or "takes a list of feature folder names" in text
    from lae.web.state import build
    build(repo.store())  # the page's data still builds
    repo.lae("check", "--fix", ok=ok)  # and --fix doesn't crash; what it can't repair stays reported


def test_check_fix_rewrites_a_single_key_it_reported(repo):
    out = json.loads(repo.lae("new", "decision", "Use a file for orders", "--reason", "unknown", "--json"))
    path = repo.store().find_doc(out["id"]).path
    path.write_text(path.read_text(encoding="utf-8").replace("features: []", "features: ORD"), encoding="utf-8")
    repo.lae("check", "--fix")
    assert repo.store().find_doc(out["id"]).meta["features"] == ["order-a-cake"]


def test_a_study_highlights_the_flow_step_its_picture_names(repo):
    """The walkthrough used to highlight box i for walkthrough step i, whatever the picture said."""
    from lae.web.state import build
    write_flow(repo, "Someone orders", "1. [web] Picks.\n2. [web] Checks.\n3. [web] Saves.\n")
    out = json.loads(repo.lae("new", "study", "How do orders arrive?", "--size", "standard", "--shape", "explain", "--json"))
    path = __import__("pathlib").Path(out["path"])
    path.write_text(path.read_text(encoding="utf-8").replace("## Walkthrough\n", "## Walkthrough\n"
                    "### Step 1 · Saved\n- picture: Flow someone-orders@v1  Step 3\nSaved.\n\n"
                    "### Step 2 · Parts\n- picture: parts web\nThe parts.\n\n"
                    "### Step 3 · Too far\n- picture: flow someone-orders step 9\nNo such step.\n"), encoding="utf-8")
    study = next(s for s in build(repo.store())["studies"] if s["question"] == "How do orders arrive?")
    assert study["flow"]["id"] == "someone-orders"
    assert [(s["flowId"], s["flowStep"]) for s in study["steps"]] == [("someone-orders", 2), (None, None), ("someone-orders", None)]


@pytest.mark.parametrize("paragraph, what", [
    ("Not checked: the email on a phone.", "the email on a phone"), ("**Not checked:** phones", "phones"),
    ("Wasn't checked yet: payments.", "payments"), ("Didn't check the PDF.", "the PDF"), ("Not checked.", ""),
])
def test_what_was_not_checked_is_found_however_the_agent_opened_it(repo, paragraph, what):
    from conftest import new_log
    from lae.web.state import build
    log = new_log(repo, "Order page")
    path = next((repo.root / ".lae/log").rglob(f"{log}*.md"))
    path.write_text(path.read_text(encoding="utf-8").replace("## How it was checked\n", f"## How it was checked\n{paragraph}\n"),
                    encoding="utf-8")
    entry = next(e for e in build(repo.store())["log"] if e["id"] == log)
    assert entry["notChecked"] == paragraph and entry["notCheckedWhat"] == what


def test_records_no_reader_expected_show_a_notice_instead_of_old_data(repo, monkeypatch):
    from lae.web import state
    monkeypatch.setattr(state, "build", lambda store: {}["missing"])
    assert "didn't expect (KeyError" in state.safe_build(repo.store())["fatal"]


def test_check_names_what_a_flow_diagram_cannot_show(repo):
    repo.lae("new", "part", "Order page")
    write_flow(repo, "Someone orders", "1. [order-page] Picks a cake.\n   - if closed → Says so.\n   - if sold out → [order-page] Says so.\n"
               "2. Saves it.\n   - if the day is full → back to 1\n   - if it's a mistake → back to 4\n"
               "3. [kitchen] Bakes it.\n")
    write_flow(repo, "Lena packs the orders", "1. Opens the list.\n", procedure=True)
    write_flow(repo, "Someone cancels", "")
    out = repo.lae("check")
    assert "step 2 has no [part] tag" in out
    assert "the branch after step 1 has no [part] tag" in out
    assert "branch shows only in the flow's file" not in out and "branches show" not in out, "every branch is shown"
    assert "the branch after step 2 has no" not in out, "a loop back to an earlier step needs no tag"
    assert "the branch after step 2 goes back to step 4, which isn't an earlier step" in out
    assert "kitchen is not a part" in out
    assert "step 1 has no [person or tool] tag" in out, "a procedure's steps name people and tools"
    assert "someone-cancels.md: has no steps yet" in out
