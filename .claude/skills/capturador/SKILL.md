---
name: capturador
description: Registra tareas, objetivos o notas en cc-life-planner cuando el usuario pide guardarlos o invoca /capturar.
---

# Capturador

Convertí el contenido dado por el usuario al formato de [docs/PROYECTOS.md](../../../docs/PROYECTOS.md), sin volver a pedir datos ya presentes ni inventar los que faltan.

## Cuándo escribir

- Acción del usuario con resultado verificable → su milestone en `state/tasks.md`.
- Objetivo amplio → `state/goals.md`.
- Captura sin milestone resuelto → `## Bandeja` al final de `state/tasks.md`.
- Notas y resultados de una reunión → nota del vault apuntada por `nota:`; al planner entran las acciones del usuario y, como espera, lo de otro que las frena.

Un pedido de implementar, investigar o explicar algo no es por sí mismo un pedido de captura. Si el usuario dice que una tarea ya se hizo, no la agregues como pendiente ni inventes una task de verificación.

En el flujo operacional, ejecutá `./scripts/drive-sync.sh pull` antes de leer y `push` al terminar.

## Chequeo al crear

Antes de escribir una tarea o un milestone nuevo, en este orden:

1. **¿Ya existe o ya se hizo?** Buscá por palabras clave (persona, repo, entregable), no sólo por id, en `state/tasks.md`, `state/tasks-pausadas.md` y `state/tasks-archive.md`.
   - Abierta: actualizala o sumale un sub-ítem; no crees otra.
   - Pausada: decíselo al usuario y preguntá si se reactiva; no la dupliques en activas.
   - Archivada como hecha: mostrá la línea y no la recrees, salvo que el usuario diga que es trabajo nuevo.
2. **¿Es una tarea o un punto?** Una pregunta o un tema para hablar con alguien va como sub-ítem (`  - <punto>`) de la tarea de esa reunión o de ese pedido. Si la reunión no tiene tarea, creá una sola para todos sus puntos.
3. **¿De quién es?** Si lo tiene que hacer otro y frena algo del usuario, es una espera: `— esperando a <quién> (<qué>) desde YYYY-MM-DD`. Si no frena nada del usuario, va a la nota del vault y no al planner.
4. **¿En qué milestone y en qué lugar de la cadena?** Ubicá el milestone y mirá sus tareas: si necesita que otra termine antes, `depende: <id>`; si otra la necesita a ella, actualizá el `depende:` de esa otra. `depende:` lleva sólo ids que existan en `tasks.md`.
5. **¿Cuándo termina?** La tarea se escribe como un resultado que se pueda comprobar. Un milestone nuevo no se crea sin `cierra cuando:`: si el usuario no lo dijo, proponé uno observable junto con la prioridad y esperá su sí; mientras tanto, la captura queda en Bandeja.
6. **¿Copia un número?** Si sale de una nota, un archivo o un pipeline, citá la fuente en vez del valor.

El chequeo lo hacés vos leyendo los archivos. Al usuario preguntale sólo lo que quede ambiguo, en un solo mensaje.

## Ediciones incrementales

Tratálas como deltas: conservá todos los ítems no mencionados. Actualizá una task existente cuando el usuario corrige su estado o campos; duplicá sólo si pide otra task distinta. Si confirma que terminó una task, marcala `[x]` conservando su ID y campos; `archivador` la trasladará al archivo en su siguiente ejecución. No inferir `done` de un evento de Calendar. Si pide una variante de una lista o artefacto, creá una versión nueva sin reemplazar la vigente.

## Tareas

Cada tarea vive bajo un proyecto y un milestone con ID, prioridad, estado, fecha dura o `—`, `nota:` o `—`, `cierra cuando:` y una próxima acción concreta. Usá el formato de la spec:

```markdown
- [ ] <acción, hasta unos 200 caracteres> (id: <slug-único>)
- [ ] <acción> — esperando a <quién> (<qué>) desde YYYY-MM-DD (id: <slug-único>)
  - <pregunta o punto de una reunión>
```

