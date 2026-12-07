# Engineering: how LAE itself is built

## Repository layout

```text
like-an-engineer/
  README.md                 # front page; starts with "For AI agents: setup" → INSTALL.md
  INSTALL.md                # one-time bootstrap the agent follows (harness.md §5)
  AGENTS.md                 # instructions for agents working on this repository
  PRODUCT.md  DESIGN.md     # product and design context for design work
  pyproject.toml            # package like-an-engineer, script `lae`; the only dependency is PyYAML
  docs/                     # published specifications (docs/README.md)
  src/lae/
    cli.py                  # every command in cli.md; imports lazily so hooks start fast
    paths.py  ids.py        # the repository, local state, the write lock; IDs
    records.py  store.py    # Markdown + frontmatter + blocks; loading and creating records
    status.py               # the delivery status table (model.md §6.2)
    verify.py               # receipts, runners, re-checks (model.md §10)
    statements.py           # answer, confirm, ack, pref, rule, learned, versions, inbox (model.md §7, §16)
    gitops.py  work.py      # git plumbing; checkpoints, record commits, undo, releases, push
    merge.py                # the record merger git calls (model.md §18)
    views.py  stats.py      # status, lists, context, trace, impact, reports, guide, digest; lae stats
    check.py                # lae check (model.md §17)
    hooks.py  sessions.py   # SessionStart / UserPromptSubmit / Stop / SessionEnd; transcript readers and condenser
    plain.py                # the Stop hook's plain-words check on each reply
    setup.py  init.py       # host install, receipts, backups, allow rule, doctor; lae init and the block
    adopt.py  mapping.py    # survey, history episodes, adoption progress; map freshness and coverage
    playbook.py  studies.py # the project playbook; studies
    web/       server.py  state.py  actions.py
               static/app.html  app.css     # the page's markup and its one stylesheet
               static/app/core.js  components.js  home.js … actions.js   # its scripts: shared state and text,
                                            # the components every page uses, then one file per area of the app
    skills/    lae-init/  lae-draft/  lae-record/    (SKILL.md + references/)
  tests/       test_*.py (pytest), sample_project.py (a realistic project built the way an agent would),
               browser/ (headless-Chrome checks of every page and every owner action)
  local/       # ignored; never published
```

**One core, several surfaces.** The CLI, the hooks and the web server all call the same functions in `records`, `store`, `statements`, `status`, `work` and `verify`. The web app never writes files any other way, so `lae check` rules hold everywhere.

## Dependencies

| Dependency | Why | Alternative rejected |
|---|---|---|
| Python ≥ 3.11 (stdlib) | Everything else | n/a |
| git (minimum version set by the Phase 1 tests) | Checkpoints, undo, history, freshness | Reimplementing version history |
| PyYAML | Frontmatter that people and agents write by hand needs a real YAML parser | A hand-written subset parser (fails on ordinary hand edits) |
| (none for sessions) | Claude Code and Codex transcripts are read directly from their files, read-only (D32); a format change shows as "couldn't read this session", never as wrong records | The Claude Agent SDK as a required dependency |
| (none in the web app) | The page escapes every value it shows and renders no Markdown or HTML from the records (D31) | Vendored Markdown and sanitiser libraries |

The prompt and session-end hooks use the standard library only; the session-start hook loads the records to build the digest. All three always exit 0, and `lae stats` reports their timings.

## Tests

Every test names the failure it catches. Expected values come from the specification, not the implementation, and a bug fix starts with a test that fails for the reported reason.

