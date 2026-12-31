---
name: planner-diario
description: "Genera el tablero diario de cc-life-planner con lo obligatorio y, ante pedido explícito, lo que se puede adelantar; también rehace el día o la semana en el chat. Mira la hora y el calendario antes de cada plan, arma la logística real (traslados, comidas, siesta) y verifica cada pendiente y reunión en su fuente. Usar con /plan-hoy y cuando el usuario dice «armame el día», «qué hago ahora?», «cómo queda el día», «cómo queda la semana desde hoy», «reordená la tarde», «metele el gym/la siesta», «cuándo hago X», «buscame un hueco en los próximos N días», «qué es lo más importante?», «ya hice X», «eso ya está», «qué hago después?», «qué sigue?»."
---

# Planner diario

Generá un tablero de decisión, no una agenda de tareas. Las horas pertenecen a compromisos fijos; el trabajo flexible se prioriza sin encajarlo artificialmente en slots.

Leé [docs/PROYECTOS.md](../../../docs/PROYECTOS.md): define milestones, prioridades y las dos preguntas. Esta skill no cambia prioridades ni mueve milestones.

## Contrato operacional

1. Ejecutá `./scripts/drive-sync.sh pull`.
2. Corré `python3 scripts/control-tareas.py` (ver «Alertas del control»).
3. Invocá `archivador` antes de planificar y resolvé sus preguntas pendientes.
4. Leé `state/tasks.md`, `goals.md`, `context.md`, logs recientes, Calendar de hoy + 6 días y las notas del vault relevantes mediante `viewer/vault-extractor.js`.
5. Escribí siempre `plans/YYYY-MM-DD.md` y `.json` coherentes entre sí.
6. Ejecutá `./scripts/open-viewer.sh`, inspeccioná el plan renderizado y corregí problemas visibles.
7. Ejecutá `./scripts/drive-sync.sh push`.

## Alertas del control

`scripts/control-tareas.py` mira `state/tasks.md` sin LLM: issues y PRs citados que ya cerraron, PRs mergeados que nombran una tarea, `depende:` rotos, vencidas, esperas de más de 14 días y milestones activos sin `cierra cuando:` (si dice «—», el usuario decidió que por ahora no tiene cierre y no es una falta).

- Cada alerta va al tablero en una línea de `alertas[]`, con lo que hay que hacer: `deadline` para las vencidas, `bloqueador` para las esperas y las dependencias, `cabo-suelto` para el resto. Si ya hay una alerta de ese milestone o esa tarea (espera, vencimiento), se suma ahí, sin repetirla.
- Un issue cerrado o un PR mergeado es una pista, no un cierre: verificalo como cualquier pendiente (abajo) antes de archivar.
- Lo que el script dice que no pudo mirar (sin red, sin `gh`) va en una línea. Si sale ≠ 0, seguí con el plan y poné el error como alerta.
- Si el último `reviews/limpieza-semanal-*.md` no tiene la línea `estado: aplicada`, va una alerta `cabo-suelto`: «limpieza del <fecha> pendiente de aplicar». Se aplica con la skill `limpieza-semanal`. Si no hay ningún archivo, nada.

## Antes de cada plan, y de cada respuesta que dependa del momento

Vale para `/plan-hoy` y para cada vez que en el chat se rehace el día, la semana o se dice «ahora hacé X»:

1. **La hora**: `TZ=America/Argentina/Buenos_Aires date '+%a %d/%m %H:%M'`. Para compararla con un evento de otra zona, pasá las dos a la misma. Entre un mensaje y otro pueden pasar horas: se mira en cada respuesta, no una vez por sesión. Lo que ya pasó no se planea ni se aconseja («hasta la reunión de las 16» a las 15:50 no sirve); el plan arranca en la hora actual.
2. **El calendario del día** (y los 6 siguientes si se habla de la semana), con el conector de Calendar. Cada clase, reunión o turno sale de ahí con su hora y su título; nunca de memoria ni de lo que se habló en otro día.
3. **Lo que el usuario dijo en la charla** manda sobre las fuentes viejas (ya lo hizo, ya pasó, no va, cambió la hora).

