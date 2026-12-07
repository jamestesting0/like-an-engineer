# Decisions, preferences and house rules

## New decision
`lae new decision "<the choice>" --by <agent|slug> --why "<the reason, as it was stated>" [--source "doc <file>"] --feature XX --summary "<plain>"`, or `--reason unknown` instead of `--why` when nobody stated one. Then in the file:
- the title is the choice in plain words, since the owner is asked for their reasons: “Build the shop on a ready-made payments library”, “Keep the orders in a hosted database”, not “Build the shop on cakekit.py and Crumbly”; the library, package and file names go under **Technical details**, which the page shows behind its own disclosure. Everything the owner reads speaks to them: “you” and “your”, never “the owner” (“With your approval, add a nightly copy”, not “With the owner's approval…”), and the brief is “the project guide” to them.
- a reason is `given` only if it existed when the choice was made; never write one afterwards and call it given;
- **Why** (the reason in plain words; where it came from is `--source "doc docs/architecture.md"`, never the start of the reason), **Options we considered** (only real alternatives), **What it means later**, **Revisit if**, **Technical details** (libraries, versions, files);
- `for_you:` what it means for the owner (cost, limits, lock-in);
- if it replaces an earlier decision, set `replaces:` here and `replaced_by:` there.

## Standing preferences ("always…", "never…", "from now on…")
- Stated by a person: `lae pref add "<their words>" --by owner --via chat --session <host:id> --quote "<their words>"`. Preferences live in `.lae/project.md`, not in your own memory, so they survive a change of agent.
- Only inferred by you: `lae pref propose "<preference>" --source "session <host:id>"` and ask once; on a yes, `lae pref adopt PREF-n --by owner --via chat …`.
- Contradictions: mark both `conflicting` and ask which stays; adopting one requires retiring the other (`lae pref retire`).
- Never copy preferences into `AGENTS.md` unless the owner asks.

## House rules and the playbook
- A convention you noticed: `lae rule propose "<rule>" --source "code <file>" --seen-in "<files>" --plain "<what it means for the owner>"`. `--plain` is required: one line saying what it means for the owner, who confirms or adopts it, in their words ("Each part of the code only uses the parts below it, which keeps changes contained", not "strict layers: app, extensions, features")..
- When the owner agrees: `lae rule adopt RULE-n --by owner --via chat …`, then `lae playbook draft` so the playbook says it too. Show the plain summary; on a yes, `lae playbook approve PB-… --by owner --via chat --session <host:id> --quote "<their words>"` and `lae playbook apply PB-…`.
- "This must never break": `lae rule must XX-3 --by owner --via chat …`.
- Lessons: when the same kind of problem happens twice, or a bug fix names a cause a rule would have prevented, propose a *Don't* or *Rules that matter* line citing those problems.

## Reviewing missing reasons ("review the decisions")
1. `lae list decisions --reason unknown`.
2. Show them all in one numbered message, each with a short draft where one is supported, labelled **Agent draft · added later**.
3. Apply the answers:
   - the owner's own words: `lae reason DEC-… "<their words>" --by owner --via chat …`;
   - a draft the owner keeps unchanged: `lae reason DEC-… --keep-draft --by owner --via chat …`;
   - blanks stay unknown.
4. Never overwrite a reason someone stated.
