# Skills

LAE has **six public skills**: `lae-init`, `lae-draft`, `lae-record`, `lae-engineer`, `lae-study` and `lae-workflows`. The last three were added at the owner's request (D35, D37, D38). This is a product decision recorded in `UI-CLARITY-REQUIREMENTS.md` §8.1. Every description stays short, because each one costs a little context in every session.

Normal conversation is the interface after setup. The owner never needs to name a skill: the instruction block and the skill descriptions let the agent pick the right one. Explicit calls (`/lae-draft`) and `lae` commands are optional escape hatches.

## How the skills are built

Each skill follows the Agent Skills format:
- `name` matches the folder;
- `description` is under 1,024 characters, with the main use first. Claude Code shows at most 1,536 characters of description plus `when_to_use`.
- the body is a short router. **Mode-specific instructions live in `references/`** and are loaded only when that mode is used, so six broad skills cost little context.

All six share `references/shared-rules.md`:
- **Plain language.** Every summary is written for someone who doesn't code. Explain an unavoidable technical word once, in brackets, and add it to **Words we use** in `project.md`.
- **Ask about what and why; decide how.** Questions to the owner or client come in **one batch**. Each has a recommendation and plain consequences, and "Keep open" is always allowed.
- **Never invent.** Use the honest labels: *Agent assumption*, *Reported*, *Evidence attached*, *Original reason unknown*, *Agent draft · added later*, *Waiting for agent*.
- **Use `lae` for everything exact** (IDs, numbering, statuses, versions, evidence, checks, commits). Write the prose yourself in the files it creates.
- **Record what people say with commands, never by hand:** `lae answer`, `lae confirm`, `lae pref`, `lae rule`, `lae learned` (`model.md` §16).
- **Name people by their slug** in records (`owner`, `dana`), never "you".
- **Respect the recording mode** (assisted, on request, paused). A one-off request ("record this session") never changes the standing mode.
- **Plan mode:** when the host is in a read-only planning mode, draft in chat and write records once it ends.
- **Finish with `lae check`.** Fix errors; mention warnings that matter to the owner.

| Skill | The owner says… | Modes (reference file) | Outputs |
|---|---|---|---|
| `lae-init` | "Set up LAE for this project" (new or existing) · "Update LAE" · "Remove LAE" | setup · adopt (`adopt.md`) · reconnect and repair · upgrade and remove (`lifecycle.md`) | `.lae/`, project brief, instruction block, settings, map. For existing projects: everything learned from code, git history and past sessions. |
| `lae-draft` | "I want…" · "Dana emailed…" · "Plan it" · "Approve" · "How should booking work, step by step?" | `requirements.md` · `plans.md` · `flows.md` | Features, requirements, client notes, questions, plans, system flows, agreed and approved versions |
| `lae-record` | (at handoffs, automatically) · "Record session …" · "Review the decisions" · "How does X work?" · "How is the project doing?" · "Send Dana an update" | `log.md` · `decisions.md` · `sessions.md` · `map.md` | Log entries with evidence, checkpoints, releases, reports, decisions and preferences, session write-ups, current map pages, check-ups |
| `lae-engineer` | (any code change, automatically) · "Is the code healthy?" · "Clean this up" · "Update the dependencies" · "Make it faster" | `architecture.md` · `reliability.md` · `efficiency.md` · `upkeep.md` · `review.md` | Code that fits the architecture, passing `lae quality` and tests, architecture rules made checkable, health items and maintenance plans |
| `lae-study` | "What are our options for…?" · "Which … should we use?" · "Explain how … works" · "Should we rewrite …?" | `method.md` · `evidence.md` · `presenting.md` · `record.md` | Studies with sourced options and a recommendation, decisions adopted from them |
| `lae-workflows` | "Remember how we did this" · "Make this a workflow" · "Always do X like this" · (offered after a job that worked) | `capture.md` · `writing.md` · `upkeep.md` | Workflows: steps the owner approves, installed as skills in every coding app |

## 1. `lae-init`

