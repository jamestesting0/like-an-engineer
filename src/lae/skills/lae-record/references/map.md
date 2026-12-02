# The map and check-ups

The map is `.lae/map/`: parts (pieces of the system, with the files they own) and flows (how an action moves through them). Pages are stamped against the code, so LAE knows when one may be out of date.

## "How does X work?"
1. `lae context "<topic>"`.
2. If the page is current, answer from it in plain words, checking key claims in the code.
3. If it's out of date (`lae map status`), read the code, update the page, `lae map stamp <part-id>`, then answer.
4. Offer `lae open map/<part-id>`.

## After work that changed a part
When the digest says a page may be out of date:
1. `git diff <reviewed.commit>..HEAD -- <the part's paths>` (`reviewed.commit` is in the part's frontmatter).
2. Update the page only where the meaning changed, then `lae map stamp <part-id>`.
3. Give important unmapped files a part (`lae map coverage`).

A part page: frontmatter `id`, `title`, `summary`, `parent`, `role`, `paths:` (globs), `depends_on:`; sections **What it does**, **How it works**, **Key files**, **Watch out for**.

A flow page (how an action moves through the system): frontmatter `id`, `title`, `type: system`, `parts:`; under **Steps**, numbered lines `1. [part-id] what happens`, with a branch as an indented `- if <condition> → [part-id] what happens` (the diagram draws one per flow). Run `lae check` after writing one. A recurring job people and agents do is a workflow (`lae-workflows`), not a flow.

## Check-up ("how is the project doing?", or offered by the digest after a long gap)
Look at, and report in plain words:
- `lae status`, and requirements that are *Worked before later changes*, *Check now fails* or only *Reported*;
- `lae map status`, `lae playbook status`, `lae workflows status` (workflows edited outside LAE, out of date or not used lately, and index problems);
- old confirmations, decisions with unknown reasons (`lae list decisions --reason unknown`), open health items (`lae list health`);
- dependency age, backups (`workflow.push`, the remote), renewals in **Accounts and costs**;
- unmerged branches holding the owner's statements.

Offer `lae verify --recheck` (it runs the project's checks), and propose system plans for real risks. Never run check-ups on your own schedule.
