---
name: yogurt-os
description: Process a meeting, talk, class or idea recorded with Yogurt (the local Mac app) into a note in the vault, committed and pushed, and reconcile what changes in the planner; also find in the audio or the transcript what someone said. Use when the user asks to process, summarize or look something up in a meeting, even if they don't name the app ("process the last meeting", "what did Ana say about the price?", "procesá la reunión", "resumime la charla de hoy", "qué dijo X en la reunión"). To process everything new in one go, `intake`.
---

# Yogurt OS

A Yogurt meeting → **(1)** the note in the vault and **(2)** the changes in the planner.

Answer and write in the user's language, with the words the file or the vault already uses: section names and values come from the vault's own `_meta/taxonomy.md` and from the notes already in `Inbox/yogurt/`, and `vocabulary.json`, at the root of this repo, says which words count as the same. The names below are the English ones.

Before you start, read `## Meetings` (or `## Reuniones`) in `state/context.md` (the app's folders, terms it transcribes wrong, the user's own kinds). What it says there overrides this skill. The user's name is `name` (or `nombre`) in `state/config.json`.

## Principles

- **Don't make up** dates, owners, decisions or progress. If the transcript doesn't say it, mark it (`@?`, no date, "(unclear)").
- **The speaker label is the microphone, not the person.** Two people in the same room come out under the same label. Owners and quotes are attributed by content (whose meeting it is, who each one is talking to, what the vault says); if that isn't enough, "A or B" or a question to the user. Never "X barely spoke" from counting labels.
- **"It wasn't asked", "it wasn't discussed" and "it was left unclear" are checked before writing them.** For each topic, reread the whole stretch looking for the meaning, not the words of the question: "the insurance covers that" answers who pays, and "I'll leave it as an open question" answers that they don't know. A list of questions made before the meeting isn't the mold to read it with. If the user corrects the note, first reopen the transcript and then answer them.
- **The note is built from the transcript, never from the app's summary.** The summary helps you find your way: it can make up a date, change a task's owner or skip a disagreement.
- If something fails, say so explicitly and go on with what you have.

## 1. Get the content

It is all on disk; `input/yogurt.py` reads it and never writes to the app's data. Run it from the root of this repo, even if the session is in another folder: it is the one that contains `input/`, three levels above this skill (resolving the link, if it is linked).

```bash
python3 input/yogurt.py list                             # the last two weeks; --all
python3 input/yogurt.py show latest                      # who spoke, the user's notes, summary, paths of the audio
python3 input/yogurt.py transcript latest --out <temporary folder>/t.md
python3 input/yogurt.py screenshots latest               # screenshots taken during the meeting
python3 input/yogurt.py audio latest --from 50:37 --dur 80 --out <temporary folder>/stretch.wav
```

Instead of `latest` you can give the beginning of the id or part of the title.

- **Choosing the meeting.** By default, the most recent one that has ended; if the user specifies ("the 10 o'clock one", a title), by title, time or participants. With a single clear candidate, go ahead and say so in the first line of the answer. Ask only if two or more match equally well, and list them with title, time and participants.
- **"summary only (imported)":** there is no transcript. Use the note already in the vault; if there isn't one, tell the user that no transcript was kept and ask whether they have it.
- **"in progress"** or **"transcription not finished":** `transcript` refuses on purpose. Don't build the note; say so.
- **Read the whole transcript.**

## 2. What was shown on screen

Yogurt doesn't keep the screen. What is left in the transcript is "look at this", "better metric here", without the number.

1. `screenshots`: what the user took with the Mac's shortcut during the meeting, in the folder where the Mac keeps them (`SCREENSHOTS_DIR` if they are in another one). Look at all of them.
2. List, with its time, what was pointed at and not said: tables, figures, names, links.
3. Look for it in the source of what was shared: the project's repo (`git fetch` and `git show origin/<branch>:…`, without switching branches), the PDF or the slides, Drive, the mail or the chat.
4. What is missing and changes a decision, a task or a figure is asked of the user in a single message ("do you have X's slides?"). The rest goes in the note as "it was shown and wasn't recorded".

