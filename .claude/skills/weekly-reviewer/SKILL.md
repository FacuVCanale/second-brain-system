---
name: weekly-reviewer
description: Reviews a closed week of the planner and proposes adjustments based on logs and verifiable progress, with an audit of the user's corrections to the agents (counts by topic and by skill, trend, ones repeated although already written down, patches to skills and new lessons). Use when the user asks for "review the week", "do the weekly review", "/review-week", "how did my week go", "what did I correct you on this week", "what corrections were there", "are the skills bringing the corrections down?", "revisá la semana", "hacé la review semanal", "cómo me fue esta semana", "qué me corregiste esta semana".
---

# Weekly reviewer

Generate `reviews/YYYY-WW.md` with an honest reading of execution, goals and milestone closings.

Read [docs/PROJECTS.md](../../../docs/PROJECTS.md) to interpret projects, milestones, priorities and statuses.

## Sources

Run `./scripts/drive-sync.sh pull`. Read the seven days of `plans/*.json` and `log/*.json`, current tasks/goals and the related notes through the slug in `note:` and `viewer/vault-extractor.js`. Check the task archive to resolve completed IDs.

## Metrics with explicit coverage

In the board, `blocks[]` contains only Calendar/buffers. Planned work lives in `must_dos[]` and `lanes[]`, without a duration. So:

- `completion_rate`: compute it only over planned items with a `task_id` that can be linked unambiguously to logs. Give numerator, denominator and coverage. Without enough coverage, don't publish a total percentage.
- `plan vs actual`: compare minutes only where there is a valid estimate. Don't derive `planned_min` from Calendar or make up a duration for lanes.
- Calibration: report by category when there are estimate/actual pairs; don't recommend a global scalar factor.
- Calendar proves commitments, not completed tasks.

The real log, the activity linked to goals and the progress in `## Closing` are the main signals.

## Analysis

- Go over all of `## Unsorted` and propose how to spread it across existing or new milestones, with project, priority and status. The user confirms proposed priorities and any new `must`. Don't write those changes from this skill: leave the proposals ready for `capturer`.
- Count active and waiting `must` milestones: cap of 6. If it is exceeded, or you propose adding one without room, ask the user which one comes down; don't decide it by activity, load or goal.
- Go over the waits of any priority, on milestones (`status:`) and on tasks (`— waiting on <who> (<what>) since YYYY-MM-DD` on their line): more than 14 days after that date, point out who/what is missing and propose chasing it or making a decision. If the date is missing, report `since: unknown`, without inferring how old it is. Blockers with a hard date deserve an alert even if they are less than two weeks old.
- Hours and results per goal with a verifiable link; say they had no activity when that is the case.
- Distribution by day/category only if the pattern has enough basis.
- For each milestone that can close: items that moved forward, the minimum left and possible scope creep.
- A milestone with no open tasks: if it met its `closes when:`, `archiver` archives it without asking; if not, propose deciding between closing it and a new next action, without closing it for lack of tasks.
- A correction from the user wins. Don't bring back work declared done or turn plans into achievements.
- The task-by-task check is done by `weekly-cleanup` (Sundays, `reviews/weekly-cleanup-*.md`; older ones are `reviews/limpieza-semanal-*.md`). If the latest hasn't been applied, say so; don't repeat that work here.

## Corrections of the week

Only if `## Own tools` in `state/context.md` defines a corrections auditor (a script that reads the week's sessions and counts what the user corrected the agents on). If there isn't one, leave this section out. Before writing the review, run its command (one `claude -p` per week; it takes a few minutes), with the flags given there or in its `--help`:

```bash
caffeinate -i python3 <auditor.py> <week flag> <YYYY-WW> <output flag> <repo>/reviews/
```

`<YYYY-WW>` is the closed week under review (Monday to Sunday, ISO); on a Monday it is the previous one, not the one starting. `<repo>` is the root of this repo (absolute). It leaves a `.md` and a `.json` for the week in `reviews/` (`corrections-YYYY-WW`, or the name the auditor uses); the trend comes from the `.json` files of earlier weeks in `reviews/`. If it exits ≠ 0, don't make the section up: write the review without it and say that the audit failed, with the error.

In `reviews/YYYY-WW.md` add the section `## Corrections of the week`, copied from the audit's `.md`, without rewriting the numbers:

- The counts by topic and by skill, with the trend against earlier weeks.
- The ones repeated although already written down (candidates for a guard), with the file and line where the rule already was.
- The proposed patches (`skills/<x>/SKILL.md:NN` and the new text); the ones marked with ⚠ go in as "to review".
- The new lessons proposed (file and rule).
- The link to the full audit: `[corrections-YYYY-WW](corrections-YYYY-WW.md)`, with the name of the file it left.

## Output

Use the frontmatter `kind: review`, `layer: date`, the ISO period, quantified findings with their limits and actionable suggestions. Wikilinks only to existing modules/topics/goals; never to tasks or dates. Footer: `**Modules touched:**` with unique modules derived from linked plans/logs.

Don't edit goals or tasks from this skill. Run `./scripts/drive-sync.sh push` after writing the review.

When you finish, offer to record the new lessons in `~/second-brain/Brain/Lessons/` (you write them only with the user's OK) and make clear that the patches to skills are proposals: another task applies them with the user's OK, not this review.
