#!/usr/bin/env python3
"""Hook `Stop` de Claude Code: una sesión con trabajo hecho no cierra con la nota del proyecto sin tocar.

Junta del transcript lo que cambia el estado de un proyecto (commit, push, PR creado o mergeado, mensajes y mails de otros) y
mira si después cambió la nota de `Projects/` que nombra ese repo en su `repos:`. Si no, frena el cierre **una vez** y dice qué
nota falta. Si el agente contesta que no había nada para anotar, cierra. Lo chico avisa a lo sumo cada dos horas; un merge,
siempre; un repo que ninguna nota nombra, una vez por semana. Un repo sin remoto cuenta sólo si está en una carpeta `code`.

    vault-al-dia.py hook                     lo que corre Claude Code (lee el evento por stdin)
    vault-al-dia.py simular <sesion.jsonl>…  cuándo habría frenado, sin tocar nada

Lo instala `scripts/setup.py agente` en `hooks.Stop` de `~/.claude/settings.json`; para sacarlo, se borra esa entrada. No
frena a `claude -p`, ni a los subagentes, ni si no hay vault. En `state/config.json`, opcional, `vault_al_dia`: `sin_nota` (los
repos que no llevan nota), `agentes` (regex: cómo empieza el primer mensaje de una sesión que abrió otro agente) y
`dias_sin_nota` (cada cuántos días insiste con un repo que ninguna nota nombra: 7; con 0, siempre).
"""
from __future__ import annotations

import bisect
import datetime as dt
import functools
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
ARCHIVO = REPO / "state/config.json"


def config() -> tuple[dict, dict, str]:
    """(la parte de este hook, la de panorama, qué está mal escrito). Un error de tipeo no rompe el cierre: se dice al frenar."""
    try:
        c = json.loads(ARCHIVO.read_text(encoding="utf-8-sig"))
    except OSError:
        return {}, {}, ""
    except ValueError as ex:
        return {}, {}, f"no es JSON válido ({ex})"
    c = c if isinstance(c, dict) else {}
    propio, panorama = (c.get(k) or {} for k in ("vault_al_dia", "panorama"))
    mal = "" if isinstance(propio, dict) else "`vault_al_dia` tiene que ser un objeto"
    return propio if isinstance(propio, dict) else {}, panorama if isinstance(panorama, dict) else {}, mal


def nombres(valor) -> set[str]:
    """["Repo", "dueño/repo"], o uno solo sin corchetes."""
    return {str(r).rstrip("/").split("/")[-1].lower() for r in (valor if isinstance(valor, list) else [valor] if valor else [])}


PROPIO, PANORAMA, MAL_CONFIG = config()
VAULT = Path(os.environ.get("VAULT_AL_DIA_VAULT") or str(PANORAMA.get("vault") or "~/second-brain")).expanduser()
ESTADO = Path(os.environ.get("VAULT_AL_DIA_ESTADO", Path.home() / ".local/state/vault-al-dia"))

# Sin nota de proyecto a propósito: el vault, el planner y los que diga la configuración.
SIN_NOTA = {"second-brain", "second-brain-system", "cc-life-planner", *nombres(PROPIO.get("sin_nota"))}
CARPETAS = ("Projects", "Companies", "People", "Meetings", "Notes", "Inbox")
MARGEN = 15 * 60  # la nota escrita un rato antes del último push ya lo cuenta
ENTRE_AVISOS = 2 * 60 * 60  # lo chico (commits, mensajes) avisa a lo sumo cada dos horas; un merge, siempre
CON_ALGO_CORRIENDO = 3 * 60 * 60  # con agentes o corridas de fondo la sesión sigue: espera hasta acá
VIEJO = 2 * 86400  # al retomar una sesión de hace semanas, lo de entonces ya no se reclama
DIAS_SIN_NOTA = PROPIO["dias_sin_nota"] if isinstance(PROPIO.get("dias_sin_nota"), (int, float)) else 7
LECTURA_MAX = 30_000_000  # primera pasada sobre una sesión ya larga: sólo el final

EXTERNO = "mensajes o mails de otros"
try:
    AGENTE = re.compile(str(PROPIO.get("agentes") or r"(?!)"))  # sin configurar, ninguna
except re.error as ex:
    AGENTE, MAL_CONFIG = re.compile(r"(?!)"), f"`agentes` no es una regex válida ({ex})"
