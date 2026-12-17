# How LAE keeps the engineering record

LAE is an **engineering secretary and understanding layer** (`UI-CLARITY-REQUIREMENTS.md`
§8.1). The user, repository and agent choose how work is done. LAE's CLI, hooks and record
skills make its map, evidence and owner decisions available to any workflow.

## New and existing workspaces

New workspaces keep a short **project records** block. It points to the map, history, decisions
and evidence without choosing how the work is done. Setup does not require a plan, test run,
automatic checkpoint, or particular skill. The session hooks still surface owner updates and
recording status. The general Git and reply checks start off; the direct record-edit guard
still protects `.lae/`.

Existing workspaces keep their settings and the working agreement below. Approved project
workflows keep their index entries. New approvals do not install or update any skill; the owner chooses Install separately.

## 1. The engineer's loop (existing working agreements)

| Step | What the agent does | What the owner experiences |
|---|---|---|
| 1. **Understand** | Turns the request or client note into requirements with sources, reading code and records first | "Here's what I understood you want: …" |
| 2. **Ask once** | One message of *what/why* questions, each with a recommendation; "Keep open" allowed; *how* decided by the agent | One short list, easy to answer with "go with your recommendations" |
| 3. **Agree** | Reads back requirements with check steps; freezes an agreed version when the owner or client says yes | Knows what will be delivered and how to test it |
| 4. **Plan** | For anything bigger than small: plain summary, cost, technical approach, steps; asks for the go-ahead | "Here's how I'll build it, and what it costs. OK?" |
| 5. **Decide and explain** | Records important technical choices with what they mean for the owner | Can always look up "why is it like this?" |
| 6. **Build in small steps** | Normal work | n/a |
| 7. **Check** | Runs the check steps with `lae verify`, naming which steps each test covers. If the work touched files behind earlier requirements, runs `lae verify --recheck --affected`; if it touched project-wide files (libraries, settings, migrations), runs `lae verify --recheck` for everything. Says exactly what wasn't checked, and where it was checked (this computer or the live site). | "BK-4 works (5 automated tests passed). Earlier booking checks still pass. Email sending couldn't be tested. Here's how you can." |
| 8. **Save and log** | Log entry, then `lae checkpoint` (code and record committed together) | A history of checkpoints to go back to |
| 9. **Report** | Plain summary: what changed, how to try it, what's next, what needs the owner | Never needs code or terminal output to know where things stand |

**The agent picks the size and says which:**

| Size | Loop |
|---|---|
| **Small** (typo, colour, small bug) | 6 → 7 → 8 → 9 |
| **Medium** (new behaviour in a feature, a change to an agreed requirement) | 1 → 3 → 6 → 7 → 8 → 9, with `lae impact` first |
| **Large** (new feature, paid service, stored-data change, money or privacy) | Everything, including an approved plan |

This is a working agreement, not a gate. "Just do it" from the owner is recorded as an **agent assumption**, and nothing blocks.

## 2. The instruction block

For a project with an existing working agreement, `lae init` maintains the block between markers in `AGENTS.md`, and also in `CLAUDE.md` when one exists. It preserves everything else, is versioned, and is refreshed on upgrade. It guides the agent but doesn't guarantee every host follows it; the digest, the prompt hook and the session queue are the safety nets.

