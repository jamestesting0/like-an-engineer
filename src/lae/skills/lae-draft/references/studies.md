# Studies

A study explains one technical question so the owner can understand it, not just trust it: a short answer, a walkthrough with pictures, real options, and something to try when that teaches more than reading. A small question gets a chat answer instead.

## Write it
1. `lae new study "<the question>" [--feature XX]` creates `.lae/studies/<slug>/study.md`.
2. **Research first.** Then write `short:` in the frontmatter: one sentence, the recommendation. "It depends" isn't an answer.
3. **Walkthrough:** 3–7 steps under `## Walkthrough`:

```markdown
### Step 1 · Someone cancels, and a spot opens
- picture: flow book-a-class step 3
One to three plain sentences.

Technical detail, if any, after a blank line.
```

   `picture:` names what LAE draws: `flow <id> step <n>`, `parts <scope> highlight <part>`, `changes`, or `image figures/<file>`.
4. **Options** (at least two real ones, or a sentence saying why there is only one): what each means for the owner, cost, effort, risk; mark the recommendation.
5. **Try it** (optional): a self-contained `demo.html` next to `study.md`. No network, no external files, under 1 MB. Label every number it shows as *Agent's reasoning* or *Measured*, and say what it simplifies.
6. **What changes:** the parts that would be added or changed, one line each.
7. **Evidence:** a block per claim with `kind: checked` (with `source:` link), `measured` (with an EV receipt), `reasoning`, or `unknown`.
8. If the study depends on a what/why question someone else must answer, list it in `depends_on:`.
9. `lae study ready <id>`, then tell the owner in one line that it's ready to read.

## Questions and adoption
- A question about a step arrives in the inbox. Answer it with `lae study answer <id> <n> "<answer>"`, and revise the walkthrough if the answer changes it.
- On the owner's yes in chat: `lae study adopt <id> --by owner --via chat --session <host:id> --quote "<their words>"`. This writes a decision linked to the study. Then plan or revise requirements as usual. Adoption waits while a `depends_on` question is open.
- Set aside: `lae study set-aside <id> "<why>"`.
