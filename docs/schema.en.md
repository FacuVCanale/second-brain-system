---
type: meta
summary: "Vault schema: note types, frontmatter and closed vocabulary. The contract the agent reads before creating or editing a note."
tags: [meta, schema]
---
# Vault schema (`taxonomy`)

> Contract for the agent (Claude Code) and for any skill that writes to the vault. **Read this before creating or editing notes.** Think of it as the system's `schema.sql`.
>
> Every example uses an **invented cast** (nothing real): people *Ana Pérez* and *Beto Díaz*; companies *Acme Corp* and *Globex*; program-project *Aurora* (modules *Backend* / *Data* / *App*) and simple project *Faro*; models *orion* and *rotor*; dataset *atlas*.

## Golden rules
1. **One entity = one note.** Before creating, search by title + `aliases`. If it exists, **update (merge), don't duplicate.**
2. **`summary` is mandatory** on every note (1-2 sentences). It's what lets you preview without opening the file → it directly controls the agent's context cost.
3. On a **contradiction** between sources, flag it explicitly in the note; don't silently overwrite.
4. **Relationships via wikilink** in the frontmatter (`company: "[[Acme Corp]]"`). Views come from backlinks + Dataview, never hand-edited.
5. **The Inbox is raw**: it gets processed and emptied. Don't delete the source until its content is promoted.
6. **Three layers of technical knowledge.** Before writing, ask TWO **separate** questions:
   **(a)** Does the note describe something in the world that exists independently of the project (*"what X is"*), or is it your own work/state/decision (*"what we did / how we applied X"*)?
   **(b)** If it's *"what X is"*: would **some project other than the current one** cite it, or **only this one**?

   | (a) nature | (b) reuse | Destination |
   |---|---|---|
   | own work | — | **Notebook** → `Projects/<Project>/<Module>/` with module prefix (`data-*`); links to the reference, doesn't copy it |
   | reference *"what X is"* | **only this project** | **Single-project reference** → `Projects/<Project>/Reference/`, **no prefix**, tags by topic |
   | reference *"what X is"* | **2+ projects** | **Global Library** → `Library/{Models,Papers,Datasets,Concepts}/`, **no prefix**, project-agnostic |

   **Promotion rule** (same as `Lessons → Conventions`): a reference is born in `Projects/<Project>/Reference/`; the day a 2nd project cites it, it **moves** to `Library/`. Don't guess future reuse: start local and promote when it materializes. *E.g.: the model `rotor` lives in `Projects/Aurora/Reference/Models/` (today only Aurora uses it); `orion` and the dataset `atlas` are in `Library/` because both Aurora **and** Faro cite them.* The mistake to avoid: putting something in `Library/` that fails (b) just because "it exists in the world". That's what breaks it.

## Types (`type`)
`person` · `company` · `project` · `meeting` · `note` · `model` · `concept` · `adr` · `lesson` · `resource` · `moc` · `meta`

## Closed vocabulary
- **status**: `active` · `dormant` · `closed` · `archived`
- **adr.status**: `proposed` · `accepted` · `superseded`
- **context**: `work` · `study` · `life` (can be a list if it crosses contexts)
- **company.relationship**: `client` · `partner` · `competitor` · `institution` · `vendor` · `infra` · `prospect`
- **person.roles**: `client` · `colleague` · `stakeholder` · `integrator` · `employee` · `professor` · `classmate` · `investor` · `contact`
- **meeting.kind**: `work-meeting` · `group-project` · `talk-event` · `class` · `personal-idea`

> The vocabulary is **closed** on purpose: no values are invented outside these lists. That's what keeps Dataview views consistent and filterable. Adapt the lists to your life, but keep them closed.

## Frontmatter by type

**person**: `type, aliases[], company "[[ ]]", roles[], projects[], context[], org, email, last-contact, summary, tags[person]`
**company**: `type, aliases[], website, industry, relationship[], people[], projects[], context[], status, summary, tags[company]`
**project**: `type, status, context, module(planner slug), repos[], people[], companies[], decisions[], summary, tags[project,...]`
  · fixed sections: `## Current state` · `## Closing` · `## Learnings` · `## Knowledge (Brain)` · `## Active tasks`
**adr**: `type, id, status, date, project "[[ ]]", supersedes, superseded-by, summary, tags[adr]`
  · sections: `## Context` · `## Decision` ("We will…") · `## Alternatives` · `## Consequences`
