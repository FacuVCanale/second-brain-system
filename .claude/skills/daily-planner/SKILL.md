---
name: daily-planner
description: Generates the planner's daily board with what is mandatory and, on explicit request, what the user can get ahead on; it also redoes the day or the week in the chat. Checks the time and the calendar before every plan, works out the real logistics (travel, meals, a nap) and verifies each pending item and meeting in its source. Use with /plan-today and when the user says "plan my day", "what do I do now?", "how does the day look", "how does the week look from today", "rearrange the afternoon", "fit in the gym/a nap", "when do I do X", "find me a slot in the next N days", "what matters most?", "I already did X", "that's done", "what do I do after this?", "what's next?", "armame el día", "qué hago ahora?", "cómo queda la semana", "reordená la tarde", "buscame un hueco", "qué es lo más importante?", "ya hice X", "qué sigue?".
---

# Daily planner

Generate a decision board, not a task schedule. Hours belong to fixed commitments; flexible work is prioritized without forcing it into slots.

Read [docs/PROJECTS.md](../../../docs/PROJECTS.md): it defines milestones, priorities and the two questions. This skill doesn't change priorities or move milestones.

## Operational contract

1. Run `./scripts/drive-sync.sh pull`.
2. Run `python3 scripts/check-tasks.py` (see "Alerts from the check").
3. Invoke `archiver` before planning and resolve its pending questions.
4. Read `state/tasks.md`, `goals.md`, `context.md`, recent logs, Calendar for today + 6 days and the relevant vault notes through `viewer/vault-extractor.js`.
5. Always write `plans/YYYY-MM-DD.md` and `.json`, consistent with each other.
6. Run `./scripts/open-viewer.sh`, inspect the rendered plan and fix visible problems.
7. Run `./scripts/drive-sync.sh push`.

## Alerts from the check

`scripts/check-tasks.py` looks at `state/tasks.md` without an LLM: cited issues and PRs that are already closed, merged PRs that name a task, broken `depends:`, overdue items, waits of more than 14 days and active milestones without `closes when:` (if it says "—", the user decided it has no closing for now, and nothing is missing).

- Each alert goes on the board as one line in `alerts[]`, with what has to be done: `deadline` for overdue items, `blocker` for waits and dependencies, `loose-end` for the rest. If there is already an alert for that milestone or task (wait, due date), add it there, without repeating it.
- A closed issue or a merged PR is a clue, not a closing: verify it like any pending item (below) before archiving.
- What the script says it couldn't look at (no network, no `gh`) goes in one line. If it exits ≠ 0, continue with the plan and put the error as an alert.
- If the latest `reviews/weekly-cleanup-*.md` doesn't have the line `status: applied`, add a `loose-end` alert: "cleanup of <date> pending to apply". It is applied with the `weekly-cleanup` skill. Older ones are `reviews/limpieza-semanal-*.md` with `estado: aplicada`, and count the same. If there is no file at all, nothing.

## Before every plan, and every answer that depends on the moment

This applies to `/plan-today` and to every time the day or the week gets redone in the chat, or the user is told "now do X":

