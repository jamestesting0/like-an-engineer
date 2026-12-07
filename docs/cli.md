# `lae` command reference

The owner normally runs nothing here except, once, the setup sentence. Their agent runs these commands; the web app calls the same functions. The CLI does everything that must be exact: IDs, numbering, statuses, freezing, checks, commits, host setup. The agent writes the prose.

Every command:
- prints plain text by default and supports `--json` for structured output;
- returns exit code 0 on success and non-zero on errors (hooks excepted: they always exit 0);
- with `--dry-run` (where it writes), shows what would change without writing;
- explains itself with `--help`; `lae new <kind> --help` names only what that kind of record takes;
- runs in another folder with `-C <folder>` before the command, like git (`lae -C ../shop status`), for a coding app whose shell doesn't keep a `cd`. The allow rule doesn't cover that form (it would let any command through), so it asks each time.

**Conventions.**
- People are named by their slug from `project.md` (`owner`, `dana`), never "you".
- **Statements need their source.** Every command that records what a person said or decided (`--by <person>`: `answer`, `confirm`, `freeze`, `unfreeze`, `stage`, `drop`, `plan-changes`, `reason`, `pref`, `rule`, `learned`, `decision accept`, `study adopt`, `study set-aside` (when a person set it aside), `study read`, `workflows approve`, `workflows decline`, `workflows retire`) takes `--via <channel>`; from chat or a message it also requires `--session <id>` and `--quote "<their words>"`. The web app supplies these itself.
- Channels on the command line are `chat`, `email`, `call`, `message` or `in-person` (`model.md` §4). `app` is recorded only by the web app, when the person clicks themselves; the CLI refuses it, so the agent can't record a click nobody made.
- The **Phase** column says when each command arrives (`roadmap.md`).
- **Permissions** (the last section) classifies every command for the optional allow rule (`harness.md` §5).

## Machine and project setup

