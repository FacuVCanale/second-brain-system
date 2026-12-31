# Reglas globales — second-brain-system

Un sistema en tres partes: la entrada (`input/`, `/entrada`), el sistema (el vault de Obsidian, con uno de arranque en
`vault/` y explicado en `docs/guia.es.md`, y el planner) y la salida (`/panorama`, `/plan-hoy` y el viewer).

El planner corre sobre Claude Code: proyectos, milestones y tareas en `state/`, el plan del día,
el log de tiempos y las revisiones, con los comandos de `.claude/commands/` (`/entrada`, `/plan-hoy`, `/capturar`, `/log`,
`/revisar-semana`, `/revisar-objetivos`, `/onboarding`, `/archivar`, `/procesar-inbox`), las skills de `.claude/skills/` y un viewer web local
(`bash scripts/open-viewer.sh`, puerto 5173). Uso en `docs/PLANNER.md`; instalación en `docs/setup.es.md`, y qué falta en una
máquina lo dice `python3 scripts/setup.py`. Un cambio en el español de la instalación, la guía o la portada va también en el inglés.

Aplican a todo trabajo en este repo. Leé el detalle de la skill sólo cuando el pedido active ese workflow.

## Idioma, fechas y estado

- Español rioplatense, voseo y tono directo.
- Archivos: fechas ISO `YYYY-MM-DD`; zona de usuario America/Argentina/Buenos_Aires (UTC-3), aunque la máquina esté en otra zona.
- La actualización más nueva y explícita del usuario prevalece. No resucites tareas declaradas hechas ni conviertas “verificar algo ya hecho” en una task nueva.
- Una edición parcial es un delta: conservá ítems no mencionados. Si una incompatibilidad obliga a retirar algo, explicalo en una línea. Una variante no sobrescribe el artefacto vigente.
- Separá hechos cumplidos, trabajo en curso y planes. Calendar prueba un compromiso, no por sí solo que una tarea se completó.

## Data operacional y Drive

`state/`, `plans/`, `log/` y `reviews/` no están en git; sincronizan por Google Drive (sin Drive, `"drive": false` en `state/config.json` y el script no hace nada).

Todo workflow que lea o escriba esa data ejecuta:

1. `./scripts/drive-sync.sh pull`
2. operación completa
3. `./scripts/drive-sync.sh push`

No omitas el push después de una escritura. Para ver el planner en Obsidian, `~/second-brain/life-planner` apunta a este repo.

La copia de Drive es `gdrive:life-planner/` (bisync con `rclone`); las copias previas a cada pull quedan en
`.drive-backups/` y en `gdrive:life-planner/.backups/`. Es la única fuera de la máquina: no es regenerable.

## Lo que es del usuario no va en el repo

El repo es público. Nombres propios, proyectos, clientes, calendarios, lugares, rutas y comercios van en `state/`:

- `state/context.md`, lo que leen las skills: `## Calendarios`, `## Lugar y zona horaria`, `## Hábitos diarios`,
  `## Herramientas propias`, `## Panorama`, `## Entrada`, `## Reuniones`.
- `state/config.json`, lo que leen los scripts: categorías por módulo, si se usa Drive y zona de la limpieza semanal. Formato en
  `examples/config.example.json`.
- `state/chats.txt`: los chats que `entrada` y `panorama` pueden abrir, uno por línea (`JID | nombre`). Opcional.
- `state/repo-map.json`: repos, módulos y mails de autor para el logueo desde git. Formato en `examples/repo-map.example.json`.

En código, skills, docs y tests, los ejemplos usan un elenco inventado (Aurora, Faro, Acme Corp, Ana Pérez; en `examples/`, alguien con una ferretería). Un commit
en `main` es una publicación: antes de commitear se relee el diff buscando datos reales.

## Write-set por workflow