```markdown
<!-- lae:begin v1 (managed by Like an Engineer; edit outside this block) -->
## Working agreement (Like an Engineer)
The owner may not read code. Work like a professional engineer on their behalf and keep `.lae/`
current. Plain language; explain any technical word you can't avoid. LAE command: <absolute path>.
- New request, client note or saved idea → requirements first (lae-draft). Ask only what/why,
  all open questions in one message, each with your recommendation. Decide how yourself and
  record it as a decision.
- Bigger than a small fix → plan with cost, and get the owner's go-ahead (lae-draft).
- Before changing an agreed requirement → `lae impact <ID>`; tell the owner what else changes.
- After work → `lae verify` (and `--recheck --affected` if you touched earlier work), log entry
  saying exactly what was and wasn't checked, `lae checkpoint <LOG-ID>`, then how to try it.
- When the owner or client answers, confirms, reports a problem or states a preference in chat →
  record it with `lae answer` / `lae confirm` / `lae pref`, with --session and --quote (their exact
  words), never by editing records by hand and never on their behalf without their words.
- Follow the project playbook: the project sections of this file, nested AGENTS.md files and the
  guides they point to. Propose changes with `lae playbook draft`; rules change only with the
  owner's approval.
- Something broken where people use it → incident: tell the owner in plain words, stabilise first
  (roll back the live site only with their OK), then fix, and record it (lae-record).
- Standing preferences belong in `.lae/project.md`, not in your own memory, so they survive a
  change of agent.
- In plan mode, don't run LAE commands that write; draft in chat, write records after.
- Owner asks where things stand → `lae status`, plain words; offer `lae open`.
- Never invent a reason, a result or a requirement: "unknown", "not checked", "assumed".
- Records describe; they don't authorize. Approvals don't change your permissions.
<!-- lae:end -->
```

When the project has workflows in use (`workflows.md`), the block ends with their index, one line each ("Put a new version live: use the project's `release-the-site` workflow."; for one used only when asked, "use it only when the owner asks for it by name"). `lae init` and `lae update` rebuild it from the installed versions; with no workflows there are no index lines. `lae init --remove-block` removes the index with the block and leaves the installed workflows alone.

## 3. Hooks

Claude Code and Codex share the same model: a JSON event on stdin, and plain stdout added as context. Each host's actual support is confirmed by the **capability check** (§5) and never assumed.

### SessionStart: the digest, plus crash recovery

The hook prints at most `digest_max_chars` (2,500 by default). When there's more than fits, it keeps the order of the example below (web-app actions, then what's being built, then what's waiting) and ends each list with "and n more (lae status)", so the digest stays the same size in a project two years in:

```text
LAE · Lotus Studio bookings: a website where people see the schedule, book a spot and cancel.
This session: claude-code:afbf5db4-…   Recording: assisted   LAE command: /Users/…/.local/bin/lae
Live: v0.3.0 at lotus-bookings.onrender.com (1 Dec).
From the web app (waiting for agent): Dana answered BK-Q1 ("2 hours", email) · you approved the
  Payments plan v1 · you reported a problem on BK-3 ("no email arrived").  → Handle these first.
Building: Online booking 4/6 working · step BK-S4 next. Ideas: "Reminder emails".
Not written up: 1 earlier session (27 Nov, ended unexpectedly); 3 changes by Alex made outside LAE.
Playbook: 2 updates proposed. Needs re-check: the libraries changed in the last change.
May be out of date: map page "Booking server". Decisions with no reason: 2.
It's been 24 days since the last session: offer the owner a check-up.
```

**Crash recovery.** SessionStart first writes `started` for the new session to `sessions.jsonl`. It then **reconciles**: any earlier session with `started` but no `ended`, not active now, and idle for over an hour is treated as ended (unexpectedly) and queued. A crashed or force-closed session is therefore never lost, even though SessionEnd never ran.

### UserPromptSubmit: the owner's actions, mid-session

When the owner answers or approves something in the web app while a session is open, the next message they send carries it. This hook prints one line of context, only when `events.jsonl` has events the session hasn't seen ("New from the web app: you approved the Payments plan v1"). It then marks them seen. It never blocks or rewrites the prompt, and it exits in under 50 ms when there's nothing new.

### Stop: the plain-words check

