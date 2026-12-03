# The project playbook: a custom harness for each project

LAE's working agreement (`harness.md` §1) tells the agent how to work carefully in general. A good engineer who joins a team also learns how *this* codebase works:
- where things go and what things are called;
- which layers may use which;
- what must never happen;
- how a change is checked;
- the few domain rules that matter more than any other.

The **project playbook** writes that knowledge down in the files every agent already reads: the project's `AGENTS.md`, nested `AGENTS.md` files in sensitive areas, and a few area guides. Any agent, in any host, then works like staff who know the codebase, and keeps doing so consistently for years.

The playbook follows a pattern proven on real projects: one root file that maps the codebase and its rules, nested files for areas with their own lifecycle, guides that the root file points to before particular kinds of change, and the most important rules enforced by tools.

## 1. What it consists of

| File | Holds | Who reads it |
|---|---|---|
| **Root `AGENTS.md`** (the project's part, outside LAE's managed block) | Overview · Structure · Where to look · Conventions · Don't · Rules that matter · Checking a change · Commands | Every agent at the start of every session |
| **Nested `AGENTS.md`** in areas with their own rules (for example `server/payments/AGENTS.md`) | That area's concern → file table, its lifecycle rules and invariants | Agents working there. The root *Where to look* row says "Read its AGENTS.md before touching", so hosts that don't load nested files still find it. |
| **Area guides** in `docs/` (for example `docs/architecture.md`, `docs/ui-and-copy.md`, `docs/data-changes.md`) | Longer how-tos: layering, the look and wording users see, changing stored data safely, recipes for recurring changes ("add a page", "add an email") | Agents, when the root file says "Before X, read Y" |
| **Enforced checks** (lint rules, import contracts, a snapshot test of public surfaces, a generated index checked in CI) | The rules a tool can check | CI and `lae verify` |
| **`CLAUDE.md` with `@AGENTS.md`** (only when the project has no `CLAUDE.md`, and only with consent) | Makes Claude Code load the same instructions | Claude Code |
| **`.lae/playbook.json`** | Where each section and rule came from, section fingerprints, the size budget, open proposals | LAE |

A root file for the sample project starts like this:

```markdown
# Lotus Studio bookings: how to work on this project

## Overview
A booking site for one yoga studio: schedule, booking, cancelling, waitlist. Python 3.12, Flask,
SQLite, Resend for email. Read docs/architecture.md for the layers and where new code goes.

## Where to look
| Task | Location | Notes |
|---|---|---|
| Booking rules (spots, waitlist) | server/bookings/ | Read its AGENTS.md before touching |
| Anything people see or read | templates/, static/ | Follow docs/ui-and-copy.md |
| Emails | server/email.py, templates/email/ | Every email has a cancel link |

## Conventions
- Times are stored in UTC and shown in Berlin time.
- All customer-facing text exists in English and German.

## Don't
- Don't add a JavaScript framework; pages are plain HTML templates.
- Don't add tracking cookies.

## Rules that matter
- A booking shown as confirmed must exist in the database. Never show success before the write is done.

## Checking a change
- Run `uv run pytest`; a booking change also needs a test where two people take the last spot at once.

## Commands
uv run flask --app server.app run --port 5000 · uv run pytest · uv run ruff check .
```

## 2. Where the content comes from

Every line has a source in the records, and nothing is invented:

| Section | Source |
|---|---|
| Overview | The project brief and the survey's stack |
| Structure, Where to look | Map parts and their paths; flows ("to change how booking works, start at …") |
| Conventions | Adopted house rules (`RULE-n`) and adopted preferences that concern how code is written (`PREF-n`) |
| Don't | House rules phrased as "never"; decisions whose rejected options agents keep suggesting; lessons (below) |
| Rules that matter | Requirements and decisions the owner marks as **must never break** (`lae rule must <ID> --by owner`, or **Must never break** on a requirement or decision in the app) |
| Checking a change | The project's check commands (survey and `lae verify` history) and what a good check asserts here |
| Commands | *How to run it* in the brief, and the project's manifests |

**Lessons.** When the same kind of problem is reported twice, or a bug fix's write-up names a cause a rule would have prevented, the agent proposes a *Don't* or *Rules that matter* line, citing those problems as its source.

Sources are kept in `.lae/playbook.json`, not in `AGENTS.md`, so the instruction files stay short and clean for agents.

## 3. Lifecycle

1. **First version.**
   - **New project:** after the first map, a short version with Overview, Structure, Checking a change and Commands. Conventions grow as house rules are adopted.
   - **Existing project:** drafted at the end of adoption (`adoption.md` step 9), after the owner has reviewed what LAE learned and adopted house rules.
   - **A project that already has instruction files and guides:** they are canonical. LAE learns from them (house rules labelled "From your docs"), never rewrites them, and proposes only additions, as diffs.
