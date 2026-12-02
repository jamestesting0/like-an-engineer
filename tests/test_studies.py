"""Studies (studies.md): the rules `lae study ready` checks per shape, adoption (once, only when ready, bound to what
the owner saw and to the answers it waited on), reading, setting aside, disputes, older studies, and `lae check`."""

import json
from datetime import date, timedelta
from pathlib import Path

import pytest
import yaml

from conftest import SESSION

TODAY = date.today().isoformat()
QUESTION = "Which payment provider should the shop use?"
SLUG = "which-payment-provider-should-the-shop-use"

CHOICE = {
    "requirements": ["ORD-1"], "short": "Use Stripe: no monthly fee, and customers can pay by card.", "strength": "clear",
    "confidence": "moderate", "confidence_why": "Fees are from the pricing page; the order volume is an estimate.",
    "give_up": "A fee of 1.5 % on every order.", "undo": "work", "undo_how": "A new account and a day on the payment page.",
    "revisit_if": ["Monthly card fees pass €40."], "decided_by_criterion": "C1",
    "against": "Payouts take 7 days at first.", "reach": "web", "not_researched": "Bank transfer."}
CRITERIA = """### C1 · Customers can pay by card
- source: ORD-1
- must: yes
### C2 · Fits the €20 a month budget
- source: brief Must-haves and limits
- must: yes
### C3 · Little work for the owner
- source: agent
"""
OPTIONS = """### O1 · Stripe
- recommended: yes
- get: Cards on the order page.
- money: About €9 a month at 40 orders.
- time: About a day.
- effort: You open an account once.
- risk: The first payouts take 7 days.
- undo: Takes work: a new account.
- evidence:
    - E1
### O2 · Keep cash on pickup
- baseline: yes
- get: Nothing changes.
- money: None.
- time: None.
- effort: None.
- risk: Some customers won't order.
- undo: Easy.
### O3 · A card reader in the shop
- get: Cards, but only at pickup.
- money: €30 once, plus 1.4 % per order.
- time: A week for the reader to arrive.
- effort: You take payments at the till.
- risk: Orders still aren't paid ahead.
- undo: Easy: put the reader away.
### O4 · PayPal only
- ruled_out: Fails C1: customers need a PayPal account.
"""
STEPS = """### Step 1 · The customer pays
- picture: flow someone-orders step 2
The customer pays on the order page.
### Step 2 · The payment is confirmed
The shop hears that the payment went through.

A webhook marks the order paid.
### Step 3 · The money arrives
The money reaches the bank a week later.
"""
EVIDENCE = f"""### E1 · Stripe's fees for European cards
- kind: docs
- source: https://stripe.com/en-de/pricing#pricing-details
- checked_on: {TODAY}
- volatile: yes
### E2 · Customers prefer to pay ahead
- kind: reasoning
"""
EXPLAIN = {"requirements": ["ORD-2"], "short": "Each order is saved, then emailed to the bakery.", "reach": "none",
           "not_researched": "How the email service retries."}


def parts(shape: str = "choice") -> dict:
    if shape == "explain":
        return {"meta": dict(EXPLAIN), "Walkthrough": STEPS,
                "Evidence": f"### E1 · How orders are saved\n- kind: docs\n- source: README.md\n- checked_on: {TODAY}\n"}
    return {"meta": dict(CHOICE), "Criteria": CRITERIA, "Options": OPTIONS, "Walkthrough": STEPS, "Evidence": EVIDENCE}


def write_study(repo, s: dict, shape: str = "choice", question: str = QUESTION) -> Path:
    """A study as the agent writes it: created by `lae new study`, then filled in by hand. A meta value of None
    removes the field."""
    out = json.loads(repo.lae("new", "study", question, "--size", "standard", "--shape", shape, "--json"))
    path = Path(out["path"])
    _, front, _ = path.read_text(encoding="utf-8").split("---\n", 2)
    meta = {**yaml.safe_load(front), **s["meta"]}
    body = "".join(f"## {name}\n{s.get(name, '')}\n" for name in ("Criteria", "Options", "Walkthrough", "What changes", "Evidence", "Questions")
                   if name in s or name in ("What changes", "Questions"))
    path.write_text("---\n" + yaml.safe_dump({k: v for k, v in meta.items() if v is not None}, sort_keys=False, allow_unicode=True)
                    + "---\n" + body, encoding="utf-8")
    return path


def edit(path: Path, **meta) -> None:
    _, front, body = path.read_text(encoding="utf-8").split("---\n", 2)
    data = {**yaml.safe_load(front), **meta}
    path.write_text("---\n" + yaml.safe_dump({k: v for k, v in data.items() if v is not None}, sort_keys=False, allow_unicode=True)
                    + "---\n" + body, encoding="utf-8")


