---
name: second-brain
description: "Maintain the vault `~/second-brain`: process the Inbox, create or update durable knowledge about people, companies, projects, decisions and lessons, record what matters from a conversation or a correction by the user, and commit and push what was written. Use when the user asks to work on the vault or look something up in it: \"process the inbox\", \"write it down in the vault\", \"save it in the second brain\", \"note that…\", \"save what we talked about\", \"are you saving what matters in the vault?\", \"record the lesson\", \"update X's note\", \"create the person/company\", \"procesá el inbox\", \"anotalo en el vault\", \"guardalo en el second brain\", \"guardá lo de esta charla\", \"registrá la lección\", \"actualizá la nota de X\", or when a session is about to write in `~/second-brain`."
---

# Second Brain

The vault `~/second-brain` is the user's **single hub of knowledge** (Obsidian, with its own private git repo), shared between the two of you. Your job: keep it clean, connected and true to the schema. Answer and write in the user's language, with the words the vault already uses: section names and values come from its own `_meta/taxonomy.md`, and a note that already has `## Estado actual` keeps it. The names below are the English ones.

## Before touching anything
1. **Read the schema:** `~/second-brain/_meta/taxonomy.md` (types, frontmatter, closed vocabulary). It is the contract: don't make up fields or values.
2. **Read the index:** `~/second-brain/Home.md` to get your bearings.
3. Use the `second-brain` MCP (`search_notes`, `read_note`, `write_note`, `get_frontmatter`, `patch_note`) or the file tools. `get_frontmatter` lets you preview by the `summary` without opening the note (cheap).
4. **Read `## Own tools`** (or `## Herramientas propias`) in `state/context.md`, if it exists: it is at the root of the planner's repo, three levels above this skill (resolving the link). What it says there overrides this skill.

## Golden rules
- **One entity = one note. Merge, don't duplicate.** Before creating a person, company or project, search by title + `aliases`. If it exists → update it. If not → create it.
- **`summary` is mandatory** (1-2 sentences) on every note.
- **A contradiction** between sources → flag it explicitly, don't overwrite silently.
- **Relationships by wikilink** in the frontmatter (`company: "[[Acme Corp]]"`, `people: ["[[Ana Pérez]]"]`).
- **A requirement is copied, not summarized from memory.** When recording an assignment, a contract or an announcement: what is asked, whether it is individual or in a group, who it is asked of, what is allowed, the date and the weight each go with the literal sentence in quotes and its source (file or URL, date). What the source doesn't say isn't filled in.
- **Write down what the user asked for, under its topic.** "Note X" is saved about X, in their words, even if the conversation was about something else. If it isn't clear what the note is about, one short question before writing. If you are going to write down something other than what they asked, or not write it down, first confirm the topic in one line.

## Types and where they go
- `People/` (person), `Companies/` (company), `Projects/<Project>/` (project), `Meetings/` (meeting), `Notes/` (note), `Library/` (model, resource, concept), `Brain/Decisions/` (adr), `Brain/Lessons/` (lesson). Templates in `~/second-brain/Templates/`.
- **Naming:** people and companies = readable title (`Ana Pérez.md`); projects = kebab, same as the `module`; meetings = `YYYY-MM-DD - <slug>.md`; ADRs and concepts = kebab.

## Process the Inbox (raw captures → entities)
`Inbox/` collects unsorted captures, one folder per source. Process them and empty it:
1. List the notes in the Inbox. For each one, read its `kind` (`tipo` in older captures; the meetings skill already classifies: the values are those of `meeting.kind` in the schema).
2. **Extract the entities** mentioned (people, companies, projects).
3. **If the participants aren't clear in the note, look for them before asking**, in this order: the transcript (it shows who spoke without having been invited), the guests of the matching event in the calendars in `state/context.md`, and the vault (`People/` and the project's note). What turns up is recorded with its source. Only if someone is still missing do you ask, in one line and naming what you already found ("the event lists A and B, was there anyone else?"). Don't make up names.
4. For each entity: look for the existing one (name + aliases) → **update if it exists, create if not**.
5. Create the final note where it belongs: a meeting, a group project or a talk → `Meetings/YYYY-MM-DD - <slug>.md`, with `people`, `project` and `company` linked and a `summary`; a class or an idea → `Notes/`. If the raw one carries `yogurt: <id>`, the final one keeps it.
6. **Action items → planner** (not the vault), with the `capturer` and `logger` skills of the planner's repo and `drive-sync.sh pull` before and `push` after: what is evident is applied and reported, and you ask only about what is doubtful.
7. Move the raw one to `Archive/` and update `Home.md` or the MOCs if needed.
8. Commit and push. Show which entities you created or updated.

