---
name: capturer
description: Records tasks, goals or notes in the planner when the user asks to save them ("add a task", "write this down for later", "remind me to…", "anotá esto", "agregá una tarea") or runs /capture.
---

# Capturer

Turn what the user gave you into the format in [docs/PROJECTS.md](../../../docs/PROJECTS.md), without asking again for data that is already there or making up what is missing.

## When to write

- A user action with a verifiable result → its milestone in `state/tasks.md`.
- A broad objective → `state/goals.md`.
- A capture whose milestone isn't settled → `## Unsorted` at the end of `state/tasks.md`.
- Notes and outcomes of a meeting → the vault note that `note:` points to; into the planner go the user's actions and, as a wait, whatever someone else has to do that holds them up.

A request to implement, investigate or explain something isn't in itself a request to capture. If the user says a task is already done, don't add it as pending or make up a task to check it.

In the operational flow, run `./scripts/drive-sync.sh pull` before reading and `push` when you finish.

## Check before creating

Before writing a new task or milestone, in this order:

1. **Does it already exist, or is it already done?** Search by keywords (person, repo, deliverable), not only by id, in `state/tasks.md`, `state/tasks-paused.md` and `state/tasks-archive.md`.
   - Open: update it or add a sub-item; don't create another.
   - Paused: tell the user and ask whether it gets reactivated; don't duplicate it among the active ones.
   - Archived as done: show the line and don't recreate it, unless the user says it is new work.
2. **Is it a task or a point?** A question or a topic to raise with someone goes as a sub-item (`  - <point>`) of the task for that meeting or that request. If the meeting has no task, create a single one for all its points.
3. **Whose is it?** If someone else has to do it and it holds up something of the user's, it is a wait: `— waiting on <who> (<what>) since YYYY-MM-DD`. If it holds up nothing of the user's, it goes to the vault note and not to the planner.
4. **Which milestone, and where in the chain?** Find the milestone and look at its tasks: if this one needs another to finish first, `depends: <id>`; if another one needs this one, update that one's `depends:`. `depends:` takes only ids that exist in `tasks.md`.
5. **When does it end?** The task is written as a result that can be checked. A new milestone isn't created without `closes when:`: if the user didn't say it, propose an observable one along with the priority and wait for their yes; meanwhile, the capture stays in Unsorted.
6. **Does it copy a number?** If it comes from a note, a file or a pipeline, cite the source instead of the value.

You do the check, by reading the files. Ask the user only about what is still ambiguous, in a single message.

## Incremental edits

Treat them as deltas: keep every item they don't mention. Update an existing task when the user corrects its state or fields; duplicate only if they ask for another, different task. If they confirm they finished a task, mark it `[x]`, keeping its ID and fields; `archiver` will move it to the archive the next time it runs. Don't infer `done` from a Calendar event. If they ask for a variant of a list or artifact, create a new version without replacing the current one.

## Tasks

Each task lives under a project and a milestone with an ID, priority, status, hard date or `—`, `note:` or `—`, `closes when:` and a concrete next action. Use the format in the spec:

```markdown
- [ ] <action, up to about 200 characters> (id: <unique-slug>)
- [ ] <action> — waiting on <who> (<what>) since YYYY-MM-DD (id: <unique-slug>)
  - <question or point for a meeting>
```

- Attach to an existing milestone only if it is unambiguous; its already confirmed priority is kept. If a new one is needed, settle the project, finite result, `closes when:`, priority and status before creating it. Propose a priority if it's missing and wait for the user's confirmation; a new `must` requires their yes.
- Before creating a milestone as `must` or promoting one to it, count the active and waiting ones with that priority. If there are already 6, ask which one comes down; don't decide or go over the cap. Adding a task to an existing milestone doesn't take another slot. Reorder by priority and then date after the edit.
- When a milestone moves to waiting, write `status: waiting on <who> (<what>) since YYYY-MM-DD` with the local date of that change; if only one task is stuck, the wait goes on its line and the milestone stays `active`. When the answer arrives, remove the wait. Keep a date you already know if the same wait continues. If the historical date is missing, don't use the capture date as a substitute: ask for it or leave it as unknown.
- Resolve relative dates with the local date in America/Argentina/Buenos_Aires.
- Add ` — due YYYY-MM-DD`, ` — est Nh` or ` — depends: <id>[, <id>]` only if they are known. Don't add energy, notes or history to task lines.
- At the next capture, try to place whatever is in Unsorted. Ask for what is material to settle the milestone/priority; while the answer is missing, keep the capture there without creating a fictitious milestone. Remove only the entries actually placed, without duplicating them.

Write in the words the file already uses: one that says `prioridad:` stays in Spanish (the equivalents are in `vocabulary.json`).

## Goals and Unsorted

Goals: `## Short term (week / month)`, `## Medium term (semester)`, `## Long term (year+)`; format `- <title> (deadline: YYYY-MM-DD)` or `- <title> (no deadline)`. The short term needs a deadline or an explicit `TBD`.

Unsorted keeps the text that still has to be placed. It is the exception to the mandatory milestone/priority; it doesn't go into the plan. If it is empty, use `- _empty_`. Don't duplicate captures in another inbox.

## Vault note

Find the note by the slug in `note:` with `node viewer/vault-extractor.js <slug>` or the glob `~/second-brain/Projects/**/<slug>.md`; don't hardcode the project or deduce the note from the ID. `note: —` is valid and doesn't force you to create a note.

- For a new note, choose a project folder that already exists in `Projects/`; don't create new project folders without an explicit decision from the user.
- If a note is created, follow `~/second-brain/_meta/taxonomy.md` with `type: project`, `status: active`, `context`, `module`, `repos`, `people`, `companies`, `decisions`, `summary` and `tags`, and save its slug in `note:`.
- Order of the body: `## Current state`, `## Closing` if it has a definable end, `## Learnings`, `## Knowledge (Brain)`, `## Active tasks`.
- For a milestone that can close, use the functional minimum already defined in the request or the note and express it as a checklist; ask only once, and only if that decision is missing. Leave out `## Closing` in continuous flows.
- Regenerate the whole `## Active tasks` from all the milestones in `tasks.md` whose `note:` points to that note: one line per milestone with name, priority and status, and its open tasks below. When the link changes, regenerate the previous note too. The note is never the source of truth for tasks.
- You can link to Brain from Projects. Don't edit `Brain/Conventions/` without explicit confirmation.

## Result

Show the file, section and exact item written. Mention only the assumptions that may need correcting.
