---
type: moc
summary: Índice del vault. Punto de entrada para vos y para el agente.
tags: [home, moc]
---
# 🧠 Home

El agente lee esto primero. El schema está en [[taxonomy]].

## Contextos
[[Trabajo]] · [[Estudio]] · [[Vida]]

## Proyectos activos
```dataview
TABLE status, context, summary FROM "Projects" WHERE type = "project" AND status = "active" SORT context
```

## Personas
```dataview
TABLE company, roles, last-contact AS "Último contacto" FROM "People" WHERE type = "person" SORT last-contact DESC
```

## Empresas
```dataview
TABLE relationship, status, summary FROM "Companies" WHERE type = "company" SORT relationship
```

## Decisiones recientes
```dataview
TABLE status, date, project FROM "Brain/Decisions" WHERE type = "adr" SORT date DESC
```

## Estructura
- **`People/` `Companies/` `Projects/` `Meetings/`**: una nota por cada persona, empresa, proyecto y reunión.
- **`Library/`**: lo que usa más de un proyecto (`Models/`, `Papers/`, `Datasets/`, `Concepts/`).
- **`Notes/`**: notas sueltas, como una clase o una idea.
- **`Brain/`**: cómo trabajás. `Conventions/` (reglas vigentes), `Decisions/`, `Lessons/`, `Stack/`.
- **`Inbox/`**: lo que entra crudo. Se procesa y se vacía; el original va a `Archive/`.
- **`MOCs/`**: mapas por contexto. **`_meta/`**: el schema y los chequeos. **`Templates/`**: las plantillas.
- **`life-planner`**: un enlace al planner. El vault es lo que sabés; el planner, lo que tenés que hacer.
