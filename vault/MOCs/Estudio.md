---
type: moc
context: estudio
summary: "Mapa del contexto Estudio: materias, trabajos y profesores."
tags: [moc]
---
# 🎓 Estudio

## Proyectos
```dataview
TABLE status, summary FROM "Projects" WHERE type = "project" AND contains(context, "estudio") SORT status
```

## Empresas e instituciones
```dataview
TABLE relationship, status, summary FROM "Companies" WHERE contains(context, "estudio") SORT relationship
```

## Personas
```dataview
TABLE company, roles, last-contact FROM "People" WHERE contains(context, "estudio")
```