| Command | Purpose | Phase |
|---|---|---|
| `lae setup [--host claude-code\|codex\|cursor\|antigravity\|all] [--allow-rule] [--dry-run] [--remove]` | Install or remove LAE's skills, hooks and (only with the owner's yes) the narrow allow rule for a host, with backups and receipts. Without `--host`, refreshes (or removes) the hosts set up before. Refuses a host that isn't installed (`all` skips those). Every app is checked before any is changed: a skill someone edited (never overwritten) or a settings file that isn't valid JSON stops it with nothing changed and a plain message naming the folder or file and what to do; `--dry-run` reports the same refusal, and the files someone added that stay. LAE adds and removes only its own hook commands: a hook someone put in a group LAE created stays. The allow rule exists for Claude Code; the other hosts keep their own approval rules. | 2 |
| `lae update [--local]` | Update LAE (`uv tool upgrade`), then refresh the skills and hooks in every coding app it's connected to and, inside a project, its records format and working agreement, in one step. `--local` refreshes without fetching a new version. Files someone added to a skill folder are kept (it says which, in which app); a skill someone edited is never overwritten: the update leaves every coding app as it was (saying so when it already fetched the new version) and says which folder to move out of the app's skills folder to keep that version | 1 |
| `lae uninstall [--host <host>] [--program]` | Remove LAE from every connected coding app (or one), putting their settings back (or, if someone changed them since, removing only LAE's own hook commands and the rules setup inserted); `--program` also removes the `lae` program. Each project's `.lae/` records stay | 1 |
| `lae skills [list\|show\|diff] [<skill>] [--host <host>]` | The skills each coding app uses and whether anyone changed them; one skill as the app reads it; how a changed copy differs from the shipped one | 1 |
| `lae version` | The installed version, how it was installed, and the coding apps it's connected to | 1 |
| `lae help [all]` · `lae` | The short help a person needs (get started, your project, manage); `all` lists every command | 1 |
| `lae quality [--strict] [--json]` | Run the project's own formatter, linter, type checker, architecture contracts and dependency audit, from its own environment, and report each as passing, finding problems, set up but unavailable here, or not set up (`skills.md` §4). It installs no tools and formatters only check, but the tools run project code the way its tests do: they load its config files and plugins, and `cargo clippy` and `go vet` build it, fetching missing dependencies (cargo also runs build scripts). `--strict` exits 1 unless at least one check ran and everything set up passes ("No checks ran" is not a pass) | 1 |
| `lae doctor [--repo] [--host]` | Check the install against its receipts, the hook entries, the `lae` path, hidden instruction blocks, host versions and the project's `.lae/`. Hooks are checked in each host's own format; a settings file that isn't valid JSON is reported as unreadable. The project checks apply once the project has `.lae/`, including any of the person's own skills that share an installed workflow's name, naming the coding apps that read its folder (from `~/.claude/skills`, Claude Code would use theirs instead). `--host` checks that each workflow in use is where that coding app reads it, and shows each row as pass (seen working), not yet (no evidence yet), FAIL (not installed, or seen failing: the hook's latest run crashed or the latest session start took over 1.5 s), or n/a (an event that host doesn't have), with a `Fix:` line for each FAIL; its session rows start once the project has `.lae/`, and it works outside a project. Exits 1 only when something needs fixing; a warning (an old `hook-errors.log`, an older Claude Code that this project's CLAUDE.md already covers) says how to clear it and doesn't fail. | 2 |
| `lae init [--dry-run] [--remove-block] [--name …] [--summary …] [--owner …]` | Create or repair `.lae/`, `lae.yaml`, the instruction block, a proposed `.gitignore` and the merge-driver registration, then commit what it wrote as an `LAE-Record` commit (never someone's own uncommitted edits to the same files). The block ends with the index of the project's installed workflows, rebuilt from their records each time (none while there are none); `lae update` runs it, so it rebuilds the index too. `--dry-run` lists what it would write and says it would commit it. `--remove-block` removes the block with its index and leaves installed workflows alone. In a clone that already has records it **reconnects** (settings, merge driver, block) instead. | 1 (block: 2) |
| `lae migrate [--dry-run]` | Move records to a newer format version, with a backup and a receipt. Until a second format exists, it only reports "up to date". | 1 |

## Creating records

| Command | Creates | Phase |
|---|---|---|
| `lae new feature "<name>" --key BK [--summary …] [--stage idea]` | `features/<slug>/feature.md` from the template | 1 |
| `lae new source "<title>" --type call\|meeting\|email\|chat\|document\|other` | `sources/SRC-….md` | 1 |
| `lae new plan --feature <slug> --summary "<the change>"` · `lae new plan "<title>" --scope part\|project --key BU` | A feature plan, one per change and titled by it (the earlier one, once approved, stays in its versions; no goals), or a system plan in `plans/<slug>/` | 1 |
| `lae new decision "<the choice>" [--why "<the reason as stated>" \| --reason unknown] [--found] [--source "doc <file>"] [--status proposed\|accepted] [--feature <key>] [--summary …]` | `decisions/DEC-….md`, with the reason in **Why**. `--found` records a choice that was already in the code or docs, not one the agent made (`decided_by: found`, `learned_from: code`; shown as "Found in the code"). `--status proposed` records a choice waiting for the owner's yes: decided by nobody (no `--by` or `--found`) until `lae decision accept` | 1 |
| `lae new log "<title>" --type … [--feature …] [--session <id>] [--date <YYYY-MM-DD>]` | `log/LOG-….md` (`--date`: when the work was done, for an entry written from history; one naming its commits takes the newest one's date); without `--session`, the current session as the session-start hook recorded it, or else the coding app's session file for this project being written; when it can tell neither, it says so | 1 |
| `lae log set <LOG-ID> [--outcome …] [--delivers IDs] [--checked IDs] [--evidence EV-IDs] [--steps IDs] [--decisions IDs] [--parts IDs] [--summary …] [--title …] [--workflow <id>@v<n>]` | Fill in a log entry's fields, and print what it set; unknown IDs are refused, and so is a workflow version that was never approved | 1 |
| `lae new part "<name>" [--parent <id>] [--role internal\|service\|planned\|support] [--id <id>]` · `lae new flow "<name>" [--procedure] [--id <id>]` | Map pages (`map/parts/<id>.md`, `map/flows/<id>.md`), saying what to fill in for the part's role (`model.md` §11). `--parent` must name an existing part, so parts are created top-down; any other `--role` is refused; `--id` sets the id instead of one made from the name. A part's id can't be `root`, `files`, `flows` or `part` (the map's addresses use them) or another part's old id | 1 |
| `lae new learned "<fact>" --type … --origin code\|history\|session\|docs --summary … --plain "<what it means for the owner>"` · `lae new health "<risk>" --level warn\|risk --plan "<fix>"` | A `LEARN-n` or `HEALTH-n` item in `adoption.md` | 2 |
| `lae next <KEY> [--question\|--step\|--goal]` | Prints the next free ID (`BK-7`, `BK-Q3`, `BK-S4`, `BU-G2`) | 1 |

## Recording what people say (`model.md` §16)

The agent uses these whenever the owner or client answers, confirms, reports a problem or states a preference in chat, so the record looks exactly as if it had been done in the web app. Each makes a small `LAE-Record` commit (`model.md` §10).

| Command | Records | Phase |
|---|---|---|
| `lae answer <Q-ID> "<answer>" --by <person> --via <channel> [--for <person>]` | A question's answer. `--for` when the owner answers on the client's behalf. | 1 |
| `lae answer <Q-ID> --assumed` · `--keep-open` | "Go with your recommendation" (recorded as an agent assumption) · deliberately unresolved | 1 |
| `lae confirm <REQ> works\|problem ["<note>"] --by <person> --via <channel> --on <place> [--session <id> --quote "<words>"] [--image <file>] [--local]` | A confirmation by the owner or a client, stamped with the requirement's current text hash and where it was tried. Recorded from chat or a message: `--session` and `--quote` are required. `--image` stores a screenshot in `attachments/` (`--local`: in local state instead). | 1 |
| `lae confirm <REQ> --retract <time> --why "<why>" --by <person> --via <channel> …` | Take back a confirmation that was wrong; it stays in the history, marked retracted. A retraction is a statement too, so it needs its source. | 1 |
| `lae ack <ST-ID> --by owner --via chat --session <id> --quote "<their words>"` | The owner confirms, in a later chat, a statement the agent recorded for them (`lae list statements` shows the waiting ones). Never valid from the session that recorded the statement, and never covered by the allow rule; the web app's **Right** button does the same. | 1 |
| `lae stage <KEY> <stage>` · `lae drop <ID> "<why>"` | Move a feature to another stage (idea, paused…) · drop a requirement or a feature | 1 |
| `lae plan-changes <KEY> "<text>" --by <person>` · `lae reason <DEC> "<text>" --by <person>` | Ask for changes to a plan · give a decision's reason (as the web app does) | 1 |
| `lae decision accept <DEC-ID> --by <person> --via <channel> [--session <id> --quote "<words>"]` | A person's yes to a decision the agent proposed: it becomes accepted, decided by them. Only the owner, or someone `project.md` lists with `approves: [decisions]`; never `--by agent`: the agent proposes, the owner accepts. Disputing it makes it proposed again | 2 |
| `lae pref add "<text>" --by <person> --via <channel>` · `lae pref adopt\|retire <PREF-ID> --by <person>` | A standing preference in `project.md`, or adopting a proposed one, or retiring one | 1 |
| `lae pref propose "<text>" --source "<where>"` · `lae rule propose "<rule>" --source "code <file>" [--seen-in <files>] --plain "<what it means for the owner>"` | A preference or house rule the agent noticed; it stays `proposed` until a person adopts it | 1 |
| `lae rule adopt\|retire <RULE-ID> --by <person>` · `lae rule must <REQ\|DEC> --by <person>` | Adopting or retiring a proposed house rule · marking a requirement or decision as must never break (`playbook.md`) | 1 |
| `lae learned right\|corrected\|adopted\|rejected\|open <LEARN-ID> ["<note>"] --by <person>` · `lae health set <HEALTH-ID> open\|planned\|fixed\|accepted-risk [--log <LOG-ID> \| --evidence <EV-ID>]` · `lae health edit <HEALTH-ID> [--risk …] [--plan …] [--detail …]` | The owner's review of something LAE learned (`open` returns the item to review) · the state of a health finding (`fixed` names the work that fixed it; neither command makes its own commit: the work's checkpoint saves it) · what it says: the risk and plan for the owner, the detail for code names | 2 |

