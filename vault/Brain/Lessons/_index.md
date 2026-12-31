---
type: meta
summary: Las lecciones, de la más nueva a la más vieja, con su regla.
tags: [brain, lessons]
---
# Lecciones

Qué pasó, por qué, y la regla. Se arranca de la plantilla `lesson`. Cuando una se vuelve firme, la regla se promueve a `Brain/Conventions/` y acá quedan los casos que la sostienen.

```dataview
TABLE rule AS "Regla", date AS "Fecha" FROM "Brain/Lessons" WHERE type = "lesson" SORT date DESC
```
