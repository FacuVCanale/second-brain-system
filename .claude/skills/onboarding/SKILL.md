---
name: onboarding
description: Inicializa o completa context.md, goals.md y tasks.md de cc-life-planner cuando el usuario quiere configurar el planner.
---

# Onboarding

Dejá el planner utilizable con contexto, objetivos y milestones según [docs/PROYECTOS.md](../../../docs/PROYECTOS.md). Aceptá información en bulk y no fuerces una entrevista si el usuario ya dio los datos.

## Inicio

Si falta `state/config.json`, copialo de `examples/config.example.json` (viene con `"drive": false`: sin sync; con Drive ya configurado según `docs/SYNC.md`, sacá esa línea). Después ejecutá `./scripts/drive-sync.sh pull`. Leé `state/context.md`, `state/goals.md` y `state/tasks.md`.

- Si están vacíos, completalos incrementalmente.
- Si contienen datos, preservalos y agregá el delta. Sobrescribir requiere confirmación explícita.
- Una corrección nueva del usuario reemplaza el dato viejo; no resucites tareas declaradas hechas.

Hacé como máximo una pregunta por turno, agrupando campos relacionados. Los datos faltantes no esenciales quedan como `TBD`.

## Contexto

Capturá:

- Recurrentes con día/hora y `attention: full|partial|passive` (`full` por default).
- Ventanas de energía.
- Capacidad, días cortos, buffers y hábitos diarios.
- Calendarios que se leen, con su nombre exacto y si es propio o de un equipo (`## Calendarios`), y dónde está el usuario y en qué zona (`## Lugar y zona horaria`).

Guardá fechas en ISO y usá America/Argentina/Buenos_Aires. Los hábitos viven en `state/context.md`, no en tasks. Preguntá también cuánto se estiran o se achican sus estimaciones por tipo de trabajo (`## Calibración`); si no lo sabe, dejá la sección sin factores.

En `state/config.json` completá `categorias` con los prefijos de módulo del usuario y `limpieza_zona` con su zona horaria. Lo leen el viewer, la calibración y la limpieza semanal. Si el usuario loguea desde git, armá `state/repo-map.json` con el formato de `examples/repo-map.example.json`: sus mails de autor y sus repos.

## Objetivos

Usá los horizontes corto, mediano y largo. No conviertas algo planificado en logrado. Si un horizonte no aplica, dejalo explícitamente vacío.

## Proyectos, milestones y tareas

Identificá los proyectos en las carpetas de `~/second-brain/Projects/`; si no hay vault, preguntalos y usalos como `##` de `tasks.md`. Cada milestone tiene un resultado que termina; no uses una materia o frente continuo como milestone sin definir su resultado. Para cada uno, resolvé ID `ms-<slug>`, prioridad, estado, vencimiento duro o `—`, `nota: [[slug]]` o `—`, `cierra cuando:` (obligatorio, ver `PROYECTOS.md`) y una próxima acción concreta. Usá el formato de la spec para `## Proyecto` y `### Milestone (id: ...)`.

La prioridad es obligatoria. Si falta, proponela y esperá confirmación del usuario; un milestone nuevo `tengo que` requiere su sí. Contá activos y en espera: máximo 6 `tengo que`; si no hay lugar, el usuario decide cuál baja. Un milestone en espera guarda quién, qué y `desde YYYY-MM-DD`; no inventes inicios históricos. Pausados viven completos en `state/tasks-pausadas.md` y no se reactivan desde onboarding.

Cada tarea es una línea breve dentro de su milestone:

```markdown
- [ ] <acción concreta> (id: <slug>)
```

Agregá vencimiento, estimación o dependencia sólo si se conocen; hasta unos 200 caracteres, sin energía ni historia. Ordená milestones por prioridad y fecha. Lo que falte ubicar queda en `## Bandeja` al final de tasks, para repartir en la captura siguiente o revisión semanal. Toda edición es delta y una tarea hecha no entra como pendiente.

## Bootstrap opcional del vault

Sólo si el usuario lo acepta, creá notas en `~/second-brain/Projects/` según la taxonomía vigente. Localizá por slug con `viewer/vault-extractor.js`, no por carpeta hardcodeada, y guardá el vínculo en `nota:`. No es obligatorio crear una nota por milestone.

Cada nota usa, en orden: `## Estado actual`, `## Cierre` si tiene final definible, `## Aprendizajes`, `## Conocimiento (Brain)`, `## Tasks activas`. Regenerá `Tasks activas` desde todos los milestones cuya `nota:` apunta a esa nota: nombre, prioridad, estado y tareas abiertas debajo. No edites `Brain/Conventions/`.

## Cierre

Mostrá milestones por prioridad (incluido el tope), tareas, Bandeja, goals y restricciones. Señalá datos faltantes y goals cortos sin acción asociada. Si el usuario pide planificar, pasá a `planner-diario`; no lo conviertas en un paso obligatorio. Ejecutá `./scripts/drive-sync.sh push` después de las escrituras operacionales.
