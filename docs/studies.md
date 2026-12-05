# Studies: the agent researches a question and shows its answer

When a project needs a solution (which payment provider, how to keep the data, whether to rewrite something, which model to train), the agent researches it the way a careful engineer would and lays the answer out so a person who doesn't code can follow it, question it and decide. That is a **study**. The `lae-study` skill holds the method; this page holds the record, the page and the rules LAE checks.

After reading a study, the owner should be able to:
1. say the recommendation and one thing it gives up, in their own words;
2. see that it fits their goals and limits (budget, deadline, hosting, house rules, requirements, earlier decisions);
3. know how sure the agent is, what it couldn't check, and what would change the answer;
4. decide, and later find out why ("why is it like this?" opens the study).

The page borrows from patient decision aids, which reliably improve people's understanding and help them choose in line with what they value (Cochrane review, 2024: 209 trials). It departs from them on purpose in one way: a study always recommends. Most people want the options shown and the expert's view given (Levinson et al., 2005).

## 1. When the agent writes one, and when it doesn't

Three questions are kept apart:
- **Who decides:** what and why belong to the owner or client; how belongs to the agent. Anything that costs money, collects personal data or is hard to undo is the owner's call, with the agent's recommendation (shared rules). Adopting a study, and setting one aside in someone's name, is the owner's, or someone `project.md` lists with `approves: [decisions]`; anyone else's word is refused, with nothing changed, for the agent to pass on to the owner.
- **How much research:** by the cost of being wrong, how hard it is to undo, and how uncertain the answer is (§3).
- **How it's shown:** a chat answer; a decision with *Options we considered*; a decision marked *proposed* for the owner to accept; or a study page, when the owner or a client must weigh real trade-offs or wants to understand how something works.

No study when:
- **it's really a what/why question:** it's asked as a question; a study that needs the answer waits on it (`depends_on`);
- **the records already answer it:** a house rule, an accepted decision, or an agreed requirement;
- **there's an established, boring answer that's cheap to undo:** the agent decides and records it if it lasts;
- **it's a diagnosis** ("why is it slow?"): `lae-engineer` measures first; it becomes a study only when the fix is a real choice;
- **it's a rewrite question:** the default is change in small steps; a study only when the owner wants the case made.

A study is warranted for a recurring fee or contract, personal data or money leaving the project, a change to how data is stored or lock-in, trade-offs the owner must weigh against their own priorities, or when the owner or client asked to understand.

## 2. The question shapes

| Shape | Example | What the study is |
|---|---|---|
| **Choice** | Which payment provider | Options compared against criteria from the project, with a recommendation |
| **Explain** | How do payments work here | The current design walked through, with no options |
| **Model or method** | Which model to train | A simple baseline first, evaluation on held-out data, a leakage check |
| **Rewrite** | Should we rewrite the booking code | "Keep it and change it in steps" is the baseline option to beat |

## 3. Research size

| Size | When | Research | Usual form |
|---|---|---|---|
| **Light** | Reversible, conventional, inside the existing stack | The records plus up to 3 primary sources | The agent decides; a decision with *Options we considered* |
| **Standard** | Money, a new dependency or service, or the owner asked | About 10 sources, a search for evidence against the favourite, a health check of any new dependency, at most one small try-out | A study, adopted by the owner |
| **Deep** | Hard to undo: how data is stored, personal data or money leaving, a contract, lock-in, a rewrite; or very uncertain | All of the method, a measurement of the deciding unknown, a fresh reviewer, volatile facts re-checked at adoption | A study, adopted by the owner |

The agent tells the owner in one line what it's researching and roughly when the answer comes. The method itself is in the `lae-study` skill.

## 4. What a study contains

The record keeps six things, and the page shows them in this order: the recommendation, the options, what matters here (the criteria), the walkthrough, then the evidence with what wasn't researched.

