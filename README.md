**English** · [Español](README.es.md)

# 🧠 The Second Brain System

**What you need to know is scattered across meetings, chats, email, your calendar and your head. This system solves that.**

An AI agent collects what's new in the sources you connect, files each thing once in plain text files you own, and answers from all of it together. You stop being the one who has to remember where everything was.

[Get started](#get-started) · [How it works](#how-it-works) · [What it remembers](#what-it-remembers) · [Your data](#your-data-stays-yours) · [Full guide](docs/guide.en.md)

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/img/system.en.dark.mobile.svg">
  <source media="(max-width: 600px)" srcset="docs/img/system.en.light.mobile.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/system.en.dark.svg">
  <img src="docs/img/system.en.light.svg" width="100%" alt="Four scattered pieces of information (a meeting, a WhatsApp message, an email and a calendar event) go in through /entrada. The system files three of them as things to know, in the note of the Aurora project, and one as a thing to do. Asked how everything is going, it answers: the Aurora demo moved to Thursday, your calendar still says Wednesday, before the demo you owe Ana the quote, and Acme wants the export in CSV.">
</picture>

<p align="center"><sub>An example with invented people. Each color shows where that part of the answer came from.</sub></p>

## The problem

You already have the information. You can't use it because it's in pieces.

In the example above, the client asked for a CSV in a meeting, moved the demo in a chat, and got a promise from you by email. The calendar still has the old date. None of those four places knows about the other three, so the only thing connecting them is you: your memory, every day, for every project.

A notes app doesn't fix that, because it's a fifth place to keep up to date. An AI assistant on its own doesn't either: if nothing gets written down, every conversation starts from zero.

## How it works

1. **Collect.** `/entrada` (Spanish for *input*) reads what's new in each source since the last time: recorded meetings, WhatsApp, email, calendar, and whatever you jotted down. The first time, it goes back seven days.
2. **Sort.** Each thing is *to know*, *to do*, or nothing. A decision goes to the note of its project. A promise you made becomes a task. Small talk is dropped.
3. **Connect.** There is one note per person, company, project and meeting, linked to each other. If the same fact arrives through three channels, it's written once. If two sources contradict each other, the note says so, and if it isn't clear which one holds, it asks you.
4. **Answer.** You ask, and the answer comes already cross-checked: `/panorama` for how everything is going, `/plan-hoy` (*plan today*) for what to do today, `/revisar-semana` (*review the week*) for how the week went.

Something is marked as read only after it has been written down, so stopping halfway loses nothing. And its instructions are to never reply to anyone or send anything.

This repo brings all of that: the input, a starter vault, the planner and the answers. What you decide is the [schema](docs/schema.en.md), meaning which types of note exist and with which fields, because that depends on how you work.

## Get started

You need [Claude Code](https://www.anthropic.com/claude-code), Node 18 or newer and Python 3.9 or newer.

```bash
git clone https://github.com/FacuVCanale/second-brain-system.git
cd second-brain-system
claude
```

Clone it into a folder that holds only repos: the optional weekly cleanup can read everything next to it.

**Inside Claude Code, run `/onboarding`.** It checks what you have installed, sets up what's missing with you, and asks about your projects and your schedule. You can stop at the planner, add the vault, or connect every source. Before it touches anything on your machine, it shows you.

Everything it installs, what each piece is for, and how to do it by hand is in the **[full setup](docs/setup.en.md)**.

After that, day to day:

| Command | What it does |
|---|---|
| `/entrada` | processes what's new in all your sources |
| `/panorama` | how everything is going |
| `/plan-hoy` | your plan for the day |
| `/capturar <text>` | saves something loose as a task |

`/plan-hoy` opens the plan in your browser. To open it any other time, run `bash scripts/open-viewer.sh`, or go to `localhost:5173` if it's already running.

> [!NOTE]
> **The agent answers in Spanish by default.** To change that, edit the language line in `CLAUDE.md`. The commands, starter vault, templates, examples and [planner manual](docs/PLANNER.md) are in Spanish too; the setup, the guide and the schema are in both languages.
>
> **Dates use Buenos Aires time.** If you live elsewhere, ask the agent to replace `America/Argentina/Buenos_Aires` and `-03:00` across the repo, and `3 * 3600 * 1000` in the `.js` files. Those last two are fixed offsets: where clocks change, they'll be an hour off for part of the year.

Every source is optional, and one you don't have is skipped:

| Source | What it needs |
|---|---|
| Recorded meetings | the [Yogurt](https://yogurt.so) app, on a Mac with Apple Silicon |
| WhatsApp | [`wacli`](https://github.com/openclaw/wacli), and a list of the chats it may read |
| Calendar and email | their Claude connectors; email also works through Chrome |
| What you jot down | nothing |

To add another source, write a reader in `input/` and register it in `input/entrada.py`.

## What it remembers

Most systems mix what you know with what you have to do, and both get lost. Here they live apart and talk to each other:

|  | **The vault**: what you know | **The planner**: what you have to do |
|---|---|---|
| Holds | people, companies, projects, decisions, lessons | tasks, plans, time logs, weekly reviews |
| Answers | *What did we agree? Who is this? Why did we do it this way?* | *What do I have to do? What can I get ahead on?* |
| Over time | changes slowly and **accumulates** | changes daily and **gets archived** |

The vault is a folder of linked notes you can open in [Obsidian](https://obsidian.md), organized by type of thing instead of by date:

| Folder | What it holds |
|---|---|
| `People/` · `Companies/` · `Projects/` · `Meetings/` | one note for each, linked to the others |
| `Library/` | knowledge more than one project uses: models, papers, datasets, concepts |
| `Notes/` | loose notes: a class, an idea |
| `Brain/` | how you work: conventions, decisions, lessons |
| `Inbox/` → `Archive/` | what comes in raw, and the originals once processed |
| `MOCs/` | maps by context and topic that fill themselves |
| `_meta/` · `Templates/` | the schema, the checks and the templates |

> **Golden rule:** *organize by entity, let the links do the work, and start simple.* Don't invent structure before you need it.

## Why it doesn't fall apart

A second brain usually dies of upkeep. Here the AI does the upkeep, and four things keep it from making a mess:

- **A schema.** [One file](docs/schema.en.md) defines every type of note, its fields and the allowed values. An AI is great at maintaining a system and bad at inventing yours from a blank page, so the structure is decided once, by you.
- **It learns from your corrections.** When you correct it, it writes down what happened, why, and the rule. With your OK, the firm ones become conventions, and later sessions open the ones that apply before acting. You don't repeat yourself.
- **What can't fail isn't left to memory.** The critical rules run as hooks. For example, if a session worked on a project and didn't record where it stands, a hook stops it before it closes and says which note is missing.
- **Nothing is shared in advance.** A note is born inside one project and moves to the shared library the day a second project uses it. [Why →](docs/guide.en.md#4-the-three-layers-of-technical-knowledge)

The skills, hooks and checks that do this come in the repo, and `/onboarding` connects them. If you don't want them in all your sessions, you can skip them or [take them out](docs/setup.en.md#3-the-agent).

## Your data stays yours

- **It isn't in this repo.** The planner's data is ignored by git, and your vault goes in your own private repo.
- **It's plain text.** It opens in any editor, and no company can shut it down. The vault is Markdown with git history. The planner is Markdown and JSON on your machine, with no backup until you turn on the optional [Google Drive sync](docs/SYNC.md).
- **You choose what gets read.** Chats are read only from a list you write. For email, if you connect it, everything received and sent since the last time gets checked. With `setup.py agente`, the Gmail connector can't send or delete from the terminal or your editor.
- **The AI does read it.** What the agent opens goes to the provider of the model you use, like any conversation with it.

## What's in this repo

| Folder | What it is |
|---|---|
| `input/` | one reader per source, and the memory of what was already processed |
| `.claude/` | the skills and commands |
| `vault/` · `templates/` | the starter vault and its templates |
| `viewer/` · `scripts/` | the local web viewer, the installer, the hooks, the weekly cleanup |
| `docs/` | the setup, the guide, the schema, the planner manual |
| `examples/` | made-up data to start from |

**To go deeper:** the guide explains the whole system folder by folder, with worked examples and invented people. Read it [here](docs/guide.en.md) or as a [PDF](docs/guide.en.pdf). It's exported from a working vault, so it uses `[[wikilinks]]` between notes.

---

Built and maintained by [**Facu** (@FacuVCanale)](https://github.com/FacuVCanale). Released under [MIT](LICENSE): fork it, steal it, make it yours.

*If this helped you build a system that actually sticks, a ⭐ on the repo means a lot.*
