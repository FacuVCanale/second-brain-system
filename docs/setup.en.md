**English** · [Español](setup.es.md)

# Full setup

Everything I use to make the system work, in the order it makes sense to install it.

**The shortcut:** clone the repo, start [the model](#which-model-runs-it), open `scripts/local.sh` inside the repo (or `claude`, if you use Claude) and run `/onboarding`. It checks what you have, installs what's missing with you, and asks its questions. This page is the same thing in writing: use it to do it by hand, or to know what will be touched before you start.

Each part works without the ones after it. With the first four you already have a system that remembers; sources are added one at a time.

| | Part | What it gives you | Needed |
|---|---|---|---|
| 1 | [The basics](#1-the-basics) | the agent and this repo | yes |
| 2 | [The vault](#2-the-vault) | somewhere for what you know to live | for `/intake` |
| 3 | [The agent](#3-the-agent) | it reads and maintains the vault from any folder | recommended |
| 4 | [Your data](#4-your-data) | projects, goals and schedule | yes |
| 5 | [The sources](#5-the-sources) | meetings, chats, calendar and email | the ones you want |
| 6 | [The backups](#6-the-backups) | losing nothing if the machine breaks | recommended |
| 7 | [The first run](#7-the-first-run) | seeing it work | yes |

Once the repo is cloned, this tells you at any point what's there and what's missing. It only looks:

```bash
cd ~/code/second-brain-system
python3 scripts/setup.py
```

Always run this page's commands that start with `python3 scripts/` or `./scripts/` from that folder.

> [!NOTE]
> I use it on a Mac with Apple Silicon, and the commands are for that. The weekly cleanup and reading Yogurt's meetings only work on a Mac. The rest should work on Linux, but I haven't tried it. On Windows the planner works; the rest is untested too.
>
> The system is in English, and the agent answers in the language you write in. Your data can be in another language, with one condition: the scripts find the words of `state/tasks.md` and the section titles of project notes (`## Current state`, `## Closing`, `## Learnings`, `## Active tasks`) by name. They read them in English and in Spanish; for another language, add yours to `vocabulary.json`.

## 1. The basics

You need [Homebrew](https://brew.sh).

```bash
brew install git node python uv ffmpeg gh rclone
curl -fsSL https://claude.ai/install.sh | bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
```

The last line is needed because `claude` ends up in a folder where a new Mac's terminal doesn't look. Open another terminal, so it finds what you just installed, and continue:

```bash
gh auth login
git config --global user.name "Your name"
git config --global user.email "you@example.com"
```

| Program | What for |
|---|---|
| [Claude Code](https://code.claude.com/docs/en/setup) | the agent. What it costs depends on [which model runs it](#which-model-runs-it) |
| `git` and `gh` | the vault's history and its private copy on GitHub |
| `node` and `python` | the viewer and the scripts. Node 18 is enough for the planner; connecting the agent to the vault asks for 22.12 or later |
| `uv` and `ffmpeg` | turning audio into text. If you don't care for it, skip them |
| `rclone` | the planner's copy on Google Drive |

Clone the repo into a folder that holds only repos: the optional weekly cleanup can read everything next to it. Don't use a temporary folder, because the agent will be linked to it.

```bash
mkdir -p ~/code && cd ~/code
git clone https://github.com/FacuVCanale/second-brain-system.git
cd second-brain-system
```

If you plan to keep your own changes to the system, fork it and clone your fork. **If you don't live in Buenos Aires, you'll need to**: the time zone is written in the code and [has to be changed](#4-your-data).

### Which model runs it

Claude Code is the agent: the program that reads and writes your files. The model is what it thinks with, and there are two ways to have one. Everything else on this page is the same with both, and you can change from one session to the next.

| | A model on your machine (recommended) | Claude |
|---|---|---|
| Who receives what it reads | nobody: the model runs on your machine. [The backups](#6-the-backups) are separate, and optional | Anthropic |
| What it costs | nothing per month | a paid plan, or an API account |
| What it needs | memory: I tested it on a Mac with 48 GB. By the size of the model, a Mac with 32 GB or a graphics card with 24 GB should be enough | internet |
| Meetings, WhatsApp, the vault, tasks and plans | yes | yes |
| Calendar and email | no: Claude's connectors and its Chrome extension need a Claude account | yes |
| Searching the web | no | yes |
| The weekly cleanup | no: it calls Claude | yes |
| Picking up a closed session, and the reminder to write things down, which reads it | no: the conversation isn't saved | yes |

**I recommend the one on your machine**, because this system reads things you wouldn't hand to anybody: what was said in a meeting, your chats, what you owe and to whom. The price is that it's slower and makes more mistakes: [what to expect](#what-to-expect-from-a-local-model).

#### With a model on your machine

[llama.cpp](https://github.com/ggml-org/llama.cpp) runs the model and speaks the same language as Claude Code. The first time, this downloads about 16 GB. Leave it open:

```bash
brew install llama.cpp
llama-server -hf google/gemma-4-26B-A4B-it-qat-q4_0-gguf --alias gemma-4-26b -c 65536 -np 1 --reasoning-budget 1024 --port 8080
```

In another terminal, in the repo's folder:

```bash
scripts/local.sh
```

It's the same `claude`, pointed at that server for that session only: it doesn't touch your settings, and it takes the same arguments, except `--settings`. It doesn't ask for an account. From here on, where this page says `claude`, use `scripts/local.sh`; from another folder, with its whole path (`~/code/second-brain-system/scripts/local.sh`, if you cloned it there). Plain `claude` is still Claude.

Without it, by hand, there are two traps. Claude Code assumes that a model it doesn't know has a million tokens of context, so it never makes room and the session breaks. And some of its background requests go to other model names, which your server doesn't have. The script sets both. It also keeps the conversation out of your proxy and your OpenTelemetry, if you have them, and turns off telemetry, error reports and automatic updates: run `claude update` now and then. It asks you before each change, because auto mode needs a Claude model. And it doesn't save the conversation, because what stays in `~/.claude`, plain `claude` can read later and send to Anthropic. That's why Claude Code says "Transcript saving is off": leave it like that. So a local session can't be picked up once you close it; what matters is already in the vault and the planner. Some loose pieces can stay there: a plan, copies of the files it edited, the title of a subagent and, with `--bg`, what you asked for. `claude` doesn't send those by itself. What the script can't see is what you added to Claude Code yourself: a hook or an MCP server that sends things out does it here too.

`-c 65536` is the context. The instructions of the system and of Claude Code take about 20,000 tokens before you write anything, so less than 64,000 falls short quickly.

**With another server.** These two come from their documentation ([LM Studio](https://lmstudio.ai/docs/integrations/claude-code), [Ollama](https://docs.ollama.com/integrations/claude-code)); I've only tried llama.cpp. They don't say how much context the model has, and the script assumes 64,000: if you load it with another amount, add `LOCAL_CONTEXT=` with the number.

| Server | How to start it | How to open the system |
|---|---|---|
| LM Studio | `lms server start --port 1234`, with a model loaded with 64,000 tokens of context | `LOCAL_URL=http://localhost:1234 scripts/local.sh`. If it lists several models, add `LOCAL_MODEL=` with the one you loaded |
| Ollama | `OLLAMA_CONTEXT_LENGTH=64000 ollama serve` and, the first time, `ollama pull qwen3.5` in another terminal. Without the first part, on most machines it gives the model 4,000 or 32,000 and cuts off the rest | `LOCAL_URL=http://localhost:11434 LOCAL_MODEL=qwen3.5 scripts/local.sh` |

#### What to expect from a local model

I ran the four daily commands with this model on a Mac with an M5 Pro and 48 GB, with the network cut except for the model's own server. The data was invented: the planner's example, and a vault with one project and one meeting waiting in the Inbox. I didn't test it with WhatsApp, with meetings recorded in Yogurt or with images.

- **`/capture`**, 1 minute. It wrote the task down in its place, with the right date.
- **`/intake`**, 4 minutes. It made the notes for the meeting, the person and the company, with what was decided, archived the capture and left the task. But it didn't update the project's note, which kept the old date for the demo, and it got the day of the task wrong by one.
- **`/overview`**, under 2 minutes. Tasks, dates and what was waiting on others were right. It left out the demo, which was only in the vault.
- **`/plan-today`**, 5 minutes. The right tasks, in the right order.

That was the best of several rounds. In the earlier ones it got stuck repeating itself, or put the notes in the wrong folder. That's why the command above limits how long it thinks, and why `scripts/local.sh` limits how much it writes at a time.

So read what it writes, dates and project notes above all: the vault's git history shows every change. If your machine has room for a bigger model, try it by changing its name in the command; I haven't tested others.

Anthropic [doesn't support](https://code.claude.com/docs/en/llm-gateway) using Claude Code with models that aren't Claude. If an update breaks it, this is the part that stops working; your files don't depend on it.

#### With Claude

Run `claude` in the repo's folder and sign in. It needs a [Pro plan or higher, or an API account](https://code.claude.com/docs/en/setup); the free plan doesn't include it. It's more capable, it also reads your calendar and email, and it's the one this system has been used with the most.

## 2. The vault

```bash
python3 scripts/setup.py vault
```

It builds `~/second-brain`, ready to use: the folders, a home page, one map per context (work, study, life), the templates, the schema, two checks and a link to the planner. A new one gets its own git history. If you already have a vault there, it adds only what's missing and doesn't touch any of your notes: `--dry-run` shows the list first. If that vault had no git, it shows you the command that starts it: run it, because the GitHub copy comes from there. If it already has a `.gitignore`, it adds a few lines to keep the link to the planner, and the files where plugins often store keys, out of the history. Once it's built, you can delete what you don't use: it won't create it again.

The path is fixed. If your vault lives somewhere else, link it first: `ln -s "/path/to/your/vault" ~/second-brain`.

**Adapt the schema.** `~/second-brain/_meta/taxonomy.md` says which types of note exist, with which fields and which values (it starts as a copy of [this one](schema.en.md)). The lists are an example: change them for yours once, then leave them alone. It's the only thing worth thinking through before you start.

**Obsidian**, for you to read and edit it. The agent doesn't need it.

```bash
brew install --cask obsidian
```

Open `~/second-brain` with "Open folder as vault". In Settings → Community plugins, turn them on and install these four:

| Plugin | What for | What to set |
|---|---|---|
| [Dataview](https://obsidian.md/plugins?id=dataview) | the tables that fill themselves. Without it, the home page shows code | nothing |
| [Templater](https://obsidian.md/plugins?id=templater-obsidian) | creating a note from a template | "Template folder location": `Templates` |
| [Tasks](https://obsidian.md/plugins?id=obsidian-tasks-plugin) | gathering the to-dos from meetings | nothing |
| [Git](https://obsidian.md/plugins?id=obsidian-git) | saving what you edit by hand, automatically | "Auto commit-and-sync interval": 10, and "Pull on startup" on. Install it after [the GitHub copy](#6-the-backups): without one, it keeps asking for a destination |

## 3. The agent

```bash
python3 scripts/setup.py agent --dry-run
python3 scripts/setup.py agent
```

The first shows what will change and the second does it. It touches five things in Claude Code's configuration, and applies to all your sessions, not just the ones in this repo:

| What | What for | How to skip it |
|---|---|---|
| **Skills** | using `intake`, `overview`, `second-brain`, `yogurt-os` and `transcribe-audio` from any folder. They're links to this repo, so a `git pull` updates them | `--skip skills` |
| **Hooks** | two automatic reminders, below. Before touching your `settings.json` it leaves a copy next to it | `--skip hooks` |
| **Mail** | keeping the agent from sending or deleting email through the Gmail connector, in any account. It works in the terminal and in your editor ([details](#calendar-and-email)). The rules go in that same `settings.json` | `--skip mail` |
| **MCP** | [`mcpvault`](https://github.com/bitbonsai/mcpvault), which lets the agent search and edit notes | `--skip mcp` |
| **CLAUDE.md** | a section at the end that tells it the vault exists and when to open it. It leaves a copy too | `--skip claude-md` |

The two hooks:

- **On closing.** If a session committed or pushed, created or merged a PR, or opened your chats or your email, and that project's note didn't change, the hook stops it once and tells the agent which note is missing. A merge always triggers it, including one a subagent made or one that finished after a `/clear`. For small things, it reminds you at most once every two hours. If something is running in the background (another agent, a server), it waits up to three.
  - The note is found through the `repos:` field in its header.
  - For a repo no note names, it reminds you once a week. If it doesn't need a note, exclude it in `state/config.json`: `"vault_up_to_date": {"no_note": ["the-repo"]}`.
  - The chats `/intake` reads don't count, because it does its own recording.
- **On editing a convention.** If it's no longer short, it tells the agent what to move to a lesson.

To take it all out: delete the five links in `~/.claude/skills/`, the two entries in `settings.json` that name `vault-up-to-date.py` and `check_conventions.py`, the `permissions.deny` rules that start with `mcp__claude_ai_Gmail*`, the section in `CLAUDE.md`, and run `claude mcp remove --scope user second-brain`.

## 4. Your data

Open Claude Code in the repo's folder:

```bash
cd ~/code/second-brain-system
claude
```

Inside, run `/onboarding`. It asks about your projects, your goals, your fixed hours and your energy, and builds the files in `state/`. You can tell it everything at once, in any order. The model of projects, milestones and tasks is explained in [PROJECTS.md](PROJECTS.md).

After that, `/plan-today` plans your day and opens it in the browser.

**If you don't live in Buenos Aires**, ask the agent to change the time zone before you start loading data. It's written in the code: `America/Argentina/Buenos_Aires` and `-03:00` across the repo, and `3 * 3600 * 1000` in the `.js` files. `-03:00` and `3 * 3600 * 1000` are a fixed offset: where clocks change, they'll be an hour off for part of the year. The change touches many files in the repo, so make it in your own fork: that keeps it for your other machine, and bringing in updates from here may cause conflicts.

## 5. The sources

Each one is optional, and one you don't have is skipped without an error.

### Meetings: Yogurt

[Yogurt](https://yogurt.so) records the meeting, transcribes it on your machine and keeps the audio. On a Mac it needs Apple Silicon and macOS 14.4 or later. There are Windows and Linux versions too, but this repo can only read the Mac one.

```bash
brew install --cask yogurt
```

The first recording asks for microphone and system audio permissions. There's nothing else to connect: the system reads what the app keeps on disk, without writing to it. Say "process the last meeting" and the `yogurt-os` skill writes the note from the transcript, not from the app's summary, and updates your tasks.

Optional: Settings → AI apps connects the app to Claude Code. If you also turn on "Let AI apps make changes", the agent files each meeting in its folder.

Tell people you're recording. In many places it's required by law.

### WhatsApp: wacli

[`wacli`](https://github.com/openclaw/wacli) links as WhatsApp Web and keeps a copy of your messages on your machine. On a Mac it needs macOS 15 or later.

```bash
brew install openclaw/tap/wacli
wacli auth
```

Scan the QR code from your phone, under Linked devices. Then choose which chats the agent may read: `/onboarding` shows you the list and builds `state/chats.txt`. About the ones that aren't there, it only knows there was activity.

> [!WARNING]
> `wacli` isn't official. Using it may go against WhatsApp's terms and, although the risk is low for reading your own messages, your account could be restricted. Also, the local copy holds every chat WhatsApp syncs, not just the ones on your list: the limit applies to the agent.

To bring a whole chat into the vault, with audio and photos, there's [`wa2vault`](https://github.com/FacuVCanale/wa2vault), which uses the same `wacli`. `/intake` doesn't need it, because it only keeps what changes something.

### Calendar and email

Only with [Claude as the model](#which-model-runs-it). With a local one, `/intake` skips them; what matters from an email can be pasted into the chat.

Connect them at [claude.ai/customize/connectors](https://claude.ai/customize/connectors): Google Calendar, and Gmail or Microsoft 365. If you signed in to Claude Code with your Claude plan, and not with an API key, they show up on their own; `/mcp` lists them. `state/context.md` is where you note which calendars to look at and which email accounts to read.

**More than one Google account.** In each connector, "Add another account", once per account. It's [in beta](https://claude.com/changelog/connect-multiple-google-accounts) on the Free, Pro and Max plans. Then open a new session and check in `/mcp` that they're all there.

**What the agent can do with your email.** The Gmail connector also sends, moves email to the trash, marks it as spam, overwrites drafts and creates filters, which keep hiding email after the session ends. `setup.py agent` takes all that away: it can still read, label, archive and leave new drafts, which you send.

Those rules apply in Claude Code 2.1.166 or newer, in the terminal, VS Code and JetBrains. They don't apply on claude.ai, in cloud sessions, or in the desktop app's Code tab, where the connector arrives [under another name](https://github.com/anthropics/claude-code/issues/92787). They don't cover the Microsoft 365 connector either, which [can also send and delete](https://claude.com/docs/connectors/microsoft/365).

**Without a connector.** If your email has none, or you have several accounts and don't want to authorize them one by one, there's the [Claude in Chrome](https://code.claude.com/docs/en/chrome) extension: the agent reads it in your browser, in the sessions you already have open. No block applies there: what holds it back is what you write down for it. To let it, start Claude Code with `claude --chrome`. Note it under `## Intake` in `state/context.md`, with the accounts it may open and "read only". Opening an email marks it as read: if it was unread, the agent sets it back.

### Audio to text

With `uv` and `ffmpeg` you're set. The first time it downloads a model of about 3 GB, and from then on it runs on your machine, sending nothing out. It detects the language; if it gets a short one wrong, `--lang en` sets it. It's used for voice notes and for listening again to an unclear stretch of a meeting.

### What you jot down

Nothing to install. In Claude Code, opened in this repo, `/capture <text>`. From Obsidian, a note in `Inbox/`.

## 6. The backups

| What | Where | How |
|---|---|---|
| The vault | a **private** GitHub repo | the three commands below |
| The planner's data | your Google Drive | [SYNC.md](SYNC.md), with `rclone` and a free Google key you create yourself |

The vault's copy only uploads what's committed. That's why the first two save what you changed since you built it, and the third creates the repo and uploads it:

```bash
git -C ~/second-brain add -A .
git -C ~/second-brain commit -m "My vault"
gh repo create second-brain --private --source ~/second-brain --remote origin --push
```

Until you do this, everything lives on a single machine. The vault holds things about you and about other people, so the repo has to say "Private". `python3 scripts/setup.py` warns you if it ended up public, and if anything is uncommitted or not uploaded.

Optional, on a Mac: the [Sunday cleanup](PLANNER.md#checking-and-cleaning-up-tasks) leaves you a proposal of which tasks to close, with the evidence. It calls Claude and uses your plan's quota, so leave it out if you only use a local model.

## 7. The first run

1. `python3 scripts/setup.py`: there should be no ✗ left among the parts you chose.
2. `/intake`: the first time, it reads the last seven days. Look at what it wrote down and correct it. Each correction is kept as a lesson.
3. `/overview`: how everything is going.
4. `/plan-today`: what to do today.

That's it. My day is `/plan-today` in the morning, `/intake` when things have piled up, and `/review-week` on Sundays.

## On a second machine

First, [the backups](#6-the-backups) have to exist on the first machine: everything comes from there. The order changes, so you don't overwrite what you already have:

1. [The basics](#1-the-basics), same as above.
2. The vault is cloned, not built: `gh repo clone second-brain ~/second-brain`. Then `python3 scripts/setup.py vault` adds what's missing: the link to the planner and, if you built it with an earlier version, a line or two in `.gitignore`. The plugins' settings have to be set again: they aren't in the repo, because some plugins keep keys there.
3. The planner's data comes down from Drive, following the ["second device"](SYNC.md#setup-second-device-eg-the-mac) part of SYNC.md, **before** you create anything in `state/`: a file you just made is newer, and would win over yours.
4. `python3 scripts/setup.py agent`, and the sources. WhatsApp is linked on each machine.

## If something doesn't work

| What happens | What it is |
|---|---|
| `command not found` for something you just installed | open another terminal. If it's `claude`, the `PATH` line from [the basics](#1-the-basics) is missing |
| `can't open file` with `scripts/setup.py` | you're not in the repo's folder: `cd ~/code/second-brain-system` |
| The vault's home page shows code instead of tables | Dataview is missing, or not enabled |
| The skills don't show up | `/reload-skills`, or close the session and open another |
| `/intake` says there's no vault | part 2 is missing, or your vault isn't in `~/second-brain` |
| `/intake` says it couldn't confirm WhatsApp is up to date | it's almost always an old version, which WhatsApp rejects: `brew upgrade wacli`. If it persists, `wacli sync --once` shows the error |
| WhatsApp asks to be linked again | `wacli auth` |
| A group shows up without a name | `wacli groups refresh` |
| A session won't close and asks to record something | that's the [first hook](#3-the-agent), which also says how to exclude a repo |
| You moved the repo's folder | run `python3 scripts/setup.py vault` and then `python3 scripts/setup.py agent`: they fix the links and the paths. With Drive, also `./scripts/drive-sync.sh resync`. The Sunday cleanup has to be [installed again](PLANNER.md#checking-and-cleaning-up-tasks) |

## What I use around it

Not part of the system, but they get along. [Rex](https://www.superlogical.com/rex) (`brew install --cask rex-app`) is the terminal where I run several agents at once: put a command that lists them in `overview.agents` in `state/config.json`, and `/overview` also tells you what each one is up to. And [Context7](https://context7.com) gives the agent up-to-date documentation for whatever it's coding.
