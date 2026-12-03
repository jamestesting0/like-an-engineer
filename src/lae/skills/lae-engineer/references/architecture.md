# Architecture

Good architecture here means: each part has one clear job, parts depend on each other in one direction, and the important rules about that are checked by a tool, not remembered.

## Where code goes
- The map's parts (`lae context`, `.lae/map/parts/`) say what each part does and which files it owns. Put new code in the part whose job it is; if none fits, that's a new part (a decision, and `lae new part "<name>" --parent <id>` with its `paths:`, a one-sentence `summary`, a Key files line `- path — what it is responsible for` for every source file, and a line under What people can do here for each command, page or job it adds). A new entry point in an existing part gets its line on that part's page in the same change; a new setting gets its name in the brief's What it needs to run. A part that grows past about 25 source files or takes on a second job gets parts of its own; the map stays at 3 levels. Keep part ids stable: `lae map rename` changes one everywhere (`lae-record`'s map reference, Reworking the map).
- **Deep modules:** a part or module should hide a lot behind a small interface (Ousterhout, *A Philosophy of Software Design*). Prefer one function that does a whole job over three the caller must combine in the right order.
- **Dependencies point one way:** interface → features → shared services → data and outside services. Lower layers never import higher ones; one feature doesn't reach into another feature's insides, it goes through what that feature offers.
- Configuration comes from the environment or a settings file, not from constants scattered in code (The Twelve-Factor App); secrets come only from the environment or a secret store.

## Make the rules checked (fitness functions)
When the project has at least two parts with a clear direction between them, turn the rule into a check the project runs on every change:
- Python: an `import-linter` contract (`layers`, `forbidden` or `independence`) in `pyproject.toml`, run with `lint-imports`.
- JavaScript/TypeScript: a `dependency-cruiser` rule set (`.dependency-cruiser.js`), run with `depcruise`.
- Go: `internal/` packages; Rust: module privacy.
`lae quality` runs these. Start with the rules the code already follows, so the check passes on day one, then tighten one rule at a time; never introduce a check that fails on the existing code without a plan to fix it. Adding the tool is a change to the project's development setup: propose it with its plain benefit ("this stops a change in one feature from quietly breaking another") and record the decision and the house rule (`lae rule propose`).

## Changing structure
- **Refactor in small steps that keep everything working**, each saved on its own. Before changing code that has no tests, add characterization tests that pin what it does today (Feathers, *Working Effectively with Legacy Code*), and label them as preserving behaviour.
- **Strangler fig:** to replace something big, build the new path beside the old, move callers over one by one, then delete the old. No big-bang rewrites.
- **Chesterton's fence:** before removing something that looks pointless, find out why it's there (history, decisions, tests). If nobody knows, say so and keep a way back.
- **Hyrum's law:** anything observable is depended on. When you change behaviour others can see (an API, a file format, a URL), say what changes and for whom.

## Recording
When correctness depends on how it's deployed (one process, one machine, one time zone), write that on the part's page under "Watch out for" and record it as a decision. A structural choice (a new part, a new dependency direction, a framework, a data store) is a decision with its options and reason (`lae new decision … --why …`), so a future agent doesn't undo it by accident. Update the part's page and `paths:`; a new or changed dependency is a `depends_on` entry `{id: <part>, label: <what this part does with it>}` on the part that starts it, written where the import is, never "uses". Then `lae check` and `lae map stamp <part>`.