Usá America/Argentina/Buenos_Aires para la fecha del plan y `generated_at`, aunque la máquina esté en otra zona. Los bloques de Calendar llevan la hora en la zona del evento, dicha si no es Buenos Aires; si una entrega tiene hora, se escribe en esa misma zona.

## Reconciliar antes de priorizar

La actualización más nueva y explícita del usuario prevalece sobre fuentes anteriores. Reconciliá tasks con logs, plan vigente y estado del vault. Calendar aporta compromisos y deadlines, pero su presencia no prueba que una task se completó.

- No resucites tareas que el usuario declaró hechas ni agregues “verificar” como sustituto.
- Una edición del plan es un delta: conservá ítems no mencionados, salvo incompatibilidad real; explicá esa excepción en una línea.
- Fechas límite duras requieren evidencia explícita: indicación del usuario, `tasks.md`, Calendar o un compromiso documentado en la nota del vault. Vault y repos pueden aportar estado y táctica; no deduzcas deadlines de actividad o menciones vagas.
- Seleccioná por el modo pedido; la carga disponible o un goal no habilitan a agregar prioridades menores al plan por defecto.

## Pendientes y reuniones, verificados en su fuente

- **Un pendiente se mira antes de listarlo.** Antes de poner una tarea en el tablero o decir que falta, se busca si ya está hecha: el `## Estado actual` o `## Cierre` de la nota del vault, el repo (commits, el archivo entregado), el mail o el chat. Un `done` del log solo es una pista: se confirma en otra de esas fuentes o se pregunta. Si está hecha, se archiva (`archivador`) y se cuenta en una línea, sin preguntarle al usuario si la cierra. Sólo si es una tarea compleja y no se sabe si terminó, cambió o se convirtió en otra, se le pregunta en pocas líneas. Si el usuario dice que algo ya está, se verifica en esa fuente y se cierra en el momento; con lo que no se puede verificar se le cree a él.
- **Una reunión entra si es del usuario.** En un calendario marcado como de equipo en `## Calendarios` de `state/context.md`, un evento entra como reunión del usuario sólo si figura como invitado o la nota del proyecto lo dice. Si no, va como «<calendario>, ocupado (no figura tu invitación)» o no va. El nombre de la reunión es el título del evento; no se adivina con qué reunión se corresponde.
- **Un dato logístico sale de una fuente o no va.** Dónde es, con qué hay que ir, cómo se presenta, qué llevar: cada uno con su fuente (el anuncio, el mail, el evento). Lo que agrega el agente por su cuenta se dice como sugerencia y por qué, nunca como requisito.

## Fuentes relevantes

Los calendarios que se leen son los de `## Calendarios` de `state/context.md`. Si uno sólo da libre/ocupado, el bloque va como «<calendario>, ocupado» sin inventar el título. Si falta esa sección, listá los calendarios disponibles y preguntá cuáles valen. Usá el conector Google Calendar disponible (en Claude, `mcp__claude_ai_Google_Calendar__list_events`; en Codex, su equivalente descubierto). Identificá el calendario exacto antes de leer; si una fuente falta, señalá la cobertura sin inventar eventos.

Leé el `## Cierre` de los módulos candidatos para empujar el mínimo pendiente y detectar scope creep. Corré scouts sólo para repos asociados a tareas de código candidatas cuando el estado del repo pueda cambiar la prioridad o el siguiente paso. Un día sin tareas de código no requiere explorar repos.

Los ítems de `## Hábitos diarios` de `state/context.md` entran todos los días en MUST-DO, tanto por defecto como en modo adelantar, aunque no haya milestones obligatorios. Son ítems fijos del tablero sin hora, marcados `[Hábito]` en el título y con `why: Hábito diario de context.md`. No son tareas, no requieren milestone ni prioridad y no consumen el tope de 6. No les asignes `task_id`, `module` ni un vencimiento inventado, ni los copies a `tasks.md` o a carriles. Leé la lista vigente de contexto.

## Las dos preguntas

