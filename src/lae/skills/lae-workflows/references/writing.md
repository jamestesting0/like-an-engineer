# Writing a workflow

## Start
`lae workflows new "<the job, as the owner says it>" --when "<when it applies, in the owner's words>" [--skill <name>] [--on-request] [--from <LOG-IDs and job-keys>]` creates `.lae/workflows/<id>/workflow.md` and `SKILL.md`. Write both; LAE checks they agree. To start from a documented procedure, add `--from-flow <flow-id>`: its steps become the first draft, and the procedure stays as it is.

## The steps (`workflow.md`), for the owner
```markdown
---
title: Put a new version live
when: You ask to release, publish or put the latest version live
learned_from: You asked for this 4 times between 3 Nov and 2 Dec; the upload failed twice until the cache was cleared first
evidence: [LOG-261103-4KQA, LOG-261118-7PDE]
---
## Steps
1. [You] Say which version to put live, or "the latest".
2. [Your agent] Runs all the tests, and stops if any fail.
3. [Your agent] Clears the build cache, then builds the site.
   - if the build fails → [Your agent] Stops and tells you what failed.
4. [You] Check the preview looks right.
   - if it looks wrong → back to 3
5. [Your agent] Uploads the build and records the release.
   - does: publishes the site to the hosting service
   - stop: you said yes in step 4
## Checks
- The live address shows the new version number.
## Watch out for
- Uploading without clearing the cache publishes the old pages.
```
- Tag every step with who does it: **You**, **Your agent**, a tool ("CI", "the hosting dashboard") or a person by their role. Plain words; no commands.
- A step that needs the owner's judgment is a **[You]** step. A step that publishes, deploys, sends, deletes, spends money or contacts people carries `- does:` (what leaves the project, and where to) and `- stop:` (what must be true first). The owner sees these lines on their own, so write them for the owner.
- A branch can go back: `- if it looks wrong → back to 3`.
- Name what varies; don't hard-code it from one run.
- `learned_from`: one plain sentence, no quotes, no names. `evidence`: the log entries of the runs that worked.

## The agent's instructions (`SKILL.md`)
```markdown
---
name: release-the-site
description: Put a new version of the site live, the way this project does it. Use when the owner asks to release, publish, deploy or put the latest version live. Don't use for a preview build only.
metadata:
  lae-id: release-the-site
---
# Put a new version live

## When this applies
## Inputs that vary
## Steps
1. …  (exact commands from the runs that worked; "Stop and ask the owner: …" where the steps say so)
## Check
## Watch out for
## When not to use this
```
- **Name:** lowercase words joined by hyphens, not starting with `lae-` and without `claude` or `anthropic` (Claude Code reserves them).
- **Description:** what it does, then *Use when* in the owner's words, then *Don't use for*. No file paths, no angle brackets, no examples, no summary of the steps: agents that read a summary in the description skip the body. Aim for under 600 characters.
- **Steps** follow `workflow.md` one to one, in the same order, with the same stop-and-ask points (write them as "Stop and ask the owner …", and only there), plus the exact commands that worked. A branch that goes back says so in the same step ("…; if it looks wrong, go back to step 3"). Every command that publishes, deploys, sends or deletes sits under the step marked `does:`, after its stop point, even when you mention it in a sentence rather than as code. A warning about one goes under *Watch out for*, or anywhere else in a sentence that starts with "Never", "Don't", "Do not", "Avoid", "Careful:" or "Warning:" ("Never git push --force to main"). Anything else names a command to run, negative words or not ("If no test fails, git push"). Give one default, not a menu.
- A command from a past run is what worked then: check it still exists and still does that before writing it in. Run the tests exactly the way the cited runs did (their receipts: `uv run pytest`, not `python3 -m pytest`); `lae workflows check` warns when they differ and names the command that worked.
- **Only these fields:** `name`, `description`, `metadata` (with `lae-id: <id>`). For an on-request workflow, `lae workflows new --on-request` puts `disable-model-invocation: true` in for you; keep it. No `!` with backticks or ```` ```! ```` blocks: they run commands before any agent reads the skill.
- **Short:** what an agent needs and nothing it already knows; under 500 lines. No README, changelog or dates.
- Every command and path you name must exist now.

## Check it against the real runs
Walk through the last runs of the job (up to three, from `evidence`): would this workflow have produced the same steps and the same check? Fix it until it would, then write one line under `## Notes` in `workflow.md`: "Checked against the last 3 times: same steps." If the host can run headless and the owner agrees to the cost, also try three requests that should use it and three near misses.

## Propose
`lae workflows propose <id>` runs `lae workflows check` (name, description, fields, sections, size, privacy, commands and paths, steps agree) and puts it in front of the owner. Then tell them in one line: "I wrote down how we put a new version live, so any agent does it this way. It's on the Workflows page for your yes." On a yes in chat: `lae workflows approve <id> --by owner --via chat --session <host:id> --quote "<their words>"`.
