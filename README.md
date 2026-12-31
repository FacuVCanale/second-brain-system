**English** · [Español](README.es.md)

# 🧠 The Second Brain System

> A second brain that an AI keeps alive with you — built as a **graph database of plain text files**, governed by an explicit schema, that separates *what you know* from *what you do today*.

Everyone knows what a second brain is by now. **Almost nobody runs one that actually works.**

Not because they don't take notes — because of three mistakes that quietly rot every system:

0. **They let an AI one-shot the whole thing.** With no schema and no analysis of how they actually work, the assistant invents structure and wires up topics that don't belong together — while missing the ones that do. (An AI is great at *maintaining* a system; it's bad at *inventing* yours from a blank page.)
1. **They treat it as a drawer of notes**, not a database. Notes pile up, and six months later you can't find the one thing you needed.
2. **They mix two different things in one place** — durable *knowledge* ("what do I know? how do I know it?") and day-to-day *operation* ("what should I do?"). Tasks bleed into reference, reference bleeds into journaling, and the whole thing turns to mush.

This repo is the system I use to avoid all three — and the part most guides skip: **how an AI assistant keeps it alive instead of you doing all the upkeep by hand.**

It's plain Markdown in an [Obsidian](https://obsidian.md) vault, versioned in git. Two "users" read and write it: **me** (from Obsidian) and **an AI agent** ([Claude Code](https://www.anthropic.com/claude-code), via an MCP server). No proprietary app, no lock-in, no database server. Just text files and a few rules.

---

## The one idea: knowledge ≠ operation

Most tools force you to choose between a note app and a to-do app, then watch the two contaminate each other. The fix is to **split them on purpose** and let them talk:

|  | **The Vault** (knowledge) | **The Planner** (operation) |
|---|---|---|
| Holds | the **durable and connected** | the **operational** |
| Answers | *what I know · how I know it · who I know* | *what I should do* |
| Examples | people, companies, decisions, lessons, project state | today's tasks, plans, logs, weekly reviews |
| Tempo | changes slowly, **accumulates** | changes daily, **gets archived** |

The Vault is the hub. Everything durable lives there as a **graph of entities** — one note per person, company, project, meeting — wired together with links. The Planner is a separate place for the noise of daily execution — and it **ships in this repo** (Markdown state + Claude Code skills + a local web viewer; in Spanish, [manual](docs/PLANNER.md)). It organizes work into projects, milestones with an end, and tasks, and answers *what I have to do* and *what I could get ahead on* separately. A small script lets the Planner *read* the Vault's project state so it can plan without ever duplicating it.

> **Golden rule of the whole system:** *organize by entity, let the links do the work, and start simple.* Don't invent structure before you need it.

```mermaid
flowchart LR
    CAP["What happens in your day<br/>(meetings, ideas, chats)"] --> INBOX[("📥 Inbox<br/>raw")]
    INBOX -->|AI distills it| VAULT
    subgraph VAULT["🧠 Vault — durable KNOWLEDGE (git)"]
      ENT["People · Companies · Projects · Meetings"]
      KNO["Library · Notes · Brain (conventions, decisions, lessons)"]
    end
    VAULT <-->|reads / writes / searches| AI["🤖 AI agent"]
    VAULT -->|reads project state| PLAN["✅ Planner — daily OPERATION"]
    PLAN -->|writes progress back| VAULT
```

---

## What makes it different: the AI loop

A second brain is only as good as how well it's maintained — and maintenance is exactly where people quit. So in this system **the maintenance is shared with an AI agent**. Four things make that work:

- **🗂️ A schema, not vibes.** One file ([`taxonomy`](docs/schema.en.md)) defines every note type, its fields, and a *closed* vocabulary. It's the contract both the human and the AI follow, so the vault stays consistent instead of drifting into chaos. Think `schema.sql`, for your life.

- **📥 Capture → entities, automatically.** Raw stuff (a transcribed meeting, an exported chat, a voice note) lands in an `Inbox`. One command and the AI **distills it into the right entities** — finds the people and projects mentioned, merges them into existing notes (never duplicating), files the meeting, reconciles what changed with the planner, and empties the inbox.

- **🔁 It learns your corrections — once.** The killer feature. When you correct the assistant or state a preference, it **writes that down as a lesson** in the vault: what happened, why, and the rule. Firm ones get promoted to conventions with your OK, and every future session opens the ones that apply before acting. So you don't have to repeat yourself, and you don't pay the context for all of them every time.

- **🪝 What can't fail doesn't rely on memory.** A written rule can be forgotten. The critical ones run as **hooks**: for example, a session that did work on a project can't close without writing its state in the vault or saying there was nothing to write.

```mermaid
flowchart LR
    F["You correct the AI /<br/>state a preference"] --> L["It's written as a lesson<br/>in the vault"]
    L -->|"if it's firm, with your OK"| C["It becomes<br/>a convention"]
    C --> S["Every future session<br/>opens the one that applies"]
    S -.->|"never repeats the mistake"| F
```

That last loop is why this feels less like note-taking software and more like **a brain that compounds**: knowledge it captures, conventions it learns, relationships it remembers — all in plain text you fully own.

