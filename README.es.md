[English](README.md) · **Español**

# 🧠 The Second Brain System

**Lo que necesitás saber está desparramado entre reuniones, chats, mails, el calendario y tu cabeza. Este sistema soluciona eso.**

Un agente de IA junta lo nuevo de las fuentes que conectes, anota cada cosa una sola vez en archivos de texto que son tuyos, y te contesta mirando todo a la vez. Dejás de ser vos el que tiene que acordarse de dónde estaba cada cosa.

[Empezar](#empezar) · [Cómo funciona](#cómo-funciona) · [Qué recuerda](#qué-recuerda) · [Tus datos](#tus-datos-son-tuyos) · [Guía completa](docs/guia.es.md)

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/img/system.es.dark.mobile.svg">
  <source media="(max-width: 600px)" srcset="docs/img/system.es.light.mobile.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/system.es.dark.svg">
  <img src="docs/img/system.es.light.svg" width="100%" alt="Cuatro pedazos sueltos de información (una reunión, un WhatsApp, un mail y un evento del calendario) entran por /entrada. El sistema anota tres como algo para saber, en la nota del proyecto Aurora, y uno como algo para hacer. Cuando le preguntan cómo viene todo, contesta: la demo de Aurora pasó al jueves, tu calendario todavía dice miércoles, antes de la demo le debés a Ana el presupuesto y Acme quiere el export en CSV.">
</picture>

<p align="center"><sub>Un ejemplo con gente inventada. Cada color muestra de dónde salió esa parte de la respuesta.</sub></p>

## El problema

La información ya la tenés. No la podés usar porque está en pedazos.

En el ejemplo de arriba, el cliente pidió un CSV en una reunión, movió la demo por chat, y vos le prometiste algo por mail. El calendario sigue con la fecha vieja. Ninguno de esos cuatro lugares sabe de los otros tres, así que lo único que los conecta sos vos: tu memoria, todos los días, para cada proyecto.

Una app de notas no lo arregla, porque es un quinto lugar que hay que mantener al día. Un asistente de IA solo, tampoco: si nada queda escrito, cada conversación arranca de cero.

## Cómo funciona

1. **Junta.** `/entrada` lee lo nuevo de cada fuente desde la última vez: reuniones grabadas, WhatsApp, mail, calendario y lo que hayas anotado al pasar. La primera vez mira los últimos siete días.
2. **Separa.** Cada cosa es *para saber*, *para hacer* o nada. Una decisión va a la nota de su proyecto. Algo que prometiste se vuelve una tarea. La charla se descarta.
3. **Conecta.** Hay una nota por persona, empresa, proyecto y reunión, enlazadas entre sí. Si el mismo dato llega por tres lados, se escribe una vez. Si dos fuentes se contradicen, la nota lo dice, y si no está claro cuál vale, te pregunta.
4. **Contesta.** Preguntás, y la respuesta ya viene cruzada: `/panorama` para cómo viene todo, `/plan-hoy` para qué hacer hoy, `/revisar-semana` para cómo te fue.

Algo se marca como leído recién cuando quedó escrito, así que si se corta a la mitad no se pierde nada. Y tiene la instrucción de no contestarle a nadie ni mandar nada.

Este repo trae la entrada, el planner y las respuestas. El vault, donde queda lo que sabés, lo armás vos con la guía, porque depende de cómo trabajás.

## Empezar

Hace falta [Claude Code](https://www.anthropic.com/claude-code), Node 18 o más y Python 3.9 o más.

```bash
git clone https://github.com/FacuVCanale/second-brain-system.git
cd second-brain-system
claude
```

Clonalo en una carpeta que tenga sólo repos: la limpieza semanal, que es opcional, puede leer todo lo que esté al lado.

**1. Empezá por el planner.** Anda sin vault. Adentro de Claude Code:

| Comando | Qué hace |
|---|---|
| `/onboarding` | unos 10 minutos de preguntas para cargar tus proyectos y fuentes |
| `/plan-hoy` | tu plan del día |
| `/capturar <texto>` | guarda algo suelto como tarea |
| `/panorama` | cómo viene todo |

`/plan-hoy` te abre el plan en el navegador. Para abrirlo en otro momento, corré `bash scripts/open-viewer.sh`, o entrá a `localhost:5173` si ya está andando. El paso a paso está en el [manual](docs/PLANNER.md).

**2. Armá tu vault** en `~/second-brain`, con su propio repo de git privado: leé la [guía](docs/guia.es.md), adaptá el [schema](docs/schema.es.md) y guardalo como `_meta/taxonomy.md`, y copiá las [plantillas](templates/) (necesitan el plugin [Templater](https://github.com/SilentVoid13/Templater) de Obsidian). La guía también explica cómo [conectarle el agente](docs/guia.es.md#9-integración-con-claude-code).

**3. Prendé la entrada.** Cuando ya hay dónde anotar lo que es para saber, corré `/entrada`.

> [!NOTE]
> **Las fechas usan la hora de Buenos Aires.** Si vivís en otra zona, pedile al agente que reemplace `America/Argentina/Buenos_Aires` y `-03:00` en todo el repo, y `3 * 3600 * 1000` en los `.js`. Los dos últimos son fijos: donde cambia la hora, quedan una hora corridos parte del año.

Cada fuente es opcional, y la que no tenés se saltea:

| Fuente | Qué necesita |
|---|---|
| Reuniones grabadas | la app Yogurt, en una Mac, y tu propia skill para armar la nota |
| WhatsApp | [`wacli`](https://github.com/openclaw/wacli) y una lista de los chats que puede leer |
| Calendario y mail | sus conectores en Claude Code |
| Lo que anotás al pasar | nada |

Para sumar otra fuente, escribí un lector en `input/` y registralo en `input/entrada.py`.

## Qué recuerda

La mayoría de los sistemas mezcla lo que sabés con lo que tenés que hacer, y se pierden las dos cosas. Acá viven separadas y se hablan:

|  | **El vault**: lo que sabés | **El planner**: lo que tenés que hacer |
|---|---|---|
| Guarda | personas, empresas, proyectos, decisiones, lecciones | tareas, planes, registros de tiempo, revisiones semanales |
| Contesta | *¿Qué habíamos quedado? ¿Quién es? ¿Por qué lo hicimos así?* | *¿Qué tengo que hacer? ¿Qué puedo adelantar?* |
| Con el tiempo | cambia lento y **se acumula** | cambia cada día y **se archiva** |

El vault es una carpeta de notas enlazadas que podés abrir en [Obsidian](https://obsidian.md), ordenada por tipo de cosa y no por fecha:

| Carpeta | Qué guarda |
|---|---|
| `People/` · `Companies/` · `Projects/` · `Meetings/` | una nota por cada uno, enlazada con las demás |
| `Library/` | lo que usa más de un proyecto: modelos, papers, datasets, conceptos |
| `Notes/` | notas sueltas: una clase, una idea |
| `Brain/` | cómo trabajás: convenciones, decisiones, lecciones |
| `Inbox/` → `Archive/` | lo que entra crudo, y los originales ya procesados |
| `MOCs/` | mapas por contexto y por tema que se llenan solos |
| `_meta/` · `Templates/` | el schema, los chequeos y las plantillas |

> **Regla de oro:** *organizá por entidad, dejá que los links hagan el trabajo, y empezá simple.* No inventes estructura antes de necesitarla.

## Por qué no se desarma

Un second brain suele morir por el mantenimiento. Acá el mantenimiento lo hace la IA, y cuatro cosas evitan que haga un desastre:

- **Un schema.** [Un solo archivo](docs/schema.es.md) define cada tipo de nota, sus campos y los valores permitidos. Una IA es buenísima manteniendo un sistema y mala inventando el tuyo desde una hoja en blanco, así que la estructura la decidís vos, una vez.
- **Aprende de tus correcciones.** Cuando la corregís, escribe qué pasó, por qué y la regla. Con tu OK, las firmes pasan a ser convenciones, y las sesiones siguientes abren las que aplican antes de actuar. No tenés que repetirte.
- **Lo que no puede fallar no depende de la memoria.** Las reglas críticas corren como hooks. Por ejemplo, una sesión que trabajó en un proyecto no puede cerrar sin anotar cómo quedó, o decir que no había nada para anotar.
- **Nada se comparte por las dudas.** Una nota nace adentro de un proyecto y pasa a la biblioteca compartida el día que un segundo proyecto la usa. [Por qué →](docs/guia.es.md#4-las-tres-capas-de-conocimiento-técnico)

Lo que mantiene el vault no viene incluido, porque depende de tu schema: los hooks, los chequeos, y las skills que registran tus correcciones y arman la nota de una reunión. La guía explica cómo funcionan.

## Tus datos son tuyos

- **No están en este repo.** Los datos del planner están ignorados por git, y tu vault va en un repo privado tuyo.
- **Son texto plano.** Se abren en cualquier editor, y ninguna empresa los puede discontinuar. El vault es Markdown con historial de git. El planner es Markdown y JSON en tu máquina, sin copia hasta que prendas el [sync con Google Drive](docs/SYNC.md), que es opcional.
- **Vos elegís qué se lee.** Los chats se leen sólo de una lista que escribís vos. El mail, si lo conectás, se lee entero desde la última vez.
- **La IA sí los lee.** Lo que el agente abre le llega al proveedor del modelo que uses, como cualquier conversación con él.

## Qué hay en este repo

| Carpeta | Qué es |
|---|---|
| `input/` | un lector por fuente, y la memoria de lo ya procesado |
| `.claude/` | las skills y los comandos |
| `viewer/` · `scripts/` | el visor web local, la limpieza semanal, el control de tareas |
| `docs/` · `templates/` | la guía, el schema, el manual del planner, las plantillas del vault |
| `examples/` | datos inventados para arrancar |

**Para ir más a fondo:** la guía explica todo el sistema carpeta por carpeta, con ejemplos resueltos y gente inventada. Leela [acá](docs/guia.es.md) o en [PDF](docs/guia.es.pdf). Está exportada de un vault en uso, así que tiene `[[wikilinks]]` entre notas.

---

Hecho y mantenido por [**Facu** (@FacuVCanale)](https://github.com/FacuVCanale). Publicado bajo [MIT](LICENSE): forkealo, robátelo, hacelo tuyo.

*Si esto te ayudó a armar un sistema que de verdad te queda, una ⭐ en el repo significa mucho.*
