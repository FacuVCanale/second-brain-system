---
name: onboarding
description: Installs the system with the user (vault, agent, sources and backups) and loads their data into the planner. Use with /onboarding, on a new machine, and when the user wants to set up or complete the planner, the vault, the intake or a source ("set this up", "connect my WhatsApp", "instalame el sistema", "configurá el planner").
---

# Onboarding

Get the system running: what is missing is installed and the user's data is loaded following [docs/PROJECTS.md](../../../docs/PROJECTS.md). Accept information in bulk and don't force an interview if the user has already given the data.

Answer in the user's language. New files are in English; one that already has Spanish words (`prioridad:`, `## Calendarios`) keeps them, and `vocabulary.json` says which words count as the same.

## Install

The guide is [docs/setup.en.md](../../../docs/setup.en.md) ([docs/setup.es.md](../../../docs/setup.es.md) in Spanish): read it whole before you start. It has the command, the reason and the risk of each part; here is only how to go through it.

1. **Look at what is there:** `python3 scripts/setup.py`. Tell them in a few lines what is there and what is missing.
2. **If `state/` is empty, ask whether they already use the system on another machine.** If they say yes, follow "On a second machine" in the guide, without creating anything in `state/` or going through "Start": a file you just made would win over their data.
3. **Ask once what they want to set up:** just the planner; the planner with the vault and the agent (the recommended one); or everything, with the sources they use. What is already there isn't offered again. If there is nothing to install, go to "Start". On a local model (`ANTHROPIC_BASE_URL` is set) the calendar, the email and the weekly cleanup aren't offered, and one line says why: they need Claude.
4. **One part at a time, in the guide's order.** Part 4, "Your data", is everything below, from "Start" to "Bootstrap", except "Sources for the intake", which goes with part 5. After that come the backups and the first run. Before each part, one line with what it is and what it changes. When you finish it, `python3 scripts/setup.py` again: if something in that part is still at ✗, fix it before going on, unless the user skips it.
5. **What touches their machine is shown first and done with their yes:** installing a program, `setup.py agent` (it changes `~/.claude` for all their sessions: `--dry-run` first), and `setup.py vault` if there is already something in `~/second-brain`.
6. **What only the user can do** is asked for one thing at a time, and you wait: signing in to their GitHub account, scanning the WhatsApp QR code, connecting their Google accounts at claude.ai, creating their Google key for the copy on Drive and authorizing it, granting microphone permissions, installing the plugins from Obsidian. They run the interactive commands in their own terminal. Don't ask them for passwords or codes.
7. **Before WhatsApp**, tell them the risk the guide describes. Before creating the vault's repo on GitHub, that it goes private and that what is new is committed first; afterwards, `python3 scripts/setup.py` says whether it ended up public or something is not uploaded.
8. **The time zone, before loading data.** If they don't live in Buenos Aires, offer the change the guide explains, in a fork of their own.
9. **If they adapt the schema**, change `~/second-brain/_meta/taxonomy.md` with what they tell you about their life, without making up long lists. The titles of a project's sections aren't changed: the scripts read them.

A part that fails is reported with the error, and you go on with the ones that don't depend on it.

## Start

If `state/config.json` is missing, copy it from `examples/config.example.json` (it comes with `"drive": false`: no sync; with Drive already set up following `docs/SYNC.md`, take that line out). Then run `./scripts/drive-sync.sh pull`. Read `state/context.md`, `state/goals.md` and `state/tasks.md`.

- If they are empty, fill them in step by step.
- If they have data, preserve it and add the delta. Overwriting requires explicit confirmation.
- A new correction from the user replaces the old fact; don't bring back tasks declared done.

Ask at most one question per turn, grouping related fields. Missing data that isn't essential stays as `TBD`.

## Context

Capture:

- Recurring events with day/time and `attention: full|partial|passive` (`full` by default).
- Energy windows.
- Capacity, short days, buffers and daily habits.
- Calendars to be read, with their exact name and whether each is the user's own or a team's (`## Calendars`), and where the user is and in which time zone (`## Place and time zone`).

Save dates in ISO and use America/Argentina/Buenos_Aires. Habits live in `state/context.md`, not in tasks. Ask also how much their estimates stretch or shrink by type of work (`## Calibration`); if they don't know, leave the section without factors.

In `state/config.json` fill in `name` (as it appears in the transcripts), `categories` with the user's module prefixes and `cleanup_timezone` with their time zone. The viewer, the calibration and the weekly cleanup read it. If the user logs from git, build `state/repo-map.json` with the format of `examples/repo-map.example.json`: their author emails and their repos.

## Sources for the intake

All of them are optional; offer them together and set up only the ones they want:

- **WhatsApp** (with `wacli` already linked): `wacli chats list --json --limit 1000` gives name and JID (without `--limit` it shows 50); build `state/chats.txt` with the format of `examples/chats.example.txt`, only with the chats the user chooses.
- **Meetings recorded with Yogurt**: they are detected on their own.
- **Mail**: which accounts, with their address, and how each one is reached, in `## Intake` of `state/context.md`.
- **Vault and agents**: `overview` in `state/config.json`.

In `state/context.md`, `## Intake` says what isn't saved, `## Overview` what isn't opened or reported, `## Meetings` the app's folders and the names the transcription gets wrong, and `## Own tools`, the user's own skills that have to be used.

## Goals

Use the short, medium and long horizons. Don't turn something planned into something achieved. If a horizon doesn't apply, leave it explicitly empty.

## Projects, milestones and tasks

Identify the projects in the folders of `~/second-brain/Projects/`; if there is no vault, ask for them and use them as the `##` of `tasks.md`. Each milestone has a result that ends; don't use a course or an ongoing front as a milestone without defining its result. For each one, settle the ID `ms-<slug>`, priority, status, hard due date or `—`, `note: [[slug]]` or `—`, `closes when:` (mandatory, see `PROJECTS.md`) and a concrete next action. Use the spec's format for `## Project` and `### Milestone (id: ...)`.

The priority is mandatory. If it is missing, propose it and wait for the user's confirmation; a new `must` milestone requires their yes. Count active and waiting ones: 6 `must` at most; if there is no room, the user decides which one comes down. A waiting milestone keeps who, what and `since YYYY-MM-DD`; don't make up historical start dates. Paused ones live whole in `state/tasks-paused.md` (or `state/tasks-pausadas.md`, if that is the one there) and aren't reactivated from onboarding.

Each task is a short line inside its milestone:

```markdown
- [ ] <concrete action> (id: <slug>)
```

Add a due date, an estimate or a dependency only if they are known; up to about 200 characters, without energy or history. Order milestones by priority and date. What still has to be placed stays in `## Unsorted` at the end of tasks, to be shared out at the next capture or the weekly review. Every edit is a delta and a finished task doesn't go in as pending.

## Optional vault bootstrap

Only if the user accepts, create notes in `~/second-brain/Projects/` following the current taxonomy. Find them by slug with `viewer/vault-extractor.js`, not by a hardcoded folder, and save the link in `note:`. Creating a note per milestone isn't mandatory.

Each note uses, in order: `## Current state`, `## Closing` if it has a definable end, `## Learnings`, `## Knowledge (Brain)`, `## Active tasks`. Regenerate `Active tasks` from all the milestones whose `note:` points to that note: name, priority, status and open tasks below. Don't edit `Brain/Conventions/`.

## Close

Show milestones by priority (including the cap), tasks, Unsorted, goals and constraints. Point out missing data and short-term goals with no action attached. If they set up the vault and at least one source, offer the first `/intake`, which reads the last seven days. If they ask to plan, go on to `daily-planner`; don't turn it into a mandatory step. Run `./scripts/drive-sync.sh push` after the operational writes.
