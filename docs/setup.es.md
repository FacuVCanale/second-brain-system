[English](setup.en.md) · **Español**

# Instalación completa

Todo lo que uso para que el sistema funcione, en el orden en que conviene instalarlo.

**El atajo:** cloná el repo, prendé [el modelo](#qué-modelo-lo-mueve), abrí `scripts/local.sh` adentro del repo (o `claude`, si usás Claude) y corré `/onboarding`. Mira qué tenés, instala lo que falta con vos y te hace las preguntas. Esta página es lo mismo, escrito: sirve para hacerlo a mano o para saber qué va a tocar antes de empezar.

Cada parte anda sin las que siguen. Con las cuatro primeras ya tenés un sistema que recuerda; las fuentes se suman de a una.

| | Parte | Qué te da | Hace falta |
|---|---|---|---|
| 1 | [Lo básico](#1-lo-básico) | el agente y este repo | sí |
| 2 | [El vault](#2-el-vault) | dónde queda lo que sabés | para `/intake` |
| 3 | [El agente](#3-el-agente) | que lo lea y lo mantenga desde cualquier carpeta | recomendado |
| 4 | [Tus datos](#4-tus-datos) | proyectos, objetivos y horarios | sí |
| 5 | [Las fuentes](#5-las-fuentes) | reuniones, chats, calendario y mail | las que quieras |
| 6 | [Las copias](#6-las-copias) | no perder nada si se rompe la máquina | recomendado |
| 7 | [La primera vuelta](#7-la-primera-vuelta) | ver que anda | sí |

Con el repo clonado, esto dice en cualquier momento qué está y qué falta. Sólo mira:

```bash
cd ~/code/second-brain-system
python3 scripts/setup.py
```

Los comandos de esta página que empiezan con `python3 scripts/` o `./scripts/` se corren siempre parado en esa carpeta.

> [!NOTE]
> Lo uso en una Mac con Apple Silicon, y los comandos son para eso. La limpieza semanal y la lectura de reuniones de Yogurt andan sólo en Mac. El resto debería andar en Linux, pero no lo probé. En Windows anda el planner; lo demás tampoco está probado.
>
> El sistema está en inglés, y el agente te contesta en el idioma en que le escribís: hablale en español. Tus datos pueden estar en español o en otro idioma, con una condición: los scripts encuentran por el nombre las palabras de `state/tasks.md` y los títulos de sección de las notas de proyecto (`## Current state`, `## Closing`, `## Learnings`, `## Active tasks`). Los leen en inglés y en español (`## Estado actual`, `## Cierre`, `## Aprendizajes`, `## Tasks activas`); para otro idioma, sumá los tuyos a `vocabulary.json`.

## 1. Lo básico

Hace falta [Homebrew](https://brew.sh).

```bash
brew install git node python uv ffmpeg gh rclone
curl -fsSL https://claude.ai/install.sh | bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
```

La última línea hace falta porque `claude` queda en una carpeta donde la terminal de una Mac nueva no busca. Abrí otra terminal, para que encuentre lo recién instalado, y seguí:

```bash
gh auth login
git config --global user.name "Tu nombre"
git config --global user.email "tu@mail.com"
```

| Programa | Para qué |
|---|---|
| [Claude Code](https://code.claude.com/docs/en/setup) | el agente. Lo que cuesta depende de [qué modelo lo mueve](#qué-modelo-lo-mueve) |
| `git` y `gh` | el historial del vault y su copia privada en GitHub |
| `node` y `python` | el visor y los scripts. Al planner le alcanza con Node 18; la conexión del agente con el vault pide 22.12 o más |
| `uv` y `ffmpeg` | pasar audios a texto. Si no te interesa, no los instales |
| `rclone` | la copia del planner en Google Drive |

Cloná el repo en una carpeta que tenga sólo repos: la limpieza semanal, que es opcional, puede leer todo lo que esté al lado. Que no sea una carpeta temporal, porque el agente queda enlazado ahí.

```bash
mkdir -p ~/code && cd ~/code
git clone https://github.com/FacuVCanale/second-brain-system.git
cd second-brain-system
```

Si vas a guardar cambios tuyos en el sistema, hacé un fork y cloná el tuyo. **Si no vivís en Buenos Aires, lo vas a necesitar**: la zona horaria está escrita en el código y [hay que cambiarla](#4-tus-datos).

### Qué modelo lo mueve

Claude Code es el agente: el programa que lee y escribe tus archivos. El modelo es con lo que piensa, y hay dos maneras de tener uno. Todo lo demás de esta página es igual con los dos, y podés cambiar de una sesión a la otra.

| | Un modelo en tu máquina (recomendado) | Claude |
|---|---|---|
| A quién le llega lo que lee | a nadie: el modelo corre en tu máquina. [Las copias](#6-las-copias) van aparte, y son opcionales | a Anthropic |
| Qué cuesta | nada por mes | un plan pago, o una cuenta de la API |
| Qué necesita | memoria: yo lo probé en una Mac con 48 GB. Por el tamaño del modelo, debería alcanzar con una Mac de 32 GB o una placa de video de 24 GB | internet |
| Reuniones, WhatsApp, el vault, tareas y planes | sí | sí |
| Calendario y mail | no: los conectores de Claude y su extensión de Chrome piden una cuenta de Claude | sí |
| Buscar en la web | no | sí |
| La limpieza semanal | no: llama a Claude | sí |
| Retomar una sesión cerrada, y el aviso de anotar lo que falta, que la lee | no: la conversación no se guarda | sí |

**Recomiendo el de tu máquina**, porque este sistema lee cosas que no le darías a nadie: lo que se dijo en una reunión, tus chats, qué debés y a quién. El precio es que tarda más y se equivoca más: [qué esperar](#qué-esperar-de-un-modelo-local).

#### Con un modelo en tu máquina

[llama.cpp](https://github.com/ggml-org/llama.cpp) corre el modelo y habla el mismo idioma que Claude Code. La primera vez, esto baja unos 16 GB. Dejalo abierto:

```bash
brew install llama.cpp
llama-server -hf google/gemma-4-26B-A4B-it-qat-q4_0-gguf --alias gemma-4-26b -c 65536 -np 1 --reasoning-budget 1024 --port 8080
```

En otra terminal, en la carpeta del repo:

```bash
scripts/local.sh
```

Es el mismo `claude`, apuntado a ese servidor sólo por esa sesión: no toca tu configuración y acepta los mismos argumentos, menos `--settings`. No pide cuenta. De acá en adelante, donde esta página dice `claude`, usá `scripts/local.sh`; desde otra carpeta, con la ruta completa (`~/code/second-brain-system/scripts/local.sh`, si lo clonaste ahí). `claude` a secas sigue siendo Claude.

Sin el script, a mano, hay dos trampas. Claude Code supone que un modelo que no conoce tiene un millón de tokens de contexto, así que nunca hace lugar y la sesión se rompe. Y algunos de sus pedidos de fondo van a otros nombres de modelo, que tu servidor no tiene. El script resuelve los dos. También deja la conversación afuera de tu proxy y de tu OpenTelemetry, si los tenés, y apaga la telemetría, los reportes de error y las actualizaciones automáticas: corré `claude update` cada tanto. Te pregunta antes de cada cambio, porque el modo automático necesita un modelo de Claude. Y no guarda la conversación, porque lo que queda en `~/.claude`, `claude` a secas lo puede leer después y mandárselo a Anthropic. Por eso Claude Code avisa «Transcript saving is off»: dejalo así. Una sesión local, entonces, no se retoma una vez cerrada; lo que importa ya está en el vault y en el planner. Pueden quedar ahí algunos pedazos sueltos: un plan, copias de los archivos que editó, el título de un subagente y, con `--bg`, lo que le pediste. `claude` no los manda solo. Lo que el script no puede ver es lo que le agregaste vos a Claude Code: un hook o un servidor MCP que manda cosas afuera también lo hace acá.

`-c 65536` es el contexto. Las instrucciones del sistema y las de Claude Code ocupan unos 20.000 tokens antes de que escribas nada, así que con menos de 64.000 se queda corto enseguida.

**Con otro servidor.** Estos dos salen de su documentación ([LM Studio](https://lmstudio.ai/docs/integrations/claude-code), [Ollama](https://docs.ollama.com/integrations/claude-code)); yo sólo probé llama.cpp. No avisan cuánto contexto tiene el modelo, y el script supone 64.000: si lo cargás con otra cantidad, sumá `LOCAL_CONTEXT=` con el número.

| Servidor | Cómo se prende | Cómo se abre el sistema |
|---|---|---|
| LM Studio | `lms server start --port 1234`, con un modelo cargado con 64.000 tokens de contexto | `LOCAL_URL=http://localhost:1234 scripts/local.sh`. Si muestra varios modelos, sumá `LOCAL_MODEL=` con el que cargaste |
| Ollama | `OLLAMA_CONTEXT_LENGTH=64000 ollama serve` y, la primera vez, `ollama pull qwen3.5` en otra terminal. Sin lo primero, en casi todas las máquinas le da al modelo 4.000 o 32.000 y corta el resto | `LOCAL_URL=http://localhost:11434 LOCAL_MODEL=qwen3.5 scripts/local.sh` |

#### Qué esperar de un modelo local

Corrí los cuatro comandos de todos los días con este modelo en una Mac con M5 Pro y 48 GB, con la red cortada salvo el servidor del propio modelo. Los datos eran inventados: el ejemplo del planner, y un vault con un proyecto y una reunión esperando en el Inbox. No lo probé con WhatsApp, con reuniones grabadas en Yogurt ni con imágenes.

- **`/capture`**, 1 minuto. Anotó la tarea en su lugar, con la fecha bien.
- **`/intake`**, 4 minutos. Hizo las notas de la reunión, la persona y la empresa, con lo que se decidió, archivó la captura y dejó la tarea. Pero no actualizó la nota del proyecto, que quedó con la fecha vieja de la demo, y le erró por uno al día de la tarea.
- **`/overview`**, menos de 2 minutos. Las tareas, las fechas y lo que esperaba de otros, bien. Se olvidó de la demo, que estaba sólo en el vault.
- **`/plan-today`**, 5 minutos. Las tareas correctas, en el orden correcto.

Esa fue la mejor de varias vueltas. En las anteriores se trabó repitiendo lo mismo, o puso las notas en la carpeta equivocada. Por eso el comando de arriba limita cuánto piensa, y `scripts/local.sh` cuánto escribe por vez.

Así que leé lo que escribe, sobre todo las fechas y las notas de proyecto: el historial de git del vault muestra cada cambio. Si en tu máquina entra un modelo más grande, probalo cambiando el nombre en el comando; yo no probé otros.

Anthropic [no da soporte](https://code.claude.com/docs/en/llm-gateway) a usar Claude Code con modelos que no son Claude. Si una actualización lo rompe, esta es la parte que deja de andar; tus archivos no dependen de eso.

#### Con Claude

Corré `claude` en la carpeta del repo y entrá con tu cuenta. Pide un [plan Pro o más, o una cuenta de la API](https://code.claude.com/docs/en/setup); el plan gratis no lo incluye. Es más capaz, lee también tu calendario y tu mail, y es con el que más se usó este sistema.

## 2. El vault

```bash
python3 scripts/setup.py vault
```

Arma `~/second-brain` listo para usar: las carpetas, una página de inicio, un mapa por contexto (trabajo, estudio, vida), las plantillas, el schema, dos chequeos y un enlace al planner. Uno nuevo queda con su propio historial de git. Si ya tenés un vault ahí, agrega sólo lo que falta y no toca ninguna nota tuya: con `--dry-run` ves la lista antes. Si ese vault no tenía git, te muestra el comando para que empiece a tenerlo: correlo, porque la copia en GitHub sale de ahí. Si ya tiene un `.gitignore`, le suma unas líneas para que no entren al historial el enlace al planner ni los archivos donde los plugins suelen guardar claves. Una vez armado, podés borrar lo que no uses: no lo vuelve a crear.

La ruta es fija. Si tu vault vive en otro lado, enlazalo antes: `ln -s "/ruta/a/tu/vault" ~/second-brain`.

**Adaptá el schema.** `~/second-brain/_meta/taxonomy.md` dice qué tipos de nota hay, con qué campos y con qué valores. Está en inglés; para leerlo en español está la [traducción](schema.es.md). Las listas son un ejemplo: cambialas por las tuyas una vez y después dejalas quietas. Es lo único que conviene pensar antes de arrancar.

**Obsidian**, para verlo y editarlo vos. El agente no lo necesita.

```bash
brew install --cask obsidian
```

Abrí `~/second-brain` con «Open folder as vault». En Settings → Community plugins, activalos e instalá estos cuatro:

| Plugin | Para qué | Qué configurar |
|---|---|---|
| [Dataview](https://obsidian.md/plugins?id=dataview) | las tablas que se llenan solas. Sin éste, la página de inicio muestra código | nada |
| [Templater](https://obsidian.md/plugins?id=templater-obsidian) | crear una nota desde una plantilla | «Template folder location»: `Templates` |
| [Tasks](https://obsidian.md/plugins?id=obsidian-tasks-plugin) | juntar los pendientes de las reuniones | nada |
| [Git](https://obsidian.md/plugins?id=obsidian-git) | guardar automáticamente lo que editás a mano | «Auto commit-and-sync interval»: 10, y «Pull on startup» prendido. Instalalo después de [la copia en GitHub](#6-las-copias): sin ella, pide un destino a cada rato |

## 3. El agente

```bash
python3 scripts/setup.py agent --dry-run
python3 scripts/setup.py agent
```

El primero muestra qué va a cambiar y el segundo lo hace. Toca cinco cosas de la configuración de Claude Code, y vale para todas tus sesiones, no sólo las de este repo:

| Qué | Para qué | Cómo se saltea |
|---|---|---|
| **Skills** | usar `intake`, `overview`, `second-brain`, `yogurt-os` y `transcribe-audio` desde cualquier carpeta. Son enlaces a este repo: con un `git pull` quedan al día | `--skip skills` |
| **Hooks** | dos avisos automáticos, abajo. Antes de tocar tu `settings.json`, deja una copia al lado | `--skip hooks` |
| **Mail** | que el agente no pueda mandar ni borrar mails por el conector de Gmail, en ninguna cuenta. Vale en la terminal y en el editor ([detalle](#calendario-y-mail)). Son reglas que van en el mismo `settings.json` | `--skip mail` |
| **MCP** | [`mcpvault`](https://github.com/bitbonsai/mcpvault), que le da al agente búsqueda y edición de notas | `--skip mcp` |
| **CLAUDE.md** | una sección al final, que le dice que el vault existe y cuándo abrirlo. También deja una copia | `--skip claude-md` |

Los dos hooks:

- **Al cerrar.** Si una sesión hizo un commit o un push, creó o mergeó un PR, o abrió tus chats o tu mail, y la nota de ese proyecto no cambió, la frena una vez y le dice al agente qué nota falta. Un merge avisa siempre, también el que hizo un subagente o el que terminó después de un `/clear`. Por lo chico, avisa como mucho una vez cada dos horas. Si hay algo corriendo de fondo (otro agente, un servidor), espera hasta tres.
  - La nota se encuentra por el campo `repos:` de su encabezado.
  - Por un repo que ninguna nota nombra, avisa una vez por semana. Si no lleva nota, excluilo en `state/config.json`: `"vault_up_to_date": {"no_note": ["el-repo"]}`.
  - Los chats que lee `/intake` no cuentan, porque los anota ella.
- **Al editar una convención.** Si dejó de ser corta, le dice al agente qué mover a una lección.

Para sacar todo: borrá los cinco enlaces de `~/.claude/skills/`, las dos entradas de `settings.json` que nombran `vault-up-to-date.py` y `check_conventions.py`, las reglas de `permissions.deny` que empiezan con `mcp__claude_ai_Gmail*`, la sección de `CLAUDE.md`, y corré `claude mcp remove --scope user second-brain`.

## 4. Tus datos

Abrí Claude Code en la carpeta del repo:

```bash
cd ~/code/second-brain-system
claude
```

Adentro, corré `/onboarding`. Te pregunta por tus proyectos, tus objetivos, tus horarios fijos y tu energía, y arma los archivos de `state/`. Podés contarle todo junto, en desorden. El modelo de proyectos, milestones y tareas está explicado en [PROJECTS.md](PROJECTS.md), en inglés.

Después, `/plan-today` te arma el día y lo abre en el navegador.

**Si no vivís en Buenos Aires**, pedile al agente que cambie la zona horaria antes de empezar a cargar datos. Está escrita en el código: `America/Argentina/Buenos_Aires` y `-03:00` en todo el repo, y `3 * 3600 * 1000` en los `.js`. `-03:00` y `3 * 3600 * 1000` son un desfase fijo: donde hay horario de verano, quedan una hora corridos parte del año. El cambio toca muchos archivos del repo, así que hacelo en un fork tuyo: queda guardado para tu otra máquina, y cuando traigas novedades de acá puede haber conflictos.

## 5. Las fuentes

Cada una es opcional, y la que no está se saltea sin error.

### Reuniones: Yogurt

[Yogurt](https://yogurt.so) graba la reunión, la transcribe en tu máquina y guarda el audio. En Mac necesita Apple Silicon y macOS 14.4 o más. También hay versión para Windows y Linux, pero este repo sólo sabe leer la de Mac.

```bash
brew install --cask yogurt
```

La primera grabación pide los permisos de micrófono y de audio del sistema. No hay que conectar nada más: el sistema lee lo que la app guarda en el disco, sin escribirlo. Con «procesá la última reunión», la skill `yogurt-os` arma la nota desde el transcript, no desde el resumen de la app, y actualiza tus tareas.

Opcional: en Settings → AI apps se conecta la app con Claude Code. Si además prendés «Let AI apps make changes», el agente archiva cada reunión en su carpeta.

Avisale a la gente que estás grabando. En muchos lugares es obligatorio.

### WhatsApp: wacli

[`wacli`](https://github.com/openclaw/wacli) se vincula como WhatsApp Web y guarda una copia de los mensajes en tu máquina. En Mac pide macOS 15 o más.

```bash
brew install openclaw/tap/wacli
wacli auth
```

Escaneá el QR desde el teléfono, en Dispositivos vinculados. Después elegí qué chats puede leer el agente: `/onboarding` te muestra la lista y arma `state/chats.txt`. De los que no están ahí, sólo sabe que tuvieron movimiento.

> [!WARNING]
> `wacli` no es oficial. Usarlo puede ir contra los términos de WhatsApp y, aunque para leer lo propio el riesgo es bajo, te podrían restringir la cuenta. Además, la copia local trae todos los chats que WhatsApp sincronice, no sólo los de tu lista: el límite es para el agente.

Para llevar al vault un chat entero, con audios y fotos, está [`wa2vault`](https://github.com/FacuVCanale/wa2vault), que usa el mismo `wacli`. `/intake` no lo necesita, porque guarda sólo lo que cambia algo.

### Calendario y mail

Sólo con [Claude como modelo](#qué-modelo-lo-mueve). Con uno local, `/intake` los saltea; lo que importe de un mail se puede pegar en el chat.

Se conectan en [claude.ai/customize/connectors](https://claude.ai/customize/connectors): Google Calendar, y Gmail o Microsoft 365. Si entraste a Claude Code con tu plan de Claude, y no con una clave de la API, aparecen solos; `/mcp` muestra cuáles están. En `state/context.md` se anota qué calendarios mirar y qué cuentas de mail leer.

**Más de una cuenta de Google.** En cada conector, «Add another account», una vez por cuenta. Está [en beta](https://claude.com/changelog/connect-multiple-google-accounts) para los planes Free, Pro y Max. Después abrí una sesión nueva y fijate en `/mcp` que estén todas.

**Lo que el agente puede hacer con tu mail.** El conector de Gmail también manda, tira a la papelera, marca spam, pisa borradores y crea filtros, que siguen escondiendo mails después de la sesión. `setup.py agent` le saca todo eso: le quedan leer, etiquetar, archivar y dejar borradores nuevos, que mandás vos.

Esas reglas corren en Claude Code 2.1.166 o más nuevo, en la terminal, VS Code y JetBrains. No corren en claude.ai, en las sesiones en la nube ni en la pestaña Code de la app de escritorio, donde el conector llega [con otro nombre](https://github.com/anthropics/claude-code/issues/92787). Tampoco cubren el conector de Microsoft 365, que [también puede mandar y borrar](https://claude.com/docs/connectors/microsoft/365).

**Sin conector.** Si tu mail no tiene, o son varias cuentas y no querés autorizarlas una por una, está la extensión [Claude in Chrome](https://code.claude.com/docs/en/chrome): el agente lo lee en tu navegador, con las sesiones que ya tenés abiertas. Ahí no corre ningún bloqueo: lo que lo frena es lo que le anotes. Para que la use, abrí Claude Code con `claude --chrome`. Anotalo en `## Intake` de `state/context.md`, con las cuentas que puede abrir y «sólo leer». Abrir un mail lo marca como leído: si estaba sin leer, el agente lo vuelve a dejar así.

### Audios a texto

Con `uv` y `ffmpeg` ya está. La primera vez baja un modelo de unos 3 GB y después corre en tu máquina, sin mandar nada afuera. Detecta el idioma; si en uno corto le erra, se lo fijás con `--lang es`. Se usa para notas de voz y para volver a escuchar el tramo dudoso de una reunión.

### Lo que anotás al pasar

No hay que instalar nada. En Claude Code, abierto en este repo, `/capture <texto>`. Desde Obsidian, una nota en `Inbox/`.

## 6. Las copias

| Qué | Dónde | Cómo |
|---|---|---|
| El vault | un repo **privado** de GitHub | los tres comandos de abajo |
| Los datos del planner | tu Google Drive | [SYNC.md](SYNC.md), en inglés, con `rclone` y una clave de Google que creás vos, gratis |

La copia del vault sube sólo lo que está commiteado. Por eso los dos primeros guardan lo que cambiaste desde que lo armaste, y el tercero crea el repo y lo sube:

```bash
git -C ~/second-brain add -A .
git -C ~/second-brain commit -m "Mi vault"
gh repo create second-brain --private --source ~/second-brain --remote origin --push
```

Hasta que hagas esto, todo vive en una sola máquina. El vault tiene cosas tuyas y de otra gente, así que el repo tiene que decir «Private». `python3 scripts/setup.py` te avisa si quedó público, y también si hay algo sin commitear o sin subir.

Opcional, en Mac: la [limpieza de los domingos](PLANNER.md#checking-and-cleaning-up-tasks) te deja una propuesta de qué tareas cerrar, con la evidencia. Llama a Claude y consume cuota de tu plan, así que dejala afuera si sólo usás un modelo local.

## 7. La primera vuelta

1. `python3 scripts/setup.py`: no tiene que quedar ninguna ✗ de lo que elegiste.
2. `/intake`: la primera vez lee los últimos siete días. Mirá qué anotó y corregilo. Cada corrección queda como lección.
3. `/overview`: cómo viene todo.
4. `/plan-today`: qué hacer hoy.

Con eso ya está. Mi día es `/plan-today` a la mañana, `/intake` cuando se juntó algo y `/review-week` los domingos.

## En una segunda máquina

Antes, en la primera, tienen que estar hechas [las copias](#6-las-copias): de ahí sale todo. El orden cambia, para no pisar lo que ya tenés:

1. [Lo básico](#1-lo-básico), igual.
2. El vault se clona, no se arma: `gh repo clone second-brain ~/second-brain`. Después, `python3 scripts/setup.py vault` le agrega lo que falte: el enlace al planner y, si lo armaste con una versión anterior, alguna línea del `.gitignore`. Los ajustes de los plugins se ponen de nuevo: no van al repo, porque ahí algunos guardan claves.
3. Los datos del planner bajan de Drive con la parte [«second device»](SYNC.md#setup-second-device-eg-the-mac) de SYNC.md, **antes** de crear nada en `state/`: un archivo recién hecho es más nuevo y le ganaría al tuyo.
4. `python3 scripts/setup.py agent`, y las fuentes. WhatsApp se vincula en cada máquina.

## Si algo no anda

| Pasa esto | Es esto |
|---|---|
| `command not found` con algo recién instalado | abrí otra terminal. Si es `claude`, falta la línea de `PATH` de [lo básico](#1-lo-básico) |
| `can't open file` con `scripts/setup.py` | no estás en la carpeta del repo: `cd ~/code/second-brain-system` |
| La página de inicio del vault muestra código en vez de tablas | falta Dataview, o no está activado |
| Las skills no aparecen | `/reload-skills`, o cerrá la sesión y abrí otra |
| `/intake` dice que no hay vault | falta la parte 2, o tu vault no está en `~/second-brain` |
| `/intake` dice que no pudo confirmar que WhatsApp quedó al día | casi siempre es una versión vieja, que WhatsApp rechaza: `brew upgrade wacli`. Si sigue, `wacli sync --once` muestra el error |
| WhatsApp pide vincular otra vez | `wacli auth` |
| Un grupo aparece sin nombre | `wacli groups refresh` |
| Una sesión no cierra y pide anotar algo | es el [primer hook](#3-el-agente), y ahí dice cómo excluir un repo |
| Moviste la carpeta del repo | corré `python3 scripts/setup.py vault` y después `python3 scripts/setup.py agent`: corrigen los enlaces y las rutas. Con Drive, además, `./scripts/drive-sync.sh resync`. La limpieza de los domingos se [instala de nuevo](PLANNER.md#checking-and-cleaning-up-tasks) |

## Lo que uso alrededor

No es parte del sistema, pero se lleva bien. [Rex](https://www.superlogical.com/rex) (`brew install --cask rex-app`) es la terminal donde corro varios agentes a la vez: con un comando que los liste en `overview.agents` de `state/config.json`, `/overview` también cuenta en qué anda cada uno. Y [Context7](https://context7.com) le da al agente la documentación al día de lo que esté programando.