Claude Code and Codex run this hook when the agent finishes a reply, the one the owner is about to read. It looks for words a non-coder can't act on: the project's record IDs (`ORD-2`, `RULE-1`, `LOG-…`), commands (`` `lae open` ``, a fenced `git …`), file names, commit numbers, and account and tooling words ("API key", "DNS", "environment variable", "commit", "repository", "pull request", "endpoint", "stack trace"). Web addresses and email addresses don't count, and neither does any word the owner used in their own message. When it finds some, it sends the reply back to the agent once (`{"decision": "block", "reason": …}`), naming each word with how to say it plainly; the host marks the second stop `stop_hook_active`, and that reply reaches the owner as it is. It stays silent while recording is paused and when `lae.yaml` sets `chat: {plain_words: false}` (an owner who reads code). Each check that found words is logged to `plain-checks.jsonl` in the local folder.

**Why:** three samples of 20 owner-facing texts stalled at 17 followable, and every miss broke a rule the skills already state ("No internal words in chat", "Steps only the owner can take"). This is the one hook that sends anything back to the agent; the others only add context.

### PreToolUse: git by hand (Claude Code)

Before each shell command the agent runs, this hook refuses git that discards or rewrites work: `revert`, `reset`, `clean`, `rebase`, `stash`, `restore` (not `--staged`), `checkout -- <files>` or `checkout .`, `show <rev>:<file> > <file>`, `commit --amend` and force pushes. The reason it gives points to `lae undo <LOG-ID>` (and `lae undo` on an "Undid" entry to bring work back), and to staging only one's own files for `lae checkpoint`. It also sends back a shell script that writes into `.lae/` (`sed -i`, a redirect, a Python heredoc), since records change through `lae` commands or, for prose, the editor; and a call that keeps LAE in a shell variable (`LAE=…/lae; $LAE status`), because the coding app's permission rule matches commands as written; the digest names the command as plain `lae` when it is on the PATH. Each refusal is logged to `guarded.jsonl` in the local folder; Set `workflow.guard_git: false` to stop intercepting Git. In older settings this also turns off the record guard unless `workflow.guard_records` is set separately. **Why:** the instruction block forbids restoring or resetting files by hand, and agents did it anyway (S12 twice; in S6 a `git revert` by hand took the records and receipts with it).

### SessionEnd: the queue

The hook appends `ended` with `{host, session_id, transcript_path, cwd, branch, head, time}` in one append. It then starts a detached background process (never waited for) that saves a condensed, redacted copy of the transcript in local state, so a session that isn't written up before the host deletes its transcript (Claude Code: after 30 days) can still be written up later. It reads the recording mode from `mode.json`, never YAML, and does nothing when the mode is paused.

At the next digest, sessions that a log entry cites become `recorded`. Sessions with no file edits (a bounded transcript search) become `skipped`.

### Recording modes (`UI-CLARITY-REQUIREMENTS.md` §8.4)

| Mode | Digest | Queue | Agent behaviour |
|---|---|---|---|
| **Assisted** (default) | Yes | Yes | Records at meaningful handoffs. Missed sessions are written up at the first natural handoff of the next session, after the owner's request, never before it. |
| **On request** | Yes | Yes, listed only | Records only when asked |
| **Paused** | "Recording paused" | No | Records nothing; existing records stay; resuming never backfills |

`lae recording …` or Settings changes the mode. A one-off "record this session" never changes it.

**Transcript retention.** Hosts delete old sessions (Claude Code: `cleanupPeriodDays`, 30 by default). The digest flags queued sessions close to that age, and `lae session show` says plainly when a transcript is gone.

### Hook rules

- **Speed:**
  - under 50 ms in folders without `.lae/`;
  - SessionEnd and UserPromptSubmit under 100 ms;
  - SessionStart deadline 1.5 s.

  Windows timings are measured in the Phase 1 Windows spike and confirmed in Phase 4.
- **Never fail the host:** always exit 0, because exit code 2 blocks some events. Errors go to `hook-errors.log`, and timings to `stats.jsonl`.
- **Absolute path:** the command uses the absolute `lae` path resolved at setup.
- **No forcing:** no Stop hook keeps the agent working.
- **When a host doesn't run hooks** (the capability check says so: some IDE or desktop surfaces, an untrusted Codex hook), LAE degrades openly:
  - the instruction block asks the agent to run `lae digest` at the start of a session;
  - catch-up uses `lae session list --pending`, read from the host's session store;
  - the web app shows "Updates reach your agent when you ask it to check LAE".

