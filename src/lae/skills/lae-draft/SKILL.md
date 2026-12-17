---
name: lae-draft
description: "Record or revise LAE requirements, approved versions, plans and system flows. Use when the task is to write or review an LAE record, or when project instructions explicitly call for it. Not required for ordinary planning or coding."
---

# LAE drafting

Read `references/shared-rules.md` first. Then pick the mode and read its reference:

| The owner… | Mode | Read |
|---|---|---|
| wants something, shares what a client said, answers questions, saved an idea, agrees a version, changes their mind | requirements | `references/requirements.md` |
| asks for, reviews or approves an LAE plan; or the project's working agreement requires one | plans | `references/plans.md` |
| asks how part of the system should behave, step by step | system flows | `references/flows.md` |

To record a study, see the studies reference in `lae-record`. To document a recurring job that worked in this project, see `lae-workflows`. Neither is needed simply to do the work.

Before anything, run `lae context "<topic>"` to see what the records already say.

**Done when** the owner has one clear message from you (what you understood, what you'll do, the questions if any), the records match it, and `lae check` passes.
