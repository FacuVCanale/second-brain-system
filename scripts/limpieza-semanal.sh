#!/bin/bash
# Limpieza semanal de tareas: los domingos a las 06:00 deja en reviews/ una propuesta de qué
# cerrar, actualizar o fusionar, que se aplica en el chat. No edita state/.
#
# La llama launchd cada hora (plantilla en scripts/launchd/); la compuerta decide.
# Corre si la última corrida buena es anterior al último domingo 06:00: así se recupera si la Mac dormía.
# La hora es la de `limpieza_zona` en state/config.json, y no importa en qué zona esté la Mac.
# Sin marca (recién instalada) espera al próximo domingo.
#
#   scripts/limpieza-semanal.sh              # lo que corre launchd
#   scripts/limpieza-semanal.sh --dry-run    # dice qué decide la compuerta y no toca nada
#   LIMPIEZA_AHORA='2026-12-20 06:01' scripts/limpieza-semanal.sh --dry-run   # hora fingida, en esa zona
#
# Log: ~/Library/Logs/planner-limpieza-semanal.log. Las demás variables LIMPIEZA_* son para los tests.
# bash 3.2 (el de macOS).
set -uo pipefail

# launchd no trae el PATH del usuario: gh, rclone y python3 suelen estar en homebrew; claude, en ~/.local/bin.
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin"

REPO="${LIMPIEZA_REPO:-$(cd "$(dirname "$0")/.." && pwd -P)}"
# La carpeta donde están los repos: Claude la puede leer entera. Si este repo está suelto en el home, sólo este repo.
CODIGO="${LIMPIEZA_CODIGO:-$(dirname "$REPO")}"
case "$CODIGO" in "$HOME"|"$(cd "$HOME" && pwd -P)"|/) CODIGO="$REPO" ;; esac
VAULT="${LIMPIEZA_VAULT:-$HOME/second-brain}"
CACHE="${LIMPIEZA_CACHE:-$HOME/.cache/planner-limpieza}"
LOG="${LIMPIEZA_LOG:-$HOME/Library/Logs/planner-limpieza-semanal.log}"
CLAUDE="${LIMPIEZA_CLAUDE:-$(command -v claude || echo "$HOME/.local/bin/claude")}"
OSASCRIPT="${LIMPIEZA_OSASCRIPT:-/usr/bin/osascript}"
MARCA="$CACHE/ultima"          # epoch del inicio de la última corrida buena
FALLOS="$CACHE/fallos"         # "<ciclo> <n>": corridas de claude fallidas en este ciclo
LOCK="$CACHE/lock"
MAX_FALLOS=3                   # cada intento gasta tokens: no reintentar cada hora para siempre
TOPE_CLAUDE=5400               # segundos

# Sin config, o sin esa clave, vale la zona por defecto del planner.
ZONA="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1])).get("limpieza_zona", ""))' \
  "$REPO/state/config.json" 2>/dev/null)"
ZONA="${ZONA:-America/Argentina/Buenos_Aires}"
en_zona() { TZ="$ZONA" /bin/date "$@"; }

DRY=0
case "${1:-}" in
  '') ;;
  --dry-run) DRY=1 ;;
  *) echo "uso: limpieza-semanal.sh [--dry-run]" >&2; exit 64 ;;
esac

if [ -n "${LIMPIEZA_AHORA:-}" ]; then
  if [ "$DRY" = 0 ] && [ -z "${LIMPIEZA_REPO:-}" ]; then
    echo "LIMPIEZA_AHORA sólo vale con --dry-run: con hora fingida no se corre de verdad" >&2
    exit 64
  fi
  AHORA="$(en_zona -j -f '%Y-%m-%d %H:%M:%S' "$LIMPIEZA_AHORA:00" +%s)" || exit 64
else
  AHORA="$(/bin/date +%s)"
fi

# ---------- compuerta ----------

# Epoch del último domingo 06:00 que ya pasó.
ultimo_domingo() {
  local dia atras
  dia="$(en_zona -r "$1" +%u)"        # 1 = lunes … 7 = domingo
  atras=$((dia % 7))
  if [ "$dia" = 7 ] && [ "$(en_zona -r "$1" +%H)" -lt 6 ]; then atras=7; fi
  en_zona -r "$1" -v-"${atras}"d -v6H -v0M -v0S +%s
}

CICLO="$(ultimo_domingo "$AHORA")"
HOY="$(en_zona -r "$AHORA" +%Y-%m-%d)"
ULTIMA=""
if [ -f "$MARCA" ]; then
  read -r ULTIMA < "$MARCA" || true
  case "$ULTIMA" in ''|*[!0-9]*) ULTIMA="" ;; esac
fi

if [ -n "$ULTIMA" ]; then
  if [ "$ULTIMA" -lt "$CICLO" ]; then DECISION=corre; else DECISION=no; fi
elif [ "$HOY" = "$(en_zona -r "$CICLO" +%Y-%m-%d)" ]; then
  DECISION=corre                      # sin marca, pero hoy es el domingo que toca
else
  DECISION=sembrar                    # recién instalada: la primera es el próximo domingo
fi

