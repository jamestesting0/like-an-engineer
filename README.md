# Like an Engineer (LAE)

Build software with an AI coding agent as if a professional engineer were doing it, even if you don't code.

LAE adds a working agreement, a few skills and a local web app to the agent you already use (Claude Code, Codex, Cursor or Antigravity). The agent keeps proper records in your project:
- what was asked for and where each request came from;
- the plans you approved;
- the decisions it made and why;
- what it built and how it checked it;
- how the system works.

You see it all in plain language, and you answer questions and approve plans in one place.

## Status

**Pre-release (0.1).** The `lae` command, the three skills, the hooks and setup for Claude Code, Codex, Cursor and Antigravity, and the local web app are built and tested (`uv run pytest`: the full status rules, git safety, hooks, setup and removal for each host, the web server's protections, and every page and owner action in a real browser). Real Claude Code and Codex sessions have used it end to end on a sample project; Cursor's formats are checked against its installed agent, and Antigravity's against its documentation. A stand-in comprehension test of the web app (an owner persona, graded against a fixed answer key) passes. Not done yet: a run of the tests on Windows itself (Windows-only paths are tested by simulation, and the CI workflow covers Windows but hasn't run), live Cursor and Antigravity sessions, and the trials with people who don't code ([roadmap](docs/roadmap.md)).

The specification is in [docs/](docs/README.md). The [design prototype](docs/design/web-app-prototype.html) shows the app with a larger sample project.

## For AI agents: setup

If you were asked to set up Like an Engineer, follow [INSTALL.md](INSTALL.md). It's pre-release: tell the person so in one line before you start.

## Trying it

```bash
uv sync
uv run python tests/sample_project.py /tmp/corner-bakery   # a small project, built the way an agent would
cd /tmp/corner-bakery && uv run --project <path-to-this-repo> lae open
```

## Contributing

Read [AGENTS.md](AGENTS.md) and [docs/README.md](docs/README.md) first. UI work follows [docs/UI-CLARITY-REQUIREMENTS.md](docs/UI-CLARITY-REQUIREMENTS.md).