```yaml
name: lae-init
description: Set up, reconnect, repair, upgrade or remove Like an Engineer (LAE) in the current project, including the project playbook that teaches every agent the codebase's conventions. For a new project, write the brief with the owner and choose settings. For an existing project, learn it first - survey the code, map how it works, distill git history and past agent sessions into requirements, decisions, history and house rules, check what works, and list risks - all honestly labelled. Use when the user asks to set up, add, adopt, reconnect, repair, update or remove LAE (Like an Engineer), opens an LAE project on a new computer, or wants LAE to understand an existing project.
```

**Procedure (setup and adopt)**

1. **Check the tools.** Run `lae doctor --repo`.
   - If `lae` is missing, run the one-time bootstrap from the repository's `INSTALL.md` (`harness.md` §5). A skill can't install itself before it's available, so the bootstrap is what makes this skill appear in the first place.
   - Stop and report plainly if the bootstrap fails.
2. **Git.** LAE's checkpoints are git commits (`harness.md` §4), so make sure git works first:
   - git missing: explain in one line and install it for the owner's system, or stop;
   - not a repository: explain version history in one sentence and ask to turn it on;
   - no name or email for commits: ask once and set them **for this repository only**;
   - more than one author on the current branch: propose working on a branch of their own, and let the owner choose where the baseline goes.
3. **Records already here?** If `.lae/` exists (a fresh clone, a new computer), switch to **reconnect**: settings, launcher and doctor only, then finish. Tell the owner that sessions and test output from the old computer aren't available here.
4. **Create the structure.** Run `lae init --dry-run`, summarise what it will create or change (including a proposed `.gitignore` when there is none), then run `lae init`.
   - It preserves existing instruction files and adds only the owned block.
   - Repair mode refreshes the block and fills in what's missing.
5. **Project brief.** Ask at most five questions in one message, skipping anything the repository already answers:
   - What are you building, in one sentence?
   - Who will use it?
   - Is it for you or for a client? If a client, who decides what it should do? (Add them as a person with a slug.)
   - What must it do first?
   - Any limits (budget, deadline, devices)?

   Write `project.md`, including **How to run it** and, as soon as an outside service is involved, **Accounts and costs** (never a key or password, only where it lives, with renewal dates). Once the project runs anywhere but this computer, also **Going live** and **If something breaks**, and the places in `lae.yaml`.
6. **Settings.** In plain words, explain and set:
   - **Recording:** "assisted" (default: I record at natural handoffs), "on request", or "paused";
   - **Checkpoints:** "save after each finished piece of work" (default), "ask first", or "off";
   - **Fewer permission prompts:** offer the narrow allow rule (`harness.md` §5), saying what it covers and what keeps asking. Install it only on a yes.
7. **Existing project? Adopt it** (`references/adopt.md`; the full procedure is `adoption.md` §3). If `lae survey` finds existing code, history or sessions:
   1. show the survey summary and the Quick, Standard and Deep options with their reading estimate, and let the owner pick;
   2. work through the steps with `lae adopt next`: map, history (git episodes, then sessions in batches), features and requirements, decisions and house rules, what works now (tests only with permission), health;
   3. write what was learned as `LEARN-n` items and the risks as `HEALTH-n` items in `.lae/adoption.md`;
   4. link existing owning documents under `canonical:`, and never move or edit them;
   5. finish with one question batch; after the owner's review, draft the project playbook (or additions to the instruction files the project already has) for approval (`playbook.md`), then `lae checkpoint --adopt`.

   If the session runs long, stop after any step: `lae adopt status` shows where to resume.
8. **New project: first map and playbook.** Once there is code, map it as adoption does (`references/adopt.md` step 2): 3–7 areas named by what they do for people, 2–8 parts inside each (created top-down: `lae new part … --parent <area-id>`), every file in exactly one part, connections labelled with what one part does with the other, and Key files with what each is responsible for; then run `lae map stamp --all`. Then draft a short first playbook (Overview, Structure, Checking a change, Commands) with `lae playbook draft` and show it for approval.
9. **Backup.** Offer once to connect a private GitHub repository and push after each checkpoint (`harness.md` §4). Leave it off unless the owner agrees. If the remote is **public**, say plainly that client quotes and names in `.lae/` would be published, and offer `raw_sources: local` and shorter quotes.
10. **Finish.**
    - Run `lae check`, then `lae open` (Project guide for an adopted project, Home for a new one).
    - Tell the owner in three lines what exists now and how to carry on: talk to the agent as usual, and open the web app (or the launcher LAE created) to see progress and answer questions.

