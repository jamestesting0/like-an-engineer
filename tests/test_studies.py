"""Studies (studies.md): the rules `lae study ready` checks per shape, adoption (once, only when ready, bound to what
the owner saw and to the answers it waited on), reading, setting aside, disputes, older studies, and `lae check`."""

import json
import re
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
- revisit_if: Customers ask to pay by card.
### O3 · A card reader in the shop
- get: Cards, but only at pickup.
- money: €30 once, plus 1.4 % per order (about €8 a month at 40 orders).
- time: A week for the reader to arrive.
- effort: You take payments at the till.
- risk: Orders still aren't paid ahead.
- undo: Easy: put the reader away.
- revisit_if:
    - Customers ask to pay ahead.
    - Card fees pass €40 a month.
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
    # Nothing is recommended, so Stripe carries its own signs, like every option; each says which answer points to it.
    s["Options"] = choosing(s["Options"].replace("- recommended: yes\n", "- revisit_if: Monthly card fees pass €40.\n"))
    del s["Walkthrough"]
    return s


CHOOSE_IF = {"O1": "Your customers want to pay when they order.", "O2": "Your customers are happy to pay at pickup.",
             "O3": "Your customers pay at pickup, but by card."}


def choosing(options: str) -> str:
    """Each option on the page with its `choose_if:`, the answer to the priority that points to it."""
    for oid, answer in CHOOSE_IF.items():
        options = re.sub(rf"(### {oid} · [^\n]*\n)", rf"\1- choose_if: {answer}\n", options)
    return options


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
    ("criterion-source-is-a-question", lambda s: s.update(Criteria=CRITERIA.replace("source: agent", "source: ORD-Q1")),
     "`ORD-Q1` isn't a requirement, a house rule, a decision or a saved note"),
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
    ("money-without-volume", lambda s: s.update(Options=OPTIONS.replace("About €9 a month at 40 orders.", "No monthly fee; 2 % per order.")),
     "O1's money doesn't say the volume it assumes"),
    ("money-free-then-paid", lambda s: s.update(Options=OPTIONS.replace("About €9 a month at 40 orders.", "Free for now, paid later.")),
     "O1's money doesn't say its period"),
    ("money-nothing-extra", lambda s: s.update(Options=OPTIONS.replace("About €9 a month at 40 orders.", "Nothing extra.")),
     "O1's money doesn't say its period"),
    ("option-without-signs", lambda s: s.update(Options=without(OPTIONS, "- revisit_if: Customers ask to pay by card.\n")),
     "O2 (Keep cash on pickup) needs `revisit_if:`"),
    ("option-evidence-missing", lambda s: s.update(Options=OPTIONS.replace("    - E1\n", "    - E9\n")), "O1 cites E9"),
    ("short-missing", lambda s: s["meta"].update(short=""), "Write the recommendation in `short:`"),
    ("short-it-depends", lambda s: s["meta"].update(short="It depends on how many orders you get."), "opens with “it depends”"),
    ("short-two-sentences", lambda s: s["meta"].update(short="Use Stripe. It has no monthly fee."), "has 2 sentences"),
    ("strength", lambda s: s["meta"].update(strength=None), "`strength: clear`"),
    ("depends-without-turns-on", lambda s: s["meta"].update(strength="depends"), "needs `turns_on:`"),
    # The owner was told it depends on their priority, and then given no help choosing (gate review, finding 4).
    ("depends-without-choose-if", lambda s: s["meta"].update(strength="depends", turns_on="whether paying ahead matters to your customers"),
     "O1 (Stripe) needs `choose_if:`"),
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
    ("docs-locale-home-page", lambda s: s.update(Evidence=EVIDENCE.replace("https://stripe.com/en-de/pricing#pricing-details", "https://stripe.com/en-de")), "deep link"),
    ("docs-folder", lambda s: s.update(Evidence=EVIDENCE.replace("https://stripe.com/en-de/pricing#pricing-details", ".")), "deep link"),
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


PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                    "1f15c4890000000d49444154789c6360f8cfc0f01f0005fe02fea7d6b1"
                    "750000000049454e44ae426082")  # a 1×1 picture


def with_picture(picture: str) -> dict:
    s = parts()
    s["Walkthrough"] = STEPS.replace("### Step 2 · The payment is confirmed\n", f"### Step 2 · The payment is confirmed\n- picture: {picture}\n")
    return s