---

## One input, one system, one output

Things reach you through six channels and you need them in one place. Everything comes in through the same door, each thing is filed once, and what you look at comes out already cross-checked.

```mermaid
flowchart LR
    subgraph IN["📥 INPUT — /entrada"]
      R["Recorded meetings"]
      W["WhatsApp"]
      C["Calendar · mail"]
      I["Inbox · what you tell it"]
    end
    subgraph SYS["🧠 SYSTEM"]
      V["Vault<br/>what you know"]
      P["Planner<br/>what you have to do"]
      V <--> P
    end
    subgraph OUT["📤 OUTPUT"]
      PA["/panorama<br/>how everything is going"]
      PH["/plan-hoy + viewer<br/>what to do today"]
      RS["/revisar-semana<br/>how the week went"]
    end
    IN --> SYS --> OUT
```

- **Input.** `/entrada` gathers what's new in each source since last time and decides, item by item, whether it's *to know* (vault), *to do* (planner) or *nothing*. It remembers how far it read, and only marks something as seen once it has been written down: if it stops halfway, nothing is lost.
- **System.** The vault and the planner, sharing one schema and one set of rules for closing things. This repo is the code and the guide; **your data isn't here**: the vault goes in your own private repo and the planner's data is ignored by git.
- **Output.** The same facts, told according to the question: how everything is going, what to do today, how the week went.

**What you build yourself:** your vault, and the skills and hooks that maintain it (`/procesar-inbox`, the closing reminder). The guide explains how; they aren't included because they depend on your schema.

Every source is optional. One you don't have installed stays out of the way, and adding one means writing a reader in `input/`. Chats are read from a closed list you write yourself, and nothing is ever answered or sent on its own.

| Repo folder | What it is |
|---|---|
| `input/` | the input: one reader per source, plus the memory of what was processed |
| `.claude/` | the skills and commands (`/entrada`, `/panorama`, `/plan-hoy`, `/capturar`…), in Spanish |
| `viewer/` · `scripts/` | the local web viewer, the weekly cleanup, the task checker |
| `docs/` · `templates/` | the guide, the schema, the planner manual and the vault templates |
| `examples/` | made-up data to start from |

---

## How the vault is organized

By **entity type**, not by project or by date. Each top-level folder is a *kind of thing*; the graph (links) does the navigating, not deep folders.

| Folder | What it holds |
|---|---|
| `People/` · `Companies/` · `Projects/` · `Meetings/` | the **graph entities** — the "nouns" of your life, one note each |
| `Library/` | **reusable** knowledge any project can cite (models, papers, datasets, concepts) |
| `Notes/` | loose atomic notes (a class, an idea) not yet a full entity |
| `Brain/` | how *you* work: **conventions** (the AI opens the one that applies), **decisions** (ADRs), **lessons** |
| `Inbox/` → `Archive/` | raw capture in, processed and emptied, originals archived |
| `MOCs/` | maps by context (work, study, life) and by theme (travel): views that fill themselves |
| `_meta/` · `Templates/` | the schema, the checks and the note templates so every note starts correct |

The trick that keeps `Library/` from becoming a junk drawer: knowledge is **born local** to one project and only **promoted** to the shared library the day a second project actually cites it. You don't guess reuse in advance — you let it earn its place. ([Full reasoning in the guide →](docs/guide.en.md#4-the-three-layers-of-technical-knowledge))

---

## Steal this

This isn't a product — it's a system you can copy today.

1. **Read the guide** ([English](docs/guide.en.md) · [Español](docs/guia.es.md)) — or download the polished PDF ([EN](docs/guide.en.pdf) · [ES](docs/guia.es.pdf)) — the whole thing explained folder by folder, with diagrams and end-to-end walkthroughs. Every example uses an invented cast, so there's no real data anywhere.
2. **Grab the [schema](docs/schema.en.md)** — adapt the note types and vocabulary to your own life.
3. **Grab the [templates](templates/)** — drop-in [Templater](https://github.com/SilentVoid13/Templater) templates for the most used note types, so every note is born with the right structure.
4. **Wire up the AI** — point an MCP-capable agent at the vault and let the loop above do the upkeep.
5. **Turn on the planner and the input** — clone the repo, open `claude` inside it and run `/onboarding`; then `/entrada`. The [manual](docs/PLANNER.md) (in Spanish) has the steps.

> The PDFs are built from the Markdown with `scripts/build-pdf.sh`.
>
> The guides are exported from a working Obsidian vault, so they use `[[wikilinks]]` — those are internal note references, harmless to read on GitHub.

---

## Why plain text + git

Because the best second brain is the one you'll still have in ten years. Markdown opens in any editor. Git gives you full history and a free backup. There's no company that can sunset it, no export button you'll need someday — **you already own everything**. The AI is a powerful tenant, not the landlord.

---

Built and maintained by [**Facu** (@FacuVCanale)](https://github.com/FacuVCanale). Released under [MIT](LICENSE) — fork it, steal it, make it yours.

*If this helped you build a system that actually sticks, a ⭐ on the repo means a lot.*