# sólo donde empieza un comando: «grep "git push" docs/» no pushea nada
PASO = re.compile(
    r"(?:^|[\n;&|({!]|\b(?:do|then|else|if|while|until)\b|\b(?:ba|z)?sh\s+-\w*c\s+[\"'])\s*"
    r"(?:(?:\w+=(?:\"[^\"]*\"|'[^']*'|\S*)|sudo|time|command|exec|env|nohup|caffeinate|timeout)\s+(?:-\w+\s+|\d+\w?\s+)*)*"
    r"(?:cd\s+(?P<cd>\"[^\"]+\"|'[^']+'|[^\s;&|)]+)"
    r"|git\s+(?:-C\s+(?P<c>\"[^\"]+\"|'[^']+'|\S+)\s+)?(?:-\w+\s+\S+\s+)*?(?P<git>commit|push)\b(?P<args>[^;&|\n]*)"
    r"|gh\s+pr\s+(?P<pr>merge|create)\b(?P<prargs>[^;&|\n]*))")
MENSAJES = re.compile(r"\bwa\.py[\"']?\s+(read|listen)\b|\bwacli\s+messages\s+(list|search)\b")
CORREO = re.compile(r"mail\.google\.com|outlook\.(office|live|cloud)")
CORREO_MCP = re.compile(r"mcp__.*(gmail|outlook|microsoft_365|mail).*__(get|read|search|list)", re.I)
HEREDOC = re.compile(r"<<-?\s*['\"]?(\w+)")
NO_CORRIO = re.compile(rb"doesn't want to proceed|requested permissions to use|Permission to use|PreToolUse:\w+ hook error")


def segundos(iso: str) -> float:
    try:
        return dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


# --- Lo que hizo la sesión ------------------------------------------------------------------------

def sin_heredocs(comando: str) -> str:
    """El comando sin el texto de sus heredocs: ahí adentro no se corre nada."""
    lineas, quedan, i = comando.split("\n"), [], 0
    donde: dict[str, list[int]] = {}
    for n, linea in enumerate(lineas):
        donde.setdefault(linea.strip(), []).append(n)
    while i < len(lineas):
        quedan.append(lineas[i])
        m = HEREDOC.search(lineas[i])
        cierres = donde.get(m[1], []) if m else []
        k = bisect.bisect_right(cierres, i)
        i = (cierres[k] if k < len(cierres) else i) + 1
    return "\n".join(quedan)


def ruta(texto: str, base: str) -> str:
    t = texto.strip("\"'").replace("$HOME", str(Path.home())).replace("${HOME}", str(Path.home()))
    t = os.path.expanduser(t)
    return t if os.path.isabs(t) else os.path.normpath(os.path.join(base or "/", t))


def correr_git(carpeta, *args: str) -> str:
    entorno = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    return subprocess.run(["git", "-C", str(carpeta), *args], capture_output=True, text=True, errors="replace", env=entorno).stdout


@functools.lru_cache(maxsize=None)
def repo_de(carpeta: str) -> str | None:
    """Nombre del repo de una carpeta: el de su remoto `origin`, o el de la carpeta si no tiene."""
    if "$" in carpeta:
        return None
    real = Path(carpeta).resolve()
    if any(r == real or r in real.parents for r in (VAULT.resolve(), REPO)):
        return "second-brain"  # el vault y este sistema, aunque su remoto se llame distinto
    url = correr_git(carpeta, "remote", "get-url", "origin").strip()
    if url:
        return re.sub(r"\.git$", "", re.split(r"[/:]", url)[-1]).lower()
    m = re.search(r"/code/(\w[^/]*)", carpeta)  # worktree ya borrado, o repo sin remoto
    return re.sub(r"-wt$", "", m.group(1)).lower() if m else None


def trabajo(comando: str, cwd: str) -> list[tuple[str, str, bool]]:
    """[(repo, qué se hizo, es un merge)] de un comando de Bash."""
    hechos, aca = [], cwd
    for m in PASO.finditer(sin_heredocs(comando)):
        if m["cd"]:
            aca = ruta(m["cd"], aca)
        elif m["git"]:
            if not re.search(r"--dry-run|--help", m["args"]):
                hechos.append((repo_de(ruta(m["c"], aca) if m["c"] else aca), m["git"], False))
        else:
            r = re.search(r"(?:-R|--repo)[ =][\"']?([^\s\"']+)", m["prargs"])
            repo = (None if "$" in r[1] else r[1].split("/")[-1].lower()) if r else repo_de(aca)
            hechos.append((repo, f"pr {m['pr']}", m["pr"] == "merge"))
    return [h for h in hechos if h[0]]


