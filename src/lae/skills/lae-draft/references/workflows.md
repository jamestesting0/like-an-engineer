# Workflows

A **flow** is how one action moves through the system ("someone books a class"). A **procedure** is a recurring task people do with their tools ("publish the weekly schedule").

1. **Draft** with `lae new flow "<the action>"` (add `--procedure` for a procedure). Under `## Steps`:

```markdown
1. [website] Opens the schedule and presses Book.
2. [booking-server] Checks a spot is still free.
   - if no spot is free → [website] Shows "This class is full" and offers the waitlist.
3. [database] Saves the booking.
```

   Each step is tagged with its part (the part's id from `lae list parts`), or with the person or tool for a procedure. Set `parts:` in the frontmatter. Say what's declared versus observed in the code.
2. **Ask** the open questions in one batch, as in requirements.
3. **Versions.** When the owner approves: `lae freeze <flow-id> flow --by owner --via chat --session <host:id> --quote "<their words>"`. Later edits create new versions; log entries cite `flow: <id>@v<N>`.
4. **Diagram.** The web app draws flows itself. For a shareable diagram, use the agent's Archify skill if it's installed.
