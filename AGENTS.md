# Project instructions

Start with `docs/README.md`. It explains what Like an Engineer (LAE) is and where each part of the design lives.

## Published and local material

This repository is open source. Put anything not written for a public reader in `local/`: notes, drafts, review reports, screenshots, research dumps, and client or personal material. `local/` is ignored by git. `docs/` holds published specifications only; to publish something from `local/`, rewrite it for a public reader first. Never put secrets or personal data in tracked files, and check `git status` before committing.

## UI clarity

Before changing interface copy, layout, navigation, or the walkthrough, read `docs/UI-CLARITY-REQUIREMENTS.md`: its core rules, the affected-surface sections, and the review requirements.

Remove repetition and decorative complexity without removing useful capabilities. Preserve source attribution, uncertainty, permissions, saved data, graph interaction, and navigation context. Keep labels concise but accurate. Verify the rendered UI, both themes, relevant responsive states, and affected workflows. Report what was actually checked and any remaining limitations; do not claim perfection.
