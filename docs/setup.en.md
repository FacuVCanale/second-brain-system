**English** · [Español](setup.es.md)

# Full setup

Everything I use to make the system work, in the order it makes sense to install it.

**The shortcut:** clone the repo, open `claude` inside it and run `/onboarding`. It checks what you have, installs what's missing with you, and asks its questions. This page is the same thing in writing: use it to do it by hand, or to know what will be touched before you start.

Each part works without the ones after it. With the first four you already have a system that remembers; sources are added one at a time.

| | Part | What it gives you | Needed |
|---|---|---|---|
| 1 | [The basics](#1-the-basics) | the agent and this repo | yes |
| 2 | [The vault](#2-the-vault) | somewhere for what you know to live | for `/entrada` |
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
> The agent, the commands and the starter vault are in Spanish. You can ask the agent to work in English and to translate the vault's pages. Leave the section titles of project notes (`## Estado actual`, `## Cierre`, `## Aprendizajes`, `## Tasks activas`) and the schema's values as they are: the scripts read them.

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
| [Claude Code](https://code.claude.com/docs/en/setup) | the agent. It needs a paid Claude plan |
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

## 2. The vault

```bash
python3 scripts/setup.py vault
```

It builds `~/second-brain`, ready to use: the folders, a home page, one map per context (work, study, life), the templates, the schema, two checks and a link to the planner. A new one gets its own git history. If you already have a vault there, it adds only what's missing and doesn't touch any of your notes: `--dry-run` shows the list first. If that vault had no git, it shows you the command that starts it: run it, because the GitHub copy comes from there. If it already has a `.gitignore`, it adds a few lines to keep the link to the planner, and the files where plugins often store keys, out of the history. Once it's built, you can delete what you don't use: it won't create it again.

The path is fixed. If your vault lives somewhere else, link it first: `ln -s "/path/to/your/vault" ~/second-brain`.

**Adapt the schema.** `~/second-brain/_meta/taxonomy.md` says which types of note exist, with which fields and which values ([English version](schema.en.md)). The lists are an example: change them for yours once, then leave them alone. It's the only thing worth thinking through before you start.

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
python3 scripts/setup.py agente --dry-run
python3 scripts/setup.py agente
```

The first shows what will change and the second does it. It touches five things in Claude Code's configuration, and applies to all your sessions, not just the ones in this repo:

| What | What for | How to skip it |
|---|---|---|
| **Skills** | using `entrada`, `panorama`, `second-brain`, `yogurt-os` and `escuchar-audios` from any folder. They're links to this repo, so a `git pull` updates them | `--sin skills` |
| **Hooks** | two automatic reminders, below. Before touching your `settings.json` it leaves a copy next to it | `--sin hooks` |
| **Mail** | keeping the agent from sending or deleting email through the Gmail connector, in any account. It works in the terminal and in your editor ([details](#calendar-and-email)). The rules go in that same `settings.json` | `--sin mail` |
| **MCP** | [`mcpvault`](https://github.com/bitbonsai/mcpvault), which lets the agent search and edit notes | `--sin mcp` |
| **CLAUDE.md** | a section at the end that tells it the vault exists and when to open it. It leaves a copy too | `--sin claude-md` |

The two hooks:

- **On closing.** If a session committed or pushed, created or merged a PR, or opened your chats or your email, and that project's note didn't change, the hook stops it once and tells the agent which note is missing. A merge always triggers it, including one a subagent made or one that finished after a `/clear`. Small things, every two hours at most, and while something runs in the background (another agent, a server) they wait up to three.
  - The note is found through the `repos:` field in its header.
  - For a repo no note names, it reminds you once a week. If it doesn't need a note, exclude it in `state/config.json`: `"vault_al_dia": {"sin_nota": ["the-repo"]}`.
  - The chats `/entrada` reads don't count, because it does its own recording.
- **On editing a convention.** If it's no longer short, it tells the agent what to move to a lesson.

To take it all out: delete the five links in `~/.claude/skills/`, the two entries in `settings.json` that name `vault-al-dia.py` and `check_conventions.py`, the `permissions.deny` rules that start with `mcp__claude_ai_Gmail*`, the section in `CLAUDE.md`, and run `claude mcp remove --scope user second-brain`.

## 4. Your data

Open Claude Code in the repo's folder:

```bash
cd ~/code/second-brain-system
claude
```

Inside, run `/onboarding`. It asks about your projects, your goals, your fixed hours and your energy, and builds the files in `state/`. You can tell it everything at once, in any order. The model of projects, milestones and tasks is explained in [PROYECTOS.md](PROYECTOS.md) (in Spanish).

After that, `/plan-hoy` plans your day and opens it in the browser.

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

To bring a whole chat into the vault, with audio and photos, there's [`wa2vault`](https://github.com/FacuVCanale/wa2vault), which uses the same `wacli`. `/entrada` doesn't need it, because it only keeps what changes something.

### Calendar and email

Connect them at [claude.ai/customize/connectors](https://claude.ai/customize/connectors): Google Calendar, and Gmail or Microsoft 365. If you signed in to Claude Code with your Claude plan, and not with an API key, they show up on their own; `/mcp` lists them. `state/context.md` is where you note which calendars to look at and which email accounts to read.

**More than one Google account.** In each connector, "Add another account", once per account. It's [in beta](https://claude.com/changelog/connect-multiple-google-accounts) on the Free, Pro and Max plans. Then open a new session and check in `/mcp` that they're all there.

**What the agent can do with your email.** The Gmail connector also sends, moves email to the trash, marks it as spam, overwrites drafts and creates filters, which keep hiding email after the session ends. `setup.py agente` takes all that away: it can still read, label, archive and leave new drafts, which you send.

Those rules apply in Claude Code 2.1.166 or newer, in the terminal, VS Code and JetBrains. They don't apply on claude.ai, in cloud sessions, or in the desktop app's Code tab, where the connector arrives [under another name](https://github.com/anthropics/claude-code/issues/92787). They don't cover the Microsoft 365 connector either, which [can also send and delete](https://claude.com/docs/connectors/microsoft/365).

**Without a connector.** If your email has none, or you have several accounts and don't want to authorize them one by one, there's the [Claude in Chrome](https://code.claude.com/docs/en/chrome) extension: the agent reads it in your browser, in the sessions you already have open. No block applies there: what holds it back is what you write down for it. To let it, start Claude Code with `claude --chrome`. Note it under `## Entrada` in `state/context.md`, with the accounts it may open and "read only". Opening an email marks it as read: if it was unread, the agent sets it back.

### Audio to text

With `uv` and `ffmpeg` you're set. The first time it downloads a model of about 3 GB, and from then on it runs on your machine, sending nothing out. It's used for voice notes and for listening again to an unclear stretch of a meeting.

### What you jot down

Nothing to install. In Claude Code, opened in this repo, `/capturar <text>`. From Obsidian, a note in `Inbox/`.

## 6. The backups

| What | Where | How |
|---|---|---|
| The vault | a **private** GitHub repo | the three commands below |
| The planner's data | your Google Drive | [SYNC.md](SYNC.md) (in Spanish), with `rclone` and a free Google key you create yourself ([rclone's steps](https://rclone.org/drive/#making-your-own-client-id), in English) |

The vault's copy only uploads what's committed. That's why the first two save what you changed since you built it, and the third creates the repo and uploads it:

```bash
git -C ~/second-brain add -A .
git -C ~/second-brain commit -m "My vault"
gh repo create second-brain --private --source ~/second-brain --remote origin --push
```

Until you do this, everything lives on a single machine. The vault holds things about you and about other people, so the repo has to say "Private". `python3 scripts/setup.py` warns you if it ended up public, and if anything is uncommitted or not uploaded.

Optional, on a Mac: the [Sunday cleanup](PLANNER.md#control-y-limpieza-de-tareas) leaves you a proposal of which tasks to close, with the evidence. It uses your plan's quota.

## 7. The first run

1. `python3 scripts/setup.py`: there should be no ✗ left among the parts you chose.
2. `/entrada`: the first time, it reads the last seven days. Look at what it wrote down and correct it. Each correction is kept as a lesson.
3. `/panorama`: how everything is going.
4. `/plan-hoy`: what to do today.

That's it. My day is `/plan-hoy` in the morning, `/entrada` when things have piled up, and `/revisar-semana` on Sundays.

## On a second machine

First, [the backups](#6-the-backups) have to exist on the first machine: everything comes from there. The order changes, so you don't overwrite what you already have:

1. [The basics](#1-the-basics), same as above.
2. The vault is cloned, not built: `gh repo clone second-brain ~/second-brain`. Then `python3 scripts/setup.py vault` adds what's missing: the link to the planner and, if you built it with an earlier version, a line or two in `.gitignore`. The plugins' settings have to be set again: they aren't in the repo, because some plugins keep keys there.
3. The planner's data comes down from Drive, following the ["second device"](SYNC.md#setup-segundo-dispositivo--ej-la-mac) part of SYNC.md, **before** you create anything in `state/`: a file you just made is newer, and would win over yours.
4. `python3 scripts/setup.py agente`, and the sources. WhatsApp is linked on each machine.

## If something doesn't work

| What happens | What it is |
|---|---|
| `command not found` for something you just installed | open another terminal. If it's `claude`, the `PATH` line from [the basics](#1-the-basics) is missing |
| `can't open file` with `scripts/setup.py` | you're not in the repo's folder: `cd ~/code/second-brain-system` |
| The vault's home page shows code instead of tables | Dataview is missing, or not enabled |
| The skills don't show up | `/reload-skills`, or close the session and open another |
| `/entrada` says there's no vault | part 2 is missing, or your vault isn't in `~/second-brain` |
| `/entrada` says it couldn't confirm WhatsApp is up to date | it's almost always an old version, which WhatsApp rejects: `brew upgrade wacli`. If it persists, `wacli sync --once` shows the error |
| WhatsApp asks to be linked again | `wacli auth` |
| A group shows up without a name | `wacli groups refresh` |
| A session won't close and asks to record something | that's the [first hook](#3-the-agent), which also says how to exclude a repo |
| You moved the repo's folder | run `python3 scripts/setup.py vault` and then `python3 scripts/setup.py agente`: they fix the links and the paths. With Drive, also `./scripts/drive-sync.sh resync`. The Sunday cleanup has to be [installed again](PLANNER.md#control-y-limpieza-de-tareas) |

## What I use around it

Not part of the system, but they get along. [Rex](https://www.superlogical.com/rex) (`brew install --cask rex-app`) is the terminal where I run several agents at once: put a command that lists them in `panorama.agentes` in `state/config.json`, and `/panorama` also tells you what each one is up to. And [Context7](https://context7.com) gives the agent up-to-date documentation for whatever it's coding.