@pytest.mark.parametrize("picture, files, expected", [
    ("image figures/screen.png", {}, "Step 2's picture `figures/screen.png` isn't in the study's folder"),
    ("image figures/screen.svg", {"figures/screen.svg": b"<svg/>"}, "Step 2's picture `figures/screen.svg` is a .svg file; use a PNG, JPEG, GIF or WebP"),
    ("image ../../project.md", {}, "Step 2's picture must be a file in the study's `figures/` folder"),
    ("image figures/../study.md", {}, "Step 2's picture must be a file in the study's `figures/` folder"),
    ("photo of the till", {}, "Step 2's picture `photo of the till` isn't one LAE can show"),
], ids=["missing", "svg", "outside", "climbs-out", "unknown-form"])
def test_a_step_picture_that_cant_be_shown_stops_ready(shop, picture, files, expected):
    """`picture: image figures/screen.png` (the form presenting.md teaches) passed ready and showed nothing; a missing
    file or a type the page can't show passed too."""
    path = write_study(shop, with_picture(picture))
    for rel, data in files.items():
        (path.parent / rel).parent.mkdir(parents=True, exist_ok=True)
        (path.parent / rel).write_bytes(data)
    out = ready(shop, ok=False)
    assert expected in out, out
    assert study_doc(shop).meta["status"] == "draft"


def test_a_step_picture_in_the_figures_folder_is_ready_and_part_of_what_the_owner_adopts(shop):
    """A changed picture changes the study as the owner saw it, so adopting a page that showed the old one is refused."""
    from lae.studies import fingerprint
    path = write_study(shop, with_picture("image figures/screen.png"))
    (path.parent / "figures").mkdir()
    (path.parent / "figures/screen.png").write_bytes(PNG)
    assert "Ready for the owner" in ready(shop)
    before = fingerprint(shop.store(), study_doc(shop))
    (path.parent / "figures/screen.png").write_bytes(PNG + b"\0")
    assert fingerprint(shop.store(), study_doc(shop)) != before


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


def test_a_long_option_name_is_a_warning(shop):
    """An option named in a whole sentence made the Adopt button repeat it; a name of eight words is fine."""
    s = parts()
    s["Options"] = (OPTIONS.replace("### O1 · Stripe", "### O1 · Take a 30 % deposit by Stripe link when the order is placed")
                    .replace("### O3 · A card reader in the shop", "### O3 · A card reader on the shop's front counter"))
    write_study(shop, s)
    out = ready(shop)
    assert "Ready for the owner" in out
    assert "O1's name is 13 words; name it in a few words (it labels the table and the Adopt button)" in out
    assert "O3's name" not in out


@pytest.mark.parametrize("money", [
    "None.", "None: it runs on the computer you already have.", "Free: open source (MIT licence).", "€200 once.",
    "A tablet, about €200 once.", "€20 a month at any volume.", "€5 a month for up to 2 GB.",
    "No monthly fee; 1.5 % + 25 c per order (about €9 a month at 40 orders).", "€9 monthly at 40 orders.",
    "€120 yearly at any volume.", "€9 a month for 5 extra seats.", "€9 a month for 10 more seats.",
    "€9 a month for 100 total orders.", "€9 a month at 40 net orders.", "€15 bi-weekly at 40 orders."])
def test_money_with_its_period_and_volume_passes(money):
    """"5 extra seats" or "40 net orders" is a volume; it was refused as having none."""
    from lae.studies import money_problem
    assert money_problem(money) is None


@pytest.mark.parametrize("money, missing", [
    ("No monthly fee; 2 % per order.", "volume"), ("€20 a month.", "volume"), ("€30 once, plus 1.4 % per order.", "volume"),
    ("Free for now, paid later.", "period"), ("Free, then €9.", "period"),
    ("Nothing extra.", "period"), ("About €9 at 40 orders.", "period"), ("€9 monthly.", "volume"),
    ("€120 yearly.", "volume"), ("$5 weekly.", "volume"), ("€2 daily.", "volume"), ("€100 annually.", "volume"),
    ("€15 monthly fee.", "volume"), ("€9 monthly, billed yearly.", "volume"), ("€9 per month.", "volume"),
    ("€15 bi-weekly.", "volume"), ("€50 semi-annually.", "volume"), ("€50 half-yearly.", "volume"),
    ("€9 extra a month.", "volume")])
def test_money_without_its_period_or_volume_is_refused(money, missing):
    """Options must compare at the owner's volume (studies.md §4); "None" or "Free" with a cost after it isn't free.
    "€9 monthly" passed as if "monthly" were what the 9 counts, and "€15 bi-weekly" as if it counted "bi"."""
    from lae.studies import money_problem
    problem = money_problem(money) or ""
    assert ("its period" if missing == "period" else "the volume it assumes") in problem, problem