## Agreement and versions

| Command | Purpose | Phase |
|---|---|---|
| `lae freeze <KEY> spec\|plan [--only <IDs>] --by <person> --via <channel>` · `lae freeze <flow> flow --by <person> --via <channel>` | Freeze the agreed spec, approved plan or approved flow as a numbered version. A spec agrees its draft requirements, or only those `--only` names, never ones adoption wrote about existing work; an approved plan agrees the requirements its steps cover, and an answered question the ones it `affects`. Only the owner, or someone `project.md` lists with `approves: [requirements]`, `[plans]` or `[flows]`, agrees or approves; anyone else is refused, with nothing changed | 1 |
| `lae unfreeze <KEY\|flow> spec\|plan\|flow v<N> --by <person>` | Withdraw an agreement or approval the agent hasn't acted on yet, with the same rule for who may. The file stays, marked withdrawn (`model.md` §7.1). | 1 |
| `lae diff <KEY> spec\|plan [vA] [vB]` · `lae diff <flow> flow …` | What changed between versions or since the last one, in plain terms | 1 |
| `lae show <KEY> --version <N>` | Any agreed version, as it was frozen | 1 |
| `lae export <KEY> --for-client [--version <N>] [--out file.html]` | A standalone page of the feature's requirements, check steps and open questions, for a client to review | 1 |

## Reading and status

