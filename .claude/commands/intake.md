---
description: Processes what is new in every source and sends it to the vault or the planner
argument-hint: "[one source, if you want only that one]"
---

Load and follow `.claude/skills/intake/SKILL.md`. Requested scope: $ARGUMENTS (empty = every source; if it names one, `gather --only <source>`: that way nothing from the others gets marked).

The skill defines what is read, where each thing goes and when it is marked as processed. Don't duplicate that flow in the command.