@pytest.mark.parametrize("text, n", [
    ("Use Stripe, e.g. for cards and Apple Pay.", 1), ("Pick up at the St. Pauli market.", 1),
    ("Dr. Weber signs it off, i.e. the accountant.", 1), ("Use Stripe. It has no monthly fee.", 2),
    ("It costs €9 a month. 40 orders fit in it.", 2)])
def test_sentences_end_at_full_stops_but_not_after_abbreviations(text, n):
    from lae.studies import sentences
    assert len(sentences(text)) == n


def test_a_one_sentence_recommendation_with_an_abbreviation_is_ready(shop):
    s = parts()
    s["meta"]["short"] = "Use Stripe, e.g. for cards and Apple Pay."
    write_study(shop, s)
    assert "Ready for the owner" in ready(shop)


def test_a_waiting_choice_with_no_recommendation_needs_no_short(shop):
    """Nothing can be recommended yet, so there's no recommendation to write in one sentence."""
    s = waiting_on_priority()
    s["meta"]["short"] = None
    write_study(shop, s)
    assert "Ready for the owner" in ready(shop)


def test_a_criterion_cites_a_requirement_a_house_rule_or_a_decision_not_a_preference(shop):
    import re
    pref = re.search(r"PREF-\d+", shop.lae("pref", "add", "Keep things simple", "--by", "owner", *SESSION)).group()
    rule = re.search(r"RULE-\d+", shop.lae("rule", "propose", "Prices are stored in cents", "--plain", "Prices are kept as whole cents, so totals never round wrongly", "--source", "code shop/prices.py")).group()
    dec = json.loads(shop.lae("new", "decision", "Use SQLite", "--why", "One file.", "--json"))["id"]
    write_study(shop, {**parts(), "Criteria": CRITERIA.replace("source: agent", f"source: {pref}")})
    assert f"`{pref}` isn't a requirement, a house rule, a decision or a saved note" in ready(shop, ok=False)
    edit_body(shop, f"source: {pref}", f"source: {rule}")
    edit_body(shop, "source: ORD-1", f"source: {dec}")
    assert "Ready for the owner" in ready(shop)
    # S18: the owner's budget, said in chat and saved as a note, couldn't be cited, so the agent wrote it into the
    # brief on its own to get the study through. The note with their words is a source.
    note = json.loads(shop.lae("new", "source", "Deposit question", "--type", "chat", "--summary", "Budget about €20 a month", "--json"))["id"]
    edit_body(shop, f"source: {rule}", f"source: {note}")
    assert "Ready for the owner" in ready(shop)
    from lae.web.state import criterion_source
    assert criterion_source(shop.store(), note) == {"kind": "note", "ref": note, "text": "Deposit question"}


def edit_body(repo, old: str, new: str) -> None:
    path = repo.root / ".lae/studies" / SLUG / "study.md"
    text = path.read_text(encoding="utf-8")
    assert old in text, old
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def test_a_docs_source_must_be_a_file_inside_the_project(shop, tmp_path):
    """`/etc/hosts`, `.` and `../home` all passed as "a file in the project"."""
    outside = tmp_path / "notes.md"
    outside.write_text("Fees\n", encoding="utf-8")
    write_study(shop, parts())
    for source in (str(outside), "../notes.md", ".lae"):
        edit_body(shop, "https://stripe.com/en-de/pricing#pricing-details", source)
        assert "E1's `source:` must be a deep link" in ready(shop, ok=False), source
        edit_body(shop, source, "https://stripe.com/en-de/pricing#pricing-details")
    edit_body(shop, "https://stripe.com/en-de/pricing#pricing-details", "README.md")
    assert "Ready for the owner" in ready(shop)


def test_only_a_language_s_root_is_a_home_page_not_any_short_path(repo):
    """Every two-letter path segment counted as a language, so Go's docs for `os` and `io` were refused as home
    pages."""
    from lae.studies import _deep_link_or_file
    deep = ["https://pkg.go.dev/os", "https://pkg.go.dev/io", "https://example.com/pkg/os", "https://stripe.com/en-de/pricing",
            "https://example.com/de/preise"]
    home = ["https://stripe.com/", "https://stripe.com/en-de", "https://stripe.com/en-de/", "https://example.com/de",
            "https://example.com/de_DE/", "https://example.com/en/index.html", "https://example.com/home"]
    assert [link for link in deep if not _deep_link_or_file(repo.store(), link)] == []
    assert [link for link in home if _deep_link_or_file(repo.store(), link)] == []


# ----- measured evidence -----

def experiment(repo, title: str = "Timed the order page", kind: str = "experiment") -> str:
    from conftest import new_log
    return new_log(repo, title, type=[kind])


