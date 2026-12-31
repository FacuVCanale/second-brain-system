---
type: meta
summary: "Schema del vault: tipos de nota, frontmatter y vocabulario cerrado. Contrato que el agente lee antes de crear/editar."
tags: [meta, schema]
---
# Schema del vault (`taxonomy`)

> Contrato para el agente (Claude Code) y para cualquier skill que escriba en el vault. **Leer esto antes de crear o editar notas.** Pensalo como el `schema.sql` del sistema.
>
> Todos los ejemplos usan un **elenco inventado** (nada real): personas *Ana Pérez* y *Beto Díaz*; empresas *Acme Corp* y *Globex*; proyecto-programa *Aurora* (módulos *Backend* / *Datos* / *App*) y proyecto simple *Faro*; modelos *orion* y *rotor*; dataset *atlas*.

## Reglas de oro
1. **Una entidad = una nota.** Antes de crear, buscá por título + `aliases`. Si existe, **actualizá (merge), no dupliques.**
2. **`summary` obligatorio** en toda nota (1-2 frases). Es lo que deja previsualizar sin abrir el archivo → controla el costo de contexto del agente.
3. Ante **contradicción** entre fuentes, marcala explícita en la nota; no sobrescribas en silencio.
4. **Relaciones por wikilink** en el frontmatter (`company: "[[Acme Corp]]"`). Las vistas salen de backlinks + Dataview, no de editar a mano.
5. **Inbox es crudo**: se procesa y se vacía. No borres la fuente hasta promover su contenido.
6. **Tres capas de conocimiento técnico.** Antes de escribir, hacé DOS preguntas **separadas**:
   **(a)** ¿La nota describe algo del mundo que existe independientemente del proyecto (*"qué es X"*), o es trabajo/estado/decisión propia (*"qué hicimos / cómo aplicamos X"*)?
   **(b)** Si es *"qué es X"*: ¿lo citaría **algún proyecto distinto del actual**, o **sólo éste**?

   | (a) naturaleza | (b) reuso | Destino |
   |---|---|---|
   | trabajo propio | — | **Cuaderno** → `Projects/<Proyecto>/<Módulo>/` con prefijo de módulo (`datos-*`); linkea a la referencia, no la copia |
   | referencia *"qué es X"* | **sólo este proyecto** | **Referencia mono-proyecto** → `Projects/<Proyecto>/Referencia/`, **sin prefijo**, tags por tema |
   | referencia *"qué es X"* | **2+ proyectos** | **Library global** → `Library/{Models,Papers,Datasets,Concepts}/`, **sin prefijo**, agnóstica de proyecto |

   **Regla de promoción** (igual que `Lessons → Conventions`): una referencia nace en `Projects/<Proyecto>/Referencia/`; el día que un 2º proyecto la cita, se **mueve** a `Library/`. No adivines el reuso futuro — empezá local y promové cuando se materialice. *Ej.: el modelo `rotor` vive en `Projects/Aurora/Referencia/Models/` (hoy sólo lo usa Aurora); `orion` y el dataset `atlas` están en `Library/` porque los citan Aurora **y** Faro.* El error a evitar: meter en `Library/` algo que falla (b) sólo porque "existe en el mundo" — eso es lo que la rompe.

## Tipos (`type`)
`person` · `company` · `project` · `meeting` · `note` · `model` · `concept` · `adr` · `lesson` · `resource` · `moc` · `meta`

## Vocabulario cerrado
- **status**: `active` · `dormido` · `cerrado` · `archived`
- **adr.status**: `proposed` · `accepted` · `superseded`
- **context**: `trabajo` · `estudio` · `vida`  (puede ser lista si cruza contextos)
- **company.relationship**: `cliente` · `partner` · `competidor` · `institucion` · `proveedor` · `infra` · `prospecto`
- **person.roles**: `cliente` · `colega` · `stakeholder` · `integrador` · `empleado` · `profesor` · `companero` · `inversor` · `contacto`
- **meeting.kind**: `reunion-laburo` · `grupo-tp` · `charla-evento` · `clase` · `personal-idea`