| Level | What | Examples of the failure each catches |
|---|---|---|
| **Unit** | ID generation and parsing | Two records get the same ID; malformed IDs are accepted |
| | Frontmatter and block round-trip, quote escaping | Rewriting a record reorders or drops fields; a `"` in a quote breaks parsing |
| | Status decision table (`model.md` §6.2), one case per rule plus the precedence between neighbours | "Evidence attached" without a receipt, or with a receipt whose tree hash doesn't match the commit; a text change that doesn't trigger "Needs re-check"; a check that still counts after a revert, after changes to the requirement's files, or on another branch; routine changes elsewhere turning a requirement amber; a re-check that doesn't restore "still passing" |
| | Statements (`answer`, `confirm`, `pref`, `rule`, `learned`) | A confirmation without the text hash or channel; a client answer without how it was given; a recommendation recorded as a client's answer |
| | Versions: `freeze`, `unfreeze`, `diff`, `show --version` | A frozen version can be edited without `lae check` failing; a withdrawal after the agent acted is accepted |
| | Evidence receipts and `verify --recheck --affected` | A hand-edited receipt accepted; a failing run shown as passing; an absolute path or a secret stored in a receipt; missing local output not reported; a re-check that skips an affected receipt |
| | `checkpoint`, record commits and `allow-once` (temp repositories) | Unstaged or unrelated files committed; a secret, very large or ignored file committed without an allowance; trailers missing or malformed; a stamp left behind when the commit fails (pre-commit hook, signing, no identity); record commits that include code |
| | `undo` (temp repositories) | Runs on a dirty tree; leaves a conflict behind instead of aborting; deletes `.lae/` records; hard-resets; reverts a merge automatically; `--and-later` reverts in the wrong order |
| | Trailer fallback | A squash merge that kept the body is missed; one that dropped trailers isn't found by the log-file fallback, or no warning is shown |
| | `release`, `report` | A release without a tag; internal detail in a client report; a report that merges proof strengths |
| | Proof honesty | `verify -- true`, an unknown runner or zero tests counted as evidence; uncovered check steps shown as checked; a failing re-check not shown as "Check now fails"; an agent-recorded statement without a quote, or not shown for acknowledgement; old confirmations not ageing after project-wide changes |
| | Text normalisation | The same requirement hashing differently with CRLF, NFD or extra spaces |
| | Concurrency (`model.md` §18) | The server and the CLI writing the same file; a record commit disturbing the agent's staged files; a record commit during a merge, rebase or revert; a statement line lost |
| | Merge driver | Two branches adding requirements, answers or confirmations to the same feature conflict, or lose one side |
| | Inbox | A request lost when local state is deleted; a handled request shown as waiting |
| | Studies | A demonstration that can reach the network, the app, its token or the parent page; a study reaching the owner without what its shape needs (`studies.md` §4); adopting one that isn't ready, twice, past an open or mistyped question it depends on, or after it changed; a retried adoption writing a second decision; a docs claim without a deep link or date; an older study failing to load or losing its decision |
| | Playbook | A line someone wrote by hand rewritten; a proposal applied without approval; stale rows not reported; the root file over budget without a warning |
| | Survey and git episodes | Secret-like files missed; episodes split mid-merge or merging unrelated work; sessions from another project counted |
| | Instruction block | Text outside the markers changes |
| | Condenser | A secret survives redaction; the cap cuts the end instead of the middle |
| **Integration** | `lae init` → `new` → `check` → `index` → `status`, in a temp git repo | n/a |
| | Git situations (`harness.md` §4): no git identity, no `.gitignore`, shared branch, public remote | Each handled as specified, or a plain explanation |
| | Two worktrees create records, then merge | Duplicate IDs; lost records |
| | `lae setup` / `--remove` with a temp `HOME` | Host files not byte-identical after removal; a user-edited skill is deleted |
| | Allow rule | A command that runs code, reverts or installs (`verify`, `undo`, `release`, `init`, `migrate`, `setup`, `allow-once`, `session other`) is reachable through an allowed prefix |
| | Hooks with recorded stdin payloads | Not exit 0; over the time budget; writes when paused; a crashed session (started, never ended) not queued; web events not shown on the next prompt, or shown twice |
| | Session readers on sanitised fixtures from real Claude Code and Codex versions | A format change goes unnoticed; a session from another folder is read without `session other` |
| | Web server actions | Missing token (on reads too) or bad origin or Host accepted; a write based on an old revision overwrites newer content; an action that doesn't produce the same file change as its command |
| **Docs** | A doc-lint test over `docs/`, `README.md` and the skills | A `lae` command or flag mentioned anywhere that `cli.md` doesn't define; a command missing from the permissions table; a status label or field name that differs from `model.md`; a broken section reference |
| **Privacy** | A scan of every tracked file and fixture | Secrets, emails, absolute home paths or user names; when `local/denylist.txt` exists (ignored), any private project name it lists |
| **Web app** | Playwright at 320, 390, 768, 1024 and 1440 px, both themes, 200 % zoom | Clipped controls; horizontal page scroll; focus lost after actions; map camera reset on select or theme change; Back not restoring scope; a Needs-you count that differs from the cards shown |
| | The same checks on the two-year profile | A list that renders everything; Home growing with the project; a folded group that loses its state; a deep link to an old record that doesn't open it; overlapping map labels; slow screens |
| **Adoption** (three real existing projects, `adoption.md` §6) | Guide accuracy, labelled facts, reading budget | An invented reason, agreement or passing check; an unlabelled learned fact |
| **Scenarios** (manual, before each release) | Scripted sessions with `claude -p` and `codex exec` in a sandbox repository | The agent skips recording, asks a non-coder a technical question, or claims a check it didn't run. These cost tokens, so they don't run in CI. |
| **Real use** (`real-use-trial.md`) | The developer's agent uses LAE on real projects through every scenario, judged by an owner persona, a grader and the human owner, with independent gates A and B | Anything the tests above missed that makes LAE unhelpful, confusing or unsafe in real work |

