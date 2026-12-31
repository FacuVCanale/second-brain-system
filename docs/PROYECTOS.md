# Proyectos, milestones y prioridades

El planner organiza el trabajo del usuario en proyectos, milestones y tareas, y contesta dos preguntas distintas: qué tiene que hacer y qué puede adelantar. Reemplaza a la lista plana de tareas, que sólo crecía: sin milestones nada tenía un final, y sin prioridad una idea pesaba lo mismo que una entrega. Los ejemplos usan un elenco inventado.

## Modelo

- **Proyecto.** Agrupa milestones y no termina. Son las carpetas de `~/second-brain/Projects/` (por ejemplo Aurora, Facultad o Personal). Un proyecto nuevo es una carpeta nueva del vault. Sin vault, los proyectos son los `##` de `state/tasks.md` y los milestones llevan `nota: —`.
- **Milestone.** Un resultado que termina: una entrega, un paper enviado, un puerto cerrado. Tiene id, prioridad, estado, fecha dura si la hay, nota del vault si la hay, una condición de cierre, una próxima acción y sus tareas.
- **Condición de cierre.** `cierra cuando:` dice qué se tiene que ver para dar el milestone por terminado: un hecho que se comprueba (un mail enviado, un PR mergeado, una firma, un examen rendido), no un tema ni un «avanzar con». Es obligatoria en todo milestone nuevo. En los que ya existían la confirma el usuario; si por ahora no tiene cierre, se escribe «—».
- **Nota del vault.** Los archivos dentro de cada carpeta de proyecto (por ejemplo `aurora-app.md` o `facultad-cursada.md`) conservan `type: project` en su frontmatter. Son notas a las que un milestone apunta con `nota: [[slug]]`; una nota puede recibir varios milestones. La carpeta identifica el proyecto y la nota guarda conocimiento y estado; el milestone con prioridad y próxima acción vive en el planner.
- **Tarea.** Un renglón dentro de un milestone, con una acción del usuario. Lo que tiene que hacer otro no es una tarea del usuario: es una espera. No hay tareas sueltas: lo que llega sin milestone va a la `## Bandeja` del final de `state/tasks.md` y se reparte en la captura siguiente o en la revisión semanal.
- **Prioridad.** `tengo que` · `debería` · `puedo adelantar`. Hay un tope de **6 milestones `tengo que`**: para que entre uno, otro baja, y eso lo decide el usuario.
- **Estado.** `activo` · `esperando a <quién> (<qué>) desde YYYY-MM-DD` · `pausado` · `cerrado`. Capturador y archivador escriben la fecha al pasar a espera; si falta, la vista muestra `desde: sin dato` y no la inventa. Un milestone pausado vive en `state/tasks-pausadas.md`, y uno cerrado se archiva en `state/tasks-archive.md`.
- **Historia.** No va en `state/tasks.md`. El detalle y lo que pasó van a la nota del vault apuntada por `nota:`. El planner guarda sólo el renglón vigente.

## Esperas, dependencias y números

- **Espera de una tarea.** Si la tarea no avanza hasta que otro haga algo, lleva `— esperando a <quién> (<qué>) desde YYYY-MM-DD`, igual que el milestone. No entra en MUST-DO ni en carriles. Sale como alerta si lleva más de 14 días, o si vence en los próximos 7 días o ya venció. Cuando la otra persona responde, se saca ese tramo y la tarea vuelve a ser accionable.
- **Milestone o tarea.** Si todo el milestone está frenado por lo mismo, la espera va en su `estado:`, y también en la tarea que recibe esa respuesta, si la hay. Si sólo está frenada una tarea y el resto avanza, va en la tarea y el milestone sigue `activo`.
- **`depende:`** lleva sólo ids de tareas, separadas por coma. Una persona, una respuesta o algo externo va como `esperando a`.
- **Números.** Un número que sale de una nota, un archivo o un pipeline no se copia a la tarea, porque queda viejo: se cita la fuente («con los números vigentes de [[aurora-presupuesto]]»). Las fechas, las horas y las cantidades propias de la acción sí van.
- **Puntos de una reunión.** Una pregunta o un tema para hablar con alguien es un sub-ítem de la tarea de esa reunión, no una tarea.

## Formato de `state/tasks.md`