def with_budget(repo) -> None:
    """The budget in the brief, which criterion C2 cites."""
    brief = repo.root / ".lae/project.md"
    brief.write_text(brief.read_text(encoding="utf-8").replace("## Must-haves and limits\n", "## Must-haves and limits\nAt most €20 a month.\n"),
                     encoding="utf-8")


def ready_study(repo) -> None:
    """A complete choice study, put in front of the owner (also used by test_git.py)."""
    with_budget(repo)
    write_study(repo, parts())
    ready(repo)


@pytest.fixture
def shop(repo):
    """The fixture project, with the budget in the brief and a question for depends_on."""
    with_budget(repo)
    feature = repo.root / ".lae/features/order-a-cake/feature.md"
    feature.write_text(feature.read_text(encoding="utf-8").replace("## Open questions\n", "## Open questions\n"
                       "### ORD-Q1 · Do customers want to pay ahead?\n- for: owner\n- status: open\n- options:\n    - Yes | recommended\n"),
                       encoding="utf-8")
    return repo


def ready(repo, ok: bool = True) -> str:
    return repo.lae("study", "ready", SLUG, ok=ok)


def adopt(repo, *extra: str, ok: bool = True) -> str:
    return repo.lae("study", "adopt", SLUG, *extra, "--by", "owner", *SESSION, ok=ok)


def study_doc(repo):
    from lae.studies import find
    return find(repo.store(), SLUG)


def decisions(repo) -> list:
    return [d for d in repo.store().decisions if str(d.meta.get("learned_from")).startswith("study ")]


# ----- ready, per shape -----

def waiting_on_priority() -> dict:
    s = parts()
    s["meta"].update(strength="depends", turns_on="whether paying at pickup matters to your customers",
                     waiting="Your answer on whether paying at pickup matters.",
                     short="Stripe if customers pay ahead, a card reader if they pay at pickup; we need your priority.")
    s["Options"] = s["Options"].replace("- recommended: yes\n", "")
    del s["Walkthrough"]
    return s


def waiting_every_option_fails() -> dict:
    s = parts()
    s["meta"]["waiting"] = "Every option fails the budget; we recommend raising it to €30 a month or waiting."
    s["meta"]["short"] = "No option fits the €20 budget, so we recommend raising it to €30 a month."
    s["Options"] = ("### O1 · Stripe\n- ruled_out: Fails C2: over budget.\n### O2 · Keep cash on pickup\n- baseline: yes\n"
                    "- ruled_out: Fails C1: no cards.\n")
    del s["Walkthrough"]
    return s


@pytest.mark.parametrize("shape, build", [
    ("choice", lambda: parts()), ("method", lambda: parts()), ("rewrite", lambda: parts()),
    ("explain", lambda: parts("explain")), ("choice", waiting_on_priority), ("choice", waiting_every_option_fails),
], ids=["choice", "method", "rewrite", "explain", "waiting-on-a-priority", "waiting-every-option-fails-a-must"])
def test_a_complete_study_of_each_shape_is_ready(shop, shape, build):
    """The rules are per shape: an explain study has no options; a waiting choice has no recommendation yet. Fails
    if a shape is held to another shape's rules."""
    write_study(shop, build(), shape)
    assert "Ready for the owner" in ready(shop)
    assert study_doc(shop).meta["status"] == "ready"


def without(text: str, line: str) -> str:
    assert line in text, line
    return text.replace(line, "", 1)