**Done when:** `lae check` passes with nothing to say about the map, the digest prints, the brief exists, and `lae map coverage` is empty (every file in a part, or in the ignore list). For an adopted project, also: the adoption plan's steps are done or explicitly deferred, `adoption.md` lists what was learned, and the baseline checkpoint exists.

**Upgrade and remove** (`references/lifecycle.md`, `harness.md` §5):
- "Update LAE": `uv tool upgrade like-an-engineer`, `lae setup`, `lae migrate` when the record format changed, then `lae doctor`. Report what changed in one line.
- "Remove LAE from this computer / project": `lae setup --remove`, optionally `lae init --remove-block`, ask before deleting local state, and say what stays: the `.lae/` records, readable without LAE.

## 2. `lae-draft`

```yaml
name: lae-draft
description: Draft and revise what the project should do and how it will be built - turn requests, chat messages and client notes (calls, emails, documents) into features and plain-language requirements with sources and check steps; ask the open what/why questions in one batch with recommendations; record answers; write feature and system plans with their cost for the owner's approval; draft system flows (how an action moves through the system); freeze agreed and approved versions and handle changes with their impact. Use when the user describes something they want, shares what a client said or sent, answers questions, saved an idea in the LAE web app, asks for or approves a plan, or asks how part of the system should behave step by step. For options and research use lae-study; for recurring jobs use lae-workflows.
```

The body routes to one of three references.

### Mode: requirements (`references/requirements.md`)

1. **Capture.**
   - If the input came from outside the chat (call, email, document), run `lae new source …` and write a summary plus **direct quotes** with who said them.
   - Find the feature, or create one with `lae new feature "<name>" --key XX`.
   - Write requirements with `lae next XX`:
     - one behaviour each, in the source's words where possible;
     - `source` with a quote;
     - numbered **check** steps a non-coder can follow.

     Anything inferred has `source: agent` and shows as **Agent assumption**.
2. **Questions.** Write one only where the answer changes what gets built and nothing in the project answers it:
   - `for: <person>` (the owner's or the client's slug) or `team`;
   - options with plain consequences;
   - a recommendation;
   - `affects`.
3. **Ask once.** Send one message:
   - a 3–5 line summary of what you understood;
   - the requirements as a numbered list;
   - the questions, numbered.

   For client questions, offer `lae questions --for <client> --as-message`.
4. **Answers.** Record each with `lae answer`:
   - `lae answer BK-Q1 "2 hours" --by dana --via email`. **A client's answer must say how it was given.** If the owner answers for the client, add `--for dana`; the app shows "You answered for Dana". Never record a recommendation as a client's answer.
   - "Go with your recommendations": `lae answer <Q> --assumed`. Deliberately unresolved: `--keep-open`; these survive every revision.
   - Revise the affected requirements and add history and change-log lines.
   - Ask a follow-up batch only for new consequential questions.
5. **Agreement.** When the owner or client agrees:
   - run `lae freeze XX spec --by <person> --via <channel>`;
   - say which version was agreed and what's still assumed or kept open;
   - if they want a copy, `lae export XX --for-client`.
6. **Changes to something agreed.**
   1. Run `lae impact XX-n` and explain in plain words what else changes, including checks that will need re-running.
   2. Update the requirement (`agreement: changed`, history with source).
   3. Freeze a new version once it's agreed again.
7. **Withdrawn approval.** If the owner or client takes back an agreement before work started, run `lae unfreeze`. After work started, treat it as a change (step 6).

**Ideas saved in the web app** arrive as feature folders with `stage: idea`. Draft them in this mode and tell the owner the proposal is ready to inspect.

### Mode: plans (`references/plans.md`)

1. **Choose the plan's home.**
   - Feature plan: `lae new plan --feature <slug>`.
   - System plan, for something users wouldn't notice (backups, upgrades, cleanup): `lae new plan "<title>" --scope part|project --key XX`, with goals (`XX-G<n>`) and their check steps.
   - If the repository keeps plans in OpenSpec or Spec Kit (`canonical:`), ask once where it should live.
