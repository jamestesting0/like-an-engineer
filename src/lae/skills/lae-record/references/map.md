# The map and check-ups

The map is `.lae/map/`: parts (pieces of the system, with the files they own) and flows (how an action moves through them). It is a hierarchy the owner reads one level at a time: areas at the top, the parts inside each, and a part's files at the bottom. Pages are stamped against the code, so LAE knows when one may be out of date.

## "How does X work?"
1. `lae context "<topic>"`.
2. If the page is current, answer from it in plain words, checking key claims in the code.
3. If it's out of date (`lae map status`), read the code, update the page, `lae map stamp <part-id>`, then answer.
4. Offer `lae open map/<part-id>`.

## After work that changed a part
When the digest says a page may be out of date:
1. `git diff <reviewed.commit>..HEAD -- <the part's paths>` (`reviewed.commit` is in the part's frontmatter).
2. Update the page only where the meaning changed, then `lae map stamp <part-id>`.
3. Give every new file a part (`lae map coverage` lists the ones without).

## Writing the map
**Shape.**
- 3–7 areas at the top, each named by what it does for people ("Orders", "Players and rankings"): never a folder name, and never "utils", "core", "common" or "misc". An area is a part with parts inside it. Outside services (`--role service`) sit at the top beside the areas.
- 2–8 parts inside each area. Give a part its own parts when it has more than about 25 files or several distinct jobs. At most 3 levels.
- Names of 1–4 words, different from the parts beside them.

**Evidence.** Take the boxes from folders and manifests (packages, apps, services). Take the connections from static imports, calls, URLs and queries, and name the evidence briefly under **How it works** ("imports `store.save_match`"). Never guess a connection.

**Order.** Write the leaves first, then each parent, summarised from its children: `lae new part "<name>" --parent <id>`.

**Each part page:** frontmatter `id`, `title`, `summary`, `parent`, `role`, `paths:` (globs), `depends_on:`; sections **What it does**, **How it works**, **Key files**, **Watch out for**.
- `summary`: one plain sentence of at most 100 characters that names no files.
- `paths:` every tracked source file sits in exactly one leaf part. When two globs match a file, the most specific owns it (an exact path, then the longer fixed start). `lae map coverage` must come back empty, or each file it lists goes into `map.ignore` (generated, vendored, lock files) or is explained to the owner.
- `depends_on:` one entry per part this one reaches, `{id: <part>, label: <what this part does with it>}`: a short verb phrase from this side, such as `saves matches in` or `sends emails through`. Never "uses", "calls" or "depends on". One connection each way per pair. Write it at the lowest level where it's true; the app rolls connections up to the areas.
- **Key files:** 2–5 lines per leaf, `- path — what it is responsible for`; a folder ends with `/`.
- Keep ids stable: rename the title, never the id.

A flow page (how an action moves through the system): frontmatter `id`, `title`, `type: system`, `parts:`; under **Steps**, numbered lines `1. [part-id] what happens`, with a branch as an indented `- if <condition> → [part-id] what happens` (the diagram draws one per flow). 3–12 steps of at most 25 words. Two steps in a row in different parts must match a connection on the map. A recurring job people and agents do is a workflow (`lae-workflows`), not a flow.

Run `lae check` after writing the map, and fix what it says about it, then `lae map stamp --all`.

## Check-up ("how is the project doing?", or offered by the digest after a long gap)
Look at, and report in plain words:
- `lae status`, and requirements that are *Worked before later changes*, *Check now fails* or only *Reported*;
- `lae map status`, `lae playbook status`, `lae workflows status` (workflows edited outside LAE, out of date or not used lately, and index problems);
- old confirmations, decisions with unknown reasons (`lae list decisions --reason unknown`), open health items (`lae list health`);
- dependency age, backups (`workflow.push`, the remote), renewals in **Accounts and costs**;
- unmerged branches holding the owner's statements.

Offer `lae verify --recheck` (it runs the project's checks), and propose system plans for real risks. Never run check-ups on your own schedule.