RULES = [
    ("size", lambda s: s["meta"].update(size=None), "`size: light`"),
    ("shape", lambda s: s["meta"].update(shape=None), "`shape: choice`"),
    ("goal", lambda s: s["meta"].update(requirements=[]), "Name what it serves"),
    ("goal-brief-section-empty", lambda s: s["meta"].update(requirements=[], goal="brief: Not doing"), "missing or empty"),
    ("requirement-missing", lambda s: s["meta"].update(requirements=["ORD-9"]), "names ORD-9, which isn't in the records"),
    ("requirement-is-a-question", lambda s: s["meta"].update(requirements=["ORD-Q1"]), "isn't a requirement or a plan goal"),
    ("depends-on-missing", lambda s: s["meta"].update(depends_on=["ORD-Q7"]), "names ORD-Q7, which isn't in the records"),
    ("depends-on-not-a-question", lambda s: s["meta"].update(depends_on=["ORD-2"]), "isn't a question"),
    ("two-criteria", lambda s: s.update(Criteria=CRITERIA.split("### C3")[0]), "3 to 5 criteria"),
    ("six-criteria", lambda s: s.update(Criteria=CRITERIA + "".join(f"### C{n} · More\n- source: agent\n" for n in (4, 5, 6))), "3 to 5 criteria"),
    ("criterion-source", lambda s: s.update(Criteria=without(CRITERIA, "- source: agent\n")), "C3 needs `source:`"),
    ("criterion-source-missing-record", lambda s: s.update(Criteria=CRITERIA.replace("source: agent", "source: RULE-9")), "`RULE-9` isn't in the records"),
    ("criterion-brief-section-empty", lambda s: s.update(Criteria=CRITERIA.replace("brief Must-haves and limits", "brief Not doing")), "missing or empty"),
    ("one-option", lambda s: s.update(Options=OPTIONS.split("### O2")[0].replace("- recommended: yes\n", "- recommended: yes\n- baseline: yes\n")), "at least two options"),
    ("no-baseline", lambda s: s.update(Options=without(OPTIONS, "- baseline: yes\n")), "`baseline: yes`"),
    ("two-baselines", lambda s: s.update(Options=OPTIONS.replace("### O3 · A card reader in the shop\n", "### O3 · A card reader in the shop\n- baseline: yes\n")), "exactly one option (now: O2, O3)"),
    ("five-options-shown", lambda s: s.update(Options=OPTIONS.replace("### O4 · PayPal only\n- ruled_out: Fails C1: customers need a PayPal account.\n", "".join(
        f"### O{n} · Another\n- get: a\n- money: €1 a month.\n- time: a\n- effort: a\n- risk: a\n- undo: a\n" for n in (4, 5)))), "at most 4 options"),
    ("no-recommendation", lambda s: s.update(Options=without(OPTIONS, "- recommended: yes\n")), "exactly one option `recommended: yes`"),
    ("two-recommendations", lambda s: s.update(Options=OPTIONS.replace("### O3 · A card reader in the shop\n", "### O3 · A card reader in the shop\n- recommended: yes\n")), "exactly one option `recommended: yes` (now: O1, O3)"),
    ("recommended-ruled-out", lambda s: s.update(Options=OPTIONS.replace("### O4 · PayPal only\n", "### O4 · PayPal only\n- recommended: yes\n")), "O4 is recommended but ruled out"),
    ("row-missing", lambda s: s.update(Options=without(OPTIONS, "- risk: Orders still aren't paid ahead.\n")), "O3 (A card reader in the shop) needs every row; missing: risk"),
    ("money-without-period", lambda s: s.update(Options=OPTIONS.replace("About €9 a month at 40 orders.", "About €9 at 40 orders.")), "O1's money doesn't say its period"),
    ("option-evidence-missing", lambda s: s.update(Options=OPTIONS.replace("    - E1\n", "    - E9\n")), "O1 cites E9"),
    ("short-missing", lambda s: s["meta"].update(short=""), "Write the recommendation in `short:`"),
    ("short-it-depends", lambda s: s["meta"].update(short="It depends on how many orders you get."), "opens with “it depends”"),
    ("short-two-sentences", lambda s: s["meta"].update(short="Use Stripe. It has no monthly fee."), "has 2 sentences"),
    ("strength", lambda s: s["meta"].update(strength=None), "`strength: clear`"),
    ("depends-without-turns-on", lambda s: s["meta"].update(strength="depends"), "needs `turns_on:`"),
    ("confidence", lambda s: s["meta"].update(confidence="sure"), "`confidence: high`"),
    ("confidence-why", lambda s: s["meta"].update(confidence_why=""), "`confidence_why:`"),
    ("give-up", lambda s: s["meta"].update(give_up=""), "`give_up:`"),
    ("undo", lambda s: s["meta"].update(undo="later"), "`undo: easy`"),
    ("undo-how", lambda s: s["meta"].update(undo_how=""), "`undo_how:`"),
    ("revisit-if", lambda s: s["meta"].update(revisit_if=[]), "`revisit_if:`"),
    ("deciding-criterion", lambda s: s["meta"].update(decided_by_criterion="C9"), "`decided_by_criterion:`"),
    ("against", lambda s: s["meta"].update(against=""), "`against:`"),
    ("two-steps", lambda s: s.update(Walkthrough=STEPS.split("### Step 3")[0]), "has 2 step(s); it needs 3 to 7"),
    ("eight-steps", lambda s: s.update(Walkthrough=STEPS + "".join(f"### Step {n} · More\nText.\n" for n in range(4, 9))), "has 8 step(s)"),
    ("step-without-text", lambda s: s.update(Walkthrough=without(STEPS, "The money reaches the bank a week later.\n")), "Step 3 (The money arrives) has no text"),
    ("no-evidence", lambda s: s.update(Evidence="", Options=OPTIONS.replace("- evidence:\n    - E1\n", "")), "Add the evidence"),
    ("evidence-kind", lambda s: s.update(Evidence=EVIDENCE.replace("- kind: reasoning", "- kind: hunch")), "E2 needs `kind: docs`"),
    ("evidence-older-checked", lambda s: s.update(Evidence=EVIDENCE.replace("- kind: docs", "- kind: checked")), "older `kind: checked`"),
    ("docs-home-page", lambda s: s.update(Evidence=EVIDENCE.replace("https://stripe.com/en-de/pricing#pricing-details", "https://stripe.com/")), "deep link"),
    ("docs-not-a-link-or-file", lambda s: s.update(Evidence=EVIDENCE.replace("https://stripe.com/en-de/pricing#pricing-details", "Stripe documentation")), "deep link"),
    ("docs-without-date", lambda s: s.update(Evidence=without(EVIDENCE, f"- checked_on: {TODAY}\n")), "E1 needs `checked_on:`"),
    ("docs-dated-in-the-future", lambda s: s.update(Evidence=EVIDENCE.replace(TODAY, (date.today() + timedelta(days=3)).isoformat())), "in the future"),
    ("measured-without-log", lambda s: s.update(Evidence=EVIDENCE.replace("- kind: reasoning", "- kind: measured")), "name its experiment log entry"),
    ("measured-log-missing", lambda s: s.update(Evidence=EVIDENCE.replace("- kind: reasoning", "- kind: measured\n- log: LOG-261202-ZZZZ")), "LOG-261202-ZZZZ isn't a log entry"),
    ("reach", lambda s: s["meta"].update(reach=None), "`reach: web`"),
    ("not-researched", lambda s: s["meta"].update(not_researched=""), "`not_researched:`"),
]


