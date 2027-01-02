---
name: overview
description: Tell the user how everything is going, across every project and not just the planner - what was left unresolved from past days, what is on today and what is on in the coming days (7 unless they say otherwise), with tasks, meetings, trips, waits, promises and things left hanging in a chat. Use when they say "tell me about today and the next few days", "how am I doing", "how is the week looking", "what do I have pending", "what was left hanging", "what am I missing", "catch me up", "what's on these days", "contame hoy y los próximos días", "cómo vengo", "cómo viene la semana", "qué tengo pendiente", "qué quedó colgado", "qué me falta", "poneme al día", or come back after a few days without looking. To plan the day with times, decide what to do now or write the board, use `daily-planner`.
---

# Overview

It answers three questions, in this order: **what was left unresolved, what is on today, what is coming.** It reports; it doesn't schedule. It doesn't write `plans/`, change priorities or send anything.

The planner is one more source. What helps most usually isn't there: a meeting that was canceled with three topics in it, something the user promised in a chat, a result someone else owes them.

All the commands and the `state/` paths are from the root of this repo, even if the session is in another folder: three levels above this skill (resolving the link, if it is linked). Before you start, read `state/context.md`: `## Overview` (the user's own sources, what isn't opened, what is kept somewhere else), `## Calendars` and `## Place and time zone`. What it says there overrides this skill.

Answer in the user's language, headings included, and write in the words the file or the vault already uses: section names and values come from the vault's own `_meta/taxonomy.md`, and `vocabulary.json`, at the root of this repo, says which words count as the same (`## Overview` can be `## Panorama`).

## 1. The window and the time zone

- **Ahead:** 7 days counting from today, or whatever they say ("this month", "until I'm back"). A hard date that falls just after (up to one more week) goes in one line at the end.
- **Back:** 7 days, or since the last time they asked if that was earlier. What is overdue and what waits on someone else goes in no matter how old it is.
- **The time is that of the place where the user is**, not the machine's or Buenos Aires'. It comes from `## Place and time zone`, and from the lodging and the tickets in the calendar. It is stated once, at the top.

## 2. Gather

If `python3 input/intake.py status` shows that the last full batch is more than a day old, run the `intake` skill first: the overview comes from tasks and notes that are up to date. If the user is in a hurry, go on and say so in the last line. Without a vault, don't run it: go on with what there is and say that there too. A mail account that fell further behind than the others is mentioned in one line: it is a mailbox that didn't open, and running the intake again doesn't open it.

`gather.py` is in this skill's folder:

```bash
python3 .claude/skills/overview/gather.py --back 7 --ahead 7 --out <temporary folder>/overview.md
```

It takes one or two minutes and only reads (the only writing is the planner's `pull` and the vault's). It leaves in one file: the overdue tasks, the ones coming due, the waits with their days, the next action of each `must`, the task check, the changes in the vault, the chats, the live agents and the open PRs. Read the whole file. What a source couldn't give is written down as `COULD NOT`; one that isn't installed or set up goes in "Not set up" and isn't an error.

Optional sources:

- **WhatsApp**, with [`wacli`](https://github.com/openclaw/wacli): it reads only the chats in `state/chats.txt`, one per line, `JID | name`. Of the others it says there was activity, without opening them.
- **Vault and agents**: `overview.vault` (default `~/second-brain`) and `overview.agents` (a command that lists them) in `state/config.json`.

Separately, with the connectors and in the same go:

| Source | What to look at |
|---|---|
| Google Calendar | The ones in `## Calendars`, the whole window. If one only gives free or busy, it goes as "<calendar>, busy", without guessing the title |
| The meetings app, if there is one | Meetings in the window back with no note in the vault |
| Vault | `## Current state` of each note that changed or has something in the window, and the trip's note if they are traveling |
| Audio | The ones the file marks `[audio]` in a chat where an answer is expected: they are transcribed, if there is something to do it with |

On a local model (`LOCAL_SESSION` is set) there are no connectors: leave the calendar out and say so in one line.

**What isn't opened:** a chat that isn't in `state/chats.txt`, and data about another person's money or health. If a chat about work, a trip or a new plan shows up in "With activity, not opened", propose adding it.

## 3. Look for what was left unresolved

This is the part that doesn't come from any list. Go through all of it:

1. **What is overdue**, and whether it still makes sense.
2. **Meetings that didn't happen.** The topics meant for them are still open even if the date has passed. Look for "we're canceling", "let's leave it for" and the task that said "at the meeting on the…", in the language of the chat.
3. **What the user said they were going to do** in a chat and doesn't show up as done. Also the lists they write to themselves.
4. **What someone else owes them:** who, what and since when. A result promised "when I get back home" counts.
5. **What was decided in conversation and never written down:** it contradicts a task or an old note.
6. **What was left running:** rented machines, subscriptions and trials that charge on their own, stuck agents.
7. **What isn't in the planner:** a new project with someone, a loose promise.

What the user said waits until a date doesn't go in "Unresolved" before that date: it goes in one line in "Waiting on others", or on its day.

Each thing is checked to be open in its source before naming it (chat, repo, note, file). What is already done isn't reported as pending: it gets closed. If two sources contradict each other, the newest one holds, and what the user said holds over all of them.

With the calendar, two traps: the events Gmail creates stay even if the ticket was canceled (check them against the trip's note), and the recurring ones from another stage of life (get-togethers in another city) aren't plans.

## 4. Leave it up to date

- What is evident is updated without asking, by the rules of `archiver` and `capturer`: archive what is done, correct a `next:` that went stale, write down the new wait. Right before editing, `./scripts/drive-sync.sh pull`; when you finish, `push`. Another session may be editing the same file.
- A decision that wasn't in the vault goes to the project's note, with commit and push.
- A new date for something overdue isn't made up: it stays overdue and you say what would unblock it.
- A new task is created only if the user named it as something to do. The rest is reported.

## 5. Report it

Short, in everyday words, without ids, branches, acronyms or skill names. It fits in a screen and a half.

```markdown
**<day and time, city>.** <The most important thing, in one or two sentences: what needs their hand and by when.>

## Unresolved
<From most to least urgent. Each one: what it is, why it is still open and what would unblock it. 7 at most.>

## Today
<Only what is left of the day from now on.>

## Next 7 days
<Table: day · what is on · what has to be done. Every day, the empty ones too.>

## Waiting on others
<One line per person: what and since when. No action by the user.>

<Last line: what I updated and what I couldn't look at.>
```

- **Each thing appears only once.** If it has a day, it goes on its day; if not, in "Unresolved".
- **What the user does and what someone else does go apart.** An agent at work isn't something pending for them.
- If they are traveling, the journey comes first: what time it leaves, where from and what clashes with a meeting.
- The hard date that falls after the window, in one line.
- No questions at the end and no menu of options. If something can only be done by the user, it has already been said above.

## Before showing it

- Did I check the time just now, and has nothing in "Today" already happened?
- Does every active milestone in `state/tasks.md` appear, even if only in an "Also open" line? One with no date or no rush gets named all the same.
- Did I see each pending thing open in its source, or do I say that I couldn't check it?
- Did I go through the seven points in section 3, and not only the tasks?
- Is each time in the zone of the city where they are that day?
- Is there anything that `## Overview` asks not to report, or about someone else's health or money? It comes out.