| Command | Purpose | Phase |
|---|---|---|
| `lae status [--feature <slug>]` | Plain-language status: what's live, being built, working, waiting for whom | 1 |
| `lae list <features\|requirements\|questions\|plans\|decisions\|log\|sources\|prefs\|rules\|learned\|health\|studies\|inbox\|parts\|flows\|evidence\|statements> [filters]` | Filters include `--feature`, `--status`, `--agreement`, `--for <person>`, `--reason unknown,agent-draft`, `--since <date>`. `--sample <n> --seed <s>` picks a reproducible random sample, for audits. | 1 |
| `lae show <ID\|feature-slug> [--agreed]` | One record; `--agreed` shows the latest frozen spec with any changes since | 1 |
| `lae search "<text>"` | Search everything | 1 |
| `lae context <path\|part\|ID\|text> [--max-chars N]` | A bounded bundle for the agent. A feature key or folder name, a requirement or question ID, or a part's id is resolved exactly first; other text matches whole words, best matches first, a few of each kind with how many more: the relevant map pages and their freshness, requirements implemented there, accepted decisions, preferences and house rules, recent log entries, active plans, the workflows for that job (and whether to use them only when asked), and studies whose question, feature or requirements match | 1 |
| `lae trace <ID>` · `lae impact <ID>` | Where a requirement came from and what it touches · what needs revisiting if it changes (`model.md` §14) | 1 |
| `lae questions [--for <person>] [--as-message]` | Open questions; `--as-message` formats them as a message ready to send: plain to the owner, with a greeting to anyone else, and every question offers keeping it open | 1 |
| `lae ask <Q-ID>… [--via chat\|email\|call\|message\|in-person]` | Mark questions as asked now: stamps `asked: <time> <via>`, so nobody writes the time by hand | 1 |
| `lae report [--for-client] [--since <date>\|--since-last] [--out file.html]` · `lae report --sent --to <person> --via <channel>` | A progress report: what's done and how strongly it was checked, what's being built, what needs the reader's answer, what's live. `--for-client` leaves out internal detail; `--since-last` covers what changed since the last report sent, and `--since <date>` since the last one sent by that date. `--sent` keeps the report as sent in `reports/`, with each requirement's status then (`model.md` §10). | 1 |
| `lae stats [--since <date>]` | The measures in `product.md` §4 that LAE can count: sessions recorded or missed, proof strength of working requirements, questions by audience, hook timings | 2 |

## Work: checks, checkpoints, releases

| Command | Purpose | Phase |
|---|---|---|
| `lae verify --covers <ID> [--steps 1,2,4] [--on <place>] … -- <command>` | Run a check, write a tracked evidence receipt (which check steps it covers, where it ran, the content of the files it tested) and keep the output locally (`model.md` §10). Only a recognised test runner that ran at least one test gives evidence. Exits 1 when the check fails. A passing run joins the one open log entry for that feature (its `evidence`, and the covered requirements in `checked`). | 1 |
| `lae verify --recheck [--affected] [--allow-any]` | Re-run stored checks that aren't superseded: all of them, or only those whose requirements' files, or project-wide files (`staleness.global_paths`), changed since. Prints the commands first and runs only recognised test runners unless `--allow-any`. Exits 1 when a re-run fails. | 1 |
| `lae checkpoint <LOG-ID> [--adopt] [--no-commit]` | Stamp the log entry and commit the staged code plus the record as one operation, with `LAE-` trailers. Refuses secret-like, very large and ignored files. Pushes only when `workflow.push: true`. `--no-commit` stamps only (for `workflow.checkpoints: off`). New work (`type: feature`) must name what it `delivers`. Run again on an entry whose work is already saved, it makes a record commit instead of a second checkpoint. (`harness.md` §4) | 1 |
| `lae receipt lost <EV-ID> --why "<what happened>"` | Record that a test run's receipt is gone for good (never committed, removed outside the work), with what happened. `lae check` then lists it as lost instead of reporting an error. | 1 |
| `lae allow-once <path> --by <person>` | Let the next checkpoint include one refused file; the commit records `LAE-Allowed: <path>` | 1 |
| `lae checkpoint list` | Checkpoints (commits with an `LAE-Log` trailer), newest first | 1 |
| `lae undo <LOG-ID> [--and-later] [--dry-run]` | Undo a checkpoint's code with `git revert`, keeping all records. Refuses on uncommitted changes, aborts cleanly on a conflict, warns about data, deployments and messages git can't undo (`harness.md` §4). Undoing an "Undid: …" entry puts the work back ("Put back: …"), and its status follows | 1 |
| `lae release <version> --place <place> [--verified-by <EV-ID>] [--log <LOG-ID>]` | Record that a version went live in a place: a `release` log entry and an annotated tag. With a receipt from a check against the place it's **Live (checked)**; otherwise **Reported live**. LAE doesn't deploy; it records what the agent deployed. | 1 |
| `lae push` | Push checkpoints to the backup remote, checking its visibility first every time (`harness.md` §4) | 1 |
| `lae incident new "<what happened>" --by <person> --via <channel> --on <place>` | Start an incident entry (`model.md` §10), from the owner's report or the agent's own finding | 1 |