legible() { en_zona -r "$1" '+%a %Y-%m-%d %H:%M %Z'; }

if [ "$DRY" = 1 ]; then
  echo "ahora:            $(legible "$AHORA")"
  echo "último domingo:   $(legible "$CICLO")"
  if [ -n "$ULTIMA" ]; then echo "última corrida:   $(legible "$ULTIMA")"; else echo "última corrida:   sin marca"; fi
  case "$DECISION" in
    corre)   echo "decisión:         CORRE" ;;
    no)      echo "decisión:         NO CORRE (ya se hizo la de esta semana)" ;;
    sembrar) echo "decisión:         NO CORRE (recién instalada: espera al próximo domingo)" ;;
  esac
  exit 0
fi

mkdir -p "$CACHE" "$(dirname "$LOG")"
exec >> "$LOG" 2>&1
log() { echo "[$(/bin/date '+%Y-%m-%d %H:%M:%S %Z')] $*"; }

if [ "$DECISION" = no ]; then exit 0; fi
if [ "$DECISION" = sembrar ]; then
  echo "$AHORA" > "$MARCA"
  log "sin marca: instalada hoy, la primera limpieza es el próximo domingo 06:00"
  exit 0
fi

INTENTOS=0
if [ -f "$FALLOS" ]; then
  read -r c n < "$FALLOS" || true
  if [ "${c:-}" = "$CICLO" ]; then INTENTOS="${n:-0}"; fi
fi
if [ "$INTENTOS" -ge "$MAX_FALLOS" ]; then exit 0; fi   # ya avisó al llegar al tope

# ---------- lock ----------

if ! mkdir "$LOCK" 2>/dev/null; then
  duenio="$(cat "$LOCK/pid" 2>/dev/null)"
  if [ -n "$duenio" ] && ps -p "$duenio" -o command= 2>/dev/null | grep -q limpieza-semanal; then
    log "ya hay una corrida en curso (pid $duenio)"
    exit 0
  fi
  log "lock huérfano (pid ${duenio:-?}): lo tomo"
  rm -rf "$LOCK"
  mkdir "$LOCK" || exit 1
fi
echo $$ > "$LOCK/pid"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/planner-limpieza.XXXXXX")"
trap 'rm -rf "$LOCK" "$TMP"' EXIT

notificar() {  # título, texto
  "$OSASCRIPT" -e 'on run argv' -e 'display notification (item 2 of argv) with title (item 1 of argv)' \
    -e 'end run' "$1" "$2" || log "no pude mostrar la notificación"
}

fallar() {
  log "FALLÓ: $1"
  notificar "Limpieza semanal: falló" "$1. Log: $LOG"
  exit 1
}

# rclone escribe miles de líneas de progreso: al log va sólo el final, y sólo si falla.
sincronizar() {
  ./scripts/drive-sync.sh "$1" > "$TMP/sync.txt" 2>&1 && return 0
  tail -n 40 "$TMP/sync.txt"
  return 1
}

cd "$REPO" || fallar "no existe $REPO"
log "arranca la limpieza del ciclo $(legible "$CICLO")"

sincronizar pull || fallar "drive-sync pull"

# Si la propuesta de este ciclo ya está escrita (falló el push), no se vuelve a gastar en claude.
SALIDA=""
for f in reviews/limpieza-semanal-????-??-??.md; do
  [ -f "$f" ] || continue
  d="${f#reviews/limpieza-semanal-}"; d="${d%.md}"
  if [ ! "$d" \< "$(en_zona -r "$CICLO" +%Y-%m-%d)" ]; then SALIDA="$f"; fi
done

if [ -n "$SALIDA" ]; then
  log "la propuesta ya estaba escrita: $SALIDA"
else
  python3 scripts/control-tareas.py --json > "$TMP/control.json" || fallar "control-tareas.py"

  # Encargo: el alcance y las alertas van en el prompt, así claude no vuelve a calcularlos.
  python3 - "$TMP" "$HOY" "$CODIGO" "$VAULT" <<'PY' || fallar "no pude armar el encargo"
import json, pathlib, re, sys
tmp, hoy = pathlib.Path(sys.argv[1]), sys.argv[2]
codigo, vault = sys.argv[3], sys.argv[4]
r = json.loads((tmp / "control.json").read_text())
alcance = [m for m in r["milestones"] if m["prioridad"] in ("tengo que", "debería")
           and not re.match(r"(pausado|cerrado|en pausa)", m["estado"])]
if not alcance:
    sys.exit("ningún milestone `tengo que` ni `debería` en tasks.md")
(tmp / "ids.txt").write_text("\n".join(i for m in alcance for i in [m["id"] or m["nombre"]] + m["tareas"]))
l = ["Leé `.claude/skills/limpieza-semanal/SKILL.md` y hacé su sección «Generar la propuesta», entera.",
     "Hoy es %s. Tu respuesta final es el cuerpo del archivo, sin frontmatter ni saludo." % hoy,
     "Repos: `%s/<repo>`. Vault: `%s`." % (codigo, vault), "",
     "## Alcance (cada id lleva veredicto)", ""]
