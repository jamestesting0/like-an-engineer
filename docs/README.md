# Like an Engineer (LAE)

LAE helps people who don't code build software with an AI coding agent, such as Claude Code, Codex, Cursor or Antigravity, as if a professional engineer were doing the work. The agent keeps proper engineering records in the project:
- what was asked for (requirements, with where each came from);
- how it will be built (plans the owner approves);
- why it was built that way (decisions);
- what was actually done and checked (a log, with evidence and checkpoints);
- how the system works (a map).

A local web app shows all of it in plain language, and the owner can answer questions and approve plans there.

**Status: pre-release (0.1).** LAE can be installed and used (`INSTALL.md`), and is being tried on real projects before its first public release (`roadmap.md`). These documents are its specification.

## The documents

| Document | Read it for |
|---|---|
| [product.md](product.md) | Who LAE is for, what success means, how it compares with existing tools, and the key decisions with their alternatives |
| [model.md](model.md) | What LAE stores in `.lae/` and the exact file formats: features, requirements, questions, plans, client notes, decisions, log entries, evidence, map, adoption record; how status is calculated |
| [adoption.md](adoption.md) | How LAE learns a project that already exists, from its code, git history and past agent sessions, and keeps it understandable for the long term |
| [studies.md](studies.md) | Studies: the agent explains a technical solution visually (walkthrough, options, something to try, evidence) so a person can review and learn it before deciding |
| [workflows.md](workflows.md) | Workflows: jobs the project keeps needing, written down from the runs that worked here, approved by the owner and installed as a skill in every coding app |
| [playbook.md](playbook.md) | The project playbook: a custom set of instructions and guides for each project, so any agent works like staff who know the codebase and its conventions |
| [harness.md](harness.md) | How LAE gets the agent to work like an engineer: the working agreement, hooks, recording modes, checkpoints, setup, session reading, evidence |
| [skills.md](skills.md) | The six agent skills (`lae-init`, `lae-draft`, `lae-record`, `lae-engineer`, `lae-study`, `lae-workflows`) and their exact descriptions |
| [cli.md](cli.md) | The `lae` command reference (used by the agent; rarely by people) |
| [web-app.md](web-app.md) | The web app's design: screens, words, states, interaction and data contract |
| [design/web-app-prototype.html](design/web-app-prototype.html) | A clickable prototype with sample data. Open it in a browser. |
| [UI-CLARITY-REQUIREMENTS.md](UI-CLARITY-REQUIREMENTS.md) | The interface standard every UI change must meet |
| [engineering.md](engineering.md) | How the code is organised, tested and released |
| [real-use-trial.md](real-use-trial.md) | How LAE is tested for real before release: its developer's agent uses it on a new project and on complex existing ones, judged by people and agents who didn't do the work, with independent gate reviews before and after |
| [trial-summary.md](trial-summary.md) | What the real-use trial has shown so far, what changed in LAE because of it, and what remains |
| [roadmap.md](roadmap.md) | Phases, exit criteria and risks |

At the repository root:
- `README.md`: the project's front page.
- `AGENTS.md`: instructions for coding agents working on this repository.
- `PRODUCT.md` and `DESIGN.md`: product context and the visual system, for design work.

## Published and local

This repository is open source. Material is split by where it lives:

| | Published (tracked in git) | Local (never published) |
|---|---|---|
| **Where** | `docs/`, `README.md`, `AGENTS.md`, `PRODUCT.md`, `DESIGN.md`, source code, tests, and later this project's own `.lae/` records | `local/` and `.impeccable/` (both ignored as a whole), `.env*`, editor and OS files |
| **What** | Specifications, user and contributor documentation, design references, decisions meant for everyone | Working notes, drafts, review reports, screenshots, research dumps, archived prototypes, client or personal material |
| **Audience** | Users and contributors who have none of the private context | You and your agents on this machine |

**Rules**

1. Anything not written for a public reader goes in `local/`.
2. To publish something from `local/`, rewrite it for a public reader and move it into `docs/`. Never copy it unchanged.
3. No secrets, client data or personal details in published files. `.gitignore` is a safety net, not access control: check `git status` before committing.
4. Archives and large binaries go to GitHub releases, not the repository.

## Words used throughout

| Word | Meaning |
|---|---|
| **Owner** | The person the software is being built for or by. Often someone who doesn't code. |
| **Client** | Whoever asked for the software. Can be the owner themselves. |
| **Agent** | The AI coding agent doing the work (Claude Code, Codex, Cursor, Antigravity) |
| **Feature** | Something users of the software can notice ("Online booking") |
| **Requirement** | One thing a feature must do, in plain words, with steps to check it |
| **Plan** | How a feature or a system change will be built, in steps; the owner approves it |
| **Decision** | An important choice, who made it, and the reason (or that the reason is unknown) |
| **Log entry** | One piece of work: what changed, what was checked, how to try it |
| **Checkpoint** | The git commit LAE makes at the end of a piece of work, so the project can go back to it |
| **Release** | A version that went live, and where ("what's live") |
| **Evidence** | Captured output of a check (`lae verify`) from a recognised test runner, as opposed to a description of it |
| **Playbook** | The project's own instructions for agents (`AGENTS.md`, nested files, guides): where things go, conventions, what never to do, how to check a change |
| **Place** | Where the software runs, such as the live site |
| **Incident** | Something that went wrong where people use the software, and how it was handled |
