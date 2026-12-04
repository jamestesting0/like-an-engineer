# Requirements

## 1. Capture
- **Save the request as a note first**, wherever it came from: a call, an email, a document, or a request made in this chat, the owner's own included: `lae new source "<what it is>" --type chat|email|call|document|meeting --summary "<one line>"`. In the file, write a short **Summary** and the **direct quotes** under **What was said**, each with who said it. Title it by the request itself (“Show how long an order waited”), never by who asked. The requirements cite it (`note <SRC-ID> …` below), which is what shows those words on the feature: as *Your request* when they're the owner's own (`people: [owner]`), *From the client* when the client said them. Keep private material short; never paste whole emails.
- **Find or create the feature:** `lae list features`; or `lae new feature "<name>" --key XX --summary "<one sentence>"` (2–4 capital letters).
- **Write each requirement** in the feature's `feature.md` under `## What it should do`, with an ID from `lae next XX`:

```markdown
### XX-3 · A customer can cancel up to 2 hours before pickup
- agreement: draft
- priority: must
- source: note SRC-261128-K2QD "people should be able to cancel until two hours before" dana
- check:
    1. Place an order for tomorrow.
    2. Open the confirmation email and press Cancel.
    3. See "Your order is cancelled" and the order gone from the list.
```

  `source:` is one of: `note <SRC-ID> "<quote>" <person>` (a client note), `chat <host:session> "<quote>" <person>` (later words from the chat that no note holds), `code <path>`, `doc <path>`, or `agent` (your own inference). One behaviour each, in the source's words where possible. Check steps are things a non-coder can do and see. Anything you inferred has `source: agent` and shows as *Agent assumption*. Also fill in **Why**, **How people will use it** and **Not included** in plain sentences.

- **A request to confirm, measure or find out something** ("confirm the order page loads in under a second") becomes a requirement about the answer itself, checked by the measurement (time the real page), not by tests of a tool that estimates it. Until it's measured it stays *Built, not checked* with how to measure it; when the answer is "no", say so and record it.
- **Agreement and approval come only from a yes to a direct question** that names what is agreed (and, for a plan, its cost: "Shall I go ahead with the order-reminders plan, about two days of work and €5 a month?"). "Whatever you recommend" answers a question about options; it doesn't approve a plan. Ask once more, plainly.

## 2. Questions
Write one only where the answer changes what gets built and nothing in the project answers it. Under `## Open questions`, with an ID from `lae next XX --question`:

```markdown
### XX-Q1 · How long before pickup can people cancel?
- for: dana
- status: open
- affects: XX-3
- options:
    - 2 hours | Late cancellations are possible; some cakes may be wasted. | recommended
    - 24 hours | Less waste; less flexible for customers.
- asked: 2026-12-02T09:00+01:00 chat
```

`for:` is a person's slug from `project.md` (or `team`). When you put the questions to them, `lae ask XX-Q1 XX-Q2` stamps `asked:`; never write the time by hand. `lae questions --as-message` words them for the owner plainly, or with a greeting for a client, and every question offers keeping it open. Technical questions are never for the owner: decide them yourself and record a decision.

## 3. Ask once
One message: a 3–5 line summary of what you understood, the requirements as a numbered list, the questions numbered with your recommendation. For a client's questions, offer `lae questions --for <slug> --as-message` as a message the owner can forward.

## 4. Answers
- `lae answer XX-Q1 "2 hours" --by dana --via email --session <host:id> --quote "<their words>"`. A client's answer says how it was given. When the owner answers for the client: add `--for dana`. Never record your recommendation as someone's answer.
- "Go with your recommendations": `lae answer XX-Q1 --assumed`. Deliberately unresolved: `lae answer XX-Q1 --keep-open`.
- Then revise the affected requirements and add a line under `## Change log`.

## 5. Agreement
When the owner (or the client who decides) agrees: `lae freeze XX spec --by <slug> --via chat --session <host:id> --quote "<their words>"`; `--only XX-6,XX-7` when they agreed only those (the new ones of a change). Say which version was agreed and what's still assumed or open. An answered question agrees the requirements it `affects`, and an approved plan the ones its steps cover; nothing ever agrees what adoption wrote about existing work, which the owner confirms on its own. A copy for the client: `lae export XX --for-client`.

Moving a feature along (`idea`, `defining`, `agreed`, `planned`, `building`, `paused`, `dropped`) is the owner's statement too: `lae stage XX building --by owner --via chat …`. A feature adoption found already built and live keeps the stage it has when you extend it: the page words its status from its requirements (built ones as built, new ones as being agreed or built), so don't move it back or ask the owner to.

## 6. Changing something agreed
1. `lae impact XX-3`; tell the owner in plain words what else changes, including checks that will need re-running and confirmations that will no longer count.
2. Edit the requirement, set `agreement: changed`, and add a change-log line with the source.
3. Freeze a new version once it's agreed again.

Withdrawn agreement before work started: `lae unfreeze XX spec v<N> --by <slug> --via …`. After work started, treat it as a change. Dropping a requirement: `lae drop XX-3 "<why>" --by <slug> --via …`.

## Ideas from the web app
They arrive as features with `stage: idea` (the digest lists them). Draft them in this mode and tell the owner the proposal is ready to look at.