**meeting**: `type, kind, date, people[], project "[[ ]]", company "[[ ]]", context, summary, yogurt?, tags[meeting]` (`yogurt`: id of the recording, if it came from one; that's how `/intake` knows it already has a note)
**note**: `type, context, source, summary, tags[note]`
**lesson**: `type, date, rule, area, summary, tags[lesson]` (format what happened→why→rule; lives in `Brain/Lessons/`)
**resource**: `type, kind(paper|dataset|snippet|link), url, topic, domain, summary, tags[resource]` (lives in `Library/Papers/` or `Library/Datasets/`)
**model**: `type, family(classic-ml|deep-nn|process-based|hybrid), learning(supervised|self-supervised|unsupervised|na), domain, aliases[], ref, summary, tags[model]` (reusable model/architecture/algorithm; lives in `Library/Models/`)
**concept**: `type, domain, aliases[], ref, summary, tags[concept]` (reusable domain concept; lives in `Library/Concepts/`)

**A new theme isn't a new type.** `type` is closed vocabulary: whatever cuts across contexts is solved with an existing `type` plus a **tag** and the fields it needs. Example, a trip:

**trip**: it's a `type: project` with the `trip` tag: `type: project, status, context, module, start(YYYY-MM-DD), end(YYYY-MM-DD), firm-dates(bool), destinations[], base, people[], estimated-cost, actual-cost, summary, tags[project, trip]`
  · it adds an `## Itinerary` section to a project's fixed ones.
  · timing comes from `start`/`end`, not from `status`: the MOC splits upcoming from past by comparing `end` with today. `status` says whether work is left, not whether the trip happened.
  · its `## Closing` (bookings and decisions) is gathered with every other trip's into one list → each item must make sense **outside its note** ("train Lisbon→Porto, May 12", not "the train").

## File naming
- **People and companies**: **readable title** → `Ana Pérez.md`, `Acme Corp.md`.
- **Projects and modules**: **kebab**, same as `module` → `aurora.md`, `aurora-data.md` (`[[Aurora]]` still resolves).
- **Time-based** (meeting, capture): **ISO prefix** → `2026-02-10 - aurora-kickoff.md`.
- **ADR / concepts**: **kebab** → `Brain/Decisions/0001-export-format.md`, `Notes/some-concept.md`.
- **Library and Reference** (model/paper/dataset/concept): **kebab by canonical name**, no project prefix → `Library/Models/orion.md`, `Library/Papers/<paper>.md`, or `Projects/<Project>/Reference/Models/rotor.md` if single-project (rule 6). The module prefix is reserved for the **notebook** (`Projects/Aurora/Data/data-notes.md`).

## Program-project structure (several modules)
When a project grows into several modules (e.g. *Aurora*), sub-structure `Projects/<Project>/`:
- the **hub** (`type: project` root) stays at the folder root (`Projects/Aurora/aurora.md`);
- one **folder per module** in PascalCase (`Backend/`, `Data/`, `App/`), each with its module note (`type: project`, its `module` slug) + the notebook with prefix (`data-*`);
- a **`Reference/`** folder for single-project reference (rule 6).

> ⚠️ The planner's extractor walks `Projects/**` **recursively** and identifies the note by its **`basename` == `module` slug** (not by folder). That's why **moving notes into subfolders is safe** (it doesn't touch wikilinks, which resolve by name in Obsidian, nor the planner mapping). **Renaming the file is NOT**: it breaks the `[[wikilinks]]` and the `module ↔ repo ↔ milestone` link.

## A note earns its place by what it holds, not by what it points to

**There are no hallway notes.** A file whose body is "this lives in that repo" isn't a note: it's a redirect with frontmatter. If handing its detail over to a repo leaves a note with nothing of its own, **it doesn't become a stub: it's folded into one line** in the note someone actually reads (the module's hub, `_index.md`) and the file is deleted, repointing its wikilinks.

| Stays | Folds into one line |
|---|---|
| The number quoted in meetings, and what you can claim with it | The summary of what the repo already says |
| The impact on the client, or where some paperwork stands | "We decided X, the detail is in that ADR" |
| "What X is in the world", when the repo has "how we run it" | A pointer with no data of its own |

A pointer to the repo is right **alongside** the note's own content, never **instead** of it. It goes in the frontmatter (`repo:` and `repo-docs: []`) and in a line below it saying what's there and what stays here; the repo file carries the reverse line. The question that decides: **"would anyone open this file twice?"**

## ADR ≠ Lesson
- **ADR** (`Brain/Decisions/`): prospective and **immutable**, "why we chose X". If it changes, a new ADR is created with `supersedes`, and the old one only gets `superseded-by`.
- **Lesson** (`Brain/Lessons/`): retrospective, "what we learned when something happened/went wrong". It links to the ADR, doesn't replace it.
- **Convention** (`Brain/Conventions/`): the current rule, in 1 to 3 lines, with its why and a link to the lesson. No cases, quotes or dates. The agent writes lessons without asking; a new or changed convention needs the user's yes.

## Planner integration
- `Projects/` notes are the **source of truth for state**. `## Current state` is written by the session that did the work, in the same turn something changes. The planner (skills `logger`/`capturer`/`archiver`) also **writes** there and in `## Closing` / `## Learnings` / `## Active tasks`; the planner (`daily-planner`/`weekly-reviewer`/`goals-reviewer`) **reads** `## Closing` / `## Current state` via the extractor.
- `module:` is the **slug** that links milestone ↔ project note ↔ repo: each planner milestone points at the note with `note: [[<module>]]`, and `state/repo-map.json` maps the repos. **Don't change it** without updating both.
- The planner's scripts find a project's sections and its `status` **by name**. Write in the words the note already uses: a new one is in English, and one that already has other words keeps them. The words that count as the same are in `vocabulary.json`, in the planner's repo.
- Links `Projects/ → Brain/` are **one-way**. No planner skill edits `Brain/Conventions/`.
