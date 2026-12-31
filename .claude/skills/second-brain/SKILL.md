---
name: second-brain
description: "Mantener el vault `~/second-brain`: procesar el Inbox, crear o actualizar conocimiento durable sobre personas, empresas, proyectos, decisiones y lecciones, registrar lo relevante de una charla o una corrección del usuario, y commitear y pushear lo escrito. Usar cuando el usuario pide operar o consultar el vault: «procesá el inbox», «anotalo en el vault», «guardalo en el second brain», «anotá que…», «guardá lo de esta charla», «¿estás guardando lo relevante en el vault?», «registrá la lección», «actualizá la nota de X», «creá la persona/empresa», o cuando una sesión va a escribir en `~/second-brain`."
---

# Second Brain

El vault `~/second-brain` es el **hub único de conocimiento** del usuario (Obsidian, con su propio repo de git privado), compartido entre los dos. Tu trabajo: mantenerlo limpio, conectado y fiel al schema. Respondé en **español rioplatense**.

## Antes de tocar nada
1. **Leé el schema:** `~/second-brain/_meta/taxonomy.md` (tipos, frontmatter, vocabulario cerrado). Es el contrato: no inventes campos ni valores.
2. **Leé el índice:** `~/second-brain/Home.md` para orientarte.
3. Usá el MCP `second-brain` (`search_notes`, `read_note`, `write_note`, `get_frontmatter`, `patch_note`) o las tools de archivo. `get_frontmatter` deja previsualizar por el `summary` sin abrir la nota (barato).
4. **Leé `## Herramientas propias`** de `state/context.md`, si existe: está en la raíz del repo del planner, tres niveles arriba de esta skill (resolviendo el enlace). Lo que diga ahí manda sobre esta skill.

## Reglas de oro
- **Una entidad = una nota. Merge, no dupliques.** Antes de crear una persona, empresa o proyecto, buscá por título + `aliases`. Si existe → actualizá. Si no → creá.
- **`summary` obligatorio** (1-2 frases) en toda nota.
- **Contradicción** entre fuentes → marcala explícita, no sobrescribas en silencio.
- **Relaciones por wikilink** en el frontmatter (`company: "[[Acme Corp]]"`, `people: ["[[Ana Pérez]]"]`).
- **Un requisito se copia, no se resume de memoria.** Al cargar una consigna, un contrato o un anuncio: qué se pide, si es individual o grupal, a quién, qué se permite, fecha y peso van cada uno con la frase textual entre comillas y su fuente (archivo o URL, fecha). Lo que la fuente no dice no se completa.
- **Se anota lo que el usuario pidió, con su tema.** «Anotá X» se guarda sobre X, con sus palabras, aunque la charla venga hablando de otra cosa. Si no está claro de qué es la nota, una pregunta corta antes de escribir. Si vas a anotar algo distinto de lo que pidió, o a no anotarlo, primero confirmá el tema en una línea.

## Tipos y dónde van
- `People/` (person), `Companies/` (company), `Projects/<Proyecto>/` (project), `Meetings/` (meeting), `Notes/` (note), `Library/` (model, resource, concept), `Brain/Decisions/` (adr), `Brain/Lessons/` (lesson). Plantillas en `~/second-brain/Templates/`.
- **Naming:** personas y empresas = título legible (`Ana Pérez.md`); proyectos = kebab, igual al `module`; meetings = `YYYY-MM-DD - <slug>.md`; ADR y conceptos = kebab.

## Procesar el Inbox (capturas crudas → entidades)
`Inbox/` junta capturas sin clasificar, una carpeta por fuente. Procesalas y vaciá:
1. Listá las notas del Inbox. Por cada una, leé su `tipo` (la skill de reuniones ya clasifica: los valores son los de `meeting.kind` en el schema).
2. **Extraé las entidades** mencionadas (personas, empresas, proyectos).
3. **Si los participantes no están claros en la nota, buscalos antes de preguntar**, en este orden: el transcript (ahí salen los que hablaron y no estaban invitados), los invitados del evento que coincide en los calendarios de `state/context.md`, y el vault (`People/` y la nota del proyecto). Lo que salga se carga con su fuente. Recién si sigue faltando alguien se pregunta, en una línea y nombrando lo que ya encontraste («en el evento están A y B, ¿había alguien más?»). No inventes nombres.
4. Por cada entidad: buscá la existente (nombre + aliases) → **update si existe, create si no**.
5. Creá la nota final donde corresponda: una reunión, un TP o una charla → `Meetings/YYYY-MM-DD - <slug>.md`, con `people`, `project` y `company` linkeados y `summary`; una clase o una idea → `Notes/`. Si la cruda trae `yogurt: <id>`, la final lo conserva.
6. **Action items → planner** (no al vault), con las skills `capturador` y `logueador` del repo del planner y `drive-sync.sh pull` antes y `push` después: lo evidente se aplica y se cuenta, y se pregunta sólo lo dudoso.
7. Mové la cruda a `Archive/` y actualizá `Home.md` o los MOCs si hace falta.
8. Commit y push. Mostrá qué entidades creaste o actualizaste.