@pytest.mark.parametrize("change, expected", [r[1:] for r in RULES], ids=[r[0] for r in RULES])
def test_each_rule_refuses_a_choice_study_and_says_what_to_fix(shop, change, expected):
    """Fails if `lae study ready` lets a study reach the owner without what studies.md §4 requires."""
    s = parts()
    change(s)
    write_study(shop, s)
    out = ready(shop, ok=False)
    assert expected in out, out
    assert study_doc(shop).meta["status"] == "draft"


def test_an_explain_study_has_no_options(shop):
    s = parts("explain")
    s["Options"] = OPTIONS
    write_study(shop, s, "explain")
    assert "has no options" in ready(shop, ok=False)


def test_a_waiting_choice_still_marks_at_most_one_recommendation(shop):
    s = waiting_on_priority()
    s["Options"] = OPTIONS.replace("### O3 · A card reader in the shop\n", "### O3 · A card reader in the shop\n- recommended: yes\n")
    write_study(shop, s)
    assert "(now: O1, O3)" in ready(shop, ok=False)


def test_ready_lists_every_problem_at_once(shop):
    """An agent fixing one message at a time would run ready over and over."""
    s = parts()
    s["meta"].update(reach=None, give_up="")
    write_study(shop, s)
    out = ready(shop, ok=False)
    assert "`reach: web`" in out and "`give_up:`" in out


def test_softer_rules_warn_without_stopping_ready(shop):
    """Long sentences and hedging words are warnings; a likelihood with a number beside it is fine."""
    s = parts()
    s["meta"]["against"] = "Payouts might be slow at first, " + "which matters a great deal " * 4 + "for a small shop."
    s["meta"]["give_up"] = "A fee on every order, likely (about 70 %) under €10 a month."
    write_study(shop, s)
    out = ready(shop)
    assert "Ready for the owner" in out
    assert "against: a sentence of 30 words" in out and "against (“might”)" in out
    assert "give_up" not in out


# ----- adopting -----

def test_only_a_ready_study_is_adopted(shop):
    """Adopting an empty draft once wrote an accepted decision with an empty summary."""
    write_study(shop, parts())
    assert "still writing it" in adopt(shop, ok=False)
    assert not decisions(shop)


def test_adoption_writes_the_decision_with_the_studys_substance(shop):
    """The decision used to be titled as the question, with nothing but a raw study ID as its reason."""
    from lae.statements import unacknowledged
    write_study(shop, parts())
    ready(shop)
    out = adopt(shop)
    [decision] = decisions(shop)
    m = decision.meta
    assert "Adopted" in out and m["title"] == "Stripe" and m["status"] == "accepted"
    assert m["summary"] == CHOICE["short"] and m["for_you"] == CHOICE["give_up"]
    assert m["reason"]["origin"] == "study" and m["reason"]["by"] == "owner" and m["decided_by"] == "owner"
    assert m["learned_from"] == f"study {study_doc(shop).meta['id']}" and m["study_option"] == "O1"
    assert m["requirements"] == ["ORD-1"] and m["confidence"] == "moderate" and m["confidence_why"] == CHOICE["confidence_why"]
    assert m["sessions"] == ["claude-code:test-session"]
    options = decision.section("Options we considered")
    assert "Stripe (chosen, recommended): Cards on the order page." in options
    assert "Keep cash on pickup (keeping things as they are)" in options and "A card reader in the shop:" in options
    assert "PayPal only: ruled out: Fails C1" in options
    assert decision.section("What it means later").startswith("Takes work: A new account")
    assert f"Researched on {TODAY}; prices and versions may have changed" in decision.section("What it means later")
    assert decision.section("Revisit if") == "- Monthly card fees pass €40."
    why = decision.section("Why")
    assert QUESTION in why and "What decided it: Customers can pay by card" in why and "STU-" not in why
    study = study_doc(shop).meta
    assert study["status"] == "adopted" and study["decision"] == m["id"]
    assert [w["text"] for w in unacknowledged(shop.store()) if w["kind"] == "study-adopt"] == [
        f"adopted “Stripe” from the study “{QUESTION}”"]
    assert "0 error(s)" in shop.lae("check")


