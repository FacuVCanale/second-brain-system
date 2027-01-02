# Projects, milestones and priorities

The planner organizes the user's work into projects, milestones and tasks, and answers two separate questions: what they have to do and what they can get ahead on. It replaces the flat task list, which only ever grew: without milestones nothing had an end, and without priorities an idea weighed as much as a deadline. The examples use an invented cast.

## Model

- **Project.** Groups milestones and doesn't end. Projects are the folders in `~/second-brain/Projects/` (for example Aurora, University or Personal). A new project is a new folder in the vault. Without a vault, the projects are the `##` headings of `state/tasks.md` and the milestones carry `note: —`.
- **Milestone.** A result that ends: a delivery, a paper submitted, a permit granted. It has an id, a priority, a status, a hard date if there is one, a vault note if there is one, a closing condition, a next action and its tasks.
- **Closing condition.** `closes when:` says what has to be seen to call the milestone done: a fact that can be checked (an email sent, a PR merged, a signature, an exam taken), not a topic and not "make progress on". Every new milestone needs one. For those that already existed, the user confirms it; if it has no closing for now, write "—".
- **Vault note.** The files inside each project folder (for example `aurora-app.md` or `university-courses.md`) keep `type: project` in their frontmatter. They are notes that a milestone points to with `note: [[slug]]`; one note can receive several milestones. The folder identifies the project and the note holds knowledge and state; the milestone, with its priority and next action, lives in the planner.
- **Task.** A line inside a milestone, with one action by the user. What someone else has to do is not a task of the user's: it is a wait. There are no loose tasks: what arrives without a milestone goes to `## Unsorted` at the end of `state/tasks.md` and gets placed at the next capture or in the weekly review.
- **Priority.** `must` · `should` · `could`. There is a cap of **6 `must` milestones**: for one to get in, another has to come down, and the user decides which.
- **Status.** `active` · `waiting on <who> (<what>) since YYYY-MM-DD` · `paused` · `closed`. The capturer and the archiver write the date when something starts waiting; if it's missing, the view shows `since: unknown` and doesn't make one up. A paused milestone lives in `state/tasks-paused.md`, and a closed one is archived in `state/tasks-archive.md`.
- **History.** It doesn't go in `state/tasks.md`. The detail and what happened go to the vault note that `note:` points to. The planner keeps only the current line.

## Waits, dependencies and numbers

- **A task that waits.** If the task can't move until someone else does something, it carries `— waiting on <who> (<what>) since YYYY-MM-DD`, same as a milestone. It doesn't go into MUST-DO or the lanes. It shows up as an alert if it has waited more than 14 days, or if it is due in the next 7 days or already overdue. When the other person answers, that part is removed and the task can be acted on again.
- **Milestone or task.** If the whole milestone is stuck on the same thing, the wait goes in its `status:`, and also on the task that receives that answer, if there is one. If only one task is stuck and the rest moves, it goes on the task and the milestone stays `active`.
- **`depends:`** takes only task ids, separated by commas. A person, an answer or anything external goes as `waiting on`.
- **Numbers.** A number that comes from a note, a file or a pipeline isn't copied into the task, because it goes stale: cite the source ("with the current numbers in [[aurora-budget]]"). Dates, times and quantities that belong to the action itself do go in.
- **Points for a meeting.** A question or a topic to raise with someone is a sub-item of the task for that meeting, not a task.

## Format of `state/tasks.md`

```markdown
# Projects

## Aurora

### Export for Acme Corp (id: ms-export)
priority: must · status: waiting on Acme Corp (a sample file) since 2026-11-10 · due: — · note: [[aurora-data]]
closes when: Acme opens the exported file without help
next: once the sample arrives, adjust the columns
- [ ] Get the sample file — waiting on Acme Corp (a sample file) since 2026-11-10 (id: aurora-export-sample)
- [ ] Adjust the columns and the separator (id: aurora-export-columns) — depends: aurora-export-sample
- [ ] Show the export to Ana Pérez (id: aurora-export-demo) — depends: aurora-export-columns
  - whether CSV works for them
  - who is going to use it

## Unsorted
- _empty_
```

