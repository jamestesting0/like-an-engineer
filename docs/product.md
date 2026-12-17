# Product: who LAE is for, what it must achieve, and why it's built this way

## 1. Users

| User | Situation | What they need from LAE |
|---|---|---|
| **The builder** (primary) | Doesn't know how to code; builds software by talking to Claude Code or Codex, either for their own idea or for a client | Confidence that the agent is doing careful, professional work. A clear view of what was asked for, what exists, what's in progress, what needs their answer and whether it works. All without reading code. |
| **The client** | Asked the builder for software: a studio owner, a small business, a friend | Their wishes understood correctly and tracked. A clear list to agree to. Changes handled visibly. A way to check the result. |
| **An engineer or teammate** (later reader) | Joins or reviews the project | Real engineering records: requirements with sources, plans, decisions with reasons, a log with checks, and a map of the system |

The builder and the client can be the same person. Everything works when "the client" is the builder themselves.

## 2. What "like a professional engineer" means here

LAE makes engineering work visible without choosing how the agent does it. These are examples of what the owner can review:

1. **Find out what's really wanted** before building, and write it down as requirements with where each came from.
2. **Ask the right person the right questions**, once, with recommendations. Never ask a non-coder a technical question.
3. **Get agreement** on what will be delivered, including how to check it.
4. **Plan** anything sizeable and get a go-ahead.
5. **Make technical decisions responsibly** and explain them: what, why, cost and limits.
6. **Check the work** against what was agreed, and say exactly what wasn't checked.
7. **Save checkpoints** so mistakes can be undone.
8. **Keep a log and a map** so anyone, including the next AI session, can understand the project.
9. **Report honestly in plain words.**

## 3. Goals and non-goals

**Goals**

1. A non-coder can answer five questions about their project in the web app in under five minutes:
   - What did we agree to build?
   - What works?
   - What's next?
   - What needs me?
   - Why is it built this way?
2. The agent follows the engineer's loop by default, without being forced and without slowing small changes.
3. Every "it works" claim points to a check that ran or a person who confirmed it.
4. A client's requirements are captured with quotes, agreed in versions, and changed visibly, with impact.
5. **Existing projects work as well as new ones.** LAE learns a project it joins late, from its code, history and past sessions, and explains it in a Project guide the owner can understand and hand on.
6. **Running it is covered too.** Going live, backups, renewals and "the site is down" are handled with the same care as building: written procedures, incident records, and statuses that say what is live.
7. **Every agent works like staff who know this codebase.** A project playbook (`playbook.md`) gives any agent the project's map, conventions, rules and checks, and keeps them current.
8. Records are plain files in the user's project, so any agent or person can read them without LAE. That keeps the project understandable for years, across changes of agent, host or person.

**Non-goals (first version)**

- Replacing the coding agent, the user's chat app, an issue tracker, or OpenSpec/Spec Kit.
- Gates, approvals or hooks that block the agent.
- LAE calling a model or hosting anything.
- Sending live instructions from the web app to a running agent. The web app leaves changes for the agent, which sees them with the owner's next message or at its next session.
- Hosts beyond Codex, Claude Code, Cursor and Antigravity; languages beyond English.

## 4. Success measures

| Measure | Target | When | How it's measured |
|---|---|---|---|
| A non-coder installs LAE and sets up a project using only the setup sentence (`harness.md` §5) | 2 of 3 pilot users, unaided | Phase 4 pilot | Observed session; any help given is noted |
| Five-question task test in the web app (goal 1) | ≥ 4 of 5 correct in under 5 minutes, each pilot user | Phase 0 (prototype), Phase 4 | Fixed questions with answer keys written beforehand |
| Requirements shown as working that have a recorded check or confirmation | 100 % | Always | Enforced by the status rules and `lae check` |
| Coding sessions that changed files and got a log entry by the next handoff | ≥ 80 % | Phase 2 dogfood (≥ 30 sessions), Phase 4 pilot | `lae stats` |
| Questions put to the non-coder that are technical | 0 in 20 question batches | Trials, Phase 4 | A seeded sample (`lae list questions --sample`), graded by someone who didn't write them |
| Summaries rated "I understand this" by pilot users | ≥ 4 of 5 on average | Phase 4 | Rated in the pilot session |
| SessionStart hook p95 with 1,000 records · SessionEnd p95 | ≤ 300 ms · ≤ 100 ms | Phase 2 | Tests, and `lae stats` in real use |
| Sessions blocked or broken by LAE | 0 | Always | `lae stats` and `hook-errors.log` |
| Real-use trial exit criteria (`real-use-trial.md` §6), confirmed by independent Gate B | All met | Before human pilots | Gate B report |

