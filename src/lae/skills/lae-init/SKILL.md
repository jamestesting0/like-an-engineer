---
name: lae-init
description: "Set up, reconnect, repair or remove Like an Engineer (LAE), or populate the project's LAE guide and map. Use only for an LAE setup or adoption request, not to initialize projects in general."
---

# LAE setup

Read `references/shared-rules.md` first. Pick the mode:

| The owner wants | Mode | Read |
|---|---|---|
| LAE in a project (new or existing) | setup, then adopt if there's existing work | this file, then `references/adopt.md` |
| LAE on a new computer, or records already here | reconnect | step 3 below |
| "Update LAE", "Remove LAE" | lifecycle | `references/lifecycle.md` |

## New workspaces

Set up LAE itself: run `lae doctor --repo`, then `lae init --dry-run` and explain what will
change. Run `lae init` in the repository the user chose. The `workspace_mode: records`
setting adds a brief and references for recording work, not a workflow for doing it.
Fill in facts already known. Open `lae open` when the user wants the workspace view.
If they ask to build the map or adopt existing records, use the relevant parts of
`references/adopt.md`. Don't require a full adoption, plan, test run or checkpoint to
finish setup. Leave optional backup and host permission settings unchanged unless asked.

## Existing workspaces

If a workspace is already in records mode, reconnect with `lae init` and `lae doctor --repo`.
The steps below are for projects already using the older LAE working agreement.

1. **Tools.** Run `lae doctor --repo`. If `lae` isn't found, follow the repository's `INSTALL.md` (the one-time bootstrap); if that fails, stop and say so plainly. Before step 4 it notes that LAE isn't set up here yet; that's expected.
2. **Git.** Checkpoints are git commits.
   - git missing: say so in one line and install it for the owner's system, or stop.
   - Not a repository: explain version history in one sentence and ask to turn it on (`git init`).
   - No name or email for commits: ask once and set them for this repository only (`git config user.name …`).
   - More than one author on this branch: propose a branch of their own and let the owner choose.
3. **Records already here?** If `.lae/` exists, run `lae init` (it reconnects: settings, merge driver, working agreement) and `lae doctor --repo`, tell the owner sessions and test output from the old computer aren't available here, and finish.
4. **Create the structure.** Run `lae init --dry-run`, summarise what it will create or change in plain words, then `lae init --name "<name>" --summary "<one sentence>" --owner "<their name>"`. It keeps existing instruction files and adds only its own block.
5. **Project brief.** Ask at most five questions in one message, skipping what the repository already answers: what they're building (one sentence); who will use it; for themselves or a client (if a client, who decides what it should do: add them to `people:` in `.lae/project.md` with `role: client` exactly, their business under `org:`, choosing the slug yourself); what it must do first; limits (budget, deadline, devices). Fill in `.lae/project.md`, including **What it needs to run** (what must exist: runtime and version, libraries and how they're installed, settings by name with what each is for and where it's set, outside services and accounts, model or data files; `lae survey --environment` lists what the files show), **How to run it** (the commands: every main action the project has, such as run, test, and for research train and evaluate, each with its exact command in a code block and where it runs: this computer, a server or a cluster), **Going live** once it runs anywhere else (where, and how a change gets there) and, once an outside service is involved, **Accounts and costs** (where a key lives and who owns it, never the key itself).
6. **Settings** (`.lae/lae.yaml`). Don't ask about recording or checkpoints: keep the defaults and say in one plain line what that means ("I'll write things down at natural pauses and keep a saved point after each finished piece of work; Settings in the web app changes this"). Change one only when the owner asks; the values below are for you, not the owner:
   - Recording: `assisted` (default; you record at natural handoffs), `on-request`, or `paused` → `lae recording <mode>`.
   - Checkpoints: save after each finished piece of work (`auto`, default), `ask` first, or `off` → `workflow.checkpoints`.
   - Fewer permission prompts: offer `lae setup --allow-rule` in the owner's terms, with your recommendation ("Your coding app asks before each step I take; shall I let my note-taking run without asking? Saving, undoing and uploading would still ask. I recommend yes."). Only on a yes.
7. **Existing code, history or sessions?** Run `lae survey`. If it finds any, adopt the project: read `references/adopt.md`.
8. **New project with code: first map and playbook.** Map it as `references/adopt.md` step 2 says: layers first from `lae map entrypoints` and `lae map imports` (one part at the top per kind, `--layer`), topics as areas inside the features, 2–8 parts inside each (created top-down: `lae new part "<name>" --parent <id> --role <role>`), every file in exactly one part, labelled connections, Key files with what each is responsible for. Then `lae map stamp --all`. Draft a short playbook with `lae playbook draft` and show it for approval (`references/adopt.md` § Playbook).
9. **Backup.** Offer once, in their words ("Shall I keep a private copy of the project online, on GitHub, so nothing is lost if this computer breaks?"), then connect a private GitHub repository and push after each checkpoint (`workflow.push: true`). If the remote is public, say plainly that names and quotes in `.lae/` would be published, and offer `privacy.raw_sources: local`.
10. **Finish.** `lae check`, then `lae open` (Project guide for an adopted project, Home for a new one). Tell the owner in three lines what exists now and how to carry on: talk to you as usual; open the web app to see progress and answer questions.

**Done when** `lae check` passes with nothing to say about the map, `lae digest` prints, the brief is filled in, and `lae map coverage` is empty (every file in a part, or in `map.ignore`). For an adopted project also: `lae adopt status` shows every step done or deferred, `.lae/adoption.md` lists what was learned, and the baseline checkpoint exists.
