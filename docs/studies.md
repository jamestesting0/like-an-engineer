# Studies: the agent shows its technical thinking, visually

Agents are good at researching a technical question and proposing a solution. People who don't code find it hard to see what the agent actually means. A **study** is the agent's answer to one technical question, laid out so a person can follow it, question it, play with it, and decide:
- the question, and the short answer first;
- a step-by-step visual walkthrough of how the proposed solution works;
- the options it considered, compared in plain consequences;
- a small interactive demonstration to try;
- what would change in the system;
- the evidence behind each claim, honestly labelled;
- questions the owner asks on any step, answered in place.

Engineers do this before committing to a solution: they study, explore and explain. A study is that step, done by the agent and made reviewable. When the owner adopts it, it becomes a decision (and usually a plan), so the reasoning is never lost.

## 1. When the agent writes one

- **The owner asks:** "What are our options for…?", "Explain how … would work", "Help me understand …".
- **The agent needs a choice that is hard to explain in a chat message:** a new technology, a paid service, an algorithm, a change to how data is kept, a method in a research project.
- **To explain an existing part in depth:** "Walk me through how payments work" produces a study of the current design, with no options or recommendation.

A small question gets a chat answer, not a study. A study is worth it when a picture, a comparison or something to try will make the difference between "I trust it" and "I understand it".

## 2. What a study contains

| Section | What the owner sees | Rules |
|---|---|---|
| **Question and short answer** | The question as the page title, then one sentence: the recommendation | The answer comes first; "it depends" is not an answer |
| **Walkthrough** | 3–7 steps, one at a time (**Back**, **Next**). Each step has a picture and one to three plain sentences; technical detail sits behind a disclosure. | Pictures use LAE's own renderers (flows, parts of the system, before and after) so every study looks familiar; an image is allowed when nothing else fits. The current step is highlighted in the picture. |
| **Options** | One row per option: what it means for you, cost, effort, risk; the recommendation marked | At least two real options, or a sentence saying why there is only one |
| **Try it** | A small interactive demonstration (sliders, a simulated flow, a toy example), when one helps | It runs isolated (§4) and says what it simplifies ("A simplified model that shows the trade-off; not a prediction") |
| **What changes** | The parts of the system that would be added or changed, one line each, each linked to its place on the map (new parts appear there dashed, as planned) | Drawn from the map, so it matches the plan that follows |
| **Evidence** | Each claim with its kind: **Checked** (documentation, with the link), **Measured** (an evidence receipt), **Agent's reasoning** (an assumption, open to correction) and **Not known yet** | Nothing is presented as more certain than its source (`UI-CLARITY-REQUIREMENTS.md` §2.6) |
| **Questions** | "Ask about this step" under every step; the agent's answer appears in place | A question waits in the inbox like any other request |

## 3. Lifecycle

1. **Draft:** `lae new study "<question>" [--feature <slug>]`. The agent researches, writes the study and any demonstration, then marks it ready.
2. **Ready for you:** a Needs-you card, "Review: How should a freed spot be offered?"
3. **The owner reads, tries and asks.** Questions go to the agent; answers are added to the study, and the walkthrough is revised when an answer changes it.
4. **Adopt, or set aside.** A study decides *how*. When it depends on a *what/why* question someone else must answer (a client's choice), it lists those questions (`depends_on:`) at the top, and **Adopt** waits until they are answered; the recommendation never answers for the client.
   - **Adopt** records a decision with the reason taken from the study (`decided_by` the owner, `learned_from: study`). The feature's requirements or plan are then drafted or revised from it.
   - **Set aside** keeps the study, with the reason, for the next time the question comes up.
5. **Later,** the decision links back to its study, so "why is it like this?" opens the walkthrough, not just a paragraph.

## 4. Files and safety

```text
.lae/studies/waitlist-offers/
  study.md        # frontmatter (id STU-…, question, status, feature, requirements, decision) and the sections above
  demo.html       # optional: a self-contained interactive demonstration
  figures/        # optional images
```

- **Steps** are blocks (`### Step 3 · The offer is held for 2 hours`) with a `- picture:` field naming what to draw (`flow <id> step 3`, `parts <scope> highlight <part>`, `changes`, or an image) and the plain text below.
- **The demonstration is untrusted content.** The app runs it in a sandboxed frame (`sandbox="allow-scripts"`, so no same-origin access, forms or pop-ups) with the content security policy `default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:`, so it can run its own inline code but can't reach the network, the app or its token. Every number a demonstration shows comes from inputs it labels as **Agent's reasoning** or **Measured**.
- **Studies age.** When the parts a study describes change (their fingerprints, `model.md` §11) or its decision is replaced, the study shows **Describes an earlier design** with a link to what changed. Revisions are kept in `revisions/`. `lae check` rejects a demonstration that loads anything from outside its own file or is larger than 1 MB.
- **Studies are published with the project** like every other record. They never contain secrets or private client material.

## 5. Commands

| Command | Purpose |
|---|---|
| `lae new study "<question>" [--feature <slug>]` | Start a study |
| `lae study ready <id>` · `adopt <id> --by <person>` · `set-aside <id> "<why>"` | Mark it ready for review · adopt it (writes the decision) · set it aside |
| `lae study ask <id> "<question>" --step <n> --by <person>` · `answer <id> <n> "<answer>"` | A question on a step, and the agent's answer |

## 6. How it's measured

- **Understanding:** in Phase 0 (`roadmap.md`) and the pilots, owners read a study for five minutes, then explain the recommendation and one trade-off in their own words. Target: 4 of 5 people do.
- **Honesty:** a grader samples study claims. Target: every claim labelled with its real kind; 0 "Checked" claims without a source.
- **Use:** scenario S18 in the real-use trial (`real-use-trial.md`), on both a new and an existing project.
