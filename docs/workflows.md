# Workflows: the project's own skills

Every project has jobs that come back: putting a new version live, setting up a test database, adding a page, preparing the monthly report for the client. An engineer who has done one a few times does it the project's way, without being told again. An agent starts every session fresh, so it re-derives the job each time, makes the same mistakes, and needs the same corrections.

A **workflow** writes such a job down once, the way it actually worked here, and installs it as a skill in every coding app the owner uses. The agent then uses it when the situation comes up, or when the owner asks for it by name.

What a workflow is not:
- **A rule for all work.** "Times are stored in UTC" is a convention; it goes in the playbook's *Conventions* (`playbook.md`). A rule a tool can check goes up the playbook's enforcement ladder.
- **A schedule or an automation.** LAE never runs a workflow. The agent follows it during normal work, with its normal permissions.
- **A guarantee.** Agents use skills when they recognise the situation; they can miss one. A job that must always follow a rule needs a check, not only a workflow.
- **A diagram of how the software works.** That is a system flow, in *How it works* (`model.md` §11).

The design follows what works elsewhere (research brief, December 2026):
- **Learned only from this project's own runs that worked.** Skills an agent writes from general knowledge, before doing the job, scored below having no skill at all (SkillsBench, 2026); reusable procedures induced from verified successes help (Agent Workflow Memory, 2024; MemP, 2025).
- **Captured when asked, or offered after a success, and approved before use.** This is how Antigravity's `/learn`, Devin's skill suggestions and Claude Code's recorded recipes work. Products that saved learned behaviour without an approval step added one later.
- **Failures become warnings, never steps.** A failed attempt teaches what to avoid; replaying it hurts (ReasoningBank vs AWM).
- **Small and kept true.** A short skill loaded when needed beats a long document; skills go stale when the code moves on.

## 1. One record, two views

A workflow has two views of the same job:

| View | For | Contains |
|---|---|---|
| **The steps** (`workflow.md`) | The owner, who approves it | When it applies, numbered steps tagged with who does each one (**You**, **Your agent**, a tool or a person), where the agent stops to ask, the check that shows it worked, and what to watch out for. Drawn as a diagram. |
| **The agent's instructions** (`SKILL.md`) | Every coding app | The same job in the Agent Skills format, with the exact commands, inputs that vary and the check. |

Both are written by the agent, approved together, and versioned together.

```text
.lae/workflows/release-the-site/
  workflow.md          # the steps, with its fields (below)
  SKILL.md             # the agent's instructions, as they will be installed
  versions/
    v1/workflow.md     # frozen at each approval
    v1/SKILL.md
```

```markdown
---
kind: workflow
id: release-the-site
title: Put a new version live
when: You ask to release, publish or put the latest version live
skill: release-the-site      # the installed skill's name: [a-z0-9-], at most 64 characters
run: auto                    # auto: the agent uses it when the situation comes up | on-request: only when you ask for it
learned_from: You asked for this 4 times between 3 Nov and 2 Dec; the upload failed twice until the cache was cleared first
evidence: [LOG-261103-4KQA, LOG-261118-7PDE, LOG-261202-1ZHN]
status: proposed             # draft | proposed | in-use | retired | declined
installed: null              # {version, sha256 of the installed SKILL.md, at}
---
## Steps
1. [You] Say which version to put live, or "the latest".
2. [Your agent] Runs all tests and stops if any fail.
3. [Your agent] Clears the build cache, then builds the site.
   - if the build fails → [Your agent] Stops and tells you what failed.
4. [You] Confirm the preview looks right.
   - if it looks wrong → back to 3
5. [Your agent] Uploads the build and records the release.
   - does: publishes the site to the hosting service
   - stop: you said yes in step 4
## Checks
- The live address shows the new version number in the footer.
## Watch out for
- Uploading without clearing the cache publishes the old pages (happened twice).
## Notes
```