def escribe_vault(nombre: str, entrada: dict) -> bool:
    """¿Esta llamada escribe conocimiento de un proyecto (no una lección ni una convención)?"""
    if nombre in ("Edit", "Write", "MultiEdit"):
        p = str(entrada.get("file_path", ""))
        return any(p.startswith(f"{v}/") and p[len(str(v)) + 1:].split("/")[0] in CARPETAS for v in (VAULT, VAULT.resolve()))
    if re.match(r"mcp__.+__(write_note|patch_note)$", nombre):  # el servidor puede tener otro nombre
        return str(entrada.get("path", "")).split("/")[0] in CARPETAS
    c = str(entrada.get("command", "")) if nombre == "Bash" else ""
    return VAULT.name in c and bool(re.search(r"\bcommit\b", c)) and any(f"{x}/" in c for x in CARPETAS)


def nuevo() -> dict:
    return {"leido": 0, "agente": None, "pend": {}, "vault": 0.0, "aviso": 0.0}


def rechazos(linea: bytes) -> set[str]:
    """Los tool_use que no llegaron a correr: los rechazó el usuario, un permiso o un hook."""
    if b'"is_error":true' not in linea.replace(b'": ', b'":') or not NO_CORRIO.search(linea):
        return set()
    contenido = (cargar(linea).get("message") or {}).get("content")
    return {b.get("tool_use_id") for b in contenido if isinstance(b, dict) and b.get("is_error")
            and NO_CORRIO.search(json.dumps(b.get("content")).encode())} if isinstance(contenido, list) else set()


def sumar(e: dict, d: dict, no_corrio: frozenset | set = frozenset()) -> None:
    """Un renglón del transcript: actualiza lo pendiente de la sesión."""
    if d.get("isSidechain"):
        return
    if e["agente"] is None and d.get("type") == "user" and not d.get("isMeta"):
        c = (d.get("message") or {}).get("content")
        t = c if isinstance(c, str) else " ".join(b.get("text", "") for b in c or [] if isinstance(b, dict))
        if t.strip() and not t.lstrip().startswith("<"):
            e["agente"] = bool(AGENTE.match(t)) or str(d.get("entrypoint", "")).startswith("sdk")
    if d.get("type") != "assistant":
        return
    t = segundos(d.get("timestamp", ""))
    for b in (d.get("message") or {}).get("content") or []:
        if not isinstance(b, dict) or b.get("type") != "tool_use" or b.get("id") in no_corrio:
            continue
        nombre, entrada = b.get("name", ""), b.get("input") or {}
        if escribe_vault(nombre, entrada):
            e["vault"] = t
        hechos = trabajo(entrada.get("command", ""), d.get("cwd", "")) if nombre == "Bash" else []
        if nombre == "Bash" and MENSAJES.search(entrada.get("command", "")) or \
                nombre.startswith("mcp__claude-in-chrome__") and CORREO.search(json.dumps(entrada)) or CORREO_MCP.match(nombre):
            hechos.append((EXTERNO, "leídos", False))
        for repo, que, fuerte in hechos:
            if repo in SIN_NOTA:
                continue
            p = e["pend"].setdefault(repo, {"desde": t, "t": t, "que": [], "fuerte": False})
            p["t"], p["fuerte"] = t, p["fuerte"] or fuerte
            if que not in p["que"]:
                p["que"].append(que)


# --- Lo que sabe el vault -------------------------------------------------------------------------

def notas_por_repo() -> dict[str, list[str]]:
    """Las notas de proyecto o entregable que nombran cada repo en su frontmatter (`repos:` o `repo:`)."""
    mapa: dict[str, list[str]] = {}
    for p in sorted((VAULT / "Projects").rglob("*.md")):
        with open(p, encoding="utf-8", errors="replace") as f:
            cabeza = f.read(4000)
        if not cabeza.startswith("---"):
            continue
        fm = cabeza.split("\n---", 1)[0]
        if not re.search(r"^type:\s*[\"']?(project|entregable)\b", fm, re.M):
            continue
        for valor in re.findall(r"^repos?:[ \t]*(.*(?:\n[ \t]*- .+)*)", fm, re.M):
            for r in re.findall(r"[\w./~-]*\w", valor):
                rel = str(p.relative_to(VAULT))
                notas = mapa.setdefault(os.path.basename(r).lower(), [])
                if rel not in notas:
                    notas.append(rel)
    return mapa


