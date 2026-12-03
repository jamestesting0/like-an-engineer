# System flows

A **system flow** is how one action moves through the system ("someone books a class"). A recurring job people and agents do ("publish the weekly schedule", "put a new version live") is a **workflow**: use `lae-workflows`.

1. **Draft** with `lae new flow "<the action>"`. Under `## Steps`:

```markdown
1. [website] Opens the schedule and presses Book.
2. [booking-server] Checks a spot is still free.
   - if no spot is free → [website] Shows "This class is full" and offers the waitlist.
3. [database] Saves the booking.
```

   Each step says what happens in plain words the owner follows, never a function or module name; a step's technical detail goes in a bracketed aside at its end that starts with the file's path (a path is required: an aside without a `/` is read as part of the step): `2. [booking-server] Checks a spot is still free (server/bookings.py: check_spot).` The page shows the aside apart, as technical detail, and `lae check` counts steps that name code outside it.

   Each step is tagged with its part (the part's id from `lae list parts`). Set `parts:` in the frontmatter. Keep it to 3–12 steps of at most 25 words; a branch always says its condition, `- otherwise → [part-id] …` covers the rest, and `- if <condition> → back to 2` loops back to an earlier step. Two steps in a row in different parts must match a connection on the map: if the map has none, add it to the part that starts it (`depends_on`, with a label), or fix the steps. Say what's declared versus observed in the code, and run `lae check`.
2. **Ask** the open questions in one batch, as in requirements.
3. **Versions.** When the owner approves: `lae freeze <flow-id> flow --by owner --via chat --session <host:id> --quote "<their words>"`. Later edits create new versions; log entries cite `flow: <id>@v<N>`.
4. **Diagram.** The web app draws flows itself. For a shareable diagram, use the agent's Archify skill if it's installed.
