# El planner

Sistema de planning personal con Claude Code. Organiza proyectos, milestones con resultado finito y sus tareas, y distingue lo obligatorio de lo que podés adelantar. El modelo y el formato de `state/tasks.md` están en [docs/PROYECTOS.md](PROYECTOS.md).

Incluye un viewer web local con el plan del día en una sola columna, la vista de proyectos (cada milestone con su «cierra cuando» y sus esperas), el registro de tiempos por tarea y las estadísticas de los últimos 30 días.

Es la mitad operativa del [sistema](../README.es.md). La otra mitad, el vault de Obsidian donde vive el conocimiento durable, está explicada en la [guía](guia.es.md). El planner anda también sin vault: en ese caso los milestones llevan `nota: —`.

## Cómo funciona

1. En `state/` viven tres archivos, que editás vos o las skills cuando les contás algo: `tasks.md` (proyectos, milestones y tareas; Bandeja al final), `goals.md` y `context.md`. Cada milestone tiene prioridad: `tengo que`, `debería` o `puedo adelantar`. Hay un tope de 6 milestones `tengo que`, incluidos los que están en espera; vos decidís cuál baja si necesitás agregar otro.
2. A la mañana corrés `/plan-hoy` → genera `plans/YYYY-MM-DD.{md,json}` con próximas acciones de `tengo que` activos y vencimientos duros de los próximos 7 días o atrasados. También trae todos los hábitos diarios de `context.md` como MUST-DO marcados `[Hábito]`, incluso sin milestones obligatorios: no son tareas ni consumen el tope de 6. Las esperas/bloqueos van a alertas con responsable y fecha de inicio. `/plan-hoy adelantar` agrega acciones de `debería` y después `puedo adelantar`, sin repetir lo obligatorio y conservando los hábitos.
3. Durante el día le decís al agente qué hiciste o qué cambió, y rehace el día en el chat con la hora actual y el calendario. Lo que ya está hecho se verifica en su fuente y se cierra sin preguntar. También abrís `localhost:5173` (viewer) o usás `/log` desde el chat para registrar cuánto tardaste en cada tarea.
4. La revisión compara estimaciones con tiempos reales cuando hay datos suficientes por categoría; no inventa una duración para cada acción.
5. Los domingos la limpieza semanal deja una propuesta de qué cerrar, actualizar o pasar a espera, con su evidencia. Una vez por semana corrés `/revisar-semana`; una vez por mes `/revisar-objetivos`.

## Setup

