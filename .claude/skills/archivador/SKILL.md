---
name: archivador
description: Archiva tareas y milestones cerrados y resuelve estados partial/deferred del planner. Usá al ejecutar /archivar o como preparación de /plan-hoy.
---

# Archivador

Mantené milestones y tareas vigentes según [docs/PROYECTOS.md](../../../docs/PROYECTOS.md). Archivá lo cerrado, conservá lo pausado como trabajo vivo y no resucites tareas que el usuario declaró hechas.

## Alcance

- Lee `state/tasks.md`, `state/tasks-archive.md`, `state/tasks-pausadas.md` y el log de ayer.
- Escribe sólo esos archivos de tasks y las secciones derivadas `## Tasks activas`/`status` de las notas del vault afectadas.
- Nunca modifica `log/*.json` ni `Brain/Conventions/`.
- En el flujo operacional, `./scripts/drive-sync.sh pull` va antes de leer y `push` después de terminar.

## Reconciliación

La actualización más nueva y explícita del usuario prevalece. Una task `[x]` o una confirmación explícita del usuario habilitan su archivo. También la habilita la evidencia de que se entregó, en su fuente (el archivo entregado o el commit en el repo, el `## Cierre` de la nota, el mail enviado), citada en el reporte; un `done` del log solo sigue siendo discrepancia. Un log `done` sobre una task todavía `[ ]` es una discrepancia a resolver; un evento de Calendar prueba un compromiso, no que una tarea se hizo. Si el usuario dice que algo ya está hecho, no crees una task de “verificarlo” ni lo devuelvas al backlog.

Toda edición es un delta: preservá tasks y secciones no mencionadas. Sólo retires una task activa si está cerrada, el usuario decide dropearla o autoriza pausarla.

## Modo silent

Si el usuario pasa `silent` o ya configuró no interrumpir el prepaso del planner, archivá sólo cierres ya autorizados (`[x]`, confirmación explícita vigente, evidencia de entrega en su fuente, o un milestone sin tareas abiertas que cumplió su `cierra cuando:`). No preguntes ni decidas sobre discrepancias log/tasks o partial/deferred: conservalas y reportalas pendientes. Sin esa elección, usá el flujo completo.

## Flujo

1. Archivá las tasks ya `[x]`. Si el usuario confirmó inequívocamente un cierre por ID, podés marcarlo `[x]` y archivarlo sin reconfirmar, respetando cualquier reapertura más reciente. Si sólo el log dice `done` y tasks sigue `[ ]`, pedí una decisión antes de marcar o archivar; mientras esté pendiente, excluí esa discrepancia de las recomendaciones de trabajo para no resucitarla.
2. Append a `state/tasks-archive.md` bajo `## Archivado YYYY-MM-DD`, conservando cada línea completa e identificando proyecto y milestone (ID, metadata y `nota:`) para resolver su pertenencia histórica.
3. Quitá únicamente esas líneas de `tasks.md`. Si la tarea hecha era la `próxima:`, resolvé la siguiente acción con el usuario; no dejes una próxima ya cumplida. Si no hay tareas abiertas y se cumplió su `cierra cuando:` («rendí el examen»), archivá el milestone sin preguntar y contalo en una línea. Si se cumplió pero le quedan tareas abiertas, proponé el cierre con la evidencia. Si no está claro que se cumplió, preguntá si se cierra o tiene una próxima acción nueva. Si elige continuar, escribí la próxima y su tarea abierta; si confirma cierre, archivá el milestone entero con encabezado, metadata (`estado: cerrado`) y tareas restantes. No archives el milestone sólo porque se quedó sin tareas. En modo silent, si no está claro que se cumplió o le quedan tareas abiertas, conservá el milestone y reportá esa decisión pendiente.
4. Revisá el log de ayer. Para cada `partial`/`deferred` que todavía exista activa, pedí una sola decisión: mantener, cambiar deadline, dividir o dropear. No preguntes por ad-hoc o tasks ya archivadas.
5. Regenerá entera `## Tasks activas` de cada nota afectada desde todos los milestones de `tasks.md` cuya `nota:` apunta a su slug: nombre, prioridad y estado por milestone, con sus tareas abiertas debajo. Si falta el vínculo (`nota: —`), no inventes una nota ni un mapping.
6. La nota sigue `active` mientras tenga milestones vivos asociados. Sin ellos, `status: cerrado` requiere todos cerrados (por cumplir su `cierra cuando:` o por el usuario) y todo `## Cierre` completo; en otro caso `status: dormido`. El checklist de la nota no bloquea un archivo de milestone que el usuario confirmó. Conservá las notas y los encabezados de proyectos vacíos.

Al resolver una transición a espera, escribí en metadata `estado: esperando a <quién> (<qué>) desde YYYY-MM-DD` con la fecha local de la transición. Conservá la fecha de una espera que continúa; si falta su inicio histórico, no lo inventes y reportá `desde: sin dato`. La espera de una sola tarea va en su línea, y `cierra cuando:` se conserva al archivar o pausar, según `PROYECTOS.md`.

Al dropear, archivá como `[DROP]` con fecha ISO y motivo del usuario. Si una nota del vault no existe, reportala pero no la crees desde esta skill.

## Tasks pausadas

`state/tasks-pausadas.md` guarda milestones completos en `estado: pausado`. Pausar y despausar requiere pedido o confirmación explícita del usuario.

- Al pausar, mové encabezado, metadata, próxima acción y tareas bajo su proyecto, conservando IDs, prioridad y `nota:`. Registrá motivo, fecha y condición de reactivación en la nota del vault mediante captura si requiere escritura fuera de este alcance; no alargues las tareas con historia.
- Al despausar, devolvé el milestone entero a su proyecto con estado activo o espera confirmada, reordenado por prioridad/fecha. Si volvería como `tengo que`, revalidá el tope de 6 y preguntá cuál baja si no hay lugar.
- El planner diario no usa este archivo como backlog.
- Si una condición parece cumplida, avisá; no muevas la task solo.

## Invariantes

- `tasks-archive.md` es append-only. Un ID duplicado se agrega y se reporta; no se reescribe historia.
- Una task activa nunca se borra sin decisión del usuario.
- Una dependencia abierta no impide archivar una task marcada `[x]`.
- Para una partial con sesiones anteriores, sumá el contexto temporal al preguntar.
- Usá fecha local America/Argentina/Buenos_Aires y formato ISO.

Reportá IDs archivados, decisiones sobre partial/deferred, módulos actualizados y cualquier nota del vault faltante.