| Skill | Lee | Escribe |
|---|---|---|
| onboarding | `state/*.md` | `state/context.md`, `goals.md`, `tasks.md`, `config.json`, `repo-map.json`, `chats.txt`; el vault de arranque y `~/.claude`, con `scripts/setup.py` y el sí del usuario |
| archivador | tasks, archive, pausadas, log de ayer | tasks/archive/pausadas; `## Tasks activas` y status de notas del vault afectadas |
| planner-diario | state, logs recientes, Calendar, notas del vault relevantes, repos relevantes | los dos `plans/YYYY-MM-DD.*` |
| entrada | todas las fuentes de `input/`, Calendar, mail, tasks y vault | `state/entrada.json`; tasks vía `capturador` y `archivador`; notas del vault, según su taxonomía |
| second-brain | todo el vault, Calendar y transcripts si faltan nombres | notas del vault según su taxonomía; `Brain/Conventions/` sólo con el sí del usuario |
| yogurt-os | la base de Yogurt, vault, tasks | la nota y el transcript en `Inbox/yogurt/` del vault; tasks vía `capturador` y `archivador` |
| panorama | tasks, Calendar, vault, chats de `state/chats.txt`, agentes y PRs abiertas, reuniones | nada propio; lo evidente en tasks vía `archivador` y `capturador`, y una decisión sin anotar en su nota del vault |
| capturador | tasks, pausadas, archive, goals, notas del vault | tasks o goals; notas del vault afectadas |
| logueador | plan/log del día; scanner git en ese modo | los dos `log/YYYY-MM-DD.*`; estado/cierre/aprendizajes de notas del vault si cambió |
| revisor-semanal | semana, goals/tasks, Bandeja, esperas, cierres | `reviews/YYYY-WW.md`; propone cambios sin editar tasks |
| limpieza-semanal | tasks, PRs, issues y commits de los repos, `.omx/evidence/`, vault, logs y planes | `reviews/limpieza-semanal-YYYY-MM-DD.md` (la escribe `scripts/limpieza-semanal.sh`); al aplicarla, tasks vía `archivador` y `capturador`: lo ya hecho según su fuente sin preguntar, el resto con el sí del usuario |
| revisor-objetivos | goals, 30–90d, cierres | propone edits; modifica `goals.md` sólo con confirmación |

Si una skill necesita escribir fuera de su fila, requiere confirmación explícita.

## Sources of truth

- [docs/PROYECTOS.md](docs/PROYECTOS.md) define el modelo y el formato canónico: proyectos (`##`), milestones (`###`, id `ms-<slug>`), metadata, próxima acción y tareas breves. No hay tareas sueltas: lo que falta ubicar queda en `## Bandeja` al final de `state/tasks.md`.
- `state/tasks.md`: única fuente de milestones activos o en espera, prioridades, próximas acciones y tareas abiertas. Tope de 6 milestones `tengo que`; el usuario confirma prioridades propuestas y decide cuál baja para hacer lugar.
- `state/tasks-archive.md`: historia append-only de tareas hechas y milestones cerrados completos. El detalle y la historia de trabajo van en la nota del vault.
- `state/tasks-pausadas.md`: milestones pausados completos; sólo se mueven con confirmación. El planner diario no lo lee.
- `state/entrada.json`: hasta dónde se procesó cada fuente. Lo escribe sólo `input/entrada.py`.
- `log/YYYY-MM-DD.json`: source of truth del log. El Markdown se regenera con `viewer/log-utils.js` (`upsertEntry`, `regenLogMd`).
- `plans/YYYY-MM-DD.json`: source of truth para el viewer; el Markdown es la vista humana equivalente.
- `~/second-brain`: conocimiento durable. Los días crudos permanecen en el planner.

## Vault y Projects

Los proyectos son las carpetas de `~/second-brain/Projects/`. Dentro viven notas del vault (`<Proyecto>/<module>.md`, como `aurora-app.md` o `faro.md`) con `type: project`; un milestone del planner las referencia mediante `nota:`. Localizalas por slug con `viewer/vault-extractor.js`; no hardcodees la carpeta ni confundas nota, proyecto y milestone.