> El vocabulario es **cerrado** a propósito: no se inventan valores fuera de estas listas. Así las vistas Dataview quedan consistentes y filtrables. Adaptá las listas a tu vida, pero mantenelas cerradas.

## Frontmatter por tipo

**person** — `type, aliases[], company "[[ ]]", roles[], projects[], context[], org, email, last-contact, summary, tags[person]`
**company** — `type, aliases[], website, industry, relationship[], people[], projects[], context[], status, summary, tags[company]`
**project** — `type, status, context, module(slug del planner), repos[], people[], companies[], decisions[], summary, tags[project,...]`
  · secciones fijas: `## Estado actual` · `## Cierre` · `## Aprendizajes` · `## Conocimiento (Brain)` · `## Tasks activas`
**adr** — `type, id, status, date, project "[[ ]]", supersedes, superseded-by, summary, tags[adr]`
  · secciones: `## Contexto` · `## Decisión` ("We will…") · `## Alternativas` · `## Consecuencias`
**meeting** — `type, kind, date, people[], project "[[ ]]", company "[[ ]]", context, summary, yogurt?, tags[meeting]` (`yogurt`: id de la grabación, si salió de una; con eso `/entrada` sabe que ya tiene nota)
**note** — `type, context, source, summary, tags[note]`
**lesson** — `type, date, rule, area, summary, tags[lesson]` (formato qué pasó→por qué→regla; vive en `Brain/Lessons/`)
**resource** — `type, kind(paper|dataset|snippet|link), url, topic, domain, summary, tags[resource]` (vive en `Library/Papers/` o `Library/Datasets/`)
**model** — `type, family(classic-ml|deep-nn|process-based|hybrid), learning(supervised|self-supervised|unsupervised|na), domain, aliases[], ref, summary, tags[model]` (modelo/arquitectura/algoritmo reutilizable; vive en `Library/Models/`)
**concept** — `type, domain, aliases[], ref, summary, tags[concept]` (concepto de dominio reutilizable; vive en `Library/Concepts/`)

**Un tema nuevo no es un tipo nuevo.** `type` es vocabulario cerrado: lo que cruza contextos se resuelve con un `type` existente más un **tag** y los campos que necesite. Ejemplo, un viaje:

**viaje** — es un `type: project` con el tag `viaje`: `type: project, status, context, module, inicio(YYYY-MM-DD), fin(YYYY-MM-DD), fechas-firmes(bool), destinos[], base, people[], costo-estimado, costo-real, summary, tags[project, viaje]`
  · suma la sección `## Itinerario` a las fijas de un proyecto.
  · lo temporal sale de `inicio`/`fin`, no de `status`: el MOC separa próximos de hechos comparando `fin` con hoy. `status` dice si queda trabajo, no si el viaje pasó.
  · su `## Cierre` (reservas y decisiones) se junta con el de los demás viajes en una sola lista → cada ítem tiene que entenderse **fuera de su nota** ("tren Lisboa→Oporto 12/5", no "el tren").

## Naming de archivos
- **Personas y empresas**: **título legible** → `Ana Pérez.md`, `Acme Corp.md`.
- **Proyectos y módulos**: **kebab**, igual al `module` → `aurora.md`, `aurora-datos.md` (`[[Aurora]]` resuelve igual).
- **Time-based** (meeting, captura): **prefijo ISO** → `2026-02-10 - aurora-kickoff.md`.
- **ADR / conceptos**: **kebab** → `Brain/Decisions/0001-formato-de-export.md`, `Notes/algun-concepto.md`.
- **Biblioteca y Referencia** (model/paper/dataset/concept): **kebab por nombre canónico**, sin prefijo de proyecto → `Library/Models/orion.md`, `Library/Papers/<paper>.md`, o `Projects/<Proyecto>/Referencia/Models/rotor.md` si es mono-proyecto (regla 6). El prefijo de módulo se reserva para el **cuaderno** (`Projects/Aurora/Datos/datos-notas.md`).

