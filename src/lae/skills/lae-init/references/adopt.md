# Adopting an existing project

Goal: LAE understands the project as it is today, with every learned fact honestly labelled, without changing the project. Follow the steps in order; `lae adopt next` always says which comes next, and `lae adopt status` shows where to resume after a break.

## Rules
- **Change nothing** except the new `.lae/` files, the instruction block, playbook files the owner approved, and the final checkpoint. Don't install packages or run build scripts. Run tests only with permission.
- **Look everywhere before saying something doesn't exist:** all branches (`git branch -a`), history (`git log --all -- <path>`), and ignored folders. "Results aren't on this branch, but `origin/main` has 50 of them" is the honest finding. LAE works out backups and remotes itself: don't write health items about them.
- **Invent nothing.** A reason, an agreement or a passing check is recorded only from a stated source. Otherwise: *Agent assumption* (`source: agent`), *Original reason unknown* (`reason.origin: unknown`), *Reported*, *Built, not checked*.
- **Past claims aren't proof.** "All tests pass" in an old session is a report from that day.
- **Only this project's sessions**, read with `lae session show <id> --condensed`. Never resume, continue or edit a session. Never copy raw transcripts into the repository.
- **Partial is fine.** Stop after any step if the session runs long; say what wasn't read yet.

## Steps

1. **Survey.** `lae survey`. Show the owner the summary and the options in one message:
   - **Quick:** code and the last 10 sessions; the map and what the project does today.
   - **Standard (recommended):** plus git history and the last 50 sessions.
   - **Deep:** everything, with the reading estimate.
   Then `lae adopt plan <quick|standard|deep>`.
2. **Map.** The map is a hierarchy the owner reads one level at a time. Read the code top-down, then:
   - **Boxes** from folders and manifests (packages, apps, services); **connections** from static imports, calls, URLs and queries, with the evidence named briefly under **How it works**. Never guess a connection.
   - **Shape:** 3–7 areas at the top, named by what they do for people ("Orders", "Players and rankings"), never a folder name or "utils", "core", "misc"; 2–8 parts inside each; a part with more than about 25 files or several distinct jobs gets parts of its own; at most 3 levels. Outside services (`--role service`) sit at the top beside the areas. Names of 1–4 words.
   - **Order:** write the leaves first with `lae new part "<name>" --parent <area-id> --role <role>`, then each area, summarised from its parts.
   - **Each part:** `summary`, one plain sentence of at most 100 characters naming no files; `paths:` globs, so every tracked source file sits in exactly one leaf part (the most specific glob owns a file); `depends_on:` as `{id: <part>, label: <what this part does with it>}`, a short verb phrase from this side ("saves matches in"), never "uses", "calls" or "depends on", one per pair each way, at the lowest level where it's true (the app rolls them up); under **Key files** 2–5 lines `- path — what it is responsible for` (a folder ends with `/`). Keep ids stable.
   - **Flows** for the 3–5 most important actions with `lae new flow "<action>"`: list the parts it passes through in `parts:`; 3–12 steps of at most 25 words, `1. [part-id] what happens`, with a branch as an indented `- if <condition> → [part-id] what happens`. Two steps in a row in different parts must match a connection.
   - `lae map coverage` comes back empty (generated, vendored and lock files go into `map.ignore`; tell the owner about anything else left out), and `lae check` says nothing about the map. Then `lae map stamp --all` and `lae adopt done map`.
3. **History.**
   - Git: `lae history git` groups commits into episodes. Write one log entry per meaningful episode with `lae new log "<what happened>" --type <type>`, then set `origin: history`, `outcome: done`, the commit range in **Technical details**, and leave `checked` empty (history is never counted as checked).
   - Sessions from before LAE joined, newest first, in batches of about ten: `lae session list`, then `lae session show <id> --condensed`. Skip this conversation and every session `lae coverage --json` lists under `conversations`: they went on after LAE joined, so they aren't history (LAE accounts for them from now on). Pull out requirements the owner asked for (with quotes and `source: chat <host:id> "<quote>" owner`), decisions with stated reasons, problems, promises the agent made (as *Reported*), and unfinished work. Mark each: `lae session mark <id> recorded --records <ids>` or `lae session mark <id> skipped`.
   - `lae adopt done history`.
