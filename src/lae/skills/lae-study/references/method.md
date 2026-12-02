# The research method

## Size it first
| Size | When | Budget | Result |
|---|---|---|---|
| **Light** | Reversible, conventional, inside the stack the project already uses | The records plus up to 3 primary sources; no try-out | You decide: `lae new decision … --why …` with *Options we considered*, or a chat answer |
| **Standard** | Money, a new dependency or service, or the owner asked | About 10 sources, a search for evidence against the favourite, a health check of any new dependency, at most one small try-out | A study the owner adopts |
| **Deep** | Hard to undo: how data is stored, personal data or money leaving the project, a contract, lock-in, a rewrite; or very uncertain | Every step below, a measurement of the deciding unknown, a fresh reviewer, volatile facts re-checked at adoption | A study the owner adopts |

Count the budget in sources and runs, not minutes. Research costs the owner's quota: one researcher, no fan-out, unless the owner asks for more.

## The steps (standard and deep; light uses 1–5)
1. **Frame the question from the goal.** Find the goal in the records: the brief's *What success looks like*, the feature's *Why*, a system plan's goal. Phrase the question as the progress the owner wants ("take deposits", not "which payment provider"). If that changes the question, check with the owner before researching. Record the owner's own guess only if they offered one, and treat it as something to test.
2. **Read the project before the web**, and only describe it: the brief's limits (budget, deadline, hosting, region, who looks after it, personal data), the requirements, house rules, decisions (rejected ones too), earlier studies, the map's parts, and the installed versions in the lock files. Never reason about code you haven't opened.
3. **Set 3–5 criteria before looking at options.** Each cites a requirement, a brief section, a house rule or a decision, or is marked as your assumption. Musts (pass or fail: budget, law, hosting, an earlier decision) are separate from wants. Turn a vague quality into one measurable sentence ("the order page loads in under 2.5 s on a phone"). If a must is missing and could change the answer, ask it as one question; don't assume it.
4. **List the options before looking for support for any of them:**
   - keeping things as they are (for a new project: not building it yet, or the simplest thing that works);
   - the smallest change that would do;
   - the strongest real alternatives, at most four options in all.
   Rule out options that fail a must, one line each. Buy what's a utility, build what makes the project different; for a small need, ask whether twenty lines of the project's own code would do.
5. **Gather evidence, cheapest first** (`evidence.md`): primary sources that match the installed version, today's date and the owner's region; read whole pages, not snippets. For a new library or service, check its health: a release in the past year, more than one maintainer, version 1.0 or later, a licence that fits, no serious known vulnerabilities, and that it exists under that exact name on its registry.
6. **Look for evidence against the favourite.** Search for its known problems and limits; write one premortem line: "It's a year later and this failed. Why?"
7. **Try it only when the docs can't answer the deciding question.** Throwaway code in a scratch folder or a separate worktree, never in the product; record the result with `lae new log "<what you tried>" --type experiment`. Measure only when a requirement states a number: the project's own data, several runs, the median, and what limited the result. A vendor's benchmark is never your measurement.
8. **Stop when the answer is stable:** when no remaining unknown would change the recommendation. If the budget runs out first, recommend the most reversible option that passes every must, propose a try-out, or ask the owner whether more research is worth it.
9. **Write it up, answer first** (`presenting.md`, `record.md`). For a deep study, ask a fresh reviewer (a new session or a sub-agent that hasn't seen your reasoning) to check each claim against its source and look for a missed option; record it in a log entry (`lae new log "Fresh review of <the question>" --type research`) and name that entry in the study's `review:`.
10. **Hand off.** After adoption, the plan or the revised requirements follow (`lae-draft`). If a question the study waited on gets answered, re-check the recommendation before adopting.

## Other shapes
- **Explain how something works:** the current design walked through, with no options and no recommendation.
- **A model or method:** a simple baseline first; evaluate on data held out from training; check for leakage (test data seeping into training); report the baseline beside every result.
- **A rewrite:** the baseline option is "keep it and change it in steps". The study shows what that would cost and why it would or wouldn't work here.

## Never skipped, at any size
The link to a requirement or goal · keeping things as they are (or why not) · how hard the choice is to undo · licence and cost for a new dependency or service · honest evidence labels, including what wasn't researched · the owner's decision on money, personal data and hard-to-undo choices · generic search words.
