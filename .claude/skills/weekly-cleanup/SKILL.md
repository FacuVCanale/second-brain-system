---
name: weekly-cleanup
description: Checks every task of the `must` and `should` milestones against PRs, issues, commits, evidence, meetings and logs, and leaves a single list of what to close, update, merge or move to waiting; what is already done is closed directly and the user approves the rest. `scripts/weekly-cleanup.sh` generates it by itself on Sundays; in the chat it is used to approve and apply it. Use when the user says "approve the cleanup", "apply the cleanup", "what do I close from the cleanup", "Sunday's cleanup", "clean up the tasks", "which tasks are already done", "aprobá la limpieza", "aplicá la limpieza", "la limpieza del domingo", "limpiá las tareas", "qué tareas ya están hechas".
---

# Weekly cleanup

Two separate moments: **generating** the proposal (read-only, without the user) and **applying** it (in the chat: what is already done directly, the rest with their yes).

The format of milestones and tasks is in [docs/PROJECTS.md](../../../docs/PROJECTS.md).

## Generate the proposal

`scripts/weekly-cleanup.sh` runs it with `claude -p`, read-only. The assignment carries the scope (`must` and `should` milestones, active and waiting, with all their open tasks) and the alerts from `scripts/check-tasks.py`. Don't edit anything: not `state/`, not the vault, not the repos. The script saves your answer and syncs.

### Where to look

Read `state/tasks.md` and then, for each milestone, search for its ids, its titles and the proper names in its tasks together. An id alone isn't enough: almost nobody writes it in the PR.

1. **PRs and issues**: `gh pr list --repo <owner/repo> --state merged --search "<words on the topic>"`, `gh pr view`, `gh issue view`, `gh search prs`. The repos are in `state/repo-map.json` and in the milestone's note; some of the user's repos aren't in the map.
2. **Commits**: `git -C <repos>/<repo> log --oneline --since=… --grep=…`, with the absolute path of the repos given in the assignment. `cd <repo> && git log` is rejected.
3. **`.omx/evidence/`** in this repo and in the others (`ls` and Read; it is in `.gitignore`, so a search from the root may not see it: search with that folder as the path). Batches of agents leave their verdict there.
4. **Vault** (its path is in the assignment too): the note in `note:` (`## Current state`, `## Closing`), `Meetings/` and `Inbox/` since the last cleanup or the last 30 days.
5. **Recent `log/` and `plans/`**, and `state/tasks-archive.md` in case it was already closed under another id.

One check has already called tasks open when the work was done in merged PRs and in `.omx/evidence/`. Before writing "no evidence" you must have looked at 1, 2 and 3 for that task.

A rejected command is a permission limit: don't look for a way around it, continue with another source and say so in "Could not verify".

### Verdict per task

One for each id in the scope, without skipping any:

- **close**: what the task asks for is entirely done and there is a source that shows it.
- **update**: something changed (part done, stale data, dead dependency, past date). Give the complete new line, ready to paste.
- **merge into `<id>`**: it is the same action as another one, or a sub-point of it.
- **move to waiting**: someone else does what comes next. Write `waiting on <who> (<what>) since <date>`, with the date from the source; without a date, `since: unknown`.
- **still open**: open and well written.

Every verdict other than "still open" cites its evidence: `owner/repo#N` with a date, a commit, or a file with its path. "Merged" isn't "done": read what the task asked for and what the PR delivered, and if it covers part of it, the verdict is update. A plan, a calendar event or a `done` in the log alone don't prove that something got done. What the user declared done is done. When in doubt between closing and leaving open, it is "still open", with what is left to check.

### Verdict per milestone

If it has `closes when:`, say whether it was met and with what evidence. If it doesn't, propose one: a condition that can be seen from the outside ("the PR is submitted", "the order is delivered"), not a topic or an activity. If the value starts with "—", the user decided it has no closing for now: don't propose one or mark it as missing.

### Answer

Only this, in this order. The numbering runs from start to end, so the user can answer "1 to 6 and 9"; an empty section says "Nothing." The headings go exactly as written here, in English: the script looks for them. Write the rest in the language of `state/tasks.md`, and each new line with the words that file already uses.

```markdown
## To close
1. `<id>` (<milestone>): <what got done>. Evidence: <citation>.
2. Milestone `<ms-id>`: "<closes when>" was met. Evidence: <citation>.

## To merge
## To move to waiting
## To update
7. `<id>`: <what changed>. Evidence: <citation>.
   New line: `- [ ] <complete new line>`

## Milestones without `closes when:`
9. `<ms-id>` → `closes when: <proposal>`

## Milestones still open
- `<ms-id>`: <what> is missing for "<closes when>".

## Still open
- `<id>`: <what was looked at, in a few words>

## Alerts from the check
- <the ones in the assignment that weren't resolved above, one per line>

## Could not verify
- <source or task, and why>
```

## Apply

In the chat, with the user:

1. `./scripts/drive-sync.sh pull` and read the latest `reviews/weekly-cleanup-*.md` with `status: pending`. What is under "To close" (tasks already done according to their source, and milestones that met their `closes when:`) is applied without asking and reported in one line per task; if that milestone still has open tasks that the proposal doesn't close, ask. The rest is shown to the user in the order of the file.
2. A week may have gone by: before touching a task, reread it in `state/tasks.md`. If it changed since the proposal, the newer version wins.
3. Of the rest, apply only what they approved. Closings, with `archiver`; everything else, with `capturer`. A change of priority, or closing a milestone that didn't meet its `closes when:`, needs their explicit yes.
4. In the cleanup file, change `status: pending` to `status: applied` and add at the end `## Applied <date>` with the numbers approved and the ones that weren't. Rejecting items also counts as applying it; if the user left it halfway, it stays `pending`.
5. `./scripts/drive-sync.sh push`.

If several are pending, apply the latest; the earlier ones become `status: replaced by <date>`.

Cleanups from before the repo was in English are `reviews/limpieza-semanal-*.md`, with `estado: pendiente|aplicada|reemplazada por <date>` and a `## Cerrar` section: they count the same, and keep their words.
