# Global rules: second-brain-system

A system in three parts: the input (`input/`, `/intake`), the system (the Obsidian vault, with a starter one in
`vault/`, explained in `docs/guide.en.md`, and the planner) and the output (`/overview`, `/plan-today` and the viewer).

The planner runs on Claude Code: projects, milestones and tasks in `state/`, the plan for the day,
the time log and the reviews, with the commands in `.claude/commands/` (`/intake`, `/plan-today`, `/capture`, `/log`,
`/review-week`, `/review-goals`, `/onboarding`, `/archive`, `/process-inbox`), the skills in `.claude/skills/` and a local web viewer
(`bash scripts/open-viewer.sh`, port 5173). Usage in `docs/PLANNER.md`; installation in `docs/setup.en.md`, and
`python3 scripts/setup.py` tells you what a machine is missing. The repo is written in English. The front page, the setup, the guide
and the schema also have a Spanish translation (`README.es.md`, `docs/*.es.md`): a change in the English goes into the Spanish too.

These rules apply to all work in this repo. Read a skill's detail only when the request activates that workflow.

## Language, dates and state

- Answer in the language the user writes in, in a direct tone.
- Write in the words the file already uses. A new file is in English; one that already says `prioridad:` or `## Estado actual` stays in Spanish, and the scripts read both (`vocabulary.json`; the rule is in [docs/PROJECTS.md](docs/PROJECTS.md)).
- Files: ISO dates `YYYY-MM-DD`; the user's time zone is America/Argentina/Buenos_Aires (UTC-3), even if the machine is in another one.
- The user's newest, most explicit update wins. Don't bring back tasks declared done or turn "check something already done" into a new task.
- A partial edit is a delta: keep the items it doesn't mention. If an incompatibility forces you to remove something, explain it in one line. A variant doesn't overwrite the current artifact.
- Keep facts accomplished, work in progress and plans apart. Calendar proves a commitment, not by itself that a task was completed.

## Operational data and Drive

`state/`, `plans/`, `log/` and `reviews/` are not in git; they sync through Google Drive (without Drive, `"drive": false` in `state/config.json` and the script does nothing).

Every workflow that reads or writes that data runs:

1. `./scripts/drive-sync.sh pull`
2. the whole operation
3. `./scripts/drive-sync.sh push`

Don't skip the push after a write. To see the planner in Obsidian, `~/second-brain/life-planner` points to this repo.

The copy on Drive is `gdrive:life-planner/` (bisync with `rclone`); the copies made before each pull stay in
`.drive-backups/` and in `gdrive:life-planner/.backups/`. It is the only one outside the machine: it can't be regenerated.

## What belongs to the user doesn't go in the repo

The repo is public. Proper names, projects, clients, calendars, places, paths and shops go in `state/`:

- `state/context.md`, what the skills read: `## Calendars`, `## Place and time zone`, `## Daily habits`,
  `## Own tools`, `## Overview`, `## Intake`, `## Meetings`.
- `state/config.json`, what the scripts read: categories by module, whether Drive is used and the time zone of the weekly cleanup. Format in
  `examples/config.example.json`.
- `state/chats.txt`: the chats that `intake` and `overview` may open, one per line (`JID | name`). Optional.
- `state/repo-map.json`: repos, modules and author emails for logging from git. Format in `examples/repo-map.example.json`.

In code, skills, docs and tests, the examples use an invented cast (Aurora, Faro, Acme Corp, Ana Pérez; in `examples/`, someone with a hardware store). A commit
on `main` is a publication: before committing, reread the diff looking for real data.

## Write-set per workflow

| Skill | Reads | Writes |
|---|---|---|
| onboarding | `state/*.md` | `state/context.md`, `goals.md`, `tasks.md`, `config.json`, `repo-map.json`, `chats.txt`; the starter vault and `~/.claude`, with `scripts/setup.py` and the user's yes |
| archiver | tasks, archive, paused, yesterday's log | tasks/archive/paused; `## Active tasks` and status of the vault notes affected |
| daily-planner | state, recent logs, Calendar, relevant vault notes, relevant repos | the two `plans/YYYY-MM-DD.*` |
| intake | every source in `input/`, Calendar, mail, tasks and vault | `state/intake.json`; tasks through `capturer` and `archiver`; vault notes, following its taxonomy |
| second-brain | the whole vault, Calendar and transcripts if names are missing | vault notes, following its taxonomy; `Brain/Conventions/` only with the user's yes |
| yogurt-os | Yogurt's database, vault, tasks | the note and the transcript in the vault's `Inbox/yogurt/`; tasks through `capturer` and `archiver` |
| overview | tasks, Calendar, vault, chats in `state/chats.txt`, agents and open PRs, meetings | nothing of its own; what is evident in tasks through `archiver` and `capturer`, and a decision nobody wrote down, in its vault note |
| capturer | tasks, paused, archive, goals, vault notes | tasks or goals; vault notes affected |
| logger | the day's plan/log; the git scanner in that mode | the two `log/YYYY-MM-DD.*`; state/closing/learnings of vault notes if they changed |
| weekly-reviewer | the week, goals/tasks, Unsorted, waits, closings | `reviews/YYYY-WW.md`; proposes changes without editing tasks |
| weekly-cleanup | tasks, PRs, issues and commits of the repos, `.omx/evidence/`, vault, logs and plans | `reviews/weekly-cleanup-YYYY-MM-DD.md` (written by `scripts/weekly-cleanup.sh`); when applied, tasks through `archiver` and `capturer`: what is already done according to its source without asking, the rest with the user's yes |
| goals-reviewer | goals, 30–90d, closings | proposes edits; changes `goals.md` only with confirmation |