Hace falta [Claude Code](https://www.anthropic.com/claude-code), Node 18 o más y Python 3.9 o más. Lo demás es opcional: `gh` (PRs), `rclone` (Drive), `wacli` (WhatsApp), `ffmpeg` (audio de reuniones).

```bash
git clone https://github.com/FacuVCanale/second-brain-system.git
cd second-brain-system
claude
```

Clonalo en una carpeta que tenga sólo repos (por ejemplo `~/code`): el logueo desde git y la limpieza semanal miran los que están al lado, y la limpieza le da a Claude lectura de toda esa carpeta.

Adentro de Claude Code, corré:

```
/onboarding
```

Primero te pregunta qué querés instalar: alcanza con «sólo el planner». Después te lleva por las preguntas para poblar `state/context.md`, `state/goals.md` y `state/tasks.md`. Con eso corré `/plan-hoy` y ya tenés tu primer plan. El vault, el agente y las fuentes están en la [instalación completa](setup.es.md).

Para el viewer (en otra terminal):

```bash
node viewer/serve.js
```

Y abrí http://localhost:5173.

### Setup manual (alternativa)

Si preferís editar los archivos vos:

```bash
cp examples/tasks.example.md state/tasks.md
cp examples/goals.example.md state/goals.md
cp examples/context.example.md state/context.md
cp examples/config.example.json state/config.json
cp examples/repo-map.example.json state/repo-map.json
cp examples/chats.example.txt state/chats.txt
```

Editá cada uno con tu data real. `repo-map.json` hace falta sólo si vas a loguear desde git, y `chats.txt`, sólo si usás WhatsApp.

### Si venías de cc-life-planner

Es el mismo planner, con la misma historia de git, y el link viejo redirige acá. En tu carpeta de siempre alcanza con `git pull` (para dejar el link nuevo: `git remote set-url origin https://github.com/FacuVCanale/second-brain-system.git`): tus datos, el sync y lo programado siguen igual, porque ninguna carpeta cambió de lugar. Si clonaste antes de que se reescribiera la historia (2026-12-31), `git pull` va a fallar y hay que clonar de nuevo:

- **Con Drive:** corré `./scripts/drive-sync.sh pull` en la carpeta vieja, y en la nueva `./scripts/drive-sync.sh resync`, sin copiar nada. Una copia queda con fecha de hoy y le ganaría a lo que otra máquina haya subido después.
- **Sin Drive:** copiá `state/`, `plans/`, `log/` y `reviews/`, y sacá la línea `"drive"` recién cuando lo configures.
- Lo programado y los enlaces a las skills apuntan a la carpeta vieja: rehacelos.

## La entrada

`/entrada` junta lo nuevo de cada fuente y lo manda al vault o al planner. Lo que no está instalado se saltea.

| Fuente | Qué necesita |
|---|---|
| Reuniones | la app Yogurt en la Mac: `input/yogurt.py` lee su base local, sin escribir |
| WhatsApp | [`wacli`](https://github.com/openclaw/wacli) vinculado, y `state/chats.txt` con los chats permitidos: `JID | nombre`, uno por línea (el JID sale de `wacli chats list`) |
| Calendario y mail | sus conectores en Claude Code; el mail, también desde Chrome |
| Inbox del vault y Bandeja | nada. Una reunión se reconoce como ya anotada por `yogurt: <id>` en el frontmatter de su nota |

`python3 input/entrada.py estado` dice hasta dónde se procesó cada una.

## Comandos

| Comando | Qué hace |
|---|---|
| `/onboarding` | Instala lo que falte y carga tus datos, paso a paso. Empezá por acá. |
| `/plan-hoy [adelantar] [YYYY-MM-DD]` | Contesta qué tenés que hacer; con `adelantar`, agrega qué podés adelantar. Escribe `plans/*.md` y `plans/*.json`. |
| `/panorama` | Cuenta cómo viene todo, no sólo el planner: lo que quedó sin resolver, lo de hoy y los próximos 7 días. No agenda. Junta tareas, calendario, vault, PRs y, si los configurás, chats y agentes (skill `panorama`). |
| `/entrada` | Procesa lo nuevo de todas las fuentes (reuniones, WhatsApp, calendario, mail, Inbox y Bandeja) y lo manda al vault o al planner (skill `entrada`). |
| `/procesar-inbox` | Vacía el `Inbox/` del vault: cada captura pasa a su persona, empresa, proyecto o reunión (skill `second-brain`). |
| `/capturar <texto>` | Ubica la acción en un milestone; confirma prioridades propuestas y respeta el tope. Lo que falta ubicar queda en `## Bandeja` de `tasks.md`. |
| `/archivar` | Archiva tareas hechas y milestones sin tareas abiertas que cumplieron su `cierra cuando:`; si no lo cumplieron, pregunta. |
| `/log [texto]` | Registra avance del día en `log/YYYY-MM-DD.json`. |
| `/revisar-semana` | Revisión semanal: avance vs objetivos, sugerencias para la semana siguiente. |
| `/revisar-objetivos` | Revisión mensual/trimestral de `goals.md`. |

## Skills

Las skills viven en `.claude/skills/` y contienen la metodología que Claude Code usa cuando se invoca cada comando. El formato del plan está en [plan-schema.md](../.claude/skills/planner-diario/references/plan-schema.md). El tablero conserva cinco secciones: fijos con hora, MUST-DO sin hora, carriles (vacíos salvo pedido de adelantar), alertas y próximos anclas.

Las tareas hechas se guardan con su línea en `state/tasks-archive.md`; los milestones cerrados, con encabezado y metadata completos. Los milestones pausados viven en `state/tasks-pausadas.md`. El detalle y la historia van a la nota del vault vinculada por `nota:`; su sección `## Tasks activas` se deriva de los milestones que la referencian. `task-module-map.json` es histórico y no interviene en las skills.

## Control y limpieza de tareas

- `python3 scripts/control-tareas.py` marca lo que quedó viejo en `state/tasks.md`: issues cerrados, PRs que nombran una tarea, `depende:` rotos, vencidas, esperas largas y milestones sin `cierra cuando:`. No usa LLM ni escribe nada. `/plan-hoy` lo corre al empezar.
- `scripts/limpieza-semanal.sh` (sólo macOS) corre los domingos a las 06:00 (en la `limpieza_zona` de `state/config.json`) y deja `reviews/limpieza-semanal-YYYY-MM-DD.md`; se aplica en el chat con la skill `limpieza-semanal`: lo ya hecho se cierra directo y el resto lo aprobás. Usa `claude -p` en sólo lectura, así que consume cuota. `--dry-run` dice qué decidiría ahora. Log en `~/Library/Logs/planner-limpieza-semanal.log`. En macOS se instala así, desde la raíz del repo (y se reinstala igual si lo moviste):

  ```bash
  mkdir -p ~/Library/LaunchAgents
  P=~/Library/LaunchAgents/com.cc-life-planner.limpieza-semanal.plist
  sed "s#__REPO__#$PWD#; s#__HOME__#$HOME#g" scripts/launchd/com.cc-life-planner.limpieza-semanal.plist > "$P"
  launchctl bootout gui/$(id -u)/com.cc-life-planner.limpieza-semanal 2>/dev/null
  launchctl bootstrap gui/$(id -u) "$P"
  ```
- Tests: `python3 -m unittest discover -s scripts/tests` y `node --test viewer`.

## Integración Google Calendar

`/plan-hoy` lee tus eventos del día vía MCP de Google Calendar (si está configurado) y los respeta como bloques inamovibles. Qué calendarios mira, y cuáles son de un equipo, se dice en `## Calendarios` de `state/context.md`. La primera vez que corrás, te va a pedir autenticar.

Las fechas de los archivos usan la hora de Buenos Aires (`America/Argentina/Buenos_Aires`, `-03:00`), fija en skills y scripts. Si vivís en otra zona, reemplazá las dos en todo el repo, y también los `3 * 3600 * 1000` de los `.js` (son esas tres horas, en milisegundos).

## Estructura

```
state/      tasks.md, goals.md, context.md,             (gitignored)
            tasks-archive.md, tasks-pausadas.md,
            config.json, repo-map.json,
            chats.txt, entrada.json
plans/      YYYY-MM-DD.{md,json}                        (gitignored)
log/        YYYY-MM-DD.{json,md}                        (gitignored)
reviews/    YYYY-WW.md, limpieza-semanal-*.md           (gitignored)
examples/   templates con data falsa                    (commiteado)
input/      entrada.py y un lector por fuente           (commiteado)
viewer/     server Node + frontend vanilla              (commiteado)
.claude/    commands + skills                           (commiteado)
```

## Privacidad

Todos los archivos con tu data personal (`state/`, `plans/`, `log/`, `reviews/`) están en `.gitignore`. El repo es público pero tu data nunca se sube. Sólo se commitean templates, código del viewer, y skills. Lo que las skills y los scripts necesitan saber de vos (calendarios, lugar, nombres de proyectos) lo leen de `state/`, no del código.

## Sync entre dispositivos (opcional)

Viene apagado (`"drive": false` en `state/config.json`). Con el setup hecho, la data operacional sincroniza por Google Drive vía rclone: `./scripts/drive-sync.sh pull` al empezar un workflow y `./scripts/drive-sync.sh push` al terminar. Las notas del vault viven en el vault; no hace falta mover la data operacional. Ver [`docs/SYNC.md`](SYNC.md).
