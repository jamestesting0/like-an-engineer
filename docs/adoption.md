# Adopting an existing project

Most projects that need LAE already exist. They were built over weeks of agent sessions, inherited from someone else, or started before LAE was installed. Adoption makes LAE **learn the project**: its code, its git history, the past agent sessions and the existing documents. It then writes the same records a new project would have, each one honestly labelled with where it came from. From then on the owner can understand the project, and the owner and any future agent can keep working on it for years.

`lae-init` runs adoption whenever it finds existing code (`skills.md`, adoption mode). It is resumable and can stop after any step.

## 1. What adoption produces

| Record | Learned from | How the owner sees its origin |
|---|---|---|
| **Project brief:** what it is, who it's for, how to run it | README, code, past sessions, then the owner confirms | "From your docs" / "Said in a past session" → "You confirmed" |
| **Map:** parts, how they connect, flows for the main actions | The code | "Read in the code" |
| **Features and requirements:** what the software does today | The code's behaviour, plus what the owner asked for in past sessions | "Said in a past session" (with the quote) or "Agent assumption" (from the code), until the owner agrees |
| **Decisions:** framework, database, hosting, payment provider, and other choices visible in code and configuration | Code and config. The reason only when a session, commit message or document states it. | "Reason given at the time" (with source) or "Original reason unknown" |
| **History:** what happened before LAE, as log entries | Git history grouped into episodes, plus past sessions | "From project history" (`origin: history`); never counted as checked |
| **House rules:** conventions the project already follows | Patterns repeated in the code (`model.md` §5) and the project's existing instruction files and guides | "Read in the code" / "From your docs" · proposed until adopted |
| **Project playbook** (`playbook.md`) | Map, house rules, decisions, the project's checks and commands | A proposal the owner approves. A project that already has `AGENTS.md` and guides keeps them as they are; LAE proposes only additions. |
| **What works now** | The project's existing tests, run through `lae verify` with the owner's permission | "Checked · evidence attached" for what passes; everything else "Built, not checked" |
| **Health:** risks to fix for the long term | Survey and code | A plain list, plus proposed system plans |
| **Questions:** what only the owner can answer | Gaps found along the way | One batch, each with a recommendation |

Each learned fact is also listed as a `LEARN-n` item, and each risk as a `HEALTH-n` item, in the tracked `.lae/adoption.md` (`model.md` §15). The owner's review of them ("Right", "Not quite") is kept there, so it survives a new computer or a new agent.

## 2. Sources, and how each is read

| Source | How LAE reads it | Never |
|---|---|---|
| **The code** | Inventory by the CLI; understanding by the agent reading files | Run build scripts, install packages or change code during adoption |
| **Git history** | `git log` with dates, messages, trailers, tags, merges and changed paths. `lae history git` groups commits into **episodes** (separated by time gaps, merges and tags, labelled with the parts they touched). | Rewrite history or fetch from remotes without asking |
| **Past agent sessions** | **Claude Code:** sessions stored for this folder and its worktrees. **Codex:** rollouts whose working folder is this project. **Other hosts:** user-supplied exports. All read through `lae session show --condensed` (`harness.md` §6). | Resume, continue or modify a session; read other projects' sessions; copy raw transcripts into the repository |
| **Existing documents** | `README`, `docs/`, ADR folders, OpenSpec/Spec Kit, `AGENTS.md`/`CLAUDE.md`, changelogs. Linked as canonical where they own a topic. | Move or rewrite them |
| **The owner** | One batch of questions at the end, each with a recommendation | Ask what the code or history already answers |

## 3. The steps

`lae adopt status` shows progress. `lae adopt done <step>` marks a step finished, and refuses while `lae check` finds errors in that step's own records (it lists them; another step's errors don't hold it back). Each step records what it finished in local state (`adoption.json`), so a stopped adoption continues where it left off, and re-running skips finished work.

