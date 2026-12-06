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
**Shape: what the software is made of, by kind.** The top level answers "what is this made of?", the way architects draw a system (the C4 model's containers, arc42's first level): the ways in, what it does, what keeps its records and talks out, and the outside services, read top to bottom. Topics ("Orders", "Players and rankings") sit one level down, inside what it does. Every project gets the same lanes; the boxes are its own. Work it out from the code, not from a guess:
1. `lae map entrypoints` lists the ways in: every command, page, route, job and script, with its file.
2. `lae map imports` lists the project's folders as layers, each below every folder that imports it, with where the entry points are and which outside services each talks to. When the project documents its layers (an architecture doc, import-linter or dependency-cruiser contracts, a layers config), follow them; they win over folder names.
3. Make the top level from the kinds the project has, each part with `--layer`: usually one part per kind, two in a lane when the project keeps two distinct sets (Pages and an API; a Database and a Payment client). Skip a lane the project doesn't have, and never put two kinds in one box because they're small. Sort by file, not by folder: when one folder holds several kinds (route handlers beside the services they call, the models beside the app's startup), its files go to their own lanes; one file never spans two.
   - `entry`, the ways in: "Commands", "Pages", "API", "Command line". Inside it, one part per natural group: a command's first word (`/orders …`), a route's first path segment (`/api/orders/…`), a section of pages, a subcommand; groups of one or two commands may share one part. A group's part holds the files that define its commands and lists them under What people can do here. Jobs that start by themselves stay with the code that holds them.
   - `logic`, what it does: "Features", and inside it the topics (2–8 areas named by what they do for people; a topic of a handful of files is one part, not an area with parts inside). Shared rules and calculations the code keeps apart are their own part beside it ("Rules and calculations"). When the logic lives in the ways in and the records (route handlers and model methods, as small web apps often keep it), leave this lane out rather than draw a thin Features box: the groups of ways in and the Database say what it does.
   - `data`, storage and connections: what keeps the records ("Database", "Saved files") and the project's own code that talks to outside services ("Payment client", "Email sender").
   - `service`: each outside service the project talks to (`--role service`), so the layer is implied.
   - `setup` and `support`, behind the scenes: startup and settings (the file that starts the app and mounts its routes or commands), maintenance scripts; tests, docs, assets and tooling (`--role support`).

   | Project | Ways in | What it does | Storage and connections | Outside |
   |---|---|---|---|---|
   | Chat bot | Commands (one part per group) | Features (by topic) · Rules | Database · Chat helpers | The chat service · A hosted database |
   | Web shop | Pages · API (by route) | Features (orders, payments) | Database · Payment client | Stripe · Email service |
   | Command-line tool | Commands (by subcommand) | Features · Rules | Saved files | Any APIs it calls |
   | Library | Public functions (by module) | Modules by topic | | |
   | Research code | Training and evaluation scripts | Models · Data pipeline | Datasets · Checkpoints | GPU cluster |
4. Inside a part: 2–8 parts, except the ways in, which may hold up to 30 groups (they don't connect to each other). Give a part its own parts when it has more than about 25 source files (pictures, fonts and data files don't count) or several distinct jobs. At most 3 levels.
5. Names of 1–4 words, different from the parts beside them, never a bare "Utils", "Helpers", "Core", "Common" or "Misc".

**Roles** (`--role`):
- `internal` (the default): the project's own code.
- `service`: an outside service the project uses (an email provider, a payment service); `service:` names it. It owns no files; the parts that use it connect to it. It sits at the top, in the bottom lane.
- `planned`: something not built yet.
- `support`: tests, docs, guides, assets, tooling. Drawn quietly, behind the scenes; exempt from the size rule; needs no connections.

**Tests:** one support area at the top, "Tests", with one support part inside it for each area the tests check ("Tests of orders"), and no deeper. When the tests check only one area, "Tests" is a single support part holding the test files (one part inside would add a level that says nothing). A test part may have one connection, `checks`, to the area it checks; it needn't.

**Evidence.** Take the boxes from folders and manifests (packages, apps, services). Take the connections from static imports, calls, URLs and queries: `lae map imports --parts` counts the imports between parts, lists those the map has no connection for, and the connections that run up the lanes. Name the evidence briefly under **How it works** ("imports `store.save_order`"). Never guess a connection.

**Connections** run down the lanes: the ways in use the features, the features use the rules and the storage and connections, and those reach the outside services. One that runs up (the database code calling a feature) is worth a line under Watch out for. Connections are for what a part does: draw one where the part relies on another to do its job (it saves into it, asks it, sends through it). Leave out imports used only for types, and logging, settings and other small helpers. Something most parts rely on (the records, settings, the chat service) is still a connection from each part that does: don't skip it, and don't add more to show it's shared; the app shows it as shared.

**Order.** Create the parts top-down, since a part's parent must exist first: `lae new part "<name>" --layer <layer>` at the top, then `lae new part "<name>" --parent <id> [--role <role>] [--id <id>]`. Then write the pages leaves first, and each parent summarised from its children.

Sentences the owner reads (a part's summary, What it does and What people can do here; a flow's steps; a log entry's summary, What changed and Try it yourself; a health item's risk and fix) use plain words: never a function, module or class name, or an LAE command. Those go under How it works, Technical details, or a flow step's bracketed file aside. Commands people type (`/orders list`), file paths and setting names are fine where the owner uses them; `lae check` counts the sentences that break this.

**Each part page:** frontmatter `id`, `title`, `summary`, `parent`, `role`, `layer` (parts at the top), `paths:` (globs), `depends_on:`; sections **What it does**, **What people can do here**, **How it works**, **Key files**, **Watch out for**.
- `summary`: one plain sentence of at most 100 characters that names no files.
- **What it does:** 2–4 plain sentences on what it does for the people who use the software and what it is responsible for (what it keeps, decides or sends), not how the code is laid out.
- **What people can do here:** every entry point in its code, one per line, in this order: what people use first (commands, pages, routes, CLI commands, and the buttons and forms they open), then jobs that run by themselves (on a timer, when something happens, or when another service calls a webhook), then scripts maintainers run by hand, last. `lae map entrypoints` lists them in these three groups (`group` in `--json`: `command`, `job`, `script`). A line people use puts the command, page or route in backticks, then what it does for people and who can use it: `- `/orders clear <day>` — removes a day's orders (Staff)`. It ends with who can use it, in brackets, capitalised, in at most 3 words, so the page can show it as one chip: (Anyone), (Members), (Staff), (Senior staff), or a short role of the project's own, such as (Customers) or (Players); `lae check` counts lines that don't. A job's line opens with when it runs, in words, then what it does, and names no audience, since nobody uses a job: `- every morning — emails each customer collecting today`, `- when an order is paid — tells the kitchen`; `lae check` warns about a job line with a bracket of who can use it. Its function's name goes under How it works (`send_pickup_reminders` runs at 7), where `lae map entrypoints` looks for it. A maintainer's script opens with the command they type, in backticks, and names no audience either: `- `python scripts/backup.py` — copies the orders to the backup folder`. The page tells the three apart by these openings. Every entry point in the code appears on exactly one page, the page of the part that owns its file. A button or form that opens from a command goes on that command's line, never by its internal id. When the software does something on its own that people notice (it sends them something, changes what they see, or removes something of theirs: welcomes a new member, deletes spam), add a job line for it in words (`- when someone joins — sends a welcome`). Reactions people never notice (keeping a cache fresh, logging, tidying up behind the scenes) go under How it works. `lae check` counts what people run (commands, menus, pages, routes, jobs, scripts), not buttons, reactions or names it can't read. `lae map entrypoints` lists what it finds in common stacks and which no page names yet; read the code for the rest (message or event handlers, other frameworks). Parts with no entry points (shared logic, tests) leave it empty.
- `paths:` every tracked source file sits in exactly one leaf part. `*` and `**` cross folders (`bot/hosting/*` is everything under it); a file name alone (`main.py`) is the file at the top of the project; a name pattern alone (`*.png`) matches in every folder. When two globs match a file, the most specific owns it (an exact path, then the longer fixed start, then more fixed characters), and of two equally specific, the part further inside. An area needs no `paths:` of its own: it covers its parts' files. `lae map coverage` must come back empty, or each file it lists goes into `map.ignore` (generated, vendored, lock files) or is explained to the owner.
- `depends_on:` one entry per part this one reaches, `{id: <part>, label: <what this part does with it>}`: a short verb phrase from this side, such as `saves orders in` or `sends emails through`: at most 5 words with one preposition, or the map shows "uses" on its line. Never "uses", "calls" or "depends on". One connection each way per pair. Write it at the lowest level where it's true; the app rolls connections up to the areas.
- **Key files:** Every code file of the part (by extension, such as `.py`, `.ts`, `.html`, `.sql`, `.sh`, and scripts that start with `#!`) gets one line `- path — what it is responsible for`. Config, data, docs and pictures (`.json`, `.toml`, `.txt`, `.md`, `.png`) may have a line but needn't. A folder line (`- migrations/ — …`) covers a folder of 3 or more code files of one kind that isn't the whole part; a support part (tests, docs, assets) may describe by folder at any breadth. An `__init__.py`-style package file needs a line only if it does something (not when it is empty or only re-exports). `lae map files <part-id>` lists a part's files and which still need a line; `lae map files --undescribed` lists every part's at once. `lae map section <part-id> "Key files" --file <path>` replaces the whole section, so write it with the lines it already has. The owner reads them in the Files tab to see which file does what.
- Keep ids stable: rename the title, never the id by hand (below).

A flow page (how an action moves through the system): frontmatter `id`, `title`, `type: system`, `parts:`; under **Steps**, numbered lines `1. [part-id] what happens`, and indented branches under the step they leave from: `- if <condition> → [part-id] what happens`, `- otherwise → [part-id] what happens`, or a loop, `- if <condition> → back to 2`. 3–12 steps of at most 25 words. Two steps in a row in different parts must match a connection on the map, unless the later step is in a way in: a person acting again (opening the link an email sent them) needs no connection. A recurring job people and agents do is a workflow (`lae-workflows`), not a flow.

Run `lae check` after writing the map, and fix what it says about it (it counts the entry points no page names), then `lae map stamp --all`. Every file having a part is not enough: the map covers the software when every command, page and job is on a page too.

## Reworking the map
To add or rewrite one section of a page, such as a missing **What people can do here** or **Key files** lines for files `lae map files <part-id>` says are undescribed, use `lae map section <part-id> "<Section>" --text "…"` (or `--file <path>` for longer text); it puts a new section in its place. `lae map section --brief "<Section>" …` does the same for the brief.

When the map no longer fits the code (a part grew, two areas merged, a part became an area), or its top level isn't sorted into layers yet (`lae check` says so):
1. Keep ids. Split by adding parts (`lae new part … --parent <id>`) and moving `paths:` to them; a part that becomes an area keeps its id and gives up its `paths:` to its new parts.
   - **Sorting a map into layers.** Read `lae map imports` and `lae map entrypoints`. Create the lanes' parts at the top (`--layer`), and move each existing area under the lane it belongs to by its `parent:` (topic areas under Features). A part that held both commands and the logic behind them gives its command files to the command group's part, with their lines under What people can do here and under Key files; the logic stays. Then redo the connections from `lae map imports --parts`.
2. To change an id, `lae map rename <old-id> <new-id> [--title "<name>"]`: it updates the pages, system flows, features, plans and decisions that name it, and keeps the old id as an alias for the log, so no other part can take that id later. `root`, `files`, `flows` and `part` are never part ids: the map's pages use them. To drop a part, `lae map remove <id>`; it refuses while anything still names it, and says what.
3. Update the flows and features whose steps or parts changed meaning, and the Key files of every part that gained or lost files (`lae map files <part-id>`), then `lae check` and `lae map coverage`.
4. Record it: a log entry (`--type docs-and-tests`) saying what changed on the map and why, `lae map stamp <part-id> …` for the parts whose pages you reviewed against the code (never `--all`, which marks pages nobody read), then `lae checkpoint <LOG-ID>`. It isn't adoption: no `lae adopt done map`.

## Check-up ("how is the project doing?", or offered by the digest after a long gap)
Look at, and report in plain words:
- `lae status`, and requirements that are *Worked before later changes*, *Check now fails* or only *Reported*;
- `lae map status`, `lae playbook status`, `lae workflows status` (workflows edited outside LAE, out of date or not used lately, and index problems);
- old confirmations, decisions with unknown reasons (`lae list decisions --reason unknown`), open health items (`lae list health`);
- dependency age, backups (`workflow.push`, the remote), renewals in **Accounts and costs**;
- unmerged branches holding the owner's statements.

Offer `lae verify --recheck` (it runs the project's checks), and propose system plans for real risks. Never run check-ups on your own schedule.