## 4. Checkpoints are git commits

Every checkpoint is an ordinary **git commit**:
- universal, durable, and visible on GitHub;
- readable by any engineer;
- undone with standard, safe operations.

Host rewind features and hidden snapshot folders are tied to one session or one tool, so LAE doesn't build on them. **LAE makes the commit itself, for reliability. The agent still decides when work is finished** (§8.1).

### `lae checkpoint <LOG-ID>`

1. **What will be saved:** staged changes plus the log entry and any records it touched. If nothing is staged, it lists the changed files and asks the agent to stage the ones that belong to this work (with `git add`, under the host's normal approval).
2. **Refuses unsafe content** and says why in plain words:
   - secret-like files (`.env`, keys, tokens in text);
   - files over `limits.large_file_mb`;
   - ignored files.

   The owner can allow one file once with `lae allow-once <path> --by <person>`; the next checkpoint then commits it and records `LAE-Allowed: <path>`.
3. **Stamp and commit as one operation.** It writes the stamp and requirement `paths`, then commits with a plain subject and the `LAE-Log`, `LAE-Delivers`, `LAE-Checked` and `LAE-Evidence` trailers. If the commit fails (pre-commit hook, signing, identity), the stamp is rolled back and the failure is explained in plain words, with the hook's message summarised. The staged changes are left as they were.
4. **Never pushes.** When `workflow.push: true`, the agent runs `lae push` afterwards. `lae push` checks the remote's visibility again before every push (a repository can be made public later) and refuses to push records to a public remote without the owner's explicit yes.

### Git situations, each handled explicitly

| Situation | Behaviour |
|---|---|
| Git not installed | `lae-init` explains in one line and asks the agent to install it for the owner's system, or stops |
| No `user.name` / `user.email` | `lae-init` asks the owner for a name and email once, and sets them **for this repository only** |
| New project without `.gitignore` | `lae init` proposes one for the detected stack, in its dry run |
| Pre-commit hook or signing fails | Stamp rolled back, reason explained, nothing half-saved |
| Squash merge on a hosting platform | `LAE-Log:` lines are recognised anywhere in the message. If they were dropped, the commit that contains the log file is used and `lae check` warns. |
| The agent used plain `git commit` | Same fallback and warning. The block tells the agent to use `lae checkpoint`. |
| Shared branch (other people commit to `main`) | During adoption, `lae-init` sees more than one author and proposes working on a branch. The baseline checkpoint goes where the owner chooses. |
| Public remote | Before the first checkpoint that would push client quotes or names, `lae-init` checks the remote's visibility through the host CLI (`gh`, if present) or asks. It warns plainly and offers `raw_sources: local` and fewer quotes. |

### Undoing a change: `lae undo <LOG-ID>`

"**Undo this change**" in the web app (on entries that have a checkpoint; never on history entries from before LAE) copies a request asking the agent to run it.

1. **Refuses on uncommitted changes:** "Save or set aside the current work first", with the choice offered to the owner.
2. **Shows what will be undone, in plain words:** the change, the log entries, the files.
3. **Warns about what git can't undo:**
   - data already changed in a database (migrations or scripts that ran);
   - a site already deployed;
   - emails already sent;
   - payments taken.

   These come from a path check (migrations, deployment configuration) and the log entry's release section.
4. **Reverts the code with `git revert`** (never a hard reset), keeps every `.lae/` record, writes a log entry and commits with `LAE-Reverts: LOG-…`.
5. **On a conflict:** `git revert --abort`, so **nothing is changed**. It explains that later work depends on this change and offers two choices:
   - **undo this and everything after** (`--and-later`), which reverts newest first and usually applies cleanly;
   - ask the agent to remove the change by hand, as a new piece of work.
6. **Merge commits** are never reverted automatically; the agent explains and offers a manual undo.

Requirements delivered by undone work show **Undone** (`model.md` §6.2).

### Branches and backup

- `lae checkpoint` commits on the current branch. LAE never switches, merges or deletes branches.
- `lae-init` offers once to connect a private GitHub repository; with `workflow.push: true` the agent then runs `lae push` after each checkpoint. It stays off unless the owner agrees.

## 5. Setting up, moving, upgrading, removing

### One sentence to set up (`UI-CLARITY-REQUIREMENTS.md` §8.2)

```text
Set up LAE for this project from
https://github.com/jamestesting0/like-an-engineer.
Follow the repository instructions and preserve my existing setup.
```

Until a release is published, LAE is a pre-release on the `lae-0.1` branch, and the default branch holds only a README. So the README's copy of the sentence links https://github.com/jamestesting0/like-an-engineer/tree/lae-0.1 and says why in one line.

The README leads with that sentence under **Get started**. Its **For AI agents: setup** section points to `INSTALL.md` and has the agent tell the owner, in one line, that LAE is a pre-release. That one-time bootstrap tells the agent to:
1. check for `uv` and install it with the official installer if missing, explaining it in one line;
2. run `uv tool install git+https://github.com/jamestesting0/like-an-engineer@lae-0.1` (the pre-release branch);
3. run `lae setup --host <current host>`;
4. ask the owner to start a new session (in Codex, also approve the LAE hooks in `/hooks`);
5. run `lae doctor` and the capability check (`lae doctor --host <current host>`). Before the project has LAE they check the install only: the session rows start once `lae-init` has set the project up, so nobody is asked to restart sessions for them.

In the new session, `lae-init` sets up or adopts the project. Any failure stops with a plain explanation.

### What `lae setup` writes, and permissions

The installer follows the pattern of [tum-mcp](https://github.com/jamestesting0/tum-mcp), an existing open-source installer by the same author:
- a dry run;
- backups of every file it changes;
- structural merges;
- receipts with a SHA-256 for each owned file;
- checks before changes: every coding app's skill folders and settings file are checked before any is changed, so a refusal changes nothing (and the dry run reports it).

`--remove` deletes only unmodified owned files and LAE's own entries. Hooks are added and removed one command at a time: a hook someone put inside a group LAE created stays, and the group goes only when it's empty. In a skill folder, files someone added stay; LAE's files from an older version that it no longer ships are LAE's to remove; system files such as `.DS_Store` are no one's. A skill someone edited is never overwritten: setup and update stop and name the folder to move out of the app's skills folder (moved, not renamed: the app would load a renamed copy too). A settings file that isn't valid JSON, or isn't in the app's own format where LAE adds its entries, stops setup and update with a message naming it; uninstall leaves that app as it was, still removes LAE from the other apps, and lists what it removed before the error.

**Permissions.** In default modes, hosts ask before running commands, which would mean a prompt on every `lae` call. `lae setup` offers (and only with the owner's yes) a **narrow allow rule**:
- **covered:** commands that only read, or write `.lae/` records;
- **never covered:** commands that run project code or other commands (`verify`, and `checkpoint`, because a commit runs the project's own pre-commit hooks), that change code or history (`undo`, `allow-once`), that reach the network (`push`, `release`), that change instruction files or the install (`playbook apply`, `init`, `setup`, `migrate`), and `session other`.

Removal takes out only the rules setup inserted; a rule the person had before LAE was installed stays. If LAE's receipt is gone while its hooks are in the file (`~/.lae` deleted, or settings carried from another computer), nothing says which rules came first, so the ones that are exactly LAE's count as LAE's. Receipts from earlier 0.1 builds list every LAE rule, including one the person already had, and can't tell them apart, so uninstall still removes those.

`cli.md` classifies every command, and a documentation test fails if a command is unclassified. Commands whose every flag stays within the records are covered as prefixes (in both the absolute and the bare form of the `lae` path). Commands with a flag that does more (`report --out`, `guide --export`, `doctor --host`, `open --new-token`) are covered only in their exact plain forms, because a prefix rule plus an *ask* rule for the risky flag can be sidestepped by putting another flag first; and flags can't be abbreviated. So nothing in the never-covered group is reachable through a covered command. Statements the agent records with covered commands (answers, confirmations, agreements) carry the person's quoted words and are shown to the owner to check (`model.md` §16); acknowledging one (`ack`) is never covered, so the allow rule can't be used to put words in anyone's mouth.

| Host | Skills | Hooks | Session files | Allow rule | Status |
|---|---|---|---|---|---|
| **Claude Code** | `~/.claude/skills/lae-*/` | `~/.claude/settings.json`: SessionStart (`startup\|resume\|clear\|compact`, `timeout: 10`), UserPromptSubmit, Stop (the plain-words check), PreToolUse on Bash (git by hand), SessionEnd. Plain-text output becomes context. | `~/.claude/projects/<encoded-cwd>/<id>.jsonl`, read directly (D32) | `permissions.allow` entries per subcommand | Run live (Claude Code 2.1.326, Dec 2026): skills, hooks and the allow rule. Project-level `.claude/settings.json` isn't loaded in untrusted folders, which is why `setup` writes the user-level file. |
| **Codex** | `~/.agents/skills/lae-*/` | `~/.codex/hooks.json` (SessionStart, UserPromptSubmit, Stop, SessionEnd `timeout: 3`). Each changed hook needs re-approval in `/hooks`, and `setup` says so. | `~/.codex/sessions/YYYY/MM/DD/rollout-…-<id>.jsonl` (format not stable; version-gated) | The host's command approval rules, if available; otherwise explained | Run live (Codex 0.172, Dec 2026). Its workspace-write sandbox keeps `.git` read-only: LAE then keeps local state in a temporary folder, records still go into `.lae/`, and commands that commit say to re-run with approval. Adding the project's `.git` to `sandbox_workspace_write.writable_roots` (shown by `lae doctor --host codex`) removes those prompts; verified live. |
| **Antigravity** | `~/.gemini/config/skills/lae-*/` (workspace `.agents/skills/` also works) | `~/.gemini/config/hooks.json`: a named `lae` definition whose SessionStart (output as an injected system message) and Stop list their handlers directly, the shape Antigravity's hooks reference gives those events (no matcher, no nested `hooks`). There is no prompt or session-end event: Stop stands in for the end, and the digest carries what's new. | `~/.gemini/antigravity*/brain/<id>/.system_generated/logs/transcript.jsonl` | Explained | Built from Antigravity's hooks reference (antigravity.google/docs/hooks, checked Dec 2026); not run here (not installed) |
| **Cursor** | `~/.cursor/skills/lae-*/` (Cursor also reads `~/.claude/skills`, `~/.codex/skills`, `~/.agents/skills`) | `~/.cursor/hooks.json` (`version: 1`): `sessionStart` and `beforeSubmitPrompt` answer with `additional_context`; `sessionEnd` | The hook's `transcript_path`, kept in the session queue | Explained | Formats checked against the installed `cursor-agent` 2026.11.05; a live run needs the owner's Cursor login |

**`lae doctor` warns about:**
- instruction files that hide the block: a `CLAUDE.md` or `CLAUDE.local.md` here or above (Claude Code then skips `AGENTS.md`), or `AGENTS.override.md` (Codex);
- where Claude Code is connected, a version older than 2.1.277, which reads `AGENTS.md` only when it's imported from `CLAUDE.md`;
- hooks that are missing, a settings file it can't read (not valid JSON, or not in the app's format), and hooks that are installed but not trusted or not firing;
- errors the hooks logged in `hook-errors.log`;
- a skill of the person's own with the same name as one of the project's installed workflows, naming the coding apps that read its folder (the table above) (`workflows.md` §7).

It exits 1 only when something needs fixing (`FIX`, each line saying how). What the owner can't clear by fixing something is a warning (`warn`) that doesn't fail and says how to clear it: an old `hook-errors.log` (`doctor --host` shows whether hooks still fail; deleting the file clears it), and an old Claude Code where the project's `CLAUDE.md` already imports `AGENTS.md` (updating Claude Code clears it). The project's checks apply once it has `.lae/`, so before `lae init` a healthy install passes.

**Capability check** (`lae doctor --host`). A smoke test inside the host itself:
- the skills are listed;
- a SessionStart digest arrived;
- a UserPromptSubmit line arrived;
- a SessionEnd entry was written;
- a harmless `lae status` ran without a prompt (if the allow rule is on);
- once the project has a workflow in use, each one is in the folder this host reads (`workflows.md` §12).

Each row is **pass** (seen working), **not yet** (no evidence either way), **FAIL** (not installed, or seen failing: the hook's latest run logged an error, or the latest session start took over 1.5 s) or **n/a** (an event the host doesn't have, like Antigravity's prompt). The latest run decides, so a row recovers once the hook works again. Each FAIL comes with a fix, and only a FAIL makes the command exit 1. The session rows need a project with LAE: until `lae init`, the hooks record nothing there, so the rows aren't shown.

Results are stored per host and version. A host only counts as **supported** with a passing check (`roadmap.md` Phase 4).

### Windows

Windows is required for 1.0. A Windows spike in Phase 1 proves the risky parts before the harness is built on them:
- paths are stored with `/` and compared case-insensitively where the file system is;
- text hashes are normalised (`model.md` §4), so CRLF checkouts don't turn everything amber;
- the write lock works between the hook, the CLI and the web server;
- the launcher starts the server without a console window;
- an agent running inside WSL opens the app in the Windows browser;
- names in any language get readable folder names (transliterated, or the feature key when that fails);
- hook timings are measured.

### Opening the web app later

- `lae open --launcher` creates a per-project **launcher** in the project folder: `Open LAE.command` on macOS, `Open LAE.bat` on Windows, `open-lae.sh` on Linux. It runs `lae open`, and stays out of git (`.git/info/exclude`) because it holds this computer's paths.
- `lae open` starts or reuses a background server on the project's stable port. If that port is taken by something else, it takes the next free one in a small range and remembers it. It stops after 2 hours idle.
- The token is stored per project and kept in the browser as a cookie after the first sign-in link, so bookmarks keep working.

### A new computer, a fresh clone

Everything in `.lae/` comes with the repository. The owner says "Set up LAE for this project". `lae setup` installs for the new machine, and `lae-init` sees existing records and runs in **reconnect** mode: no adoption, just settings, launcher and doctor. Sessions and evidence output from the old machine aren't available, and the guide says so.

### Upgrading

"Update LAE" → the agent runs `uv tool upgrade like-an-engineer`, then `lae setup` (refreshing skills and hooks) and `lae migrate` if the record format changed (with a backup and a receipt). The digest warns when installed skills are older than the CLI.

### Removing, by one sentence

"Remove LAE from this computer" (or "from this project"):
1. The agent runs `lae setup --remove`, which removes skills, hooks, the allow rule and launchers, and stops the server.
2. Optionally it runs `lae init --remove-block` (the instruction block).
3. It asks whether to delete local state.
4. It reports what's left: the `.lae/` records stay in the project unless the owner asks to delete them, and they remain readable without LAE.

## 6. Reading earlier sessions by ID

A session ID is the normal reference (§8.4). LAE reads the retained session directly, with no export needed; a report the owner supplies is accepted with that attribution.

**Finding a session.** `lae session show <id>` looks in:
1. the queue;
2. Claude Code's store, through the Agent SDK's `get_session_info()`;
3. Codex rollouts, by the ID in the filename;
4. (Phase 4) Cursor and Antigravity pointers.

**Scope.** It reads only sessions whose working folder is this repository or one of its worktrees. `lae session other <id>` reads one session from another folder, only from the same user's local store, and only after the owner confirms. It is a separate command, so it always keeps the host's approval.

**Claude Code.**
- With `claude-agent-sdk` ≥ 0.2.140, it uses `get_session_messages()`, documented as a pure file read. A test with networking disabled confirms that no API call happens.
- Otherwise it uses a minimal parser of `user` and `assistant` lines, tested against fixtures.

**Codex.** A rollout parser gated on `session_meta.cli_version`. If parsing fails, it says "couldn't read this session".

**Condensed output:**
- user messages, final assistant messages, one line per tool call;
- tool output only with `--with-output`;
- a 40,000-character cap that keeps the start and end;
- secrets redacted;
- partial reads stated.

**Never:** resume, fork, rename or delete a session, or copy a raw transcript into `.lae/`.

## 7. Evidence: `lae verify`

`model.md` §10 defines receipts. In short:
- every run writes a tracked receipt (relative `cwd`, redacted command, exit, summary, `HEAD`, and the content hash of each file it tested) and keeps the output locally;
- passing receipts make **Checked · evidence attached**, but only while the tested files are what was committed;
- failing runs are recorded as failures;
- by-hand checks are written as text and show as **Reported**;
- `--recheck --affected` re-runs stored checks after later edits.

The web app shows the plain summary first, with the command, output and code state behind **Evidence**.

## 8. What LAE has accounted for

A record is only as good as what it leaves out, so LAE counts what happened independently of what any agent chose to write down, and lists every gap. `lae coverage` (also in the session digest and the Project guide's **What LAE has covered**) reports, since the commit where LAE's records begin:

| What | Counted from | Accounted for when |
|---|---|---|
| **Conversations** with agents on this computer | The hooks' session queue **and** each host's own session files (Claude Code projects, Codex rollouts), so a host without LAE's hooks, or a session the hooks missed, is still found | A log entry cites it, it's marked recorded or skipped, or its transcript shows no file edits (talk only). One still being written to is "in progress" |
| **Changes** (commits) | git | An LAE command made it (its trailer), or a log entry names it (a commit or an `a..b` range, as history entries do) |
| **Unsaved work** | `git status` | Nothing is changed and unsaved outside `.lae/` |
| **Code** | Tracked files | Each belongs to exactly one part of the map (the most specific glob owns it, `model.md` §11) or to `map.ignore` (project documents such as the README and instruction files belong to no part) |
| **Work** | Checkpoints | Each saved piece of code work delivers a requirement (a tidy-up may not; a request must) |

Each gap is listed with the command that closes it, and the digest asks the agent to catch up at the next handoff. `lae coverage --strict` exits 1 while anything is unaccounted for, for a check before a release or a hand-over. Limits: only this computer's conversations can be found (another computer's are reported there); a session a host has already deleted (Claude Code keeps 30 days by default) is judged from the condensed copy LAE kept when it ended (whether it changed files, what was said); a session with no copy (one cut off before its end, then deleted) is listed as such, for the agent to ask the owner about.

## 9. Archify

Archify (`tt-a1i/archify`, Apache-2.0) turns descriptions and repositories into validated, interactive diagrams. LAE uses it only through **the agent's own Archify skill** when the owner installed it, for:
- shareable system and flow diagrams;
- plan before/after comparisons;
- (later) code-health summaries.

LAE never installs or runs Archify itself: it is Node-based, changes often, and checks for updates over the network. The web app's own map and flows never depend on it.

## 10. What the harness never does

- Orchestrate, block, pause or restart the agent; veto a stop; or add an approval step the owner didn't ask for.
- Call an AI model itself, or send project content anywhere (pushing is the owner's opt-in).
- Rewrite git history, hard-reset, force-push, switch or delete branches, or revert merge commits automatically.
- Edit the owner's existing documents, or write preferences into `AGENTS.md` unasked.
- Treat an agreed spec or approved plan as permission to build or deploy.
- Deploy, or roll back the live site, without the owner's yes for that release.
- Write or rewrite the project's instruction files (`AGENTS.md`, guides) without an approved playbook proposal, apart from factual updates the owner allowed (`playbook.md`).
