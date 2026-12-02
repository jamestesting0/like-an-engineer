# Updating and removing LAE

## Update ("update LAE")
1. `lae update`: fetches the new version, refreshes the skills and hooks in every connected coding app, and refreshes this project's records format and working agreement. (`lae update --local` when LAE wasn't installed with uv.)
2. In each other project: `lae init`, then `lae doctor --repo`.
3. Tell the owner in one line what changed. Start a new session so the agent sees the new skills.

## Repair ("LAE isn't working", digest missing)
1. `lae doctor` lists what's wrong and how to fix it; fix each line.
2. `lae doctor --host claude-code` (or `codex`) checks that hooks actually ran in recent sessions. If a check fails, start a session in that host here, send one message, end it, and run the check again.
3. `lae init` repairs the project's block and settings without touching the records.

## Remove ("remove LAE from this computer" / "from this project")
1. From this computer: `lae uninstall` puts every coding app's settings back exactly as they were before LAE (or removes only LAE's entries if someone changed them since), and removes the skills LAE installed (`--host` for one app).
2. From this project too (only if asked): `lae init --remove-block` removes the working agreement from `AGENTS.md`/`CLAUDE.md`.
3. Ask before deleting LAE's local state (`.git/lae/`: session copies, test output).
4. Say what stays: the `.lae/` records, which are plain Markdown and readable without LAE (`lae guide --export guide.md` makes a single readable file first, if wanted).
5. To uninstall the program too: `lae uninstall --program`.