def passing_receipt(repo) -> str:
    """A passing run of a recognised test runner, covering ORD-1 (as `lae verify` writes it)."""
    from conftest import check_cmd, write_code
    write_code(repo)
    return repo.lae("verify", "--covers", "ORD-1", *check_cmd()).split(":")[0]


def test_measured_reads_measured_only_for_the_claim_its_own_receipt_tests(shop):
    """A passing receipt made any claim "Measured": first one its log entry cited, then any named in `receipt:`, such
    as a run for ORD-1 under "Customers prefer to pay ahead". The item must name what it rests on (`tests:`), and the
    receipt must have covered it: the requirement it ran for, or a test its command ran."""
    from lae import studies
    receipt = passing_receipt(shop)  # covers ORD-1; runs the folder tests_shop
    log = experiment(shop)
    from conftest import set_log
    set_log(shop, log, evidence=[receipt])
    s = parts()
    s["Evidence"] = EVIDENCE.replace("- kind: reasoning", f"- kind: measured\n- log: {log}")
    write_study(shop, s)
    assert "Ready for the owner" in ready(shop)

    def label() -> str:
        return studies.evidence_label(shop.store(), studies.parse(study_doc(shop)).evidence[1])
    assert label() == "Measured · reported"
    edit_body(shop, f"- log: {log}", f"- receipt: {receipt}")
    assert label() == "Measured · reported"
    assert "E2 reads “Measured · reported”: name the requirement or test it rests on" in ready(shop)
    tests = {"ORD-2": "Measured · reported", "tests_shop/test_cart.py::test_total": "Measured · reported",
             "ORD-1": "Measured", "tests_shop/test_orders.py::test_summary": "Measured", "tests_shop": "Measured",
             "ORD-1, ORD-2": "Measured · reported"}
    edit_body(shop, f"- receipt: {receipt}", f"- receipt: {receipt}\n- tests: none")
    previous = "none"
    for named, expected in tests.items():
        edit_body(shop, f"- tests: {previous}", f"- tests: {named}")
        previous = named
        assert label() == expected, named
    edit_body(shop, f"- tests: {previous}", "- tests: ORD-2")
    assert f"E2 reads “Measured · reported”: its receipt {receipt} didn't test ORD-2." in ready(shop)


def test_measured_needs_its_receipt_to_have_run_the_named_test(repo):
    """A test in a folder the receipt's command named read "Measured" even when `-k` left it out of the run, or when
    no such test exists. A run that picks tests (`-k` and the like) covers only the tests its output lists; a test
    inside a file or folder the run named must exist."""
    import sys
    from conftest import write_code
    from lae.studies import Evidence, evidence_label
    write_code(repo)
    repo.write("tests_shop/test_orders.py", "from shop.orders import summary\n\n\ndef test_summary():\n"
               "    assert summary('Tart').endswith('ordered')\n\n\ndef test_total():\n    assert summary('Tart')\n")
    pytest_ = ["--", sys.executable, "-m", "pytest", "-p", "no:cacheprovider"]
    picked = repo.lae("verify", "--covers", "ORD-1", *pytest_, "-q", "-k", "summary", "tests_shop").split(":")[0]
    listed = repo.lae("verify", "--covers", "ORD-1", *pytest_, "-v", "-k", "summary", "tests_shop").split(":")[0]
    whole = repo.lae("verify", "--covers", "ORD-1", *pytest_, "-q", "tests_shop").split(":")[0]

    def label(receipt: str, test: str) -> str:
        return evidence_label(repo.store(), Evidence("E2", "", "measured", "", "", "", False, "", receipt, False, [test]))
    assert label(picked, "tests_shop/test_orders.py::test_total") == "Measured · reported"
    assert label(picked, "tests_shop/test_orders.py::test_summary") == "Measured · reported", "its output lists no test"
    assert label(picked, "ORD-1") == "Measured"
    assert label(listed, "tests_shop/test_orders.py::test_summary") == "Measured"
    assert label(listed, "tests_shop/test_orders.py::test_total") == "Measured · reported"
    assert label(listed, "tests_shop") == "Measured · reported", "it ran one test of the folder"
    assert label(whole, "tests_shop/test_orders.py::test_total") == "Measured"
    assert label(whole, "tests_shop/test_orders.py::test_customers_prefer_to_pay_ahead") == "Measured · reported"


def test_a_measurement_points_to_an_experiment_or_a_test_receipt(shop):
    feature_log = experiment(shop, "Order page", kind="feature")
    s = parts()
    s["Evidence"] = EVIDENCE.replace("- kind: reasoning", f"- kind: measured\n- log: {feature_log}")
    write_study(shop, s)
    assert f"E2's `log:` {feature_log} isn't an experiment" in ready(shop, ok=False)
    edit_body(shop, f"- log: {feature_log}", "- receipt: EV-261202-ZZZZ")
    assert "E2's `receipt:` EV-261202-ZZZZ isn't a receipt in the records" in ready(shop, ok=False)


