# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

Plain HTML, CSS and JavaScript with no build step. The `lae` command-line tool (Python) bundles the web app and serves it locally (`lae open`).

## Users

**Primary:** people who don't know how to code and build software with an AI coding agent (Claude Code, Codex, Cursor, Antigravity), either for themselves or for a client. Both cases matter equally. They talk to their agent in its own chat app and open LAE's web app to see what's going on, answer questions, approve plans and check results.

**Secondary:**
- the **client** a builder works for, who supplies requirements and later agrees to them, usually through the builder;
- **engineers or teammates** who later read the same records.

## Product Purpose

LAE makes an AI coding agent work the way a professional software engineer would on the owner's behalf. The agent:
- finds out what's wanted and tracks it as requirements;
- plans before large changes;
- makes technical decisions and explains them in plain language;
- checks that things work;
- saves checkpoints and keeps a log;
- keeps an up-to-date explanation of how the system works.

Everything is kept as files in the owner's project and shown in plain language. That lets someone who can't read code steer the work and trust the result.

LAE works for new projects and for **existing ones**. When it joins a project late, it learns it from the code, git history, past agent sessions and documents, and explains it in a Project guide.

**Success:** an owner who doesn't code can see what they asked for, what exists, what's in progress, what needs their answer and whether it works, without reading code or terminal output.

## Positioning

LAE works with the coding agent the owner already uses; it doesn't replace it. It adds:
- a working agreement, three hooks and four skills, to manage and understand project records without choosing the engineering method;
- a repo-owned record of requirements, plans, decisions and proof;
- a plain-language companion web app over those records.

Hosted app builders keep this inside their own product. LAE keeps it in plain files the owner controls, readable by any agent and any person.

## Operating Context

- The owner chats with their agent in a terminal or desktop app.
- Records live in a `.lae/` folder in the project's git repository.
- The web app runs on the owner's own machine (127.0.0.1), works offline, and is opened from a per-project launcher.
- Client input arrives as calls, meetings, emails and documents, and becomes client notes with quotes.
- The agent picks up the owner's web-app actions at the start of the next chat session.

## Capabilities and Constraints

- **No accounts or tracking:** no LAE account, server or telemetry.
- **No model calls by LAE:** the owner's agent writes all prose.
- **Language:** English first, with all interface text kept in one place for later translation.
- **The web app is a companion.** The owner can view everything; answer questions; approve plans; agree requirement versions; confirm a feature works or report a problem; add ideas; set preferences. It doesn't send live instructions to a running agent. Its actions wait for the next session ("Waiting for agent").
- **Diagrams:** shareable ones are made through the agent's Archify skill when it's installed. The web app's own map and flows always work without it.

## Brand Commitments

- **Name:** "Like an Engineer". Short form and command: `lae`.
- **Wordmark:** "lae↗ like an engineer.".
- **Visual identity:** inherited from the earlier LAE demo. Warm off-white surfaces, ink for actions and colour only for meaning (see `DESIGN.md`), calm and undecorated. `DESIGN.md` records it.

## Evidence on Hand

- The clickable prototype `docs/design/web-app-prototype.html` uses clearly labelled sample data.
- There are no users, testimonials, benchmarks or published releases yet. None may be invented.

## Product Principles

1. **Plain language first, technical detail on request.** Every record opens with a summary someone who doesn't code understands.
2. **The owner decides what and why; the agent decides how and explains it.** Questions to the owner or client are product questions they can answer.
3. **Nothing is invented.** An unknown reason stays unknown, an unchecked feature says so, an agent's report is never shown as verified, and a client's answer always says how it was given.
4. **Never in the way.** LAE guides and records; the agent stays in charge of the work, and nothing blocks it.
5. **The owner owns everything.** Records are plain files in their project, readable without LAE.

## Accessibility & Inclusion

The target is WCAG 2.2 AA:
- full keyboard use;
- status never shown by colour alone;
- readable at phone width;
- reduced motion respected.

The users aren't technical, so jargon is avoided or explained where it appears. `docs/UI-CLARITY-REQUIREMENTS.md` governs all interface work.
