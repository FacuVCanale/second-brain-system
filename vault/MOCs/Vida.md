---
type: moc
context: vida
summary: "Mapa del contexto Vida: lo personal, los trámites y los viajes."
tags: [moc]
---
# 🌱 Vida

## Proyectos
```dataview
TABLE status, summary FROM "Projects" WHERE type = "project" AND contains(context, "vida") SORT status
```

## Empresas e instituciones
```dataview
TABLE relationship, status, summary FROM "Companies" WHERE contains(context, "vida") SORT relationship
```

## Personas
```dataview
TABLE company, roles, last-contact FROM "People" WHERE contains(context, "vida")
```
