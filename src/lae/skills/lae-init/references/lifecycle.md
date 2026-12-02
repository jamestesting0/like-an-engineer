# Updating and removing LAE

## Update ("update LAE")
1. `uv tool upgrade like-an-engineer`
2. `lae setup` (refreshes the skills and hooks in every host it set up before)
3. `lae migrate` if the record format changed (it says "up to date" otherwise)
4. In each project: `lae init` (refreshes the working-agreement block), then `lae doctor --repo`
5. Tell the owner in one line what changed. Start a new session so the agent sees the new skills.

## Repair ("LAE isn't working", digest missing)
1. `lae doctor` lists what's wrong and how to fix it; fix each line.
2. `lae doctor --host claude-code` (or `codex`) checks that hooks actually ran in recent sessions. If a check fails, start a session in that host here, send one message, end it, and run the check again.
3. `lae init` repairs the project's block and settings without touching the records.

## Remove ("remove LAE from this computer" / "from this project")
1. From this computer: `lae setup --remove` puts the host settings back exactly as they were before LAE (or removes only LAE's entries if someone changed them since), and removes the skills LAE installed.
2. From this project too (only if asked): `lae init --remove-block` removes the working agreement from `AGENTS.md`/`CLAUDE.md`.
3. Ask before deleting LAE's local state (`.git/lae/`: session copies, test output).
4. Say what stays: the `.lae/` records, which are plain Markdown and readable without LAE (`lae guide --export guide.md` makes a single readable file first, if wanted).
5. To uninstall the program itself: `uv tool uninstall like-an-engineer`.
