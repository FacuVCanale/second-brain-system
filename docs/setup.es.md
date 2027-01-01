[English](setup.en.md) · **Español**

# Instalación completa

Todo lo que uso para que el sistema funcione, en el orden en que conviene instalarlo.

**El atajo:** cloná el repo, abrí `claude` adentro y corré `/onboarding`. Mira qué tenés, instala lo que falta con vos y te hace las preguntas. Esta página es lo mismo, escrito: sirve para hacerlo a mano o para saber qué va a tocar antes de empezar.

Cada parte anda sin las que siguen. Con las cuatro primeras ya tenés un sistema que recuerda; las fuentes se suman de a una.

| | Parte | Qué te da | Hace falta |
|---|---|---|---|
| 1 | [Lo básico](#1-lo-básico) | el agente y este repo | sí |
| 2 | [El vault](#2-el-vault) | dónde queda lo que sabés | para `/entrada` |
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
| [Claude Code](https://code.claude.com/docs/en/setup) | el agente. Necesita un plan pago de Claude |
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

## 2. El vault

```bash
python3 scripts/setup.py vault
```

Arma `~/second-brain` listo para usar: las carpetas, una página de inicio, un mapa por contexto (trabajo, estudio, vida), las plantillas, el schema, dos chequeos y un enlace al planner. Uno nuevo queda con su propio historial de git. Si ya tenés un vault ahí, agrega sólo lo que falta y no toca ninguna nota tuya: con `--dry-run` ves la lista antes. Si ese vault no tenía git, te muestra el comando para que empiece a tenerlo: correlo, porque la copia en GitHub sale de ahí. Si ya tiene un `.gitignore`, le suma unas líneas para que no entren al historial el enlace al planner ni los archivos donde los plugins suelen guardar claves. Una vez armado, podés borrar lo que no uses: no lo vuelve a crear.

La ruta es fija. Si tu vault vive en otro lado, enlazalo antes: `ln -s "/ruta/a/tu/vault" ~/second-brain`.

**Adaptá el schema.** `~/second-brain/_meta/taxonomy.md` dice qué tipos de nota hay, con qué campos y con qué valores. Las listas son un ejemplo: cambialas por las tuyas una vez y después dejalas quietas. Es lo único que conviene pensar antes de arrancar.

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
python3 scripts/setup.py agente --dry-run
python3 scripts/setup.py agente
```

El primero muestra qué va a cambiar y el segundo lo hace. Toca cinco cosas de la configuración de Claude Code, y vale para todas tus sesiones, no sólo las de este repo:

| Qué | Para qué | Cómo se saltea |
|---|---|---|
| **Skills** | usar `entrada`, `panorama`, `second-brain`, `yogurt-os` y `escuchar-audios` desde cualquier carpeta. Son enlaces a este repo: con un `git pull` quedan al día | `--sin skills` |
| **Hooks** | dos avisos automáticos, abajo. Antes de tocar tu `settings.json`, deja una copia al lado | `--sin hooks` |
| **Mail** | que el agente no pueda mandar ni borrar mails por el conector de Gmail, en ninguna cuenta. Vale en la terminal y en el editor ([detalle](#calendario-y-mail)). Son reglas que van en el mismo `settings.json` | `--sin mail` |
| **MCP** | [`mcpvault`](https://github.com/bitbonsai/mcpvault), que le da al agente búsqueda y edición de notas | `--sin mcp` |
| **CLAUDE.md** | una sección al final, que le dice que el vault existe y cuándo abrirlo. También deja una copia | `--sin claude-md` |

Los dos hooks:

- **Al cerrar.** Si una sesión hizo un commit o un push, creó o mergeó un PR, o abrió tus chats o tu mail, y la nota de ese proyecto no cambió, la frena una vez y le dice al agente qué nota falta. Un merge avisa siempre, también el que hizo un subagente o el que terminó después de un `/clear`. Lo chico, como mucho cada dos horas, y con algo corriendo de fondo (otro agente, un servidor) espera hasta tres.
  - La nota se encuentra por el campo `repos:` de su encabezado.
  - Por un repo que ninguna nota nombra, avisa una vez por semana. Si no lleva nota, excluilo en `state/config.json`: `"vault_al_dia": {"sin_nota": ["el-repo"]}`.
  - Los chats que lee `/entrada` no cuentan, porque los anota ella.
- **Al editar una convención.** Si dejó de ser corta, le dice al agente qué mover a una lección.

Para sacar todo: borrá los cinco enlaces de `~/.claude/skills/`, las dos entradas de `settings.json` que nombran `vault-al-dia.py` y `check_conventions.py`, las reglas de `permissions.deny` que empiezan con `mcp__claude_ai_Gmail*`, la sección de `CLAUDE.md`, y corré `claude mcp remove --scope user second-brain`.

## 4. Tus datos

Abrí Claude Code en la carpeta del repo:

```bash
cd ~/code/second-brain-system
claude
```

Adentro, corré `/onboarding`. Te pregunta por tus proyectos, tus objetivos, tus horarios fijos y tu energía, y arma los archivos de `state/`. Podés contarle todo junto, en desorden. El modelo de proyectos, milestones y tareas está explicado en [PROYECTOS.md](PROYECTOS.md).

Después, `/plan-hoy` te arma el día y lo abre en el navegador.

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

Para llevar al vault un chat entero, con audios y fotos, está [`wa2vault`](https://github.com/FacuVCanale/wa2vault), que usa el mismo `wacli`. `/entrada` no lo necesita, porque guarda sólo lo que cambia algo.

### Calendario y mail

Se conectan en [claude.ai/customize/connectors](https://claude.ai/customize/connectors): Google Calendar, y Gmail o Microsoft 365. Si entraste a Claude Code con tu plan de Claude, y no con una clave de la API, aparecen solos; `/mcp` muestra cuáles están. En `state/context.md` se anota qué calendarios mirar y qué cuentas de mail leer.

**Más de una cuenta de Google.** En cada conector, «Add another account», una vez por cuenta. Está [en beta](https://claude.com/changelog/connect-multiple-google-accounts) para los planes Free, Pro y Max. Después abrí una sesión nueva y fijate en `/mcp` que estén todas.

**Lo que el agente puede hacer con tu mail.** El conector de Gmail también manda, tira a la papelera, marca spam, pisa borradores y crea filtros, que siguen escondiendo mails después de la sesión. `setup.py agente` le saca todo eso: le quedan leer, etiquetar, archivar y dejar borradores nuevos, que mandás vos.

Esas reglas corren en Claude Code 2.1.166 o más nuevo, en la terminal, VS Code y JetBrains. No corren en claude.ai, en las sesiones en la nube ni en la pestaña Code de la app de escritorio, donde el conector llega [con otro nombre](https://github.com/anthropics/claude-code/issues/92787). Tampoco cubren el conector de Microsoft 365, que [también puede mandar y borrar](https://claude.com/docs/connectors/microsoft/365).

**Sin conector.** Si tu mail no tiene, o son varias cuentas y no querés autorizarlas una por una, está la extensión [Claude in Chrome](https://code.claude.com/docs/en/chrome): el agente lo lee en tu navegador, con las sesiones que ya tenés abiertas. Ahí no corre ningún bloqueo: lo que lo frena es lo que le anotes. Para que la use, abrí Claude Code con `claude --chrome`. Anotalo en `## Entrada` de `state/context.md`, con las cuentas que puede abrir y «sólo leer». Abrir un mail lo marca como leído: si estaba sin leer, el agente lo vuelve a dejar así.

### Audios a texto

Con `uv` y `ffmpeg` ya está. La primera vez baja un modelo de unos 3 GB y después corre en tu máquina, sin mandar nada afuera. Se usa para notas de voz y para volver a escuchar el tramo dudoso de una reunión.

### Lo que anotás al pasar

No hay que instalar nada. En Claude Code, abierto en este repo, `/capturar <texto>`. Desde Obsidian, una nota en `Inbox/`.

## 6. Las copias

| Qué | Dónde | Cómo |
|---|---|---|
| El vault | un repo **privado** de GitHub | los tres comandos de abajo |
| Los datos del planner | tu Google Drive | [SYNC.md](SYNC.md), con `rclone` y una clave de Google que creás vos, gratis |

La copia del vault sube sólo lo que está commiteado. Por eso los dos primeros guardan lo que cambiaste desde que lo armaste, y el tercero crea el repo y lo sube:

```bash
git -C ~/second-brain add -A .
git -C ~/second-brain commit -m "Mi vault"
gh repo create second-brain --private --source ~/second-brain --remote origin --push
```

Hasta que hagas esto, todo vive en una sola máquina. El vault tiene cosas tuyas y de otra gente, así que el repo tiene que decir «Private». `python3 scripts/setup.py` te avisa si quedó público, y también si hay algo sin commitear o sin subir.

Opcional, en Mac: la [limpieza de los domingos](PLANNER.md#control-y-limpieza-de-tareas) te deja una propuesta de qué tareas cerrar, con la evidencia. Consume cuota de tu plan.

## 7. La primera vuelta

1. `python3 scripts/setup.py`: no tiene que quedar ninguna ✗ de lo que elegiste.
2. `/entrada`: la primera vez lee los últimos siete días. Mirá qué anotó y corregilo. Cada corrección queda como lección.
3. `/panorama`: cómo viene todo.
4. `/plan-hoy`: qué hacer hoy.

Con eso ya está. Mi día es `/plan-hoy` a la mañana, `/entrada` cuando se juntó algo y `/revisar-semana` los domingos.

## En una segunda máquina

Antes, en la primera, tienen que estar hechas [las copias](#6-las-copias): de ahí sale todo. El orden cambia, para no pisar lo que ya tenés:

1. [Lo básico](#1-lo-básico), igual.
2. El vault se clona, no se arma: `gh repo clone second-brain ~/second-brain`. Después, `python3 scripts/setup.py vault` le agrega lo que falte: el enlace al planner y, si lo armaste con una versión anterior, alguna línea del `.gitignore`. Los ajustes de los plugins se ponen de nuevo: no van al repo, porque ahí algunos guardan claves.
3. Los datos del planner bajan de Drive con el [«segundo dispositivo»](SYNC.md#setup-segundo-dispositivo--ej-la-mac) de SYNC.md, **antes** de crear nada en `state/`: un archivo recién hecho es más nuevo y le ganaría al tuyo.
4. `python3 scripts/setup.py agente`, y las fuentes. WhatsApp se vincula en cada máquina.

## Si algo no anda

| Pasa esto | Es esto |
|---|---|
| `command not found` con algo recién instalado | abrí otra terminal. Si es `claude`, falta la línea de `PATH` de [lo básico](#1-lo-básico) |
| `can't open file` con `scripts/setup.py` | no estás en la carpeta del repo: `cd ~/code/second-brain-system` |
| La página de inicio del vault muestra código en vez de tablas | falta Dataview, o no está activado |
| Las skills no aparecen | `/reload-skills`, o cerrá la sesión y abrí otra |
| `/entrada` dice que no hay vault | falta la parte 2, o tu vault no está en `~/second-brain` |
| `/entrada` dice que no pudo confirmar que WhatsApp quedó al día | casi siempre es una versión vieja, que WhatsApp rechaza: `brew upgrade wacli`. Si sigue, `wacli sync --once` muestra el error |
| WhatsApp pide vincular otra vez | `wacli auth` |
| Un grupo aparece sin nombre | `wacli groups refresh` |
| Una sesión no cierra y pide anotar algo | es el [primer hook](#3-el-agente), y ahí dice cómo excluir un repo |
| Moviste la carpeta del repo | corré `python3 scripts/setup.py vault` y después `python3 scripts/setup.py agente`: corrigen los enlaces y las rutas. Con Drive, además, `./scripts/drive-sync.sh resync`. La limpieza de los domingos se [instala de nuevo](PLANNER.md#control-y-limpieza-de-tareas) |

## Lo que uso alrededor

No es parte del sistema, pero se lleva bien. [Rex](https://www.superlogical.com/rex) (`brew install --cask rex-app`) es la terminal donde corro varios agentes a la vez: con un comando que los liste en `panorama.agentes` de `state/config.json`, `/panorama` también cuenta en qué anda cada uno. Y [Context7](https://context7.com) le da al agente la documentación al día de lo que esté programando.