```markdown
# Proyectos

## Aurora

### Exportación para Acme Corp (id: ms-exportacion)
prioridad: tengo que · estado: esperando a Acme Corp (un archivo de ejemplo) desde 2026-11-10 · vence: — · nota: [[aurora-datos]]
cierra cuando: Acme abre el archivo exportado sin ayuda
próxima: con el ejemplo, ajustar las columnas
- [ ] Recibir el archivo de ejemplo — esperando a Acme Corp (un archivo de ejemplo) desde 2026-11-10 (id: aurora-export-ejemplo)
- [ ] Ajustar las columnas y el separador (id: aurora-export-columnas) — depende: aurora-export-ejemplo
- [ ] Mostrarle la exportación a Ana Pérez (id: aurora-export-demo) — depende: aurora-export-columnas
  - si le sirve en CSV
  - quién la va a usar

## Bandeja
- _vacía_
```

- El encabezado `##` es el proyecto y el `###` es el milestone, con su id `ms-<slug>`.
- Debajo del milestone van tres líneas fijas, en este orden:
  - `prioridad: … · estado: … · vence: YYYY-MM-DD|— · nota: [[slug]]|—`
  - `cierra cuando: <condición observable, en una línea>`
  - `próxima: <una acción concreta del usuario>`
- Una tarea se escribe `- [ ] <qué hacer, una línea> (id: <id>)`, y le puede seguir ` — vence YYYY-MM-DD`, ` — est Nh` o ` — depende: <id>[, <id>]`, sólo cuando se conocen. Si está en espera, ` — esperando a <quién> (<qué>) desde YYYY-MM-DD` va antes de `(id: …)`. No lleva notas, historial con fechas ni campo de energía, y no pasa de unos 200 caracteres.
- Un sub-ítem se escribe `  - <punto>`, con dos espacios, debajo de su tarea. No lleva id, casilla ni fecha.
- Los milestones de un proyecto van ordenados por prioridad y, dentro de la misma prioridad, por fecha.

## Las dos preguntas

- **«¿Qué tengo que hacer?»** Es el `/plan-hoy` por defecto. Trae las próximas acciones de los milestones `tengo que` en estado `activo` y toda tarea o milestone con fecha dura en los próximos 7 días, de cualquier prioridad. Va ordenado por fecha. Los `tengo que` en espera van aparte, en una línea cada uno: a quién se espera y desde cuándo. Nunca se completa con `debería` ni con `puedo adelantar`.
- Un vencimiento atrasado entra en MUST-DO y lleva alerta. Si el milestone, la tarea o la acción está en espera o bloqueado, va sólo una alerta accionable (a quién reclamar); no se recomienda una acción imposible.
- **«¿Qué puedo adelantar?»** Responde a un pedido explícito (por ejemplo `/plan-hoy adelantar`, o «no tengo nada urgente, qué puedo tocar»). Trae `debería` primero y después `puedo adelantar`, sin repetir lo de la primera pregunta.
- **Hábitos diarios.** La lista de `## Hábitos diarios` de `state/context.md` entra todos los días como ítems fijos de MUST-DO, también en modo adelantar y aunque no haya milestones obligatorios. Se marcan `[Hábito]` en el título, sin hora ni ID de tarea. No son tareas ni milestones, no se archivan y no consumen el tope de 6. Por ejemplo: revisar el mail.

## Captura

- Antes de crear algo se busca en `state/tasks.md`, `state/tasks-pausadas.md` y `state/tasks-archive.md`, para no duplicar una tarea ni recrear una ya hecha. El chequeo completo está en la skill `capturador`.
- Toda captura cae en un milestone que ya existe, o crea uno con proyecto, prioridad, estado y `cierra cuando:`. Si el usuario no dice la prioridad, el capturador propone una y el usuario la confirma. Un milestone nuevo no entra como `tengo que` sin su sí.
- Si crear, promover o reactivar un milestone lo convertiría en el séptimo `tengo que`, se pregunta cuál baja. Agregar o editar tareas dentro de un milestone existente no consume otro lugar.
- Lo que sale de una reunión va a la nota del vault apuntada por `nota:`. Al planner entran las acciones del usuario y, como espera, lo de otro que frena una acción del usuario.

## Cierre y vistas del vault

- Una tarea hecha se archiva con su línea. Cuando se cumple el `cierra cuando:` de un milestone y no le quedan tareas abiertas, se archiva sin preguntar y se cuenta en una línea; si le quedan, se le propone el cierre al usuario con la evidencia. Un milestone sin tareas abiertas que no lo cumplió lleva a una pregunta: ¿se cierra o tiene una próxima acción nueva? Un milestone cerrado se archiva entero, con encabezado y metadata.
- La sección `## Tasks activas` de cada nota del vault se regenera desde los milestones cuya `nota:` apunta a esa nota: un renglón por milestone (nombre, prioridad, estado) y sus tareas abiertas debajo.
