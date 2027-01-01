---
name: onboarding
description: Instala el sistema con el usuario (vault, agente, fuentes y copias) y carga sus datos en el planner. Usar con /onboarding, en una máquina nueva, y cuando el usuario quiere configurar o completar el planner, el vault, la entrada o una fuente.
---

# Onboarding

Dejá el sistema andando: se instala lo que falta y se cargan los datos del usuario según [docs/PROYECTOS.md](../../../docs/PROYECTOS.md). Aceptá información en bulk y no fuerces una entrevista si el usuario ya dio los datos.

## Instalar

La guía es [docs/setup.es.md](../../../docs/setup.es.md): leela entera antes de empezar. Trae el comando, el motivo y el riesgo de cada parte; acá está sólo cómo llevarlo.

1. **Mirá qué hay:** `python3 scripts/setup.py`. Contale en pocas líneas qué está y qué falta.
2. **Si `state/` está vacío, preguntá si ya usa el sistema en otra máquina.** Si dice que sí, seguí «En una segunda máquina» de la guía, sin crear nada en `state/` ni pasar por «Inicio»: un archivo nuevo le ganaría a sus datos.
3. **Preguntá una vez qué quiere armar:** sólo el planner; el planner con el vault y el agente (lo recomendado); o todo, con las fuentes que use. Lo que ya está no se vuelve a ofrecer. Si no hay nada para instalar, pasá a «Inicio».
4. **De a una parte, en el orden de la guía.** La parte 4, «Tus datos», es todo lo de abajo, desde «Inicio» hasta «Bootstrap», menos «Fuentes de la entrada», que va con la parte 5. Después siguen las copias y la primera vuelta. Antes de cada parte, una línea con qué es y qué cambia. Al terminarla, `python3 scripts/setup.py` otra vez: si algo de esa parte quedó en ✗, se arregla antes de seguir, salvo que el usuario la saltee.
5. **Lo que toca su máquina se muestra antes y se hace con su sí:** instalar un programa, `setup.py agente` (cambia `~/.claude` para todas sus sesiones: primero `--dry-run`), y `setup.py vault` si en `~/second-brain` ya hay algo.
6. **Lo que sólo puede hacer el usuario** se le pide de a una cosa, y se espera: entrar a su cuenta de GitHub, escanear el QR de WhatsApp, conectar sus cuentas de Google en claude.ai, crear su clave de Google para la copia en Drive y autorizarla, dar permisos de micrófono, instalar los plugins desde Obsidian. Los comandos interactivos los corre en su terminal. No le pidas contraseñas ni códigos.
7. **Antes de WhatsApp**, decile el riesgo que cuenta la guía. Antes de crear el repo del vault en GitHub, que va privado y que primero se commitea lo nuevo; después, `python3 scripts/setup.py` dice si quedó público o si falta subir algo.
8. **La zona horaria, antes de cargar datos.** Si no vive en Buenos Aires, ofrecé el cambio que explica la guía, en un fork suyo.
9. **Si adapta el schema**, cambiá `~/second-brain/_meta/taxonomy.md` con lo que cuente de su vida, sin inventar listas largas. Los títulos de las secciones de un proyecto no se cambian: los leen los scripts.

Una parte que falla se dice con el error, y se sigue con las que no dependen de ella.

## Inicio

Si falta `state/config.json`, copialo de `examples/config.example.json` (viene con `"drive": false`: sin sync; con Drive ya configurado según `docs/SYNC.md`, sacá esa línea). Después ejecutá `./scripts/drive-sync.sh pull`. Leé `state/context.md`, `state/goals.md` y `state/tasks.md`.

- Si están vacíos, completalos incrementalmente.
- Si contienen datos, preservalos y agregá el delta. Sobrescribir requiere confirmación explícita.
- Una corrección nueva del usuario reemplaza el dato viejo; no resucites tareas declaradas hechas.

Hacé como máximo una pregunta por turno, agrupando campos relacionados. Los datos faltantes no esenciales quedan como `TBD`.

## Contexto

Capturá:

- Recurrentes con día/hora y `attention: full|partial|passive` (`full` por default).
- Ventanas de energía.
- Capacidad, días cortos, buffers y hábitos diarios.
- Calendarios que se leen, con su nombre exacto y si es propio o de un equipo (`## Calendarios`), y dónde está el usuario y en qué zona (`## Lugar y zona horaria`).