2. **Read context.** `lae context`, the agreed requirements, related decisions, preferences and house rules, the code.
3. **Write the whole plan before asking anything.**
   - **In short** (plain), What will change for users, **Cost** (money, time, anything hard to undo; "none" is a valid answer), Approach (technical).
   - **Steps** that cover requirements, with rough sizes.
   - Risks.
4. **Decide technical questions yourself.**
   - Record each important choice with `lae new decision` (`reason.origin: given`, plain `summary`, `for_you`).
   - Anything that costs money, collects personal data or is hard to undo becomes a question for the owner, with your recommendation.
   - A new outside service gets a line in **Accounts and costs**.
5. **Show what changes.** If the agent's Archify skill is installed and the plan changes the system's structure, attach a before/after diagram.
6. **Ask for the go-ahead** in one message: summary, cost, steps, decisions, questions, then "Shall I go ahead?"
   - On approval, in chat or through a web-app update, run `lae freeze XX plan --by owner --via <channel>`.
   - **Approval is documentary.** It records the owner's go-ahead; it does not grant permissions. The agent's normal permission rules still apply.
7. **Changing an approved plan.**
   - Small adjustments go in the change log.
   - Changes to scope, cost or approach need a new approval and version.

### Mode: system flows (`references/flows.md`)

A **system flow** is how one action moves through the system ("someone books a class"). Recurring jobs people and agents do are **workflows**, which belong to `lae-workflows`; options and research belong to `lae-study`.

