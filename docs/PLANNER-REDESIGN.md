# Planner redesign: implementation spec

The board follows real work (multitasking, work that comes up and milestones that expand). [PROJECTS.md](PROJECTS.md) defines the organization into projects/milestones, the priorities and the selection of actions; this document describes the technical surfaces of the board and the viewer.

## Don't-break-it principle

The viewer (`viewer/viewer.js`), `serve.js:computeStats`, `stats.js`, `weekly-reviewer` and `scripts/backfill-graph.js` depend on `plan.blocks[]` with `start`/`end`. **Every schema change is ADDITIVE**: `blocks` stays (anchors with a time) and new top-level arrays are added. The viewer ignores keys it doesn't know → nothing breaks. New rendering = additive change.

---

## Feature 1: Automatic logging from git  ✅ (base)

**What:** a new mode of `/log` that reads the day's commits in the repos and proposes the entries (task_id, real time window estimated from the span of the commits, notes from the messages). The user confirms/edits → upsert.

**Artifacts:**
- `viewer/log-utils.js`: takes `upsertEntry` + `regenLogMd` out of `serve.js` (kills the duplication; `serve.js` `require`s it). The byte-identical contract is preserved.
- `scripts/git-day-scan.js`: `node scripts/git-day-scan.js YYYY-MM-DD` → JSON `{date, generated_at, proposals:[{repo, task_id, module, commits, first, last, time_spent_min, status, notes, estimated, github?}]}`. Time = commit sessions (split when more than 90 min go by) plus a fixed cost per GitHub event, always marked as estimated.
- `state/repo-map.json`: mapping `repo → {task_id|task_id_template, module}`. Editable. A repo without an entry uses `default_template`.
- `logger/SKILL.md`: 4th invocation mode: `git`. Behavior = like `/log` (it does curate the brain).

**Mapping repo→task_id (`state/repo-map.json`, private).** Example:

```json
{
  "author_emails": ["you@example.com"],
  "repos": {
    "aurora-backend": { "task_id_template": "ad-hoc-backend-<date>", "module": "aurora-backend" },
    "faro": { "task_id": "faro-launch", "module": "faro" }
  },
  "default_template": "ad-hoc-<repo>-<date>"
}
```

## Feature 2: Plan = hybrid decision board

**What:** a board with `⏰ FIXED` (Calendar with a time) · `🎯 MUST-DO` (next actions of active `must` milestones and hard dates in today + 6 days or overdue) · `🚦 LANES` (only on an explicit request to get ahead: `should`, then `could`) · `⚠️ ALERTS` · `🔭 UPCOMING`. Actions that are waiting/blocked go to actionable alerts; each waiting `must` shows who/what and since when according to its metadata. Repo scouts contribute tactics only when the state of a candidate repo can change the decision.

**Additive schema of `plans/*.json`:**
- `blocks[]`: **only FIXED anchors** (calendar with a time) + buffers. Keeps `start`/`end` → viewer/stats don't break.
- `must_dos[]`: `{title, task_id?, module?, deadline?, why, tactical?}` (no time).
- `lanes[]`: `{lane, title, task_id?, module?, concurrent_with?, note}` (no time).
- `alerts[]`: `{kind: deadline|loose-end|scope-creep|blocker, text}`.
- `upcoming[]`: `{date, text}`.
- `repo_scouts[]` (optional, debug): summary per repo.

Plans from before the repo was in English use `carriles`, `alertas`, `proximos_anclas`, `cabo-suelto` and `bloqueador`; whoever reads a plan normalizes it with `vocabulary.json`.

**Surfaces:** `daily-planner/SKILL.md`, `references/plan-schema.md`, `viewer/viewer.js`, `styles.css`, `examples/plan.example.json` and CLAUDE.md. Hard deadlines require explicit evidence from tasks, Calendar, the user or a commitment documented in the note; scouts contribute context and tactics.

## Feature 3: Tracking the closing of open milestones

**What:** a new `## Closing` section in the module notes of open milestones. It separates the **functional minimum to close** (curated, stable criteria) from scope creep.

**New anatomy of a module note** (order): `## Current state` → **`## Closing`** → `## Learnings` → `## Knowledge (Brain)` → `## Active tasks`.
- `## Closing` contains: "**Functional minimum:**" (what defines closed) + a `- [ ]/[x]` progress checklist. The frontmatter gains `status: closed` (besides `active`/`dormant`).
- **Who maintains it:** defines the minimum → capturer/onboarding. Progress → logger. `status: closed` → archiver/logger with all the associated milestones closed (by meeting their `closes when:` or by the user) and a complete checklist. `## Active tasks` is regenerated from the milestones whose `note:` points to that note: name, priority and status, with their open tasks below.

**Changes in skills:**
- `capturer` + `onboarding`: add `## Closing` to the template of a new module note.
- `logger`: update the `## Closing` checklist along with `## Current state`.
- `daily-planner`: read `## Closing` to guide the tactics of the actions selected by priority/date and to alert on scope creep.
- `goals-reviewer`: `near-closing` / `scope-creep` verdict.
- `archiver`: tell `closed` (minimum reached) from `dormant` (0 tasks through inactivity).
- `weekly-reviewer`: report progress toward closing.

---

## Viewer design: editorial BRIEF (keep it, don't go back to a "dashboard")

The user rejected the dashboard look (colored cards, badges, a grid with gaps). The viewer is **what an assistant hands you for the day**: an editorial brief. Firm rules:
- **A single column** (~720px, like a document), monochrome slate, 1px dividers, no colored cards, typography in the lead, plenty of air.
- **Order:** header (large date + summary of the day) → **Your day** (agenda) → **What matters** (must-do) → **In parallel** (lanes) → **Watch out for** (alerts) → **Coming up** → **Notes**.
- **Human labels** (not "MUST-DO/LANES"), no emojis. Numbers in mono/tabular.
- **Description on open:** items in "What matters" and "In parallel" collapsed = only title + meta + a `+/−` toggle; on click they open the description + the logging form (`.loggable[data-task-id]`).
- **Alerts:** a dot by severity (no chips). **Lane per project.**
- Zero-dep (vanilla).
- **`/plan-today` opens the viewer by itself** → `scripts/open-viewer.sh`.
