# Like an Engineer (LAE)

Build software with an AI coding agent as if a professional engineer were doing it, even if you don't code.

LAE adds a working agreement, a few skills and a local web app to the agent you already use (Claude Code, Codex, Cursor or Antigravity). The agent keeps proper records in your project:
- what was asked for and where each request came from;
- the plans you approved;
- the decisions it made and why;
- what it built and how it checked it;
- how the system works.

You see it all in plain language, and you answer questions and approve plans in one place.

## Get started

Open your coding agent in your project's folder and paste:

> Set up LAE for this project from https://github.com/jamestesting0/like-an-engineer/tree/lae-0.1. Follow the repository instructions and preserve my existing setup.

The link goes to the `lae-0.1` branch because the default branch doesn't hold the pre-release yet.

Your agent installs LAE (following [INSTALL.md](INSTALL.md)), then sets up a new project or learns an existing one. `lae open` opens the project's web app.

Or in a terminal (needs git and [uv](https://docs.astral.sh/uv/)):

```sh
uv tool install git+https://github.com/jamestesting0/like-an-engineer@lae-0.1
lae setup     # connect the coding apps installed here (Claude Code, Codex, Cursor, Antigravity)
lae doctor    # check that everything works
```

Then say **"Set up LAE for this project"** in a new chat.

| Manage | |
|---|---|
| `lae update` | Update LAE and refresh your coding apps and the current project |
| `lae uninstall` | Remove LAE from your coding apps (`--program` removes the program too); your records stay |
| `lae skills` · `lae version` | The skills each app uses and whether anyone changed them; the installed version |

Your agent uses six skills: `lae-init` (setting up and learning a project), `lae-draft` (requirements, plans), `lae-record` (work, evidence, decisions, history), `lae-engineer` (keeping the code clean, reliable and maintainable, checked with the project's own tools through `lae quality`), `lae-study` (researching a solution and presenting it so you can decide) and `lae-workflows` (turning a job the project keeps needing into a workflow every coding app follows, once you approve it).

## Status

**Pre-release (0.1).** The `lae` command, the six skills, the hooks and setup for Claude Code, Codex, Cursor and Antigravity, and the local web app are built and tested on Linux, macOS and Windows in CI (status rules, git safety, hooks, setup and removal for each host, the web server's protections, and every page, owner action and map interaction in a real browser). Real Claude Code and Codex sessions have used it on a sample project and on a complex research codebase (the first real-use trial); an independent review of that trial found what has to happen before people who don't code try it ([roadmap](docs/roadmap.md)).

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