def test_the_owner_may_adopt_another_option_that_passes_the_musts(shop):
    write_study(shop, parts())
    ready(shop)
    assert "was ruled out" in adopt(shop, "--option", "O4", ok=False)
    assert "No option O7" in adopt(shop, "--option", "O7", ok=False)
    adopt(shop, "--option", "O3")
    [decision] = decisions(shop)
    assert decision.meta["title"] == "A card reader in the shop" and decision.meta["study_option"] == "O3"
    assert decision.meta["for_you"].startswith("Instead of the study's recommendation (Stripe")
    assert "confidence" not in decision.meta, "the agent's confidence was in its recommendation, not this option"
    assert decision.section("What it means later").startswith("Easy: put the reader away.")
    assert "A card reader in the shop (chosen)" in decision.section("Options we considered")


def test_a_waiting_study_without_a_recommendation_needs_the_chosen_option(shop):
    write_study(shop, waiting_on_priority())
    ready(shop)
    assert "--option" in adopt(shop, ok=False)
    adopt(shop, "--option", "O2")
    assert decisions(shop)[0].meta["title"] == "Keep cash on pickup"


def test_adoption_happens_once(shop):
    """Adopting twice used to write two decisions."""
    from lae.statements import unacknowledged
    write_study(shop, parts())
    ready(shop)
    adopt(shop)
    assert "Already adopted" in adopt(shop)
    assert "adopted once already" in adopt(shop, "--option", "O3", ok=False)
    assert len(decisions(shop)) == 1
    assert len([w for w in unacknowledged(shop.store()) if w["kind"] == "study-adopt"]) == 1


class Interrupted(Exception):
    pass


@pytest.mark.parametrize("where", ["before the study links to its decision", "before the statement is registered"])
def test_adopting_again_after_an_interruption_finishes_the_same_decision(shop, monkeypatch, where):
    """Decision, link and statement are written one after another; a second run must finish, not start again."""
    from lae import studies
    from lae.records import Doc
    from lae.statements import Said, unacknowledged
    write_study(shop, parts())
    ready(shop)
    if where.startswith("before the study"):
        save = Doc.save

        def interrupted_save(self):
            if self.path.name == "study.md":
                raise Interrupted
            save(self)
        monkeypatch.setattr(Doc, "save", interrupted_save)
    else:
        monkeypatch.setattr(studies, "register", lambda *a, **k: (_ for _ in ()).throw(Interrupted()))
    said = Said("owner", "chat", "claude-code:test-session", "yes")
    with pytest.raises(Interrupted):
        studies.adopt(shop.store(), SLUG, said)
    monkeypatch.undo()
    result = studies.adopt(shop.store(), SLUG, said)
    assert result.earlier and len(decisions(shop)) == 1
    assert study_doc(shop).meta["decision"] == result.decision.meta["id"]
    assert len([w for w in unacknowledged(shop.store()) if w["kind"] == "study-adopt"]) == 1


def test_adoption_is_bound_to_the_study_as_the_owner_saw_it(shop):
    """The web app passes the fingerprint it showed; a study the agent changed since must not be adopted unseen."""
    from lae import studies
    from lae.statements import Said
    path = write_study(shop, parts())
    ready(shop)
    seen = studies.review(shop.store(), study_doc(shop)).fingerprint
    edit(path, give_up="A fee of 2.5 % on every order.")
    with pytest.raises(studies.LaeError, match="changed since it was shown"):
        studies.adopt(shop.store(), SLUG, Said("owner", "app"), expected_fingerprint=seen)
    assert not decisions(shop)
    now = studies.review(shop.store(), study_doc(shop)).fingerprint
    assert now != seen
    studies.adopt(shop.store(), SLUG, Said("owner", "app"), expected_fingerprint=now)
    assert decisions(shop)[0].meta["study_fingerprint"] == now


