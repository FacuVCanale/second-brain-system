---
name: panorama
description: Contarle al usuario cómo viene todo, de cualquier proyecto y no sólo del planner - lo que quedó sin resolver de los días pasados, lo de hoy y lo de los próximos días (7 si no dice otra cosa), con tareas, reuniones, viajes, esperas, promesas y cosas que quedaron colgadas en un chat. Usar cuando dice «contame hoy y los próximos días», «cómo vengo», «cómo viene la semana», «qué tengo pendiente», «qué quedó colgado», «qué me falta», «poneme al día», «qué pasa estos días», o vuelve después de unos días sin mirar. Para armar el día con horas, decidir qué hacer ahora o escribir el tablero, va `planner-diario`.
---

# Panorama

Contesta tres preguntas, en este orden: **qué quedó sin resolver, qué pasa hoy, qué viene.** Cuenta; no agenda. No escribe `plans/`, no cambia prioridades y no manda nada.

El planner es una fuente más. Lo que más sirve suele no estar ahí: una reunión que se canceló con tres temas adentro, algo que el usuario prometió en un chat, un resultado que otro le debe.

Todos los comandos y las rutas de `state/` son desde la raíz de este repo, aunque la sesión esté en otra carpeta: tres niveles arriba de esta skill (resolviendo el enlace, si está enlazada). Antes de empezar, leé `state/context.md`: `## Panorama` (fuentes propias, qué no se abre, qué se lleva en otro lado), `## Calendarios` y `## Lugar y zona horaria`. Lo que diga ahí manda sobre esta skill.

## 1. La ventana y la zona

- **Adelante:** 7 días contando desde hoy, o lo que diga («este mes», «hasta que vuelva»). Una fecha dura que cae justo después (hasta una semana más) va en una línea al final.
- **Atrás:** 7 días, o desde la última vez que lo pidió si fue antes. Lo vencido y lo que espera a otro entra sin importar la antigüedad.
- **La hora es la del lugar donde está el usuario**, no la de la máquina ni la de Buenos Aires. Sale de `## Lugar y zona horaria`, del alojamiento y de los pasajes del calendario. Se dice una vez arriba.

## 2. Juntar

Si `python3 input/entrada.py estado` muestra que el último lote completo es de hace más de un día, corré antes la skill `entrada`: el panorama sale de tareas y notas al día. Si el usuario está apurado, seguí y decilo en la última línea. Sin vault no la corras: seguí con lo que hay y decilo ahí también. Una cuenta de mail que quedó más atrás que las demás se dice en una línea: es una casilla que no abrió, y correr la entrada otra vez no la abre.

`juntar.py` está en la carpeta de esta skill:

```bash
python3 .claude/skills/panorama/juntar.py --atras 7 --adelante 7 --salida <carpeta temporal>/panorama.md
```

Tarda uno o dos minutos y sólo lee (la única escritura es el `pull` del planner y el del vault). Deja en un archivo: las tareas vencidas, las que vencen, las esperas con sus días, la próxima de cada `tengo que`, el control de tareas, los cambios del vault, los chats, los agentes vivos y las PRs abiertas. Leelo entero. Lo que una fuente no pudo dar queda escrito como `NO SE PUDO`; la que no está instalada o configurada va en «Sin configurar» y no es un error.

Fuentes opcionales:

