# Information model and file formats

This file specifies what LAE stores and how. Everything lives as plain text in a `.lae/` folder in the owner's project, tracked by git. The web app, the CLI and the skills are all views over these files, and every write goes through the CLI's core functions, so the rules here hold everywhere.

## 1. The pieces and how they connect

| Plain name (what the owner sees) | What it is | Where it lives |
|---|---|---|
| **Project brief** | What we're building, for whom, what success means, limits, people, how to run it, accounts and costs, standing preferences and house rules | `.lae/project.md` |
| **Feature** | Something users of the software can notice ("Online booking"). The hub for everything about it. | `.lae/features/<slug>/feature.md` |
| **Requirement** ("what it should do") | One thing a feature must do, in plain words, with check steps | A block in `feature.md` |
| **Question** | Something only the owner, the client or the team can answer | A block in `feature.md` or a `plan.md` |
| **Plan** | How a feature will be built (feature plan), or how the system will change (system plan) | `features/<slug>/plan.md` or `.lae/plans/<slug>/plan.md` |
| **Agreed version** | A frozen copy of an agreed spec, an approved plan or an approved flow | `versions/…-vN.md` |
| **Client note** | A call, meeting, email, document or request made in chat that requirements came from (the owner's own requests too) | `.lae/sources/SRC-….md` |
| **Decision** | An important choice, who made it, and the reason (or that it's unknown) | `.lae/decisions/DEC-….md` |
| **Preference** / **house rule** | A standing instruction from the owner / a convention the project already follows | Blocks in `project.md` |
| **Log entry** ("activity") | One piece of work: what changed, what was checked, how to try it | `.lae/log/LOG-….md` |
| **Release** | A version that went live, and where | A log entry of type `release`, plus a git tag |
| **Evidence receipt** | What `lae verify` ran, its result, and the exact code it tested | `.lae/evidence/EV-….json` |
| **Checkpoint** | A git commit made by `lae checkpoint`: code and log entry together, with `LAE-` trailers | git history |
| **Part** | A part of the system ("Booking server"): its purpose and connections | `.lae/map/parts/<slug>.md` |
| **Flow** | How one action moves through the system, or a procedure people follow | `.lae/map/flows/<slug>.md` |
| **Study** | The agent's research on one technical question, laid out for the owner: criteria, options, a recommendation, a walkthrough and evidence; adopting it records a decision (§20) | `.lae/studies/<slug>/` |
| **Workflow** | A job the project keeps needing, as steps the owner approved, optionally installed as a project skill (`workflows.md`, §21) | `.lae/workflows/<id>/` |
| **Adoption record** | What LAE learned when it joined an existing project, and the project's health findings | `.lae/adoption.md` |

```mermaid
flowchart LR
  SRC[Client note / chat] -->|source of| REQ[Requirement]
  REQ -->|part of| FEAT[Feature]
  FEAT -->|built by| PLAN[Plan]
  PLAN -->|step covers| REQ
  PLAN -->|uses| DEC[Decision]
  LOG[Log entry] -->|delivers / checks| REQ
  LOG -->|cites| EV[Evidence receipt]
  LOG -. trailer .-> GIT[(checkpoint commit)]
  REQ -->|implemented in| PART[Part]
  DEC -->|about| PART
  FLOW[Flow] -->|passes through| PART
  Q[Question] -->|affects| REQ
```

Two rules hold this together:
1. **Every requirement says where it came from:** a client note, the owner's words in a chat, the code or history (for an adopted project), or "agent assumption".
2. **Every claim that something works points to proof:** an evidence receipt, an agent's written report, or a person's confirmation. The app always shows which.

## 2. Folder layout

```text
.lae/
  lae.yaml                         # settings (§12)
  project.md                       # brief, people, how to run it, accounts and costs, preferences, house rules
  adoption.md                      # only for adopted projects (§15)
  features/online-booking/
    feature.md
    history.md                     # older confirmations and history lines, moved out of feature.md (§18)
    plan.md
    versions/spec-v1.md  versions/plan-v1.md
  studies/waitlist-offers/         # study.md, optional demo.html and figures/ (studies.md)
  workflows/release-the-site/      # workflow.md, SKILL.md, versions/v1/ (§21)
  plans/nightly-backups/
    plan.md  versions/plan-v1.md
  sources/SRC-261128-K2QD-kickoff-call-with-dana.md
  decisions/DEC-261129-4H7M-store-bookings-in-sqlite.md
  log/2026-12/LOG-261201-7KQ2-cancel-up-to-12-hours.md      # filed by month
  evidence/2026-12/EV-261201-3MXA.json     # receipts only, filed by month; full output stays local (§13)
  attachments/                     # screenshots the owner attaches to problem reports (§6.1)
  inbox/IN-261201-Q7RM.md          # owner requests the agent hasn't handled yet (§18)
  reports/REP-261201-2HKD.md       # each progress report as it was sent to a client (§10)
  playbook.json                    # sources and fingerprints of the project playbook (playbook.md)
  playbook/proposals/PB-….md       # proposed playbook changes waiting for the owner
  map/
    overview.md
    parts/booking-server.md
    flows/book-a-class.md
    flows/versions/book-a-class-v1.md
```

**Filed by month:** log entries and evidence receipts go in `YYYY-MM/` folders, so a project with thousands of them stays easy to browse on GitHub. IDs don't change, and LAE finds records by ID wherever they are.

**Why features are folders:** a feature's requirements, questions, plan and versions are read and changed together, and a client or teammate browsing the repository finds them in one place, as in Spec Kit and Kiro. **Everything else is flat,** because it is written often, spans features, and is found by date and search.

## 3. IDs, people and time

| Thing | ID | Example |
|---|---|---|
| Feature | folder slug + a 2–4 letter key fixed at creation | `online-booking`, `BK` |
| Requirement / question / plan step / system-plan goal | `<KEY>-<n>` / `<KEY>-Q<n>` / `<KEY>-S<n>` / `<KEY>-G<n>` | `BK-4`, `BK-Q1`, `BK-S2`, `BU-G1` |
| System plan | folder slug + key | `nightly-backups`, `BU` |
| Preference / house rule / learned item / health finding | `PREF-<n>` / `RULE-<n>` / `LEARN-<n>` / `HEALTH-<n>` | `RULE-1` |
| Decision / log entry / client note / evidence | prefix + `YYMMDD-XXXX` (4 random Crockford base32 characters) | `DEC-261129-4H7M` |
| Part / flow | slug | `booking-server` |
| Person | short slug declared in `project.md` | `owner`, `dana` |

- **Numbering:** `lae next <KEY>` hands out numbers. If two branches create `BK-7`, git conflicts in that file and `lae check` reports the duplicate.
- **People:** records always name people by slug, never "you". The web app shows the person matching `me` (in local settings, defaulting to the owner) as "you".
- **Time:** every timestamp is ISO 8601 with an offset. Ordering against git uses commit times on the current branch.

## 4. Block format and field grammar

Requirements, questions, plan steps, goals, preferences, house rules, learned items and health findings are **blocks**: a heading `### <ID> · <title>` followed by `- field: value` bullets. List fields hold one item per indented `-` line. Inside quotes, `"` is written as `\"`. LAE parses blocks strictly and reports errors with file and line.

| Field | Grammar | Example |
|---|---|---|
| **source** | `note <SRC-ID> "<quote>" <person>` · `chat <host>:<session> "<quote>" <person>` · `code <path>[:<lines>]` · `git <commit>[..<commit>]` · `doc <path>[#<anchor>]` · `agent` | `note SRC-261130-P8RT "12 hours is enough notice for us" dana` |
| **confirmations** (list) | `<time> <person> works\|problem via <app\|chat\|email\|call\|message\|in-person> on <place> hash:<text-hash> ["<note>"] [image:<attachment>] [recorded <session> quote "<their words>"] [seen <time>] [retracted <time> "<why>"]` | `2026-11-30T18:20+01:00 owner problem via app on live hash:3f9a… "Book button hidden behind the cookie banner" image:BK-6-1.png` |
| **history** (list) | `<time> <created\|changed\|agreed\|dropped\|restored> [<ref>] ["<note>"]` | `2026-11-30T10:00+01:00 changed SRC-261130-P8RT "24 hours → 12 hours"` |
| **answered** | `<time> <person> via <channel> [for <person>]` | `2026-12-01T15:02+01:00 dana via email` |
| ID lists | comma-separated | `BK-4, BK-5` |

**Text hash.** A requirement's text hash is the SHA-256 of its normalised title plus check steps. Normalised means Unicode NFC, line endings as LF, surrounding whitespace trimmed and runs of spaces collapsed, so the same text hashes the same on Windows, macOS and Linux. Every check (§10) and every confirmation stores the hash it applied to. A changed requirement is therefore detected from the text itself, not from hand-written history.

## 5. Project brief (`project.md`)

```markdown
---
kind: project
name: Lotus Studio bookings
summary: A website where people see the class schedule, book a spot and cancel if plans change.
built_for: client                 # myself | client | team
people:
  - {id: owner, name: Maya, role: builder, approves: [plans]}
  - {id: dana, name: Dana Weber, role: client, approves: [requirements]}
status: active
---
## In one sentence
## Who it's for
## What success looks like
## Must-haves and limits          (budget, deadline, devices, hosting, languages)
## Not doing
## What it needs to run          (what must exist for it to run: the runtime and its version; the libraries and
                                  how they're installed; every setting and secret by NAME, what it's for and where
                                  it's set, never a value; outside services and accounts; model or data files.
                                  `lae survey --environment` lists what the files show. Commands: How to run it;
                                  the live place: Going live)
## How to run it                  (the commands to start it and run the tests on this computer: plain steps for
                                  the owner, then the exact commands. What they need: What it needs to run)
## Going live                     (where it runs live and how a change gets there; how a release is made and rolled back; where the data lives,
                                  how it's backed up and how a backup is restored; the checklist before a release)
## If something breaks            (what the owner tells the agent, what the agent does first, who to tell)
## Accounts and costs             (one line per outside service: what it's for, whose account, where its keys live,
                                  monthly cost, renewal or expiry date)
## Words we use                   (the glossary the web app shows on hover)
## Standing preferences and house rules
### PREF-1 · All customer-facing text in English and German
- status: adopted                 # proposed | adopted | conflicting | retired
- source: chat claude-code:afbf5db4 "everything the customers see should be in both languages" owner
- scope: website
### RULE-1 · Times are stored in UTC and shown in Berlin time
- status: proposed
- source: code server/db.py
- seen_in: server/db.py, templates/schedule.html
- plain: Class times show in Berlin time wherever people look   # required for a house rule: what it means for the owner
```

- **Accounts and costs:** never holds a key or password, only where it lives ("in the hosting dashboard, owned by Dana").
- **Preferences and house rules live here, not in a host's own memory,** so they survive a change of agent or host. The working agreement tells the agent so (`harness.md` §2).
- **Adoption:** a preference or house rule the agent infers is `proposed` until the owner adopts it. Adopted project-wide ones appear in every digest; area-specific ones come with `lae context` for that area. The owner can mark a requirement or decision **must never break** (`must: true`), which puts it in the playbook's *Rules that matter*. Contradicting ones are `conflicting`, and adopting one of them requires retiring the other. Nothing is written into `AGENTS.md` unless the owner asks.

## 6. Feature (`features/<slug>/feature.md`)

```markdown
---
kind: feature
key: BK
title: Online booking
summary: Visitors reserve a spot in a class from the website and can cancel if plans change.
stage: building     # idea | defining | agreed | planned | building | paused | dropped   (set by people; once every requirement is built, the status shows what was built instead)
priority: must
for: [visitors, studio staff]
parts: [website, booking-server, database, email-sender]
sources: [SRC-261128-K2QD, SRC-261130-P8RT]
created: 2026-11-28T16:10:00+01:00
---
## Why
## How people will use it
## What it should do            (requirement blocks)
## Not included
## Open questions               (question blocks)
## Change log
```

- **Versions are files,** so there's no counter field to drift.
- **"Done" is calculated:** a feature shows **Done** only when every agreed requirement is *Confirmed* or *Checked · evidence attached*, **and a person has confirmed at least one of them.** Automated checks alone give **Built and auto-checked · nobody has tried it**. Otherwise it shows **Built · n only reported**, or the most serious requirement status.

### 6.1 Requirement fields

| Field | Values |
|---|---|
| `agreement` | `draft` · `agreed` · `changed` (agreed, then changed, not yet re-agreed) · `later` · `dropped` |
| `priority` | `must` · `should` · `could` |
| `source` | §4 grammar. `agent` shows as **Agent assumption** until someone agrees to it. |
| `check` | Numbered plain steps a non-coder can follow; also the basis for automated tests |
| `parts` | Where it lives, for people and the map |
| `paths` | **Implementation paths**, a list. `lae checkpoint` keeps the ones a requirement has and adds the files its checkpoint saved that belong to the requirement's parts (its own `parts:`, else its feature's); with no parts named and no paths yet, the checkpoint's files are its first paths. The agent may add a path; it never removes one silently. Used for staleness (§6.2). |
| `confirmations` | §4 grammar; every entry kept, so problem history survives. An optional screenshot is stored in `attachments/` (tracked, so the owner is told; `--local` keeps it out of git). |
| `history` | §4 grammar |

### 6.2 Delivery status: an ordered decision table

The CLI computes status. **The first rule that matches wins.** Definitions:

- **Check:** an entry for R in a finished log entry's `checked`, with R's text hash in the entry's `stamp`.
- **Committed check:** a check whose checkpoint commit (found by trailer, or by the commit that first contains the log file, §10) is an ancestor of `HEAD`.
- **Receipt:** an evidence receipt covering R, with exit code 0, **from a recognised test runner that ran at least one test** (§10), that tested exactly what was committed: every file the receipt recorded (`files`: R's paths and anything changed but uncommitted when it ran) is in the checkpoint commit exactly as tested. `lae checkpoint` refuses to save work whose evidence ran with files it wouldn't save as tested. A receipt from any other command (a script, `true`) counts only as a written report.
- **Failing receipt:** the newest failing run for R, with no passing run of a recognised test runner after it (a passing script or `true` doesn't clear a failure).
- **Later change:** a commit on this branch after the commit that recorded the check or confirmation (by history order; for a confirmation not yet committed, by time, where a commit in the same second counts as later), that touched any of R's `paths` (with no `paths` yet, any file its parts' `paths:` globs name, matched against the files the commit changed, deleted or moved away, so removing R's code counts as a change). Changes to **project-wide paths** (`staleness.global_paths`: lockfiles, manifests, migrations, settings) count for every requirement whose proof is a receipt, and for confirmations older than `staleness.confirm_max_age_days`. LAE's own records (`.lae/`) are never project-wide paths, even where a pattern names them (a part called Settings has the page `.lae/map/parts/settings.md`).
- **Re-check:** a passing receipt for R that tested exactly the content the latest later change committed, usually from `lae verify --recheck --affected` just before that checkpoint.

| # | Status (plain label) | Rule |
|---|---|---|
| 1 | **Undone** | The checkpoint that last delivered R was reverted by an `LAE-Reverts` commit, and nothing delivered R since |
| 2 | **Problem reported** | The latest confirmation is `problem`, and no committed check of R is newer |
| 3 | **Check now fails** | Failing receipt, and no person has confirmed R since it ran |
| 4 | **Checked · not saved yet** | The newest check of R is stamped with R's current text hash, but its checkpoint commit doesn't exist yet (checkpoints set to "ask" or "off") |
| 5 | **Needs re-check** | R's text hash differs from the hash on its latest committed check or confirmation |
| 6 | **Confirmed** | The latest confirmation is `works`, its hash matches, and there's no later change since it. A `works` the agent recorded for the owner from a chat counts only once the owner has checked it (§16); until then it shows as **Reported working** |
| 7 | **Confirmed · still passing** | As 6, but with later changes, and a re-check passed after them |
| 8 | **Checked · evidence attached** | The latest committed check has a receipt, and there's no later change (or a re-check passed after it) |
| 9 | **Reported working** | The latest committed check has no receipt (the agent's written report), and there's no later change |
| 10 | **Worked before later changes** | A committed check or `works` confirmation with a matching hash exists, but later changes happened and no re-check passed since |
| 11 | **Being built** | An `in-progress` log entry delivers R, or test runs cover R before anything built or checked it (a test written first fails until the code exists) |
| 12 | **Built, not checked** | A committed, finished log entry delivers R, or (adopted project) code implementing R exists but nothing has checked it |
| 13 | **Planned** | A step in the latest approved plan covers R |
| 14 | **Not started** | Otherwise |

**Why staleness stays narrow.**
- `paths` are the files that actually implemented R, not whole parts, so routine work elsewhere doesn't turn R amber.
- When work does touch R's files, step 7 of the working agreement runs `lae verify --recheck --affected` before the checkpoint. That re-runs the stored receipts whose paths changed, so a still-passing check stays green ("Confirmed · still passing" or "Checked · evidence attached").

**Every proof says how old it is and where it was seen.** The app shows "Confirmed by Dana · 14 months ago · on the live site" and "5 automated tests passed · 3 days ago · on Maya's computer". Each requirement also shows whether the work is live (`§19`).

**What an automated check covers.** A receipt lists which of R's check steps its tests exercise (`steps`, written by the agent when it runs `lae verify --steps 1,2,4`). Steps no receipt covers are shown as **not checked automatically**, so "5 tests passed" never implies more than it proved.

The labels follow `UI-CLARITY-REQUIREMENTS.md` §2.6. Reported, evidence attached and confirmed are never merged. Agreement and delivery stay separate: rows show agreement only when it isn't plainly "agreed".

### 6.3 Questions

```markdown
### BK-Q1 · How long should a waitlisted person have to take a freed spot?
- for: dana                       # a person slug, or `team`
- status: open                    # open | answered | assumed | kept-open | dropped
- affects: BK-5
- options:
    - 1 hour | Spots refill fast, but people at work may miss it.
    - 2 hours | Long enough to see the email, short enough to refill the spot. | recommended
    - Until 3 hours before class | Fair to the person offered, but the spot may stay empty.
- asked: 2026-12-01T09:00+01:00 email
- answer:
- answered:
```

| Status | Meaning |
|---|---|
| `answered` | The person asked answered; `answered` says how. `for <person>` means the owner answered on the client's behalf ("You answered for Dana"). |
| `assumed` | The owner said "go with your recommendations"; shown as **Agent assumption** |
| `kept-open` | Deliberately unresolved; survives every revision |

- Questions to the owner or client are *what/why* questions only; the agent decides *how* and records a decision.
- A recommendation is never pre-selected as a client's answer.
- Answers given in chat are recorded with `lae answer` (§16), so they look the same as answers from the web app, with `via chat`.

## 7. Plans

```markdown
---
kind: plan
key: BK                    # a feature key, or a system plan's own key
title: How we'll build online booking
summary: A Book button on each class, bookings saved on the server, confirmation emails, a waitlist.
scope: feature             # feature | part | project
parts: [website, booking-server]
---
## In short                (plain, 3–6 sentences)
## What will change for users
## Goals                   (system plans only: goal blocks <KEY>-G<n> with check steps)
## Cost                    (money, time and anything hard to undo)
## Approach                (technical)
## Steps                   (step blocks: covers, size, optional `status: skipped "<why>"`)
## Decisions in this plan
## Risks
## Open questions
## Change log
```

- **Step status** comes from the log entries listing the step: **To do**, **Doing**, **Done, not all checked**, **Done and checked**.
- **Ready to approve** once it says what it does (`summary` or In short), has at least one step, and says what it costs (a cost, "none", or what isn't known yet). Until then it's **Being written** (in `lae status` too, never "waiting for your go-ahead"), and `lae freeze <KEY> plan` refuses it, so an empty template never collects a go-ahead.
- **Feature plan or system plan?** If users of the software would notice the change, it's a feature plan. If only the system changes (backups, upgrades, cleanup), it's a system plan, shown on the pages of the parts it touches.

### 7.1 Versions

| Action | Command (run by the agent or through the web app) | File written |
|---|---|---|
| Requirements agreed | `lae freeze BK spec --by dana --via email` | `features/<slug>/versions/spec-vN.md` |
| Plan approved | `lae freeze BK plan --by owner --via app` | `…/versions/plan-vN.md` |
| Flow approved | `lae freeze book-a-class flow --by owner` | `map/flows/versions/<id>-vN.md` |

- **What a frozen file records:** `version`, `frozen_at`, `frozen_by`, `via`, `sha256`, and a snapshot of open, assumed and kept-open questions. Freezing a spec stamps included `draft` requirements as `agreed`.
- **Frozen files are never edited;** `lae check` fails on a hash mismatch. `lae diff` compares versions in plain terms, and `lae show <KEY> --version N` shows any agreed version (the web app can export it for the client).
- **Withdrawing (W1):** until the agent has acted on an approval or agreement, `lae unfreeze <KEY> <kind> vN --by <person>` withdraws it. The frozen file stays, marked `withdrawn`, and the history line explains. After the agent has started, a change of mind is a change request (a new version).
- **Who agrees and approves:** the owner, or someone `project.md` lists with `approves: [requirements]` (a spec), `[plans]` or `[flows]`; the same goes for withdrawing. Anyone else's word is refused with nothing changed, for the agent to pass on to the owner. Accepting a proposed decision (`lae decision accept`) takes `approves: [decisions]`.
- **Agreement and approval are documentary,** never a permission system.

## 8. Client note (`sources/SRC-….md`)

```markdown
---
id: SRC-261128-K2QD
kind: source
title: Kick-off call with Dana
type: call                 # call | meeting | email | chat | document | other
at: 2026-11-28T15:00+01:00
people: [dana, owner]
summary: Dana wants online booking with a waitlist, no customer accounts, and payments before January.
features: [online-booking, payments]
raw: local                 # tracked | local | none
---
## Summary
## What was said            (direct quotes, with who said them)
## Requirements from this
## Questions raised
```

The owner's own request is saved as a note too (`type: chat`, `people: [owner]`), so its exact words stay with the requirements; the page heads it *Your request*, never *From the client*. A note's title is the request itself (“Show how long an order waited”), not who asked. Raw client files stay outside git by default (§13).

## 9. Decision (`decisions/DEC-….md`)

```markdown
---
id: DEC-261129-4H7M
kind: decision
title: Store bookings in one database file (SQLite)
status: accepted           # proposed (waiting for the owner: `lae new decision --status proposed`) | accepted | replaced | rejected | withdrawn
decided_by: agent          # a person slug, `agent`, `team`, `unknown`, or `found`: already in the code or docs when the agent recorded it (`lae new decision --found`); empty while proposed
decided_at: 2026-11-29T10:12+01:00
learned_from:              # code [<path>] | git <commit> | chat <session> | doc <path> | study <STU-ID>  (`--found` writes `code`)
reason:
  origin: given            # given | added-later | agent-draft | unknown | study
  by: agent
  at: 2026-11-29T10:12+01:00
  reviewed_by:
summary: All bookings are saved in a single database file on the server.
for_you: No database bill. Plenty for one studio; worth revisiting if you open more locations.
features: [online-booking]
parts: [database]
sessions: [claude-code:afbf5db4-…]
replaces: []
replaced_by: []
---
## Why                     (the reason in plain words; its source is `learned_from`, never the reason's first words)
## Options we considered   (real alternatives only)
## What it means later
## Revisit if
## Technical details       (libraries, versions, files: shown behind a Technical detail disclosure)
```

| `reason.origin` | Shown as |
|---|---|
| `given` | "Reason given at the time" |
| `added-later` | "<Person>'s reason · added later" |
| `agent-draft` | "Agent draft · added later", plus "· kept by <person>" when `reviewed_by` is set |
| `unknown` | "Original reason unknown" |
| `study` | "From the study, adopted by <person>" ("by you" for the owner): `lae study adopt` wrote it, and the study's reasoning is its reason |

- **Agent drafts:** an agent draft stays `agent-draft` when kept. A person who rewrites it makes it `added-later`.
- **Nothing becomes `given` afterwards,** and drafting never overwrites a given, person-written or study reason.
- **Proposed** (`status: proposed`): a choice the agent recorded for the owner to accept, with `decided_by` and `decided_at` empty and `created` set. `lae decision accept <DEC> --by <person> --via <channel>` records their yes as a statement (§16): `status: accepted`, `decided_by` the person, `decided_at` the time. The agent never accepts one itself; disputing the acceptance makes it proposed again.
- **A decision adopted from a study** (§20) also carries `requirements` (what the study served), `study_option` (the option chosen), `study_fingerprint` (the study as the owner saw it) and, when the recommended option was chosen, `confidence` and `confidence_why`. *Why* says where it came from, *Options we considered* has each option's consequences and the ones ruled out, *What it means later* says what undoing takes (and, for the volatile facts the chosen option rests on, the oldest date they were researched), and *Revisit if* lists the chosen option's signs.
- **Withdrawn** (`status: withdrawn`, with `withdrawn: <time> <person> "<why>"`): the owner set its study aside and withdrew it, or said they never adopted it. Plans that cite it are flagged for the owner to check: a line under `flagged:` in their frontmatter, outside the text the owner approved, and an inbox item with the reason (`request: plan-flagged`), which the owner sees among what's waiting for the agent. Nothing else is changed or unapproved. If the owner says the withdrawal wasn't said, the decision stands again and the flags and their inbox items are cleared.
- **Found decisions** (`decided_by: found`) show as "Found in the code", as decisions written before adoption's baseline do (`adoption.md`).
- **What deserves a decision record:** lasting choices with real alternatives:
  - technologies and paid services
  - data storage
  - system structure
  - behaviour users notice
  - security and privacy trade-offs
  - deliberately not doing the obvious thing

## 10. Log entry, checkpoints and evidence

```markdown
---
id: LOG-261201-7KQ2
kind: log
title: People can cancel up to 12 hours before class
type: [feature]            # feature | quality-of-life | bug-fix | performance | refactor | migration | research |
                           # experiment | incident | security | operations | docs-and-tests | data-ml | release | <project-defined>
outcome: done              # in-progress | done | partial | abandoned | inconclusive | no-code-change
origin: work               # work | history (learned from an existing project, adoption.md)
summary: Booking emails now have a Cancel link that works until 12 hours before class.
features: [online-booking]
delivers: [BK-4]
checked: [BK-4]
evidence: [EV-261201-3MXA]
steps: [BK-S3]
flow: book-a-class@v1
workflow: release-the-site@v1   # the workflow this work used (`lae log set --workflow`, §21)
decisions: []
parts: [website, booking-server]
sessions: [claude-code:afbf5db4-…]
started: 2026-12-01T10:20+01:00
stamp:                     # written by `lae checkpoint`; never by hand
  at: 2026-12-01T11:05+01:00
  hashes: {BK-4: "sha256:…"}
release:                   # only for type: release
  where: https://lotus-bookings.onrender.com
  tag: v0.3.0
---
## What changed              (plain)
## Try it yourself
## How it was checked        (what ran, what was tried by hand, what wasn't checked)
## Technical details
## Problems and follow-ups
```

**Type-specific sections.**
- **`experiment`** adds **Question**, **Setup**, **Result** and **What it means**; `outcome: inconclusive` is a normal result.
- **`incident`** records **What happened**, **Who was affected and for how long**, **Why it happened**, **Evidence for the cause**, **What we did**, and **How we'll stop it happening again**. A new report starts `in-progress`. `started` is the report time. Add `began` only when the onset is known. Add `diagnosis: supported` when the cause section cites supporting evidence. Use `affected_requirements: [ORD-1]` for impact and `affected_flow: someone-orders@v1` for the flow in effect, or use its slug if the version is unknown. The affected requirements retain their existing delivery state. An outcome such as `inconclusive` closes the record while leaving the uncertainty visible.
  Add `recovery_case` with the case key to open that case inside the affected flow. Use `follow_up` for the IDs of related work or decisions.
- **`release`** fills in `release:` (`where`, `tag`, and `verified:` with the receipt of a check the agent ran against the live place, or nothing, which the app shows as **Reported live**).

**Progress reports sent to a client** are kept as `reports/REP-….md`: the date, who it went to, how, the version that was live, what it said about each requirement (`statuses`: each one's delivery status then, such as `ORD-1: evidence`; `live`: those working on the live site), and the text exactly as sent. The next report lists a requirement as working or being built only when its status, or whether it works on the live site, differs from the last one sent; after a report kept without `statuses`, it lists everything. Every known problem is listed in every report. Dropped requirements, and those of a dropped feature, never are.

**Checkpoints are git commits** (`harness.md` §4).
- `lae checkpoint <LOG-ID>` validates the entry, writes `stamp`, and commits staged code and the record together **as one operation**: if the commit fails (a pre-commit hook, signing, an identity problem), the stamp is rolled back and the reason is reported.
- The message has a plain subject and the trailers `LAE-Log`, `LAE-Delivers`, `LAE-Checked` and `LAE-Evidence`. `LAE-Log:` lines are recognised anywhere in a message, so squash merges that keep message bodies still work.
- When trailers are missing (a squash that dropped them, or a plain `git commit`), the checkpoint is the first commit on the branch that contains the log file. `lae check` warns that LAE fell back to this.
- `lae checkpoint` also updates the `paths` of each delivered requirement from the files in the commit.
- `lae undo <LOG-ID>` reverts code, keeps records, and commits with an `LAE-Reverts` trailer (status rule 1).

**Record commits.** Records changed outside a piece of work are committed by LAE as small `.lae/`-only commits with the trailer `LAE-Record: <action>`. Examples: answers, confirmations and approvals from the web app or from chat (`lae answer`, `lae confirm`). Each statement gets its own commit, so every one stays traceable; they're built in a temporary index and never include code. A record commit holds only the files that command or click wrote: someone's unsaved or staged edit to another record stays theirs, for the next checkpoint. With `checkpoints: off` they're left for the owner to commit. A confirmation counts as soon as it's written (it's a person's statement), but it's only safe once committed.

**Evidence receipts.** `lae verify --covers BK-4 -- <command>`:
- runs the command;
- writes a tracked receipt `.lae/evidence/EV-….json`:
  `{id, command (secrets redacted), cwd (relative to the repository), runner, tests, started, started_ns, ended, exit, summary, on, covers: {BK-4: {hash, files, steps}}, head, lae_version, output_sha256, output_bytes, recheck, superseded_by}`;
- keeps the full output in local state.

**Receipt fields that need explaining:**
- **`files`:** git's content hash of each file the test could have depended on: the covered requirement's `paths` plus every file changed but not yet committed when it ran (a requirement gets its `paths` at its first checkpoint, after the test). Status compares them, file by file, with the checkpoint commit. A difference means the code changed after the test, so the receipt doesn't count. An unrelated uncommitted file doesn't matter, because only the requirement's own paths are compared.
- **`started_ns`:** orders receipts that started in the same second.
- **`runner`, `tests`, `summary`:** the test runner LAE recognised from the command itself, never from its output (pytest, unittest, Jest, Vitest, Node's `node --test`, `bun test`, `deno test`, Go, Cargo, directly or through `uv run`, `npx`, `python -m` and the like, or a package's `test` script that is exactly one of them), and how many tests it reported ("5 automated tests passed"). An unrecognised command, or zero tests, gives "Check command succeeded" and counts as a written report, never as evidence.
- **`on`:** where the check ran: `local:<git user name>` ("on Sam's computer"; the machine's own name is never recorded) or a place from `lae.yaml` (§19).
- **`superseded_by`:** set when a newer receipt replaces this one; superseded receipts are never re-run.

**`lae verify --recheck [--affected]`** re-runs stored receipts that aren't superseded: all of them, or only those whose requirement's files changed since the receipt, counted as status counts them (its `paths`, or its parts' globs, and any project-wide path). It first prints the commands it will run, and runs only commands of a recognised test runner unless `--allow-any` is given (a tracked receipt must not become a way to run arbitrary commands). A command whose test file no longer exists is reported as "check no longer exists" and its receipt is superseded. It writes new receipts; a failure gives **Check now fails**.

`lae check` rejects:
- evidence IDs without a receipt;
- failing receipts cited as passing;
- receipts whose `cwd` leaves the repository.

When the output isn't on this machine, the app shows **Evidence recorded · output not on this computer**. A receipt records that `lae verify` ran; it is not a cryptographic attestation.

## 11. Map (`map/`)

```markdown
---
kind: part
id: booking-server
title: Booking server
parent: bookings           # the area or part it sits inside; empty for an area at the top
role: internal             # internal (default) | service | planned | support
summary: Takes bookings from the website, checks a spot is free, and saves them.
paths: ["server/bookings/**", "server/app.py"]
depends_on:                # what this part does with each part it reaches, said from its side
  - {id: database, label: saves bookings in}
  - {id: email-sender, label: sends confirmations through}
reviewed: {commit: 4f2a9c1, at: 2026-12-01T11:10+01:00, fingerprint: "sha256:…"}
---
## What it does          (2–4 plain sentences: what it does for people, what it is responsible for)
## What people can do here   (every entry point in its code, one per line: what people use, jobs, scripts)
- `/bookings cancel <booking>` — cancels a booking and frees the spot (Members)
- `POST /api/bookings` — takes a booking from the website (Anyone)
- every night — emails tomorrow's bookings a reminder
- `python scripts/export_bookings.py` — writes the month's bookings to a spreadsheet
## How it works          (technical, with the evidence for each connection: an import, a call, a URL)
## Key files
- server/bookings/views.py — takes a booking and checks the spot is still free
- server/app.py — starts the server and its routes
## Watch out for
```

- **Levels:** the map is read one level at a time. The top says what the software is made of, by kind, in **layers** (`layer:` on each part at the top): `entry` (the ways in: commands, pages, API routes, one part inside per natural group, such as a command's first word), `logic` (what it does: Features, with the topics inside as **areas** named by what they do for people, "Bookings", "Payments", and shared rules), `data` (what keeps the records and the project's own code that talks to outside services), `service` (each outside service; implied by `role: service`), and `setup` and `support` behind the scenes (startup, settings, scripts; tests, docs, assets; `support` implied by `role: support`). A project's documented layers win; `lae map imports` reads the code's own layers from its imports (leaving out imports for types alone, and a package's `__init__` importing its own files that import it back, as an app factory registers its blueprints); folders that import each other share a layer, and when a file nothing imports (a database seed, the file that starts the app) is all that ties a folder in, the report names it. Parts are sorted by file: a folder that holds several kinds (route handlers beside the services they call) gives its files to their own lanes. A map without layers still reads, one level at a time, and `lae check` asks for them. An area holds 2–8 parts (the ways in may hold up to 30 groups, which don't connect to each other); a part with more than about 25 source files or several distinct jobs gets parts of its own; there are at most 3 levels. A part with no parts inside it (a **leaf**) opens to its files.
- **Roles:** `internal` (the default): the project's own code. `service`: an outside service the project uses, named in `service: Resend`; it owns no files, and the parts that use it connect to it. `planned`: not built yet. `support`: tests, docs, guides, assets and tooling, drawn quietly behind the scenes, exempt from the size rule and needing no connections; tests may have one connection, `checks`, to the area they check. Tests sit in one support area, "Tests", with one part inside per area they check, and no deeper; tests of one area only are a single "Tests" part.
- **Files:** every tracked source file belongs to exactly one leaf part. In `paths:`, `*` and `**` both cross folders (`server/*` is everything under `server/`); a file name alone (`main.py`) is that file at the top of the project; a name pattern alone (`*.png`, `test_*.py`) matches in every folder. When the `paths:` of two parts match a file, the most specific glob owns it: the exact path first, then the longer fixed start (`server/bookings/**` before `server/**`), then more fixed characters (`server/*.py` before `server/**`); of two equally specific, the part further inside the map. A part's **effective paths** are its own and those of every part inside it, so an area needs no `paths:` of its own. **Key files** lists every code file of a leaf, each with what it is responsible for (a folder line, ending with `/`, may cover a folder of similar files; see Key files below). Size counts source files only: pictures, fonts, sound, video, archives and data files don't count.
- **Connections:** `depends_on` entries are `{id, label}`. The label is a short verb phrase from the side that starts the interaction ("saves bookings in"), at most 5 words with one preposition (longer, the map shows "uses" on its line, and `lae check` says so), never "uses", "calls" or "depends on"; one connection each way per pair. Draw one where a part relies on another to do its job, not for imports used only for types or for logging and settings helpers. Something most parts rely on is still a connection from each of them, and the app shows it as shared. A connection is written at the lowest level where it is true, and the app rolls it up: two boxes are connected when any part inside one connects to any part inside the other. A bare id still reads, unlabelled.
- **Ids are stable:** a part is renamed by its `title`; its `id` stays, so links keep working. To change an id, `lae map rename <old> <new>` updates every live record that names it (parts, flows, features and their requirements, plans, decisions) and keeps the old one in the part's `aliases:`, which log entries, as history, still use. A documented procedure's tags name people and tools, so neither command reads them. No other part may take an old id (it still leads to the renamed part), nor `root`, `files`, `flows` or `part`, which the map's pages use in their addresses. `lae map remove <id>` deletes a page that nothing names any more.

**Flows:**

```markdown
---
kind: flow
id: book-a-class
title: Someone books a class
type: system               # system (through the parts) | procedure (people and their tools)
group: Bookings            # optional catalog heading for system flows
parts: [website, booking-server, database, email-sender]
---
## Steps
1. [website] Opens the schedule and presses Book.
2. [website] Enters a name and email and confirms.
3. [booking-server] Checks a spot is still free.
   - if no spot is free → [website] Shows "This class is full" and offers the waitlist.
4. [database] Saves the booking.
5. [booking-server] Hands the confirmation to the email sender.
6. [email-sender] Sends the confirmation with a cancel link.
7. [booking-server] Tells the website the booking is made.
8. [website] Shows "You're booked".
## Notes                 (activity notes added by people, each with date and author)
```

- **Step grammar:** 3–12 numbered lines of at most 25 words, each with a `[part]` tag, or a `[person or tool]` tag for a procedure. Two steps in a row in different parts follow a connection on the map (either way), so every hand-off is one the map shows; a step in a way in needs none, since a person acting again (opening the link an email sent them) is no hand-off in code. Branches are indented under the step they leave from: `- if <condition> → [part] …`, `- otherwise → [part] …`, or a loop back to an earlier step, `- if <condition> → back to 2` (also `back to step 2`), which needs no tag.
- **Rows:** the diagram's rows are the flow's `parts:` plus any tag it leaves out, so every step is drawn. Steps without a tag share a last row, and `lae check` reports them.

A system flow can add **Recovery** blocks after its steps. Use a stable key and the number of the step where the case matters. State the observable signal, the last known saved state and the safe next step. Cite a project-relative source file or test. An approved version keeps the recovery blocks that were in that version.

```md
## Recovery

### email-pending · Order saved, email pending
- step: 4
- signal: The order appears in the shop's list but the email has not arrived.
- state: The order is already saved.
- next: Check the email queue for that order before asking the customer to order again.
- source: shop/email.py:40
- test: tests/test_order_email.py:18
```
- **Catalog groups:** system flows default to the top-level map area for the first step in a project part. Set an optional plain-text `group:` when a different category helps the owner find the flow, and reuse the same name for related flows. Flows without a category or a mapped starting area appear in Other flows when there are named groups.
- **Versions:** approved flows freeze to `flows/versions/<id>-vN.md` (steps and `parts:`, so an old version is drawn as approved), and log entries cite `flow: <id>@v<N>`.
- **Freshness:** a part's fingerprint is a SHA-256 over the git blob hashes of the files it owns (§11, Files): a change to a file another part owns, or to a part inside it, leaves its page as it was. `lae check` also counts new files not added to git yet among those without a part. When it changes, the page shows **May be out of date**. A feature or requirement linked to a part (`parts:`) follows the same files.
- **Coverage:** `lae map coverage` lists files that belong to no part (project files such as the README, `map.ignore` and LAE's own records left out).
- **Owner-facing text:** it speaks to the owner (“you”, “your”, never “the owner”) and calls the brief “the project guide”; a decision's or log entry's title names no code file or library (`lae check` flags each, along with code names). a part's `summary`, What it does and What people can do here, a flow's steps and branches, a log entry's title, summary, What changed, Try it yourself and How it was checked, and a health item's risk and plan are written for the owner, so they name no function, module or class and no LAE command; those go under How it works, Technical details, or a flow step's bracketed file aside `(server/bookings.py: check_spot)`. Commands people type, file paths and setting names are fine. What people can do here lists what people use first, then jobs that run by themselves, then maintainers' scripts. Each line people use ends with who can use it, in at most 3 words (capitalised): (Anyone), (Members), (Staff), (Senior staff) or a short role. `lae check` warns with a count for each. A job's line opens with when it runs, in words (“every night”, “when someone joins”), and names no audience, since nobody uses a job (`lae check` warns about one that does); its function's name goes under How it works. A script's line opens with the command a maintainer types and names no audience.
- **Key files:** every code file of the part (by extension, and scripts that start with `#!`), each on a line `- path — what it is responsible for` (also `path: text`), so the owner can see which file does what. Config, data, docs and pictures may have a line but needn't. A folder line (ending with `/`) covers a folder of 3 or more code files of one kind that isn't the whole part; a support part may describe by folder at any breadth. A package file such as `__init__.py` needs a line only when it does something (not when it is empty or only re-exports). `lae map files <part-id>` lists a part's files and which are undescribed; `--undescribed` lists every part's. The Files tab and a part's files show these.
- **What `lae check` says about the map** (warnings, unless marked as errors), each with what to do: a connection to a part that doesn't exist, a `parent` that doesn't exist, or a part inside itself (errors); more than 12 parts directly inside one part (an error), more than 9, or exactly 1; more than 3 levels; a role LAE doesn't know; a leaf with more than 25 source files (support parts left out); more than 7 parts at the top, outside services and support left out; a name of more than 4 words, the same name as a part beside it, or a bare generic word as the whole name ("Utils", "Helpers", "Core", "Misc") in the top two levels; a summary over 100 characters or naming a file; a connection with no label, a vague one ("uses", "calls", "talks to"), or more than one the same way between two parts; source files no Key files line describes (a count per part, pointing to `lae map files <part-id>`), or a Key files path that doesn't exist or isn't the part's; files a parent claims that none of its parts do; a file two parts claim equally; files in no part (a count, pointing to `lae map coverage`); a flow of fewer than 3 or more than 12 steps, a step over 25 words, a branch with no condition, a loop back to a step that isn't earlier, and, in a system flow, two steps in a row in parts the map doesn't connect.
- **Layout:** the web app lays out each level itself, from the parts and their connections (`web-app.md`, How it works); nothing about positions is stored.
- **Shareable diagrams** come from the agent's Archify skill when installed, never from the CLI.

## 12. Settings (`lae.yaml`)

```yaml
schema: 1
workflow:
  checkpoints: auto          # auto | ask | off: when the agent runs `lae checkpoint`
  push: false                # true: push after each checkpoint (the owner turns this on; harness.md §4)
  plan_for: medium           # plans for changes of this size and up: small | medium | large
  guard_git: true            # refuse git by hand that discards work, pointing to `lae undo` (harness.md §3)
recording:
  mode: assisted             # assisted | on-request | paused (harness.md §3)
  digest_max_chars: 2500
chat:
  plain_words: true          # the Stop hook sends a reply with record IDs, commands or file names back once (harness.md §3)
staleness:
  global_paths: ["**/*.lock", "pyproject.toml", "package.json", "**/migrations/**", "**/settings.*"]
  confirm_max_age_days: 180  # older confirmations go amber after project-wide changes
places:                      # where the software runs (§19)
  - {name: live, url: "https://lotus-bookings.onrender.com", branch: main}
digest:
  rules: project             # only project-wide preferences and rules go in the digest; others come with lae context
history:
  keep_in_feature: 20        # newer confirmation and history lines kept in feature.md; older ones move to history.md
playbook:
  auto_update: none          # none | facts (renamed or moved paths and commands only); rules always need approval (playbook.md)
  max_root_chars: 12000
limits:
  large_file_mb: 10          # lae checkpoint refuses larger files unless the owner allows one
  evidence_keep_days: 90     # local evidence output older than this is deleted (receipts stay)
map:
  ignore: ["**/*.lock", "dist/**"]
privacy:
  raw_sources: local
canonical:
  - {path: docs/adr/, kind: decisions}
```

Local overrides (for example `me`, the web-app port) live in local state, not here.

## 13. Branches, machines and local state

**Branches.**
- `.lae/` records travel with the code: a record written on a branch exists there until merged.
- The web app and the digest show the records of the checkout they run in, and name its branch.
- Status is computed per branch (§6.2).
- Events and queued sessions are tagged with their worktree and branch. The digest shows only those for the current branch; `lae doctor` and the web app list the rest.

**Machines.** Records come with any clone; local state does not. On a new computer, `lae setup` and `lae doctor` rebuild what's needed. Sessions and evidence output from the old machine aren't available, and the app says so.

**Not supported in the first version:**
- cloud-hosted agent sessions;
- two worktrees of the same branch edited at once.

`lae doctor` warns when it detects either.

**Local state:** `$(git rev-parse --git-common-dir)/lae/`, never committed, shared by all worktrees.

| File | Purpose |
|---|---|
| `index.json` | Search, status and link cache; rebuilt from files |
| `sessions.jsonl` | Sessions seen: started, ended, recorded or skipped, tagged with worktree and branch (`harness.md` §3) |
| `events.jsonl` | A cache of web-app actions for the prompt hook and the digest; the tracked `.lae/inbox/` is the source (§18) |
| `sessions/` | Condensed, redacted copies of transcripts, saved at session end so expiry doesn't lose them |
| `lock` | The single write lock for `.lae/` (§18) |
| `mode.json` | The recording mode, mirrored from `lae.yaml` so hooks never parse YAML |
| `evidence/` | Full `lae verify` output, kept for `evidence_keep_days` |
| `raw/` | Raw client files when `raw_sources: local` |
| `adoption.json` | Adoption progress cursors and the reading tally (`adoption.md`) |
| `stats.jsonl` | Hook timings and counters for `lae stats` |
| `web/` | The web app's port, token, launcher and built data |
| `hook-errors.log` | Hook failures: the time, hook and host, then the traceback. It only grows; `lae doctor` warns while it holds any and says how to clear it (`lae doctor --host` shows whether the hooks still fail; deleting the file clears the warning) |
| `workflow-candidates.json` | The last `lae workflows candidates` report: counts, `job-…` keys, command shapes, file names and evidence pointers, never the owner's words; deleted once 90 days old (checked when LAE reads or writes it, and by `lae workflows` and `lae workflows status`) or by `--forget` (§21) |

## 14. Trace and impact

- **`lae trace BK-4`:** the source and quote, agreement history, covering plan step, log entries, receipts, checkpoints, paths, parts and decisions.
- **`lae impact BK-4`:** what to revisit if it changes: plan steps, files, checks that would go stale, open questions.

## 15. Adoption record (`adoption.md`)

This file exists only for projects LAE joined late (`adoption.md` in `docs/`). It is tracked, so what LAE learned and what the owner confirmed survive any machine.

```markdown
---
kind: adoption
joined: 2026-11-23T10:00+01:00
plan: standard             # quick | standard | deep
read: {sessions: 14, commits: 37, episodes: 6, docs: [README.md]}
not_read: {sessions: 0}
---
## Learned
### LEARN-1 · Teachers can see who booked their class
- kind: feature            # feature | requirement | decision | house-rule | part | other
- origin: code templates/teacher.html
- detail: A page at /teacher lists the bookings for each class. Nobody asked for it in a past session.
- plain: Teachers already see who booked their class, on a page of their own   # required: what it means for the owner, who confirms it
- state: open              # open | right | corrected | adopted | rejected
- reviewed:                # <time> <person> ["<note>"]
- record: feature online-booking   # the record it created or changed
## Health
### HEALTH-1 · No backup off this computer yet
- level: warn              # ok | info | warn
- plan: nightly-backups    # the proposed fix in plain words, or a proposed system plan's id
- fixed_by: LOG-261204-…    # set with `lae health set HEALTH-1 fixed --log <LOG-ID>` (or `--evidence <EV-ID>`); fixed needs it
- detail: …                # optional: the technical detail (modules, functions, tools), kept out of the owner's view
- state: open              # open | planned | fixed | accepted-risk
```

## 16. Recording what people say in chat

The owner and client often answer in chat rather than in the web app. These commands record their statements exactly as the web app does, so nothing is hand-typed into a record:

| Command | Records |
|---|---|
| `lae answer <Q-ID> "<answer>" --by <person> --via <channel> [--for <person>]` | A question answer. Answering again replaces it; the earlier answer stays in the history. |
| `lae confirm <REQ> works\|problem ["<note>"] --by <person> --via <channel> --on <place> [--image <file>]` | A confirmation, by the owner or a client |
| `lae confirm <REQ> --retract <time> --why "<why>" --by <person> --via <channel> …` | Taking back a confirmation that was wrong; the line stays, marked retracted |
| `lae stage <KEY> <stage>` · `lae drop <ID> "<why>"` | Moving a feature on (idea, paused, dropped…) · dropping a requirement or feature |
| `lae plan-changes <KEY> "<what should change>" --by <person>` · `lae reason <DEC> "<reason>" --by <person>` | Asking for changes to a plan · giving a decision's reason |
| `lae decision accept <DEC> --by <person> --via <channel>` | A person's yes to a decision the agent proposed (§9) |
| `lae pref add\|adopt\|retire …` · `lae rule adopt\|retire <RULE-ID>` | Preferences and house rules |
| `lae learned right\|corrected\|adopted\|rejected <LEARN-ID> ["<note>"]` · `lae health set <HEALTH-ID> <state>` | Review of what LAE learned · the state of a health finding |
| `lae ack <ST-ID> --by owner --via chat --session <id> --quote "<words>"` | The owner confirms, in a later chat, a statement the agent recorded for them (below) |

**Statements recorded by the agent are visible and checkable.**
- Anything recorded `--via chat` (or `email`, `call`… for a client) by the agent must carry `--session <id>` and `--quote "<their words>"`.
- Every such statement (answers, confirmations and retractions, agreements and approvals and their withdrawals, stage changes, drops, plan-change requests, reasons, preferences and house rules, must-never-break marks, reviews of learned items, acceptances of proposed decisions, study adoptions, set-asides and reads, incidents, workflow approvals, installations, declines and retirements) is also kept in the **statement register**, `.lae/statements/<YYYY-MM>.md`: one `ST-…` block with what was recorded, what it's about (`ref`), who, the channel, the session, their words and when. The owner's check is written there (`seen`), or their denial (`disputed`). What was recorded is written in the owner's words, never by record keys, so the app and `lae list statements` read the same: "approved version 1 of the Gift cards plan", "said “A customer can pick a cake” works", "said to start building Order a cake", "adopted the house rule “Prices are stored in cents”".
- `lae check` looks for the quote in that session's transcript while the transcript still exists, and warns when it can't find it.
- An acknowledgement comes from the owner: the web app's **Right**, or their words in a later chat recorded with `lae ack` (never from the session that recorded the statement, and never under the allow rule).
- Until the owner acknowledges it, the app shows each such statement as **Recorded by your agent from chat** and lists it on one Needs-you card, "Check what your agent recorded for you": **Right** or **That's not right** on each, three at a time, with **All correct** for the ones shown. A denial undoes what can be undone (a confirmation is retracted, an answer reopened, an agreement or approval withdrawn, a study's adoption undone: its decision withdrawn, the study back in front of the owner and the plans that cite the decision flagged, never unapproved, unless someone said to keep the decision later, which stays while the owner is asked which stands; a study's set-aside or read put back, with a decision the set-aside withdrew standing again; an accepted decision proposed again; after the app asks first) and tells the agent to put the rest right.
- What the owner enters in the web app for someone else ("Dana answered by email") is recorded as that person's statement through that channel, marked as entered in the web app; it doesn't wait for a check, because the owner entered it.
- A client's agreement or confirmation recorded this way shows "Agreed by Dana · recorded by your agent from her email". It counts at once, because it's the client's statement, but stays on that card until the owner has seen it.

## 17. Validation (`lae check`)

**Errors:**
- unreadable frontmatter or blocks; a field breaking §4 grammar
- unknown values
- duplicate keys or IDs
- block IDs not matching their key
- frozen files whose hash changed
- evidence IDs without a receipt
- failing receipts cited as passing
- `agreed` without a source
- undeclared people
- an `in-progress` entry carrying a stamp
- a progress report without its `sent` date (LAE lists it after every dated one)
- git conflict markers in any record (explained in plain words: which records two lines of work both changed)
- a statement line (answer, confirmation, agreement) that existed in an earlier commit and is now missing; statements are only ever added to or marked, never deleted
- a log entry's or decision's `features:` naming something other than a feature folder name (a key such as `ORD` is reported with its folder name, and `lae check --fix` rewrites it)
- a study's demonstration that isn't self-contained: over 1 MB, or loading anything from outside its own file; a study's unknown `status`, `size` or `shape`
- on the map: a connection to a part that doesn't exist, a `parent` that doesn't exist, a part inside itself, or more than 12 parts directly inside one part (§11)

**Warnings:**
- requirements without check steps
- dangling links
- unmatched `replaces` / `replaced_by`
- part paths matching nothing
- a plan, decision, feature or requirement whose `parts:` names a part that isn't on the map (an old id of a renamed part still counts)
- a Key file git doesn't track yet (said as such: it belongs to no part until it's added)
- secret-like strings
- questions without options or a recommendation
- finished entries with `checked` but no stamp, or without a checkpoint
- checkpoints found only by the fallback
- conflicting adopted preferences
- a workflow breaking a rule of `workflows.md` §3 (an error while it's a draft; a warning while its draft is still exactly the installed version), or an approved workflow version whose frozen files changed (an error)
- a study citing an ID that isn't in the records (requirements, criteria sources, its own evidence, a measurement's log entry, `depends_on`), or linking to a decision that isn't; a decision whose study (`learned_from: study …`) isn't
- flows the page can't show as written: no steps, a step with no text, a step or branch without a tag (a loop back to an earlier step needs none), a tag that isn't a part (system flows), a line under Steps that is neither a step nor a branch
- an `Accounts and costs` line that looks like it contains a key, or a renewal date in the next 30 days
- an agent-recorded statement whose quote isn't in the cited transcript
- a receipt from an unrecognised command cited as evidence
- the playbook: stale rows, a root file over its budget, rules not from LAE that contradict an adopted rule (`playbook.md`)
- the map's shape, connections, files and flows as §11 lists them, so it stays readable one level at a time as the project grows
- a feature with more than 25 requirements (consider splitting it), which keeps its page readable

`lae check --fix` repairs only mechanical problems: missing timestamps, filename slugs, back-links.

## 18. Living with the project for years

**One writer at a time.** The CLI, the hooks and the web server all write `.lae/` through one core, under one lock file in local state (with short retries). Record commits are built in a temporary git index, so they never disturb what the agent has staged, and they wait while git is in the middle of a merge, rebase, revert or cherry-pick, then go in afterwards.

**Requests survive any machine.** Web-app actions that ask the agent to do something ("ask for changes", "undo this", "draft the missing reasons", "something's wrong") are tracked files in `.lae/inbox/`, with `status: open` until the agent handles them. "Waiting for agent" is worked out from the tracked records (open inbox items, approvals with no work started after them), so it survives a new computer or a lost local folder. `events.jsonl` is only a cache that makes the next prompt and the digest fast.

**Branches.** Records travel with the branch they're written on (§13). The owner's statements (answers, confirmations, agreements, approvals) matter beyond any one branch:
- when the checkout isn't on the main branch, the app warns before saving ("You're looking at the branch try-payments. Answers saved here reach the main project only when this branch is merged."), with **Save anyway** and **Show the main project**;
- the check-up lists unmerged branches that hold owner statements.

**Merges.** `lae init` registers a git merge driver for `.lae/**/*.md` through `.gitattributes` (and local git config, set again by `lae init` on each clone). It merges records block by block: append-only lists (history, confirmations) are combined, blocks added on both sides are both kept, and only the same field edited differently on both sides is left as a conflict, which `lae check` then explains in plain words.

**Files stay readable.** Each `feature.md` keeps its newest `history.keep_in_feature` confirmation and history lines; older ones move to `history.md` next to it (statuses are calculated from both). Log entries and receipts are filed by month (§2).

**Records are kept honest over time.** The check-up (`skills.md`) lists:
- kept-open questions older than 90 days;
- decisions whose *Revisit if* may have come true;
- decisions that contradict each other or the code;
- receipts whose tests no longer exist;
- confirmations older than `confirm_max_age_days`.

It proposes a fix for each, and never edits on its own schedule.

**Work done outside LAE.** Commits on the main branch with no `LAE-Log` or `LAE-Record` trailer (a hired developer, edits on GitHub, dependency bots, plain `git commit`) are listed in the digest and in Activity as "n changes by Alex weren't written up". The agent writes them up in batches as `origin: history` entries. The exported Project guide includes a page for developers on working in an LAE project without LAE.

**Older and newer LAE versions.** An LAE that finds a newer `schema:` reads the records but refuses to write, with a plain message ("This project was updated by a newer LAE; update LAE on this computer"). Upgrading restarts the web server.

## 19. Places: where it runs, and what's live

`lae.yaml` lists the **places** the software runs (`live`, and optionally `test` or `staging`), each with its address and the branch it is released from.
- **Releases** (`lae release <version> --place live`) record a tag per place, and a check against the place when the agent ran one (`release.verified`).
- **Per requirement,** the app shows **Live since v0.3** when the commit that delivered it is contained in the latest release to `live`, and **Not live yet** otherwise.
- **Confirmations and receipts** record where they were seen (`on`), so "It works" on the owner's computer is never mistaken for "it works on the live site".

## 20. Study (`studies/<slug>/study.md`)

The agent's research on one question, for the owner to read and decide (`studies.md`); `lae-record`’s `references/studies.md` shows a filled-in example. `lae new study "<question>" --size … [--shape …]` creates it; the agent fills it in; `lae study ready` checks it.

```markdown
---
id: STU-261202-7QXA
kind: study
title: Which payment provider should the shop use?
status: ready              # draft | ready | adopted | read (an explain study) | aside
size: standard             # light | standard | deep
shape: choice              # choice | explain | method | rewrite (method and rewrite are choices with a fixed baseline)
feature: order-a-cake
requirements: [ORD-4]      # what it serves (requirement or plan-goal IDs); or goal: "brief: <section>"
depends_on: []             # what/why question IDs adoption waits on
short: "Use Stripe: no monthly fee, and customers can pay by card or Apple Pay."
strength: clear            # clear | depends (then turns_on: the one priority it turns on)
confidence: moderate       # high | moderate | low, with confidence_why
confidence_why: "…"
give_up: "…"
undo: work                 # easy | work | hard, with undo_how
undo_how: "…"
revisit_if: ["…"]          # the recommendation's *Would change if…*: the recommended option's signs
decided_by_criterion: C2
against: "…"
waiting: "…"               # only for a choice that's ready while it waits (and may recommend nothing yet)
review: LOG-261202-8KQD    # a deep study: the log entry recording the fresh reviewer's check
reach: web                 # web | index | none
not_researched: "…"
written: 2026-12-02T10:00+01:00
decision: DEC-261202-4H7M  # written by `lae study adopt`
answers_checked: {}        # written by `lae study ready`: the answers of depends_on it checked against
---
## Criteria              (### C1 · <what matters> with source and must)
## Options               (### O1 · <option> with get, money, time, effort, risk, undo, evidence, revisit_if; recommended, baseline, or ruled_out)
## Walkthrough           (### Step 1 · <title>, an optional picture, one to three sentences, technical detail after a blank line)
## What changes
## Evidence              (### E1 · <claim> with kind and what that kind needs)
## Questions             (Q1… asked on a step, answered in place)
```

- **Criteria:** `source:` is a requirement ID (or a system plan's goal), `brief <section>`, a house rule (`RULE-n`), a decision (`DEC-…`), or `agent` (the agent's assumption); any other record, such as a question or a preference, is refused. `must: yes` marks a must.
- **Options:** every option on the page fills the same six rows. `money` says its period (a month, a year, once) and the volume it assumes ("about €9 a month at 40 orders", or "at any volume" for a flat fee; "€9 monthly" alone gives no volume); a one-off cost needs no volume, and "None" or "Free" with nothing paid after it needs neither. Each option has `revisit_if:`, the signs to look at the choice again if it's adopted; the recommended option's are the study's `revisit_if`. One option is the baseline (keeping things as they are; the simple model for a method; changing the code in steps for a rewrite). Exactly one is recommended, unless the study is waiting. A ruled-out option has only `ruled_out: <the must it fails>`, and fails the musts, so it can't be adopted. The options ruled out early, each with its reason, are the reason when only one option is left on the page.
- **Evidence:** `kind: docs` (with `source:` a deep link, not a site's home page in any language such as `/en-de` or `/de` (a page path that is short, such as `/os`, is fine), or the path of a file inside the project; and `checked_on:`; `volatile: yes` for prices, limits and versions), `measured` (with `log:` its experiment log entry, a log entry of type `experiment`, and/or `receipt:` the receipt of the test that measures exactly this claim, with `tests:` the requirements or tests the claim rests on), `reasoning` or `unknown`. Labels: "From the docs · opened <date>", "Measured" only when the item's own `receipt:` is a passing run of a recognised test runner that covered everything `tests:` names: a requirement it was run for (`covers`), or a test its command ran: one it named by ID, or one that exists inside a file or folder it named. A run that picks only some tests (by name or marker: `-k`, `-m`, `--deselect`, `-t`, `-run`, `--grep` and the like) covers only the tests its saved output lists by ID. Otherwise it reads "Measured · reported", and `lae study ready` warns why. The other labels are "Agent's reasoning" and "Not known yet".
- **A deep study** (studies.md §3) also needs evidence beyond reasoning (`docs` or `measured`), a measurement of the deciding unknown (a `measured` item, or an `unknown` item saying why it couldn't be measured), and `review:` naming the log entry of the fresh reviewer's check.
- **`lae study ready`** checks, per shape: what it serves (and that every cited ID resolves), 3–5 criteria with sources, at least two options counting ruled-out ones, one baseline, exactly one recommendation (or `waiting:`), at most 4 options shown, every row with money's period and volume, signs to revisit on every option on the page, the recommendation's fields (one sentence that doesn't open with "it depends", strength, confidence and why, what it gives up, undo and how, the deciding criterion, the point against), 3–7 walkthrough steps with text, at least one evidence item with its kind's fields, what a deep study needs, `reach` and `not_researched`. An explain study needs what it serves, the walkthrough, evidence, `reach` and `not_researched`, and has no options. A waiting choice with no recommendation needs no walkthrough or recommendation fields, `short` included. A full stop after an abbreviation ("e.g.", "St.") doesn't end a sentence. Long sentences, hedging words without a number and an option on the page named in more than 8 words are warnings, and so, once the study is ready, is volatile evidence checked more than 30 days ago.
- **Adoption** (`lae study adopt`) needs a ready choice whose checks still pass, at least one option that passes the musts, every `depends_on` question to exist and be answered (or assumed) since `lae study ready` last checked it, for a deep study no volatile evidence checked more than 30 days ago, and, from the web app, the fingerprint the page showed. What stops it is said to the owner in plain words, without commands or field names; the CLI adds what the agent must fix. It writes the decision (§9), links the study to it (`status: adopted`, `decision:`) and registers the statement; run again after an interruption, it finishes the same decision, and until then the only option on offer is the one chosen. Set aside (`status: aside`, `set_aside: <why>`, `set_aside_by: <time> <person>`) keeps or withdraws an adopted study's decision. A disputed set-aside puts the study back as it was (read stays read, unless that is disputed too), with a withdrawn decision standing again; if the owner disputed the adoption of a decision someone later kept by setting the study aside, disputing that set-aside too withdraws the decision and closes the question of which stands. A disputed read puts the study back in front of the owner.
- **Older studies** (no `size` or `shape`; evidence `kind: checked` with the link in `url:`) still load and keep their decisions; their checked evidence reads "From the docs · date not recorded". One never adopted must pass `lae study ready` in this format before it can be adopted.

## 21. Workflows (`workflows/`)

A workflow (`workflows.md`) is one folder per job: the owner's steps and the agent's instructions, written by the agent, approved together and frozen together.

```text
.lae/workflows/release-the-site/
  workflow.md          # the steps and the fields below
  SKILL.md             # the agent's instructions, exactly as they will be installed
  versions/v1/workflow.md  versions/v1/SKILL.md   # frozen at each approval, never edited
```

```markdown
---
kind: workflow
id: release-the-site           # the folder's name
title: Put a new version live
when: You ask to release, publish or put the latest version live
skill: release-the-site        # the installed skill's name (usually the id)
run: auto                      # auto | on-request
learned_from: You asked for this 4 times; the upload failed twice until the cache was cleared first
evidence: [LOG-261103-4KQA]    # runs it was learned from
jobs: [job-3f9a12c0]           # `lae workflows candidates` keys it was learned from, if any
from_flow: release-steps       # the documented procedure it started from, if any
# Written by LAE, never by hand:
aliases: {job-3f9a12c0: [job-3f9a12c0, job-77c1d0e2]}  # for a correction job in `jobs`: the key of each correction in it, when the workflow was started
started: asked                 # asked (the owner asked: `new --asked`) | offered | history | procedure | adopted
status: in-use                 # draft | proposed | in-use | retired | declined
installed: {version: 1, sha256: "sha256:…", at: …}     # the installed SKILL.md's fingerprint
proposed: {version: 2, workflow: "sha256:…", skill: "sha256:…", at: …}   # a version waiting for the owner
aside: 2026-12-02T10:00+01:00  # set aside with Not now
approvals:                     # one per approved version
  - {version: 1, by: owner, via: chat, session: …, quote: …, at: …, branch: main, head: <commit it was approved on>,
     workflow: "sha256:…", skill: "sha256:…", name: release-the-site, on_request: false, withdrawn: <time, if disputed>}
declined: [{at: …, by: owner, via: app, version: 1, jobs: {job-3f9a12c0: {sessions: 4, runs: 5, corrections: 0}}}]  # a correction job adds aliases: [<each correction's key>]
retired: {at: …, by: owner, why: "…", version: 1}
edit_taken: {from: .claude/skills/release-the-site/SKILL.md, sha256: "sha256:…", at: …}
adopted_from: {path: .agents/skills/brand-voice, origin: hand-written, sha256: "sha256:…", at: …}
---
## Steps
1. [You] Say which version to put live, or "the latest".
4. [You] Confirm the preview looks right.
   - if it looks wrong → back to 3
5. [Your agent] Uploads the build and records the release.
   - does: publishes the site to the hosting service
   - stop: you said yes in step 4
## Checks
## Watch out for
## Notes                       (one line: "Checked against the last 3 times: same steps")
```

- **Fingerprints.** A file's fingerprint is the SHA-256 of its text with Windows line endings read as Unix ones, so it's the same on every computer. `workflow.md`'s fingerprint covers what the owner reads (its own fields and its text), not the fields LAE writes, so setting a workflow aside and proposing it again doesn't change it.
- **What an approval binds.** `proposed` keeps the fingerprints of both files as proposed, and `lae workflows approve` refuses if either changed since. An approval from the web app also sends the checkout, branch, commit and fingerprints its page showed, and LAE refuses under its write lock if any of them differs.
- **Installed files.** `.agents/skills/<skill>/SKILL.md` and `.claude/skills/<skill>/SKILL.md`, both identical to `versions/v<n>/SKILL.md`, plus `.agents/skills/<skill>/agents/openai.yaml` (`policy: {allow_implicit_invocation: false}`) for an on-request workflow. They go into one commit with the trailer `LAE-Workflow: <id>@v<n>`, together with the records and the index lines in `AGENTS.md` and `CLAUDE.md` (a `CLAUDE.md` that is a link stays a link and shows the index of the file it links to); `lae coverage`, the map, adoption's survey and `lae history outside` count those exact paths, on a commit with that trailer and nothing else, as LAE's own work.
- **Versions.** A version is a `versions/v<n>/` folder holding both files; a folder an interrupted install left isn't one.
- **Explicit installation** keeps its selected version, installed-version history (prior installations only), and the statement receipt when one was recorded. An approved version with no install is still an approved record. Export does not change it.
- **Recorded uses** are log entries with `workflow: <id>@v<n>` (`lae log set <LOG-ID> --workflow <id>@v<n>`; a version without an approval in `approvals` is refused).
- **How it started.** `started` says whether the owner asked for it; only then does its page say *Requested by you · not tried here yet* until a run of it verifiably worked.
- **What a decline remembers.** `declined[].jobs` holds each job it closes with the evidence it had then, read from the history at that moment (not from a saved report): the `jobs` keys, and for an offer the job it is about among those seen in the sessions of the runs in `evidence`: the request its title names, or a request or routine that has most of what is distinctive about the workflow's commands (their shapes and the files they name) and whose own distinctive steps are mostly the workflow's. Steps nearly every job shares don't count: `git add`, `git commit`, `git push`, `git pull`, checks and the playbook's own check commands, `lae verify`, `lae log`, `lae checkpoint`, `lae push`, and looking around (`cd`, `ls`, `cat` and the like). So it never closes every job in those sessions, nor the project's own test-and-push routine. A correction job also records `aliases`, the key of each correction in it, as `lae workflows new --from` does (the workflow's `aliases`), so it is found under the same key when its earliest correction can no longer be read. Declining a change to a workflow in use records no jobs. The history report brings a job back only with clearly new evidence against the latest decline: twice the sessions (commits, for files that change together) it had, or a correction made since.
- **A hand edit taken in.** `edit_taken.sha256` is the edit's fingerprint: once it is in the draft, approving the next version may replace that copy.
- **The history report** (`lae workflows candidates`) lives only in local state (§13).
