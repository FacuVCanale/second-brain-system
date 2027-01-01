---
name: logger
description: Records time or work status in the planner's daily log, including the mode estimated from git/GitHub. Use with /log and when the user asks to log the day or the time spent on something ("log my day", "I spent two hours on X", "logueá el día").
---

# Logger

Record what really happened in `log/YYYY-MM-DD.json` and regenerate its Markdown view. Don't turn plans or Calendar events into achievements.

Interpret milestones and tasks as [docs/PROJECTS.md](../../../docs/PROJECTS.md) says. Keep the task's ID when logging; an `ms-...` ID doesn't replace that of its tasks.

## Contract

- The JSON is the source of truth: `{date, entries:[{task_id,time_spent_min,status,notes,timestamp}]}`.
- Statuses: `done | partial | deferred | skipped`.
- Use ISO timestamps with the `-03:00` offset and the local date in America/Argentina/Buenos_Aires.
- `log/YYYY-MM-DD.md` is always regenerated; it is never edited by hand.
- The operational flow runs `./scripts/drive-sync.sh pull` before reading and `push` after finishing.

To write, import `upsertEntry` and `regenLogMd` from `viewer/log-utils.js`. Don't copy or reimplement their algorithm. `upsertEntry` adds up sessions of the same `task_id`, keeps the last status/timestamp and concatenates notes (`notes_base` is only for the viewer's form, which edits the whole note).

## Hours per line of work

- The hours of classes and meetings come from the calendar; a time estimated from when messages were sent is marked as estimated.
- The log records the whole day: eating, resting and being with people go in as entries, not as gaps.

Log the time of each line of work, including work done by agents. The daily total can go over 24h: don't prorate it or ask about person-hours to force it to add up. Keep the context of travel or anything else going on at the same time in `notes`.

## Modes

### Free text

Map against `plans/YYYY-MM-DD.json`, the tasks of the milestones in `state/tasks.md`, their archive and the existing log. Infer only what is unambiguous; if two IDs are plausible, ask which one. If the user already gave the task, time and status, write without confirming again. An ad-hoc activity can be recorded without creating a loose task; offer `capturer` if it needs follow-up.

### No arguments

Show a summary of the plan, the current log and the missing data. Ask for a single concrete update.

### Viewer

`POST /api/log/:date` already uses the same helpers. Don't duplicate logic or edit this path from the skill.

### Estimated from git/GitHub

Run `node scripts/git-day-scan.js YYYY-MM-DD`. The script looks at the repos in the folder that contains this one (`--code-dir` for another), covers every branch, deduplicates worktrees and falls back to git only if GitHub isn't available.

Show the proposals with repo, `task_id`, minutes, window and GitHub activity. Since the times are estimated, ask for confirmation only if it wasn't already given; an earlier authorization to accept the proposal still holds. Write only the rows accepted. For repos without a mapping, use the proposed ad-hoc id and offer to update `state/repo-map.json` outside this write.

### Calendar: classes and meetings

When the user asks to log the whole day or from Calendar, check the day's events in the user's own calendars from `## Calendars` in `state/context.md` (a team's calendars aren't logged on their own). Use the Google Calendar connector available: in Claude it may appear as `mcp__claude_ai_Google_Calendar__list_events`; in Codex find its equivalent, without assuming that identifier. If it isn't available, report the missing data and continue with the sources you can reach.

Propose one entry per event with `task_id: calendar-<slug>-<YYYY-MM-DD>` and the planned duration, editable. Record only confirmed attendance/status and minutes: attended → `done`, partly → `partial`, didn't attend → leave out, or `skipped` if they ask for it. A confirmation already given isn't asked for again. Infer the module only with an unambiguous mapping from the plan/context; if it's missing, don't make it up. Combine git and Calendar proposals in a single review and don't duplicate the same activity. Different activities at the same time keep separate entries and notes saying they overlapped, as the section on hours per line of work says.

## Reconciliation and curation

The user's newest correction wins. Calendar shows intention/commitment; it never proves `done`. Don't reopen or recreate a task the user declared done.

After the upsert, if the milestone's durable state changed, update the note found by the slug in `note:` (or the explicit `module` in the plan/log if there is no identifiable milestone). With `note: —`, don't make up a link. For an archived task, look up its milestone in the archive.

- Overwrite `## Current state` with the current snapshot, without dates.
- In `## Closing`, check only the items shown by the log or confirmed by the user.
- Append to `## Learnings` only durable, high-signal decisions/findings.
- Set `status: closed` only with all the associated milestones closed (by meeting their `closes when:` or by the user) and a complete checklist. A task's `done` doesn't close the milestone automatically.

Don't edit `tasks.md` or its derived view `## Active tasks` from this skill. Don't edit `Brain/Conventions/` or make up missing facts. Offer `archiver` if a task was closed, without running it outside the authorized write-set.

Report the entries added/updated, the day's total, the estimates accepted and the vault notes curated.
