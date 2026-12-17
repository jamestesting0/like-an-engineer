# The study record

## Create
`lae new study "<the question>" --size standard [--shape choice|explain|method|rewrite] [--feature <slug>]` creates `.lae/studies/<slug>/study.md` (`--shape` defaults to `choice`). Fill it in:

```markdown
---
id: STU-261202-7QXA
kind: study
title: Which payment provider should the shop use?
status: draft
size: standard              # light | standard | deep
shape: choice               # choice | explain | method | rewrite
feature: order-a-cake
requirements: [ORD-4]       # what it serves; or goal: "brief: What success looks like"
depends_on: []              # what/why question IDs it waits on
short: "Use Stripe: no monthly fee, and customers can pay by card or Apple Pay."
strength: clear             # clear | depends (then turns_on: "<the priority>")
confidence: moderate        # high | moderate | low
confidence_why: "Fees are from the pricing page; the order volume is an estimate."
give_up: "A fee of 1.5 % plus 25 cents on every order."
undo: work                  # easy | work | hard
undo_how: "Switching later means a new account and a day's work on the payment page."
revisit_if:
  - Monthly card fees pass €40.
decided_by_criterion: C2
against: "Payouts take 7 days at first, which matters if cash flow is tight."
reach: web                  # web | index | none
not_researched: "Cash on pickup only; bank transfer."
---
## Criteria
### C1 · Fits the €20 a month budget
- source: brief Must-haves and limits
- must: yes
## Options
### O1 · Stripe
- recommended: yes
- get: Cards, Apple Pay and Google Pay on the order page.
- money: No monthly fee; 1.5 % + 25 c per order (about €9 a month at 40 orders).
- time: About a day.
- effort: You open an account once.
- risk: The first payouts take 7 days.
- undo: Takes work: a new account and a day on the payment page.
- evidence:
    - E1
### O2 · Keep cash on pickup
- baseline: yes
- get: …
- revisit_if: Customers ask to pay by card.
### O3 · PayPal only
- ruled_out: Fails C2: no Apple Pay.
## Walkthrough
### Step 1 · The customer pays on the order page
- picture: flow someone-orders-a-cake step 4
One to three plain sentences.

Technical detail, after a blank line.
## What changes
## Evidence
### E1 · Stripe's fees for European cards
- kind: docs
- source: https://stripe.com/en-de/pricing#pricing-details
- checked_on: 2026-12-02
- volatile: yes
## Questions
```

A criterion's `source:` is a requirement ID, `brief <section>` (a section of the project brief, by its heading), a house rule (`RULE-n`), a decision (`DEC-…`), the note that saved the owner's or client's words (`SRC-…`: a budget said in chat), or `agent` for your own assumption; a question or a preference isn't a source. Don't change the brief to give a criterion a source: cite the note, and suggest the brief change to the owner. Options ruled out early count towards the two options; the keep-as-is option can be one of them, with the reason in `ruled_out:`. `money:` says its period and the volume it assumes ("about €9 a month at 40 orders", "€9 monthly at 40 orders"; "€20 a month at any volume" for a flat fee): "€9 monthly" alone has no volume; a one-off cost needs no volume, and "None" needs neither. Every option on the page has `revisit_if:`, the signs to look at the choice again if the owner adopts it; the recommended option's are the `revisit_if:` at the top.

A **measurement** (`kind: measured`) names its experiment log entry in `log:`; add `receipt: <EV-ID>` only for the test run that measures exactly that claim, and `tests:` the requirement or test it rests on, which that run must have covered (see `docs/studies.md`). A **deep** study also has `review: <LOG-ID>`, the log entry recording the fresh reviewer's check (see `docs/studies.md`), a `kind: measured` item for the deciding unknown (or a `kind: unknown` item saying why it couldn't be measured), and evidence beyond your own reasoning.

## Ready
`lae study ready <id>` checks the record (criteria with sources, options with every row, keep-as-is, one recommendation, confidence, what you give up, undo, *Revisit if*, evidence kinds with links and dates, reach, what wasn't researched, and that every referenced ID exists) and puts the study in front of the owner. Fix what it reports; don't edit around it. Then tell the owner in one line, with the recommendation and what it gives up.

**Explain studies** have no options or recommendation; the owner marks them as read (`lae study read <id> --by owner --via chat --session <host:id> --quote "<their words>"` when they say so in chat). **A choice that's waiting** (on the owner's priority, on evidence you couldn't get, or because every option fails a must) is ready with `waiting:` saying what for, in plain words.

## Questions
A question on a step arrives in the inbox; one asked in chat is added with `lae study ask <id> "<question>" --step <n> --by <person>`. Answer with `lae study answer <id> <n> "<answer>"`, and revise the study if the answer changes it.

## Adopt or set aside
- On the owner's yes in chat: `lae study adopt <id> --by owner --via chat --session <host:id> --quote "<their words>"` (add `--option <O-id>` when they chose an option other than the recommended one). It writes a decision titled as the choice, with the options considered, what it means for the owner, *Revisit if* and the confidence, linked both ways. Then plan or revise requirements as usual. Adopt works once, only for a ready study, and waits while a question it depends on is open; a deep study also waits while a price or version in it is more than 30 days old, so open those pages again and update `checked_on:` first. When that question is answered, re-check the recommendation against the answer and run `lae study ready <id>` again before adopting. If adopt is interrupted, run the same command again: it finishes the same decision.
- **Light questions you decide yourself:** no study; `lae new decision "<the choice>" --why "<reason>"` and fill *Options we considered*.
- **An owner decision that doesn't need a page:** `lae new decision "<the choice>" --status proposed --why "<reason>"`, and ask the owner in chat. On their yes: `lae decision accept <DEC-ID> --by owner --via chat --session <host:id> --quote "<their words>"`. Never accept it yourself.
- Set aside: `lae study set-aside <id> --why "<the owner's reason>" --by owner --via chat --session <host:id> --quote "<their words>"`; for an adopted study add `--decision keep` or `--decision withdraw`, as the owner says (withdrawing flags the plans that cite the decision, each with an inbox item giving the reason: check each plan with the owner, then `lae inbox done <id>`). When you set aside a study yourself (the question went away), leave out `--by` and what follows it.
