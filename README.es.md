[English](README.md) · **Español**

# 🧠 The Second Brain System

**Lo que necesitás saber está desparramado entre reuniones, chats, mails, el calendario y tu cabeza. Este sistema soluciona eso.**

Un agente de IA junta lo nuevo de las fuentes que conectes, anota cada cosa una sola vez en archivos de texto que son tuyos, y te contesta mirando todo a la vez. Dejás de ser vos el que tiene que acordarse de dónde estaba cada cosa.

[Empezar](#empezar) · [Cómo funciona](#cómo-funciona) · [Qué recuerda](#qué-recuerda) · [Tus datos](#tus-datos-son-tuyos) · [Guía completa](docs/guia.es.md)

<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="docs/img/system.es.dark.mobile.svg">
  <source media="(max-width: 600px)" srcset="docs/img/system.es.light.mobile.svg">
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/system.es.dark.svg">
  <img src="docs/img/system.es.light.svg" width="100%" alt="Cuatro pedazos sueltos de información (una reunión, un WhatsApp, un mail y un evento del calendario) entran por /intake. El sistema anota tres como algo para saber, en la nota del proyecto Aurora, y uno como algo para hacer. Cuando le preguntan cómo viene todo, contesta: la demo de Aurora pasó al jueves, tu calendario todavía dice miércoles, antes de la demo le debés a Ana el presupuesto y Acme quiere el export en CSV.">
</picture>

<p align="center"><sub>Un ejemplo con gente inventada. Cada color muestra de dónde salió esa parte de la respuesta.</sub></p>

## El problema

La información ya la tenés. No la podés usar porque está en pedazos.

En el ejemplo de arriba, el cliente pidió un CSV en una reunión, movió la demo por chat, y vos le prometiste algo por mail. El calendario sigue con la fecha vieja. Ninguno de esos cuatro lugares sabe de los otros tres, así que lo único que los conecta sos vos: tu memoria, todos los días, para cada proyecto.

Una app de notas no lo arregla, porque es un quinto lugar que hay que mantener al día. Un asistente de IA solo, tampoco: si nada queda escrito, cada conversación arranca de cero.

## Cómo funciona

1. **Junta.** `/intake` lee lo nuevo de cada fuente desde la última vez: reuniones grabadas, WhatsApp, mail, calendario y lo que hayas anotado al pasar. La primera vez mira los últimos siete días.
2. **Separa.** Cada cosa es *para saber*, *para hacer* o nada. Una decisión va a la nota de su proyecto. Algo que prometiste se vuelve una tarea. La charla se descarta.
3. **Conecta.** Hay una nota por persona, empresa, proyecto y reunión, enlazadas entre sí. Si el mismo dato llega por tres lados, se escribe una vez. Si dos fuentes se contradicen, la nota lo dice, y si no está claro cuál vale, te pregunta.
4. **Contesta.** Preguntás, y la respuesta ya viene cruzada: `/overview` para cómo viene todo, `/plan-today` para qué hacer hoy, `/review-week` para cómo te fue.

Algo se marca como leído recién cuando quedó escrito, así que si se corta a la mitad no se pierde nada. Y tiene la instrucción de no contestarle a nadie ni mandar nada.

Este repo trae todo eso: la entrada, un vault para arrancar, el planner y las respuestas. Lo que decidís vos es el [schema](docs/schema.es.md), o sea, qué tipos de nota hay y con qué campos, porque depende de cómo trabajás.

## Empezar

Hace falta [Claude Code](https://www.anthropic.com/claude-code), Node 18 o más y Python 3.9 o más.

Claude Code es el agente: el programa que lee y escribe tus archivos. El modelo con el que piensa puede ser uno de dos, y los comandos, las skills y tus archivos son los mismos con cualquiera:

- **Un modelo en tu propia máquina. Es el que recomiendo.** Va a leer tus reuniones, tus chats y tus notas, y así no le llegan a ninguna empresa de IA. Las copias, si las prendés, van a tu GitHub y a tu Google Drive. No pide cuenta, no tiene costo mensual y el modelo anda con internet apagado. Es más lento y se equivoca más que Claude, y pide memoria: debería alcanzar con una Mac de 32 GB o una placa de video de 24 GB.
- **Claude**, con un plan pago. Es más capaz, y además puede leer tu calendario y tu mail, con sus conectores. Lo que lee va a Anthropic.

```bash
git clone https://github.com/FacuVCanale/second-brain-system.git
cd second-brain-system
```

Clonalo en una carpeta que tenga sólo repos: la limpieza semanal, que es opcional, puede leer todo lo que esté al lado.

| Con un modelo en tu máquina | Con Claude |
|---|---|
| prendés el modelo y después `scripts/local.sh` | `claude` |

Qué modelo usar, cómo prenderlo y qué esperar: **[qué modelo lo mueve](docs/setup.es.md#qué-modelo-lo-mueve)**.

**Adentro de Claude Code, corré `/onboarding`.** Mira qué tenés instalado, arma con vos lo que falta y te pregunta por tus proyectos y tus horarios. Podés quedarte sólo con el planner, sumarle el vault o conectar todas las fuentes. Antes de tocar algo de tu máquina, te lo muestra.

Todo lo que instala, para qué sirve cada cosa y cómo hacerlo a mano está en la **[instalación completa](docs/setup.es.md)**. Si ya lo tenías en español, o como `cc-life-planner`, [empezá por acá](docs/PLANNER.md#if-you-already-had-it) (en inglés).

Después, el día a día:

| Comando | Qué hace |
|---|---|
| `/intake` | procesa lo nuevo de todas tus fuentes |
| `/overview` | cómo viene todo |
| `/plan-today` | tu plan del día |
| `/capture <texto>` | guarda algo suelto como tarea |

`/plan-today` te abre el plan en el navegador. Para abrirlo en otro momento, corré `bash scripts/open-viewer.sh`, o entrá a `localhost:5173` si ya está andando. El paso a paso está en el [manual](docs/PLANNER.md), en inglés.

> [!NOTE]
> **El sistema está en inglés, y el agente te contesta en el idioma en que le escribís.** Hablale en español y listo. Tus datos también pueden estar en español: los scripts leen las dos formas, y en `vocabulary.json` podés sumar palabras de otro idioma. La instalación, la guía y el schema están también en español.
>
> **Las fechas usan la hora de Buenos Aires.** Si vivís en otra zona, pedile al agente que reemplace `America/Argentina/Buenos_Aires` y `-03:00` en todo el repo, y `3 * 3600 * 1000` en los `.js`. Los dos últimos son fijos: donde cambia la hora, quedan una hora corridos parte del año.

Cada fuente es opcional, y la que no tenés se saltea:

| Fuente | Qué necesita |
|---|---|
| Reuniones grabadas | la app [Yogurt](https://yogurt.so), en una Mac con Apple Silicon |
| WhatsApp | [`wacli`](https://github.com/openclaw/wacli) y una lista de los chats que puede leer |
| Calendario y mail | Claude como modelo, y sus conectores; el mail, también desde Chrome |
| Lo que anotás al pasar | nada |

Para sumar otra fuente, escribí un lector en `input/` y registralo en `input/intake.py`.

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
- **Lo que no puede fallar no depende de la memoria.** Las reglas críticas corren como hooks. Por ejemplo, si una sesión trabajó en un proyecto y no anotó cómo quedó, un hook la frena antes de cerrar y le dice qué nota falta.
- **Nada se comparte por las dudas.** Una nota nace adentro de un proyecto y pasa a la biblioteca compartida el día que un segundo proyecto la usa. [Por qué →](docs/guia.es.md#4-las-tres-capas-de-conocimiento-técnico)

Las skills, los hooks y los chequeos que hacen esto vienen en el repo, y `/onboarding` los conecta. Si no los querés en todas tus sesiones, se saltean o [se sacan](docs/setup.es.md#3-el-agente).

## Tus datos son tuyos

- **No están en este repo.** Los datos del planner están ignorados por git, y tu vault va en un repo privado tuyo.
- **Son texto plano.** Se abren en cualquier editor, y ninguna empresa los puede discontinuar. El vault es Markdown con historial de git. El planner es Markdown y JSON en tu máquina, sin copia hasta que prendas el [sync con Google Drive](docs/SYNC.md), que es opcional.
- **Vos elegís qué se lee.** Los chats se leen sólo de una lista que escribís vos. Del mail, si lo conectás, se revisa todo lo recibido y lo enviado desde la última vez. Con `setup.py agent`, el conector de Gmail no puede mandar ni borrar desde la terminal ni desde el editor.
- **La IA sí los lee, y vos elegís cuál.** Con un modelo en tu máquina, lo que el agente abre se queda ahí. Con Claude, va a Anthropic, como cualquier conversación con él.

## Qué hay en este repo

| Carpeta | Qué es |
|---|---|
| `input/` | un lector por fuente, y la memoria de lo ya procesado |
| `.claude/` | las skills y los comandos |
| `vault/` · `templates/` | el vault para arrancar y sus plantillas |
| `viewer/` · `scripts/` | el visor web local, el instalador, los hooks, la limpieza semanal |
| `docs/` | la instalación, la guía, el schema, el manual del planner |
| `examples/` | datos inventados para arrancar |

**Para ir más a fondo:** la guía explica todo el sistema carpeta por carpeta, con ejemplos resueltos y gente inventada. Leela [acá](docs/guia.es.md) o en [PDF](docs/guia.es.pdf). Está exportada de un vault en uso, así que tiene `[[wikilinks]]` entre notas.

---

Hecho y mantenido por [**Facu** (@FacuVCanale)](https://github.com/FacuVCanale). Publicado bajo [MIT](LICENSE): forkealo, robátelo, hacelo tuyo.

*Si esto te ayudó a armar un sistema que de verdad te queda, una ⭐ en el repo significa mucho.*