1. **Draft the flow** with `lae new flow <slug>`:
   - 3–12 numbered plain steps of at most 25 words, each tagged with its part;
   - branches, each with its condition ("if the class is full…");
   - two steps in a row in different parts follow a connection on the map (add it to the part that starts it if it's missing);
   - what's declared versus observed in the code.
2. **Ask** the open questions in one batch, as above.
3. **Versions.** Freeze the approved version with `lae freeze <flow> flow --by <person> --via <channel>`. Later edits create new versions; recorded activity stays linked to the version it used.
4. **Diagram.** The web app draws flows itself. For a shareable diagram, use the agent's Archify skill when it's installed; LAE never runs Archify.

## 3. `lae-record`

```yaml
name: lae-record
description: Keep the project's engineering record and playbook honest and current - at handoffs, write a log entry saying exactly what was checked (with evidence from lae verify, re-checking earlier work the change touched) and save a checkpoint; record releases, confirmations and problem reports; record important decisions with their reasons or mark the reason unknown, and standing preferences; write up earlier sessions by session ID; handle updates from the LAE web app; keep the map current; run check-ups and progress reports; handle incidents on the live site. Use after finishing, pausing or abandoning work, after an important technical choice or a deployment, or when the user says record/log this, record session <id>, review the decisions, it works / something's wrong, asks how something works, how the project is doing, for an update to send a client, or says something is broken.
```

The body routes to one of four references.

### Mode: log entries, releases and reports (`references/log.md`)

1. **Check the work** against each delivered requirement's check steps. Run automated checks through `lae verify --covers BK-4 -- <test command>`:
   - it runs the command and stores the output, exit code, commit and a fingerprint of the tested files;
   - the requirement then shows **Evidence attached** once the checkpoint commits that same code.

   If the work touched files behind earlier requirements, run `lae verify --recheck --affected` so their proof stays current. Checks you can't capture (trying something by hand) are written down and show as **Reported**. Say plainly what wasn't checked, and how the owner can check it.
2. **Write the entry.** Run `lae new log "<title>" --type … --feature …` and fill in:
   - `delivers`, `checked`, `evidence`, `steps`, `decisions`, a plain `summary`;
   - **What changed**, **Try it yourself**, **How it was checked**, **Technical details**, **Problems and follow-ups**.

   **Outcome and evidence are separate.** `outcome` says what happened (done, partial, abandoned, inconclusive, no code change), whatever the evidence.
3. **Checkpoint.**
   - Stage the files that belong to this work with `git add`. Then, when `workflow.checkpoints: auto` (or after the owner agrees, when `ask`), run `lae checkpoint <LOG-ID>`.
   - It stamps the entry and commits code and record together, with `LAE-` trailers.
   - If it refuses a file (a secret, or very large), tell the owner in plain words. Only the owner can allow it, with `lae allow-once`.
   - If the commit itself fails (a project's pre-commit check, signing), explain the reason in plain words and fix it as part of the work; nothing was half-saved.
4. **Report to the owner** in at most five lines: what changed, how to try it, what wasn't checked, what's next.
5. **Owner or client says it works, or something's wrong** (in chat or a message): `lae confirm <REQ> works|problem --by <person> --via <channel> --on <place> --session <id> --quote "<their exact words>"`. Never record a confirmation the person didn't give. For a problem, investigate, fix, verify and log a `bug-fix` entry.
6. **Undo.** "Undo that" / "go back": show what `lae undo <LOG-ID> --dry-run` will undo, including anything git can't undo (data already changed, a live site, emails sent), and run it after the owner agrees. Never use a hard reset.
7. **Releases.** Follow **Going live** in `project.md`, with the owner's yes for this release. Check the live place afterwards (`lae verify --on live … -- <check>`), then `lae release <version> --place live --verified-by <EV>`, and tell the owner what is now live and what isn't.
8. **Progress reports.** "Send Dana an update": `lae report --for-client --since-last`, summarised in a short message the owner can forward. When they say it was sent: `lae report --sent --to dana --via email`.
9. **Incidents** ("the site is down", "Dana got a strange email"): `lae incident new`, tell the owner in plain words what you know, stabilise first (roll back the live site only with their yes), then fix, check on the live site, and finish the entry with *How we'll stop it happening again*, proposing a playbook rule when one would have prevented it.
10. **Work done outside LAE.** When the digest lists changes made outside LAE, write them up in one batch as history entries (`lae history outside`).

### Mode: decisions and preferences (`references/decisions.md`)

- **New decision.**
  - Run `lae new decision "<the choice>"`.
  - Set `decided_by`; `reason.origin: given` only if the reason existed when the choice was made, otherwise `unknown`.
  - Write a plain `summary` and `for_you` (cost, limits, lock-in).
  - If it replaces an earlier decision, set `replaces` and `replaced_by` on both.
- **Standing preferences** ("always…", "never…", "from now on…").
  - Run `lae pref add "<their words>" --by owner --via chat`. Preferences live in `.lae/project.md`, not in the host's own memory, so they survive a change of agent.
  - A preference you only inferred is `proposed`; ask once.
  - Contradictions become `conflicting`. Never copy preferences into `AGENTS.md` unless the owner asks.
- **House rules and the playbook.** When the owner agrees to a proposed convention: `lae rule adopt RULE-n --by owner`, then `lae playbook draft` so the playbook says it too. When the same kind of problem happens twice, propose a lesson for the playbook (`playbook.md` §2).
- **Batch review of missing reasons** ("review the decisions", or from the web app).
  1. Run `lae list decisions --reason unknown`.
  2. Show them all in one numbered message, each with a short draft where one is supported, labelled **Agent draft · added later**.
  3. Apply the answers:
     - the owner's own words: `origin: added-later`, `by: <person>`;
     - a draft the owner keeps unchanged: stays `agent-draft`, with `reviewed_by: <person>`;
     - blanks stay `unknown`.
  4. Never overwrite a source-stated or person-written reason.

### Mode: sessions and updates (`references/sessions.md`)

- **By session ID** ("record session 01a1…").
  1. Run `lae session show <id> --condensed`.
  2. Write the log entries and decisions the transcript supports. Use `reason.origin: given` only if the transcript states the reason.
  3. Run `lae session mark <id> recorded --records …`.
  4. Report ambiguity, partial reads or unavailable history. Never resume or continue the old session.
- **Catch-up.** In assisted mode, when the digest lists sessions that weren't written up (including ones that ended unexpectedly), handle the owner's request first. Then process them at the first natural handoff of that session and give one summary.
  - In on-request mode, only list them.
  - Paused periods are never backfilled.
- **Web-app updates.** They arrive in the digest at the start of a session, or as a one-line note on the owner's next message during one. For each:
  - answered questions: hand over to `lae-draft`;
  - approved plans: start the work (a withdrawn approval: stop and ask);
  - agreed versions: continue as agreed;
  - a problem report: investigate, fix, `lae verify`, and write a `bug-fix` log entry;
  - new ideas: hand over to `lae-draft`;
  - reason requests: draft the reason, labelled;
  - learned items corrected: fix the record they point to.

  Then run `lae inbox done <id>`.

### Mode: map and check-ups (`references/map.md`)

- **"How does X work?"**
  1. Run `lae context <topic>`.
  2. If the page is current, answer from it in plain words, checking key claims in the code.
  3. If it's out of date, read the code, update the page, run `lae map stamp <id>`, then answer.
  4. Offer `lae open map/<id>`.
- **After work that changed a part of the system,** or when the digest reports out-of-date pages:
  1. Run `git diff <reviewed.commit>..HEAD -- <paths>`.
  2. Update the page only where the meaning changed, then stamp it.
  3. Give every unmapped file (`lae map coverage`) a part.
- **Writing the map** (`model.md` §11): a hierarchy read one level at a time. 3–7 areas at the top named by what they do for people (never a folder name or a bare "Utils"), 2–8 parts inside each, sub-parts for a part with more than about 25 source files or several jobs, at most 3 levels. Roles: internal, service (an outside service), planned, support (tests, docs, assets, tooling; tests in one "Tests" area, one part per area they check). Boxes come from folders and manifests, connections from static imports (with the evidence named), only where a part relies on another to do its job. Parts are created top-down; their pages are written leaves first, then parents summarised from their children. Each part: a one-sentence summary of at most 100 characters naming no files; `paths:` putting every file in exactly one leaf (the most specific glob wins); `depends_on:` as `{id, label}` with a verb phrase from the side that starts it, at the lowest level where it's true; up to 5 Key files as `- path — what it is responsible for`. Flows of 3–12 steps of at most 25 words, with `if`, `otherwise` and `back to n` branches, whose hand-offs follow the map's connections. Stable ids (`lae map rename`, `lae map remove`). `lae check` reports what breaks these rules.
- **Reworking the map** in a project already set up: keep ids, split by adding parts and moving `paths:`, rename with `lae map rename`, update the flows and features, then a log entry, `lae map stamp` for the parts reviewed and a checkpoint; never `lae adopt done map`.
- **Check-up** ("how is the project doing?", or offered by the digest after a long gap): out-of-date pages, requirements without proof or with "Worked before later changes" or "Check now fails", old confirmations, unknown reasons, open health items, dependency age, backup, renewals due, the playbook (`lae playbook status`), unmerged branches holding the owner's statements, and the upkeep list in `model.md` §18. Offer `lae verify --recheck` (it runs the project's checks), and propose system plans for real risks. Never run on a schedule of its own.

**Rules**

- Record at meaningful handoffs, not after every message.
- Recording never interrupts the owner's request or waits for permission.
- No secrets, raw logs or transcript dumps in tracked records. Evidence output stays in local state, with a reference.

## 4. `lae-engineer`

The owner can't review code, so the agent writes what a careful senior engineer would sign off on and keeps the project easy to change for years. The skill doesn't replace the agent's own judgement; it sets the bar and makes it checkable.

**Every change:** know the ground (`lae context`, the playbook, how the project already does this), design it small (which part, what it touches, what can fail), write it clean (one job per function, no speculative layers, no dead code, every guard and retry justified), prove it (tests through `lae verify`, then `lae quality`), review the diff (`review.md`), then record it as `lae-record` says. Never "done" without fresh output.

**References,** loaded only when needed:
- `architecture.md`: where code goes (the map's parts, deep modules, dependencies in one direction), making structure rules checked (import-linter, dependency-cruiser, Go `internal/`), refactoring in small steps (characterization tests, strangler fig, Chesterton's fence, Hyrum's law), recording structural decisions.
- `reliability.md`: timeouts, capped retries with backoff and jitter only for repeatable actions, idempotency keys, atomic writes and transactions, validation at the boundary, backups that have been restored once, OWASP basics, rollback.
- `efficiency.md`: measure first, budgets in the owner's terms, the usual causes (queries in loops, unpaginated lists, repeated work), costs.
- `upkeep.md`: check-ups (quality, tests, coverage, dependencies and vulnerabilities, hotspots, OpenSSF-style basics), setting up missing basics in a sensible order, updating and choosing dependencies, clean-ups.
- `review.md`: a self-review after Google's code review guide (design, functionality, complexity, tests, naming, consistency, failure and safety, leftovers) and verification before any claim.

**Its harness:** `lae quality` runs the project's own formatter, linter, type checker, architecture contracts and dependency audit (whatever the project has set up, from its own environment, never installing anything) and reports each as passing, finding problems, set up but unavailable, or not set up. The Project guide shows the last result as **Code health**.

**Sources it draws on:** Google's engineering practices (code review), Ousterhout's *A Philosophy of Software Design*, Feathers' *Working Effectively with Legacy Code*, Fowler's refactoring and strangler fig, the AWS Builders' Library on timeouts and retries, OWASP Top 10, The Twelve-Factor App, OpenSSF Scorecard, import-linter and dependency-cruiser, and the verification and test-first practices of obra/superpowers.

## 5. `lae-study`

When the project needs a solution, the agent researches it like a careful engineer and shows the answer so the owner can follow it and decide (`studies.md`).

**The method** (`method.md`), scaled to the question (light, standard, deep):
1. Route it: a what/why question goes to the owner; the records may already answer it; a diagnosis goes to `lae-engineer` until the fix is a choice; a rewrite starts from "change it in steps".
2. Frame the question from the goal in the records, as the progress the owner is trying to make.
3. Read the project before the web: the brief's limits, requirements, house rules, decisions (rejected ones too), earlier studies, installed versions.
4. Set 3–5 criteria before looking at options, each from the records or marked as an assumption; musts separate from wants.
5. List the options before searching for support: keeping things as they are, the smallest change that would do, and the strongest real alternatives; rule out the ones that fail a must.
6. Gather evidence, primary sources first, matching the installed version, today's date and the owner's region; health-check any new dependency and confirm it exists under that exact name.
7. Look for evidence against the favourite, and write one premortem line.
8. Try it only when the docs can't answer the deciding question: throwaway code outside the product, recorded as an experiment.
9. Stop when the answer no longer changes; if time runs out, recommend the most reversible option that passes every must.
10. Write it up answer first; for a deep study, a fresh reviewer checks claims against sources.

**References:** `evidence.md` (source quality, the four evidence kinds, dates, uncertainty in words with numbers, never more certain than the weakest claim, no flattery), `presenting.md` (the recommendation panel, options side by side in fixed rows, cost in the owner's terms, balance, demonstrations only when they change the winner, accessibility), `record.md` (the record, `lae study ready`, adopting and setting aside).

**Sources it draws on:** patient decision aids (IPDAS, Option Grids, the 2024 Cochrane review), design docs and decision records (Google, MADR, Nygard), spikes (Extreme Programming), one-way and two-way doors, *Choose Boring Technology*, the OpenSSF guide to evaluating open-source software, GOV.UK writing guidance, and the published research methods of Anthropic, OpenAI and Google deep research.

## 6. `lae-workflows`

When the owner keeps asking for the same job, or keeps correcting it the same way, the agent writes the job down the way it worked and, once the owner approves, installs it as a skill in every coding app (`workflows.md`).

**Capture** (`capture.md`):
- when the owner asks ("remember how we did this", "make this a workflow");
- by offering, right after a job of several steps that verifiably worked and took effort to work out (at most one offer per conversation);
- from `lae workflows candidates`, which lists jobs that recur in the history, as input the agent judges.

It decides first whether the thing is a workflow, a playbook convention, a check, or already written down, and never captures the owner's personal habits into the project.

**Writing** (`writing.md`): the steps for the owner, tagged with who does each, with stop-and-ask points and what varies; the agent's instructions in the Agent Skills format; failures become *Watch out for* lines; nothing copied, nothing private; checked against the last real runs; `lae workflows check` and `propose`.

**Upkeep** (`upkeep.md`): the first uses announced, every use cited in the log, revisions after repeated corrections, edits made outside LAE turned into proposals, retiring what's no longer used, and leaving other skills alone.