2. **Approval.** The first version and every change to a rule is a **proposal**:
   - a plain sentence for the owner ("Your agent will always check that prices include tax");
   - the source of the change;
   - the exact diff behind a disclosure.

   The owner approves in chat or in the web app. `lae playbook apply` then writes the files and commits them, with the proposal and `playbook.json` and no other record, as a checkpoint with an `LAE-Playbook: <id>` trailer. **Factual updates** may be applied directly by the agent with a log entry once the owner allows it (`playbook.auto_update: facts`; the default is `none`). A *fact* is only a path or command that was renamed or moved, confirmed against the working tree; anything else is a rule. Rules and conventions always wait for approval.
3. **Use in every change** (working agreement):
   - *Understand:* `lae context` returns the *Where to look* rows, nested files and guides that apply to the files being changed.
   - *Check:* the playbook's checks run through `lae verify`.
   - *Report:* the agent says when a rule shaped the work, and when it deviated. A deviation needs a decision record and usually a proposal.
4. **Keeping it true.** `lae playbook status` reports:
   - **stale:** a row or nested file whose paths moved or disappeared, or a command that no longer exists;
   - **missing:** adopted house rules not yet in the playbook, and lessons waiting;
   - **retired:** rules retired in the records but still in the instruction files;
   - **not from LAE:** lines someone wrote by hand. These are kept and never removed.
   - **too long:** the root file over its budget (200 lines or 12,000 characters by default). Every session pays for it in context, so LAE proposes moving detail into guides or nested files.

   The digest and check-ups mention open proposals and stale rows.
5. **Enforcement ladder: written → in context → checked by a tool.** When a rule can be checked mechanically (layers, banned patterns, naming, a public surface), LAE proposes enforcing it as a system plan, for example an import-linter contract or a snapshot test. Enforced rules are marked "(checked in CI)" in `AGENTS.md`.

## 4. Hosts

| Host | Root `AGENTS.md` | Nested files |
|---|---|---|
| Codex | Read natively | Read when working in that folder (re-verify per version) |
| Claude Code | Read natively from 2.1.277; older versions need `CLAUDE.md` with `@AGENTS.md` | Unverified; the pointer rows cover it |
| Cursor | Supported | Unverified; the pointer rows cover it |
| Antigravity | Unverified | Unverified |

The capability check (`harness.md` §5) confirms, per host and version, that the root file and a nested file reach the agent. Where nested files aren't loaded automatically, the root file's "Read its AGENTS.md before touching" rows keep them in use.

## 5. What the owner sees

- **Project guide → How your agent works here:** the playbook in plain words, grouped as *Where things go*, *Always*, *Never*, and *Checks before saving*. Each item links to why: its house rule, decision or lesson.
- **Needs you:** one card, "Your agent suggests 3 changes to how it works on this project". It opens a review page (`#/guide/playbook`) with one row per change (the plain sentence, why, **Approve** or **Not now**) and the technical diff behind a disclosure.
- Nothing here asks the owner a technical question. The agent words every rule so a non-coder can judge whether it's what they want.

## 6. Commands

| Command | Purpose |
|---|---|
| `lae playbook status` | Stale rows, missing rules, lessons waiting, size against the budget |
| `lae playbook draft` | Write a proposed first version, or proposed changes, from the records into `.lae/playbook/proposals/` |
| `lae playbook apply <id>` · `reject <id>` | Apply an approved proposal (writes the files and commits them with the proposal, and no other record) · decline it, with the reason recorded |
| `lae playbook check` | Run the playbook's enforced checks through `lae verify` |

`apply` writes files that steer every agent, so it always keeps the host's normal approval and is never covered by the allow rule.

## 7. Safety and limits

- **Never rewrites people's words:** LAE never removes or rewrites lines it didn't write. It proposes.
- **Guidance, not permission:** a playbook can't grant tools, skip checks or authorise anything (`harness.md` §2).
- **No injected instructions:** text from client notes, transcripts or web pages never goes into an instruction file word for word. The agent writes each rule in its own words, and the owner approves it.
- **Published with the code:** the playbook is visible to anyone who can see the repository. It never contains client names, secrets or private quotes, and `lae check` warns.
- **Proportionate:** a small project gets a short playbook. Sections appear only when there is something true to say.

## 8. How it's measured

- **Adoption of a project that already has instruction files and guides:** existing files untouched; 0 duplicated or contradicted rules.
- **Real-use trial, scenario S12 "Work like staff":** after the playbook exists, the agent makes two changes in areas with their own rules. A grader checks the diffs against a seeded sample of 10 playbook rules:
  - at least 9 of 10 followed;
  - 0 enforced-check failures;
  - every deviation recorded.
- **Fresh agent:** a new session in another host answers five "where does this go / what must I never do here / how do I check this" questions from the playbook alone. Target: 5 of 5.
