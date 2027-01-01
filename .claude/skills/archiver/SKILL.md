---
name: archiver
description: Archives closed tasks and milestones and resolves the planner's partial/deferred states. Use when running /archive, when the user says "archive what's done" or "archivá lo que ya hice", or as preparation for /plan-today.
---

# Archiver

Keep the current milestones and tasks as [docs/PROJECTS.md](../../../docs/PROJECTS.md) says. Archive what is closed, keep what is paused as live work, and don't bring back tasks the user declared done.

## Scope

- Reads `state/tasks.md`, `state/tasks-archive.md`, `state/tasks-paused.md` and yesterday's log.
- Writes only those task files and the derived `## Active tasks`/`status` sections of the vault notes affected.
- Never changes `log/*.json` or `Brain/Conventions/`.
- In the operational flow, `./scripts/drive-sync.sh pull` goes before reading and `push` after finishing.

## Reconciliation

The user's newest, most explicit update wins. A `[x]` task or an explicit confirmation from the user allows archiving it. So does evidence that it was delivered, in its source (the file delivered or the commit in the repo, the note's `## Closing`, the email sent), cited in the report; a `done` in the log alone is still a discrepancy. A `done` log entry on a task that is still `[ ]` is a discrepancy to resolve; a Calendar event proves a commitment, not that a task got done. If the user says something is already done, don't create a task to "check it" or put it back in the backlog.

Every edit is a delta: keep the tasks and sections it doesn't mention. Only remove an active task if it is closed, the user decides to drop it or authorizes pausing it.

## Silent mode

If the user passes `silent` or has already set the planner's preparation step not to interrupt, archive only closings that are already authorized (`[x]`, an explicit confirmation that still holds, evidence of delivery in its source, or a milestone with no open tasks that met its `closes when:`). Don't ask or decide about log/tasks discrepancies or partial/deferred: leave them as they are and report them as pending. Without that choice, use the full flow.

## Flow

1. Archive the tasks already marked `[x]`. If the user unambiguously confirmed a closing by ID, you can mark it `[x]` and archive it without confirming again, respecting any more recent reopening. If only the log says `done` and tasks still has `[ ]`, ask for a decision before marking or archiving; while it is pending, leave that discrepancy out of the work recommendations so as not to bring it back.
2. Append to `state/tasks-archive.md` under `## Archived YYYY-MM-DD`, keeping each line complete and identifying the project and milestone (ID, metadata and `note:`) so its historical home can be resolved.
3. Remove only those lines from `tasks.md`. If the finished task was the `next:`, settle the following action with the user; don't leave a next action that is already done. If there are no open tasks and its `closes when:` was met ("I took the exam"), archive the milestone without asking and report it in one line. If it was met but still has open tasks, propose the closing with the evidence. If it isn't clear that it was met, ask whether it is closed or has a new next action. If the user chooses to continue, write the next action and its open task; if they confirm the closing, archive the whole milestone with its heading, metadata (`status: closed`) and remaining tasks. Don't archive the milestone just because it ran out of tasks. In silent mode, if it isn't clear that it was met or it still has open tasks, keep the milestone and report that decision as pending.
4. Go over yesterday's log. For each `partial`/`deferred` that is still active, ask for a single decision: keep, change the deadline, split or drop. Don't ask about ad-hoc work or tasks already archived.
5. Regenerate the whole `## Active tasks` of each affected note from all the milestones in `tasks.md` whose `note:` points to its slug: name, priority and status per milestone, with its open tasks below. If the link is missing (`note: —`), don't make up a note or a mapping.
6. The note stays `active` while it has live milestones associated. Without them, `status: closed` requires all of them closed (by meeting their `closes when:` or by the user) and the whole `## Closing` complete; otherwise `status: dormant`. The note's checklist doesn't block archiving a milestone the user confirmed. Keep the notes and the headings of empty projects.

When something moves to waiting, write `status: waiting on <who> (<what>) since YYYY-MM-DD` in the metadata, with the local date of that change. Keep the date of a wait that continues; if its historical start is missing, don't make it up and report `since: unknown`. A wait that belongs to a single task goes on its line, and `closes when:` is kept when archiving or pausing, as `PROJECTS.md` says.

When dropping, archive as `[DROP]` with an ISO date and the user's reason. If a vault note doesn't exist, report it but don't create it from this skill.

## Paused tasks

`state/tasks-paused.md` holds whole milestones with `status: paused`. Pausing and unpausing requires an explicit request or confirmation from the user.

- When pausing, move the heading, metadata, next action and tasks under their project, keeping IDs, priority and `note:`. Record the reason, date and condition for reactivating it in the vault note, through a capture if it requires writing outside this scope; don't lengthen the tasks with history.
- When unpausing, return the whole milestone to its project with an active status or a confirmed wait, reordered by priority/date. If it would come back as `must`, check the cap of 6 again and ask which one comes down if there is no room.
- The daily planner doesn't use this file as a backlog.
- If a condition seems to be met, say so; don't move the task on your own.

## Invariants

- `tasks-archive.md` is append-only. A duplicate ID is added and reported; history isn't rewritten.
- An active task is never deleted without a decision from the user.
- An open dependency doesn't prevent archiving a task marked `[x]`.
- For a partial with earlier sessions, add the time context when asking.
- Use the local date in America/Argentina/Buenos_Aires and ISO format.

Report the IDs archived, the decisions on partial/deferred, the modules updated and any missing vault note.