**Fixtures** from real sessions and repositories are sanitised before they're committed: paths, names, emails and secrets replaced, and the privacy scan run over them.

**UI changes** also follow `UI-CLARITY-REQUIREMENTS.md` §12:
- review order: meaning, hierarchy, copy, interaction, presentation, regression;
- a coverage matrix with pass, fail, not tested, or not applicable (with the reason);
- before/after evidence kept in `local/reviews/`.

**Quality and CI.**
- GitHub Actions: the test suite on macOS, Linux and Windows with Python 3.13, plus Linux with Python 3.11 (the oldest supported); the browser tests on Linux and Windows; and an install of the package as published.
- Not in CI yet: a linter and a type checker (`ruff` and `basedpyright` are the plan).

## Performance budgets

The target is to assert these in tests with the **two-year profile** from `web-app.md` §12 (about 40 features, 430 requirements, 2,000 log entries, 300 decisions, 130 client notes, 80 parts, 30 flows), and again with a 10× stress profile where only the hook budgets must still hold. **Where it stands:** the hook budgets are checked by `lae doctor --host` on every machine and by tests with set timings. The two-year profile is `tests/two_year.py` (40 features, 450 requirements, 2,000 pieces of work each with its own commit, 50 tagged releases, 300 decisions, 130 client notes, the 79-part map), and `tests/test_scale.py` runs the session-start digest and the web app's state on it, at three times the budget (CI's machines are slower) and with a cap on git runs, so work that grows with the project fails. Measured on it (7 Dec 2026, a developer Mac under load): the digest took 3.9 s, because each requirement scanned every piece of work and each release asked git for its tag; with the entries indexed by requirement, the tags read in one git run and parsed records kept between runs (`<git dir>/lae/records.json`, used only while a record's frontmatter is unchanged), `lae digest` takes 0.53 s, `lae status` 0.34 s and `lae check` 1.7 s, the first two still above their 0.3 s budgets. The web app's state builds in 0.41 s (0.65 s the first time) and is 1.5 MB, two thirds of it the list of work; the first view stays near its 1 s budget. (Keeping the built state between requests was tried and dropped: the page then missed changes outside `.lae/`, and the background build met the agent's git commands.) Sending the lists a page at a time is open work.

| Operation | Budget |
|---|---|
| Hook in a project without `.lae/` | < 50 ms |
| UserPromptSubmit with nothing new | < 50 ms |
| SessionEnd, UserPromptSubmit with events | < 100 ms |
| SessionStart | < 300 ms target. `lae doctor --host` fails only past 1.5 s, the point where the start is broken rather than slow; between the two, the scale tests and `lae stats` show it |
| `lae context`, `lae status` | < 300 ms |
| `lae check` | < 2 s |
| Web app first view | < 1 s |
| Any web-app screen after the first | < 300 ms, with list windows as in `web-app.md` §12 |

Windows timings are measured in the Phase 1 Windows spike and confirmed in Phase 4 before Windows counts as supported.

## Versioning and migrations

- **Package:** SemVer.
- **Record format:** `schema:` in `lae.yaml`. LAE refuses to write a newer schema than it knows, and `lae migrate` (with a backup) handles format changes.
- **Instruction block:** carries its own version in its begin marker.
- **Skills:** carry the package version; the digest warns when installed skills are older than the CLI.

## Security and privacy

- **Network:** no calls, no model calls, no telemetry. Pushing is the owner's opt-in.
- **Web app:**
  - binds to loopback only;
  - every request, reads included, needs a per-project token, and the `Host` header must be the app's own address;
  - the origin is checked;
  - paths are confined to the repository;
  - Markdown is sanitised; uploads are PNG or JPEG only, under the size limit.
- **Permissions:** the optional allow rule covers only commands that read or write `.lae/` records, matched with their flags (`cli.md`, Permissions).
- **Sensitive data:**
  - raw transcripts and evidence output stay in local state;
  - receipts store relative paths and redacted commands;
  - secrets are redacted from condensed sessions, `lae checkpoint` refuses secret-like files, and `lae check` warns about secret-like strings;
  - raw client files stay local by default;
  - a public remote is flagged before records are pushed.
- **Hooks:** never fail the host.
- **Documentation:** the published/local split is explained in `docs/README.md`.