## Crear y actualizar entidades
- **Persona / empresa:** usá la plantilla; completá `summary`, relaciones y `context`. Las interacciones salen solas por la vista Dataview (no las cargues a mano).
- **Proyecto:** es la fuente de verdad del estado. `## Estado actual` lo actualiza **la sesión que hizo el trabajo, en el turno en que algo cambia**; el logueador y el capturador del planner también escriben ahí, en `## Cierre` y en `## Aprendizajes`. Si editás una a mano, respetá las secciones y el `module` (lo usa el planner).
- **Decisión (`Brain/Decisions/NNNN-*.md`):** prospectiva e **inmutable**. Si cambia, creá un ADR nuevo con `supersedes` y marcá `superseded-by` en el viejo. Cuerpo: Contexto · Decisión («We will…») · Alternativas · Consecuencias.
- **Lección (`Brain/Lessons/`):** retrospectiva (qué pasó → por qué → regla). Linkeá al ADR relacionado si aplica.

## Correcciones y preferencias del usuario (`Brain/`)

Cuando el usuario corrige o dice una preferencia durable, se registra sin esperar a que lo pida.
- **Sin preguntar:** una lección nueva en `Brain/Lessons/`, o un caso más en la que ya cubre esa regla (buscá antes de crear). También un ajuste en `Brain/Conventions/` que no cambia ninguna regla: agregar el puntero a una lección o corregir un dato vencido.
- **Con el OK del usuario:** una regla nueva en `Brain/Conventions/`, promover una lección a convención, o cambiar, borrar o ablandar una regla que ya está ahí. Se propone en el chat el renglón exacto (archivo, dónde va y el texto) y se escribe cuando dice que sí. Son las reglas que cada sesión abre antes de actuar: `Conventions/` se mantiene corta.
- **Un agente con un encargo que dice «no toques el vault»** no escribe acá: deja la propuesta donde diga su encargo.

**En una charla larga, lo relevante va al vault mientras pasa.** Un resultado, una decisión, una fecha, una respuesta de un tercero o un dato que va a hacer falta otro día se anota en la nota del proyecto (o en `Notes/`) en el turno en que aparece, no al final: si el contexto se compacta, se pierde. Al cerrar un tramo, una pasada: ¿qué de lo que se habló desde la última escritura no está en el vault?

## Cerrar: commit y push

Cada vez que escribís en el vault, al terminar el tramo:

```bash
git -C ~/second-brain status --short                          # lo ajeno a tu tarea no se incluye
git -C ~/second-brain add <rutas que escribiste>
git -C ~/second-brain commit -m "<qué y de dónde, una línea>"
git -C ~/second-brain pull --rebase --autostash origin main   # si el remoto avanzó
git -C ~/second-brain push origin main:main                   # sólo fast-forward, nunca --force
```

- Si el vault todavía no tiene un remoto (`git remote` no muestra nada), el commit alcanza: decilo una vez, sin repetirlo en cada cierre.
- El plugin Git de Obsidian commitea solo cada tanto, pero sólo con Obsidian abierto: no reemplaza este paso.
- Se agregan las rutas propias, no `git add -A`: puede haber otra sesión escribiendo.
- Si el `pull --rebase` choca, se resuelve conservando las dos versiones (nunca `checkout --theirs` a ciegas) o se le cuenta al usuario qué archivo quedó en conflicto.
- Si el push falla, se dice en el cierre con el error; el commit queda local y se pushea apenas se pueda.

## Integración con el planner
El vault es el **conocimiento**; el planner es la **operación** (tareas, planes, registros). El planner lee el estado de `Projects/` y escribe ahí el estado destilado. Las tareas no se escriben en el vault: van por `capturador`.

## Costo de contexto
Nada del vault se carga solo. Las notas de `Brain/Conventions/` están listadas en `~/.claude/CLAUDE.md` y se abren según la tarea (menos de 200 líneas cada una). Para el resto, buscá y previsualizá el `summary` antes de abrir la nota entera.
