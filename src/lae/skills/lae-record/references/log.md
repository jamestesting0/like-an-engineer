# Log entries, checkpoints, releases and reports

## After a piece of work
1. **Check the work** against each delivered requirement's check steps.
   - Automated checks run through LAE so they become evidence: `lae verify --covers XX-3 [--steps 1,2] -- <test command>` (for example `-- uv run pytest tests/test_cancel.py`). It keeps a receipt with the result and the content of the tested files; only recognised test runners that ran at least one test count as evidence.
   - If the work touched files behind earlier requirements: `lae verify --recheck --affected`, so their proof stays current.
   - Checks you can't capture (trying it by hand) are written down and show as *Reported*. Say what wasn't checked, and how the owner can check it, in a paragraph starting “Not checked:” under **How it was checked**: its first sentence in words the client would use ("nobody has placed a real order yet"), because client updates carry it.
2. **Write the entry.** Start it when the work starts: `lae new log "<title>" --type <type> --feature XX`, where the type is `feature`, `bug-fix`, `quality-of-life`, `performance`, `refactor`, `migration`, `research`, `experiment`, `incident`, `security`, `operations`, `docs-and-tests`, `data-ml` or `release` (several, comma-separated, are fine). It records the current session when LAE can tell which it is (from its hooks, or the coding app's session file for this project); when it says it couldn't, start the entry with `--session <host:id>`.
   - A passing `lae verify --covers …` adds its receipt and the covered requirements to the open entry for that feature; it says so.
   - Set the rest with a command, not by editing the YAML: `lae log set <LOG-ID> --outcome done|partial|abandoned|inconclusive|no-code-change --delivers XX-1,XX-2 [--checked …] [--steps XX-S1] [--decisions DEC-…] --summary "<one plain sentence>"`. **`delivers` is what makes requirements show as built**; new work without it is refused at the checkpoint. `--checked` is only for what you or the owner checked by hand: a passing test run in `evidence` counts by itself, and `lae verify` never adds to `checked`, so nothing shows as “reported working” that nobody reported. Work that fixes a health finding marks it: `lae health set HEALTH-n fixed --log <LOG-ID>`, saved with the checkpoint.
   - Write the sections in the file: **What changed**, **Try it yourself** (steps the owner can follow in the app or the site, never a command), **How it was checked** (exactly, including what wasn't), **Technical details**, **Problems and follow-ups**. The title, summary, What changed and Try it yourself are for the owner, so they say “you” and “your”, never “the owner” (“Plain words in your records”), call the brief “the project guide” (“The map and the project guide now cover…”), and name no file or library in the title: what is different for people, in a few plain sentences, never function names, file-by-file detail or the LAE commands you ran ("The map now lists every command people can run", not "`lae map entrypoints` finds 315 entry points"). Those go under Technical details. **How it was checked** is shown to the owner too: its `Reported:` and `Not checked:` lines say in plain words what was tried and what wasn't ("Placing an order sends the email; the real mail service wasn't tried"); the commands and test names go under Technical details. Change the title or summary with `lae log set <LOG-ID> --title "…" --summary "…"`.
   Outcome and evidence are separate: a `done` entry can have no evidence, and says so.
3. **Checkpoint.** Stage exactly the files that belong to this work (`git add <files>`), then `lae checkpoint <LOG-ID>` when `workflow.checkpoints` is `auto` (when `ask`, after the owner says yes; when `off`, skip it). It stamps the entry and commits the staged code with every changed record in `.lae/` (records belong together; only code needs staging by hand). If you improve the entry afterwards, `lae checkpoint <LOG-ID>` again saves just the record.
   - A refused file (a secret, a very large file, an ignored file): tell the owner in plain words. Only they can allow it: `lae allow-once <path> --by owner`.
   - A failed commit (a pre-commit check, signing): explain it plainly and fix it as part of the work. Nothing was half-saved.
4. **Tell the owner** in at most five lines: what changed, how to try it, what wasn't checked, what's next.

## "It works" / "Something's wrong"
- `lae confirm XX-3 works|problem "<their note>" --by <slug> --via chat --on live|local|<place> --session <host:id> --quote "<their exact words>"`. Never record a confirmation the person didn't give.
- They say an earlier confirmation was wrong: `lae confirm XX-3 --retract <its time> --why "<their reason>" --by <slug> --via chat --session <host:id> --quote "<their words>"` (`lae show XX-3` lists the confirmations with their times).
- For a problem: investigate, fix, `lae verify`, and write a `bug-fix` entry. When the same kind of problem happens twice, propose a playbook rule (`references/decisions.md`).

## Undo ("undo that", "go back")
Show what `lae undo <LOG-ID> --dry-run` says, including anything git can't undo (data already changed, a live site, emails sent). Run `lae undo <LOG-ID>` after the owner agrees (`--and-later` if later work depends on it). Never use a hard reset. To put undone work back ("put it back", "redo it"), undo the undo: `lae undo <the undo's LOG-ID>` (the entry titled "Undid: …"); never restore files with git by hand.

## Releases
Follow **Going live** in `project.md`, with the owner's yes for this release. Check the live place afterwards (`lae verify --on live --covers … -- <check>`), then `lae release <version> --place live --verified-by <EV-ID> --log <LOG-ID>`. Tell the owner what is now live and what isn't. Push only if the owner turned it on: `lae push`.

## Progress reports ("send Dana an update")
`lae report --for-client --since-last` gives the facts; turn them into a short message the owner can forward. When they say it was sent: `lae report --sent --to dana --via email`.

## Incidents ("the site is down", "a customer got a strange email")
1. `lae incident new "<what happened>" --by <slug> --via chat --on live --session <host:id> --quote "<their words>"`.
2. Tell the owner plainly what you know. Stabilise first; roll back the live site only with their yes.
3. Keep the report in **What happened**. Use **Who was affected and for how long** for known impact and `began` for a known onset. Follow the error to the failed step and last confirmed state. Use **Why it happened** for the diagnosis and **Evidence for the cause** for the shortest useful source or sanitized excerpt. Set `diagnosis: supported` once that evidence supports the cause. Say where each observation or check came from.
4. Record the response and what was checked, including any live check still outstanding. Link related requirements with `affected_requirements` and the flow with `affected_flow`, including its `@vN` if known. Finish with **How we'll stop it happening again**. Link the regression check or propose a playbook rule when it would have prevented the failure.

## Catching up: everything accounted for
When the digest says something isn't written up, `lae coverage` lists each item with the command that closes it: a session that changed files (`lae session show <id> --condensed`, then `lae session mark <id> recorded --records <LOG-ID>`, or a new entry), a change made outside LAE (`lae history outside`, then one batch of entries with `origin: history` naming the commits or range in **Technical details**), unsaved files, files on no part of the map, code work tied to no requirement. Before a hand-over or a release, `lae coverage --strict` should pass.
