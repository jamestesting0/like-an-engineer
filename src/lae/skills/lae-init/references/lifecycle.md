# Updating and removing LAE

## Update ("update LAE")
1. `lae update`: fetches the new version, refreshes the skills and hooks in every connected coding app, and refreshes this project's records format and working agreement. (`lae update --local` when LAE wasn't installed with uv.)
   - If it stops because someone changed one of LAE's skills, no coding app was changed. Without `--local`, LAE itself may already be the new version: the message then says so, and the apps keep the old skills and hooks until the update finishes. Tell the owner, and with their yes move the folder it names out of that app's skills folder (into their Documents folder, say), then run `lae update` again. Never rename it in place: the app would load both copies.
2. In each other project: `lae init`, then `lae doctor --repo`.
3. Tell the owner in one line what changed. Start a new session so the agent sees the new skills.

## Repair ("LAE isn't working", digest missing)
1. `lae doctor` lists what's wrong. Fix each `FIX` line as it says. A `warn` line doesn't stop LAE; it says how to clear it.
2. `lae doctor --host <app>` (`claude-code`, `codex`, `cursor` or `antigravity`) checks the install, then what this project's sessions have shown:
   - `FAIL`: not installed, or seen failing (a hook crashed, or the session start was slow). Do what its `Fix:` line says.
   - `not yet`: no session has shown it yet. Start a session in that app here, send one message, end it, and run the check once more.
   - `n/a`: that app has no such event (Antigravity has no prompt event).
   - The session rows start once the project has LAE (`.lae/`); before that, only the install is checked.
3. `lae init` repairs the project's block and settings without touching the records.

## Remove ("remove LAE from this computer" / "from this project")
1. From this computer: `lae uninstall` puts every coding app's settings back exactly as they were before LAE (or removes only LAE's own hook commands and rules if someone changed them since; hooks someone added stay), and removes the skills LAE installed (`--host` for one app).
   - If an app's settings file can't be read, LAE is removed from the other apps and that one is left as it was; the message lists what was removed, then what to correct. Run `lae uninstall` again once it's corrected (with `--program`, the program stays until then).
2. From this project too (only if asked): `lae init --remove-block` removes the working agreement from `AGENTS.md`/`CLAUDE.md`.
3. Ask before deleting LAE's local state (`.git/lae/`: session copies, test output).
4. Say what stays: the `.lae/` records, which are plain Markdown and readable without LAE (`lae guide --export guide.md` makes a single readable file first, if wanted).
5. To uninstall the program too: `lae uninstall --program`.
