# Upkeep: keeping the code healthy

## A check-up ("is the code healthy?", before a release, every few weeks)
Start with these three commands, exactly as written, before reading any code:

```bash
lae quality    # every formatter, linter, type and architecture check the project has, from its own environment
lae survey     # today's size, tests, CI, history and hotspots (most changed, largest files); adoption's record stays as it was
lae coverage   # anything that happened but isn't accounted for
```

Don't run ruff, mypy, eslint or the like yourself for a check-up: each asks the owner for approval, and runs from the wrong environment. `lae quality` runs them properly and saves the result for the owner's **Code health** page. A tool it reports as "not installed here" is a finding (see below), not a reason to skip it. Then gather the rest and report in plain words with what you recommend:

1. The tests: run them all through `lae verify` (or say which can't run here and why).
2. Dependencies: which are out of date and which have known vulnerabilities (`pip-audit`, `npm audit`, `cargo audit` if available). Is there a lock file? Is there an update bot (Dependabot, Renovate)?
3. The code itself, starting from the hotspots `lae survey` listed: dead code, duplicated logic, old TODOs, tests that fail on and off.
4. Health basics, in the spirit of the OpenSSF Scorecard: tests run automatically on each change (CI), dependencies pinned, a backup off this computer, a way to roll back.
A check that's set up but whose tool isn't installed here: add the project's own development tools to its own environment, never globally (`uv sync --inexact`, `uv pip install -r requirements-dev.txt`, `npm install`; never a plain uv sync or npm ci, which delete whatever the lock file doesn't list). Run the command with `--dry-run` first. If it would remove or replace anything already installed (`npm install` removes packages added by hand; `uv sync --inexact` swaps a hand-installed version for the locked one) or download something large (GPU libraries, browsers), tell the owner what would change and wait for their yes. Then run `lae quality` again.
Say what you examined (encryption settings, unhandled errors, deployment assumptions such as "one process") and what you didn't. Record each real risk, and every item you left under "Problems and follow-ups", as a health item (`lae new health "<risk in plain words>" --level warn|risk --plan "<fix>"`; both are for the owner: what could go wrong for people and what the fix does for them, never module, function or tool names, which go in its detail: `--detail "…"`, or `lae health edit <HEALTH-ID> --risk/--plan/--detail` to change one later; when work fixes one, `lae health set <HEALTH-ID> fixed --log <LOG-ID>` names that work) and propose fixes as a system plan with plain benefits and cost. Don't pad: no findings for things that are fine.

## Setting up the basics a project lacks
Propose, in this order, only what the project needs for its size:
1. Tests for the main flows (what users do most), run automatically on each change: a CI job with a time limit, the language version pinned, read-only permissions.
2. A formatter and a linter, configured once and passing, told to skip `.lae/` (LAE's records); format the whole codebase in one separate change so later diffs stay readable.
3. Type checking where the language has it (Python with mypy or pyright, TypeScript's `tsc`), starting lenient on old code and strict on new.
4. An architecture check once there are parts with a clear direction (`references/architecture.md`).
5. A lock file and an update bot, and a dependency audit.
Each is a small, separate change with its own decision and house rule, so the owner can see what each one bought.

## Updating dependencies
One at a time (or one small related group), reading the changelog for breaking changes, then the full tests and `lae quality`. A major version is a plan. Pin versions in the lock file; record why a version is held back (a decision with its reason), so nobody "fixes" it blindly.

## Choosing a new dependency
Before adding one: is it maintained (recent releases, more than one maintainer), widely used, licensed compatibly, and small for what it does? Could twenty lines of your own code do instead? Record the choice as a decision.

## Cleaning up
Delete dead code and unused dependencies in their own changes, with the tests passing before and after. Don't "improve" code you aren't otherwise changing unless the owner asked for a clean-up: unrelated changes hide the real ones.