def test_adoption_waits_for_the_answer_it_depends_on_and_its_recheck(shop):
    """A study decides how; a what/why answer decides what. After the answer, the agent re-checks first."""
    from lae import studies
    s = parts()
    s["meta"]["depends_on"] = ["ORD-Q1"]
    write_study(shop, s)
    ready(shop)
    before = studies.review(shop.store(), study_doc(shop))
    assert "waits for the answer to “Do customers want to pay ahead?”" in adopt(shop, ok=False)
    assert before.adoptable == [] and before.blockers
    shop.lae("answer", "ORD-Q1", "Yes, most do.", "--by", "owner", *SESSION)
    assert studies.review(shop.store(), study_doc(shop)).fingerprint != before.fingerprint
    assert "answered after the study was checked" in adopt(shop, ok=False)
    ready(shop)
    assert studies.review(shop.store(), study_doc(shop)).adoptable == ["O1", "O2", "O3"]
    adopt(shop)
    assert len(decisions(shop)) == 1


def test_a_question_kept_open_still_holds_adoption(shop):
    s = parts()
    s["meta"]["depends_on"] = ["ORD-Q1"]
    write_study(shop, s)
    ready(shop)
    shop.lae("answer", "ORD-Q1", "--keep-open")
    assert "waits for the answer" in adopt(shop, ok=False)


def test_a_dependency_that_disappears_fails_closed(shop):
    """A mistyped or deleted question ID used to be skipped, so adoption went ahead without its answer."""
    s = parts()
    s["meta"]["depends_on"] = ["ORD-Q1"]
    path = write_study(shop, s)
    ready(shop)
    edit(path, depends_on=["ORD-Q8"])
    out = adopt(shop, ok=False)
    assert "ORD-Q8" in out and "isn't in the records" in out
    assert not decisions(shop)


def test_volatile_evidence_older_than_30_days_warns_at_adoption(shop):
    from lae import studies
    s = parts()
    s["Evidence"] = EVIDENCE.replace(TODAY, (date.today() - timedelta(days=45)).isoformat())
    write_study(shop, s)
    assert "warn" not in ready(shop)
    assert any("45 days ago" in w for w in studies.review(shop.store(), study_doc(shop)).warnings)
    assert "warn  E1 (Stripe's fees for European cards) was checked on" in adopt(shop)


# ----- explain studies, setting aside, disputes -----

def test_an_explain_study_is_marked_as_read_not_adopted(shop):
    from lae.statements import unacknowledged
    write_study(shop, parts("explain"), "explain")
    assert "only a ready study" in shop.lae("study", "read", SLUG, "--by", "owner", *SESSION, ok=False).lower()
    ready(shop)
    assert "isn't adopted; the owner marks it as read" in adopt(shop, ok=False)
    shop.lae("study", "read", SLUG, "--by", "owner", *SESSION)
    assert study_doc(shop).meta["status"] == "read"
    assert any(w["kind"] == "study-read" for w in unacknowledged(shop.store()))


def test_a_choice_is_not_marked_as_read(shop):
    write_study(shop, parts())
    ready(shop)
    assert "Only an explain study" in shop.lae("study", "read", SLUG, "--by", "owner", *SESSION, ok=False)


def test_setting_aside_needs_a_reason(shop):
    from lae import studies
    write_study(shop, parts())
    with pytest.raises(studies.LaeError, match="Say why"):
        studies.set_aside(shop.store(), SLUG, "  ")
    assert "--decision is only for a study that was adopted" in shop.lae(
        "study", "set-aside", SLUG, "--why", "Not needed", "--decision", "keep", ok=False)
    shop.lae("study", "set-aside", SLUG, "--why", "We stopped taking orders online.")
    meta = study_doc(shop).meta
    assert meta["status"] == "aside" and meta["set_aside"] == "We stopped taking orders online."
    assert "set aside" in adopt(shop, ok=False)


def approved_plan_citing(repo, dec_id: str) -> Path:
    repo.lae("new", "plan", "--feature", "ORD")
    plan = repo.root / ".lae/features/order-a-cake/plan.md"
    plan.write_text(plan.read_text(encoding="utf-8").replace("## In short\n", "## In short\nCard payments.\n")
                    .replace("## Cost\n", "## Cost\n1.5 % per order.\n")
                    .replace("## Steps\n", "## Steps\n### ORD-S1 · Payment page\n- covers: ORD-1\n- size: small\n")
                    .replace("## Decisions in this plan\n", f"## Decisions in this plan\n- {dec_id}\n"), encoding="utf-8")
    repo.lae("freeze", "ORD", "plan", "--by", "owner", *SESSION)
    return plan