1. **The time**: `TZ=America/Argentina/Buenos_Aires date '+%a %d/%m %H:%M'`. To compare it with an event in another zone, convert both to the same one. Hours can go by between one message and the next: check it in every answer, not once per session. What already happened isn't planned or advised ("until the 16:00 meeting" at 15:50 is no use); the plan starts at the current time.
2. **The day's calendar** (and the next 6 days if the week is being discussed), with the Calendar connector. Every class, meeting or appointment comes from there with its time and title; never from memory or from what was discussed on another day.
3. **What the user said in the conversation** overrides older sources (they already did it, it already happened, it's off, the time changed).

Use America/Argentina/Buenos_Aires for the plan's date and `generated_at`, even if the machine is in another zone. Calendar blocks carry the time in the event's zone, stated if it isn't Buenos Aires; if a delivery has a time, write it in that same zone.

## Reconcile before prioritizing

The user's newest, most explicit update wins over earlier sources. Reconcile tasks with logs, the current plan and the state of the vault. Calendar contributes commitments and deadlines, but something being there doesn't prove a task was completed.

- Don't bring back tasks the user declared done, or add "check it" as a substitute.
- An edit of the plan is a delta: keep the items it doesn't mention, unless there is a real incompatibility; explain that exception in one line.
- Hard deadlines require explicit evidence: the user's word, `tasks.md`, Calendar or a commitment documented in the vault note. Vault and repos can contribute state and tactics; don't deduce deadlines from activity or vague mentions.
- Select by the mode requested; spare capacity or a goal doesn't justify adding lower priorities to the default plan.

## Pending items and meetings, verified in their source

- **A pending item is checked before listing it.** Before putting a task on the board or saying it is missing, look for whether it is already done: the `## Current state` or `## Closing` of the vault note, the repo (commits, the file delivered), the email or the chat. A `done` in the log alone is a clue: confirm it in another of those sources or ask. If it is done, archive it (`archiver`) and report it in one line, without asking the user whether to close it. Only if it is a complex task and it isn't clear whether it finished, changed or turned into another one, ask them in a few lines. If the user says something is done, verify it in that source and close it right away; where it can't be verified, take their word for it.
- **A meeting goes in if it is the user's.** In a calendar marked as a team's in `## Calendars` of `state/context.md`, an event goes in as the user's meeting only if they are listed as a guest or the project's note says so. If not, it goes in as "<calendar>, busy (your invitation isn't listed)" or doesn't go in. The meeting's name is the event's title; don't guess which meeting it corresponds to.
- **A logistical fact comes from a source or doesn't go in.** Where it is, what you have to go with, how it is presented, what to bring: each with its source (the announcement, the email, the event). What the agent adds on its own is stated as a suggestion and why, never as a requirement.

## Relevant sources

The calendars to read are the ones in `## Calendars` of `state/context.md`. If one only gives free/busy, the block goes in as "<calendar>, busy" without making up the title. If that section is missing, list the calendars available and ask which ones count. Use the Google Calendar connector available (in Claude, `mcp__claude_ai_Google_Calendar__list_events`; in Codex, the equivalent you find). Identify the exact calendar before reading; if a source is missing, point out the coverage without making up events.

Read the `## Closing` of the candidate modules to push the pending minimum and detect scope creep. Run scouts only for repos tied to candidate code tasks when the repo's state could change the priority or the next step. A day without code tasks doesn't require exploring repos.

The items in `## Daily habits` of `state/context.md` go into MUST-DO every day, both by default and in ahead mode, even with no mandatory milestones. They are fixed board items without a time, marked `[Habit]` in the title and with `why: Daily habit from context.md`. They aren't tasks, don't require a milestone or priority and don't count toward the cap of 6. Don't give them a `task_id`, a `module` or a made-up due date, and don't copy them to `tasks.md` or to lanes. Read the current list from the context.

## The two questions

- By default (`/plan-today [date]`), "what do I have to do?": `must_dos` contains the next actions of active `must` milestones and every task or milestone with a hard date between the plan's date and six days later, of any priority. Include overdue ones too, with an alert. Order by date, undated ones at the end, and deduplicate the same action by ID.
- If a milestone is due, propose its concrete next action with the milestone's date; a task with its own date goes in by its ID. Use the task's ID if the next action unambiguously matches it; otherwise keep the milestone's identity in the title/reason and leave out `task_id`, without making up tasks. The same applies to the next action of a `must` with no due date in the window.
- `deadline` is the date of the action itself. If the next action is a step before the delivery (reading the instructions, gathering data), the milestone's date goes in `why` and the action has no `deadline`.
- "What can I get ahead on?" requires an explicit request such as `/plan-today ahead [date]`. Keep MUST-DO and alerts and add `lanes`: next actions that can be carried out from `should` milestones, then `could`, without repeating MUST-DO actions. Within each priority, order by date.
- In the default mode, `lanes: []`; the Markdown section says that getting ahead wasn't requested. If there are no mandatory milestone actions, keep the daily habits in MUST-DO; it is only empty if there are no habits either. Don't fill it with other milestones.
- Each waiting `must` carries a single alert with the milestone's name, who/what it waits on and the `since` from its metadata. If the date is missing, write `since: unknown`. An action that is waiting or has an open dependency doesn't go into MUST-DO or lanes: if it is due in the window or overdue, generate an actionable alert to chase/unblock it, without making up who is responsible.
- A task can be waiting even if its milestone is still `active`: `— waiting on <who> (<what>) since YYYY-MM-DD`, before `(id: …)`. It doesn't go into MUST-DO or lanes, not even as the milestone's next action. It goes in as a `blocker` alert (who to chase, what and since when) only if it has waited more than 14 days, or if it is due in the window or already overdue. If it is the same wait as the milestone's, a single alert.
- Unsorted and paused milestones aren't candidates. Point out an exceeded cap as an alert; the user decides the priorities.

## Structure of the board

- `blocks[]`: only Calendar and buffers, with `start`/`end`. `attention` is `full` by default, `partial` or `passive`.
- `must_dos[]`: mandatory actions by the criteria above and daily habits, without a time.
- `lanes[]`: only in ahead mode, without a time.
- `alerts[]`: deadline, loose end, scope creep or blocker.
- `upcoming[]`: commitments with a date in the next few days.

The Markdown uses the five equivalent sections and the modules footer. Wikilinks only in Markdown; the JSON uses raw slugs. Read [references/plan-schema.md](references/plan-schema.md) before writing the files.

## The real day

On the board, travel and meals next to a Calendar block go in as `buffer`; gym, nap and meals with a time go in `blocks` only if the user fixed them. The day with every hour in it is given in the chat, not written to `blocks`.

The board doesn't schedule flexible work, but when the user asks for the day with hours (or the plan has Calendar blocks back to back) the blocks have to be doable:

- **Travel**: from home to each place and back, with what has to be taken along (gym clothes, the laptop). If something forces a trip back home, the plan says so. Use the routes and times already in the vault (`Projects/`); if there are none, an explicit margin.
- **Eating**: each meal with its full time, including cooking, eating and cleaning up, and with what is at home (without assuming something is there).
- **Nap, shower, rest**: the nap gets its block if the user has been taking one (it shows up in recent plans or logs, or they mentioned it); when in doubt, offer it in the plan, don't leave it out. After the gym comes the shower. Eating, resting and having a good time with people are part of the day, not gaps to fill with tasks.
- **What the user proposes** about their own day (the order, where they take a meeting) is taken as is; point out only a real clash.
- Gate before showing it: does each block start after the current time and after the previous block plus travel? Is there food at the hours it belongs?

## Prioritization

- **Before saying what matters most**, look at all the `must` milestones in `state/tasks.md` (from every project) and their dates, not only the topic of the conversation. This also applies when the agent, in the middle of another task, proposes what comes next.
- **A travel purchase** (ticket, bed) goes on the board as **outbound and return together, with the total for the pair**, and the bed at the same time. Don't buy a single leg on its own. If there is a travel skill, it works out the detail.
- **A window asked for is the window**: "in the next 5 days" searches only there; if there is no slot, say so, and only then offer something outside it.
- **The week is shown day by day from today**, with the time of the place where the user is (`## Place and time zone` in `state/context.md`), what is fixed on each day and what goes in each one, without planner or agent jargon.

Within the mode's selection, consider dates, dependencies, the load of the next seven days and progress toward `## Closing`. Goals and scouts contribute tactics without replacing the confirmed priorities.

- Estimates and dependencies are used only when known. Don't require an energy field or fill in default durations on the tasks.
- If the load exceeds capacity, point out the conflict in the alerts without cutting mandatory MUST-DOs or lowering priorities.
- A `full` event allows no concurrency; `partial`, only light compatible work; `passive` allows work compatible with the commitment. Evaluate the concrete action, without inferring an energy field. `lanes[].concurrent_with` refers to the `id` of the Calendar block.
- If normal capacity isn't enough and there is a deadline within 24h, explain the conflict and propose an urgency override. `state/context.md` says whether to extend the night or start the morning earlier; without that, ask. Since the board doesn't schedule flexible work, record the decision/cost without making up time blocks.

Each MUST-DO includes `why`; each lane, `note`; every postponement, an ISO date and a reason. Don't make up schedule precision or completion.

## Calibration

Run `node scripts/calibration.js --days 30`. Use its factors by category only when there is enough observed data; with a small sample, say so. For categories without evidence, apply the guide by type in `## Calibration` of `state/context.md` according to the concrete action, not the project: a coursework delivery isn't research because it belongs to an academic project. If the action's type isn't clear, don't apply a factor and say so in `calibration_notes`.

Calibration informs the load when there are estimates; it doesn't change the selection by priority/date or justify a scalar `calibration_factor`. The runtime learns from historical estimates present in `blocks`; don't claim it measures flexible items automatically.

## Closing

Gates before showing it (in `/plan-today` and in every replan in the chat):
- Did I check the time in this answer, and has nothing I propose already gone by?
- Is each meeting and class in the calendar with that time and that title, and is it the user's?
- Did I verify each pending item as open in its source?
- Does each logistical fact have its source, or is it stated as a suggestion?
- Are travel, meals with their cleanup and the nap, if it applies, in there?

Show the same board you saved. Point out only material decisions, missing data and real conflicts. The plan is finished when both files exist, their content matches and the viewer shows the right target.