If a skill needs to write outside its row, it requires explicit confirmation.

## Sources of truth

- [docs/PROJECTS.md](docs/PROJECTS.md) defines the model and the canonical format: projects (`##`), milestones (`###`, id `ms-<slug>`), metadata, next action and short tasks. There are no loose tasks: what still has to be placed stays in `## Unsorted` at the end of `state/tasks.md`.
- `state/tasks.md`: the only source for active or waiting milestones, priorities, next actions and open tasks. Cap of 6 `must` milestones; the user confirms proposed priorities and decides which one comes down to make room.
- `state/tasks-archive.md`: append-only history of finished tasks and whole closed milestones. The detail and the history of the work go in the vault note.
- `state/tasks-paused.md`: whole paused milestones; they only move with confirmation. The daily planner doesn't read it.
- `state/intake.json`: how far each source has been processed. Only `input/intake.py` writes it.
- `log/YYYY-MM-DD.json`: source of truth for the log. The Markdown is regenerated with `viewer/log-utils.js` (`upsertEntry`, `regenLogMd`).
- `plans/YYYY-MM-DD.json`: source of truth for the viewer; the Markdown is the equivalent human view.
- `~/second-brain`: durable knowledge. The raw days stay in the planner.

## Vault and Projects

The projects are the folders in `~/second-brain/Projects/`. Inside them are the vault notes (`<Project>/<module>.md`, such as `aurora-app.md` or `faro.md`) with `type: project`; a planner milestone refers to them through `note:`. Find them by slug with `viewer/vault-extractor.js`; don't hardcode the folder or confuse note, project and milestone.

Order of the body: `## Current state`, `## Closing` if it applies, `## Learnings`, `## Knowledge (Brain)`, `## Active tasks`. Regenerate `Active tasks` from all the milestones in `tasks.md` whose `note:` points to that note's slug: one line per milestone (name, priority, status) with its open tasks below. The `module` field of plans/logs identifies that slug; it isn't inferred from the milestone's id. `task-module-map.json` is a historical artifact; the skills resolve the relation through `note:`.

The frontmatter follows `~/second-brain/_meta/taxonomy.md`: `type: project`, `status: active|dormant|closed|archived`, `context`, `module`, `repos`, `people`, `companies`, `decisions`, `summary`, `tags`.

Planner→Brain links are one-way. No skill edits `Brain/Conventions/` without explicit confirmation. A milestone with no open tasks that met its `closes when:` is archived without asking and reported in one line; if it met it and still has open tasks, the closing is proposed to the user; if it didn't meet it, ask whether it is closed or has a new next action. One note can receive several milestones: `status: closed` requires all of them closed (by meeting their `closes when:` or by the user) and a complete checklist; otherwise it stays `active` if it has live work, or `dormant`. Never delete the note.

## Daily plan

The plan is a board:

- `blocks[]`: only Calendar/buffers with `start`/`end`.
- `must_dos[]`: next actions of active `must` milestones and tasks/milestones with a hard date in the next 7 days or overdue, of any priority, ordered by date and without duplicates; it also includes the daily habits from the context. An action that is waiting/blocked gets only an actionable alert.
- `lanes[]`: only on an explicit request to get ahead; `should` first and then `could`, without repeating MUST-DO. In the default plan it is empty.
- `alerts[]`: risks/blockers, overdue items and one line per waiting `must` milestone. The status holds `waiting on <who> (<what>) since YYYY-MM-DD`; the capturer/archiver write the date when the wait starts. If it's missing, the view says `since: unknown`, without inferring it.
- `upcoming[]`: future commitments with a date.

The Markdown has the five sections and the modules footer; wikilinks only in Markdown. The detailed schema is in `.claude/skills/daily-planner/references/plan-schema.md` and the canonical example in `examples/plan.example.json`.

`/plan-today` answers "what do I have to do?" without filling up with lower priorities. `/plan-today ahead` adds the answer to "what can I get ahead on?". Every habit in `## Daily habits` of `state/context.md` goes in every day as a fixed MUST-DO item in both modes, even with no mandatory milestones. They are marked `[Habit]` in the title and have no time, `task_id` or `module`: they aren't tasks or milestones, aren't archived and don't count toward the cap of 6.

Repo scouts only for candidate code tasks whose state could change the decision. Scouts contribute state/tactics. A hard deadline requires explicit evidence from the user, tasks, Calendar or a commitment documented in the vault note; it isn't inferred from activity or vague mentions.

## Working in this repo

The live state comes from the commands, not from this file: `git status -sb` (there may be uncommitted work
from another session: don't overwrite it or commit it along with yours), `git log -1 origin/main`, and the latest
file in `plans/` and in `log/`. Push: `origin`, `main`, fast-forward and without force.

## Privacy

`state/`, `plans/`, `log/` and `reviews/` are in `.gitignore`. Never commit them or leave them staged. The vault has its own git.