- The `##` heading is the project and the `###` is the milestone, with its id `ms-<slug>`.
- Below the milestone go three fixed lines, in this order:
  - `priority: … · status: … · due: YYYY-MM-DD|— · note: [[slug]]|—`
  - `closes when: <observable condition, on one line>`
  - `next: <one concrete action by the user>`
- A task is written `- [ ] <what to do, one line> (id: <id>)`, and can be followed by ` — due YYYY-MM-DD`, ` — est Nh` or ` — depends: <id>[, <id>]`, only when they are known. If it is waiting, ` — waiting on <who> (<what>) since YYYY-MM-DD` goes before `(id: …)`. It has no notes, dated history or energy field, and stays within about 200 characters.
- A sub-item is written `  - <point>`, with two spaces, below its task. It has no id, checkbox or date.
- A project's milestones are ordered by priority and, within the same priority, by date.

## The words in your files

The format is the same in any language; the words can change. `vocabulary.json`, at the root of the repo, lists each English word with the others read as the same thing. The Spanish ones are already there, because the system was born in Spanish: `prioridad: tengo que` is `priority: must`, and `## Bandeja` is `## Unsorted`. To keep your data in another language, add your words to the lists.

- **Write in the words the file already uses.** A new file is in English. One that already says `prioridad:` or `## Estado actual` stays in Spanish: don't translate it and don't mix the two in one file. The same goes for the sections of a vault note.
- The skills and docs name things in English. In a file with other words, each name means its equivalent in `vocabulary.json`.
- `state/tasks-pausadas.md` can keep its Spanish name. If it is the one there, the scripts read it: use it as `state/tasks-paused.md` and don't create the other next to it.

## The two questions

- **"What do I have to do?"** This is the default `/plan-today`. It brings the next actions of the `must` milestones with status `active`, and every task or milestone with a hard date in the next 7 days, of any priority. It is ordered by date. The `must` ones that are waiting go apart, one line each: who they wait on and since when. It is never filled up with `should` or `could`.
- Something overdue goes into MUST-DO and carries an alert. If the milestone, the task or the action is waiting or blocked, only an actionable alert goes in (who to chase); an impossible action is not recommended.
- **"What can I get ahead on?"** Answers an explicit request (for example `/plan-today ahead`, or "I have nothing urgent, what can I pick up"). It brings `should` first and then `could`, without repeating what the first question brought.
- **Daily habits.** The list in `## Daily habits` of `state/context.md` goes in every day as fixed MUST-DO items, also in ahead mode and even when there are no mandatory milestones. They are marked `[Habit]` in the title, with no time and no task id. They aren't tasks or milestones, aren't archived and don't count toward the cap of 6. For example: check email.

## Capture

- Before creating anything, search `state/tasks.md`, `state/tasks-paused.md` and `state/tasks-archive.md`, so as not to duplicate a task or recreate one already done. The full check is in the `capturer` skill.
- Every capture lands in a milestone that already exists, or creates one with a project, priority, status and `closes when:`. If the user doesn't say the priority, the capturer proposes one and the user confirms it. A new milestone doesn't go in as `must` without their yes.
- If creating, promoting or reactivating a milestone would make it the seventh `must`, ask which one comes down. Adding or editing tasks inside an existing milestone doesn't take another slot.
- What comes out of a meeting goes to the vault note that `note:` points to. Into the planner go the user's actions and, as a wait, whatever someone else has to do that holds up one of the user's actions.

## Closing, and the vault's views

- A finished task is archived with its line. When a milestone's `closes when:` is met and it has no open tasks left, it is archived without asking and reported in one line; if it still has some, the closing is proposed to the user with the evidence. A milestone with no open tasks that hasn't met it leads to a question: is it closed, or does it have a new next action? A closed milestone is archived whole, with its heading and metadata.
- The `## Active tasks` section of each vault note is regenerated from the milestones whose `note:` points to that note: one line per milestone (name, priority, status) with its open tasks below.