4. **Features and requirements.** Combine what the code does with what the owner asked for. Each requirement: one behaviour, plain check steps, `agreement: draft`, its source (a session quote, or `code <file>` when only read in the code), and `paths:` listing the files that implement it, so later changes to them are noticed. Behaviour found in code is never treated as agreed. `lae adopt done features`.
5. **Decisions and house rules.** Visible choices (framework, database, hosting, payments, the pinned versions of key libraries in manifests and install instructions, …) become `lae new decision "<choice>" --found --reason unknown` unless a session, commit message or document states the reason (then `--why "<that reason>"`, and name the source in **Why**). Repeated conventions become proposed house rules: `lae rule propose "<rule>" --source "code <file>" --seen-in "<files>"`. Existing instruction files and guides are canonical: their rules become proposed house rules with `--source "docs <file>"`; never rewrite those files. `lae adopt done decisions`.
6. **What works now.** If tests exist, ask once: "Run the project's tests to see what works? This runs the project's code." On a yes, run them with `lae verify --covers <IDs> -- <test command>`, one run per group of requirements the tests cover. Everything else stays *Built, not checked*. `lae adopt done works`.
7. **Health.** For each real risk (no tests for main flows, secrets in the repository, no backup remote, very old dependencies, missing `.gitignore` rules, undocumented parts): `lae new health "<risk in plain words>" --level warn|risk --plan "<proposed fix>"`. Every folder the survey left out is missing a `.gitignore` rule. Only the survey's secrets *in the repository* are committed and a health item; tell the owner about those *in your files, not saved in git* in the review message instead, and propose ignoring them so they never get committed. `lae adopt done health`.
8. **What you learned, and questions.** For each important learned fact: `lae new learned "<fact>" --type <requirement|decision|rule|map|history> --origin <code|history|session|docs> --summary "<where it came from>"`. Then one message to the owner: what the project is for, who uses it, which features matter most, anything they know is broken, optionally reasons for unknown decisions, and the learned items to confirm. Record their answers with `lae learned right|corrected <LEARN-n> ["note"] --by owner --via chat --session <id> --quote "<words>"`, and `lae pref`/`lae rule adopt` for rules they adopt. `lae adopt done review`.
9. **Playbook.** See below. `lae adopt done playbook`.
10. **Baseline.** `lae new log "LAE learned this project" --type research`. Fill it in: outcome `no-code-change`; `features` lists feature folder names (`online-booking`, not its key); `delivers` lists every requirement found in the code; `checked` and `evidence` list the ones whose tests passed in step 6 and their receipts. Then `lae checkpoint <LOG-ID> --adopt` and `lae adopt done baseline`.

Finish with `lae check` and `lae open guide`.

## Playbook

The playbook is the project's own part of `AGENTS.md` (outside LAE's block), so every agent works like staff who know this codebase.

1. `lae playbook draft` writes a proposal in `.lae/playbook/proposals/PB-….md` from the brief, the map, adopted rules, must-never-break requirements and the project's check commands. Read it and improve the wording: every line must be true and come from the records; no client names, secrets or private quotes; a small project gets a short playbook. Rewrite its `summary:` as one plain sentence for the owner ("Your agent will always run the tests before saving").
2. If the project already has instruction files, they're canonical: propose only additions.
3. Show the owner the plain sentence and ask for a yes. On a yes: `lae playbook approve PB-…`, then `lae playbook apply PB-…` (writes `AGENTS.md` and commits it). On a no: `lae playbook reject PB-… "<their reason>"`.
4. For areas with their own rules, propose a nested `AGENTS.md` and point to it from **Where to look** ("Read its AGENTS.md before touching").
