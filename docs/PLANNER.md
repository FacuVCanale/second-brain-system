# The planner

A personal planning system with Claude Code. It organizes projects, milestones with a finite result and their tasks, and tells what is mandatory from what you can get ahead on. The model and the format of `state/tasks.md` are in [docs/PROJECTS.md](PROJECTS.md).

It includes a local web viewer with the day's plan in a single column, the projects view (each milestone with its "closes when" and its waits), the time log per task and the statistics for the last 30 days.

It is the operational half of the [system](../README.md). The other half, the Obsidian vault where durable knowledge lives, is explained in the [guide](guide.en.md). The planner also works without a vault: in that case the milestones carry `note: —`.

## How it works

1. Three files live in `state/`, edited by you or by the skills when you tell them something: `tasks.md` (projects, milestones and tasks; Unsorted at the end), `goals.md` and `context.md`. Each milestone has a priority: `must`, `should` or `could`. There is a cap of 6 `must` milestones, including the ones that are waiting; you decide which one comes down if you need to add another.
2. In the morning you run `/plan-today` → it generates `plans/YYYY-MM-DD.{md,json}` with next actions of active `must` milestones and hard due dates in the next 7 days or overdue. It also brings every daily habit in `context.md` as a MUST-DO marked `[Habit]`, even with no mandatory milestones: they aren't tasks and don't count toward the cap of 6. Waits/blockers go to alerts with who is responsible and the start date. `/plan-today ahead` adds actions from `should` and then `could`, without repeating what is mandatory and keeping the habits.
3. During the day you tell the agent what you did or what changed, and it redoes the day in the chat with the current time and the calendar. What is already done is verified in its source and closed without asking. You also open `localhost:5173` (viewer) or use `/log` from the chat to record how long each task took you.
4. The review compares estimates with actual times when there is enough data by category; it doesn't make up a duration for each action.
5. If you install the weekly cleanup (on a Mac, with Claude), on Sundays it leaves a proposal of what to close, update or move to waiting, with its evidence. Once a week you run `/review-week`; once a month, `/review-goals`.

## Setup