## Adopting an existing project (`adoption.md`)

| Command | Purpose | Phase |
|---|---|---|
| `lae survey` | Inventory without a model: languages, frameworks, entry points, tests, CI, docs, git span and hot areas (busiest folders, most-changed and largest code files), past sessions from before LAE joined and their size, secret-like files (committed, or not saved in git yet) and very large files. Files not committed yet count, except those in a folder of installed packages or caches the `.gitignore` doesn't name (a virtual environment, `node_modules`, `__pycache__` and the like), which it leaves out and counts. What LAE wrote doesn't: `.lae/`, its record commits (the setup commit among them), the setup conversation, and an `AGENTS.md`, `CLAUDE.md`, `.gitignore` or `.gitattributes` holding nothing but what `lae init` put there. So a new project says there's nothing to adopt, while a folder of uncommitted code doesn't. Writes `survey.json` until adoption is finished; after that (in a check-up, say) it only prints, so the Project guide keeps what adoption read. `--environment` prints only what the project needs to run, for the brief: dependency, runtime, container and CI files, the runtime versions they name, the main libraries, every setting read from the environment by name with where (code and `.env` examples; never a value), and the outside services the libraries and names point to; it writes nothing. | 1 |
| `lae coverage [--strict] [--json]` | What LAE has accounted for since it joined: conversations on this computer (from the hooks and the hosts' own session files), commits, unsaved work, files on the map, code work tied to requirements; every gap with the command that closes it (`harness.md` §8). `--strict` exits 1 while anything is unaccounted for | 1 |
| `lae history git [--since <date>] [--episodes <n>]` · `lae history outside` | Git history grouped into a readable number of episodes (one per 15 commits by default, at most 40), split at release tags first, then merges, then the longest quiet gaps · commits on this branch made outside LAE, not yet written up | 1 |
| `lae adopt plan\|status\|next\|done <step>` | The adoption plan (Quick, Standard or Deep, with reading estimates), progress against it, the next step, and marking a step finished (refused while `lae check` finds errors in the records that step writes, which it lists). Progress and the reading tally are kept in `adoption.json`, so adoption resumes where it stopped. | 2 |
| `lae guide [--export <file.md\|file.html>]` | The Project guide built from the records; `--export` writes it as a file to hand to someone | 2 |

## Sessions, recording and hooks

| Command | Purpose | Phase |
|---|---|---|
| `lae recording assisted\|on-request\|pause\|resume` | Change the standing recording mode. Pause keeps existing records; resume never backfills. | 2 |
| `lae session current` | The session this command runs in, as `--session` takes it (`<host>:<id>`), from the hooks or the session file being written | 2 |
| `lae session list [--pending]` · `show <id> [--condensed] [--with-output]` · `mark <id> recorded\|skipped [--records …]` | Earlier sessions of this project, read-only (`harness.md` §6) | 2 |
| `lae session other <id>` | Read one session from another folder, after the owner confirms | 2 |
| `lae digest` | Print what the SessionStart hook would show; also the fallback when a host doesn't run hooks | 2 |
| `lae hook session-start\|prompt\|session-end --host <host>` | Internal; called by the hooks | 2 |

## Map

| Command | Purpose | Phase |
|---|---|---|
| `lae map status` | Which pages may be out of date | 2 |
| `lae map coverage` | Files that belong to no part | 2 |
| `lae map entrypoints` | What people can run, found in the code (slash and text commands with their groups and subcommands, context menus, routes and pages, command-line commands and scripts, scheduled jobs, package scripts, in common Python and JavaScript stacks), each with its file and line (a route at its full address, with the prefix a Flask blueprint or an Express router is mounted under), the part that owns it, its group (what people use, a job that runs by itself, or a script maintainers run by hand: the order a page lists them in), and whether that part's page names it under What people can do here (a page naming another part's command doesn't count). Buttons and forms are counted per file with the commands they go with; the software's reactions to events, and names read from something LAE can't resolve, are listed apart and not counted. `--json` for the list. A floor, not the whole truth | 2 |
| `lae map files <part-id>` · `lae map files --undescribed` | A part's files, each with the Key files line that describes it (its own or its folder's), or that it is an undescribed code file, not code (config, data, docs, pictures: a line is optional), or a package file that only re-exports · every part with undescribed code files, and those files, in one list; `--json` too | 2 |
| `lae map section <part-id> "<Section>" (--text "…" \| --file <path>)` · `lae map section --brief "<Section>" …` | Create or replace one section of a part's page, or of the project brief, in its place in the template; it says whether it added the section or replaced it, with the line counts before and after | 2 |
| `lae map stamp <id> [<id> …]` · `lae map stamp --all` | Mark the pages you reviewed against the current code as reviewed (`--all` only after reviewing every page) | 2 |
| `lae map rename <old-id> <new-id> [--title "<name>"]` | Give a part a new id: renames its page and updates every live record that names it (parts' `parent` and `depends_on`, system flows' `parts:` and step tags, features and their requirements, plans, decisions); a procedure's tags name people and tools and stay as they are; log entries keep the old id, which the part keeps in `aliases:`; approved versions don't change. The new id can't be `root`, `files`, `flows`, `part` or another part's old id | 2 |
| `lae map remove <id>` | Delete a part's page; refused while any live record names it, listing them | 2 |

