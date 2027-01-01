---
type: moc
summary: Index of the vault. The way in, for you and for the agent.
tags: [home, moc]
---
# 🧠 Home

The agent reads this first. The schema is in [[taxonomy]].

## Contexts
[[Work]] · [[Study]] · [[Life]]

## Active projects
```dataview
TABLE status, context, summary FROM "Projects" WHERE type = "project" AND status = "active" SORT context
```

## People
```dataview
TABLE company, roles, last-contact AS "Last contact" FROM "People" WHERE type = "person" SORT last-contact DESC
```

## Companies
```dataview
TABLE relationship, status, summary FROM "Companies" WHERE type = "company" SORT relationship
```

## Recent decisions
```dataview
TABLE status, date, project FROM "Brain/Decisions" WHERE type = "adr" SORT date DESC
```

## Structure
- **`People/` `Companies/` `Projects/` `Meetings/`**: one note for each person, company, project and meeting.
- **`Library/`**: what more than one project uses (`Models/`, `Papers/`, `Datasets/`, `Concepts/`).
- **`Notes/`**: loose notes, like a class or an idea.
- **`Brain/`**: how you work. `Conventions/` (current rules), `Decisions/`, `Lessons/`, `Stack/`.
- **`Inbox/`**: what comes in raw. It gets processed and emptied; the original goes to `Archive/`.
- **`MOCs/`**: maps by context. **`_meta/`**: the schema and the checks. **`Templates/`**: the templates.
- **`life-planner`**: a link to the planner. The vault is what you know; the planner, what you have to do.