def sin_tareas(texto: str) -> str:
    """La nota sin `## Tasks activas`, que la regenera el planner y no cuenta como estado."""
    return re.sub(r"^## Tasks activas\b.*?(?=^## |\Z)", "", texto, flags=re.S | re.M).strip()


def git(*args: str) -> str:
    return correr_git(VAULT, *args)


def cambio(nota: str, desde: float, hasta: float | None = None) -> float:
    """Cuándo cambió por última vez el contenido de la nota después de `desde` (0 si no cambió)."""
    if hasta is None:
        p = VAULT / nota
        if p.exists() and p.stat().st_mtime > desde and \
                sin_tareas(p.read_text(errors="replace")) != sin_tareas(git("show", f"HEAD:{nota}")):
            return p.stat().st_mtime
    topes = [f"--since={int(desde)}"] + ([f"--until={int(hasta)}"] if hasta else [])
    for linea in git("log", *topes, "--format=%H %ct", "--", nota).splitlines():
        h, t = linea.split()
        if sin_tareas(git("show", f"{h}:{nota}")) != sin_tareas(git("show", f"{h}^:{nota}")):
            return float(t)
    return 0.0


def faltan(e: dict, ahora: float, mapa: dict[str, list[str]], hasta: float | None = None, avisados: dict | None = None) -> list[dict]:
    """Lo pendiente que el vault no tiene. Saca de `e` lo que ya está, lo muy viejo y el repo sin nota ya avisado."""
    lista = []
    for repo, p in list(e["pend"].items()):
        avisado = (avisados or {}).get(repo, 0) if repo != EXTERNO and not mapa.get(repo) else 0
        if p["t"] < ahora - VIEJO or ahora - avisado < DIAS_SIN_NOTA * 86400:
            del e["pend"][repo]
            continue
        notas = mapa.get(repo, [])
        al_dia = any(cambio(n, p["t"] - MARGEN, hasta) for n in notas) if notas else e["vault"] >= p["t"] - MARGEN
        if al_dia:
            del e["pend"][repo]
        else:
            lista.append({"repo": repo, "notas": notas, **p})
    if not any(x["fuerte"] for x in lista) and ahora - e["aviso"] < ENTRE_AVISOS:
        return []
    return lista


def mensaje(lista: list[dict]) -> str:
    partes = []
    for x in lista:
        que = ", ".join(x["que"])
        if x["repo"] == EXTERNO:
            partes.append(f"- {EXTERNO} {que}: lo que cambia algo va a la nota del proyecto, la persona o la empresa.")
        elif x["notas"]:
            partes.append(f"- {x['repo']} ({que}): {' o '.join(str(VAULT / n) for n in x['notas'][:3])}")
        else:
            partes.append(f"- {x['repo']} ({que}): ninguna nota lo nombra en `repos:`. Buscá la del proyecto y sumáselo. "
                          f"Si es un repo que no lleva nota, decíselo al usuario: se excluye en `vault_al_dia.sin_nota` de {ARCHIVO}.")
    if MAL_CONFIG:
        partes.append(f"- Aparte, {ARCHIVO} está mal escrito y no lo estoy usando: {MAL_CONFIG}.")
    return ("El vault no tiene lo último de esta sesión:\n" + "\n".join(partes) +
            "\nAntes de cerrar, abrí la nota y actualizá `## Estado actual` (qué cambió, por qué, qué sigue), con commit y "
            "push. Prueba: una sesión nueva que lea sólo esa nota sabe dónde estamos. Si nada de esto le cambia el estado "
            "a un proyecto, no escribas nada. El usuario ya leyó tu mensaje anterior: no lo repitas ni le preguntes, cerrá con "
            "una línea que diga qué anotaste, o que no había nada para anotar.")


# --- Entradas -------------------------------------------------------------------------------------