Orden del cuerpo: `## Estado actual`, `## Cierre` si aplica, `## Aprendizajes`, `## Conocimiento (Brain)`, `## Tasks activas`. Regenerá `Tasks activas` desde todos los milestones de `tasks.md` cuya `nota:` apunta al slug de esa nota: un renglón por milestone (nombre, prioridad, estado) y sus tareas abiertas debajo. El campo `module` de planes/logs identifica ese slug; no se infiere del id del milestone. `task-module-map.json` es un artefacto histórico; las skills resuelven la relación por `nota:`.

El frontmatter sigue `~/second-brain/_meta/taxonomy.md`: `type: project`, `status: active|dormido|cerrado|archived`, `context`, `module`, `repos`, `people`, `companies`, `decisions`, `summary`, `tags`.

Links Planner→Brain son one-way. Ninguna skill edita `Brain/Conventions/` sin confirmación explícita. Un milestone sin tareas abiertas que cumplió su `cierra cuando:` se archiva sin preguntar y se cuenta en una línea; si lo cumplió y le quedan tareas abiertas, se le propone el cierre al usuario; si no lo cumplió, se pregunta si se cierra o tiene una próxima acción nueva. Una nota puede recibir varios milestones: `status: cerrado` requiere todos cerrados (por cumplir su `cierra cuando:` o por el usuario) y checklist completo; de otro modo queda `active` si tiene trabajo vivo, o `dormido`. Nunca borres la nota.

## Plan diario

El plan es un tablero:

- `blocks[]`: sólo Calendar/buffers con `start`/`end`.
- `must_dos[]`: próximas acciones de milestones `tengo que` activos y tareas/milestones con fecha dura en los próximos 7 días o atrasada, de cualquier prioridad, ordenados por fecha y sin duplicados; también incluye los hábitos diarios de contexto. Una acción en espera/bloqueada lleva sólo alerta accionable.
- `carriles[]`: sólo ante pedido explícito de adelantar; `debería` primero y luego `puedo adelantar`, sin repetir MUST-DO. En el plan por defecto queda vacío.
- `alertas[]`: riesgos/bloqueos, vencidos y una línea por milestone `tengo que` en espera. El estado guarda `esperando a <quién> (<qué>) desde YYYY-MM-DD`; capturador/archivador escriben la fecha al entrar en espera. Si falta, la vista dice `desde: sin dato`, sin inferirla.
- `proximos_anclas[]`: compromisos futuros con fecha.

El Markdown lleva las cinco secciones y footer de módulos; wikilinks sólo en Markdown. El schema detallado está en `.claude/skills/planner-diario/references/plan-schema.md` y el ejemplo canónico en `examples/plan.example.json`.

`/plan-hoy` contesta «¿qué tengo que hacer?» sin completar con prioridades menores. `/plan-hoy adelantar` agrega la respuesta a «¿qué puedo adelantar?». Todos los hábitos de `## Hábitos diarios` de `state/context.md` entran cada día como ítems fijos de MUST-DO en ambos modos, incluso sin milestones obligatorios. Se marcan `[Hábito]` en el título y no llevan hora, `task_id` ni `module`: no son tareas ni milestones, no se archivan ni consumen el tope de 6.

Repo scouts sólo para tareas candidatas de código cuyo estado pueda cambiar la decisión. Los scouts aportan estado/táctica. Un deadline duro requiere evidencia explícita del usuario, tasks, Calendar o un compromiso documentado en la nota del vault; no se infiere de actividad o menciones vagas.

## Trabajar en este repo

El estado vivo sale de los comandos, no de este archivo: `git status -sb` (puede haber trabajo
sin commitear de otra sesión: no se pisa ni se commitea junto con lo tuyo), `git log -1 origin/main`, y el último
archivo de `plans/` y de `log/`. Push: `origin`, `main` en fast-forward y sin force.

## Privacidad

`state/`, `plans/`, `log/` y `reviews/` están en `.gitignore`. Nunca los commitees ni los dejes staged. El vault tiene su propio git.