The section "What was shown on screen" says where each fact came from: screenshot, repo or said out loud. A figure from the repo may be newer than the one that was shown: it goes with its date. If the image and the audio differ, the image holds, unless it went out of date during the meeting, and the difference is noted.

## 3. The transcription's mistakes

- **Technical terms and names.** It writes what it hears: "sci-fi" for CIFAR, "the lost" for the loss. They are corrected with the project's note in the vault and with the ones in `## Meetings`, and the correction is noted. What can't be backed up goes as "(unclear)".
- **What someone reads out loud in another language** comes out as nonsense. Look for the original text.
- **The user's microphone in silence** produces "Yeah", "Okay", "Mm-hmm" or a sentence in another language. They aren't answers of theirs: they never count as the user having accepted something.
- **Who is speaking.** `<name> (mic)` is the user's microphone. If their full name also appears as a speaker, those are other people's voices with the wrong label. In an in-person meeting, `Speaker 1 (<name>'s mic)` is anyone in the room. In a quick back and forth, the last sentence of a turn often belongs to whoever speaks next.

**What changes a decision, an owner, a date or a figure and can't be understood gets listened to.** The audio is kept: cut the stretch with `audio` and transcribe it with another model.

```bash
caffeinate -i uv run .claude/skills/transcribe-audio/transcribe.py <temporary folder>/stretch.wav
```

If the stretch is short, pass it the language that is spoken there (`--lang es`). That second model makes mistakes too: if the two differ and the context doesn't settle it, ask.

## 4. Kind of session and structure

The kind is a value of `meeting.kind` in the vault's `_meta/taxonomy.md`: if it has another name there, that name holds.