def leer_nuevo(transcript: Path, e: dict) -> None:
    tam = transcript.stat().st_size
    if e["leido"] > tam:
        e["leido"] = 0
    with open(transcript, "rb") as f:
        f.seek(max(e["leido"], tam - LECTURA_MAX))
        no_corrio = {i for linea in f for i in rechazos(linea)}
        f.seek(0)
        if e["leido"] == 0 and tam > LECTURA_MAX:
            for _ in range(200):  # quién la abrió: el usuario u otro agente
                linea = f.readline()
                if e["agente"] is not None or not linea:
                    break
                sumar(e, cargar(linea))
            f.seek(tam - LECTURA_MAX)
            e["leido"] = tam - LECTURA_MAX + len(f.readline())
        else:
            f.seek(e["leido"])
        for linea in f:
            if not linea.endswith(b"\n"):
                break  # a medio escribir: se lee la próxima vez
            e["leido"] += len(linea)
            if e["agente"] is None or b'"tool_use"' in linea:
                sumar(e, cargar(linea), no_corrio)


def cargar(linea: bytes) -> dict:
    try:
        d = json.loads(linea)
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def hook() -> int:
    evento = json.load(sys.stdin)
    transcript = Path(evento.get("transcript_path") or "")
    if not transcript.is_file() or not (VAULT / "Projects").is_dir():
        return 0
    archivo = ESTADO / f"{transcript.stem}.json"
    try:
        e = {**nuevo(), **json.loads(archivo.read_text())}
    except (OSError, ValueError):
        e = nuevo()
    leer_nuevo(transcript, e)
    sin_nota = ESTADO / "repos-sin-nota.txt"  # «repo cuándo», uno por línea
    try:
        avisados = {r: float(t) for r, t in (x.rsplit(" ", 1) for x in sin_nota.read_text().splitlines())}
    except (OSError, ValueError):
        avisados = {}
    lista = []
    corriendo = [t for t in evento.get("background_tasks") or []
                 if t.get("status") not in ("completed", "failed", "killed", "stopped", "cancelled", "canceled")]
    viejo = min((p["desde"] for p in e["pend"].values()), default=time.time()) < time.time() - CON_ALGO_CORRIENDO
    if not e["agente"] and e["pend"] and not evento.get("stop_hook_active") and (viejo or not corriendo):
        lista = faltan(e, time.time(), notas_por_repo(), avisados=avisados)
    if lista:
        e["aviso"], e["pend"] = time.time(), {}
    ESTADO.mkdir(parents=True, exist_ok=True)
    nuevos = {x["repo"]: time.time() for x in lista if not x["notas"] and x["repo"] != EXTERNO}
    if nuevos:
        sin_nota.write_text("".join(f"{r} {t}\n" for r, t in {**avisados, **nuevos}.items()))
    for viejo_json in ESTADO.glob("*.json"):  # Claude Code borra las sesiones a los 30 días
        if time.time() - viejo_json.stat().st_mtime > 40 * 86400:
            viejo_json.unlink(missing_ok=True)
    tmp = archivo.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(e, ensure_ascii=False))
    tmp.replace(archivo)
    if lista:
        print(json.dumps({"decision": "block", "reason": mensaje(lista)}, ensure_ascii=False))
    return 0


def simular(rutas: list[str]) -> int:
    mapa = notas_por_repo()
    for r in rutas:
        e, cierres, frenos = nuevo(), 0, []
        with open(r, "rb") as f:
            no_corrio = {i for linea in f for i in rechazos(linea)}
            f.seek(0)
            for linea in f:
                if b'"tool_use"' not in linea and b"stop_hook_summary" not in linea and e["agente"] is not None:
                    continue
                d = cargar(linea)
                sumar(e, d, no_corrio)
                if d.get("subtype") != "stop_hook_summary":
                    continue
                cierres += 1
                t = segundos(d.get("timestamp", ""))
                if e["agente"] or not e["pend"]:
                    continue
                lista = faltan(e, t, mapa, hasta=t)
                if lista:
                    e["aviso"], e["pend"] = t, {}
                    frenos.append((t, lista))
        print(f"{Path(r).stem[:8]} {'agente' if e['agente'] else 'usuario'} cierres={cierres} frenos={len(frenos)}")
        for t, lista in frenos:
            print("   ", dt.datetime.fromtimestamp(t).strftime("%d/%m %H:%M"),
                  " | ".join(f"{x['repo']}: {','.join(x['que'])}{' (sin nota)' if not x['notas'] else ''}" for x in lista))
    return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["simular"]:
        return simular(argv[1:])
    try:
        return hook()
    except Exception as ex:  # un hook nunca rompe el cierre de una sesión
        print(f"vault-al-dia: {ex!r}", file=sys.stderr)
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
