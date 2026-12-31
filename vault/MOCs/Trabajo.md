---
type: moc
context: trabajo
summary: "Mapa del contexto Trabajo: proyectos, clientes y gente."
tags: [moc]
---
# 🗂️ Trabajo

## Proyectos
```dataview
TABLE status, summary FROM "Projects" WHERE type = "project" AND contains(context, "trabajo") SORT status
```

## Empresas e instituciones
```dataview
TABLE relationship, status, summary FROM "Companies" WHERE contains(context, "trabajo") SORT relationship
```

## Personas
```dataview
TABLE company, roles, last-contact FROM "People" WHERE contains(context, "trabajo")
```
