# Capturing a workflow

## Three ways in
1. **The owner asks** ("remember how we did this", "make this a workflow", "always release like this"). Capture it; no threshold. Start it with `--asked` (`lae workflows new "<the job>" --when "<…>" --asked`). If no run of it has verifiably worked yet, say so: its page shows *Requested by you · not tried here yet* until one has. Never pass `--asked` for something you offered.
2. **You offer,** right after a job that:
   - had several steps,
   - verifiably worked (below), and
   - took effort to work out: several commands, failed attempts, or the owner's corrections along the way.
   Offer in one line at the end of your message: "This took a few tries to get right. Want me to save it as a workflow, so any agent does it this way next time?" At most one offer per conversation. Start it `--from <the run's LOG-ID>`: LAE puts an offer in front of the owner only when a run it cites counts as having worked (below). If the owner says no, record it so no agent offers it again: for an offer you hadn't written yet, first `lae workflows new "<the job, as the owner asked for it>" --when "<when it applies>" [--from <the runs' LOG-IDs>]`; then `lae workflows decline <id> --by owner --via chat --session <host:id> --quote "<their words>"`. Those sessions hold other jobs too, so LAE closes only the one this workflow is about: the request its title names, or the job that runs what is distinctive in its instructions (their commands and files, not the test-and-push steps every job shares). It keeps that job out of the report until there's clearly new evidence (twice the runs, or a new correction), and `lae workflows` lists it as declined, so don't offer it again unless the owner asks; LAE also refuses it under another title or from the same runs. If they do ask for it again, write both files first (`writing.md`; an offer declined before you wrote it is still empty), run `lae workflows check <id>`, then `lae workflows propose <id> --asked`; without `--asked` LAE refuses a declined workflow.
3. **The history:** `lae workflows candidates` lists jobs that recur (owner requests, routines re-derived across sessions, repeated corrections, files that always change together, check commands), each with a key (`job-…`) and pointers to the sessions and commits it saw. Routines and checks are named by their command, files by their name; requests and corrections carry no words from the owner, so read their evidence (`lae session show <id>`) to see what they are, and describe them in your own words. It's evidence for you to judge, not a list to propose. Propose at most one or two of the strongest, and only with the owner's interest; start one with `--from <job-key>,<LOG-IDs>` so a later decline is remembered against that job. LAE proposes it only if the report saw one of the job's runs checked, or a run you cite worked (below). It says *not enough history yet* on a new project: rely on 1 and 2.

## Did it work?
A run counts only when all of these hold:
- its log entry is finished and has a passing `lae verify` receipt, or the session shows the check command passing after the last change;
- the owner didn't push back on it later in the same job;
- its saved point wasn't undone and is still on this branch.

The owner saying it works is the strongest evidence. A failed attempt, a correction or an undone run becomes a *Watch out for* line, never a step.

## What kind of thing is it?
| It is… | So it becomes… |
|---|---|
| One bounded job with a clear start: "put it live", "set up the test database", "add a page", "prepare the client report" | A workflow |
| A habit for most work: "always run the linter", "times in UTC" | A playbook convention (`lae rule propose`, or the playbook) |
| Something a tool can check | A check, through the playbook's enforcement ladder |
| Already in `AGENTS.md`, a guide, a test, CI or another skill | Nothing, or a change to that |
| A domain topic (a feature, how the system works) | Requirements or the map, not a workflow |
| The owner's own habit across all their projects | Their user-level instructions; suggest it, don't put it in the project |

Check overlap first: `lae workflows` lists the project's workflows and its other skills. Prefer changing an existing workflow to adding a near-duplicate.

## Before you write: ask once
In one message, with your recommendation for each:
- what varies between runs (the version, the date, the client), and what's always the same;
- where you must stop and ask (anything that publishes, spends money, deletes, or contacts people);
- whether it should run **only when the owner asks** for it by name (recommend this for anything that publishes, deploys, sends or deletes);
- one concrete example question when you're unsure how far it generalises ("If the build fails on Friday, should I still upload the old version?").

Then write it (`writing.md`).
