---
type: moc
context: work
summary: "Map of the Work context: projects, clients and people."
tags: [moc]
---
# 🗂️ Work

## Projects
```dataview
TABLE status, summary FROM "Projects" WHERE type = "project" AND contains(context, "work") SORT status
```

## Companies and institutions
```dataview
TABLE relationship, status, summary FROM "Companies" WHERE contains(context, "work") SORT relationship
```

## People
```dataview
TABLE company, roles, last-contact FROM "People" WHERE contains(context, "work")
```