def test_setting_aside_an_adopted_study_asks_what_happens_to_its_decision(shop):
    write_study(shop, parts())
    ready(shop)
    adopt(shop)
    dec_id = decisions(shop)[0].meta["id"]
    plan = approved_plan_citing(shop, dec_id)
    aside = ("study", "set-aside", SLUG, "--why", "We're closing the shop.")
    assert "--decision keep or --decision withdraw" in shop.lae(*aside, "--by", "owner", *SESSION, ok=False)
    assert "the owner's call" in shop.lae(*aside, "--decision", "withdraw", ok=False)
    out = shop.lae(*aside, "--decision", "withdraw", "--by", "owner", *SESSION)
    assert "plans flagged for the owner: ORD" in out
    decision = shop.store().find_doc(dec_id)
    assert decision.meta["status"] == "withdrawn" and "We're closing the shop." in decision.meta["withdrawn"]
    assert "“Stripe” this plan builds on was withdrawn" in plan.read_text(encoding="utf-8")
    assert not any(v.meta.get("withdrawn") for v in shop.store().feature("ORD").versions("plan")), "the approval stays"
    assert study_doc(shop).meta["status"] == "aside"


def test_setting_aside_an_adopted_study_can_keep_its_decision(shop):
    write_study(shop, parts())
    ready(shop)
    adopt(shop)
    shop.lae("study", "set-aside", SLUG, "--why", "Answered.", "--decision", "keep", "--by", "owner", *SESSION)
    assert decisions(shop)[0].meta["status"] == "accepted"


def test_a_disputed_adoption_withdraws_the_decision_and_flags_the_plans_built_on_it(shop):
    """The owner says "I didn't say that": the decision goes, the study is back in front of them, and the plan is
    flagged, never silently unapproved."""
    from lae.statements import dispute, unacknowledged
    write_study(shop, parts())
    ready(shop)
    adopt(shop)
    dec_id = decisions(shop)[0].meta["id"]
    plan = approved_plan_citing(shop, dec_id)
    [st] = [w for w in unacknowledged(shop.store()) if w["kind"] == "study-adopt"]
    dispute(shop.store(), st["id"])
    assert shop.store().find_doc(dec_id).meta["status"] == "withdrawn"
    assert study_doc(shop).meta["status"] == "ready" and study_doc(shop).meta["decision"] is None
    assert "builds on was withdrawn (the owner says they didn't adopt it)" in plan.read_text(encoding="utf-8")
    assert not any(v.meta.get("withdrawn") for v in shop.store().feature("ORD").versions("plan"))
    assert any(d.meta.get("request") == "wrong-statement" for d in shop.store().inbox)
    adopt(shop)
    assert [d.meta["status"] for d in decisions(shop)].count("accepted") == 1


# ----- studies written before this format -----

LEGACY = """---
id: STU-261101-AB12
kind: study
title: How should the bakery get new orders?
status: {status}
written: '2026-11-01T10:00:00+01:00'
feature: order-a-cake
requirements: []
depends_on: []
short: Send each order by email right away; it needs no new app.
decision: {decision}
demo: false
---
## Short answer

## Walkthrough
### Step 1 · Someone orders
A customer picks a cake and a day.

### Step 2 · Lena gets an email
The email arrives within a minute.
## Options
### Email · Email each order
- for_you: Works on any phone.
- cost: None
- effort: Half a day
- risk: Low
- recommended: true
### Screen · An order screen in the shop
- for_you: Needs a tablet.
- cost: A tablet
- effort: Two days
- risk: Medium
## Try it

## What changes

## Evidence
### E1 · Resend sends an email as soon as it's asked
- kind: checked
- source: Resend documentation
- url: https://resend.com/docs
## Questions
"""
LEGACY_DECISION = """---
id: DEC-261101-CD34
kind: decision
status: accepted
decided_by: owner
decided_at: '2026-11-01T11:00:00+01:00'
learned_from: study STU-261101-AB12
reason:
  origin: given
  by: owner
  at: '2026-11-01T11:00:00+01:00'
  reviewed_by: null
summary: Send each order by email right away; it needs no new app.
for_you: ''
features:
- order-a-cake
parts: []
sessions: []
replaces: []
replaced_by: []
title: How should the bakery get new orders
---
## Why
Adopted from the study STU-261101-AB12: Send each order by email right away; it needs no new app.
## Options we considered
## What it means later
## Revisit if
"""


def legacy(repo, adopted: bool) -> None:
    repo.write(".lae/studies/how-should-the-bakery-get-new-orders/study.md",
               LEGACY.format(status="adopted" if adopted else "ready", decision="DEC-261101-CD34" if adopted else "null"))
    if adopted:
        repo.write(".lae/decisions/DEC-261101-CD34-how-should-the-bakery-get-new-orders.md", LEGACY_DECISION)