- Por defecto (`/plan-hoy [fecha]`), «¿qué tengo que hacer?»: `must_dos` contiene las próximas acciones de milestones `tengo que` activos y toda tarea o milestone con fecha dura entre la fecha del plan y seis días después, de cualquier prioridad. Incluí también vencidos con una alerta. Ordená por fecha, sin fecha al final, y deduplicá la misma acción por ID.
- Si vence un milestone, proponé su próxima acción concreta con la fecha del milestone; una tarea con fecha propia entra por su ID. Usá el ID de tarea si la próxima acción coincide inequívocamente; en otro caso conservá la identidad del milestone en el título/justificación y omití `task_id`, sin inventar tareas. Esto vale igual para la próxima acción de un `tengo que` sin vencimiento en la ventana.
- `deadline` es la fecha de la acción misma. Si la próxima acción es un paso previo a la entrega (leer una consigna, juntar datos), la fecha del milestone va en `why` y la acción no lleva `deadline`.
- «¿Qué puedo adelantar?» requiere un pedido explícito como `/plan-hoy adelantar [fecha]`. Conservá MUST-DO y alertas y agregá `carriles`: próximas acciones ejecutables de milestones `debería`, luego `puedo adelantar`, sin repetir acciones de MUST-DO. Dentro de cada prioridad, ordená por fecha.
- En el modo por defecto, `carriles: []`; la sección Markdown dice que no se pidió adelantar. Si no hay acciones obligatorias de milestones, conservá los hábitos diarios en MUST-DO; sólo queda vacío si tampoco hay hábitos. No lo completes con otros milestones.
- Cada `tengo que` en espera lleva una sola alerta con nombre del milestone, a quién/qué se espera y `desde` de su metadata. Si falta la fecha, escribí `desde: sin dato`. Una acción en espera o con dependencia abierta no entra en MUST-DO ni carriles: si vence en la ventana o está vencida, generá una alerta accionable para reclamar/destrabar, sin inventar responsable.
- Una tarea puede estar en espera aunque su milestone siga `activo`: `— esperando a <quién> (<qué>) desde YYYY-MM-DD`, antes de `(id: …)`. No entra en MUST-DO ni en carriles, tampoco como próxima acción del milestone. Va como alerta `bloqueador` (a quién reclamar, qué y desde cuándo) sólo si lleva más de 14 días, o si vence en la ventana o ya venció. Si es la misma espera que la del milestone, una sola alerta.
- Bandeja y milestones pausados no son candidatas. Señalá el tope excedido como alerta; el usuario decide las prioridades.

## Estructura del tablero

- `blocks[]`: únicamente Calendar y buffers, con `start`/`end`. `attention` es `full` por default, `partial` o `passive`.
- `must_dos[]`: acciones obligatorias según los criterios anteriores y hábitos diarios, sin hora.
- `carriles[]`: sólo modo adelantar, sin hora.
- `alertas[]`: deadline, cabo suelto, scope creep o bloqueador.
- `proximos_anclas[]`: compromisos con fecha de los próximos días.

El Markdown usa las cinco secciones equivalentes y footer de módulos. Wikilinks sólo en Markdown; JSON usa slugs crudos. Leé [references/plan-schema.md](references/plan-schema.md) antes de escribir los archivos.

## El día real

En el tablero, traslados y comidas pegados a un bloque de Calendar van como `buffer`; gym, siesta y comidas con hora van en `blocks` solo si el usuario los fijó. El día con todas las horas se da en el chat, no se escribe en `blocks`.

El tablero no agenda el trabajo flexible, pero cuando el usuario pide el día con horas (o el plan tiene bloques de Calendar seguidos) los bloques tienen que poder hacerse:

- **Traslados**: de casa a cada lugar y vuelta, con lo que hace falta llevar (ropa de entrenar, la laptop). Si algo obliga a volver a casa, el plan lo dice. Las rutas y tiempos que ya están en el vault (`Projects/`) se usan; si no hay, un margen explícito.
- **Comer**: cada comida con su tiempo entero, incluido cocinar, comer y limpiar, y con lo que hay en casa (sin dar por hecho lo que no hay).
- **Siesta, ducha, descanso**: la siesta va con su bloque si el usuario la viene haciendo (aparece en los planes o logs recientes, o la nombró); ante la duda, se ofrece en el plan, no se omite. Después del gym va la ducha. Comer, descansar y pasarla bien con gente son parte del día, no huecos que se llenan con tareas.
- **Lo que propone el usuario** sobre su propio día (el orden, dónde toma una reunión) se toma tal cual; se marca sólo un choque real.
- Gate antes de mostrar: ¿cada bloque empieza después de la hora actual y del bloque anterior más el traslado? ¿hay comida en las horas en que corresponde?