1. **Survey** (CLI only, no model, usually under a minute). `lae survey` collects:
   - languages and frameworks (from manifests), entry points, size, and how many files aren't committed yet;
   - tests and CI;
   - documents, including the project's own `AGENTS.md`/`CLAUDE.md`;
   - git span, number of commits (merges included) and the most-changed areas;
   - past sessions for this project from before LAE joined, and their total size;
   - files that look like secrets (committed ones as *in the repository*, the others as *in your files, not saved in git*), and very large files.

   What LAE wrote is left out: `.lae/`, its record commits (the setup commit among them), the setup conversation, and an `AGENTS.md`, `CLAUDE.md`, `.gitignore` or `.gitattributes` holding nothing but what `lae init` put there. So are files not committed yet inside a folder that tools fill and the `.gitignore` doesn't name (a virtual environment, which holds `pyvenv.cfg`, or `node_modules`, `site-packages`, `__pycache__`, `.tox`, `.nox`); the summary says how many, and in which folders. It writes `survey.json` and a plain summary. Once adoption is finished, `survey.json` keeps what adoption read: a later `lae survey`, as a check-up runs, only prints. It then proposes an **adoption plan** with an estimate of how much reading it takes (condensed characters and approximate model tokens), because reading sessions uses the owner's model budget. `lae adopt status` keeps a running tally of what was actually read against the estimate:

   | Option | Reads |
   |---|---|
   | **Quick** | Code, git summary, sessions from the last 30 days |
   | **Standard** (recommended for most) | Code, all git episodes, the 50 most recent sessions |
   | **Deep** | Everything |

   The owner picks one; it can be extended later.
2. **Map.** The agent reads the code and writes parts (top level first, deeper on demand for large repositories) and their connections. Start the flow catalog with the 3–5 most important actions and add distinct journeys as they are understood. Pages are stamped for freshness.
3. **History.**
   - **Git:** the agent writes one log entry per meaningful episode (`origin: history`, `type` inferred, the commit range as `source`). Not one per commit.
   - **Sessions** from before LAE joined, newest first, in batches. Neither the conversation doing the adoption nor any other session that went on after LAE joined is history: `lae coverage` accounts for those. From each session:
     - requirements the owner asked for, with quotes;
     - decisions, with reasons only when stated;
     - problems and bugs discussed;
     - promises the agent made ("tests pass"), recorded as **Reported** with the session reference, never as evidence;
     - unfinished work, which becomes open log entries or ideas.

     Each session is marked `recorded` or `skipped`.
4. **Features and requirements.**
   - The agent combines what the code does with what the owner asked for.
   - Requirements get plain check steps, `agreement: draft`, and their source: a session quote, or `agent` when only inferred from code.
   - Behaviour found in code is not treated as agreed.
5. **Decisions and house rules.**
   - Visible choices become decision records. A reason is recorded only from a stated source; otherwise "Original reason unknown".
   - Repeated conventions become `proposed` house rules with the places they were seen.
   - Existing instruction files (`AGENTS.md`, `CLAUDE.md`, nested ones) and guides are read as canonical: their rules become house rules labelled "From your docs", and they are never rewritten.
6. **What works now.** If tests exist, the agent asks once ("Run the project's tests to see what works? This runs the project's code.") and runs them through `lae verify`. Passing tests give requirements evidence. Everything else stays **Built, not checked**, with check steps the owner can try.
7. **Health and future-proofing.** A plain list of risks, each with a proposed system plan:
   - no tests for the main flows;
   - secrets in the repository (secret-like files not saved in git are mentioned to the owner instead, with a proposal to ignore them);
   - no off-machine backup or remote;
   - very old or vulnerable dependencies where the package manager reports them;
   - missing `.gitignore` rules;
   - parts nobody has documented.
8. **Questions and review.**
   - One message to the owner: what the project is for, who uses it, which features matter most, anything broken they know about, and (optionally) reasons for unknown decisions.
   - **What LAE learned** goes to the owner for review, each item with its origin label: in chat (the agent records answers with `lae learned`), or in the web app's **Project guide**.
   - Skipped items stay labelled as assumptions.
9. **Playbook.** After the owner's review, the agent drafts the project playbook from the adopted house rules, decisions and map (or additions to the instruction files the project already has), for the owner to approve (`playbook.md`).
10. **Baseline checkpoint.** `lae checkpoint --adopt` commits the new `.lae/` folder as "LAE learned this project", with the trailer `LAE-Adopt: 1`. This marks where LAE's own records begin.