## 5. Is this worth building? What exists already

| Existing option | Good at | Gap for our users | What LAE takes from it |
|---|---|---|---|
| Hosted app builders (Lovable, Replit Agent) | Very approachable. A plan mode that waits for approval. Checkpoints with "roll back here". | The process and history live inside their product. Weak requirement tracking. Not the agent the user already chose. | Plan-then-approve; checkpoints with one-click "go back"; plain change summaries |
| Kiro specs | Per-feature `requirements.md` (user stories with EARS acceptance criteria), `design.md` and `tasks.md`; project-wide steering | Tied to the Kiro IDE; written for developers | Per-feature folder; acceptance criteria per requirement; project brief as steering |
| GitHub Spec Kit | `specs/<feature>/{spec,plan,tasks}.md`; a `clarify` step that scans for ambiguity; cross-checks between files | Developer workflow with fixed commands; asks technical questions too | Clarify before planning; per-feature hub; consistency checks (`lae check`) |
| OpenSpec | Current specs per capability plus change proposals that merge in when done | Developer-oriented; proposal workflow | Agreed versions plus visible changes |
| StrictDoc / Doorstop | Requirements as text in git, with traceability; StrictDoc's web UI needs no git knowledge | Built for regulated engineering; heavy for non-coders | Requirement → work → check trace; a browser view for people who don't use git |
| claude-mem | Automatic memory capture with a viewer | Memory in a database outside the repo; not requirements, plans or checks | Capture without effort (our session queue) |
| Skill-based workflow harnesses (Superpowers, BMAD) | Packaged engineering workflows as agent skills: brainstorm, plan, test-first, review | Written for developers, and they direct how the work runs. LAE leaves execution to the agent and the owner. | Skills as the delivery format; strong planning prompts |
| Agent task trackers (Task Master, Beads) | Task graphs and dependencies the agent works through | They track future tasks, not agreed requirements, proof or decisions; and they're developer-facing | Plan steps with dependencies; work linked back to tasks |
| Host-native features (plan mode, rewind/checkpoints, memory in Claude Code and Codex) | Built in, with zero setup | Session-scoped or host-specific; no shared record a client or another agent can read | Plan approval before building; going back. LAE's records point to these rather than duplicate them. |
| Archify | Validated interactive diagrams from descriptions or repositories; before/after compare | A diagram tool, not a record system | Used through the agent's Archify skill for shareable diagrams and plan before/after views |

The rows for skill harnesses, task trackers and host-native features summarise those tools' public positioning; their current feature sets were not re-verified for this document.

**Verdict.** Build LAE. No existing tool combines four things for someone who doesn't code:
- the tools and agents they already use, with no required engineering skill;
- requirements with sources, agreement and versions;
- an honest built-and-checked status;
- a plain-language view, all in files they own.

The core bet is whether agents follow the loop reliably from instructions and skills alone, without forcing. Phase 2 measures this, and `roadmap.md` lists fallbacks.

## 6. Key decisions

The table preserves the original design decisions. The current [four-skill setup](skills.md) retires the standalone engineering and research skills in D19/D35/D38. For D37, approving a workflow only freezes its records; installing or exporting that approved version is separate. Older installed copies stay in place until the owner changes them.

Each becomes a decision record in this repo's own `.lae/` during Phase 1.

