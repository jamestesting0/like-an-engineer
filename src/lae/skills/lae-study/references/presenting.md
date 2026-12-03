# Presenting a study

The owner reads the top of the page and may read nothing else. Put the decision there.

## The recommendation (frontmatter; shown at the top)
- `short:` one sentence naming the option and the main reason ("Use Stripe: no monthly fee, and customers can pay by card or Apple Pay"). It never opens with "it depends".
- `strength:` `clear`, or `depends` when the answer turns on the owner's priorities; then `turns_on:` names the one priority in plain words ("whether paying by bank transfer matters to your customers"), and each option says which answer points to it in `choose_if:` (below).
- `confidence:` and `confidence_why:` (`evidence.md`).
- `give_up:` the main thing the recommendation costs, in the owner's terms.
- `undo:` `easy` (Easy to change later), `work` (Takes work) or `hard` (Hard to undo), and `undo_how:` what undoing takes.
- `revisit_if:` one to three observable signs that would change the answer ("monthly card fees pass €40").
- `decided_by_criterion:` the criterion that decided it (C2), and `against:` the strongest evidence against the recommendation, in one plain sentence. Both are shown beside it.

## Options (blocks under `## Options`)
Name each option in a few words ("Stripe", "A 30 % deposit by Stripe link"): the name labels its column in the table and the Adopt button, so keep it under about 8 words and put the detail in `get`. `lae study ready` warns about a longer name.

Every option gets the same rows, in this order, with the same level of detail:
- `get`: what you get;
- `money`: setup cost plus cost per month at the stated volume and period ("about €9 a month at 40 orders"), the same basis for every option, a range where uncertain; the brief's budget as the reference ("fits the €20 a month budget");
- `time`: time until it works;
- `effort`: the owner's own effort, once and ongoing;
- `risk`: what could go wrong;
- `undo`: changing your mind later;
- `evidence`: the evidence items behind its facts;
- `revisit_if`: the signs to look at the choice again if the owner adopts this option (the recommended option's are the `revisit_if:` at the top);
- `choose_if`, with `strength: depends`: the answer to the priority in `turns_on:` that points to this option, in the owner's words ("Your customers want to pay when they order."). The page shows it as the first row, **Choose this if**, so the owner can pick; `lae study ready` asks for it on every option the page compares.

Mark exactly one `recommended: yes` and the keep-as-is option `baseline: yes`. Options ruled out early get `ruled_out: <the must they fail>` and no rows.

Absolute numbers, never "3× faster" alone or "1 in X". Colour and order never carry the recommendation: it's stated once, at the top. Balance isn't false balance: a weak option is described honestly.

## Walkthrough
3–7 steps that show how the recommended solution works (or, for an explain study, how the current design works). Each step: a title, a picture where it helps (`picture: flow <id> step <n>`, `parts <scope> highlight <part>`, `changes`, or `image figures/<file>`, a PNG, JPEG, GIF or WebP you save in the study's `figures/` folder), one to three plain sentences, and technical detail after a blank line.

## Writing
- Plain English, the most important thing first; sentences under 25 words; at most five sentences a paragraph.
- Explain an unavoidable technical word once, in brackets, and add it to *Words we use*.
- No IDs, commands or file names in the text the owner reads.
- Do the maths for the reader. No hedging words scattered through the text: state uncertainty once, in the confidence and the evidence labels.
- No anecdotes as evidence.

## Try it (optional)
Add `demo.html` only when changing an assumption changes which option wins (the order volume at which another provider becomes cheaper). It opens at your labelled assumptions, says what to try, has a reset, works by keyboard, says what it simplifies ("A simplified model; not a prediction"), and states its conclusion in the text too. It's self-contained, under 1 MB, and loads nothing from outside its own file.

## What changes
The parts of the system that would be added or changed, one line each, named as on the map.
