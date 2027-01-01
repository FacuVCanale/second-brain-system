# Daily plan schema

Read this reference when generating or validating `plans/YYYY-MM-DD.{md,json}`.

The selection follows [docs/PROJECTS.md](../../../../docs/PROJECTS.md): MUST-DO answers what is mandatory; lanes answer getting ahead, only when it was requested. The JSON keeps the arrays in both modes.

## JSON

Required top-level fields:

```json
{
  "date": "YYYY-MM-DD",
  "generated_at": "YYYY-MM-DDTHH:MM:SS-03:00",
  "categories": { "calendar": "#94a3b8", "buffer": "#e5e7eb" },
  "blocks": [],
  "must_dos": [],
  "lanes": [],
  "alerts": [],
  "upcoming": [],
  "deferred": [],
  "strategic_recommendations": [],
  "calibration_notes": []
}
```

Reuse the categories and colors of the most recent plan. If there isn't one, derive the categories from the projects present and give them stable colors; `calendar: #94a3b8` and `buffer: #e5e7eb`. Don't create fixed sections per subject.

The keys, `kind`, `lane` and the Markdown headings go as written here; the text, in the language of `state/tasks.md`. That holds even if the previous plan uses the Spanish keys (`carriles`, `alertas`, `proximos_anclas`): the viewer and the scripts read both, so don't rewrite an old plan just to rename them.

### `blocks[]`

Only anchors with a time:

- Calendar: `{start,end,type:"calendar",category:"calendar",title,id?,attention?,source}`.
- Buffer: `{start,end,type:"buffer",category:"buffer",title,source}`, only for a transition or reserve that is really fixed. Don't make up buffers with a time to go back to scheduling flexible work.
- `attention`: `full` by default, `partial` or `passive`.
- `id` is mandatory if a lane refers to it with `concurrent_with`.
- Don't add `task_id`, `module` or flexible work to `blocks`.

### `must_dos[]`

`{title,task_id?,module?,deadline?,why,tactical?,estimated_hours_default?}`. It has no `start`/`end`.

Include next actions of active `must` milestones, tasks or milestones with a hard date in today + 6 days, and overdue ones. Order by date (undated ones at the end), without duplicating an action. `deadline` only if there is evidence. For a milestone's due date use its next action; if it doesn't match a task, leave out `task_id` and name the milestone and its ID in `why`. If the action is waiting/blocked, put it only in an actionable alert. A task with `— waiting on <who> (<what>) since YYYY-MM-DD` never goes here or in `lanes[]`, even if its milestone is `active`.

`module` is the slug in the milestone's `note:`, if it exists; with `note: —`, leave it out. The skills resolve that link from `tasks.md` and, for archived tasks, from their milestone in the archive.

Add all the items in `## Daily habits` of `state/context.md` every day, in both modes, after the actions with a date. Represent them with the existing fields: `{title:"[Habit] <action>",why:"Daily habit from context.md"}`. The mark goes in the title both in JSON and in Markdown so that it also shows in the viewer. They have no `task_id`, `module`, `deadline` or time: they are fixed board items, without being tasks or milestones or taking a slot. They aren't archived or offered as tasks to log. With zero mandatory milestones, MUST-DO keeps the habits.

### `lanes[]`

`{lane,title,task_id?,module?,concurrent_with?,note,estimated_hours_default?}`. It has no `start`/`end`. Typical `lane`: `commitment`, `urgent`, `work`, `study`, `closing`, `admin`.

In the default mode it is `[]`. On an explicit request to get ahead, include next actions that can be carried out from `should`, then `could`, without repeating MUST-DO. `note` spells out the milestone and priority; `lane` is only a visual label and doesn't determine priority.

If `concurrent_with` refers to an anchor, the parent must have an `id` and `attention: partial` or `passive`. With `partial`, only light compatible work; with `passive`, evaluate compatibility with the commitment. A `full` anchor allows no concurrent work. No energy field or default estimate is required.

### Other arrays

- `alerts[]`: `{kind,text}`, with `kind` in `deadline|loose-end|scope-creep|blocker`.
- For each waiting `must`, a `blocker` alert with the name, who/what and `since YYYY-MM-DD` from the metadata or `since: unknown`. If it is also due or overdue, add the due date and the chasing to that same alert, without duplicating it. Other blocked priorities with a near or past due date also require an actionable alert.
- For each waiting task of any priority, a `blocker` alert with who, what and since when if it has waited more than 14 days, or if it is due in today + 6 days or already overdue. If the milestone waits on the same thing, only one goes in.
- The alerts from `scripts/check-tasks.py` and the one for the pending weekly cleanup go here, one per line, with the `kind` the skill sets.
- `upcoming[]`: `{date,text}`.
- `deferred[]`: `{title,task_id?,moved_to,reason}`.
- `calibration_notes[]`: factors by category used, window and confidence; never a scalar average.
- `repo_scouts[]` is optional and contains only tactical summaries of scouts that were really needed.

The viewer tolerates additive fields, but any contract change requires updating `viewer/viewer.js`, `examples/plan.example.json` and the repo's docs.

## Markdown

Frontmatter:

```markdown
---
kind: plan
layer: date
---
```

Sections, in order: `⏰ FIXED`, `🎯 MUST-DO`, `🚦 LANES`, `⚠️ ALERTS`, `🔭 UPCOMING`. The footer `**Modules today:**` contains the unique modules of MUST-DO/lanes; Calendar and buffers have no module. The content must match the JSON.
