# Plans

When the owner asks for an LAE plan, use this format. A project may also set a planning threshold in `workflow.plan_for`; `off` means LAE does not require one.

## 1. Where it lives
- **Feature plan:** one per change, `lae new plan --feature XX --summary "<what the change does>"`, titled by the change. The feature's earlier plan, once approved, stays in its versions; the new one takes its place. A feature plan has no goals (those are a system plan's).
- **System plan** (something users wouldn't notice: backups, upgrades, cleanup): `lae new plan "<title>" --key YY --scope part|project`. Its goals are blocks `YY-G<n>` (from `lae next YY --goal`) under `## Goals`, each with check steps.
- If the project keeps plans elsewhere (`canonical:` in `lae.yaml`), ask once where this one should live.

## 2. Read first
`lae context XX`, the agreed requirements, related decisions, preferences and house rules, and the code.

## 3. Write the whole plan before asking anything
- **In short:** two or three plain sentences.
- **What will change for users.**
- **Cost:** money, time, anything hard to undo. "None" is a valid answer; say it.
- **Approach:** the technical outline (this part may be technical).
- **Steps:** blocks with IDs from `lae next XX --step`:

```markdown
### XX-S2 · Cancel link in the confirmation email
- covers: XX-3, XX-4
- size: small
```

- **Risks**, plainly.

## 4. Decide the technical questions yourself
- Record each important choice: `lae new decision "<the choice>" --by agent --why "<the reason>" --feature XX --summary "<plain>"`, then fill in **Options we considered** and `for_you:` (what it means for the owner: cost, limits, lock-in).
- Anything that costs money, collects personal data or is hard to undo becomes a question for the owner, with your recommendation.
- A new outside service gets a line in **Accounts and costs** in `project.md`.

## 5. Ask for the go-ahead
One message: summary, cost, steps, decisions, questions, then "Shall I go ahead?"
- On a yes in chat: `lae freeze XX plan --by owner --via chat --session <host:id> --quote "<their words>"`.
- An approval made in the web app arrives through the digest or the inbox; it's already recorded.
- Approval records the go-ahead. It doesn't change your permissions.

## 6. Changing an approved plan
Small adjustments: a change-log line. Changes to scope, cost or approach: a new approval and version. When the owner asks for changes in the app, it arrives as an inbox item (`lae inbox list`).
