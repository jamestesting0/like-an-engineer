# Upkeep: keeping the code healthy

## A check-up ("is the code healthy?", before a release, every few weeks)
Gather facts, then report in plain words with what you recommend:
1. `lae quality` first, not the tools one by one: it runs every formatter, linter, type and architecture check the project has from the project's own environment, says which basics aren't set up, and saves the result for the owner's **Code health** page. Your hand-run greps add to it; they don't replace it.
2. The tests: run them all through `lae verify` (or say which can't run here and why).
3. `lae coverage`: anything that happened but isn't accounted for.
4. Dependencies: which are out of date and which have known vulnerabilities (`pip-audit`, `npm audit`, `cargo audit` if available). Is there a lock file? Is there an update bot (Dependabot, Renovate)?
5. The code itself: the largest and most often changed files (`git log --format= --name-only | sort | uniq -c | sort -rn | head`), dead code, duplicated logic, old TODOs, tests that fail on and off.
6. Health basics, in the spirit of the OpenSSF Scorecard: tests run automatically on each change (CI), dependencies pinned, a backup off this computer, a way to roll back.
A check that's set up but whose tool isn't installed here: install the project's own development tools into its own environment (`uv sync --dev`, `uv pip install -r requirements-dev.txt`, `npm ci`), never globally, then run `lae quality` again; a large download (GPU libraries, browsers) needs the owner's yes first.
Say what you examined (encryption settings, unhandled errors, deployment assumptions such as "one process") and what you didn't. Record each real risk, and every item you left under "Problems and follow-ups", as a health item (`lae new health "<risk in plain words>" --level warn|risk --plan "<fix>"`) and propose fixes as a system plan with plain benefits and cost. Don't pad: no findings for things that are fine.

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