# ----- deep studies -----

def deep(repo, evidence: str = EVIDENCE) -> dict:
    s = parts()
    s["meta"]["size"] = "deep"
    s["Evidence"] = evidence
    return s


def test_a_deep_study_needs_a_measurement_and_a_fresh_review(shop):
    """A deep study with one docs item, no measurement and no reviewer passed `lae study ready`."""
    write_study(shop, deep(shop))
    out = ready(shop, ok=False)
    assert "A deep study measures the deciding unknown" in out and "fresh reviewer" in out
    assert "reasoning alone" not in out


def test_a_deep_study_cant_rest_on_reasoning_alone(shop):
    s = deep(shop, "### E1 · Stripe is cheaper\n- kind: reasoning\n### E2 · Fees at volume\n- kind: unknown\n")
    s["Options"] = OPTIONS.replace("- evidence:\n    - E1\n", "")
    write_study(shop, s)
    out = ready(shop, ok=False)
    assert "A deep study can't rest on reasoning alone" in out and "measures the deciding unknown" not in out


def test_a_deep_study_with_its_measurement_and_review_is_ready(shop):
    log, review = experiment(shop), experiment(shop, "Fresh review of the payment study", kind="research")
    s = deep(shop, EVIDENCE.replace("- kind: reasoning", f"- kind: measured\n- log: {log}"))
    s["meta"]["review"] = review
    write_study(shop, s)
    assert "Ready for the owner" in ready(shop)
    edit(study_doc(shop).path, review="LOG-261202-ZZZZ")
    assert "`review:` LOG-261202-ZZZZ isn't a log entry" in ready(shop, ok=False)


def test_a_deep_study_with_stale_prices_is_refused_before_adopting(shop):
    """It was adopted first and then told to re-check the prices "before adopting"."""
    from lae import studies
    log, review = experiment(shop), experiment(shop, "Fresh review", kind="research")
    old = (date.today() - timedelta(days=45)).isoformat()
    s = deep(shop, EVIDENCE.replace(TODAY, old).replace("- kind: reasoning", f"- kind: measured\n- log: {log}"))
    s["meta"]["review"] = review
    write_study(shop, s)
    assert "a deep study can't be adopted until then" in ready(shop)
    out = adopt(shop, ok=False)
    assert "checked more than 30 days ago" in out and "E1 (Stripe's fees for European cards): open it again" in out
    assert not decisions(shop)
    blockers = studies.review(shop.store(), study_doc(shop)).blockers
    assert blockers and all("`" not in b and "lae " not in b for b in blockers)
    edit_body(shop, old, TODAY)
    adopt(shop)
    assert len(decisions(shop)) == 1


def test_researched_on_is_the_oldest_price_the_chosen_option_rests_on(shop):
    """It gave the newest date, hiding an older price behind a fresh one."""
    older, newer = (date.today() - timedelta(days=10)).isoformat(), TODAY
    s = parts()
    s["Options"] = OPTIONS.replace("    - E1\n", "    - E1\n    - E3\n", 1)
    s["Evidence"] = (EVIDENCE.replace(TODAY, older) + f"### E3 · Stripe's payout times\n- kind: docs\n"
                     f"- source: https://stripe.com/en-de/payouts\n- checked_on: {newer}\n- volatile: yes\n"
                     f"### E4 · Card reader prices\n- kind: docs\n- source: https://example.com/readers/prices\n"
                     f"- checked_on: {(date.today() - timedelta(days=20)).isoformat()}\n- volatile: yes\n")
    write_study(shop, s)
    ready(shop)
    adopt(shop)
    assert f"Researched on {older};" in decisions(shop)[0].section("What it means later")


# ----- adopting -----

