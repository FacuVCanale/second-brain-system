---
type: moc
context: study
summary: "Map of the Study context: courses, assignments and professors."
tags: [moc]
---
# 🎓 Study

## Projects
```dataview
TABLE status, summary FROM "Projects" WHERE type = "project" AND contains(context, "study") SORT status
```

## Companies and institutions
```dataview
TABLE relationship, status, summary FROM "Companies" WHERE contains(context, "study") SORT relationship
```

## People
```dataview
TABLE company, roles, last-contact FROM "People" WHERE contains(context, "study")
```
