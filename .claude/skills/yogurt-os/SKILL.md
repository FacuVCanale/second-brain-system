---
name: yogurt-os
description: Procesar una reunión, charla, clase o idea grabada con Yogurt (la app local de la Mac) en una nota del vault, commiteada y pusheada, y conciliar lo que cambia en el planner; también buscar en el audio o el transcript qué dijo alguien. Usar cuando el usuario pide procesar, resumir o consultar una reunión, aunque no nombre la app. Para procesar todo lo nuevo de una vez, `entrada`.
---

# Yogurt OS

Una reunión de Yogurt → **(1)** la nota del vault y **(2)** los cambios en el planner. En el idioma del usuario.

Antes de empezar, leé `## Reuniones` de `state/context.md` (carpetas de la app, términos que transcribe mal, tipos propios). Lo que diga ahí manda sobre esta skill. El nombre del usuario es `nombre` en `state/config.json`.

## Principios

- **No inventes** fechas, dueños, decisiones ni avances. Si el transcript no lo dice, marcalo (`@?`, sin fecha, «(no quedó claro)»).
- **El rótulo de hablante es el micrófono, no la persona.** Dos personas en la misma sala salen con el mismo rótulo. Dueños y citas se atribuyen por contenido (de quién es la reunión, con quién habla cada uno, qué dice el vault); si no alcanza, «A o B» o una pregunta al usuario. Nunca «X casi no habló» por conteo de rótulos.
- **«Quedó sin preguntar», «no se habló» y «no quedó claro» se verifican antes de escribirlos.** Por cada tema se relee el tramo entero buscando el sentido, no las palabras de la pregunta: «eso lo cubre el seguro» contesta quién paga, y «lo dejo como duda» contesta que no lo saben. Una lista de preguntas armada antes de la reunión no es el molde para leerla. Si el usuario corrige la nota, primero se reabre el transcript y después se le contesta.
- **La nota se arma con el transcript, nunca con el resumen de la app.** El resumen sirve para orientarse: puede inventar una fecha, cambiar el dueño de una tarea o saltearse un desacuerdo.
- Si algo falla, decilo explícito y seguí con lo que tengas.

## 1. Traer el contenido

Todo está en el disco; `input/yogurt.py` lo lee y nunca escribe en los datos de la app. Se corre desde la raíz de este repo, aunque la sesión esté en otra carpeta: es la que contiene `input/`, tres niveles arriba de esta skill (resolviendo el enlace, si está enlazada).

```bash
python3 input/yogurt.py lista                            # últimas dos semanas; --todas
python3 input/yogurt.py ver ultima                       # quién habló, notas del usuario, resumen, rutas del audio
python3 input/yogurt.py transcript ultima --salida <carpeta temporal>/t.md
python3 input/yogurt.py capturas ultima                  # capturas de pantalla sacadas durante la reunión
python3 input/yogurt.py audio ultima --desde 50:37 --dur 80 --salida <carpeta temporal>/tramo.wav
```

En vez de `ultima` va el principio del id o parte del título.

- **Elegir la reunión.** Por defecto, la más reciente que ya terminó; si el usuario especifica («la de las 10», un título), por título, hora o participantes. Con una sola candidata clara, seguí y contalo en la primera línea de la respuesta. Preguntá sólo si hay dos o más que matchean igual de bien, y listalas con título, hora y participantes.
- **«sólo resumen (importada)»:** no hay transcript. Se usa la nota que ya esté en el vault; si no hay, se le dice al usuario que no quedó transcript y se le pide si lo tiene.
- **«en curso»** o **«transcripción sin terminar»:** `transcript` se niega a propósito. No armes la nota; avisá.
- **Leé el transcript entero.**

## 2. Lo que se mostró en pantalla

Yogurt no guarda la pantalla. En el transcript queda «mirá esto», «acá mejor métrica», sin el número.

1. `capturas`: lo que el usuario haya sacado con el atajo de la Mac durante la reunión, en la carpeta donde la Mac las guarda (`CAPTURAS_DIR` si están en otra). Se miran todas.
2. Listá, con su hora, lo que se señaló y no se dijo: tablas, cifras, nombres, links.
3. Buscalo en la fuente de lo que se compartió: el repo del proyecto (`git fetch` y `git show origin/<rama>:…`, sin cambiar de rama), el PDF o las slides, Drive, el mail o el chat.
4. Lo que falte y cambie una decisión, una tarea o una cifra se le pide al usuario en un solo mensaje («¿tenés las slides de X?»). Lo demás va a la nota como «se mostró y no quedó registrado».