| kind | signs | sections |
|---|---|---|
| `work-meeting` | clients or projects, business decisions, deadlines | TL;DR · Decisions (**what** — why) · Action items · Open questions · Quotes (3 to 6, literal, with the speaker) · Connections |
| `group-project` | classmates, a group assignment, splitting the work | What was discussed · Split (who does what) · Technical decisions · Blockers / doubts · Connections |
| `talk-event` | talk, conference, networking, informal 1:1 | TL;DR · Insights · People (name — who they are — contact) · Follow-ups · Quotes |
| `personal-idea` | the user alone, thinking out loud | Structured brain dump · Actionable ideas · To capture (what goes to the planner's Unsorted) |
| `class` | a teacher explaining, theoretical concepts | Key concepts · Definitions · Examples · Doubts / to review · Possible exam questions · Connections |

If it doesn't clearly fit, the sections of `work-meeting`. The kind comes from the content and the participants; if you really can't tell between two, ask once.

- Action items in the syntax of the **Tasks** plugin: `- [ ] <task> (@owner) [0:46:02] 📅 YYYY-MM-DD` (leave out what isn't known). The time in the transcript goes before the 📅, which has to end the line: otherwise the plugin doesn't read the due date. Decisions carry their time too.
- "Connections" are links in the vault, `- [[project, person or course]]`.
- **Open questions** (and any "missing" or "undefined"): each one says what state it was left in, with its quote.
  - *They don't know or are finding out*: who, with the sentence. Don't propose asking again: it is waiting on them.
  - *Implicit*: the sentence that answers it and which part wasn't named.
  - *It doesn't appear*: only after rereading the stretch. Write "I didn't find it in the transcript", and only those are proposed as a question to send.
- If a screen was shared, any kind adds `## What was shown on screen` before Decisions (or before the last block): slide by slide or screen by screen, its content transcribed, tables as tables, dates and numbers literal. What comes out of there also goes into TL;DR, Decisions and Action items.

## 5. Write the note in the vault

With the tools of the `second-brain` MCP or straight on the file:

- **The note:** `Inbox/yogurt/YYYY-MM-DD-<kind>-<slug>.md` (slug in kebab, no accents or spaces). **The transcript:** `Inbox/yogurt/transcripts/YYYY-MM-DD-<slug>-transcript.md`, with `tags: [yogurt, transcript]`, `date`, `source: yogurt` and `meeting: "[[<note>]]"`. The name of a patient or of a third party who has nothing to do with the meeting is replaced with their role.
- Frontmatter of the note: `tags: [yogurt, <kind>]`, `kind`, `date`, `source: yogurt`, `yogurt: <id>`, `people: [...]`, `created` and `transcript: "[[…]]"`. The `yogurt: <id>` is what tells `/intake` that this meeting already has a note: it is kept when the note moves to `Meetings/`.
- It starts with `# <Title>` and one line of context, `> <kind> · <date> · <participants/duration>`.
- **Idempotence:** before writing, check whether there is already a note for that meeting (in `Meetings/` too). If there is, ask whether to overwrite it or add to it.
- **Commit and push** as soon as it is written, only the paths you wrote, as the `second-brain` skill says ("Closing: commit and push"). If the push fails, say so at the close with the error.

Moving the note from the Inbox to its entities (people, company, project) is done by the `second-brain` skill. If the user asked to process the whole meeting, go on with that in the same turn.

## 6. Bridge to the planner

It runs whenever the session touches something in one of the user's projects, also if it only closes or moves what was already there. If there is nothing to reconcile, skip it without a word. If they asked only for the vault ("put this in the vault"), reconcile all the same without writing and offer the delta in one line at the end.

The format and the writing rules are those of `docs/PROJECTS.md` and the `capturer` skill: read them first.

1. **Pull first:** `./scripts/drive-sync.sh pull`.
2. **Reconcile before creating.** For each topic, search `state/tasks.md`, `state/tasks-paused.md` (or `state/tasks-pausadas.md`, if that is the one there) and `state/tasks-archive.md` (by person, project, words and id) and classify it:
   - **close**: the meeting shows it was already done or is no longer going ahead; with the evidence (what was said or shown).
   - **update**: the text, the `next:`, the date or the status changed.
   - **sub-item** of a task that already exists. Questions and points to raise with someone are sub-items of a single task ("Meeting with X"), not one task each.
   - **wait**: what someone else has to do. It goes as `waiting on <who> (<what>) since <date>` on the task or milestone it holds up, never as a task of the user's.
   - **create**: only an action by the user that isn't in any of the three files, with `capturer`'s checks. A loose idea or an action without a clear milestone goes to `## Unsorted`. A deadline or an estimate that wasn't said is left out.
3. **Progress**: real progress by the user on an existing task ("I finished the mobile view") also goes to the log, with the `logger` skill. The log doesn't close the task: that goes in **close**.
4. **What is evident is applied and reported in one line; ask only about what is doubtful**: a complex task that may have finished, changed or turned into another, an owner that was left unclear, or a new task the user didn't say they were going to do. All of that together, in a single message of a few lines.
5. When you finish, `./scripts/drive-sync.sh push`.

## 7. Close

- **Folder in the app**, if the `yogurt` MCP is connected with permission to make changes and `## Meetings` says which folders there are: file the meeting in its own with `add_to_folder` (or `accept_folder_suggestion` if the app's suggestion is the right one). The transcript is still read with `input/yogurt.py`.
- **In the chat, short:** the path of the note and the pushed commit (or the error); what was shown on screen, where it was recovered from and what is missing; what was closed, updated or created in the planner and the question that is left; and a two-line summary.

Several meetings in one request ("process today's 3"): the whole flow for each one.

## Notes

- The data lives in `~/Library/Application Support/Yogurt/` (`yogurt.db` and `meetings/<id>/me.m4a`, `them.m4a`). If a new version of the app changes the database, the tests still pass (they use their own database): the one that tells you is `list`.
- `settings.json` and `companion.json` in that folder hold keys: they aren't read or printed.
