# Skills

LAE ships four optional record-keeping skills: `lae-init`, `lae-draft`, `lae-record` and `lae-workflows`.
They are independent of the tools or methods used to write code, research or review. Study records remain in LAE; their format is in the `lae-record` studies reference.
Existing project workflow versions, installations and settings stay intact. See [INSTALL.md](../INSTALL.md) for what happens to retired stock skills.

## How the skills are built

Each skill follows the Agent Skills format:
- `name` matches the folder;
- `description` is under 1,024 characters, with the main use first. Claude Code shows at most 1,536 characters of description plus `when_to_use`.
- the body is a short router. **Mode-specific instructions live in `references/`** and are loaded only when that mode is used, so the four skills keep their always-loaded descriptions short.

All four share `references/shared-rules.md`:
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
| `lae-init` | “Set up LAE for this project” · “Show this existing project in LAE” · “Update or remove LAE” | setup · adopt (`adopt.md`) · reconnect and repair · upgrade and remove (`lifecycle.md`) | `.lae/`, project brief, instruction block, settings, map. For existing projects: everything learned from code, git history and past sessions. |
| `lae-draft` | “Record these requirements” · “Save this plan in LAE” · “Capture this system flow” | `requirements.md` · `plans.md` · `flows.md` | Features, requirements, client notes, questions, plans, system flows, agreed and approved versions |
| `lae-record` | “Record this session” · “Review the decisions” · an LAE handoff when recording is enabled | `log.md` · `decisions.md` · `sessions.md` · `map.md` | Log entries with evidence, checkpoints, releases, reports, decisions and preferences, session write-ups, current map pages, check-ups |
| `lae-workflows` | “Document how we do this job” · “Show the workflow history” · “Approve this workflow” | `capture.md` · `writing.md` · `upkeep.md` | Workflows: steps and versions the owner reviews, with optional installation or export |

The detailed procedures below apply when working on the corresponding LAE records or
when a legacy agreement explicitly calls for them. They are not a prerequisite for work
in a new workspace.

## 1. `lae-init`

```yaml
name: lae-init
description: "Set up, reconnect, repair or remove Like an Engineer (LAE), or populate the project's LAE guide and map. Use only for an LAE setup or adoption request, not to initialize projects in general."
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
description: "Record or revise LAE requirements, approved versions, plans and system flows. Use when the task is to write or review an LAE record, or when project instructions explicitly call for it. Not required for ordinary planning or coding."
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

A **system flow** is how one action moves through the system ("someone books a class"). Recurring jobs people and agents do are **workflows**, which belong to `lae-workflows`; study records belong to `lae-record`.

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
description: "Record or inspect work, decisions, findings, test evidence, history or the codebase map in LAE. Follow the workspace recording setting. This is record-keeping, not an instruction to change, test or deploy code."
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

## 4. `lae-workflows`

When the owner keeps asking for the same job, or keeps correcting it the same way, the agent writes the job down the way it worked and, leaves it for the owner to approve. The owner separately chooses whether to install or export it (`workflows.md`).

**Capture** (`capture.md`):
- when the owner asks ("remember how we did this", "make this a workflow");
- by offering, right after a job of several steps that verifiably worked and took effort to work out (at most one offer per conversation);
- from `lae workflows candidates`, which lists jobs that recur in the history, as input the agent judges.

It decides first whether the thing is a workflow, a playbook convention, a check, or already written down, and never captures the owner's personal habits into the project.

**Writing** (`writing.md`): the steps for the owner, tagged with who does each, with stop-and-ask points and what varies; the agent's instructions in the Agent Skills format; failures become *Watch out for* lines; nothing copied, nothing private; checked against the last real runs; `lae workflows check` and `propose`.

**Upkeep** (`upkeep.md`): the first uses announced, every use cited in the log, revisions after repeated corrections, edits made outside LAE turned into proposals, retiring what's no longer used, and leaving other skills alone.