for m in alcance:
    cierre = m["cierra_cuando"] or "NO TIENE"
    if cierre.startswith("—"):
        cierre = "sin cierre por decisión del usuario, no propongas uno"
    l.append("- %s (%s, %s; cierra cuando: %s): %s" % (m["id"], m["prioridad"], m["estado"],
             cierre, ", ".join(m["tareas"]) or "sin tareas abiertas"))
l += ["", "## Alertas de control-tareas.py de recién", ""]
l += ["- " + a["texto"] for a in r["alertas"]] + ["- (no se pudo mirar) " + n for n in r["notas"]]
(tmp / "encargo.md").write_text("\n".join(l) + "\n")
PY

  # Sólo lectura. --restricted ignora los settings del usuario (que pueden permitir más) y encierra
  # Read/Grep/Glob en el repo y los --add-dir; dontAsk rechaza todo lo que no esté en esta lista.
  PERMISOS=(Read Grep Glob
    'Bash(gh issue view *)' 'Bash(gh issue list *)' 'Bash(gh pr view *)' 'Bash(gh pr list *)'
    'Bash(gh search prs *)' 'Bash(gh search issues *)' 'Bash(gh search commits *)'
    'Bash(git log *)' 'Bash(git show *)' 'Bash(ls *)'
    'Bash(python3 scripts/control-tareas.py)' 'Bash(python3 scripts/control-tareas.py *)')
  # `git -C` va con cada ruta escrita: `git -C * log *` dejaría pasar `git -C x push origin log`.
  for g in "$CODIGO"/*/.git "$VAULT/.git"; do
    [ -e "$g" ] || continue
    r="${g%/.git}"
    PERMISOS+=("Bash(git -C $r log *)" "Bash(git -C $r show *)")
  done
  PROHIBIDO=('Bash(*--output*)' 'Read(**/.env*)' "Read(/$VAULT/Finanzas/**)")

  LEER=("$CODIGO")
  [ -d "$VAULT" ] && LEER+=("$VAULT")

  # caffeinate: que no se duerma a mitad. perl: macOS no trae `timeout`.
  caffeinate -i perl -e 'alarm shift; exec @ARGV or die' "$TOPE_CLAUDE" \
    "$CLAUDE" -p --restricted --tools "Read,Grep,Glob,Bash" --strict-mcp-config --permission-mode dontAsk \
    --model claude-opus-5-5 --effort medium --output-format json --no-session-persistence \
    --add-dir "${LEER[@]}" --allowedTools "${PERMISOS[@]}" --disallowedTools "${PROHIBIDO[@]}" \
    < "$TMP/encargo.md" > "$TMP/claude.json" 2> "$TMP/claude.err"
  rc=$?

  # Valida la respuesta y la escribe de una. Una id del alcance sin nombrar no voltea la corrida: se avisa arriba.
  SALIDA="reviews/limpieza-semanal-$HOY.md"
  if [ "$rc" != 0 ] || ! python3 - "$TMP" "$HOY" "$SALIDA" <<'PY'
import json, os, pathlib, re, sys
tmp, hoy, salida = pathlib.Path(sys.argv[1]), sys.argv[2], pathlib.Path(sys.argv[3])
d = json.loads((tmp / "claude.json").read_text())
texto = (d.get("result") or "").strip()
if d.get("is_error") or "## Cerrar" not in texto:
    sys.exit("respuesta inválida de claude (%s): %s" % (d.get("subtype"), texto[:500]))
texto = texto[texto.index("## Cerrar"):]
faltan = [i for i in (tmp / "ids.txt").read_text().splitlines()
          if not re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(i), texto)]
cab = ["---", "tipo: limpieza-semanal", "fecha: " + hoy, "estado: pendiente", "---", "",
       "# Limpieza semanal " + hoy, ""]
if faltan:
    cab += ["**Quedaron sin veredicto:** " + ", ".join(faltan), ""]
parcial = salida.with_suffix(".parcial")
parcial.write_text("\n".join(cab) + texto + "\n")
os.replace(parcial, salida)
print("claude: %s turnos, %s USD equivalentes, %d comandos rechazados, %d ids sin veredicto" % (
    d.get("num_turns"), d.get("total_cost_usd"), len(d.get("permission_denials") or []), len(faltan)))
PY
  then
    tail -n 20 "$TMP/claude.err"
    [ "$rc" != 0 ] && head -c 1000 "$TMP/claude.json"
    INTENTOS=$((INTENTOS + 1))
    echo "$CICLO $INTENTOS" > "$FALLOS"
    if [ "$INTENTOS" -ge "$MAX_FALLOS" ]; then
      fallar "claude falló $INTENTOS veces (salió $rc): no reintento hasta el próximo domingo"
    fi
    fallar "claude (salió $rc), intento $INTENTOS de $MAX_FALLOS; reintento en una hora"
  fi
fi

sincronizar push || fallar "drive-sync push (la propuesta quedó en $SALIDA)"

echo "$AHORA" > "$MARCA"
rm -f "$FALLOS"
log "lista: $SALIDA"
notificar "Limpieza semanal lista" "Para aplicar: $SALIDA"