- **WhatsApp**, con [`wacli`](https://github.com/openclaw/wacli): lee sólo los chats de `state/chats.txt`, uno por línea, `JID | nombre`. De los demás dice que tuvieron movimiento, sin abrirlos.
- **Vault y agentes**: `panorama.vault` (default `~/second-brain`) y `panorama.agentes` (un comando que los lista) en `state/config.json`.

Aparte, con los conectores y en la misma tanda:

| Fuente | Qué se mira |
|---|---|
| Google Calendar | Los de `## Calendarios`, toda la ventana. Si uno sólo da libre u ocupado, va «<calendario>, ocupado», sin adivinar el título |
| La app de reuniones, si hay | Reuniones de la ventana de atrás sin nota en el vault |
| Vault | `## Estado actual` de cada nota que cambió o que tiene algo en la ventana, y la nota del viaje si está viajando |
| Audios | Los que el archivo marca `[audio]` en un chat donde se espera una respuesta: se transcriben, si hay con qué |

**Lo que no se abre:** un chat que no está en `state/chats.txt`, y datos de plata o de salud de otra persona. Si un chat de trabajo, viaje o plan nuevo aparece en «con movimiento, sin abrir», proponé agregarlo.

## 3. Buscar lo que quedó sin resolver

Es la parte que no sale de ninguna lista. Se recorre entera:

1. **Lo vencido**, y si todavía tiene sentido.
2. **Reuniones que no se hicieron.** Los temas que iban ahí siguen abiertos aunque la fecha haya pasado. Se busca «cancelamos», «lo dejamos para» y la tarea que decía «en la reunión del…».
3. **Lo que el usuario dijo que iba a hacer** en un chat y no aparece hecho. También las listas que se escribe él mismo.
4. **Lo que otro le debe:** quién, qué y desde cuándo. Un resultado prometido «cuando vuelvo a casa» cuenta.
5. **Lo que se decidió hablando y no quedó anotado:** contradice a una tarea o a una nota vieja.
6. **Lo que quedó prendido:** máquinas alquiladas, suscripciones y pruebas que cobran solas, agentes trabados.
7. **Lo que no está en el planner:** un proyecto nuevo con alguien, una promesa suelta.

Lo que el usuario dijo que se espera hasta una fecha no va en «Sin resolver» antes de esa fecha: va una línea en «Esperando a otros», o en su día.

Cada cosa se verifica abierta en su fuente antes de nombrarla (chat, repo, nota, archivo). Lo que ya está hecho no se cuenta como pendiente: se cierra. Si dos fuentes se contradicen, manda la más nueva, y lo que dijo el usuario manda sobre todas.

Con el calendario, dos trampas: los eventos que crea Gmail quedan aunque el pasaje se haya cancelado (se cruza con la nota del viaje), y los recurrentes de otra etapa (juntadas de otra ciudad) no son planes.

## 4. Dejarlo al día

- Lo evidente se actualiza sin preguntar, con las reglas de `archivador` y `capturador`: se archiva lo hecho, se corrige una `próxima:` que quedó vieja, se anota la espera nueva. Justo antes de editar, `./scripts/drive-sync.sh pull`; al terminar, `push`. Otra sesión puede estar editando el mismo archivo.
- Una decisión que no estaba en el vault va a la nota del proyecto, con commit y push.
- Una fecha nueva para algo vencido no se inventa: queda vencido y se dice qué lo destraba.
- Una tarea nueva se crea sólo si el usuario la dijo como cosa a hacer. Lo demás se cuenta.

## 5. Contarlo

Corto, en criollo, sin ids, ramas, siglas ni nombres de skills. Entra en una pantalla y media.

```markdown
**<día y hora, ciudad>.** <Lo más importante, en una o dos frases: qué necesita su mano y para cuándo.>

## Sin resolver
<De más a menos urgente. Cada una: qué es, por qué sigue abierta y qué la destraba. Máximo 7.>

## Hoy
<Sólo lo que queda del día desde ahora.>

## Próximos 7 días
<Tabla: día · qué pasa · qué hay que hacer. Todos los días, también los vacíos.>

## Esperando a otros
<Una línea por persona: qué y desde cuándo. Sin acción del usuario.>

<Última línea: qué actualicé y qué no pude mirar.>
```

- **Cada cosa aparece una sola vez.** Si tiene día, va en su día; si no, en «Sin resolver».
- **Lo que hace el usuario y lo que hace otro van separados.** Un agente trabajando no es un pendiente suyo.
- Si está de viaje, el traslado manda: hora de salida, de dónde sale y qué choca con una reunión.
- La fecha dura que cae después de la ventana, en una línea.
- Sin preguntas al final y sin ofrecer un menú. Si algo sólo lo puede hacer el usuario, está dicho arriba.

## Antes de mostrarlo

- ¿Miré la hora recién, y nada de «Hoy» ya pasó?
- ¿Aparece cada milestone activo de `state/tasks.md`, aunque sea en una línea «También abierto»? Uno sin fecha o sin apuro igual se nombra.
- ¿Cada pendiente lo vi abierto en su fuente, o digo que no pude verificarlo?
- ¿Recorrí los siete puntos de la sección 3, y no sólo las tareas?
- ¿Cada hora está en la zona de la ciudad donde está ese día?
- ¿Hay algo de lo que `## Panorama` pide no contar, o de salud o plata ajena? Se saca.