## Estructura de un proyecto-programa (varios módulos)
Cuando un proyecto crece a varios módulos (ej. *Aurora*), sub-estructurá `Projects/<Proyecto>/`:
- el **hub** (`type: project` raíz) queda en la raíz de la carpeta (`Projects/Aurora/aurora.md`);
- una **carpeta por módulo** en PascalCase (`Backend/`, `Datos/`, `App/`), con su nota-módulo (`type: project`, su `module` slug) + el cuaderno con prefijo (`datos-*`);
- una carpeta **`Referencia/`** para la referencia mono-proyecto (regla 6).

> ⚠️ El extractor del planner camina `Projects/**` **recursivo** e identifica la nota por su **`basename` == `module` slug** (no por carpeta). Por eso **mover notas a subcarpetas es seguro** (no toca wikilinks, que en Obsidian resuelven por nombre, ni el mapeo del planner). **Renombrar el archivo NO**: rompe los `[[wikilinks]]` y el vínculo `module ↔ repo ↔ milestone`.

## Una nota se justifica por lo que guarda, no por lo que apunta

**No existen notas-pasillo.** Un archivo cuyo cuerpo es "esto vive en tal repo" no es una nota: es una redirección con frontmatter. Si al ceder su detalle a un repo una nota queda sin nada propio, **no se convierte en stub: se pliega a una línea** en la nota que alguien sí consulta (el hub del módulo, `_index.md`) y el archivo se borra, reapuntando sus wikilinks.

| Se queda | Se pliega a una línea |
|---|---|
| El número que se cita en reuniones, y qué se puede afirmar con él | El resumen de lo que ya dice el repo |
| El impacto en el cliente o el estado de un trámite | "Decidimos X, el detalle está en tal ADR" |
| "Qué es X en el mundo", cuando el repo tiene "cómo lo corremos" | Un puntero sin dato propio |

El puntero al repo es correcto **acompañando** contenido propio, nunca **en lugar** de él. Va en el frontmatter (`repo:` y `repo-docs: []`) y en una línea bajo el frontmatter que dice qué hay allá y qué queda acá; el archivo del repo lleva la línea inversa. La pregunta que decide: **"¿alguien abriría este archivo dos veces?"**

## ADR ≠ Lesson
- **ADR** (`Brain/Decisions/`): prospectivo e **inmutable** — "por qué elegimos X". Si cambia, se crea otro ADR con `supersedes`, y en el viejo sólo se marca `superseded-by`.
- **Lesson** (`Brain/Lessons/`): retrospectivo — "qué aprendimos cuando algo pasó/salió mal". Se linkea al ADR, no lo reemplaza.
- **Convention** (`Brain/Conventions/`): la regla vigente, en 1 a 3 líneas, con su porqué y el link a la lección. Sin casos, citas ni fechas. El agente escribe lecciones sin preguntar; una convención nueva o cambiada necesita el sí del usuario.

## Integración con el planner
- Las notas de `Projects/` son la **fuente de verdad del estado**. `## Estado actual` lo escribe la sesión que hizo el trabajo, en el turno en que algo cambia. El planner (skills `logueador`/`capturador`/`archivador`) también **escribe** ahí y en `## Cierre` / `## Aprendizajes` / `## Tasks activas`; el planner (`planner-diario`/`revisor-*`) **lee** `## Cierre` / `## Estado actual` vía el extractor.
- `module:` es el **slug** que vincula milestone ↔ nota-proyecto ↔ repo: cada milestone del planner apunta a la nota con `nota: [[<module>]]`, y `state/repo-map.json` mapea los repos. **No cambiarlo** sin actualizar los dos.
- Links `Projects/ → Brain/` son **one-way**. Ninguna skill del planner edita `Brain/Conventions/`.