**History and present.** What adoption writes describes work that already exists, so it is never put to the owner as a proposal. Features whose requirements the baseline entry or history entries deliver show as built ("Built before LAE · not checked yet", one group rather than a row of warnings); their requirements say "Built before LAE" instead of asking for agreement; flows unchanged since the baseline read "How it works today" with no approval; decisions written before the baseline say "Found in the code"; history entries carry the date of their last commit. The owner reviews all of this once, through **What LAE learned**. Anything that changes after the baseline (a new requirement, an edited flow) is a proposal like on any project. While adoption is still running, everything it writes counts as learned.

## 4. Rules

- **No changes to the project during adoption,** except the new `.lae/` files, the instruction block, the playbook files the owner approved, and the final checkpoint. Tests run only with permission.
- **No invented history.** A reason, a requirement agreement or a passing check is recorded only from a stated source. Everything else carries its honest label: *Agent assumption*, *Original reason unknown*, *Reported*, *Built, not checked*.
- **Past claims are not proof.** "All tests pass" in an old session is a report from that day, not evidence for today's code.
- **Scope:** only this project's sessions (and its worktrees), only the owner's own stores, secrets redacted, raw transcripts never copied.
- **Bounded:** histories are summarised into episodes; large repositories are mapped top-down; long session lists are processed in batches within the chosen plan.
- **Partial is fine.** A stopped or Quick adoption still leaves useful records, and the guide says what wasn't read yet.

## 5. Keeping the project understandable for the long term

Adoption is the start. These keep a project understandable for years, and across changes of agent, host or person.

| What | How |
|---|---|
| **Project guide** | A living page in the web app built from the records: what it is, how to run it, the main parts, features and their status, how it got here (history timeline), decisions and house rules, health. Anyone new reads it first. `lae guide --export <file>` writes it as a Markdown or HTML file, for example to hand to a developer. |
| **Every session starts informed** | The digest gives the brief, recent work, what's waiting and stale pages; `lae context` runs before a part is changed (`harness.md` §2, §3) |
| **Consistency** | The project playbook and adopted project-wide rules reach every session (digest and instruction files); area rules come with `lae context`, so new work matches how the project is already built |
| **Understanding stays current** | Map pages go stale when their code changes, and the agent refreshes them at the next handoff |
| **Check-ups** | When the owner returns after a long pause, or asks "how is the project doing?", the agent runs a check-up: stale pages, untested requirements, unknown reasons, dependency age, backups. It offers fixes as proposed plans and never runs on its own schedule. |
| **No lock-in** | Plain Markdown and JSON in git, open formats, versioned schema with migrations (`lae migrate`). The records stay readable without LAE, and every agent that reads `AGENTS.md` can use them. |
| **Safe to change** | Every finished piece of work is a checkpoint commit that can be undone (`harness.md` §4) |

## 6. How adoption will be measured

Adoption is tested in roadmap Phase 2 on three real existing projects:
- this repository;
- a developer project with a long history of agent sessions (hundreds of them), which tests session reading at scale;
- a project built by someone who doesn't code, with their permission.

The complex research project used in the real-use trial (`real-use-trial.md`) is adopted only in Trial 1, after Gate A, so that the first real adoption of a project nobody prepared for happens under the trial's safety rules.

| Measure | Target | How it's measured |
|---|---|---|
| Owner rates the Project guide as accurate | ≥ 4 of 5 | Asked in the owner's review session for that project |
| Ten learned facts per project, spot-checked against the code and sources | ≥ 9 correct and correctly labelled | A seeded random sample (`lae list learned --sample 10 --seed <n>`), graded by someone who didn't run the adoption |
| Invented reasons, agreements or passing checks | 0 | The same grader checks every `given` reason, `agreed` requirement and passing status for a source |
| A fresh agent session answers five "how does X work / why is it like this" questions from the records | 5 of 5 | Questions written before the adoption, with answer keys sealed by the grader |
| Adoption stays within the reading budget of the chosen option | yes | `lae adopt status`: the tally against the estimate |
