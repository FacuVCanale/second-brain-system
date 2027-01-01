---
type: meta
summary: What a convention is, what shape it has and how a new one gets in.
tags: [brain, conventions]
---
# Conventions

The current rules for how you work, one note per topic (`workflow`, `testing`, `writing`, whatever you need). None of this loads by itself: `~/.claude/CLAUDE.md` lists the notes, and each session opens the one that applies before acting. A new note gets added to that list.

- **A rule takes 1 to 3 lines:** what to do, why in one sentence, and the link to the lesson behind it. No cases, quotes or dates: those go in `Brain/Lessons/`.
- **The agent writes lessons without asking. A new or changed convention needs your yes.**
- `_meta/scripts/check_conventions.py` watches the shape. It runs every time the agent edits one.
