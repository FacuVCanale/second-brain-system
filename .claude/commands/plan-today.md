---
description: Generates the day's mandatory work; with ahead, adds next actions from lower priorities
argument-hint: "[ahead] [optional date YYYY-MM-DD, default today]"
---

Load and follow `.claude/skills/daily-planner/SKILL.md` with this input: $ARGUMENTS.

Without `ahead`, it answers "what do I have to do?". With `ahead`, it also includes "what can I get ahead on?".

The skill defines sources, sync, authorized files, confirmations and the closing criterion. Don't duplicate that flow in the command.
