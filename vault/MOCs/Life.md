---
type: moc
context: life
summary: "Map of the Life context: personal matters, paperwork and trips."
tags: [moc]
---
# 🌱 Life

## Projects
```dataview
TABLE status, summary FROM "Projects" WHERE type = "project" AND contains(context, "life") SORT status
```

## Companies and institutions
```dataview
TABLE relationship, status, summary FROM "Companies" WHERE contains(context, "life") SORT relationship
```

## People
```dataview
TABLE company, roles, last-contact FROM "People" WHERE contains(context, "life")
```