You need [Claude Code](https://www.anthropic.com/claude-code), Node 18 or later and Python 3.9 or later. The rest is optional: `gh` (PRs), `rclone` (Drive), `wacli` (WhatsApp), `ffmpeg` (meeting audio).

```bash
git clone https://github.com/FacuVCanale/second-brain-system.git
cd second-brain-system
scripts/local.sh
```

That opens it with a model on your own machine, which has to be running already: [which model runs it](setup.en.md#which-model-runs-it). With Claude, the last line is `claude`.

Clone it in a folder that holds only repos (for example `~/code`): logging from git and the weekly cleanup look at the ones next to it, and the cleanup gives Claude read access to that whole folder.

Inside Claude Code, run:

```
/onboarding
```

First it asks what you want to install: "just the planner" is enough. Then it takes you through the questions to fill in `state/context.md`, `state/goals.md` and `state/tasks.md`. With that, run `/plan-today` and you have your first plan. The vault, the agent and the sources are in the [full setup](setup.en.md).

For the viewer (in another terminal):

```bash
node viewer/serve.js
```

And open http://localhost:5173.

### Manual setup (alternative)

If you prefer to edit the files yourself:

```bash
cp examples/tasks.example.md state/tasks.md
cp examples/goals.example.md state/goals.md
cp examples/context.example.md state/context.md
cp examples/config.example.json state/config.json
cp examples/repo-map.example.json state/repo-map.json
cp examples/chats.example.txt state/chats.txt
```

Edit each one with your real data. You need `repo-map.json` only if you are going to log from git, and `chats.txt` only if you use WhatsApp.

### If you already had it

On 2027-01-02 the repo went from Spanish to English, and what you had installed keeps the old names. After a `git pull`, run `python3 scripts/setup.py`: it says what stopped working and how to fix it.

If yours is called `cc-life-planner`, it is the same planner, with the same git history, and the old link redirects here. In your usual folder, `git pull` brings it (to leave the new link in place: `git remote set-url origin https://github.com/FacuVCanale/second-brain-system.git`): your data and the sync stay the same, because no folder moved. What was renamed has to be installed again, as the list below says. If you cloned before the history was rewritten (2026-12-31), `git pull` will fail and you have to clone again:

- **With Drive:** run `./scripts/drive-sync.sh pull` in the old folder, and `./scripts/drive-sync.sh resync` in the new one, without copying anything. A copy gets today's date and would win over whatever another machine uploaded later.
- **Without Drive:** copy `state/`, `plans/`, `log/` and `reviews/`, and remove the `"drive"` line only when you set it up.
- Once your data is in the new folder, the skills, the hook, the Sunday cleanup and the vault's link still use the old one. `python3 scripts/setup.py`, run in the new one, lists them and gives you the command that brings them over.

**If you changed something in the code**, such as the time zone, `git pull` stops so as not to overwrite it, or leaves you with conflicts (`git merge --abort` gets you out, or `git rebase --abort`). Save your version in a branch and go to the new one:

```bash
git add -A && git commit --allow-empty -m "My version" && git branch my-version && \
  git fetch https://github.com/FacuVCanale/second-brain-system.git main && git reset --hard FETCH_HEAD
```

Your data isn't in git, so this doesn't touch it. If you did put it in git, it leaves the folder too, and `git checkout my-version -- state plans log reviews` brings it back. Everything of yours that was in the repo's folder is in `my-version`, including new files such as a command you wrote: `git diff HEAD...my-version` shows it. Ask the agent to change the time zone again and to bring over the rest. If it says that `my-version` already exists, nothing was lost: use another name. In a fork, the next push needs `--force-with-lease`.

**If your data is in Spanish**, there is nothing to migrate. The repo is now in English, but the scripts read your files as they are: `vocabulary.json` lists each English word with its Spanish equivalent, and the agent keeps writing in the words each file already uses. What did change:

- **The names of commands, skills and scripts.** `/plan-hoy` is now `/plan-today`, `/capturar` is `/capture`, and so on: the [full list of commands](#commands) is below. The links to the skills, the hooks and the weekly cleanup you had installed point to names that no longer exist: run `python3 scripts/setup.py agent` and [install the cleanup again](#checking-and-cleaning-up-tasks). `python3 scripts/setup.py` tells you which old ones are left and how to remove them. To keep a command in Spanish, add a `.md` file of your own in `.claude/commands/` that says to follow the one in English; not a link, because Claude Code treats a link and its file as one command and hides the other name.
- **Two files have an English name.** `state/entrada.json` becomes `state/intake.json` by itself, the first time `/intake` runs; the old one is no longer used. `state/tasks-pausadas.md` can stay as it is, or be renamed to `state/tasks-paused.md`; don't keep both.
- **The log is written with English headings.** When you log something on a day whose `log/*.md` was in Spanish, that file is written again in English. Nothing is lost: it comes out of that day's JSON.
- **The variables of the closing reminder.** `VAULT_AL_DIA_VAULT` and `VAULT_AL_DIA_ESTADO` are now `VAULT_HOOK_VAULT` and `VAULT_HOOK_STATE`. The old ones are ignored.

If you use the planner on several machines, run `git pull` on all of them before the next `/intake`: one that stays on the old version keeps its own memory in `entrada.json` and goes over things the other one already filed. If the viewer was open, `bash scripts/open-viewer.sh` starts the new one.

## The intake

`/intake` gathers what is new in each source and sends it to the vault or the planner. Whatever isn't installed is skipped.

| Source | What it needs |
|---|---|
| Meetings | the Yogurt app on the Mac: `input/yogurt.py` reads its local database, without writing |
| WhatsApp | [`wacli`](https://github.com/openclaw/wacli) linked, and `state/chats.txt` with the chats allowed: `JID | name`, one per line (the JID comes from `wacli chats list`) |
| Calendar and mail | Claude as the model, and its connectors; mail, also from Chrome |
| Vault inbox and Unsorted | nothing. A meeting is recognized as already written up by `yogurt: <id>` in its note's frontmatter |

`python3 input/intake.py status` says how far each one has been processed.

## Commands

| Command | What it does |
|---|---|
| `/onboarding` | Installs what is missing and loads your data, step by step. Start here. |
| `/plan-today [ahead] [YYYY-MM-DD]` | Answers what you have to do; with `ahead`, it adds what you can get ahead on. Writes `plans/*.md` and `plans/*.json`. |
| `/overview` | Tells you how everything is going, not only the planner: what was left unresolved, today and the next 7 days. It doesn't schedule. Gathers tasks, calendar, vault, PRs and, if you set them up, chats and agents (`overview` skill). |
| `/intake` | Processes what is new in every source (meetings, WhatsApp, calendar, mail, Inbox and Unsorted) and sends it to the vault or the planner (`intake` skill). |
| `/process-inbox` | Empties the vault's `Inbox/`: each capture goes to its person, company, project or meeting (`second-brain` skill). |
| `/capture <text>` | Places the action in a milestone; confirms proposed priorities and respects the cap. What still has to be placed stays in `## Unsorted` in `tasks.md`. |
| `/archive` | Archives finished tasks and milestones with no open tasks that met their `closes when:`; if they didn't meet it, it asks. |
| `/log [text]` | Records the day's progress in `log/YYYY-MM-DD.json`. |
| `/review-week` | Weekly review: progress vs goals, suggestions for the next week. |
| `/review-goals` | Monthly/quarterly review of `goals.md`. |

## Skills

The skills live in `.claude/skills/` and hold the methodology Claude Code uses when each command is invoked. The plan's format is in [plan-schema.md](../.claude/skills/daily-planner/references/plan-schema.md). The board keeps five sections: fixed items with a time, MUST-DO without a time, lanes (empty unless you ask to get ahead), alerts and upcoming.

Finished tasks are saved with their line in `state/tasks-archive.md`; closed milestones, with their complete heading and metadata. Paused milestones live in `state/tasks-paused.md`. The detail and the history go to the vault note linked through `note:`; its `## Active tasks` section is derived from the milestones that refer to it. `task-module-map.json` is historical and plays no part in the skills.

## Checking and cleaning up tasks

- `python3 scripts/check-tasks.py` marks what went stale in `state/tasks.md`: closed issues, PRs that name a task, broken `depends:`, overdue items, long waits and milestones without `closes when:`. It uses no LLM and writes nothing. `/plan-today` runs it at the start.
- `scripts/weekly-cleanup.sh` (macOS only) runs on Sundays at 06:00 (in the `cleanup_timezone` of `state/config.json`) and leaves `reviews/weekly-cleanup-YYYY-MM-DD.md`; you apply it in the chat with the `weekly-cleanup` skill: what is already done is closed directly and you approve the rest. It uses `claude -p`, read-only, so it consumes quota. `--dry-run` says what it would decide now. Log in `~/Library/Logs/planner-weekly-cleanup.log`. On macOS you install it like this, from the root of the repo (and reinstall it the same way if you moved it):

  ```bash
  mkdir -p ~/Library/LaunchAgents
  P=~/Library/LaunchAgents/com.second-brain-system.weekly-cleanup.plist
  sed "s#__REPO__#$PWD#; s#__HOME__#$HOME#g" scripts/launchd/com.second-brain-system.weekly-cleanup.plist > "$P"
  launchctl bootout gui/$(id -u)/com.second-brain-system.weekly-cleanup 2>/dev/null
  launchctl bootstrap gui/$(id -u) "$P"
  ```

  If you had installed it under its old name, remove that one first. The new one knows when the old one last ran, so it doesn't repeat this week's:

  ```bash
  launchctl bootout gui/$(id -u)/com.cc-life-planner.limpieza-semanal 2>/dev/null
  rm -f ~/Library/LaunchAgents/com.cc-life-planner.limpieza-semanal.plist
  ```
- Tests: `python3 -m unittest discover -s scripts/tests` and `node --test viewer`.

## Google Calendar integration

`/plan-today` reads your events for the day through the Google Calendar MCP (if it is set up) and respects them as blocks that don't move. Which calendars it looks at, and which ones belong to a team, goes in `## Calendars` of `state/context.md`. You connect it once, at [claude.ai](https://claude.ai/customize/connectors), and it needs Claude as the model.

The dates in the files use Buenos Aires time (`America/Argentina/Buenos_Aires`, `-03:00`), fixed in skills and scripts. If you live in another zone, replace both across the whole repo, and also the `3 * 3600 * 1000` in the `.js` files (those are the three hours, in milliseconds).

## Structure

```
state/      tasks.md, goals.md, context.md,             (gitignored)
            tasks-archive.md, tasks-paused.md,
            config.json, repo-map.json,
            chats.txt, intake.json
plans/      YYYY-MM-DD.{md,json}                        (gitignored)
log/        YYYY-MM-DD.{json,md}                        (gitignored)
reviews/    YYYY-WW.md, weekly-cleanup-*.md             (gitignored)
examples/   templates with fake data                    (committed)
input/      intake.py and one reader per source         (committed)
viewer/     Node server + vanilla frontend              (committed)
.claude/    commands + skills                           (committed)
```

## Privacy

Every file with your personal data (`state/`, `plans/`, `log/`, `reviews/`) is in `.gitignore`. The repo is public, but your data never goes into it. It leaves your machine only if you turn on the Drive sync, or through the model if you use Claude. Only templates, the viewer's code and skills are committed. What the skills and scripts need to know about you (calendars, place, project names) they read from `state/`, not from the code.

## Sync between devices (optional)

It comes turned off (`"drive": false` in `state/config.json`). Once it is set up, the operational data syncs through Google Drive with rclone: `./scripts/drive-sync.sh pull` when you start a workflow and `./scripts/drive-sync.sh push` when you finish. The vault's notes live in the vault; there is no need to move the operational data. See [`docs/SYNC.md`](SYNC.md).
