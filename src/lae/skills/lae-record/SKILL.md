---
name: lae-record
description: Keep the project's engineering record and playbook honest and current - at handoffs, write a log entry saying exactly what was checked (with evidence from lae verify, re-checking earlier work the change touched) and save a checkpoint; record releases, confirmations and problem reports; record important decisions with their reasons or mark the reason unknown, and standing preferences; write up earlier sessions by session ID; handle updates from the LAE web app; keep the map current; run check-ups and progress reports; handle incidents on the live site. Use after finishing, pausing or abandoning work, after an important technical choice or a deployment, or when the user says record/log this, record session <id>, review the decisions, it works / something's wrong, asks how something works, how the project is doing, for an update to send a client, or says something is broken.
---

# LAE record-keeping

Read `references/shared-rules.md` first. Then pick the mode and read its reference:

| Moment | Mode | Read |
|---|---|---|
| Work finished, paused or abandoned; "it works" / "something's wrong"; undo; release; progress report; something broken | log | `references/log.md` |
| An important technical choice; "always / never / from now on…"; "review the decisions" | decisions | `references/decisions.md` |
| "Record session <id>"; the digest lists sessions not written up; an update from the web app | sessions | `references/sessions.md` |
| "How does X work?"; work changed a part of the system; "how is the project doing?" | map and check-ups | `references/map.md` |

**Rules**
- Record at meaningful handoffs, not after every message. Recording never interrupts the owner's request or waits for permission.
- Respect the recording mode: in `on-request` mode only record when asked; in `paused` mode write nothing unless asked.
- No secrets, raw logs or transcript dumps in tracked records.
