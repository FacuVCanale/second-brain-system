---
type: meta
summary: "Guía genérica de cómo está armado este second brain: filosofía, schema, capas de conocimiento, carpeta por carpeta, red de relaciones entre entidades, captura, integración con Claude y con el planner, backup y flujos de punta a punta. Sin datos reales del vault."
tags: [meta, guia, documentacion]
---

# 🧠 Guía del Second Brain

> Documentación viva de **cómo está armado** este vault: por qué existe, qué guarda cada parte, cómo se conecta con Claude Code y con el planner, y cómo se mantiene. El **contrato técnico** (schema) vive aparte en [[taxonomy]]; esta guía lo explica y lo contextualiza.
>
> Para **instalarlo**, con un vault de arranque ya armado, está la [instalación completa](https://github.com/FacuVCanale/second-brain-system/blob/main/docs/setup.es.md). Esta guía es para entenderlo y adaptarlo.
>
> Es una guía **del sistema**, no de su contenido. Todos los ejemplos usan un **elenco inventado** (nada real del vault), consistente de punta a punta: personas *Ana Pérez* y *Beto Díaz*; empresas *Acme Corp* y *Globex*; proyecto-programa *Aurora* (módulos *Backend* / *Data* / *App*) y proyecto simple *Faro*; modelos *orion* y *rotor*; dataset *atlas*.
>
> El sistema está en inglés: los comandos, las skills, las carpetas, los títulos de sección y los valores van acá con ese nombre. El agente te contesta en el idioma en que le escribís, y tus notas pueden estar en español: los scripts encuentran los títulos de sección y los estados por el nombre, en inglés o en español, y otras palabras se suman en `vocabulary.json`, en el repo del sistema.

---

## Índice

1. [Filosofía: por qué existe y qué modelo sigue](#1-filosofía-por-qué-existe-y-qué-modelo-sigue)
2. [Vista de pájaro: arquitectura y árbol de directorios](#2-vista-de-pájaro)
3. [El contrato (schema): `taxonomy.md`](#3-el-contrato-schema-taxonomymd)
4. [Las tres capas de conocimiento técnico](#4-las-tres-capas-de-conocimiento-técnico)
5. [Recorrido carpeta por carpeta](#5-recorrido-carpeta-por-carpeta)
6. [El grafo: la red de relaciones entre entidades](#6-el-grafo-la-red-de-relaciones-entre-entidades)
7. [Obsidian: plugins y para qué sirve cada uno](#7-obsidian-plugins-y-para-qué-sirve-cada-uno)
8. [Capa de captura: del Inbox a la entidad](#8-capa-de-captura-del-inbox-a-la-entidad)
9. [Integración con Claude Code (MCP + skill + Conventions)](#9-integración-con-claude-code)
10. [Integración con el planner](#10-integración-con-el-planner)
11. [Backup y sincronización](#11-backup-y-sincronización)
12. [Flujos de punta a punta (walkthroughs)](#12-flujos-de-punta-a-punta)
13. [Reglas de oro y qué NO hacer](#13-reglas-de-oro-y-qué-no-hacer)
14. [Mantenimiento e higiene del vault](#14-mantenimiento-e-higiene-del-vault)
15. [Glosario rápido](#15-glosario-rápido)

---

## 1. Filosofía: por qué existe y qué modelo sigue

El second brain es el **hub único de conocimiento**. Es Markdown plano dentro de un vault de Obsidian, versionado en git → un repo privado de GitHub. Lo leen y escriben **dos clientes**: el humano (desde Obsidian) y Claude Code (vía un servidor MCP). No es un cajón de notas: es una **base de datos de grafo** hecha de archivos de texto, con un schema explícito.

La idea central es separar **dos naturalezas de información** que casi todos los sistemas mezclan y por eso se pudren:

| | **Vault (conocimiento)** | **Planner (operación)** |
|---|---|---|
| Guarda | lo **durable y conectado** | lo **operacional** |
| Pregunta que responde | *¿qué sé? ¿a quién/qué conozco?* | *¿qué hago hoy?* |
| Ejemplos | personas, empresas, decisiones, lecciones, estado de proyectos | tasks del día, planes, logs, reviews |
| Persistencia | git (historial completo) | Google Drive (`rclone bisync`) |
| Ritmo | cambia lento, se acumula | cambia cada día, se archiva |

> **Regla de oro del sistema:** *organizá por entidad, dejá que los links (el grafo) hagan el trabajo, y empezá simple.* No inventes estructura antes de necesitarla.

El modelo es **hub + adaptadores**: el vault es el centro y se conecta con el mundo por dos puentes.

- **Entrada (captura):** lo que pasa en el día (reuniones transcriptas, avances del planner, chats) cae crudo en `Inbox/`; una skill lo **destila** a entidades del grafo.
- **Salida (extracción):** un script (`vault-extractor.js`) lee el estado de los proyectos para que el planner y otras apps **planifiquen mejor** sin duplicar la información.

```mermaid
flowchart TB
    subgraph CAP["① Captura (crudo, efímero)"]
      G["Reuniones / charlas (transcriptor)"]
      W["Chats exportados"]
      Pv["Avances del planner"]
    end
    CAP --> INBOX[("Inbox/")]
    INBOX -->|skill /process-inbox| VAULT

    subgraph VAULT["② Vault: conocimiento DURABLE"]
      direction TB
      ENT["People · Companies · Projects · Meetings"]
      KNO["Library · Notes · Brain (Conventions/Decisions/Lessons/Stack)"]
      NAV["MOCs · Home · _meta/taxonomy"]
    end

    VAULT -->|vault-extractor.js LEE estado| PLAN["③ Planner: OPERACIÓN"]
    PLAN -->|sus skills ESCRIBEN avance y cierre| VAULT

    VAULT <-->|MCP: read/write/search| CLAUDE["Claude Code"]
    VAULT -.->|"se abre la que aplica"| CONV["Brain/Conventions<br/>(listadas en CLAUDE.md)"]
    CONV --> CLAUDE
```

---

## 2. Vista de pájaro

Estructura **por tipo de entidad** (no por proyecto ni por fecha). Cada carpeta de primer nivel es una clase de cosa; los proyectos grandes se sub-estructuran por módulo adentro de `Projects/`.

```text
~/second-brain/
├── Home.md                  ← punto de entrada (índice con vistas Dataview)
├── README.md                ← el modelo en 1 pantalla
│
├── _meta/                   ← el "esquema" del vault
│   ├── taxonomy.md          ← CONTRATO: tipos, frontmatter, vocabulario cerrado
│   ├── guide-second-brain.md ← (este documento)
│   ├── scripts/             ← chequeos del vault (links rotos, forma de las convenciones)
│   └── Attachments/         ← imágenes/archivos embebidos
│
├── People/                  ← 1 nota por persona (global a todos los contextos)
├── Companies/               ← empresas e instituciones
├── Projects/                ← proyectos/áreas con estado (entrada del planner)
│   ├── <Proyecto-programa>/ ← proyecto grande: hub + carpeta por módulo
│   │   ├── <proyecto>.md     ← hub (type: project raíz)
│   │   ├── <Módulo-A>/  <Módulo-B>/  …   ← un módulo por carpeta (PascalCase)
│   │   └── Reference/        ← conocimiento de dominio mono-proyecto (Models/Papers/…)
│   └── <Proyecto-simple>/    ← proyecto chico: la carpeta con una sola nota
│
├── Meetings/                ← reuniones, TPs, charlas (destino de la captura)
├── Library/                 ← conocimiento REUTILIZABLE agnóstico de proyecto
│   ├── Models/  Papers/  Datasets/  Concepts/   (+ _index cuando crecen)
├── Notes/                   ← notas sueltas (clases, ideas que aún no son entidad)
│
├── Brain/                   ← conocimiento técnico PERSONAL (cómo construye el humano)
│   ├── Conventions/         ← reglas vigentes; cada sesión abre la que aplica (workflow/testing/stack/ml)
│   ├── Decisions/           ← ADRs (decisiones de arquitectura, inmutables)
│   ├── Lessons/             ← postmortems (qué pasó → por qué → regla)
│   └── Stack/               ← una nota por tecnología (cargadas on-demand)
│
├── MOCs/                    ← Maps of Content: por contexto (Work · Study · Life) y por tema (Trips)
├── Inbox/                   ← captura CRUDA → se procesa y se vacía
│   └── <fuente>/            ← una sub-carpeta por fuente de captura
├── Archive/                 ← crudo ya procesado (no se borra la fuente)
├── Finances/                ← carpeta de dominio propio (ej. informes periódicos)
├── Templates/               ← plantillas Templater (person, company, project, trip, adr, lesson, meeting, note)
│
├── life-planner →  ~/code/<planner>    (SYMLINK, gitignored)
├── .obsidian/               ← config de Obsidian + plugins (parte gitignoreada)
└── .gitignore
```

**Tres ideas para leer este árbol:**

1. **Las entidades del grafo** (`People`, `Companies`, `Projects`, `Meetings`) son los "sustantivos".
2. **El conocimiento** se reparte en tres niveles de reuso (`Library` global, `Reference` mono-proyecto, y el cuaderno dentro de cada módulo) + lo personal en `Brain`.
3. **La navegación** la dan `Home`, los `MOCs` y los wikilinks; nada se organiza "a mano" en carpetas profundas: el grafo hace el trabajo.

---

## 3. El contrato (schema): `taxonomy.md`

`_meta/taxonomy.md` es **el archivo más importante del vault**. Define el vocabulario y las reglas que tanto el humano como cualquier skill que escriba (Claude incluido) deben respetar. Claude lo lee *antes* de crear o editar una nota. Pensalo como el `schema.sql` del sistema.

### 3.1 Las reglas de oro del schema

1. **Una entidad = una nota.** Antes de crear, buscar por título + `aliases`. Si existe → **merge, no dupliques.** (Evita terminar con «Ana Pérez», «ana perez» y «A. Pérez» como tres personas distintas.)
2. **`summary` obligatorio** en toda nota (1-2 frases). Es lo que permite **previsualizar sin abrir el archivo** → controla directamente el costo de contexto del agente. Sin `summary` el agente tiene que leer la nota entera para saber si le sirve.
3. **Ante contradicción entre fuentes, marcala explícita** dentro de la nota. No sobrescribas en silencio.
4. **Relaciones por wikilink en el frontmatter** (`company: "[[Acme Corp]]"`). Las vistas (tablas, listas) se derivan de backlinks + Dataview, no se editan a mano.
5. **El Inbox es crudo:** se procesa y se vacía. No se borra la fuente hasta promover su contenido.
6. **Tres capas de conocimiento** con un árbol de decisión explícito (ver §4).
7. **Una nota se justifica por lo que guarda, no por lo que apunta.** No hay notas-pasillo (ver §4.1).

### 3.2 Tipos de nota (`type`)

Vocabulario **cerrado** de tipos: `person` · `company` · `project` · `meeting` · `note` · `model` · `concept` · `adr` · `lesson` · `resource` · `moc` · `meta`.

### 3.3 Vocabulario cerrado (enums)

No se inventan valores fuera de estas listas. Así las vistas Dataview son consistentes:

- **`status`**: `active` · `dormant` · `closed` · `archived` (en un ADR: `proposed` · `accepted` · `superseded`)
- **`context`**: `work` · `study` · `life` (puede ser lista si una entidad cruza contextos)
- **`company.relationship`**: `client` · `partner` · `competitor` · `institution` · `vendor` · `infra` · `prospect`
- **`person.roles`**: `client` · `colleague` · `stakeholder` · `integrator` · `employee` · `professor` · `classmate` · `investor` · `contact`
- **`meeting.kind`**: `work-meeting` · `group-project` · `talk-event` · `class` · `personal-idea`

### 3.4 Frontmatter por tipo (resumen)

Cada tipo tiene un frontmatter canónico (el detalle exacto está en [[taxonomy]] y en los `Templates/`). Fijate cómo los campos `company` / `people` / `projects` / `companies` son los que **tejen la red de relaciones** entre entidades (ver §6):

| Tipo | Campos clave del frontmatter | Secciones fijas del cuerpo |
|---|---|---|
| **person** | `aliases[]`, `company "[[ ]]"`, `roles[]`, `projects[]`, `context[]`, `org`, `email`, `last-contact`, `summary` | `## Notes`, `## Interactions` (Dataview) |
| **company** | `aliases[]`, `website`, `industry`, `relationship[]`, `people[]`, `projects[]`, `context[]`, `status`, `summary` | `## Context`, `## People`, `## Projects` (Dataview) |
| **project** | `status`, `context`, `module` (slug del planner), `repos[]`, `people[]`, `companies[]`, `decisions[]`, `summary` | `## Current state` · `## Closing` · `## Learnings` · `## Knowledge (Brain)` · `## Active tasks` |
| **meeting** | `kind`, `date`, `people[]`, `project "[[ ]]"`, `company "[[ ]]"`, `context`, `summary` | `## TL;DR` · `## Decisions` · `## Action items` · `## Notes` · `## Connections` |
| **adr** | `id`, `status`, `date`, `project "[[ ]]"`, `supersedes`, `superseded-by`, `summary` | `## Context` · `## Decision` ("We will…") · `## Alternatives` · `## Consequences` |
| **note** | `context`, `source`, `summary` | libre + `## Connections` |
| **lesson** | `date`, `rule`, `area`, `summary` | qué pasó → por qué → regla |
| **model** | `family`, `learning`, `aliases[]`, `ref`, `domain`, `summary` | qué es + cómo lo uso + dónde |
| **concept** | `domain`, `aliases[]`, `ref`, `summary` | libre |
| **resource** | `kind(paper\|dataset\|snippet\|link)`, `url`, `topic`, `domain`, `summary` | libre |

### 3.5 Naming de archivos (clave para que nada se rompa)

- **Personas y empresas**: **título legible** → `Ana Pérez.md`, `Acme Corp.md`.
- **Proyectos y módulos**: **kebab**, igual al `module` → `aurora.md`, `aurora-data.md`. `[[Aurora]]` resuelve igual: Obsidian no distingue mayúsculas.
- **Time-based** (meeting, captura): **prefijo ISO** → `2026-02-10 - aurora-kickoff.md`.
- **ADR / conceptos sueltos**: **kebab-case** → `Brain/Decisions/0001-export-format.md`.
- **Library y Reference** (model/paper/dataset/concept): **kebab por nombre canónico, sin prefijo** → `Library/Models/orion.md`. El prefijo de módulo (`<mod>-*`, ej. `data-*`) se reserva para el **cuaderno**.

> ⚠️ **`module` slug = basename del archivo.** El extractor del planner identifica la nota-proyecto por su nombre de archivo, no por su carpeta. Por eso **mover una nota a una subcarpeta es seguro** (los wikilinks en Obsidian resuelven por nombre, no por ruta), pero **renombrar el archivo NO**: rompe los `[[wikilinks]]` y el vínculo `module ↔ repo ↔ milestone` del planner.

---

## 4. Las tres capas de conocimiento técnico

Esta es la regla más sutil del vault (regla 6 de [[taxonomy]]) y la que evita que la `Library/` se convierta en un basurero. Antes de escribir conocimiento, se hacen **dos preguntas separadas**:

- **(a) Naturaleza:** ¿la nota describe algo del mundo que existe *independientemente del proyecto* (*"qué es X"*), o es trabajo/estado/decisión propia (*"qué hicimos / cómo aplicamos X"*)?
- **(b) Reuso:** si es *"qué es X"*, ¿lo citaría **algún proyecto distinto del actual**, o **sólo éste**?

```mermaid
flowchart TD
    START([Voy a escribir<br/>conocimiento]) --> Q1{a: ¿Es trabajo propio<br/>o describe algo del mundo?}
    Q1 -->|trabajo propio:<br/>qué hicimos / cómo aplicamos| CUAD["📓 CUADERNO<br/>Projects/Proyecto/Módulo/<br/>con prefijo de módulo<br/>linkea a la referencia, no la copia"]
    Q1 -->|referencia: qué es X| Q2{b: ¿Lo cita otro proyecto<br/>además de éste?}
    Q2 -->|sólo este proyecto| REF["📂 REFERENCIA MONO-PROYECTO<br/>Projects/Proyecto/Reference/<br/>sin prefijo, tags por tema"]
    Q2 -->|2+ proyectos| LIB["📚 LIBRARY GLOBAL<br/>Library/Models · Papers · Datasets · Concepts<br/>sin prefijo, agnóstica"]
    REF -.->|REGLA DE PROMOCIÓN:<br/>el día que un 2º proyecto la cita, se MUEVE| LIB
```

**Cómo se ve en la práctica:**

- **Cuaderno** → `Projects/Aurora/Data/data-notes.md` (config, números y estado del trabajo propio en Aurora).
- **Referencia mono-proyecto** → `Projects/Aurora/Reference/Models/rotor.md` (qué es *rotor*; hoy lo usa sólo Aurora).
- **Library global** → `Library/Models/orion.md` (qué es *orion*; lo citan Aurora *y* Faro → ya se promovió).

> **El error a evitar:** meter algo en `Library/` sólo porque "existe en el mundo". Si todavía lo usa un solo proyecto, va a `Reference/`. La regla de promoción es la misma que `Lessons → Conventions`: **nace local y se promueve cuando el reuso se materializa**, no antes. No adivines el futuro.

La carpeta `Reference/` de un proyecto-programa **espeja la estructura de `Library/`** (`Models/`, `Papers/`, `Datasets/`, `Concepts/`) para que promover una nota sea literalmente un `mv` sin reorganizar nada.

### 4.1 Cuando el detalle vive en un repo

Parte del conocimiento técnico tiene un lugar mejor que el vault: el repo del código. Cómo se calcula algo, con qué parámetros y con qué comando se versiona al lado del código que lo hace. El vault se queda con lo que el repo no dice: **el porqué, el número vigente y qué se puede afirmar con él**.

La nota que cedió su detalle lo dice siempre igual, para que nadie la lea como si estuviera completa:

```yaml
repo: aurora-backend
repo-docs:
  - docs/EXPORT.md
```

```markdown
> **El detalle técnico vive en el repo.** Formato, campos y comando: `aurora-backend/docs/EXPORT.md`.
> Esta nota guarda por qué se eligió y qué se le prometió al cliente.
```

El archivo del repo lleva la línea inversa hacia la nota. Y si al ceder el detalle la nota se queda **sin nada propio**, no se convierte en un puntero: se pliega a una línea en el hub del módulo y el archivo se borra. La pregunta que decide es *"¿alguien abriría este archivo dos veces?"*.

---

## 5. Recorrido carpeta por carpeta

### 5.1 `People/`: personas (una nota global por persona)

Una nota por persona, **única aunque cruce contextos** (un cliente que también es amigo es una sola nota con `context: [work, life]`). El nombre del archivo es el nombre legible.

Frontmatter típico (ejemplo inventado, *Ana Pérez*):

```yaml
type: person
aliases: ["Ana P.", "ana perez"]
company: "[[Acme Corp]]"          # ← relación persona → empresa
roles: [client, stakeholder]
projects: ["[[Aurora]]"]           # ← relación persona → proyecto
context: [work]
org: "Acme Corp, área de Datos"
last-contact: 2026-02-10
summary: "Sponsor de Aurora en Acme Corp; define requisitos y aprueba entregables."
tags: [person]
```

El cuerpo no es un volcado de datos: es **por qué importa esa persona** y el contexto que el agente necesita para retomar la relación sin re-investigar (qué se habló, qué se le debe, qué decidió). En la nota de *Ana*, por ejemplo, irían sus pedidos abiertos, qué aprobó y qué quedó pendiente con ella.

La sección `## Interactions` es una **vista Dataview automática** que lista cada `meeting` donde la persona aparece en `people[]`. No se mantiene a mano.

### 5.2 `Companies/`: empresas e instituciones

Empresas, clientes, competidores, instituciones. Frontmatter con `relationship[]` (del vocabulario cerrado), `people[]` y `projects[]` por wikilink. El cuerpo funciona como **memoria viva** de la relación (estado del deal, presupuesto, players, próximos pasos) que sobrevive entre reuniones.

Ejemplo inventado (*Acme Corp*), mostrando la **vuelta** de los links de Ana y Aurora:

```yaml
type: company
relationship: [client]
people: ["[[Ana Pérez]]", "[[Beto Díaz]]"]   # ← empresa → personas
projects: ["[[Aurora]]"]                       # ← empresa → proyectos
context: [work]
status: active
summary: "Cliente ancla de Aurora; sponsor del lado de Datos."
tags: [company]
```

Las secciones `## People` y `## Projects` son Dataview: listan automáticamente toda persona cuyo `company` apunta a *Acme Corp*, y todo proyecto que la tenga en `companies[]`.

### 5.3 `Projects/`: proyectos/áreas con estado (¡la entrada del planner!)

Es la carpeta más rica y la **única donde el planner escribe**. Una nota-proyecto conecta el trabajo con **las personas y empresas involucradas** (campos `people[]`, ej. *Ana Pérez*, y `companies[]`, ej. *Acme Corp*), con **sus decisiones** (`decisions[]` → ADRs) y con **el conocimiento técnico** (`## Knowledge (Brain)`). Dos formas:

**(a) Proyecto simple** → su carpeta con una sola nota: `Projects/Faro/faro.md`.

**(b) Proyecto-programa** (varios módulos, ej. *Aurora*) → se sub-estructura:

```text
Projects/Aurora/
├── aurora.md                 ← el HUB (type: project raíz; lista módulos, gente, empresas)
├── Data/
│   ├── aurora-data.md        ← nota-módulo (type: project, module: aurora-data)
│   ├── data-notes.md         ← cuaderno (prefijo de módulo): config, decisiones del trabajo
│   ├── data-experiments.md   ← cuaderno: comparativa con números
│   └── data-log.md           ← cuaderno: problemas, soluciones, estado
├── Backend/ · App/           ← un módulo por carpeta (PascalCase)
└── Reference/                ← conocimiento de dominio mono-proyecto (Models/Papers/Datasets/…)
```

Las **secciones fijas** de toda nota-proyecto son el contrato con el planner:

- **`## Current state`**: snapshot vivo, sin fechas. Lo escribe **la sesión que hizo el trabajo, en el turno en que algo cambia** (un merge, una decisión, la respuesta de un tercero); el `logger` del planner también. Ver §9.4.
- **`## Closing`**: checklist del mínimo funcional para cerrar. El planner lo lee para priorizar hacia el cierre y no hacia features (anti scope-creep). **No inflar con cosas fuera del mínimo.**
- **`## Learnings`**: append, sólo señal alta. Se promueven a `Brain/Lessons` o a un ADR.
- **`## Knowledge (Brain)`**: links *one-way* a `Brain/` y a la `Library/`.
- **`## Active tasks`**: vista derivada de los milestones del planner que apuntan a esta nota. **No editar a mano.**

> El `module:` del frontmatter es el **pegamento** entre el vault y el planner: vincula `milestone ↔ nota-proyecto ↔ repo`. Ver §10.

### 5.4 `Meetings/`: reuniones, TPs, charlas (destino de la captura)

Una nota por interacción, nombre con prefijo ISO (ej. `2026-02-10 - aurora-kickoff.md`). Es el **destino principal de las capturas procesadas**. Estructura: `## TL;DR`, `## Decisions`, `## Action items` (checkboxes), `## Notes`, `## Connections`. El frontmatter linkea a `people[]`, `project` y `company`, así que la reunión aparece automáticamente en la vista `## Interactions` de cada persona y en el grafo del proyecto. Una reunión es el nodo que **conecta de un saque** a las personas, la empresa y el proyecto.

### 5.5 `Library/`: conocimiento reutilizable agnóstico de proyecto

Lo que **existe independientemente de un proyecto** y más de uno puede citar. Cuatro sub-carpetas:

- **`Models/`**: modelos/arquitecturas/algoritmos. Clasificados por `family` (classic-ml / deep-nn / process-based / hybrid) × `learning` (supervised / self-supervised / …). Cada nota: *qué es + cómo lo prefiero usar + dónde lo uso*. La config y resultados concretos viven en el cuaderno del proyecto, **no acá**.
- **`Papers/`**: papers (`kind: paper`, con `domain`).
- **`Datasets/`**: fuentes de datos (`kind: dataset`); el `_index` trae una tabla "qué es / cuándo / gotcha".
- **`Concepts/`**: conceptos de dominio reutilizables.

Cuando una sub-carpeta junta varias notas, suma un `_index.md` (un MOC). No es decorativo: combina una **tabla curada a mano** (para decidir sin abrir cada nota) con una **vista Dataview** que se llena sola.

### 5.6 `Notes/`: notas sueltas

Conocimiento atómico que todavía **no es una entidad de biblioteca**: una clase, una charla, una idea. Si una nota suelta madura y la empieza a citar un proyecto, se promueve a `Library/` o a una `Reference/`.

### 5.7 `Brain/`: conocimiento técnico personal

Cómo construye el humano, separado en cuatro:

- **`Conventions/`**: las reglas de trabajo vigentes (`workflow.md`, `testing.md`, `stack.md`, `ml.md`…). **No se cargan solas**: `~/.claude/CLAUDE.md` las lista con una línea cada una y la sesión **abre la que aplica antes de actuar**. Cada regla ocupa 1 a 3 líneas, con su porqué y el link a la lección; los casos y las fechas van en `Lessons/`. Un script con tope de tamaño lo vigila (§14).
- **`Decisions/`**: ADRs (Architecture Decision Records). Prospectivos e **inmutables**: documentan *por qué* se eligió algo. Si la decisión cambia, se crea **otro** ADR con `supersedes`, y en el viejo sólo se marca `superseded-by`; el resto no se toca.
- **`Lessons/`**: postmortems retrospectivos (**qué pasó → por qué → la regla**). Cuando una lección se vuelve recurrente, se **promueve** a `Conventions/`.
- **`Stack/`**: una nota por tecnología (cargadas on-demand cuando se trabaja con esa tecnología).

> **ADR ≠ Lesson:** el ADR es prospectivo ("vamos a hacer X porque…"), la Lesson es retrospectiva ("aprendimos Y cuando algo salió mal"). La Lesson se *linkea* al ADR, no lo reemplaza.

### 5.8 `MOCs/`: Maps of Content

Tres mapas por **contexto de vida**: [[Work]], [[Study]], [[Life]]. Cada uno es casi puro Dataview: lista los proyectos, empresas y personas de ese contexto. Son la "portada" de cada área.

Además hay **mapas por tema**, que indexan por **tag** porque el tema cruza contextos. El primero es `Trips`: un viaje puede ser de vida o de estudio, y conviene verlos juntos. Un viaje no es un tipo nuevo: es un `type: project` con el tag `trip` y los campos `start` / `end`. El MOC separa próximos de hechos comparando `end` con hoy, y junta en una sola lista las reservas sin tildar de todos los `## Closing`. Así se suma un tema sin tocar el vocabulario cerrado. Cuando un dominio crece mucho y es separable (p. ej. material académico de toda una carrera), conviene moverlo a un **vault aparte** y dejar acá sólo lo *en curso* (ver §11).

### 5.9 `Inbox/`, `Archive/`, `Finances/`, `Templates/`, `_meta/`

- **`Inbox/`**: captura cruda, una sub-carpeta por fuente (`Inbox/<fuente>/`). Se procesa y **se vacía**.
- **`Archive/`**: el crudo ya procesado (no se borra la fuente original; se mueve acá).
- **`Finances/`**: carpeta de dominio propio con informes periódicos (ej. trimestrales). Vive en el vault por ser conocimiento durable; es un ejemplo de **carpeta de dominio** fuera de las entidades del grafo.
- **`Templates/`**: plantillas Templater (`person`, `company`, `project`, `trip`, `adr`, `lesson`, `meeting`, `note`). Arrancan la nota con el frontmatter correcto y las secciones fijas.
- **`_meta/`**: el schema ([[taxonomy]]), esta guía, los scripts de chequeo y `Attachments/`.

---

## 6. El grafo: la red de relaciones entre entidades

El vault **no se navega por carpetas**, se navega por el grafo. Tres mecanismos:

1. **Wikilinks en el frontmatter** (`company: "[[Acme Corp]]"`, `people: ["[[Ana Pérez]]"]`). Crean aristas **tipadas** entre entidades. En Obsidian resuelven por **nombre de archivo**, no por ruta → por eso mover archivos entre carpetas es seguro.
2. **Dataview**: consultas tipo SQL embebidas en las notas que producen tablas/listas vivas (ej., en `Home`: *todos los proyectos activos por contexto*). Las vistas nunca se editan a mano; se derivan del frontmatter.
3. **MOCs + backlinks**: los `MOCs/` y `Home` son los puntos de entrada curados; los **backlinks** de Obsidian dan la navegación inversa gratis (quién apunta a esta nota).

### La red de relaciones (lo importante)

Las entidades se referencian **en ambos sentidos**: un Proyecto lista sus personas y empresas; esas personas listan su empresa y sus proyectos; esa empresa lista sus personas y proyectos. Es una **malla recíproca**, no un árbol. Una Reunión, además, toca las tres a la vez. Líneas llenas = link guardado en el frontmatter; líneas punteadas = una vista derivada por Dataview o un link escrito en el cuerpo de la nota.

El ejemplo: *Ana Pérez* trabaja en *Acme Corp*, ambas conectadas al proyecto *Aurora*; la reunión *aurora-kickoff* las toca a las tres; *Aurora* apunta a su decisión y a su conocimiento técnico.

```mermaid
flowchart TB
    AN["Ana Pérez (person)"] <-->|"company ↔ people"| AC["Acme Corp (company)"]
    AN <-->|"projects ↔ people"| AU["Aurora (project)"]
    AC <-->|"projects ↔ companies"| AU
    MTG["Reunión: aurora-kickoff"] -->|people| AN
    MTG -->|company| AC
    MTG -->|project| AU
    AU -->|decisions| AD["ADR 0001 export-format"]
    AU -.->|"Knowledge (Brain)"| BR["orion · rotor · Brain"]
    AU -.->|context| MO["MOC Work"]
    classDef ent fill:#eef,stroke:#88a;
    class AN,AC,AU,MTG ent;
```

**Cómo se lee (con el ejemplo):**

- **Ana ↔ Acme Corp:** *Ana* declara su `company: "[[Acme Corp]]"`; *Acme Corp* la lista en `people[]` (y su sección `## People` la muestra automáticamente).
- **Ana ↔ Aurora:** *Ana* declara `projects: ["[[Aurora]]"]`; *Aurora* la lista en `people[]`.
- **Acme Corp ↔ Aurora:** *Acme Corp* declara `projects: ["[[Aurora]]"]`; *Aurora* la lista en `companies[]` (y su sección `## Projects` la muestra sola).
- **Reunión → todo:** *aurora-kickoff* linkea a *Ana*, *Acme Corp* y *Aurora* a la vez, y aparece en la vista `## Interactions` de *Ana* y en los backlinks de los otros dos, sin tocar nada a mano.
- **Proyecto → conocimiento:** *Aurora* apunta a su decisión (ADR 0001) y a sus notas técnicas (*orion*, *rotor*, `Brain/`), y a su MOC de contexto (*Work*).

> Resultado: tirás de cualquier nodo y traés todo el contexto pegado. Por eso "una entidad = una nota" y "relaciones por wikilink" son las dos reglas que sostienen el sistema.

---

## 7. Obsidian: plugins y para qué sirve cada uno

El vault usa estos community plugins. Se instalan desde Obsidian (Settings → Community plugins):

| Plugin | Para qué | Config relevante |
|---|---|---|
| **dataview** | Vistas vivas (tablas/listas) desde el frontmatter. El motor de `Home`, MOCs e `_index`. | — |
| **templater-obsidian** | Plantillas con lógica (fecha automática, título del archivo). | carpeta `Templates/` |
| **obsidian-tasks-plugin** | Query y manejo de checkboxes `- [ ]` a través del vault (action items, cierres). | — |
| **calendar** + **periodic-notes** | Vista de calendario. Las daily notes casi no se usan: el día a día vive en el planner. | — |
| **obsidian-git** | **Backup automático**: commit + push a GitHub. | `autoSaveInterval: 10`, `autoPushInterval: 10`, `autoPullOnBoot: true`, `pullBeforePush: true` |

> **obsidian-git** es la red de seguridad, no el mecanismo principal: sólo corre **con Obsidian abierto**. El agente commitea y pushea lo que escribió al terminar cada tramo (§11). El plugin, cada **10 minutos**, hace `commit` + `push` con mensaje `vault backup: {{date}}`, y hace `pull` al abrir Obsidian. Por eso en el historial aparecen commits "vault backup: …" entre los del agente. El estado de UI (`workspace.json`, `cache`) está gitignoreado para no ensuciar la sincronización entre dispositivos.

---

## 8. Capa de captura: del Inbox a la entidad

El `Inbox/` es la bandeja de entrada cruda, con **una sub-carpeta por fuente de captura**. Típicamente:

- **`Inbox/<transcriptor>/`**: reuniones, TPs, charlas, clases y notas de voz transcriptas por una skill de captura (para Yogurt, `yogurt-os`, que viene en el repo). Cada captura llega ya clasificada con un `kind` (del vocabulario `meeting.kind`), con el transcript guardado al lado. **La nota se arma leyendo el transcript, nunca el resumen automático de la app**, que puede inventar una fecha o cambiar el dueño de una tarea; sirve para orientarse.
- **`Inbox/<chats>/`**: mensajería/chats exportados a Markdown.
- **`Inbox/planner/`**: avances que vienen del lado del planner.

**La puerta es una sola: `/intake`.** Junta lo nuevo de cada fuente desde la última vez (reuniones grabadas, los chats de una lista cerrada, calendario, mail, el `Inbox/` y el `## Unsorted` del planner) y manda cada cosa a su lugar: *para saber* va al vault, *para hacer* va al planner y el resto se marca como visto. Un chat no se copia entero: va sólo lo que cambia algo. La memoria de hasta dónde leyó está en `state/intake.json`, y avanza recién cuando lo leído quedó escrito.

Para lo que quedó crudo en `Inbox/`, el procesamiento lo hace la skill **`second-brain`** (comando `/process-inbox`). El flujo:

```mermaid
flowchart TD
    A["Captura cruda<br/>(transcriptor / chats / planner)"] --> B["Inbox/(fuente)/<br/>nota con kind"]
    B --> C{{"/process-inbox"}}
    C --> D["Leer crudo: menciones,<br/>wikilinks, nombres en el texto"]
    D --> E{"¿Participantes/entidades<br/>claros?"}
    E -->|no| BUS["Buscar: transcript,<br/>calendario, vault"]
    BUS -->|sigue faltando| ASK["PREGUNTAR al usuario<br/>(no inventar nombres)"]
    BUS -->|apareció| F
    ASK --> F
    E -->|sí| F["Por cada entidad mencionada"]
    F --> G{"search_notes<br/>(título + aliases)"}
    G -->|existe| H["patch_note /<br/>update_frontmatter: MERGE"]
    G -->|no existe| I["write_note con template"]
    H --> J["Crear la nota FINAL"]
    I --> J
    J --> K{"kind?"}
    K -->|reunión / grupo / charla| L["Meetings/AAAA-MM-DD - slug"]
    K -->|clase / idea| M["Notes/slug"]
    J --> N["Action items → planner:<br/>cerrar, actualizar o crear"]
    L --> O["Mover crudo a Archive/<br/>y vaciar Inbox"]
    M --> O
    N --> O
    O --> P["Commit + push, y mostrar<br/>qué se creó/actualizó"]
```

**Decisiones clave del procesamiento:**

- **Buscar antes de crear** (regla "una entidad = una nota"): siempre `search_notes` por título + `aliases` (con `searchFrontmatter: true`: por defecto no mira el frontmatter) y hacer **merge** si existe.
- **No inventar nombres:** si no está claro quién participó, se busca en el transcript, en el evento del calendario y en el vault. Recién si sigue faltando, se pregunta, diciendo lo que ya se encontró.
- **Los action items NO se escriben en el vault como tasks**: van al **planner**. Antes de crear se **concilia** con lo que ya hay: una reunión cierra, actualiza o frena tareas más seguido de lo que crea nuevas. Lo evidente se aplica y se cuenta en una línea; se pregunta sólo lo dudoso. Lo que tiene que hacer otro entra como *espera*, no como tarea propia.
- **El crudo se archiva, no se borra** (regla 5 del schema).

---

## 9. Integración con Claude Code

Claude no "ve" el vault por casualidad: hay cuatro mecanismos deliberados. Son los mismos con Claude y con [un modelo en tu máquina](https://github.com/FacuVCanale/second-brain-system/blob/main/docs/setup.es.md#qué-modelo-lo-mueve).

### 9.1 El MCP del vault

Un servidor MCP **expone el vault como herramientas**. Config (en `~/.claude.json`):

```json
"second-brain": {
  "type": "stdio",
  "command": "npx",
  "args": ["-y", "@bitbonsai/mcpvault@latest", "/ruta/absoluta/second-brain"],
  "env": {}
}
```

Herramientas que expone (las que empiezan con `mcp__second-brain__`):

| Categoría | Herramientas |
|---|---|
| Lectura | `read_note`, `read_multiple_notes`, `read_note_lines`, `get_note_outline`, `get_frontmatter`, `get_notes_info`, `get_vault_stats` |
| Escritura | `write_note` (modos: overwrite / append / prepend), `patch_note`, `update_frontmatter` |
| Mover | `move_note`, `move_file` |
| Búsqueda | `search_notes` (ranking BM25) |
| Listar | `list_directory`, `list_all_tags` |
| Tags / borrado | `manage_tags`, `delete_note` (pide confirmación) |
| Links | `wiki_link` |

El patrón barato de lectura es **`search_notes` → previsualizar `summary` (`get_frontmatter`) → `read_note`** sólo si hace falta el cuerpo completo. Por eso el `summary` obligatorio importa tanto.

### 9.2 La skill `second-brain`

La skill (viene en `.claude/skills/second-brain/` del repo y se enlaza en `~/.claude/skills/`) le enseña a Claude **cómo** mantener el vault: leer [[taxonomy]] antes de escribir, buscar antes de crear, usar wikilinks en el frontmatter, procesar el Inbox (`/process-inbox`), respetar la frontera con el planner (action items → `capturer`), y cerrar cada tramo con commit y push de las rutas que escribió.

En una charla larga, lo relevante se anota **mientras pasa**, no al final: si el contexto se compacta antes de escribirlo, se pierde.

### 9.3 Conventions + el contrato de aprendizaje

`~/.claude/CLAUDE.md` sí se carga en cada sesión, y por eso es corto: tiene los principios y **la lista de convenciones con una línea cada una**. No las importa. La sesión abre la que aplica antes de actuar.

> Podrían importarse todas con `@import`, pero entonces cada sesión paga los tokens de reglas que no va a usar. Listarlas y abrir la que corresponde escala mejor. El costo es que **si la sesión no la abre, la regla no existe**, y por eso las que no pueden fallar van como hook (§9.4).

El **contrato de aprendizaje** cierra el loop: cuando el usuario corrige a Claude o expresa una preferencia, Claude la registra en `Brain/` sin que se lo pidan. Hay dos niveles, con permisos distintos:

- **Una `Lesson` se escribe sin preguntar** (o se suma el caso a la que ya cubre esa regla).
- **Una regla en `Conventions/` necesita el sí del usuario**: Claude propone el renglón exacto y lo escribe cuando se lo aprueban. Son las reglas que gobiernan a todas las sesiones, así que no las cambia un agente solo.

Una lección recurrente se **promueve** a `Conventions/`. Así el sistema mejora solo y no se repite la misma corrección dos veces.

```mermaid
flowchart LR
    F["El usuario corrige /<br/>expresa preferencia"] --> L["Brain/Lessons/<br/>qué pasó → por qué → regla"]
    L -->|recurrente / regla firme| C["Brain/Conventions/<br/>(con OK del usuario)"]
    C -->|listada en CLAUDE.md| S["Toda sesión futura<br/>abre la que aplica"]
    S -.->|ya no repite el error| F
```

### 9.4 Lo que no puede fallar va como hook

Una regla escrita depende de que el agente la lea y se acuerde. *"El estado de un proyecto se actualiza en el momento"* estaba escrita y se incumplía igual. Ahora la vigila un **hook `Stop`** de Claude Code: si la sesión hizo trabajo (un commit, un push, un PR mergeado, novedades que llegaron por mail o chat) y la nota de `Projects/` que nombra ese repo en su `repos[]` no cambió, **la frena antes de cerrar**, una vez, y le dice qué nota falta. Es `scripts/vault-up-to-date.py`, y lo conecta `python3 scripts/setup.py agent`.

El criterio para elegir: si incumplir la regla se nota tarde y se puede detectar mirando archivos, es un hook. Si pide juicio, es una convención.

---

## 10. Integración con el planner

El vault es tu repo privado; el planner viene en el repo público del sistema, junto con esta guía, y deja tu data fuera de git. Los dos se hablan. El vault guarda el **estado durable** de cada proyecto; el planner, la **operación** (tasks, planes, logs). El pegamento es el slug `module`.

El planner organiza el trabajo en **proyectos** (las carpetas de `Projects/`, no terminan), **milestones** (un resultado con final: prioridad, estado, `closes when:` y una próxima acción) y **tareas** (un renglón dentro de un milestone). Contesta dos preguntas distintas sin mezclarlas: *¿qué tengo que hacer?* y *¿qué puedo adelantar?*. El formato completo está en [PROJECTS.md](https://github.com/FacuVCanale/second-brain-system/blob/main/docs/PROJECTS.md), en inglés.

### 10.1 El pegamento: `module ↔ repo ↔ milestone`

- **`module`** (frontmatter de la nota-proyecto) = **basename del archivo** = el slug que todo referencia.
- **`note: [[<module>]]`** (en cada milestone de `state/tasks.md`): apunta a la nota-proyecto. Una nota puede recibir varios milestones; un milestone sin nota lleva `note: —`.
- **`state/repo-map.json`** (planner): mapea `repo de ~/code → task_id + module`. Ej.: `"<repo>": { "module": "<module>" }`. Lo usa un scan de git para proponer logs desde commits.
- **`state/tasks.md`** (planner): `## Proyecto → ### Milestone → tareas`. La historia y el detalle no van acá: van a la nota.

### 10.2 El extractor: `viewer/vault-extractor.js`

Es el **único traductor de lectura** del vault hacia el planner. Camina `Projects/**` de forma **recursiva**, identifica la nota por `basename == module slug` (robusto a cambios de carpeta), y parsea frontmatter + secciones. `extractModuleState(slug)` devuelve un objeto con `module`, `file`, `status`, `context`, `summary`, `current_state`, `closing` (como checklist `[{done, text}]`), `closing_pending`/`closing_total`, `learnings`, `people`, `companies`, `repos`. Por eso **renombrar el archivo rompe todo** pero **mover de carpeta no**.

### 10.3 Quién lee y quién escribe

```mermaid
flowchart TB
    subgraph V["VAULT (git): estado durable"]
      NM["Projects/**/(module).md<br/>## Current state · ## Closing · ## Learnings · ## Active tasks"]
    end
    subgraph PL["PLANNER (Drive): operación"]
      TM["state/tasks.md"]
      MAP["repo-map.json"]
      LOG["log/ · plans/ · reviews/"]
    end

    CAP["capturer"] -->|crea nota +<br/>regenera ## Active tasks| NM
    LOGG["logger"] -->|escribe ## Current state,<br/>marca ## Closing, append ## Learnings| NM
    ARCH["archiver"] -->|status → closed/dormant,<br/>regenera ## Active tasks| NM
    NM -->|vault-extractor.js LEE| PD["daily-planner"]
    NM -->|LEE ## Closing| RS["weekly-reviewer /<br/>goals-reviewer"]
    NM -->|LEE como evidencia| CLN["weekly-cleanup"]
    NM <-->|LEE ## Current state,<br/>anota decisiones sueltas| OVR["overview"]
    CLN -->|cierra lo cumplido,<br/>propone el resto| TM
    TM --- MAP
    MAP --- LOG
```

| Skill del planner | Lee del vault | Escribe en el vault |
|---|---|---|
| **capturer** | — | crea `Projects/**/<module>.md`; regenera `## Active tasks` |
| **logger** | `extractModuleState` | sobrescribe `## Current state`, marca `## Closing [x]`, append a `## Learnings` |
| **archiver** | tasks/log | regenera `## Active tasks`, cambia `status` (`active` si le quedan milestones vivos; `closed` si se confirmaron todos los cierres y `## Closing` está completo; si no, `dormant`) |
| **daily-planner** | `## Closing`, `closing_pending` | nada (lectura pura) |
| **weekly-reviewer / goals-reviewer** | `## Closing`, `## Current state` | nada (a lo sumo propone una lección) |
| **weekly-cleanup** | `## Current state`, `## Closing`, `Meetings/` | nada (deja una propuesta con evidencia; al aplicarla, lo que cumplió su `closes when:` se cierra sin preguntar y el resto espera el sí del usuario) |
| **overview** | `## Current state` y las notas que cambiaron en la semana | una decisión que apareció en otra fuente y no estaba anotada, en la nota de su proyecto |

> **`/overview`** contesta «¿cómo viene todo?»: qué quedó sin resolver, qué pasa hoy y qué viene. Junta las tareas, el vault, el calendario, las reuniones, las PRs abiertas y, si se configuran, los chats de WhatsApp de una lista cerrada. Cuenta; no agenda ni manda nada.
>
> **One-way:** ninguna skill del planner toca `Brain/Conventions/`. Los links `Projects/ → Brain/` son de ida.
>
> **Lo hecho se cierra solo:** si hay evidencia en su fuente (el commit, la nota, el mail enviado), la tarea se archiva sin preguntar y se cuenta en una línea. Se pregunta sólo cuando no se sabe si terminó o cambió.

### 10.4 El symlink y la frontera de datos

`~/second-brain/life-planner` es un **symlink** al repo del planner para poder navegarlo desde Obsidian. Pero está **gitignoreado en el vault**: la data del planner (`state/`, `plans/`, `log/`, `reviews/`) **no** entra en el git del vault; viaja por **Google Drive (rclone)**. El planner, a su vez, gitignorea esa misma data (sólo el código del planner va a su propio git).

---

## 11. Backup y sincronización

Tres planos de persistencia, cada uno para una cosa distinta:

```mermaid
flowchart TB
    CC["Claude Code"] -->|"escribe, commitea y pushea<br/>al cerrar cada tramo"| VK
    OBS["Obsidian (usuario)"] -->|"obsidian-git: cada 10 min,<br/>si está abierto"| VK
    OBS -.->|"symlink life-planner (gitignored)"| DK
    subgraph GIT["git → GitHub privado (repo del vault)"]
      VK["Brain · People · Companies · Projects · Library · Meetings<br/>Notes · MOCs · Finances · _meta"]
    end
    subgraph DRIVE["Google Drive: rclone bisync"]
      DK["planner: state/ · plans/ · log/ · reviews/"]
    end
    subgraph SEP["Vault APARTE (otro dominio · git propio)"]
      UB["conocimiento de un dominio grande y separable"]
    end
```

- **Vault → git/GitHub:** todo el conocimiento durable, privado y con historial completo. El agente commitea y pushea **sólo las rutas que escribió** (nunca `git add -A`: puede haber otra sesión escribiendo) con `pull --rebase` antes y sin `--force`. obsidian-git cubre lo que edita el humano, cada 10 min y con Obsidian abierto.
- **Planner → Google Drive (rclone):** la data operacional. `drive-sync.sh pull` al empezar a planificar, `push` al terminar. **No** está en git (ni del vault ni del planner).
- **Vault aparte:** cuando un dominio crece mucho y es separable, vive en **su propio repo y su propio grafo** para no contaminar el grafo del second brain. El MOC de ese contexto lo aclara y deja en el second brain sólo lo *en curso*.

**Qué vive dónde (resumen):**

| Contenido | git del vault | Drive | git del vault aparte |
|---|:--:|:--:|:--:|
| People, Companies, Projects (notas + estado), Library, Brain, Meetings, MOCs, Finances | ✅ | — | — |
| Tasks, planes diarios, logs, reviews del planner | — | ✅ | — |
| Conocimiento de un dominio grande y separable | — | — | ✅ |

---

## 12. Flujos de punta a punta

### 12.1 Procesar una reunión grabada (kickoff de *Aurora*)

1. El transcriptor → una skill de captura deja la nota cruda en `Inbox/<fuente>/` con su `kind`.
2. Se corre `/process-inbox`. Claude lee el crudo, identifica *Ana Pérez*, *Acme Corp* y *Aurora* (lo que no está claro lo busca en el calendario y en el vault antes de preguntar).
3. Por cada entidad: `search_notes` → si existe, `patch_note` (merge); si no, `write_note` con template.
4. Crea la nota final `Meetings/2026-02-10 - aurora-kickoff.md` con `## TL;DR`, `## Decisions`, `## Action items` (y `people: ["[[Ana Pérez]]"]`, `company: "[[Acme Corp]]"`, `project: "[[Aurora]]"`).
5. Los action items se concilian con el **planner**: uno cierra una tarea que ya estaba, otro pasa a *waiting on Ana*, y sólo el que falta se crea.
6. Mueve el crudo a `Archive/`, commitea, pushea y muestra qué creó/actualizó.

### 12.2 Capturar y cerrar una task

1. `/capture "agregar exportación CSV al módulo Data de Aurora"` → el `capturer` chequea que no exista, ubica el milestone (*Exportación para Acme Corp*, `closes when: Acme abre el archivo exportado sin ayuda`) y agrega ahí la tarea. Como el milestone tiene `note: [[aurora-data]]`, regenera `## Active tasks` de esa nota.
2. `/plan-today` → el `daily-planner` trae las próximas acciones de los milestones `must` y lo que vence en la semana, y lee `## Closing` de *Aurora · Data* vía el extractor para empujar el mínimo funcional.
3. `/log "2h, done"` → el `logger` registra `log/2026-02-12.json` y **actualiza el vault**: reescribe `## Current state`, marca el ítem de `## Closing` y, si hubo hallazgo, lo agrega a `## Learnings`.
4. Al terminar: `drive-sync.sh push` para el planner, y commit + push de la nota en el vault.

### 12.3 Registrar una decisión (ADR) y una lección

- **ADR** → `Brain/Decisions/0001-export-format.md` con `## Context / ## Decision ("We will…") / ## Alternatives / ## Consequences`. Es **inmutable**: si cambia, otro ADR con `supersedes`. Se linkea desde `decisions[]` de *Aurora*.
- **Lesson** → `Brain/Lessons/dont-assume-command-output.md` con *qué pasó → por qué → regla*. Si es recurrente, se propone promoverla a `Conventions/`.

### 12.4 Promover una referencia a `Library/`

*rotor* nace en `Projects/Aurora/Reference/Models/rotor.md` (la usa sólo Aurora). El día que *Faro* también la cita, se **mueve** (`mv`) a `Library/Models/rotor.md`. Como `Reference/` espeja la estructura de `Library/` y los wikilinks resuelven por nombre, **nada se rompe**: sólo cambia la carpeta.

---

## 13. Reglas de oro y qué NO hacer

**Hacé:**

- ✅ Una entidad = una nota. **Buscá antes de crear** (título + aliases) y hacé merge.
- ✅ `summary` en **toda** nota (es el preview barato para el agente).
- ✅ Relaciones por **wikilink en el frontmatter**; dejá que Dataview genere las vistas.
- ✅ Empezá el conocimiento **local** (`Reference/`) y promovelo a `Library/` cuando el reuso aparezca.
- ✅ Mantené `Brain/Conventions/` **corto** y **abrí la que aplica** antes de actuar: no se carga sola.
- ✅ Escribí el estado de un proyecto **en el momento en que cambia**, y commiteá y pusheá al cerrar el tramo.

**No hagas:**

- ❌ **Renombrar** el archivo de una nota-proyecto → rompe `[[wikilinks]]` y el vínculo `module ↔ milestone ↔ repo`. (Mover de carpeta sí es seguro.)
- ❌ Meter en `Library/` algo que todavía usa **un solo** proyecto.
- ❌ Dejar una nota que sólo dice "esto vive en tal lado": se pliega a una línea en la nota que alguien sí abre.
- ❌ Editar un **ADR** ya aceptado → creá uno nuevo con `supersedes`.
- ❌ Escribir **tasks** directamente en el vault → van al planner (`capturer`).
- ❌ Editar a mano las secciones derivadas (`## Active tasks`, vistas Dataview).
- ❌ Dejar el `Inbox/` sin procesar (es crudo, hay que vaciarlo) ni borrar la fuente sin archivarla.
- ❌ Sobrescribir información contradictoria en silencio → marcá la contradicción en la nota.

---

## 14. Mantenimiento e higiene del vault

- **Procesar lo que entra** seguido (`/intake`, que incluye el Inbox) para que no se acumule crudo.
- **Revisar `summary` y `tags`** al crear/editar: son lo que hace navegable y barato el vault.
- **Promover** lecciones recurrentes (`Lessons → Conventions`) y referencias citadas por 2+ proyectos (`Reference → Library`).
- **Cerrar notas-proyecto**: sin milestones vivos y con el `## Closing` completo, el `archiver` las marca `closed`; si no se completó, `dormant`.
- **Correr los chequeos** de `_meta/scripts/`: uno busca wikilinks rotos o ambiguos; otro vigila la forma de las convenciones (tope de tamaño y de largo por regla, sin casos, citas ni fechas) y corre como hook `PostToolUse` cada vez que un agente edita una.
- **No confiar sólo en obsidian-git** para el backup: con Obsidian cerrado no corre.
- **Mantener separados los grafos:** un dominio grande y separable va a su propio vault, no acá.

---

## 15. Glosario rápido

| Término | Qué es |
|---|---|
| **Entidad** | Un "sustantivo" del grafo: persona, empresa, proyecto, reunión. Una nota cada una. |
| **Frontmatter** | El bloque YAML al inicio de cada nota: tipo, relaciones, summary, tags. |
| **`summary`** | Resumen de 1-2 frases, obligatorio: preview barato para el agente. |
| **Wikilink** | `[[Nombre]]`, arista del grafo; resuelve por nombre de archivo, no por ruta. |
| **MOC** | Map of Content: nota-índice por contexto (Work/Study/Life) o por tema (Trips), hecha con Dataview. |
| **Cuaderno** | Notas de trabajo propio dentro de un módulo (`Projects/X/Mod/`, prefijo de módulo). |
| **Reference** | Conocimiento "qué es X" que hoy usa **un solo** proyecto (`Projects/X/Reference/`). |
| **Library** | Conocimiento "qué es X" reutilizable por **2+** proyectos (`Library/`). |
| **ADR** | Architecture Decision Record: decisión prospectiva e inmutable (`Brain/Decisions/`). |
| **Lesson** | Postmortem retrospectivo (`Brain/Lessons/`): qué pasó → por qué → regla. |
| **Milestone** | Unidad del planner: un resultado con final, prioridad, `closes when:` y próxima acción. Apunta a una nota con `note:`. |
| **`module`** | Slug = basename de la nota-proyecto; pega `milestone ↔ nota ↔ repo` con el planner. |
| **Extractor** | `vault-extractor.js`: lee el estado de los proyectos para el planner. |
| **MCP del vault** | El servidor MCP que le da a Claude las herramientas read/write/search del vault. |

---

> **En una frase:** el second brain es un grafo de Markdown plano, gobernado por un schema explícito ([[taxonomy]]), que separa el **conocimiento durable** (git) de la **operación** (planner/Drive), y que dos agentes (el humano y Claude) mantienen vivo bajo el contrato de *una entidad = una nota, links que hacen el trabajo, y empezá simple*.