## Create and update entities
- **Person / company:** use the template; fill in `summary`, relationships and `context`. Interactions come out on their own through the Dataview view (don't enter them by hand).
- **Project:** it is the source of truth for the state. `## Current state` is updated by **the session that did the work, in the turn something changes**; the planner's logger and capturer also write there, in `## Closing` and in `## Learnings`. If you edit one by hand, respect the sections and the `module` (the planner uses it).
- **Decision (`Brain/Decisions/NNNN-*.md`):** prospective and **immutable**. If it changes, create a new ADR with `supersedes` and mark `superseded-by` in the old one. Body: Context · Decision ("We will…") · Alternatives · Consequences.
- **Lesson (`Brain/Lessons/`):** retrospective (what happened → why → rule). Link to the related ADR if there is one.

## The user's corrections and preferences (`Brain/`)

When the user corrects you or states a durable preference, it is recorded without waiting for them to ask.
- **Without asking:** a new lesson in `Brain/Lessons/`, or one more case in the one that already covers that rule (search before creating). Also an adjustment in `Brain/Conventions/` that changes no rule: adding the pointer to a lesson or correcting an outdated fact.
- **With the user's OK:** a new rule in `Brain/Conventions/`, promoting a lesson to a convention, or changing, deleting or softening a rule that is already there. Propose the exact line in the chat (file, where it goes and the text) and write it when they say yes. These are the rules every session opens before acting: `Conventions/` is kept short.
- **An agent with an assignment that says "don't touch the vault"** doesn't write here: it leaves the proposal where its assignment says.

**In a long conversation, what matters goes to the vault while it happens.** A result, a decision, a date, an answer from a third party or a fact that will be needed another day is written in the project's note (or in `Notes/`) in the turn it comes up, not at the end: if the context gets compacted, it is lost. When you close a stretch of work, one pass: what of everything discussed since the last write isn't in the vault?

## Closing: commit and push

Every time you write in the vault, at the end of the stretch:

```bash
git -C ~/second-brain status --short                          # what isn't part of your task is left out
git -C ~/second-brain add <paths you wrote>
git -C ~/second-brain commit -m "<what and where from, one line>"
git -C ~/second-brain pull --rebase --autostash               # if the remote moved on
git -C ~/second-brain push origin HEAD                        # fast-forward only, never --force
```

- If the vault has no remote yet (`git remote` shows nothing), the commit is enough: say so once, without repeating it at every close.
- Obsidian's Git plugin commits on its own every so often, but only with Obsidian open: it doesn't replace this step.
- Add your own paths, not `git add -A`: another session may be writing.
- If the `pull --rebase` conflicts, resolve it keeping both versions (never a blind `checkout --theirs`) or tell the user which file was left in conflict.
- If the push fails, say so at the close with the error; the commit stays local and gets pushed as soon as possible.

## Integration with the planner
The vault is **knowledge**; the planner is **operations** (tasks, plans, logs). The planner reads the state of `Projects/` and writes the distilled state there. Tasks aren't written in the vault: they go through `capturer`.

## Context cost
Nothing in the vault loads on its own. The notes in `Brain/Conventions/` are listed in `~/.claude/CLAUDE.md` and opened depending on the task (under 200 lines each). For the rest, search and preview the `summary` before opening the whole note.
