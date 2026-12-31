# Rediseño del planner — spec de implementación

El tablero acompaña el trabajo real (multitasking, trabajo emergente y milestones que se expanden). [PROYECTOS.md](PROYECTOS.md) define la organización en proyectos/milestones, las prioridades y la selección de acciones; este documento describe las superficies técnicas del tablero y del viewer.

## Principio de no-ruptura

El viewer (`viewer/viewer.js`), `serve.js:computeStats`, `stats.js`, `revisor-semanal` y `scripts/backfill-grafo.js` dependen de `plan.blocks[]` con `start`/`end`. **Todos los cambios de schema son ADITIVOS**: se mantienen `blocks` (anclas con hora) y se agregan arrays nuevos top-level. El viewer ignora claves desconocidas → no rompe. Render nuevo = cambio aditivo.

---

## Feature 1 — Logueo auto desde git  ✅ (base)

**Qué:** un modo nuevo del `/log` que lee los commits del día en los repos y propone las entries (task_id, ventana horaria real estimada del span de commits, notas desde los mensajes). El usuario confirma/edita → upsert.

**Artefactos:**
- `viewer/log-utils.js` — extrae `upsertEntry` + `regenLogMd` de `serve.js` (mata la duplicación; `serve.js` lo `require`a). Contrato byte-idéntico se preserva.
- `scripts/git-day-scan.js` — `node scripts/git-day-scan.js YYYY-MM-DD` → JSON `{date, generated_at, proposals:[{repo, task_id, module, commits, first, last, time_spent_min, status, notes, estimated, github?}]}`. Tiempo = sesiones de commits (se corta si pasan más de 90 min) más un costo fijo por evento de GitHub, siempre marcado como estimado.
- `state/repo-map.json` — mapeo `repo → {task_id|task_id_template, module}`. Editable. Un repo sin entrada usa `default_template`.
- `logueador/SKILL.md` — 4º modo de invocación: `git`. Comportamiento = como `/log` (sí cura el brain).

**Mapeo repo→task_id (`state/repo-map.json`, privado).** Ejemplo:

```json
{
  "author_emails": ["vos@example.com"],
  "repos": {
    "aurora-backend": { "task_id_template": "ad-hoc-backend-<fecha>", "module": "aurora-backend" },
    "faro": { "task_id": "faro-lanzamiento", "module": "faro" }
  },
  "default_template": "ad-hoc-<repo>-<fecha>"
}
```

## Feature 2 — Plan = tablero de decisión híbrido

**Qué:** tablero con `⏰ FIJO` (Calendar con hora) · `🎯 MUST-DO` (próximas acciones de `tengo que` activos y fechas duras en hoy + 6 días o vencidas) · `🚦 CARRILES` (sólo pedido explícito de adelantar: `debería`, luego `puedo adelantar`) · `⚠️ ALERTAS` · `🔭 PRÓXIMOS ANCLAS`. Las acciones en espera/bloqueadas van a alertas accionables; cada `tengo que` en espera muestra quién/qué y desde cuándo según metadata. Los repo scouts aportan táctica sólo cuando el estado de un repo candidato puede cambiar la decisión.

**Schema aditivo de `plans/*.json`:**
- `blocks[]` — **sólo anclas FIJOS** (calendar con hora) + buffers. Mantiene `start`/`end` → viewer/stats no rompen.
- `must_dos[]` — `{title, task_id?, module?, deadline?, why, tactical?}` (sin hora).
- `carriles[]` — `{lane, title, task_id?, module?, concurrent_with?, note}` (sin hora).
- `alertas[]` — `{kind: deadline|cabo-suelto|scope-creep|bloqueador, text}`.
- `proximos_anclas[]` — `{date, text}`.
- `repo_scouts[]` (opcional, debug) — resumen por repo.

**Superficies:** `planner-diario/SKILL.md`, `references/plan-schema.md`, `viewer/viewer.js`, `styles.css`, `examples/plan.example.json` y CLAUDE.md. Los deadlines duros requieren evidencia explícita de tasks, Calendar, usuario o compromiso documentado en la nota; los scouts aportan contexto y táctica.

## Feature 3 — Tracking de cierre de milestones abiertos

**Qué:** nueva sección `## Cierre` en las notas-módulo de milestones abiertos. Separa el **mínimo funcional para cerrar** (criterios curados, estables) del scope creep.

**Anatomía nueva de nota-módulo** (orden): `## Estado actual` → **`## Cierre`** → `## Aprendizajes` → `## Conocimiento (Brain)` → `## Tasks activas`.
- `## Cierre` contiene: "**Mínimo funcional:**" (qué define cerrado) + checklist `- [ ]/[x]` de progreso. Frontmatter gana `status: cerrado` (además de `active`/`dormido`).
- **Quién mantiene:** define el mínimo → capturador/onboarding. Progreso → logueador. `status: cerrado` → archivador/logueador con todos los milestones asociados cerrados (por cumplir su `cierra cuando:` o por el usuario) y checklist completo. `## Tasks activas` se regenera desde los milestones cuya `nota:` apunta a esa nota: nombre, prioridad y estado, con sus tareas abiertas debajo.

**Cambios en skills:**
- `capturador` + `onboarding`: sumar `## Cierre` al template de nota-módulo nueva.
- `logueador`: actualizar checklist de `## Cierre` junto a `## Estado actual`.
- `planner-diario`: leer `## Cierre` para orientar la táctica de las acciones seleccionadas por prioridad/fecha y alertar scope creep.
- `revisor-objetivos`: verdict `cerca-de-cierre` / `scope-creep`.
- `archivador`: distinguir `cerrado` (mínimo alcanzado) de `dormido` (0 tasks por inactividad).
- `revisor-semanal`: reportar avance-hacia-cierre.

---

## Diseño del viewer — BRIEF editorial (mantener, no volver a "dashboard")

El usuario rechazó el look dashboard (cards de colores, badges, grid con huecos). El viewer es **lo que un asistente te da para el día**: un brief editorial. Reglas firmes:
- **Una sola columna** (~720px, tipo documento), monocromo slate, 1px dividers, sin cards de colores, tipografía protagonista, mucho aire.
- **Orden:** encabezado (fecha grande + síntesis del día) → **Tu día** (agenda) → **Lo que importa** (must-do) → **En paralelo** (carriles) → **Ojo con** (alertas) → **Lo que viene** → **Notas**.
- **Labels humanos** (no "MUST-DO/CARRILES"), sin emojis. Números en mono/tabular.
- **Descripción al abrir:** items de "Lo que importa" y "En paralelo" colapsados = solo título + meta + toggle `+/−`; al click abren la descripción + el form de logueo (`.loggable[data-task-id]`).
- **Alertas:** punto por severidad (no chips). **Lane de carril por proyecto.**
- Zero-dep (vanilla).
- **`/plan-hoy` abre el viewer solo** → `scripts/open-viewer.sh`.
