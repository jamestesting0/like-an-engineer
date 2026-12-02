---
name: lae-workflows
description: Turn a job this project keeps needing into a workflow - written from the runs that actually worked here, approved by the owner as plain steps, then installed as a skill every coding app uses; keep workflows true as the project changes. Use when the owner says remember how we did this, make this a workflow, always do it like this, or keeps asking for or correcting the same job; right after a multi-step job that verifiably worked and took effort to work out; and when a check-up asks which workflows are stale or unused.
---

# LAE workflows

Read `references/shared-rules.md` first. A workflow is a recurring job written down the way it worked on this project, so every agent in every coding app does it that way without being told again. You find it, write it and keep it true; LAE checks and installs it; the owner decides.

| You're about to… | Read |
|---|---|
| Decide whether something should become a workflow, offer one, or review `lae workflows candidates` | `references/capture.md` |
| Write or change the steps and the agent's instructions | `references/writing.md` |
| Use a workflow, notice it's wrong or stale, take in a hand edit, or retire one | `references/upkeep.md` |

**Before starting any recurring job**, run `lae workflows` and use a workflow that fits: say which one (and its version) in your first uses, and cite it in the log entry (`workflow: <id>@v<n>`).

**Done when** the owner has approved the workflow in one plain message or on its page, `lae workflows status` shows it installed with nothing to fix, and `lae check` passes.

## Rules that never bend
- **Only from runs that worked here.** Never write a workflow from general knowledge, and never from a run that failed, was pushed back on or was undone; failures become *Watch out for* lines.
- **Nothing installs without the owner's yes.** Don't edit installed copies in `.agents/skills` or `.claude/skills` yourself: change the draft and propose it.
- **Instructions only:** no scripts, tool grants, hooks or shell-command injection in a workflow.
- **Nothing private or copied:** no names, emails, client details, home-folder paths, secrets, or text from transcripts, client notes or web pages. Write every line in your own words.
- **One job per workflow.** A habit for all work is a playbook convention; a rule a tool can check is a check.
- **Never touch skills LAE doesn't own.** Other skills in the project are the owner's or another tool's.