def test_only_the_owner_or_a_named_approver_adopts_or_sets_aside_a_study(shop):
    """Adopting writes the project's decision, and setting aside an adopted study can withdraw it, yet both accepted
    anyone in project.md: a client who only agrees requirements could decide how the project is built."""
    from test_workflows import add_person
    write_study(shop, parts())
    ready(shop)
    dana = add_person(shop, ["requirements"])
    assert "Only the owner adopts a study" in shop.lae("study", "adopt", SLUG, *dana, ok=False)
    assert not decisions(shop) and study_doc(shop).meta["status"] == "ready"
    assert "Only the owner sets a study aside" in shop.lae("study", "set-aside", SLUG, "--why", "Cash only", *dana, ok=False)
    assert study_doc(shop).meta["status"] == "ready"
    dana = add_person(shop, ["decisions"])
    shop.lae("study", "adopt", SLUG, *dana)
    shop.lae("study", "set-aside", SLUG, "--why", "Cash only", "--decision", "keep", *dana)
    assert study_doc(shop).meta["status"] == "aside"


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
    # Its own signs: the recommendation's ("Monthly card fees pass €40.") are about Stripe.
    assert decision.section("Revisit if") == "- Customers ask to pay ahead.\n- Card fees pass €40 a month."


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
    out = adopt(shop, ok=False)
    assert "was answered after your agent last checked the study" in out
    assert "Check the recommendation against the answer to ORD-Q1" in out, "the agent is told what to do"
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
    out = adopt(shop)
    assert "warn  E1 (Stripe's fees for European cards) was checked on" in out
    assert "Re-check" not in out, "it was adopted already"


# ----- explain studies, setting aside, disputes -----

def test_an_explain_study_is_marked_as_read_not_adopted(shop):
    from lae.statements import unacknowledged
    write_study(shop, parts("explain"), "explain")
    assert "only a ready study" in shop.lae("study", "read", SLUG, "--by", "owner", *SESSION, ok=False).lower()
    ready(shop)
    assert "nothing to adopt: you mark it as read" in adopt(shop, ok=False)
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
    [flag] = shop.store().plan("ORD").meta["flagged"]
    assert f"{dec_id} “Stripe”, which this plan builds on, was withdrawn (We're closing the shop.)" in flag
    # The flag sits outside the approved text: a changed plan body made the app ask to approve "version 3".
    assert shop.store().plan("ORD").lines == shop.store().feature("ORD").versions("plan")[-1].lines
    # The reason reaches the owner too, among what's waiting for the agent (the change log isn't shown anywhere).
    [item] = [d for d in shop.store().inbox if d.meta.get("request") == "plan-flagged"]
    assert item.meta["ref"] == "ORD" and item.meta["status"] == "open"
    assert item.meta["title"] == "“Stripe” withdrawn: check the Order a cake plan", "the app shows the title whole"
    assert "“Stripe” was withdrawn" in "\n".join(item.lines) and "We're closing the shop." in "\n".join(item.lines)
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
    assert "was withdrawn (the owner says they didn't adopt it)" in plan.read_text(encoding="utf-8")
    assert not any(v.meta.get("withdrawn") for v in shop.store().feature("ORD").versions("plan"))
    assert any(d.meta.get("request") == "wrong-statement" for d in shop.store().inbox)
    adopt(shop)
    assert [d.meta["status"] for d in decisions(shop)].count("accepted") == 1


def test_review_offers_nothing_when_every_option_fails_a_must(shop):
    """Its blockers were empty, which means "can be adopted", while there was nothing to adopt."""
    from lae import studies
    write_study(shop, waiting_every_option_fails())
    ready(shop)
    r = studies.review(shop.store(), study_doc(shop))
    assert r.adoptable == [] and r.blockers == ["Every option fails a must, so there's nothing to adopt yet."]


def test_review_after_an_interrupted_adoption_offers_only_finishing_it(shop, monkeypatch):
    """It offered every option again; choosing another one then failed with "adopted once already"."""
    from lae import studies
    from lae.statements import Said
    write_study(shop, parts())
    ready(shop)
    monkeypatch.setattr(studies, "_finish", lambda *a, **k: (_ for _ in ()).throw(Interrupted()))
    with pytest.raises(Interrupted):
        studies.adopt(shop.store(), SLUG, Said("owner", "app"), option="O3")
    monkeypatch.undo()
    r = studies.review(shop.store(), study_doc(shop))
    assert r.adoptable == ["O3"] and r.blockers == [] and r.decision == decisions(shop)[0].meta["id"]
    studies.adopt(shop.store(), SLUG, Said("owner", "app"), option="O3")
    assert study_doc(shop).meta["status"] == "adopted" and len(decisions(shop)) == 1


def test_what_stops_adoption_is_said_without_commands_or_field_names(shop):
    """The app shows these to the owner: "…then runs `lae study ready …` again" and "`size: light`" leaked into them."""
    from lae import studies
    s = parts()
    s["meta"]["depends_on"] = ["ORD-Q1"]
    path = write_study(shop, s)
    ready(shop)
    shop.lae("answer", "ORD-Q1", "Yes.", "--by", "owner", *SESSION)
    answered = studies.review(shop.store(), study_doc(shop)).blockers
    edit(path, give_up="")
    broken = studies.review(shop.store(), study_doc(shop)).blockers
    for blocker in answered + broken:
        assert "`" not in blocker and "lae " not in blocker, blocker
    assert answered and broken == ["Your agent has to fix it before it can be adopted: it no longer meets the rules for a study."]


