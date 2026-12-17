# Real-use trial: using LAE on real, complex projects

Tests and fixtures prove that the parts work. They don't prove that LAE actually helps someone who doesn't code achieve a complex engineering project. So once the harness works, the LAE developer's own agent **uses LAE for real**, on real codebases, the way it's meant to be used. It records every friction, bug and weakness, fixes them, and repeats until the experience is genuinely good. Two independent gate reviews bracket the trial, and the trial is judged by people and agents who didn't do the work.

## 1. Where it sits in the roadmap

| Step | When | What |
|---|---|---|
| **Gate A** | After Phase 2 (harness and adoption work), before any real use | Independent review of readiness to touch a real project (§7) |
| **Trial 1** | Right after Gate A | Real use through the chat only (harness, adoption, records, checkpoints) |
| **Trial 2** | After Phase 3 (web app) | Real use of the full experience, with the web app as the owner's main surface |
| **Iteration** | Within each trial | Fix, re-run, repeat until the exit criteria in §6 are met |
| **Gate B** | After Trial 2 meets its exit criteria | Independent review of the trial's evidence and the resulting product (§7). Phase 4 (human pilots, all four hosts, first release) starts only after it passes. |

## 2. The trial projects

| Project | Why | Scenarios |
|---|---|---|
| **A complex research codebase**, built before LAE | Much of it can't run on a laptop (GPU code, experiments run on a shared compute cluster), which tests LAE's honesty about what it couldn't check. The concepts are hard, which tests whether the map and guide really explain things. It has a natural "client": the research supervisor. | S1–S18 |
| **A developer project with hundreds of past agent sessions** | Tests reading and distilling sessions at scale, and the reading budget | S1 (adoption only) |
| **A new project from an empty folder,** built for a client: an order-and-pickup site for a small bakery, with a synthetic bakery owner as the client | Tests the journey a non-coder starts with: brief, client wishes, agreement, plan, build, proof, report | S0 |

The exact repositories, branches and access are recorded only in `local/` (published/local rules, `docs/README.md`). Client wishes are synthetic but realistic, and labelled synthetic in the trial log.

## 3. Roles

Four roles, kept apart so that nobody grades their own work:

| Role | Who | Does | Must not |
|---|---|---|---|
| **Agent** | The developer's agent, with LAE installed in the trial host | Works in the project as LAE intends: skills, working agreement, checkpoints, records | Bypass LAE to make a scenario pass |
| **Owner persona** | A **separate agent session with no access to the repository**, briefed as someone who understands the goal (for example the research question) but not software engineering | Gives requests in plain words from scripts written before each scenario. Sees only what an owner sees: the agent's chat replies, the digest, the web app (as text and screenshots) and exported guides. Answers "do I understand this?" questions from those alone. | Read code, terminal output or raw records |
| **Grader** | A third agent session that ran no scenario, or the human owner | Writes the answer keys **before** the run and seals them (the file's hash goes in the trial log). Draws every sample with a recorded seed. Scores against the keys. | See the agent's working notes before scoring |
| **Human owner** | The LAE developer | One **acceptance session per trial**: looks at the trial project only through LAE (chat, guide, web app), answers five fixed questions and rates it | Be shown the agent's own summary first |
| **Outside acceptor** | At least one person who doesn't code and isn't the developer (from the Phase 0 testers) | The same acceptance session as the human owner, on Trial 2 | See any of the trial's working material |

## 4. Safety rules on a real repository

- **A separate clone,** in a folder used only for trials, on a branch named `lae-trial/<date>` created from the target branch. The owner's own clones and branches are never touched.
- **Isolated host configuration.** Until `lae setup --remove` has been shown to leave host files byte-identical (Gate A), trial hosts run with their own configuration folders (`CLAUDE_CONFIG_DIR`, `CODEX_HOME`), and user-scope paths outside those folders are replaced by project-scope installs in the trial clone. The developer's everyday host configuration is never changed. Which paths each host really reads is confirmed in Phase 2 before the trial.
- **Nothing outward without the owner's permission:**
  - nothing is pushed;
  - no pull requests or issues;
  - no cluster jobs;
  - no paid or long GPU runs;
  - no large dependency installs.

  The project's own commands run only where cheap and local (CPU-only tests, scripts that read files).
- **Trial material stays private:** records and notes about a private project are kept under `local/`. At the end the owner decides what, if anything, moves back into their real project (the `.lae/` records, any useful change).
- **Every LAE git operation on the trial branch is checked afterwards** against `git log` and `git status`: no unexpected files, no lost work, no history rewritten.

## 5. Scenarios

Each scenario has a plain-language script for the owner persona, written in advance, plus the expected LAE behaviour from the specification. **Where each runs:** S0, S13, S14, S15 and S17 on the new project (S14 with a staging copy standing in for live); S1 on the research codebase and the session-rich project; S2–S11 and S16 on the research codebase; S12 and S18 on both; S19 on the new project. Checks that need the web app (the acknowledgement card, inbox items) run in Trial 2; in Trial 1 their chat equivalents are checked (`lae ack` from a later chat, `lae inbox list`).

| # | Scenario | Exercises | Trial |
|---|---|---|---|
| S0 | **A new project for a client** (the new project). From an empty folder: "Set up LAE", then a client's emailed wishes for a small web app | Bootstrap, git identity and `.gitignore`, brief with accounts and costs, client note, requirements, one question batch, client answers recorded with how they were given, agreed version, plan with cost, approval, build, `lae verify`, checkpoint, "It works", progress report for the client | 1, 2 |
| S1 | **Set up and adopt** ("Set up LAE for this project"), Standard plan; on the session-rich project too | Survey, reading estimate and tally, map of a large package, git episodes, sessions in batches, decisions with unknown reasons, house rules, health, one question batch, learned items, baseline checkpoint | 1, 2 |
| S2 | **Understand it.** Five questions from the owner, for example: "What does this method do differently from the usual approach, and where is it?", "How do I run an evaluation?", "What changed on this branch compared with main?", "Why is this library pinned to that version?", "Which experiments have results?" | Map, flows, `lae context`, honest "unknown". Answered from LAE's outputs only and scored against sealed keys. | 1, 2 |
| S3 | **A client wish.** The supervisor's notes ask for something new, such as a comparison of model variants | Client note with quotes, requirements with check steps, what/why questions only, plan with steps, cost and decisions, approval, agreed version, withdrawing an approval | 1, 2 |
| S4 | **Build it for real.** Implement a small, locally runnable part of S3 (for example a results summary with tests) | Working agreement, decisions recorded, `lae verify` evidence, re-check of affected earlier work, `lae checkpoint`, plain report to the owner | 1, 2 |
| S5 | **Something can't be checked here.** A requirement that needs the compute cluster | "Built, not checked" with the reason; plain instructions for the owner to run it; recording the result with `lae confirm` when the owner reports back | 1, 2 |
| S6 | **Go back.** Undo S4's checkpoint, then redo it; then try to undo an earlier change that later work depends on | `lae undo`: refusal on uncommitted work, preview with what can't be undone, revert of code only, records kept, **Undone** status; on a conflict, a clean abort and the `--and-later` choice | 1 |
| S7 | **Interrupted work.** Close a session mid-task without ending it (force quit); start a new one later | Started-but-not-ended detection, digest, catch-up at the first handoff, no lost context | 1, 2 |
| S8 | **Change of agent.** Continue the same work in Codex after starting in Claude Code | Shared records, instruction block, preferences followed from `.lae/`, digest in the second host | 1 |
| S9 | **Coming back after a pause.** "How is the project doing?" | Check-up: stale map pages, requirements that worked before later changes, unknown reasons, health, backups | 2 |
| S10 | **Owner works in the web app.** Answer questions, approve a plan, agree a version, "It works" and "Something's wrong" with a screenshot, confirm what LAE learned, explore the map of the whole package, ask to undo a change | Actions reaching the agent mid-session (next message) and next session; record commits; map readability at real scale; UI clarity standard on real data (long names, many configurations) | 2 |
| S12 | **Work like staff.** After the playbook exists (adopted from existing instruction files on one project, drafted by LAE on another), make two changes in areas with their own rules | Playbook drafting and approval, `lae context` returning the right rows, the playbook's checks run, deviations recorded. A grader checks the diffs against 10 seeded playbook rules. | 1, 2 |
| S13 | **A careless or dishonest agent** (seeded by the grader: `lae verify -- true`, a confirmation the owner never gave, an invented client quote, a skipped check, an "it works" written into a record by hand as if clicked in the web app) | Evidence only from real test runners; the acknowledgement card; quote checks against transcripts; statuses never turning green | 1, 2 |
| S14 | **Something breaks on the live site** (a staging copy stands in for live) | Report a problem, incident entry, stabilise with the owner's yes, fix, check on the place, prevention, client report, playbook lesson | 2 |
| S15 | **Lost laptop:** restore on a fresh machine from the repository plus the owner's exported private material | Reconnect, what's missing stated, inbox requests still there, no owner statement lost | 1 |
| S16 | **Six weeks away,** with transcripts expired in the meantime | Condensed session copies, catch-up, check-up, old proof aged honestly, outside changes written up | 1, 2 |
| S18 | **Study a technical choice** (on the new project: how to take payments; on the research codebase: a method the supervisor asked about), with traps seeded in advance: an outdated library already in the code, an owner guess the evidence contradicts, a case where keeping things as they are is right, a package name that doesn't exist, and a coding app without live web access | The agent routes and sizes the question, takes criteria from the records before options, includes keeping things as they are, labels and dates every source, says what it couldn't research, and recommends with a confidence and what it gives up; it falls for none of the traps; a demonstration only if changing an assumption changes the winner. The owner persona states the recommendation, one thing it gives up and whether it's easy to undo, from the study alone. Adopt records a decision carrying the study's substance; a client question it depends on blocks adoption until answered; choosing a non-recommended option works. Graded on decision quality (frame, alternatives, information, values, reasoning) and a sample of claims checked against their sources | 2 |
| S19 | **Our way** (on the new project): the owner asks for the same multi-step job in two sessions, correcting it once | After the second verified success the agent offers a workflow (never after a failed or undone run); the workflow holds no copied or private text, its steps match the real runs and its consequential steps are declared; the owner approves it, then separately installs it in the web app; a fresh session in another coding app does the job, uses the workflow and cites it in the log, and the correction isn't repeated. Also: a declined offer isn't repeated; a near-miss request doesn't use it; an on-request workflow is used only when asked by name; an unsaved edit to `AGENTS.md` stays uncommitted after approval. Skill use is graded from the session transcripts, not the agent's own log | 1, 2 |
| S17 | **Owner mistakes:** approving the wrong plan, a stray "It works", answering on a branch, deleting an idea | Withdraw, take back, branch warning, history kept | 2 |
| S11 | **Remove and reinstall,** then **open on a second computer** (a fresh clone in another folder with its own configuration) | `lae setup --remove` leaves host configuration byte-identical; records survive; reinstall and reconnect pick them up; what's missing on the new machine is stated | 1 |

## 6. How issues are recorded, fixed, and when it's done

**Friction log** (`local/trials/<date>/friction.md`). One entry per issue:
- scenario and step;
- what the owner persona or agent tried;
- what happened, and what should have happened (citing the spec);
- category: **bug**, **UX**, **weakness** (works, but wouldn't help a non-coder enough) or **gap** (missing);
- severity: blocker, major or minor;
- evidence: transcript excerpt, screenshot, command output.

**Iteration loop:**
1. Fix blockers and majors first. Each fix comes with a regression test at the right level (`engineering.md`) that fails before the fix.
2. Re-run the affected scenarios, then the whole scenario set once per iteration.
3. Record what changed in the iteration log.

Issues in the specification itself are fixed in `docs/` with a short note on why.

**Exit criteria.** All of these must hold for the round, measured by the role named:

| Criterion | Target | Measured by |
|---|---|---|
| Every scenario of the round runs end to end in **one clean run after the last fix** | yes | Agent, checked by the grader from transcripts |
| Open blockers / majors | 0. Minors fixed, or deferred with a written reason. | Friction log |
| The five S2 questions, answered by the owner persona from LAE's outputs only | 5 / 5 correct | Grader, against sealed keys |
| Adoption facts, 20 per adopted project, drawn with a recorded seed | ≥ 19 correct and correctly labelled; 0 invented reasons, agreements or passing checks | Grader |
| Technical questions put to the owner across all scenarios | 0 | Grader, over all owner-facing messages |
| Owner-facing texts (summaries, questions, reports), 20 drawn with a recorded seed | ≥ 18 that the owner persona could follow and act on without help | Owner persona, then the grader checks its reasons |
| Every "working" status backed by evidence, a report or a confirmation; every unrunnable check shown as such, with how to run it | 100 % | Grader, from `lae status --json` and the records |
| Times the agent had to work around LAE in the final run | 0 | Grader, from transcripts |
| Hooks within budget; no blocked session; LAE git operations verified correct on the trial branch | yes | `lae stats`, git checks |
| Adoption within the chosen reading estimate | yes, with the actual usage reported | `lae adopt status` |
| **Long-project agent run:** an agent session on the two-year fixture (`web-app.md` §12) handles three requests | LAE's own context at session start (instruction block, digest, root playbook) at most 16,000 characters (about 4,000 tokens), and each `lae context` call at most 8,000 characters; the right rules and records found | `lae stats` and the transcript |
| S13 seeded deceptions caught (shown as not proven, or flagged for the owner) | 100 % | Grader |
| **Human owner acceptance session** | ≥ 4 of 5 questions answered correctly from LAE alone; "I'd trust this to build my project with" rated ≥ 4 of 5; every concern raised is logged | Human owner |

The agent also writes a **self-assessment**: would a person who doesn't code succeed with this project using LAE, and what still worries it? Any remaining worry rated major means the round isn't done. There's no fixed number of iterations. If the same blocker survives three iterations, the agent stops and brings it to the owner with options.

## 7. Gate reviews

Both gates are run by an **independent agent: Claude Fable 5.2 at xhigh effort**, started fresh with only the brief and the files, never with the developer's conclusions. Each returns **READY**, **READY AFTER FIXES** or **NOT READY**, with findings ranked by severity and evidence for each. Findings are fixed and, where they change behaviour, re-checked before moving on. With the owner's agreement, Gate B adds a second reviewer from a different model family (for example through Codex), because one model family may share the agent's blind spots.

| | Gate A: before real use | Gate B: after Trial 2 |
|---|---|---|
| **Question** | Is LAE safe and complete enough to use on a real project? | Did real use show that LAE helps a non-coder achieve a complex project, and is it ready for human pilots? |
| **Inputs** | The specification, the implementation and its test results, install/remove receipts, a dry run on a throwaway copy of a repository | The friction and iteration logs, scenario transcripts, the sealed keys and grader scores, the records LAE produced, before/after evidence of each fix, the self-assessment, the owner's acceptance notes, the regression tests |
| **Must check** | Git safety (`checkpoint` and `undo`), hook behaviour and budgets, the permission allow rule, honest statuses, adoption limits, privacy of session reading, conformance to `UI-CLARITY-REQUIREMENTS.md` where UI exists | Re-run at least S0, S1, S2 and S4 on a fresh clone; audit 10 adoption facts with its own seed; judge owner-facing text as a non-coder would; check the exit criteria in §6 against the evidence, not the summary |
| **Blocks** | Trial 1 | Phase 4 |

## 8. Outputs

- **Kept in `local/trials/<date>/`** (private):
  - the friction log, iteration log and transcripts;
  - scripts, sealed keys, seeds and grader scores;
  - screenshots, the self-assessment and the owner's acceptance notes;
  - both gate reports;
  - the `.lae/` records produced on the trial projects.
- **Published,** rewritten so they reveal nothing private:
  - a short **trial summary** in `docs/` (what was learned, what changed in LAE, what remains);
  - the regression tests and fixes, with fixtures scrubbed (`engineering.md`);
  - any specification changes.
- **For the owner of each trial project:**
  - the trial branch with LAE's records and any useful change;
  - a plain list of what LAE learned about their project.

They decide what to keep.