## Maintenance

| Command | Purpose | Phase |
|---|---|---|
| `lae check [--fix] [--all]` | Validate everything (`model.md` §17), including the map's shape, connections, files and flows (`model.md` §11), records git would ignore, recorded quotes missing from their session's transcript, study demonstrations that aren't self-contained, links between studies, the records they cite and their decisions, and every workflow against `lae workflows check` (for a workflow whose draft is still the installed version, as warnings) with its approved versions unchanged `--all` shows every finding of a kind, not the first few; `--json` gives the errors and warnings with every owner-text finding (`ownerText`: where, the names, the line) and every entry line missing who can use it (`whoMissing`). | 1 |
| `lae private export <folder>` | Copy the private material that exists only on this computer (client originals, condensed sessions, evidence output) to a folder the owner chooses, such as their own cloud drive | 2 |
| `lae private import <folder>` | On a new computer, after cloning the project, take that copy back; files this computer already has are kept | 2 |
| `lae merge-driver %O %A %B` | Internal; git calls it to merge `.lae/` records block by block (`model.md` §18) | 1 |
| `lae index` | Rebuild the local index | 1 |

## Web app

| Command | Purpose | Phase |
|---|---|---|
| `lae open [<route>] [--no-browser] [--new-token] [--launcher] [--stop]` | Open the web app at the project's stable local address, starting the background server if needed (it stops after 2 hours idle). The browser signs in through a one-time link that sets the project's cookie; `--no-browser` prints that link instead. `--launcher` creates a double-click file in the project folder (kept out of git, since it holds this computer's paths). `--stop` stops the server; `--new-token` signs out every browser. | 3 |
| `lae inbox list\|done <id>` | Requests from the owner the agent hasn't handled yet ("Waiting for agent"), kept as tracked files (`model.md` §18) | 1 |

## Studies (`studies.md`)

All of these are in the **Write records** group: the allow rule covers them, and each statement recorded for a person is shown to the owner to check.

| Command | Purpose | Phase |
|---|---|---|
| `lae new study "<question>" --size light\|standard\|deep [--shape choice\|explain\|method\|rewrite] [--feature <slug>]` | Start a study (`model.md` §20); the shape decides which sections it starts with | 2 |
| `lae study ready <id>` | Check it against the rules for its shape (`studies.md` §4), listing everything to fix and the warnings (long sentences, hedging words, an option named in more than 8 words), and put it in front of the owner | 2 |
| `lae study adopt <id> [--option <O-ID>] --by <person> --via <channel> [--session <id> --quote "<words>"]` | Record that a person adopted an option of a ready choice study (the recommended one by default; any option not ruled out): writes the decision titled as the option and links both ways. Refused while a question it depends on is open, mistyped, or answered since the last `ready`, and for a deep study while a price or version in it was checked more than 30 days ago. Once only; run again after an interruption, it finishes the same decision | 2 |
| `lae study set-aside <id> --why "<…>" [--decision keep\|withdraw] [--by <person> --via <channel> …]` | Set it aside with the reason. An adopted study needs `--decision` and who said so; `withdraw` withdraws the decision and flags the plans that cite it (without touching what was approved), each with an inbox item giving the reason | 2 |
| `lae study read <id> --by <person> --via <channel> [--session <id> --quote "<words>"]` | Record that a person read an explain study | 2 |
| `lae study ask <id> "<question>" --step <n> --by <person>` · `lae study answer <id> <n> "<answer>"` | A question on a step (only who asked is recorded: it isn't a statement to check), and the agent's answer | 2 |

## Workflows (`workflows.md`)

| Command | Purpose | Phase |
|---|---|---|
| `lae workflows [list] [--json]` | The project's workflows by status (waiting for the owner, in use, not in use yet, documented procedures, retired, declined), each listed once (one in use with a new version waiting says so under *In use*), with who's involved, its recorded uses, *Only when you ask*, and *Not tried here yet* when no run of it has worked here; then the project's other skills by path, scope (project or personal) and origin (hand-written, app-made, package-managed), never LAE's own six, wherever they are installed | 2 |
| `lae workflows candidates [--json] [--forget]` | Jobs that recur in this project's history (owner requests with the steps that followed, routines re-derived across sessions, repeated corrections, files that change together, check commands run before saving), each with a `job-…` key that is the same on every run and pointers (session and line, commit), never the owner's words: a routine or check is named by its command's shape and files by their names, while requests and corrections show only the steps that followed and their pointers; marks what the instructions, a skill or a workflow already cover, and leaves out what the owner declined until there is clearly new evidence. Reads only this project's sessions on this computer, only while recording was on, only as far back as adoption read, and leaves out skipped, cut-off, running and unclearly-authored sessions. Below 10 sessions with commands, 30 owner messages and 50 commits it says *not enough history yet*. The report stays in local state and is deleted once 90 days old (checked whenever LAE reads or writes it, and by `lae workflows` and `lae workflows status`); `--forget` deletes it at once | 2 |
| `lae workflows new "<the job>" --when "<…>" [--skill <name>] [--on-request] [--from <LOG-IDs,job-keys>] [--from-flow <id>] [--asked]` | Start a workflow: `workflows/<id>/workflow.md` and `SKILL.md`, ready to write (`--on-request` adds `disable-model-invocation: true`; `--from-flow` starts the steps from a documented procedure, which stays as it is). `--asked` records that the owner asked for it, the only case its page says *Requested by you · not tried here yet*. A `job-…` key the owner declined is refused until the history report shows clearly new evidence, unless `--asked`; so is a workflow learned from one of the same runs as a declined workflow, or whose title names the same job. For a correction job it keeps every key the job has had (`aliases`), so the job stays this workflow's when its earliest correction can no longer be read | 2 |
| `lae workflows check <id>` | Every rule in `workflows.md` §3: name and collisions (LAE's skills, built-in commands, other workflows, every skill in the project's and the person's skill folders, no `claude` or `anthropic`), description shape and length (no paths, angle brackets, examples or step summary), only `name`, `description`, `metadata` and the on-request switch, no command injection (`` !`…` `` or a ```` ```! ```` block), only the two files, size, the sections, commands and paths that exist, test commands started the way the passing receipts of the runs in `evidence` started them (a warning naming the command that worked), nothing private or copied, and the two files' steps, stop points, consequential steps (written as code or in a sentence; only an explicit warning doesn't count: a sentence or list item starting with Never, Don't, Do not or Avoid, or a Careful: or Warning: lead, and anything under Watch out for or When not to use this) and loops agreeing. Exits 1 on errors | 2 |
| `lae workflows propose <id> [--asked]` | Check it and put it in front of the owner (at most three wait at a time); remembers the fingerprints of what was proposed. A workflow the owner didn't ask for is refused until a run it cites (or a recorded use) worked here, or its history-report job had a run checked (`workflows.md` §2). A workflow the owner declined is refused unless they asked for it again (`--asked`) or the history report shows clearly new evidence for its job | 2 |
| `lae workflows approve <id> --by <person> --via <channel> [--session … --quote …]` | The owner's yes: refused if either file changed since it was proposed, or (from the web app) since the page showed it, or on another checkout, branch or commit. Freezes both files as `versions/v<n>/`, installs the two copies (and Codex's policy file for an on-request workflow), writes the index line, and commits only that with an `LAE-Workflow: <id>@v<n>` trailer, leaving unsaved edits to `AGENTS.md` or `CLAUDE.md` unsaved; a `CLAUDE.md` that is a link stays one. Refuses a linked or git-ignored skill folder, one holding files LAE didn't write, a file where the folder belongs, and a locked git index. Every check and write that can fail comes before the branch moves; if any step fails, everything written is put back and the branch stays where it was. Recorded in the statement register | 2 |
| `lae workflows decline <id> --by <person> --via <channel> …` · `lae workflows not-now <id>` | The owner's no (a new workflow closes; a waiting change goes back to the version in use). A new workflow's jobs stay out of the history report until there is clearly new evidence: its `job-…` keys and, for an offer, the job it is about among the requests and routines in the sessions of the runs it cites (the one its title names, or the one with what is distinctive about its commands and files; never the test-and-push steps every job shares), each with its evidence read fresh · set a waiting workflow aside | 2 |
| `lae workflows retire <id> --why "<…>" --by <person> --via <channel> …` | Remove the installed copies and the index line (committed like an approval); keep the record, its versions and the reason | 2 |
| `lae workflows status [--json]` | Per workflow in use: changed outside LAE (never overwritten), copies or the policy file differing from what was approved, may be out of date (a command or path gone, a file it names changed a lot), no recorded use in 90 days, undone or corrected runs; then missing or stale index lines, very long or overlapping descriptions and their combined size | 2 |
| `lae workflows take-edit <id>` | Make an edit someone made to an installed copy the draft of the next version. Refused while the draft has changes of its own that aren't installed, so they're never replaced | 2 |
| `lae workflows adopt <folder>` | Make one of the project's other skills (hand-written or app-made) a workflow draft from its existing text; a package-managed one is refused: adapt it as a separately named workflow | 2 |

## Project playbook (`playbook.md`)

| Command | Purpose | Phase |
|---|---|---|
| `lae playbook status` | Stale rows, rules not yet in the playbook, lessons waiting, size against the budget | 2 |
| `lae playbook draft` | Write a proposed first version, or proposed changes, from the records | 2 |
| `lae playbook approve <id>` · `apply <id>` · `reject <id> "<why>"` | Record the owner's yes (`--by`, `--via`, `--session`, `--quote`, kept as a statement the owner checks) · apply an approved proposal (writes the files and commits) · decline it | 2 |
| `lae playbook check` | Run the playbook's enforced checks through `lae verify` | 2 |

## Permissions

The optional allow rule (`harness.md` §5) covers only the first two groups. Commands whose flags all stay within the records are covered with any flags. `report`, `guide`, `doctor` and `open` have a flag that writes elsewhere or changes access, so they're covered only in their plain forms (`report [--for-client] [--since-last]`, `guide`, `doctor [--repo]`, `open [--no-browser]`): a prefix rule can't exclude a flag placed later. Flags can't be abbreviated. A documentation test fails if a command is missing from this table.

| Group | Commands | Allow rule |
|---|---|---|
| **Read** | `status`, `list`, `show`, `search`, `context`, `trace`, `impact`, `questions`, `report` (plain forms only), `guide` (plain form only), `stats`, `digest`, `diff`, `check` (without `--fix`), `doctor` (plain forms only), `map status`, `map coverage`, `map files`, `map entrypoints`, `session list`, `session show`, `session current`, `history`, `coverage`, `skills`, `version`, `help`, `survey`, `adopt status`, `adopt plan`, `playbook status`, `inbox list`, `checkpoint list`, `workflows` (plain or `--json`), `workflows list`, `workflows status`, `workflows check`, `workflows candidates` (its report stays in local state) | Covered |
| **Write records** | `new`, `ask`, `log set`, `study` (`ready`, `adopt`, `set-aside`, `read`, `ask`, `answer`), `next`, `answer`, `confirm`, `stage`, `drop`, `plan-changes`, `reason`, `decision accept`, `pref`, `rule`, `learned`, `health set`, `freeze`, `unfreeze`, `map stamp`, `session mark`, `adopt next`, `adopt done`, `inbox done`, `recording`, `index`, `check --fix`, `incident new`, `playbook draft`, `playbook reject`, `open` (plain forms only), `workflows new`, `workflows propose`, `workflows decline`, `workflows not-now`, `workflows take-edit`, `workflows adopt` | Covered. Every statement the agent records for a person is shown to the owner to check (`model.md` §16). |
| **Runs project code or other commands** | `verify`, `quality`, `checkpoint` (runs the project's pre-commit hooks), `playbook check`, `doctor --host` | Never |
| **Changes code or history, or uses the network** | `undo`, `allow-once`, `push`, `release` | Never |
| **Changes the install or the instruction files, or writes outside `.lae/`** | `setup`, `update`, `uninstall`, `init`, `migrate`, `playbook approve`, `playbook apply`, `private export`, `open --new-token`, `export`, `report --out`, `report --sent`, `guide --export`, `workflows approve`, `workflows retire` (they change files every coding app reads) | Never |
| **Confirms a statement for the owner** | `ack` | Never |
| **Settles missing evidence** | `receipt lost` (it stops `lae check` reporting a lost receipt as an error, so the owner sees the request) | Never |
| **Reads another project** | `session other` | Never |
| **Internal** | `hook`, `merge-driver` | Run by the host or by git, not by the agent |