# ----- asking, accepting, disputing -----

def test_the_ask_command_works_as_the_spec_writes_it(shop):
    """`lae study ask <id> "<question>" --step <n> --by <person>` was refused for a missing --via."""
    write_study(shop, parts())
    ready(shop)
    assert "Question added" in shop.lae("study", "ask", SLUG, "Why a week?", "--step", "3", "--by", "owner")
    q = study_doc(shop).block("Q1")
    assert q.title == "Why a week?" and q.get("step") == "3" and q.get("by") == "owner"
    assert any(d.meta.get("request") == "study-question" for d in shop.store().inbox)
    assert "isn't one of the people" in shop.lae("study", "ask", SLUG, "Why?", "--by", "nobody", ok=False)


def proposed(repo) -> str:
    return json.loads(repo.lae("new", "decision", "Use Stripe", "--status", "proposed", "--why", "No monthly fee.", "--json"))["id"]


def test_a_proposed_decision_is_nobodys_until_a_person_accepts_it(repo):
    """It was written as decided by the agent, and nothing could turn it into the owner's yes."""
    from lae.statements import dispute, unacknowledged
    dec = proposed(repo)
    m = repo.store().find_doc(dec).meta
    assert m["status"] == "proposed" and m["decided_by"] is None and m["decided_at"] is None and m["created"]
    assert "0 error(s)" in repo.lae("check")
    assert "nobody's yet" in repo.lae("new", "decision", "Use PayPal", "--status", "proposed", "--why", "x", "--by", "owner", ok=False)
    assert "Only a person accepts" in repo.lae("decision", "accept", dec, "--by", "agent", *SESSION, ok=False)
    assert "--via" in repo.lae("decision", "accept", dec, "--by", "owner", ok=False)
    assert "Accepted" in repo.lae("decision", "accept", dec, "--by", "owner", *SESSION)
    m = repo.store().find_doc(dec).meta
    assert m["status"] == "accepted" and m["decided_by"] == "owner" and m["decided_at"]
    assert "isn't waiting for anyone's yes" in repo.lae("decision", "accept", dec, "--by", "owner", *SESSION, ok=False)
    [st] = [w for w in unacknowledged(repo.store()) if w["kind"] == "decision-accept"]
    assert st["text"] == "accepted the decision “Use Stripe”"
    dispute(repo.store(), st["id"])
    m = repo.store().find_doc(dec).meta
    assert m["status"] == "proposed" and m["decided_by"] is None


def test_disputing_a_set_aside_puts_the_study_and_its_decision_back(shop):
    """A disputed set-aside left the study aside and its decision withdrawn."""
    from lae.statements import dispute, unacknowledged
    write_study(shop, parts())
    ready(shop)
    adopt(shop)
    dec_id = decisions(shop)[0].meta["id"]
    plan = approved_plan_citing(shop, dec_id)
    shop.lae("study", "set-aside", SLUG, "--why", "We're closing.", "--decision", "withdraw", "--by", "owner", *SESSION)
    [st] = [w for w in unacknowledged(shop.store()) if w["kind"] == "study-set-aside"]
    dispute(shop.store(), st["id"])
    assert shop.store().find_doc(dec_id).meta["status"] == "accepted" and "withdrawn" not in shop.store().find_doc(dec_id).meta
    meta = study_doc(shop).meta
    assert meta["status"] == "adopted" and meta["decision"] == dec_id and "set_aside" not in meta
    assert "flagged" not in shop.store().plan("ORD").meta
    assert not [d for d in shop.store().inbox if d.meta.get("request") == "plan-flagged" and d.meta.get("status") == "open"]


def test_disputing_a_set_aside_of_a_study_never_adopted_puts_it_back_in_front_of_the_owner(shop):
    from lae.statements import dispute, unacknowledged
    write_study(shop, parts())
    ready(shop)
    shop.lae("study", "set-aside", SLUG, "--why", "Not now.", "--by", "owner", *SESSION)
    [st] = [w for w in unacknowledged(shop.store()) if w["kind"] == "study-set-aside"]
    dispute(shop.store(), st["id"])
    assert study_doc(shop).meta["status"] == "ready"


def test_disputing_a_read_puts_the_study_back_in_front_of_the_owner(shop):
    from lae.statements import dispute, unacknowledged
    write_study(shop, parts("explain"), "explain")
    ready(shop)
    shop.lae("study", "read", SLUG, "--by", "owner", *SESSION)
    [st] = [w for w in unacknowledged(shop.store()) if w["kind"] == "study-read"]
    dispute(shop.store(), st["id"])
    meta = study_doc(shop).meta
    assert meta["status"] == "ready" and "read" not in meta