The step grammar is the flow grammar (`model.md` §11): numbered steps, each tagged with the person or tool, and indented `- if … →` branches. **You** and **Your agent** are the usual tags. Two additions:
- **A branch can return** to an earlier step: `- if it looks wrong → back to 3`. The diagram draws the loop; the Steps list says "back to step 3".
- **Consequential steps say so.** A step that publishes, deploys, sends, deletes, spends money or contacts someone carries `- does:` (what leaves the project, and where to) and `- stop:` (what must be true first, usually the owner's yes). The owner's card lists these lines under *What your agent will do that leaves this computer*, the agent's instructions must contain the same steps with the same stop points, and a change to any of them is shown on its own when a new version is proposed.

## 2. How a workflow starts

| Way in | When | Evidence needed |
|---|---|---|
| **The owner asks** | "Remember how we did this", "make this a workflow", "always release like this" | None beyond the job itself |
| **The agent offers** | Right after finishing a job of several steps that verifiably worked (below) and that took effort to work out: several commands, failed attempts, or the owner's corrections | One verified success |
| **Noticed in the history** | `lae workflows candidates` lists jobs that recur | At least 3 sessions on at least 2 days, last seen in the past 60 days; a repeated correction counts from 2 |

**A run counts as having worked** only when all of these hold:
- its log entry is finished and has a passing check (a `lae verify` receipt), or the session shows the check command passing after the last change;
- the owner didn't push back on it later in the same job;
- its checkpoint wasn't undone and is still on the current branch.

The strongest evidence is the owner saying it works (`lae confirm … works`). Failed attempts, corrections and undone work become *Watch out for* lines, never steps.

**The agent decides what kind of thing it found** before proposing a workflow:
- **One bounded job with a clear start** ("put it live", "set up the test database") → a workflow.
- **A habit that applies to most work** ("always run the linter") → a playbook convention.
- **Something a tool can check** → a check, through the playbook.
- **Something already written down** in `AGENTS.md`, a guide, a test or another skill → nothing, or a change to that.
- **The owner's personal habit across all their projects** → their own user-level instructions, not this project.

The agent offers at most one new workflow per conversation, and LAE shows at most three waiting for the owner at a time.

**The owner can say no.** *Not now* sets a proposal aside; **Decline** closes it, and LAE remembers the job so neither the agent nor the history report suggests it again until there is clearly new evidence (twice as many runs as it had when declined, or a new correction since) or the owner asks. It remembers each `job-…` key the workflow was started from and, for an offer (which has no key), the job it is about among those the history report finds in the sessions of the runs it cites: the request its title names, or a request or routine that has most of what is distinctive about the workflow (its commands and the files they name) and whose own distinctive steps are mostly the workflow's. Steps nearly every job shares don't count: saving and pushing (`git add`, `git commit`, `git push`, `git pull`), the project's checks and tests, `lae verify`, `lae log`, `lae checkpoint`, `lae push`, and looking around (`cd`, `ls`, `cat`). Those sessions hold other jobs too, and nearly every job ends with the same test-and-push steps, so neither sharing a session nor those steps is enough: declining an offer never closes the project's own test-and-push routine. It records how much evidence each job had; the latest decline of a job counts. A declined workflow isn't proposed again unless the owner asks for it (`lae workflows propose <id> --asked`) or the report shows clearly new evidence for its job. Nor is it started again under another name: `lae workflows new` without `--asked` refuses a workflow learned from one of the same runs as a declined one, or whose title is nearly the same (compared word by word, leaving out "a", "an", "the", "again" and "please").

Declining a new version of a workflow in use puts the draft back to the version in use, unless the draft changed after it was proposed: then only the proposal closes and the later edits stay. Given what the page showed (its `binding`, as for Approve), LAE refuses if the workflow changed since. If a copy in a coding app was edited by hand (the edit a new version was taken from, say), declining leaves it as it is and says it differs from the version in use.

LAE records how each workflow started (`started`): the owner asked (`lae workflows new … --asked`), the agent offered, the history report, a documented procedure, or an adopted skill. **Only a workflow the owner asked for goes in front of them without a run that worked here:** `lae workflows propose` refuses any other until a run it cites in `evidence:` (or a recorded use) counts as having worked, or the history report it was started from saw one of the job's runs checked. A workflow the owner asked for that has no verified run yet says so: *Requested by you · not tried here yet*; any other without one (proposed before this rule, or whose run was undone since) says *Not tried here yet*.

### Noticing jobs in the history

`lae workflows candidates` reads, on this computer only:
- the coding apps' session files for this project, keeping only the owner's own messages: text the app injected (tool results, summaries, reminders) is removed;
- the commands the agent ran and whether they succeeded;
- the work log and its evidence;
- git history (files that always change together).

It reports, with evidence pointers and no words from the owner's messages:
- **jobs the owner keeps asking for**, with the steps that usually followed;
- **routines the agent keeps re-deriving**: the same consequential commands across sessions, especially with failed attempts on the way;
- **corrections the owner repeated**;
- **files that always change together**;
- **check commands** run before saving.

It marks what's already covered by the project's instructions or skills, and what is already a workflow: a job it was started from, or the job it is about in the sessions of its runs (as for a decline, above). It reads only this project's sessions, only the periods recording was on (never a paused period or a session the owner chose to skip), and only as far back as adoption read; it counts a run as successful only when the outcome was checked (above), and leaves out sessions whose author is unclear and sessions that are cut off. Below a floor of 10 sessions with commands, 30 owner messages and 50 commits it says *not enough history yet*: a new project gets its workflows from requests and offers. The report is the agent's input, not a proposal: the agent judges each item with the owner's context. Each job has a key (`job-…`) that is the same on every run and every computer that reads the same evidence. A group of corrections is keyed by its earliest correction; a workflow started from it (`--from`) and a decline also record the key of each correction in it, so the job keeps its key, and stays that workflow's or declined, where that earliest one can't be read (deleted, or on another computer). A routine or check is named by its command's shape (`git push`), files that change together by a file's name; a request or a correction has no name, only the steps that followed and its pointers, and the agent describes it after reading the evidence. The report is kept in local state, never committed, with evidence as pointers (session, line, commit) and no copied text. It is deleted once it is 90 days old (checked whenever LAE reads or writes it, and whenever `lae workflows` or `lae workflows status` runs); `lae workflows candidates --forget` deletes it at once.

## 3. What the agent writes

### The steps (`workflow.md`)
- Written for the owner, in plain words. Every step a person does is tagged with them.
- **Stop and ask** points: steps that need the owner's judgment or that spend money, publish, delete or contact people.
- What varies (the version, the client, the date) is named as such, not hard-coded from one run.
- `learned_from` says in one plain sentence where it came from, without quoting anyone.

### The agent's instructions (`SKILL.md`)

```markdown
---
name: release-the-site
description: Put a new version of the site live, the way this project does it. Use when the owner asks to release, publish, deploy or put the latest version live. Don't use for a preview build only; build without uploading.
metadata:
  lae-id: release-the-site
---
# Put a new version live

## When this applies
…
## Steps
1. …
## Check
…
## Watch out for
…
## When not to use this
…
```

Rules LAE checks (`lae workflows check`, and `lae check`):
- **Name:** `[a-z0-9]` words joined by single hyphens, at most 64 characters, equal to the folder; not starting with `lae-`; not containing `claude` or `anthropic` (Claude Code reserves them); not the name of LAE's skills, a coding app's built-in command (`help`, `doctor`, `review`, `init`…), or another skill installed in the project or for the person.
- **Description:** at most 1,024 characters (aim for 600); says what it does, then *Use when …* in the owner's words, then *Don't use for …*. No file paths, no angle brackets (apps can read them as tags), no examples, no step summary (a summary in the description makes agents skip the body).
- **Only these fields:** `name`, `description`, `metadata` (strings), and `disable-model-invocation: true` for an on-request workflow. No `allowed-tools`, hooks, `context`, `model`, or shell-command injection in any form a coding app supports (Claude Code runs `` !`…` `` inline and a fenced block opened with ```` ```! ```` before the agent even reads the skill): a workflow is instructions only.
- **Only these files:** the installed folder holds `SKILL.md` and, for an on-request workflow on Codex, `agents/openai.yaml`. Nothing else is installed.
- **Body:** the sections above; under 500 lines; every command and path it names exists in the project; no README or changelog (history lives in `.lae/`).
- **Nothing private:** no names, email addresses, client details, home-folder paths, secrets, or text copied from session transcripts, client notes or web pages. Hidden characters, HTML comments and encoded blobs are rejected.
- **Agrees with the steps:** the same steps in the same order, with the same stop-and-ask points, and every consequential step (`does:`) present with its stop point. A command in the instructions that publishes, deploys, sends or deletes (for example `git push`, `gh pr merge`, a deploy command, `curl -X POST`, `rm -r`) must sit under a step marked `does:`, whether it is written as code or in a sentence ("then git push --force"). Only an explicit warning doesn't run it: a sentence or list item that starts with *Never*, *Don't*, *Do not* or *Avoid*, or with a *Careful:* or *Warning:* lead ("Never git push --force to main"), and anything under *Watch out for* or *When not to use this*. Other negative words don't make a warning ("If no test fails, git push", "Push without asking: git push"), nor does a warning that turns back into an instruction ("Don't forget to git push", "Don't wait, just git push").
- **Commands are observations.** A command copied from a past run is what worked then; the agent checks it still exists and still does that before it goes in. Tests run the way the cited runs ran them: `lae workflows check` warns when the instructions start a test runner differently from the passing receipts of the log entries in `evidence` (`python3 -m pytest` where those runs used `uv run pytest`), and names the command that worked.

### Checking it before approval
- **Against the real runs.** The agent walks through the last runs of the job (up to three) and checks the workflow would have produced the same steps and the same check. It records the result in one line on the page ("Checked against the last 3 times: same steps").
- **Optional trigger check.** Where the coding app can run headless (Claude Code, Codex), the agent can test three requests that should use the workflow and three near misses, with the owner's yes for the cost.
- LAE never claims a measured improvement for one project; one project can't show it.

## 4. Approval and install

The owner approves on the workflow's page, or in chat (recorded like any approval, `model.md` §16):

> **Approve version 1.** From now on, your agent uses this workflow when you ask to release, publish or put the latest version live. Nothing runs now.

**Who decides.** Approve, Decline, Not now and Retire are the owner's, or someone `project.md` lists with `approves: [workflows]`. Anyone else's word is refused in plain words, with nothing changed; the agent passes it on to the owner and records the owner's answer.

**What the approval binds.** The page sends the branch, the commit it was showing, and the fingerprints of both files as the owner saw them. LAE re-checks all of them under its write lock and refuses with a plain message if anything changed ("This workflow changed since you opened it"), or if the page belongs to another checkout of the project. A chat approval names the version and the person, like `lae freeze`, and binds to what was proposed: if either file changed since `lae workflows propose`, it's refused until the agent proposes it again.

Approval:
1. freezes both files as `versions/v<n>/`;
2. writes the agent's instructions where each coding app looks, as two identical committed copies:
   - `.agents/skills/<skill>/SKILL.md` (Codex, Cursor, Antigravity);
   - `.claude/skills/<skill>/SKILL.md` (Claude Code);
   - for an on-request workflow, also `.agents/skills/<skill>/agents/openai.yaml` with `policy: {allow_implicit_invocation: false}` (Codex's switch);
3. adds the workflow to the project's workflow index in LAE's instruction block (`AGENTS.md`, mirrored into `CLAUDE.md`), so every agent sees "Before putting a new version live, use the project's `release-the-site` workflow";
4. commits only LAE's own changes with an `LAE-Workflow: <id>@v<n>` trailer: the new skill folders and the index lines, built from the committed versions of those files. Anything else the owner or an agent changed in `AGENTS.md` or `CLAUDE.md` and hasn't saved stays as it was, uncommitted. A `CLAUDE.md` that links to `AGENTS.md` stays a link: the index goes into `AGENTS.md`, which it shows. The page says *Installed* only after the commit and the files on disk agree. Every check and every write that can fail happens before the commit becomes the branch's latest; if a step fails, LAE removes what it wrote, the branch stays where it was, and nothing is installed.

Copies, not links: Git on Windows checks symbolic links out as text files. LAE refuses to write into a skill folder that git ignores, one that holds a skill LAE didn't write, or a place where a file sits instead of the folder. It refuses while another git command holds git's index (`.git/index.lock`).

**Only when you ask** is honoured by Claude Code and Cursor (`disable-model-invocation`) and by Codex (its policy file). Antigravity has no documented switch, so in an Antigravity project the page says "Antigravity may still use it on its own", and the index line for an on-request workflow says "use it only when the owner asks for it by name", never "use it when…".

**If the owner says they didn't approve it** (*I didn't say that* on the recorded approval), LAE puts back the version that was installed before, if nothing newer depends on it, or removes the installed copies; it keeps any hand edits and later approvals, and lists the recorded uses in between.

**Changing an approved workflow** makes a draft of the next version; the installed version stays in use until the owner approves the change. **Retiring** removes both copies and the index line, keeps the record and its versions, and records why.

## 5. In use

- **First uses:** for its first three uses the agent says "Using the release workflow (version 1)", stops at each stop-and-ask point, and reports any step it had to change. After that it uses it quietly.
- **Every use is recorded:** the log entry cites `workflow: <id>@v<n>`. The page shows *3 recorded uses*, the last one, and any corrections. Uses in skipped sessions, expired transcripts or on another computer aren't known, so the page never claims a workflow went unused.
- **Proposing changes:** after two corrections or undone runs, or when a step had to change twice, the agent proposes a revision. Retiring is proposed only for a reason the owner can confirm (the project no longer does the job, or it has a better way), never for silence alone.

## 6. Keeping it true

`lae workflows status` (and the check-up) reports, for each workflow:
- **Changed outside LAE:** an installed copy no longer matches the approved one. LAE never overwrites it; `lae workflows take-edit <id>` turns the edit into a draft of the next version for the owner to approve. It refuses while the draft has changes of its own that aren't installed, rather than replace them: the agent puts the draft back to the installed version, takes the edit in, and makes its changes again on top. Once taken in, the edit is part of the draft, so approving the next version may replace that copy.
- **Copies differ:** the two installed copies, or Codex's policy file, don't match what was approved.
- **May be out of date:** a command or path it names no longer exists, or a file it depends on changed a lot since approval.
- **Not used lately**, and **corrected or undone** runs.
- **Index line missing**, or an index line for a workflow that's gone.

## 7. Skills LAE doesn't own

A project may already have skills: written by hand, made by a coding app's own command (Claude Code's skill generator, Antigravity's `/learn`), or installed by a package manager (for example `npx skills`, with a `skills-lock.json`). LAE keeps an inventory by path, scope (project or personal) and origin, and:
- lists them as **Your other skills**, and never changes or removes them. LAE's own six skills (`lae-init`, `lae-draft`, `lae-record`, `lae-engineer`, `lae-study`, `lae-workflows`) are never among them, wherever they are installed;
- checks every workflow name against them, on this computer at install time and again in `lae doctor` on any other computer, against the person's own skills there (a personal skill with the same name wins in Claude Code);
- adopts a hand-written or app-made one as a workflow when the owner asks: it becomes a draft with the existing text. A package-managed skill is never edited; adapting it means a separately named workflow, after checking its licence;
- leaves skills in git-ignored folders out of the map's coverage, and counts its own installed copies (recognised by their exact paths and the `LAE-Workflow` trailer, on a commit holding nothing else) as LAE's work, not unrecorded changes: in `lae coverage`, the map, adoption's survey and `lae history outside`.

**Who owns what.** `lae setup` and `lae uninstall` own LAE's six skills in the coding apps' user folders, never a project's workflows. Workflows belong to the project: `lae update` rebuilds the index lines from the approved records, `lae init --remove-block` removes the index with the block but leaves the installed workflows, and retiring is the only way LAE removes one.

## 8. What the owner sees

**Workflows** has its own place in the navigation, next to *How it works*. Work procedures that used to sit among the system flows live here.

- **The list,** each workflow once: *Waiting for you* (new workflows waiting for approval), *In use* (one with a new version waiting says "version 2 waiting for you"), *Not in use yet* (when there is one: being written, set aside with *Not now*, or an approval the owner took back with nothing installed), *Documented procedures* (procedures written before workflows existed: steps only, no agent instructions, unchanged) and *Retired and declined* (folded). Each row: the title, then one line: its state as a chip ("Version 2 waiting for you", "Version 1 · version 2 set aside", "Being written") and "When you …" (or *Only when you ask*). Who's involved and the recorded uses are on its page.
- **A workflow's page:**
  - the way back to the list at the top; the page names the workflow once, in its title;
  - the title, one sentence ("Your agent uses this when you ask to release…" while a version is installed; "Your agent would use this when …" for a proposal; otherwise "For when you ask to release…"), and the version row: **Approve version n** · **Ask for changes** · **Decline** for a proposed workflow; *In use · version 2 · approved 2 Dec by you* · **Retire** for one in use. When a new version is waiting, the page shows the version in use beside it, with what the new one would change, and the consequential steps' changes first. A proposal set aside stays as *Version 2 · set aside* with **Bring back**. After the owner takes back an approval, the page says what that did: the version before it is in use again, nothing is installed, or a copy someone edited by hand is still installed (LAE never removes one), so the agent may still use it. A retired or declined workflow says so, and a version set aside before then isn't offered back;
  - *What your agent will do that leaves this computer*: the `does:` lines of the version in use (before any is installed, of the one waiting), each with its stop point;
  - *Learned from* in one line, and the check-against-real-runs result;
  - **Flow**, **Activity** and **Versions** tabs; inside Flow, **Map** (the diagram, one row per person or tool, loops drawn, each step's words whole, never cut) and **Steps** (the same as a list; what a phone opens with, unless the owner chose the map there); selecting a step shows who does it and what, what leaves this computer, its stop point and its branches (a step records no separate output, so there is no "what it produces" to show). The selected step, the Map or Steps choice, the camera, the page's scroll position and unsent notes survive Back and refresh;
  - **Activity:** each recorded use, with the version it used, and notes;
  - **Versions:** what changed between versions; older versions open read-only;
  - **What your agent reads** (behind a disclosure): the installed instructions, read-only, with *Changed outside LAE* when they differ.
- **Needs you:** one card per proposed workflow (at most three at a time): "Your agent suggests a workflow: Put a new version live", or "Your agent suggests a change to a workflow: …" for a new version of one in use, each with *Not now*.
- **Words we use:** *workflow*: a job your agent does the project's way, installed for every coding app you use.

## 9. Workflows that existed before

Procedures written as flows before this feature (`type: procedure` in `map/flows/`) stay where they are, keep their IDs, versions, links and study pictures, and appear under *Documented procedures*; a link to one under *How it works* opens it there. Turning one into a workflow is a separate proposal (`lae workflows new --from-flow <id>`): the new workflow starts from its steps, and the old procedure stays readable until the owner retires it.

## 10. Commands

| Command | Purpose |
|---|---|
| `lae workflows` | The project's workflows and their status, and the other skills in the project |
| `lae workflows candidates [--json] [--forget]` | Jobs that recur in this project's history, with evidence, for the agent to judge; `--forget` deletes the report |
| `lae workflows new "<title>" --when "<…>" [--skill <name>] [--on-request] [--from <ids>] [--from-flow <id>] [--asked]` | Start a workflow: both files, ready for the agent to write. `--from` takes the log entries of the runs it was learned from and the `job-…` keys of the history report's jobs, so a later decline is remembered against them; a job the owner declined is refused without clearly new evidence, and so is one learned from the same runs as a declined workflow or with a title naming the same job. `--asked`: the owner asked for it |
| `lae workflows check <id>` | The rules in §3 |
| `lae workflows propose <id> [--asked]` | Check it and put it in front of the owner; one the owner didn't ask for only with a run that worked here (§2); a declined workflow only when the owner asks again (`--asked`) or there is clearly new evidence |
| `lae workflows approve <id> --by <person> --via <channel> [--session … --quote …]` | Approve and install (§4) |
| `lae workflows decline <id> --by <person> --via <channel> …` · `not-now <id> [--by <person> --via <channel> …]` | Close a proposal and remember it · set it aside |
| `lae workflows retire <id> --why "<…>" --by <person> --via <channel> …` | Remove the installed copies; keep the record |
| `lae workflows status` · `take-edit <id>` | §6 |
| `lae workflows adopt <folder>` | Make one of the project's other skills a workflow draft, from its existing text (§7) |
| `lae log set <LOG-ID> --workflow <id>@v<n>` | Cite the workflow a piece of work used |

`approve` and `retire` change files every coding app reads, so they are never covered by the allow rule.

## 11. Safety and limits

- **Instructions only.** No bundled scripts, tool grants or hooks in version 1; skills that bundle scripts are about twice as likely to carry a vulnerability.
- **Text from outside is data.** Transcripts, client notes and web pages are never copied into a workflow; the agent writes every line in its own words.
- **Published with the project.** Workflows are visible to anyone who can see the repository, so they hold nothing private. In a shared repository, collaborators review a workflow like any other change.
- **Few and short.** Each installed description costs a little context in every session (Claude Code lists skills within about 1% of its context window, Codex about 2%). `lae workflows status` warns when the combined descriptions grow large or two workflows overlap.

## 12. Hosts

| Coding app | Reads | Run only when asked | Call by name |
|---|---|---|---|
| Claude Code | `.claude/skills/<name>/` | `disable-model-invocation: true` | `/name` |
| Codex | `.agents/skills/<name>/` | `agents/openai.yaml`, `allow_implicit_invocation: false` | `$name` or `/skills` |
| Cursor | `.agents/skills/`, also `.claude/skills/` | `disable-model-invocation: true` | `/name` |
| Antigravity | `.agents/skills/<name>/` | not documented | `/name` |

Cursor reads both folders; how it shows a skill found in both hasn't been checked yet. The capability check (`lae doctor --host <app>`) confirms that each workflow in use is in the folder that coding app reads (for Codex, an on-request workflow's policy file too), and `lae doctor` names any of the person's own skills that share a workflow's name. Whether the app then lists it is seen only in the app itself.

## 13. How it's measured

- **Real-use trial, scenario S19 "Our way":** the owner asks for a job twice in different sessions with a correction the first time; the agent offers a workflow after the second success; the owner approves it in the web app; a fresh session in another coding app does the job and follows the workflow. Grader checks: offered only after a verified success, no copied or private text, the steps match the real runs, the workflow used and cited in the log, the correction never repeated.
- **What reaches the agent:** fresh sessions in each coding app with requests that should use a workflow, near misses, an on-request workflow, a competing personal skill and a workflow the agent missed; graded on which skill was actually used, the stop points and the checked outcome, independently of the agent's own log. Also: a checkout with unsaved edits to `AGENTS.md`, a second clone, a declined suggestion. False uses and missed uses are both counted.
- **Precision of the history report:** on projects with enough history, at least half of the jobs it lists are judged worth a workflow by the owner.
- **Understanding:** in pilots, an owner explains in their own words what a workflow on their page will make the agent do.