| Part | On the page | Rules LAE checks (`lae study ready`) |
|---|---|---|
| **The recommendation** | Always visible at the top: the question, the recommendation as one sentence naming the option, *Depends on what matters more to you* when it does, how sure the agent is and why, what you give up, how easy it is to undo (*Easy to change later*, *Takes work*, *Hard to undo*) and what undoing takes, *Would change if…*, and beside it the criterion that decided it and the strongest evidence against it | One sentence that doesn't open with "it depends"; confidence with a reason; what you give up; undo; at least one *Would change if*; the deciding criterion; the strongest point against |
| **Options** | Each named in a few words (the name labels the table and the Adopt button). Compared side by side on the first view (on a phone, each row lists every option), in fixed rows: what you get, money, time until it works, your effort, what could go wrong, changing your mind later. Options ruled out early get one line each. When the answer depends on the owner's priority, a first row, **Choose this if**, says which answer points to each option. | At least two options (or a reason there's only one); one is keeping things as they are (or "the simplest thing that works" for a new project); exactly one recommended; every row filled; money with its period and volume; with `strength: depends`, each option's `choose_if:` |
| **Goal and criteria** | "What matters here": 3–5 criteria, each from a requirement, the brief, a house rule or a decision, or marked as the agent's assumption; musts marked | At least one requirement or brief goal, and every reference resolves; 3–5 criteria, each with a source |
| **Walkthrough** | Every step title listed, each with a picture and one to three plain sentences; technical detail behind one disclosure | 3–7 steps, each with its sentences; each picture one LAE can show (a picture file must be a PNG, JPEG, GIF or WebP in the study's `figures/` folder) |
| **Evidence** | Beside each claim, and in full below: what kind it is, where from, when | At least one item; every item has a kind; docs have a deep link (or a file in the project) and the date opened; a measurement names its log entry (or its test receipt) |
| **What wasn't researched** | Plainly, next to the evidence, with how the agent researched: *live web*, *search index only*, or *no web* | Present |

**What each shape needs.** A **choice** needs all of the above. An **explain** study has a goal, a walkthrough and evidence, and no options or recommendation; the owner marks it as read. A choice can also be ready while it **waits**: on the owner's priority (`strength: depends`, with the one priority named), or on evidence the agent couldn't get (with what's missing), or because every option fails a must (then it says so and recommends changing the must or waiting). A **method** or **rewrite** study is a choice whose baseline is the simple model or the current code.

Optional: **Try it**, a small demonstration, only when changing an assumption changes which option wins; **What changes**, the parts of the system that would change, linked to the map; **Questions** on any step, answered in place.

An explain study can set `practice: true` for a source-backed exercise. Its sandboxed demonstration appears before the walkthrough and evidence so the reader can try the exercise first. Label the scenario as practice and describe what the source checks separately from any observed result.

**Evidence kinds:**
- **From the docs · opened <date>**: a page the agent opened in full in this research. A search snippet, a summary by a fetch tool, or memory is not this.
- **Measured · reported**: the agent ran something and recorded it as an *experiment* log entry. It reads **Measured** only when a recognised test runner's receipt backs it (D28), and only for the claim that test actually tests.
- **Agent's reasoning**: an assumption, open to correction.
- **Not known yet**: with how it could be found out and what's safe meanwhile.

Nothing is presented as more certain than its weakest load-bearing claim (`UI-CLARITY-REQUIREMENTS.md` §2.6). Prices, free tiers, limits and versions carry the date they were checked; at adoption the page says "Researched on <date>; prices and versions may have changed".

**Balance:** every option gets the same rows, detail and order; colour and order never carry the recommendation, which is stated once, at the top. When the recommendation depends on the owner's priorities, the study names the one priority it turns on and asks, and each option says which answer points to it; the owner may rank priorities, the agent never weights them.

## 5. Lifecycle

1. **Draft:** `lae new study "<question>" --size light|standard|deep [--shape choice|explain|method|rewrite] [--feature <slug>]`. The agent researches and writes it.
2. **Ready:** `lae study ready <id>` checks §4 and puts it in front of the owner: "Review: Which payment provider should the shop use?"
3. **The owner reads, tries and asks.** Answers are added in place; the agent revises the study when an answer changes it.
4. **Adopt, or set aside.**
   - A study decides *how*. When it depends on a what/why question someone else must answer, **Adopt** waits until it's answered, and the agent re-checks the recommendation against the answer first. A mistyped question reference is an error, never skipped.
   - **Adopt** names the trade-off ("Adopt Stripe; you accept a 1.5 % fee per order"). The owner may adopt any option that passes the musts, not only the recommended one; the page shows what they give up with their choice, from that option's own rows, never the recommendation's. Adoption is bound to the option chosen, the study as the owner saw it (its fingerprint) and the current answers to the questions it waited on; if any changed, the page refreshes first. It is possible once, and only for a ready study; repeating it after an interruption finishes the same decision instead of writing a second. It writes a decision titled as the choice, carrying the study's substance: the options considered, what it means for you, what undoing takes, *Revisit if*, the requirements and the confidence. Its reason reads *From the study, adopted by you*. The study and the decision link to each other, and the plan or requirements that follow link back.
   - **Set aside** asks for the reason. Setting aside an adopted study asks whether its decision stays or is withdrawn; either way the study keeps its link to the decision.
   - **If the owner says they didn't adopt it** (*I didn't say that* on the recorded adoption), the decision is withdrawn and anything planned from it is flagged for the owner, never silently undone. If someone said to keep the decision after that adoption, it stays, and the owner is asked which stands.
5. **Later:** the check-up lists decisions whose *Revisit if* may have come true. When a later decision replaces the one adopted, the study's page says so at the top and links to it. When the parts a study describes change, it shows **Describes an earlier design**.

## 6. Studies written before this format

Older studies keep working: their pages render, their decisions and links stay, and their evidence keeps its label, with *From the docs · date not recorded* where an older "Checked" source has no date. An older study that was never adopted must pass `lae study ready` in the new format before it can be adopted, so the agent refreshes its evidence first.

## 7. Files and safety

```text
.lae/studies/payment-provider/
  study.md        # frontmatter and the sections above
  demo.html       # optional, self-contained
  figures/        # optional pictures for walkthrough steps: PNG, JPEG, GIF or WebP
```

- **The demonstration is untrusted content.** The app runs it in a sandboxed frame (`sandbox="allow-scripts"`) with the content security policy `default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:`. It must be under 1 MB and load nothing from outside its own file. It opens at the agent's labelled assumptions, works by keyboard, and has a text summary and a caveat ("A simplified model; not a prediction").
- **Try-outs stay outside the product:** throwaway code in a scratch folder or a separate worktree; only the result is recorded.
- **Studies are published with the project.** No secrets, private client material, or long quotes; search queries never contain client, project or people's names.

## 8. Commands

| Command | Purpose |
|---|---|
| `lae new study "<question>" --size light\|standard\|deep [--shape choice\|explain\|method\|rewrite] [--feature <slug>]` | Start a study |
| `lae study ready <id>` | Check it (§4) and put it in front of the owner |
| `lae study adopt <id> [--option <O-id>] --by <person> --via <channel>` · `set-aside <id> --why "<…>" [--decision keep\|withdraw] [--by <person> --via <channel>]` · `read <id> --by <person> --via <channel>` | Adopt an option (the recommended one by default; writes the decision) · set aside (an adopted study needs `--decision` and who said so) · mark an explain study as read |
| `lae study ask <id> "<question>" --step <n> --by <person>` · `answer <id> <n> "<answer>"` | A question on a step, and the agent's answer |

## 9. How it's measured

- **Understanding:** in pilots, owners read a study for five minutes, then say the recommendation, one thing it gives up, and whether it's easy to undo. Target: 4 of 5.
- **Honesty:** a grader samples claims against their cited sources. Target: every claim labelled with its real kind; no "From the docs" claim whose page doesn't support it.
- **Use:** scenario S18 in the real-use trial, graded on decision quality (frame, alternatives, information, values, reasoning), with traps: an outdated API in the code, an owner guess the evidence contradicts, a case where keeping things as they are is right, a package name that doesn't exist.
