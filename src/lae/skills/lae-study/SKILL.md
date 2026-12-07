---
name: lae-study
description: Research a solution the project needs and present it so the owner can follow it and decide - route the question, size the research to the stakes, take criteria from the project's goals and records, compare real options including keeping things as they are, check dated primary sources, look for evidence against the favourite, and write a study with one clear recommendation, what it gives up and how sure you are. Use when the owner asks what the options are, which tool or service to use, how something would work, or whether to rewrite something, and when a choice costs money, touches personal data or is hard to undo.
---

# LAE study

Read `references/shared-rules.md` first. A study is your research, laid out so someone who doesn't code can follow it, question it and decide. Get the question right, research in proportion, and never sound surer than your evidence.

## Before anything: route it
- **A what/why question** (what the business wants, who it's for) → ask it as a question with your recommendation (`lae-draft`). A study that needs the answer waits on it.
- **The answer turns on the owner's own numbers** (how often it happens, how much it costs them, which cases) → ask for them first, in one message, every question with your recommendation. Anything you recommend before they answer says it may change, and why.
- **The records already answer it** (`lae context "<topic>"`: a house rule, an accepted decision, an agreed requirement) → follow them, or propose replacing them.
- **"Why is it slow / broken?"** → `lae-engineer` measures first. It becomes a study only if the fix is a real choice.
- **"Should we rewrite X?"** → the baseline is "keep it and change it in steps"; study it only if the owner wants the case made.
- **Cheap to undo, with an established answer** → decide, and record a decision with *Options we considered* if it lasts. No study.

Otherwise choose the size and form (`references/method.md`): **light** (you decide, record the decision), **standard** or **deep** (a study the owner adopts). Tell the owner in one line what you're researching and roughly when they'll hear back.

| You're about to… | Read |
|---|---|
| Research (any size) | `references/method.md` |
| Use or label a source, a number, a price or a measurement | `references/evidence.md` |
| Write the study the owner will read | `references/presenting.md` |
| Create, check, adopt or set aside the record | `references/record.md` |

**Done when** the study passes `lae study ready`, the owner has one message (the recommendation, what it gives up, how sure you are, what you need from them), and `lae check` passes. If you ran out of research budget, say so and recommend the most reversible option that passes every must.

## Rules that never bend
- **Recommend.** "It depends" alone isn't an answer; say what it depends on and which option each answer points to.
- **Keeping things as they are is always an option** (for a new project: the simplest thing that works), or you say why not.
- **Never invent** a package, version, price, feature or source. Confirm a package exists under that exact name before recommending it.
- **Don't agree to please.** If the evidence contradicts the owner's guess, say so with the reason; change your recommendation only for new evidence or a new constraint, and name it.
- **Search with generic words:** never the client's, the project's or people's names, and never paste client text into a search.
- **Money, personal data, contracts and things that are hard to undo are the owner's call**, with your recommendation.