def adopted_then_kept_by_lena(shop) -> str:
    """Lena adopts the study, then sets it aside saying to keep its decision, both by email. Returns the decision."""
    from lae.records import load
    project = load(shop.root / ".lae/project.md")
    project.meta["people"].append({"id": "lena", "name": "Lena Brandt", "role": "client", "approves": ["decisions"]})
    project.save()
    write_study(shop, parts())
    ready(shop)
    shop.lae("study", "adopt", SLUG, "--by", "lena", "--via", "email", "--session", "mail:1", "--quote", "Stripe it is")
    shop.lae("study", "set-aside", SLUG, "--why", "Done.", "--decision", "keep", "--by", "lena", "--via", "email",
             "--session", "mail:2", "--quote", "keep Stripe, close it")
    return decisions(shop)[0].meta["id"]


def test_disputing_an_adoption_keeps_a_decision_someone_said_to_keep_later(shop):
    """Lena adopted; later she said to keep the decision when closing the study. The owner's "I didn't say that" on
    the adoption withdrew it anyway."""
    from lae.statements import dispute, unacknowledged
    dec_id = adopted_then_kept_by_lena(shop)
    [st] = [w for w in unacknowledged(shop.store()) if w["kind"] == "study-adopt"]
    dispute(shop.store(), st["id"])
    assert shop.store().find_doc(dec_id).meta["status"] == "accepted"
    inbox = {d.meta.get("request"): "\n".join(d.lines) for d in shop.store().inbox}
    assert inbox["decision-conflict"] == "“Stripe” stays until you choose: you say it wasn't adopted, but Lena Brandt later said to keep it."
    assert "Ask the owner which stands" in inbox["wrong-statement"]
    assert [d.meta["title"] for d in shop.store().inbox if d.meta.get("request") == "decision-conflict"] == ["Choose whether “Stripe” stands"]


def test_disputing_the_adoption_and_the_later_keep_withdraws_the_decision(shop):
    """With both of Lena's statements denied, nobody's undisputed word supports the decision, yet disputing the keep put
    the study back to adopted with the decision standing, and the owner was still asked to choose because "Lena Brandt
    later said to keep it"."""
    from lae.statements import dispute, unacknowledged
    dec_id = adopted_then_kept_by_lena(shop)
    said = {w["kind"]: w["id"] for w in unacknowledged(shop.store())}
    dispute(shop.store(), said["study-adopt"])
    dispute(shop.store(), said["study-set-aside"])
    assert shop.store().find_doc(dec_id).meta["status"] == "withdrawn"
    meta = study_doc(shop).meta
    assert meta["status"] == "ready" and not meta.get("decision")
    assert [d.meta["status"] for d in shop.store().inbox if d.meta.get("request") == "decision-conflict"] == ["done"]


@pytest.mark.parametrize("dispute_read_too, status", [(False, "read"), (True, "ready")])
def test_disputing_the_set_aside_of_a_read_study_puts_it_back_to_read(shop, dispute_read_too, status):
    """A read explain study set aside came back as `ready` with its read stamp still on it: the record contradicted
    itself, and the owner's read was undone without anyone asking. If the read is denied too, it's back to ready."""
    from lae.statements import dispute, unacknowledged
    write_study(shop, parts("explain"), "explain")
    ready(shop)
    shop.lae("study", "read", SLUG, "--by", "owner", *SESSION)
    shop.lae("study", "set-aside", SLUG, "--why", "Not needed.", "--by", "owner", *SESSION)
    said = {w["kind"]: w["id"] for w in unacknowledged(shop.store())}
    if dispute_read_too:
        dispute(shop.store(), said["study-read"])
    dispute(shop.store(), said["study-set-aside"])
    meta = study_doc(shop).meta
    assert meta["status"] == status and bool(meta.get("read")) == (status == "read")


@pytest.mark.parametrize("demo", [
    '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"><rect width="4" height="4"/></svg>',
    "<script>document.createElementNS('http://www.w3.org/2000/svg', 'rect')</script>",
    "<script>const NS = `http://www.w3.org/2000/svg`; document.createElementNS(NS, 'rect')</script>"],
    ids=["inline-svg", "drawn-svg", "template-literal"])
def test_check_accepts_a_demonstration_that_names_the_svg_namespace(shop, demo):
    """The namespace is a name, never loaded; `lae check` called such a demonstration not self-contained."""
    write_study(shop, parts())
    (shop.root / ".lae/studies" / SLUG / "demo.html").write_text(demo, encoding="utf-8")
    assert "0 error(s)" in shop.lae("check")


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
