---
name: lae-draft
description: Draft and revise what the project should do and how it will be built - turn requests, chat messages and client notes (calls, emails, documents) into features and plain-language requirements with sources and check steps; ask the open what/why questions in one batch with recommendations; record answers; write feature and system plans with their cost for the owner's approval; draft system flows (how an action moves through the system); freeze agreed and approved versions and handle changes with their impact. Use when the user describes something they want, shares what a client said or sent, answers questions, saved an idea in the LAE web app, asks for or approves a plan, or asks how part of the system should behave step by step. For options and research use lae-study; for recurring jobs use lae-workflows.
---

# LAE drafting

Read `references/shared-rules.md` first. Then pick the mode and read its reference:

| The owner… | Mode | Read |
|---|---|---|
| wants something, shares what a client said, answers questions, saved an idea, agrees a version, changes their mind | requirements | `references/requirements.md` |
| asks for a plan, approves one, or the change is bigger than a small fix | plans | `references/plans.md` |
| asks how part of the system should behave, step by step | system flows | `references/flows.md` |

Options, research and "explain how … would work" belong to `lae-study`. A recurring job done the project's way ("remember how we did this") belongs to `lae-workflows`.

Before anything, run `lae context "<topic>"` to see what the records already say.

**Done when** the owner has one clear message from you (what you understood, what you'll do, the questions if any), the records match it, and `lae check` passes.
