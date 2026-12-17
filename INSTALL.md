# Installing Like an Engineer (for AI agents)

You're an AI coding agent, and the person you work for asked you to set up Like an Engineer (LAE). Follow these steps once per computer. Explain each step to them in one plain line. If a step fails, stop and say plainly what went wrong; don't improvise another way to install.

LAE is pre-release (version 0.1). It works with **Claude Code**, **Codex**, **Cursor** and **Antigravity**. It needs Python 3.11 or newer and git; `uv` takes care of Python.

## 1. Check for uv

Run `uv --version`. If it's missing, install it with the official installer, saying "uv installs and updates Python programs; LAE uses it":

- macOS and Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`
- Windows (PowerShell): `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`

Then open a new terminal, or follow the installer's note about `PATH`.

## 2. Install the `lae` command

```bash
uv tool install git+https://github.com/jamestesting0/like-an-engineer@lae-0.1
```

`@lae-0.1` is the pre-release branch; the default branch doesn't hold the program yet. From a local copy of this repository instead: `uv tool install /path/to/like-an-engineer`.

Check it: `lae --version`.

## 3. Connect LAE to the agent you're running in

```bash
lae setup                        # connects every coding app installed here; or: --host claude-code, codex, cursor, antigravity
```

This installs LAE's four skills (`lae-init`, `lae-draft`, `lae-record`, `lae-workflows`) and its three hooks, after backing up the host's settings file. `lae setup --host claude-code --dry-run` shows what it would change first.

It checks every coding app before changing any. If someone edited one of LAE's skills there, or a settings file isn't valid JSON, it changes nothing and says which folder or file it means and what to do; tell the person in plain words.

Optional for Claude Code, only if the person says yes: `--allow-rule` lets LAE's own record-keeping commands run without a permission prompt each time. Saving checkpoints, undoing, releasing and pushing still ask.

## 4. Start a new session

Ask the person to start a new session in the same folder, so the agent sees the skills and hooks. In Codex, they also approve the LAE hooks once with `/hooks`; Codex's sandbox keeps the git folder read-only, so `lae doctor --host codex` shows the one setting that lets LAE save checkpoints without asking each time. In Cursor, a new chat picks up the hooks.

## 5. Check it works

In the new session, run:

```bash
lae doctor
lae doctor --host claude-code    # or codex, cursor, antigravity: confirms the skills and hooks are installed
```

Both exit 1 only when something needs fixing, and each `FIX` or `FAIL` line comes with what to do. A `warn` line doesn't stop anything; it says how to clear it. While the project doesn't have LAE yet, `--host` checks only the install: its session rows start once the project is set up, so don't start new sessions for them now.

Then say "Set up LAE for this project" (or the person says it). The `lae-init` skill sets up LAE for the project without choosing how the agent does its work. A new workspace starts without mandatory plans, checks or checkpoints. Existing workspaces keep their settings and working agreements.

## Updating and removing

- Update: `lae update` (new version, then every connected coding app and the current project refreshed). In other projects, `lae init` once.
- Remove from this computer: `lae uninstall` puts every coding app's settings back as they were; `lae uninstall --program` also removes the program. Each project's `.lae/` records stay, as plain Markdown.
- On upgrade, LAE retires unchanged, receipt-owned `lae-engineer` and `lae-study` copies. Edited or unrecognised folders stay, and LAE reports them. Existing records, installed project workflows and settings stay. Run `lae init` in other existing workspaces to refresh their managed agreement.
- See what's installed: `lae version`, `lae skills`.
