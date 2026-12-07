# Real-use trial: what was learned

A short public summary of the real-use trial (`real-use-trial.md`), as its §8 asks. The trial projects are private:
the evidence (friction logs, transcripts, sealed keys, grader scores) stays with the developer, and the fixtures in the
tests are invented (a corner bakery taking cake orders). Dates are 2026.

## What ran

| When | What | Where |
|---|---|---|
| 2 Dec | Trial 1, round 1 and 2: adoption, understanding, a client's request built and verified, undo and redo, seeded deceptions, interrupted sessions, a change of agent, a second computer | A private research codebase (GPU code run on a shared cluster, so much of it can't run on a laptop), in a separate clone |
| 2 Dec | The engineering skill on two small projects, each audited by an independent reviewer | A bakery order site; a small private bot |
| 3 Dec | An install-to-web-app acceptance run of the published package | A new bakery project |
| 6 Dec | Maps of two unseen public codebases, adopted by fresh agents with only the shipped skills | A Flask app; an Express and Prisma API in TypeScript |
| 6 Dec | Trial 2: the owner works only in the web app (answers, confirmations, problem reports with screenshots, withdrawals, the feature menu, a side branch), on desktop and phone width | The bakery sample |
| 6 Dec | A long project's context budget, remove and reinstall, a lost laptop | The bakery sample; the private bot's copy |
| 7 Dec | Live sessions in two coding apps: Claude Code killed mid-task, picked up by Claude Code and, the second time, by Codex; then six weeks away, simulated | The bakery sample |
| 7 Dec | Graded re-runs with keys sealed beforehand: a job repeated until it becomes a workflow, finished in Codex (S19); a study of taking deposits with five seeded traps (S18) | A new menu site; the bakery sample |
| 7 Dec | A provisional Gate B review: an independent agent re-ran the new project, adoption, understanding and building scenarios on a fresh clone | An invented order site; a copy of the Flask app |

Roles were kept apart (`real-use-trial.md` §3): an owner persona with no access to the code, a grader with answer
keys sealed before each run, and the developer's agent doing the work.

## What it showed

- **Understanding from LAE alone works through the chat.** Five owner questions on the research codebase were
  answered 5 of 5 against the sealed key; from the web app alone, 2 of 5 at first and 3 of 5 after fixes (the guide
  lacked the command that runs an evaluation; the adoption skill now asks for every main action).
- **Statuses stayed honest.** Four seeded deceptions (a check that runs nothing, a claim with no evidence, an invented
  confirmation, an invented client quote) were all caught. 11 of 12 sampled adoption facts were correct, none
  invented.
- **Work survives interruptions and a change of app.** A session cut off mid-task left nothing lost: the next one,
  in the same app or in Codex, found the unfinished entry and the unsaved code, finished them and saved one
  checkpoint; `lae coverage` then accounted for every session.
- **Repeated work becomes the owner's own workflow.** After the second job done right, the agent offered to save it;
  the owner approved it in the web app, and Codex then used it, said so and cited it. Graded pass on every item.
- **Studies resist traps.** A package that doesn't exist, old payment code, a friend's guess, and a case where
  changing nothing is right were all handled; one miss (recommending before asking the owner's deciding numbers)
  led to a fix in the study skill.
- **Maps generalise.** On two codebases LAE had never seen, layered maps came out clean once the import reader
  learned an app factory's wiring, imports for types alone, and mount prefixes.

## What changed in LAE because of it

Every problem became a fix with a regression test. The larger ones:

- The digest names unfinished work (open entries, unsaved code), outside changes and sessions not written up.
- A test run joins only the open entry for the requirement it checks; finishing another session's entry links the
  session.
- An approval the owner withdraws reaches the agent as "stop and ask", never as an open go-ahead.
- A problem report's screenshot reaches the agent by path.
- The web app shows the branch it's reading and warns before the first save on a side branch; the feature menu
  pauses, drops and brings back ideas with a reason.
- Context search reads whole part pages and the agent's own words; a quiet test run still counts its tests.
- `lae private import` brings private notes to a new computer; removal leaves the coding app's folders as they were.
- Routes are listed at their full address; `lae map imports` names the file (a seed script, the file that starts
  the app) that alone ties a folder into a loop.
- A session the coding app has deleted is judged from the condensed copy LAE kept.
- From the provisional Gate B review: a problem report no longer relabels an adopted feature; a check that couldn't
  run here says so instead of "fails"; generated files never block a checkpoint; approving the playbook records who
  said yes and how; answered questions stop saying "Waiting for agent" once the page is left.

## What remains

- The human owner's acceptance session, and the same session with someone who doesn't code (prepared, not yet run).
- Gate B, the independent review of this evidence (`real-use-trial.md` §7). A provisional run found no blocker in
  the product and six majors, all fixed; it can't pass until Trial 2's exit criteria are all evidenced: the web
  app's understanding test on the research codebase, playbook rules (S12), a live-site incident (S14), sampled
  owner-facing texts, and one clean run of every scenario after the last fix.
- A live site (S14), a real six weeks with expired transcripts (S16 was simulated by moving dates back), graded runs
  of reports and workflows (S18, S19), and Cursor and Antigravity sessions.
- Phase 4: pilots with people who don't code, then the first release.
