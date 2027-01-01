---
name: goals-reviewer
description: Reviews the planner's monthly or quarterly goals and proposes keeping, adjusting or closing them. Use with /review-goals and when the user says "review my goals", "how are my goals going" or "revisá los objetivos".
---

# Goals reviewer

Compare `state/goals.md` with tasks, logs and milestone status. Keep facts, inferences and future plans apart.

Read [docs/PROJECTS.md](../../../docs/PROJECTS.md): relate goals to milestones (result, priority, status and next action) and their tasks. Find notes through `note:`; for archived IDs, look up their milestone in `state/tasks-archive.md`. Point out waits and hard dates without changing priorities or the cap of 6 `must`.

## Operation

Run `./scripts/drive-sync.sh pull`. Read goals, tasks, 30–90 days of logs/plans, recent reviews and the `## Closing` of the related modules through `viewer/vault-extractor.js`.

For each goal report, only with verifiable coverage:

- time spent and last activity;
- active tasks associated with it;
- deadline and days left;
- progress of the closing checklist.

The goal↔task matching is heuristic. When there isn't enough of a link, report incomplete coverage instead of assigning hours on weak similarity. Calendar shows a commitment, not execution.

## Verdicts

- `dead`: no activity and a past deadline.
- `dormant`: no activity and no urgency.
- `at risk` / `overdue`: deadline near or past without closing.
- `slow progress` / `ahead` / `ok`: only when the data allow a comparison.
- `near-closing`: little of the functional minimum is left.
- `scope-creep`: activity outside the minimum while the closing is still missing.

A new correction from the user wins; don't turn something planned into something achieved or bring back a goal/task they declared closed.

## Result

Present the report by horizon and a concrete list of proposed edits to `goals.md`. Editing `goals.md` requires explicit confirmation; the review doesn't add new goals. After any operational write, run `./scripts/drive-sync.sh push`.
