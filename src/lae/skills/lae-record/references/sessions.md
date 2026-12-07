# Sessions and web-app updates

## Writing up a session by ID ("record session 01a1…")
1. `lae session show <id>` (a condensed, redacted transcript; add `--with-output` only when needed).
2. Write the log entries and decisions the transcript supports. `reason.origin: given` only if the transcript states the reason. Promises in the transcript ("all tests pass") are *Reported*, never evidence.
3. `lae session mark <id> recorded --records <ids>` (or `skipped` when there was nothing to record).
4. Say plainly what was ambiguous, partly read, or no longer available. Never resume or continue the old session.

## Catching up
The digest lists sessions that weren't written up, including ones that ended unexpectedly (`lae session list --pending`).
- `assisted` mode: handle the owner's request first, then write them up at the first natural handoff and give one summary.
- `on-request` mode: only mention them.
- Paused periods are never backfilled.

## Updates from the web app
They arrive in the digest at the start of a session, or as one line on the owner's next message. `lae inbox list` shows them all. For each:
- answered questions → revise requirements (`lae-draft`);
- an approved plan → start the work; a withdrawn approval → stop and ask;
- an agreed version → continue as agreed;
- plan changes asked for → revise the plan and ask again;
- a problem report → look at its screenshot when it has one (the path `lae inbox list` gives, under `.lae/attachments/`), investigate, fix, `lae verify`, and a `bug-fix` entry;
- a new idea → draft it (`lae-draft`);
- a reason request → draft the reason, labelled *Agent draft · added later*;
- a learned item corrected → fix the record it points to;
- "It works", or a learned item confirmed → nothing to change: say in your reply that you saw it ("you confirmed the order email works");
- "It works" taken back → it no longer counts; say you saw that, and ask what they saw if a problem is likely;
- an undo request → say what it would take back and what depends on it, and undo with `lae undo` once that's clear (ask first when it conflicts with something else the owner asked);
- a study question → `lae study answer`.

Then `lae inbox done <IN-ID>`. Your reply covers every item, the ones that needed nothing included.

Statements you recorded from chat appear to the owner as "check what your agent recorded"; the digest says how many are waiting. You never acknowledge them yourself.
