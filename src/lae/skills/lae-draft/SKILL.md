---
name: lae-draft
description: Draft and revise what the project should do and how - turn requests, chat messages and client notes (calls, emails, documents) into features and plain-language requirements with sources and check steps; ask the open what/why questions in one batch with recommendations; record answers; explain technical options visually in studies; write feature and system plans with their cost for the owner's approval; draft workflows (step-by-step flows through the system, or work procedures); freeze agreed and approved versions and handle changes with their impact. Use when the user describes something they want, shares what a client said or sent, answers questions, saved an idea in the LAE web app, asks for or approves a plan, or asks how a process should work.
---

# LAE drafting

Read `references/shared-rules.md` first. Then pick the mode and read its reference:

| The owner… | Mode | Read |
|---|---|---|
| wants something, shares what a client said, answers questions, saved an idea, agrees a version, changes their mind | requirements | `references/requirements.md` |
| asks for a plan, approves one, or the change is bigger than a small fix | plans | `references/plans.md` |
| asks "what are our options for…", "explain how … would work", or you need a choice that's hard to explain in chat | studies | `references/studies.md` |
| asks how a process should work, step by step | workflows | `references/workflows.md` |

Before anything, run `lae context "<topic>"` to see what the records already say.

**Done when** the owner has one clear message from you (what you understood, what you'll do, the questions if any), the records match it, and `lae check` passes.