## Priorización

- **Antes de decir qué es lo más importante**, se miran todos los milestones `tengo que` de `state/tasks.md` (de todos los proyectos) y sus fechas, no sólo el tema de la charla. Vale también cuando el agente, en medio de otra tarea, propone qué sigue.
- **Una compra de viaje** (pasaje, cama) va en el tablero como **ida y vuelta juntas, con el total del par**, y la cama en el mismo momento. No se compra un tramo suelto. Si hay una skill de viajes, el detalle lo arma ella.
- **Una ventana pedida es la ventana**: «en los próximos 5 días» busca sólo ahí; si no hay hueco, se dice y recién ahí se ofrece fuera.
- **La semana se muestra día por día desde hoy**, con la hora del lugar donde está el usuario (`## Lugar y zona horaria` de `state/context.md`), lo fijo de cada día y lo que va en cada uno, sin jerga del planner ni de agentes.

Dentro de la selección del modo, considerá fechas, dependencias, carga de los próximos siete días y progreso hacia `## Cierre`. Los goals y scouts aportan táctica sin reemplazar las prioridades confirmadas.

- Estimaciones y dependencias se usan sólo cuando se conocen. No exijas un campo de energía ni rellenes duraciones por defecto en las tareas.
- Si la carga supera la capacidad, señalá el conflicto en alertas sin recortar los MUST-DO obligatorios ni bajar prioridades.
- Un evento `full` no admite concurrencia; `partial` sólo trabajo liviano compatible; `passive` admite trabajo compatible con el compromiso. Evaluá la acción concreta, sin inferir un campo de energía. `carriles[].concurrent_with` referencia el `id` del bloque Calendar.
- Si la capacidad normal no alcanza y existe deadline ≤24h, explicá el conflicto y proponé un override de urgencia. Si se extiende la noche o se adelanta la mañana, lo dice `state/context.md`; sin ese dato, preguntá. Como el tablero no agenda trabajo flexible, registrá la decisión/costo sin fabricar bloques horarios.

Cada MUST-DO incluye `why`; cada carril, `note`; toda postergación, fecha ISO y razón. No inventes precisión de agenda ni cumplimiento.

## Calibración

Corré `node scripts/calibration.js --days 30`. Usá sus factores por categoría sólo cuando haya datos observados suficientes; con muestra baja, declaralo. Para categorías sin evidencia, aplicá la guía por tipo de `## Calibración` de `state/context.md` según la acción concreta, no según el proyecto: una entrega de cursada no es research por estar en un proyecto académico. Si el tipo de la acción no es claro, no apliques factor y declaralo en `calibration_notes`.

La calibración informa carga cuando existen estimaciones; no altera la selección por prioridad/fecha ni justifica un `calibration_factor` escalar. El runtime aprende de estimaciones históricas presentes en `blocks`; no afirmes que mide automáticamente los ítems flexibles.

## Cierre

Gates antes de mostrar (en `/plan-hoy` y en cada replan del chat):
- ¿Miré la hora en esta respuesta, y nada de lo que propongo ya pasó?
- ¿Cada reunión y clase está en el calendario con esa hora y ese título, y es del usuario?
- ¿Cada pendiente lo verifiqué abierto en su fuente?
- ¿Cada dato logístico tiene su fuente, o está dicho como sugerencia?
- ¿Entran traslados, comidas con su limpieza y la siesta si va?

Mostrá el mismo tablero que guardaste. Señalá sólo decisiones materiales, datos faltantes y conflictos reales. El plan está terminado cuando ambos archivos existen, coinciden en contenido y el viewer muestra el target correcto.