La sección «Lo que se mostró en pantalla» dice de dónde salió cada dato: captura, repo o dicho en voz alta. Una cifra del repo puede ser más nueva que la que se mostró: va con su fecha. Si la imagen y el audio difieren, vale la imagen, salvo que haya quedado vieja durante la reunión, y la diferencia se anota.

## 3. Los errores de la transcripción

- **Términos técnicos y nombres.** Escribe como suena: «sci-fi» por CIFAR, «la luz» por la loss. Se corrigen con la nota del proyecto en el vault y con los de `## Reuniones`, y se anota la corrección. Lo que no se pueda sostener va como «(no quedó claro)».
- **Lo que alguien lee en voz alta en otro idioma** sale como un disparate. Se busca el texto original.
- **El micrófono del usuario en silencio** produce «Yeah», «Okay», «Mm-hmm» o una frase en otro idioma. No son respuestas suyas: nunca cuentan como que aceptó algo.
- **Quién habla.** `<nombre> (mic)` es el micrófono del usuario. Si además aparece su nombre completo como hablante, son voces de otros mal rotuladas. En una reunión presencial, `Speaker 1 (mic de <nombre>)` es cualquiera de la sala. En un ida y vuelta rápido, la última frase de un turno suele ser de quien habla después.

**Lo que cambia una decisión, un dueño, una fecha o una cifra y no se entiende, se escucha.** El audio queda guardado: cortá el tramo con `audio` y transcribilo con otro modelo.

```bash
caffeinate -i uv run .claude/skills/escuchar-audios/transcribe.py <carpeta temporal>/tramo.wav
```

Ese segundo modelo también se equivoca: si los dos difieren y el contexto no lo resuelve, se pregunta.

## 4. Tipo de sesión y estructura

El tipo es un valor de `meeting.kind` en `_meta/taxonomy.md` del vault: si ahí se llama distinto, vale ese nombre.

| tipo | señales | secciones |
|---|---|---|
| `reunion-laburo` | clientes o proyectos, decisiones de negocio, deadlines | TL;DR · Decisiones (**qué** — por qué) · Action items · Preguntas abiertas · Quotes (3 a 6 textuales con hablante) · Conexiones |
| `grupo-tp` | compañeros de cursada, un trabajo práctico, repartija | Qué se habló · Repartija (quién hace qué) · Decisiones técnicas · Bloqueos / dudas · Conexiones |
| `charla-evento` | charla, conferencia, networking, 1:1 informal | TL;DR · Insights · Personas (nombre — quién es — contacto) · Follow-ups · Quotes |
| `personal-idea` | el usuario solo, pensando en voz alta | Brain dump estructurado · Ideas accionables · Para capturar (lo que va a la Bandeja del planner) |
| `clase` | un docente explicando, conceptos teóricos | Conceptos clave · Definiciones · Ejemplos · Dudas / repasar · Posibles preguntas de examen · Conexiones |

Si no encaja claro, las secciones de `reunion-laburo`. El tipo sale del contenido y los participantes; con duda real entre dos, preguntá una vez.

- Action items con la sintaxis del plugin **Tasks**: `- [ ] <tarea> (@dueño) [0:46:02] 📅 YYYY-MM-DD` (lo que no se sabe se omite). La hora del transcript va antes del 📅, que tiene que cerrar el renglón: si no, el plugin no lee el vencimiento. Las decisiones también llevan su hora.
- «Conexiones» son links del vault, `- [[proyecto, persona o materia]]`.
- **Preguntas abiertas** (y cualquier «falta» o «sin definir»): cada una dice en qué estado quedó, con su cita.
  - *No lo saben o lo averiguan*: quién, con la frase. No se propone volver a preguntarlo: se espera.
  - *Implícito*: la frase que lo contesta y qué parte no se nombró.
  - *No aparece*: sólo después de releer el tramo. Se escribe «no lo encontré en el transcript», y recién ésas se proponen como pregunta para mandar.
- Si hubo pantalla compartida, cualquier tipo suma antes de Decisiones (o del último bloque) `## Lo que se mostró en pantalla`: por diapositiva o pantalla, su contenido transcripto, tablas como tabla, fechas y números textuales. Lo que sale de ahí también entra en TL;DR, Decisiones y Action items.

## 5. Escribir la nota en el vault

Con las herramientas del MCP `second-brain` o directo sobre el archivo:

- **La nota:** `Inbox/yogurt/YYYY-MM-DD-<tipo>-<slug>.md` (slug en kebab, sin tildes ni espacios). **El transcript:** `Inbox/yogurt/transcripts/YYYY-MM-DD-<slug>-transcript.md`, con `tags: [yogurt, transcript]`, `fecha`, `fuente: yogurt` y `reunion: "[[<nota>]]"`. El nombre de un paciente o de un tercero ajeno a la reunión se reemplaza por su rol.
- Frontmatter de la nota: `tags: [yogurt, <tipo>]`, `tipo`, `fecha`, `fuente: yogurt`, `yogurt: <id>`, `personas: [...]`, `created` y `transcript: "[[…]]"`. El `yogurt: <id>` es lo que le dice a `/entrada` que esa reunión ya tiene nota: se conserva cuando la nota pasa a `Meetings/`.
- Arranca con `# <Título>` y una línea de contexto, `> <tipo> · <fecha> · <participantes/duración>`.
- **Idempotencia:** antes de escribir, buscá si ya hay una nota de esa reunión (también en `Meetings/`). Si existe, preguntá si se pisa o se agrega.
- **Commit y push** apenas está escrita, sólo de las rutas que escribiste, como dice la skill `second-brain` («Cerrar: commit y push»). Si el push falla, se dice en el cierre con el error.

Pasar la nota del Inbox a sus entidades (personas, empresa, proyecto) lo hace la skill `second-brain`. Si el usuario pidió procesar la reunión entera, seguí con eso en el mismo turno.

## 6. Puente con el planner

Corre siempre que la sesión toque algo de un proyecto del usuario, también si sólo cierra o mueve lo que ya estaba. Si no hay nada que conciliar, se saltea sin ruido. Si pidió sólo el vault («cargá esto en el vault»), conciliá igual sin escribir y ofrecé el delta en una línea al final.

El formato y las reglas de escritura son los de `docs/PROYECTOS.md` y la skill `capturador`: leelos antes.

1. **Pull primero:** `./scripts/drive-sync.sh pull`.
2. **Conciliá antes de crear.** Por cada tema, buscá en `state/tasks.md`, `state/tasks-pausadas.md` y `state/tasks-archive.md` (por persona, proyecto, palabras e id) y clasificalo:
   - **cerrar**: la reunión muestra que ya se hizo o que no va más; con la evidencia (qué se dijo o se mostró).
   - **actualizar**: cambió el texto, la `próxima:`, la fecha o el estado.
   - **sub-ítem** de una tarea que ya existe. Las preguntas y los puntos a tratar con alguien son sub-ítems de una sola tarea («Reunión con X»), no una tarea cada uno.
   - **espera**: lo que tiene que hacer otro. Va como `esperando a <quién> (<qué>) desde <fecha>` en la tarea o el milestone que frena, nunca como tarea del usuario.
   - **crear**: sólo una acción del usuario que no está en ninguno de los tres archivos, con los chequeos de `capturador`. Una idea suelta o una acción sin milestone claro va a la `## Bandeja`. Un deadline o una estimación que no se dijo se omite.
3. **Avances**: progreso real del usuario en una tarea existente («cerré la vista mobile») va además al log, con la skill `logueador`. El log no cierra la tarea: eso va en **cerrar**.
4. **Lo evidente se aplica y se cuenta en una línea; se pregunta sólo lo dudoso**: una tarea compleja que no se sabe si terminó, cambió o se convirtió en otra, un dueño que no quedó claro, o una tarea nueva que el usuario no dijo que iba a hacer. Todo eso junto, en un solo mensaje de pocas líneas.
5. Al terminar, `./scripts/drive-sync.sh push`.

## 7. Cerrar

- **Carpeta en la app**, si el MCP `yogurt` está conectado con permiso de hacer cambios y `## Reuniones` dice qué carpetas hay: archivá la reunión en la suya con `add_to_folder` (o `accept_folder_suggestion` si la sugerencia de la app es la correcta). La lectura del transcript sigue siendo `input/yogurt.py`.
- **En el chat, corto:** la ruta de la nota y el commit pusheado (o el error); qué se mostró en pantalla, de dónde se recuperó y qué falta; qué se cerró, actualizó o creó en el planner y la pregunta que quede; y un resumen de dos líneas.

Varias reuniones en un pedido («procesá las 3 de hoy»): el flujo entero por cada una.

## Notas

- Los datos viven en `~/Library/Application Support/Yogurt/` (`yogurt.db` y `meetings/<id>/me.m4a`, `them.m4a`). Si una versión nueva de la app cambia la base, los tests siguen pasando (usan una base propia): el que avisa es `lista`.
- `settings.json` y `companion.json` de esa carpeta guardan claves: no se leen ni se imprimen.
