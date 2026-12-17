# Keeping workflows true

## Using one
- Before a recurring job, `lae workflows` shows what's installed; use the one that fits.
- **First three uses:** say "Using the <title> workflow (version n)" before starting, stop at each stop-and-ask point, and afterwards say whether any step had to change.
- Cite it in the log entry: `lae log set <LOG-ID> --workflow <id>@v<n>`. If you had to depart from it, say how in the entry.

## When it's wrong
- **A step had to change, the owner corrected you, or the run was undone:** after the second time, propose a revision. Edit `workflow.md` and `SKILL.md` (the installed version stays in use until the owner explicitly installs another version), then `lae workflows propose <id>`.
- **Someone edited an installed copy** (`lae workflows status` says *Changed outside LAE*): never overwrite it. `lae workflows take-edit <id>` turns the edit into a draft of the next version; check it against `writing.md` and propose it. If your draft already has changes of its own, take-edit refuses rather than replace them: keep a copy of your changes, put the draft back to the installed version, take the edit in, then make your changes again on top of it.
- **A command or path it names is gone** (*May be out of date*): fix the draft and propose it.

## Retiring
Propose retiring a workflow only for a reason the owner can confirm: the project no longer does the job, there's a better way, or the agents do it right without it. Never because it seems unused: uses in other sessions or on other computers may not be recorded. On the owner's yes: `lae workflows retire <id> --why "<reason>" --by owner --via chat --session <host:id> --quote "<their words>"`. It removes the installed copies and the index line and keeps the record. If an installed copy was edited by hand, take the edit in first (`lae workflows take-edit <id>`), so nothing is lost.

## Check-ups
`lae workflows status` lists workflows changed outside LAE, copies that differ, ones that may be out of date, ones with no recorded use, corrected or undone runs, and index problems. Include anything it reports in the check-up, in plain words.

## Other skills
`lae workflows` also lists the project's other skills (written by hand, made by a coding app, or installed by a package manager). Never change or remove them. If the owner wants one managed as a workflow, `lae workflows adopt <folder>` makes it a draft from the existing text, for the owner to approve.
