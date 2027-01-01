# Schema del plan diario

Leé esta referencia al generar o validar `plans/YYYY-MM-DD.{md,json}`.

La selección sigue [docs/PROYECTOS.md](../../../../docs/PROYECTOS.md): MUST-DO responde lo obligatorio; carriles responde adelantar sólo cuando se pidió. El JSON conserva los arrays en ambos modos.

## JSON

Campos top-level requeridos:

```json
{
  "date": "YYYY-MM-DD",
  "generated_at": "YYYY-MM-DDTHH:MM:SS-03:00",
  "categories": { "calendar": "#94a3b8", "buffer": "#e5e7eb" },
  "blocks": [],
  "must_dos": [],
  "carriles": [],
  "alertas": [],
  "proximos_anclas": [],
  "deferred": [],
  "strategic_recommendations": [],
  "calibration_notes": []
}
```

Reusá las categorías y colores del plan más reciente. Si no existe, derivá las categorías de los proyectos presentes y asignales colores estables; `calendar: #94a3b8` y `buffer: #e5e7eb`. No crees secciones fijas por materia.

### `blocks[]`

Sólo anclas horarias:

- Calendar: `{start,end,type:"calendar",category:"calendar",title,id?,attention?,source}`.
- Buffer: `{start,end,type:"buffer",category:"buffer",title,source}`, sólo para una transición o reserva realmente fija. No inventes buffers horarios para volver a agendar el trabajo flexible.
- `attention`: `full` por default, `partial` o `passive`.
- `id` es obligatorio si un carril lo referencia con `concurrent_with`.
- No agregues `task_id`, `module` ni trabajo flexible a `blocks`.

### `must_dos[]`

`{title,task_id?,module?,deadline?,why,tactical?,estimated_hours_default?}`. No lleva `start`/`end`.

Incluí próximas acciones de milestones `tengo que` activos, tareas o milestones con fecha dura en hoy + 6 días y vencidos. Ordená por fecha (sin fecha al final), sin duplicar una acción. `deadline` sólo si hay evidencia. Para un vencimiento de milestone usá su próxima acción; si no coincide con una tarea, omití `task_id` y nombrá el milestone y su ID en `why`. Si la acción está en espera/bloqueada, llevála sólo a una alerta accionable. Una tarea con `— esperando a <quién> (<qué>) desde YYYY-MM-DD` nunca entra acá ni en `carriles[]`, aunque su milestone esté `activo`.

`module` es el slug de `nota:` del milestone, si existe; con `nota: —`, omitilo. Las skills resuelven ese vínculo desde `tasks.md` y, para tareas archivadas, desde su milestone en el archivo.

Agregá todos los ítems de `## Hábitos diarios` de `state/context.md` cada día, en ambos modos, después de las acciones con fecha. Representalos con los campos existentes: `{title:"[Hábito] <acción>",why:"Hábito diario de context.md"}`. La marca va en el título tanto en JSON como en Markdown para que también sea visible en el viewer. No llevan `task_id`, `module`, `deadline` ni hora: son ítems fijos del tablero, sin ser tareas o milestones ni consumir cupo. No se archivan ni se ofrecen como tareas para loguear. Con cero milestones obligatorios, MUST-DO conserva los hábitos.

### `carriles[]`

`{lane,title,task_id?,module?,concurrent_with?,note,estimated_hours_default?}`. No lleva `start`/`end`. `lane` típico: `compromiso`, `emergente`, `trabajo`, `uni`, `cierre`, `admin`.

En el modo por defecto es `[]`. Ante pedido explícito de adelantar, incluí próximas acciones ejecutables de `debería`, después `puedo adelantar`, sin repetir MUST-DO. `note` explicita milestone y prioridad; `lane` es sólo una etiqueta visual y no determina prioridad.

Si `concurrent_with` referencia un ancla, el padre debe tener `id` y `attention: partial` o `passive`. Con `partial`, sólo trabajo liviano compatible; con `passive`, evaluá compatibilidad con el compromiso. Un ancla `full` no admite trabajo concurrente. No se requiere campo de energía ni estimación por defecto.

### Otros arrays

- `alertas[]`: `{kind,text}`, con `kind` en `deadline|cabo-suelto|scope-creep|bloqueador`.
- Por cada `tengo que` en espera, una alerta `bloqueador` con nombre, quién/qué y `desde YYYY-MM-DD` de metadata o `desde: sin dato`. Si además vence o está vencido, agregá el vencimiento y el reclamo a esa misma alerta, sin duplicarla. Otras prioridades bloqueadas con vencimiento próximo o pasado también requieren alerta accionable.
- Por cada tarea en espera de cualquier prioridad, una alerta `bloqueador` con quién, qué y desde cuándo si lleva más de 14 días, o si vence en hoy + 6 días o ya venció. Si el milestone espera lo mismo, va una sola.
- Las alertas de `scripts/control-tareas.py` y la de la limpieza semanal pendiente entran acá, una por línea, con el `kind` que fija la skill.
- `proximos_anclas[]`: `{date,text}`.
- `deferred[]`: `{title,task_id?,moved_to,reason}`.
- `calibration_notes[]`: factores por categoría usados, ventana y confianza; nunca un promedio escalar.
- `repo_scouts[]` es opcional y contiene sólo resúmenes tácticos de scouts realmente necesarios.

El viewer tolera campos aditivos, pero cualquier cambio de contrato requiere actualizar `viewer/viewer.js`, `examples/plan.example.json` y los docs del repo.

## Markdown

Frontmatter:

```markdown
---
tipo: plan
capa: fecha
---
```

Secciones, en orden: `⏰ FIJO`, `🎯 MUST-DO`, `🚦 CARRILES`, `⚠️ ALERTAS`, `🔭 PRÓXIMOS ANCLAS`. El footer `**Módulos del día:**` contiene módulos únicos de MUST-DO/carriles; Calendar y buffers no llevan módulo. El contenido debe coincidir con el JSON.