- Asociá a un milestone existente sólo si es inequívoco; su prioridad ya confirmada se conserva. Si hace falta uno nuevo, resolvé proyecto, resultado finito, `cierra cuando:`, prioridad y estado antes de crearlo. Proponé una prioridad si falta y esperá la confirmación del usuario; un nuevo `tengo que` requiere su sí.
- Antes de crear o promover un milestone a `tengo que`, contá los activos y en espera con esa prioridad. Si ya hay 6, preguntá cuál baja; no decidas ni excedas el tope. Agregar una tarea a un milestone existente no consume otro lugar. Reordená por prioridad y luego fecha tras la edición.
- Al pasar un milestone a espera, escribí `estado: esperando a <quién> (<qué>) desde YYYY-MM-DD` con la fecha local de esa transición; si sólo está frenada una tarea, la espera va en su línea y el milestone sigue `activo`. Cuando llega la respuesta, sacá la espera. Conservá una fecha ya conocida si continúa la misma espera. Si falta la fecha histórica, no uses la fecha de captura como sustituto: pedila o dejala sin dato.
- Resolvé fechas relativas con la fecha local de America/Argentina/Buenos_Aires.
- Agregá ` — vence YYYY-MM-DD`, ` — est Nh` o ` — depende: <id>[, <id>]` sólo si se conocen. No agregues energía, notas ni historia a las líneas de tareas.
- En la captura siguiente, intentá repartir lo que haya en Bandeja. Preguntá lo material para ubicar milestone/prioridad; mientras falte respuesta, conservá la captura allí sin crear un milestone ficticio. Retirá sólo las entradas efectivamente incorporadas, sin duplicarlas.

## Goals y Bandeja

Goals: `## Corto plazo (semana/mes)`, `## Mediano plazo (semestre)`, `## Largo plazo (año+)`; formato `- <título> (deadline: <YYYY-MM-DD|sin deadline>)`. El corto plazo necesita deadline o `TBD` explícito.

Bandeja conserva el texto pendiente de ubicar. Es la excepción a milestone/prioridad obligatorios; no entra al plan. Si está vacía, usá `- _vacía_`. No dupliques capturas en otro inbox.

## Nota del vault

Localizá la nota por el slug de `nota:` con `node viewer/vault-extractor.js <slug>` o glob `~/second-brain/Projects/**/<slug>.md`; no hardcodees el proyecto ni deduzcas la nota del ID. `nota: —` es válido y no obliga a crear una nota.

- Para una nota nueva, elegí una carpeta de proyecto ya existente en `Projects/`; no crees carpetas de proyectos nuevos sin una decisión explícita del usuario.
- Si se crea una nota, seguí `~/second-brain/_meta/taxonomy.md` con `type: project`, `status: active`, `context`, `module`, `repos`, `people`, `companies`, `decisions`, `summary` y `tags`, y guardá su slug en `nota:`.
- Orden del cuerpo: `## Estado actual`, `## Cierre` si tiene final definible, `## Aprendizajes`, `## Conocimiento (Brain)`, `## Tasks activas`.
- Para un milestone cerrable, usá el mínimo funcional ya definido en el pedido o la nota y expresalo como checklist; preguntá una sola vez sólo si falta esa decisión. Omití `## Cierre` en flujos continuos.
- Regenerá entera `## Tasks activas` desde todos los milestones de `tasks.md` cuya `nota:` apunta a esa nota: un renglón por milestone con nombre, prioridad y estado, y sus tareas abiertas debajo. Al cambiar el vínculo, regenerá también la nota anterior. La nota nunca es source of truth de tareas.
- Podés enlazar Brain desde Projects. No edites `Brain/Conventions/` sin confirmación explícita.

## Resultado

Mostrá archivo, sección e ítem exacto escrito. Mencioná sólo las suposiciones que puedan requerir corrección.