def test_an_adopted_older_study_keeps_its_page_its_decision_and_its_labels(repo):
    from lae import studies
    from lae.web.state import build
    legacy(repo, adopted=True)
    state = build(repo.store())
    page = next(s for s in state["studies"] if s["id"] == "STU-261101-AB12")
    assert page["status"] == "adopted" and page["decision"] == "DEC-261101-CD34" and len(page["options"]) == 2
    assert next(d for d in state["decisions"] if d["id"] == "DEC-261101-CD34")["study"] == "STU-261101-AB12"
    study = studies.parse(studies.find(repo.store(), "STU-261101-AB12"))
    assert study.evidence[0].kind == "docs" and study.evidence[0].url == "https://resend.com/docs"
    assert studies.evidence_label(repo.store(), study.evidence[0]) == "From the docs · date not recorded"
    assert [o.recommended for o in study.options] == [True, False]
    out = repo.lae("check")
    assert "0 error(s)" in out and "how-should-the-bakery" not in out


def test_an_unadopted_older_study_must_pass_the_new_ready_before_adoption(repo):
    legacy(repo, adopted=False)
    out = repo.lae("study", "adopt", "how-should-the-bakery-get-new-orders", "--by", "owner", *SESSION, ok=False)
    assert "older format" in out and "`shape: choice`" in out
    assert not decisions(repo)


def test_disputing_an_adoption_recorded_before_this_format_withdraws_its_decision(repo):
    """Older statements name the study, not the decision."""
    from lae.statements import Said, dispute, register, unacknowledged
    legacy(repo, adopted=True)
    register(repo.store(), Said("owner", "chat", "claude-code:old", "yes"), "study-adopt", "STU-261101-AB12", "adopted the study")
    st = next(w for w in unacknowledged(repo.store()) if w["kind"] == "study-adopt")
    dispute(repo.store(), st["id"])
    assert repo.store().find_doc("DEC-261101-CD34").meta["status"] == "withdrawn"


# ----- creating records -----

def test_a_new_study_needs_its_size_and_starts_with_its_shapes_sections(repo):
    assert "--size light, standard or deep" in repo.lae("new", "study", "Which host?", ok=False)
    choice = Path(json.loads(repo.lae("new", "study", "Which host?", "--size", "deep", "--json"))["path"])
    explain = Path(json.loads(repo.lae("new", "study", "How do emails go out?", "--size", "light", "--shape", "explain", "--json"))["path"])
    assert "## Criteria" in choice.read_text(encoding="utf-8") and "give_up:" in choice.read_text(encoding="utf-8")
    assert "## Options" not in explain.read_text(encoding="utf-8") and "give_up:" not in explain.read_text(encoding="utf-8")


def test_a_decision_can_wait_for_the_owner_as_proposed(repo):
    out = json.loads(repo.lae("new", "decision", "Use Stripe", "--status", "proposed", "--why", "No monthly fee.", "--json"))
    assert repo.store().find_doc(out["id"]).meta["status"] == "proposed"


def test_a_reason_from_a_study_is_never_overwritten(shop):
    """`lae reason` replaced any reason that wasn't `given` or `added-later`, and `lae check --fix` rewrote unknown
    origins as `given`: both would erase where the decision came from."""
    write_study(shop, parts())
    ready(shop)
    adopt(shop)
    dec_id = decisions(shop)[0].meta["id"]
    assert "already has a reason" in shop.lae("reason", dec_id, "Because.", "--by", "owner", *SESSION, ok=False)
    shop.lae("check", "--fix")
    assert shop.store().find_doc(dec_id).meta["reason"]["origin"] == "study"


# ----- lae check -----

@pytest.mark.parametrize("demo", ["<script>fetch('https://example.com')</script>", "<p>" + "x" * 1_000_001 + "</p>"],
                         ids=["loads-from-outside", "over-1-MB"])
def test_check_rejects_a_demonstration_that_isnt_self_contained(shop, demo):
    write_study(shop, parts())
    (shop.root / ".lae/studies" / SLUG / "demo.html").write_text(demo, encoding="utf-8")
    assert "demo.html: the demonstration must be self-contained" in shop.lae("check", ok=False)


def test_check_reports_broken_links_between_studies_records_and_decisions(shop):
    s = parts()
    s["meta"].update(requirements=["ORD-9"], decision="DEC-261202-ZZZZ")
    write_study(shop, s)
    shop.write(".lae/decisions/DEC-261202-YYYY-orphan.md", LEGACY_DECISION.replace("DEC-261101-CD34", "DEC-261202-YYYY"))
    out = shop.lae("check")
    assert "names ORD-9, which isn't in the records" in out
    assert "links to the decision DEC-261202-ZZZZ, which isn't in the records" in out
    assert "came from the study STU-261101-AB12, which isn't in the records" in out


def test_check_rejects_an_unknown_shape(shop):
    path = write_study(shop, parts())
    edit(path, shape="comparison")
    assert "unknown shape `comparison`" in shop.lae("check", ok=False)