Guardá fechas en ISO y usá America/Argentina/Buenos_Aires. Los hábitos viven en `state/context.md`, no en tasks. Preguntá también cuánto se estiran o se achican sus estimaciones por tipo de trabajo (`## Calibración`); si no lo sabe, dejá la sección sin factores.

En `state/config.json` completá `nombre` (cómo figura en los transcripts), `categorias` con los prefijos de módulo del usuario y `limpieza_zona` con su zona horaria. Lo leen el viewer, la calibración y la limpieza semanal. Si el usuario loguea desde git, armá `state/repo-map.json` con el formato de `examples/repo-map.example.json`: sus mails de autor y sus repos.

## Fuentes de la entrada

Todas son opcionales; ofrecelas juntas y configurá sólo las que quiera:

- **WhatsApp** (con `wacli` ya vinculado): `wacli chats list --json --limit 1000` da nombre y JID (sin `--limit` muestra 50); armá `state/chats.txt` con el formato de `examples/chats.example.txt`, sólo con los chats que el usuario elige.
- **Reuniones grabadas con Yogurt**: se detectan solas.
- **Mail**: qué cuentas, con su dirección, y por dónde se entra a cada una, en `## Entrada` de `state/context.md`.
- **Vault y agentes**: `panorama` en `state/config.json`.

En `state/context.md`, `## Entrada` dice qué no se guarda, `## Panorama` qué no se abre ni se cuenta, `## Reuniones` las carpetas de la app y los nombres que la transcripción escribe mal, y `## Herramientas propias`, las skills propias que hay que usar.

## Objetivos

Usá los horizontes corto, mediano y largo. No conviertas algo planificado en logrado. Si un horizonte no aplica, dejalo explícitamente vacío.

## Proyectos, milestones y tareas

Identificá los proyectos en las carpetas de `~/second-brain/Projects/`; si no hay vault, preguntalos y usalos como `##` de `tasks.md`. Cada milestone tiene un resultado que termina; no uses una materia o frente continuo como milestone sin definir su resultado. Para cada uno, resolvé ID `ms-<slug>`, prioridad, estado, vencimiento duro o `—`, `nota: [[slug]]` o `—`, `cierra cuando:` (obligatorio, ver `PROYECTOS.md`) y una próxima acción concreta. Usá el formato de la spec para `## Proyecto` y `### Milestone (id: ...)`.

La prioridad es obligatoria. Si falta, proponela y esperá confirmación del usuario; un milestone nuevo `tengo que` requiere su sí. Contá activos y en espera: máximo 6 `tengo que`; si no hay lugar, el usuario decide cuál baja. Un milestone en espera guarda quién, qué y `desde YYYY-MM-DD`; no inventes inicios históricos. Pausados viven completos en `state/tasks-pausadas.md` y no se reactivan desde onboarding.

Cada tarea es una línea breve dentro de su milestone:

```markdown
- [ ] <acción concreta> (id: <slug>)
```

Agregá vencimiento, estimación o dependencia sólo si se conocen; hasta unos 200 caracteres, sin energía ni historia. Ordená milestones por prioridad y fecha. Lo que falte ubicar queda en `## Bandeja` al final de tasks, para repartir en la captura siguiente o revisión semanal. Toda edición es delta y una tarea hecha no entra como pendiente.

## Bootstrap opcional del vault

Sólo si el usuario lo acepta, creá notas en `~/second-brain/Projects/` según la taxonomía vigente. Localizá por slug con `viewer/vault-extractor.js`, no por carpeta hardcodeada, y guardá el vínculo en `nota:`. No es obligatorio crear una nota por milestone.

Cada nota usa, en orden: `## Estado actual`, `## Cierre` si tiene final definible, `## Aprendizajes`, `## Conocimiento (Brain)`, `## Tasks activas`. Regenerá `Tasks activas` desde todos los milestones cuya `nota:` apunta a esa nota: nombre, prioridad, estado y tareas abiertas debajo. No edites `Brain/Conventions/`.

## Cierre

Mostrá milestones por prioridad (incluido el tope), tareas, Bandeja, goals y restricciones. Señalá datos faltantes y goals cortos sin acción asociada. Si armó el vault y al menos una fuente, ofrecé la primera `/entrada`, que lee los últimos siete días. Si pide planificar, pasá a `planner-diario`; no lo conviertas en un paso obligatorio. Ejecutá `./scripts/drive-sync.sh push` después de las escrituras operacionales.