| # | Decision | Chosen | Main alternative rejected | Why |
|---|---|---|---|---|
| D1 | What LAE is | An **engineering secretary and understanding layer**, not a coding orchestrator (`UI-CLARITY-REQUIREMENTS.md` §8.1). Its instruction block sets out the engineer's loop as a working agreement the agent follows; LAE records the result. The agent keeps implementation, tools, tests, permissions, delegation and completion decisions. | A gated orchestrator that runs the loop itself; a record-keeper with no guidance | Non-coders have no process of their own, so the agent needs to know what careful work looks like; the working agreement gives it that. Gates and orchestration fight the host and block work. Guidance plus honest records keeps both the agent's freedom and the owner's trust. |
| D2 | Source of truth | Markdown + YAML frontmatter files in `.lae/`, tracked in git | A database (claude-mem); a hosted service | Readable by any agent and any person; reviewable; owned by the user; works offline |
| D3 | How features, requirements and plans are organised | **A folder per feature** (spec + plan + agreed versions); separate system plans for work users won't notice | One flat list of plans; one file per requirement (Doorstop); one big requirements document | One place per feature for the user, the client and the agent, as in Spec Kit and Kiro; component-level plans stay possible |
| D4 | Requirements format | Blocks inside the feature spec with readable IDs (`BK-4`), sources, quotes and check steps | One file each; free prose | Reads as one document a client can review, while staying exact enough to track, check and trace |
| D5 | Status | **Agreement** (set by people) and **delivery** (calculated by an ordered rule table from stamped checks, evidence receipts, confirmations and git) kept separate. Three proof strengths: *Reported*, *Evidence attached* (a tracked `lae verify` receipt), *Confirmed* (a person tried it). A check stops counting when the requirement's text changes, when the files that implemented it change and no re-check passed, when it was reverted, or when it isn't on the current branch. | A single hand-edited status; evidence typed into records | A hand-edited "done" drifts, and typed-in evidence can't be trusted. A calculated status can't claim something works without proof for the current code (`UI-CLARITY-REQUIREMENTS.md` §2.6). |
| D6 | Questions | Humans get *what/why* questions with recommendations; the agent decides *how* and records it | Ask about everything (developer tools) | A non-coder can't answer "SQLite or Postgres?". They can answer "should people be able to cancel?" |
| D7 | Decision reasons | One field: `given` / `added-later` / `agent-draft` / `unknown` / `study`, shown as "Reason given at the time", "<Person>'s reason · added later", "Agent draft · added later", "Original reason unknown", "From the study, adopted by <person>" | Five provenance fields (prototype) | Keeps "a later explanation never pretends to be the original reason" in a form agents fill in correctly |
| D8 | Checkpoints | **Git commits made by LAE.** At the end of each piece of work, the agent runs `lae checkpoint`. That one command commits the staged code and the log entry together, with machine-readable `LAE-` trailers, and refuses secrets and very large files. `lae undo` reverts code with `git revert` and keeps the records. When to checkpoint (`auto`, `ask`, `off`) is the owner's preference. | Host-native rewind or hidden snapshot folders; asking the agent to format commit messages itself | Git is universal, durable, visible on GitHub and readable by any engineer. Making the commit in one exact command keeps the link between work, record and code reliable. The agent still decides *when* work is finished (`UI-CLARITY-REQUIREMENTS.md` §8.1). |
| D9 | Interface for agents | Agent Skills (`SKILL.md`) + the `lae` CLI; normal conversation for the owner | An MCP server | The same skill format works in all four hosts; descriptions are the only context cost; the CLI is exact and testable. MCP comes later if a host needs it. |
| D10 | Language and install | Python ≥ 3.11 with PyYAML only. Installed by **one sentence to the agent** naming the repository (`harness.md` §5); a one-time bootstrap with `uv`. | npm package; manual install steps | Non-coders can't follow install docs, but their agent can. Reuses the `tum-mcp` installer pattern. |
| D11 | Recording | Three modes: **assisted** (default; records at meaningful handoffs and catches up missed sessions), **on request**, **paused** (no backfill on resume). Powered by the instruction block, the SessionStart digest (which also catches sessions that crashed), a context-only UserPromptSubmit hook and the SessionEnd queue. | A blocking Stop hook; a background AI summariser | No forcing, no extra model cost, no session lost; the modes stay distinct (`UI-CLARITY-REQUIREMENTS.md` §8.4) |
| D12 | Web app role | **Companion**: view everything; answer, approve, confirm or report, add ideas. Changes reach the agent through tracked inbox items (with a local event cache), with the owner's next message or at its next session. | A cockpit with a live agent connection; read-only | Matches the earlier demo's behaviour, and works with every host without fragile live integrations. Confirmed 1 Dec 2026. |
| D13 | Web app stack | Plain HTML/CSS/JS served by `lae open` on 127.0.0.1; no build step | React/Vite | The user's choice; ships inside the Python package |
| D14 | Diagrams | **Built-in interactive map and flow canvas** (select, explore one level, pan/zoom, Fit, Back), the workspace's primary view. **Archify** when installed, for shareable diagrams, plan before/after comparisons and code-health analysis. | Embedding Archify as the only map; Mermaid only | Graphs are first-class and need a stable interaction contract (`UI-CLARITY-REQUIREMENTS.md` §6), which an optional external tool can't guarantee. Archify is purpose-built for validated, shareable explanations; the user pointed to it. |
| D15 | Codebase understanding | Agent-written part and flow pages in plain words, with git-based freshness | Static analysis first | Explains purpose (what non-coders need); works for any language; freshness is still calculated |
| D16 | IDs | Feature keys + numbers for requirements, questions and steps; date+random IDs for decisions, log entries and client notes | Sequential numbers everywhere; ULIDs | Readable where people say them aloud; collision-free where parallel sessions write |
| D17 | Local state | `$(git rev-parse --git-common-dir)/lae/` | `.lae/local/` + gitignore | Never committed, shared across worktrees |
| D18 | Hosts | **Initial targets: Codex, Claude Code, Cursor and Antigravity** (`UI-CLARITY-REQUIREMENTS.md` §8.1). Built in that order: Claude Code and Codex first, then Cursor and Antigravity, all before 1.0. OmO is a separate operating layer, not a host. | Two hosts only; all four at once | The four are the agreed launch set. Claude Code and Codex share almost identical skill and hook formats, and Antigravity also reads `.agents/skills`, so building in this order reuses the most. |
| D19 | Skills | **Public skills, each with mode-specific instructions in its `references/`:** `lae-init`, `lae-draft`, `lae-record`, then `lae-engineer` (D35), `lae-study` (D38) and `lae-workflows` (D37), each added at the owner's request (`UI-CLARITY-REQUIREMENTS.md` §8.1) | Five narrower skills (considered in the first revision) | Conversation is the interface, so few public names is simpler. References keep each mode precise without extra always-loaded descriptions; each description is kept short because every session pays for it. |
| D20 | Language | English first; interface text in one file | Several languages from day one | The user's choice; translation stays a contained job |
| D21 | Existing projects | **Adoption:** LAE learns an existing project from its code, git history (grouped into episodes), past agent sessions and documents. It writes the same records as for a new project, each labelled with its origin, then one question batch, a Project guide and a baseline checkpoint (`adoption.md`). | Starting records from scratch; importing every commit or message verbatim | Most real projects already exist. Labelled, summarised learning gives understanding without invented history, and the owner chooses how much reading (model budget) to spend. |
| D22 | Windows | **Supported in 1.0,** alongside macOS and Linux: CI on all three from Phase 1; launcher as a Windows shortcut; hook timings measured on Windows before release | macOS and Linux only at first | The owner asked for it. Non-coders are often on Windows, and hosts run there. |
| D23 | Permission prompts | **An optional, narrow allow rule offered during setup** (`harness.md` §5): read and record commands only; anything that runs code, undoes work or installs keeps the host's normal approval | No rule (a prompt on every `lae` call); allowing all of `lae` | Constant prompts would teach non-coders to approve everything; a broad rule would bypass the host's safety |
| D24 | Web-app writes | **Committed automatically** as small `.lae/`-only `LAE-Record` commits (`model.md` §10) | Leaving them for the owner to commit | A non-coder won't commit by hand, and uncommitted answers can be lost or never reach another clone |
| D25 | Research projects | **No separate record kinds in 1.0.** Experiments are log entries of type `experiment` (question, setup, result, what it means), with `outcome: inconclusive` allowed; results that can't run locally are "Built, not checked" with how to run them | Experiment, dataset and model-run records | The general records already fit; the real-use trial on a research codebase will show whether more is needed |
| D27 | Project playbook | **LAE writes and maintains each project's own agent instructions** (`AGENTS.md`, nested `AGENTS.md`, area guides, enforced checks) from its records, with every rule approved by the owner (`playbook.md`) | Only LAE's generic working agreement; a separate LAE-only rules file | The owner asked for it. Agents follow conventions they can see in the files they already read; a pattern proven on real projects. |
| D28 | Honest proof | Evidence only from recognised test runners that ran tests, with the check steps they cover; proof shows its age and where it was seen; statements the agent records for people carry their words and are acknowledged by the owner | Any successful command counts as evidence | An independent review showed `verify -- true` and silent agent-recorded confirmations could make a feature look done |
| D29 | Explaining technical solutions | **Studies** (`studies.md`): the recommendation first, options compared side by side against criteria from the project, a walkthrough, labelled and dated evidence, and what wasn't researched; a demonstration only when changing an assumption changes the winner; adopting one records the decision with the study's substance | Long chat explanations; diagrams pasted into chat; a demonstration in every study | The owner asked for it. Decision aids improve understanding and choices that fit what people value (Cochrane 2024); there's no evidence interactive displays beat good static ones, so demonstrations are the exception. A study always recommends (most people want the expert's view), unlike patient decision aids. |
| D30 | Building before human testing | **Build now; test with people at the pilots.** The Phase 0 prototype test runs with an owner-persona agent and a separate grader as stand-ins; the same five-question test runs with real people who don't code in Phase 4, before release | Waiting for testers before writing code | The owner asked for a complete product without waiting. Agents can't replace people, so release still requires the human pilots. |
| D31 | Web app libraries | **None.** The web app is plain HTML, CSS and JavaScript served by Python's standard library; record text is shown through a small escaping Markdown renderer (paragraphs, lists, emphasis, code, links) instead of vendored `marked` and `DOMPurify` | Vendored Markdown and sanitiser libraries | Records use a small subset of Markdown; escaping everything first and allowing only that subset is simpler to audit than a general sanitiser |
| D32 | Reading Claude Code sessions | **A direct, version-tolerant reader** of the JSONL transcripts, tested on fixtures; the Agent SDK stays optional | Requiring `claude-agent-sdk` | One dependency fewer; the reader only needs user and assistant messages and tool calls |
| D33 | Web-app data | **One state document per page load,** with statuses computed by the server, and lists windowed in the browser (`web-app.md` §12); paged endpoints arrive only if a project's state document passes 5 MB | Paged endpoints from the start | Measured on the two-year profile, the full state stays well under that size, and one document keeps the app simple and consistent |
| D35 | A fourth skill for the code itself | **`lae-engineer`** (architecture, reliability, efficiency, upkeep, self-review) plus `lae quality`, which runs the project's own professional tools | Leaving code quality to the agent's defaults; reinventing linters inside LAE | The owner asked for production-grade, maintainable code (2 Dec 2026). The owner can't review code, so the bar has to be explicit and checked; established tools (ruff, eslint, mypy, tsc, import-linter, dependency-cruiser) already do the checking |
| D37 | The project's own workflows | **Workflows** (`workflows.md`): recurring jobs written down from this project's own runs that worked, approved by the owner as steps, installed as skills for every coding app (`.agents/skills` and `.claude/skills`, committed copies); captured when asked or offered after a verified success, with `lae workflows candidates` reading the history; instructions only; skill `lae-workflows` | Generic skills written from the model's knowledge; saving learned behaviour without approval; one folder for all hosts; links instead of copies | The owner asked for it (2 Dec 2026). Skills written cold scored below no skills, while procedures induced from verified runs help; tools that saved learned behaviour without approval added approval later; no single folder reaches all four hosts and Git on Windows breaks committed links. |
| D38 | Researching solutions | **`lae-study`**, a dedicated skill that owns studies: route the question, size the research to the stakes, criteria from the records before options, keeping things as they are always an option, evidence against the favourite, dated primary sources, honest confidence, and the owner's priorities asked, never weighted by the agent | Studies as one mode of `lae-draft` with a two-word method ("Research first") | The owner asked for a dedicated skill (2 Dec 2026). Agents' research fails in known ways (outdated APIs, invented packages, one-sided confident answers, agreeing with the owner's guess); each needs an explicit rule. |
| D36 | Managing LAE itself | **`lae update`, `lae uninstall`, `lae skills`, `lae version`, setup that finds the coding apps, and a short grouped help** (after the owner's tum-mcp) | Three-step manual updates; one host at a time | A person should manage LAE in one command each, and see only the commands they run |
| D34 | Packaging | Package `like-an-engineer`, import name `lae`, installed with `uv tool install`; Python ≥ 3.11; PyYAML is the only dependency | Several packages | One install command for the agent to run |
| D26 | Long-running projects | **Bounded, incremental screens** (`web-app.md` §12) designed and tested against a "two years in" profile; records filed by month | Paging added later when it hurts | The owner asked for it. Lists that grow without limit become unreadable long before they become slow.
