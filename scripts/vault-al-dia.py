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
CORREO = re.compile(r"mail\.google\.com|outlook\.(office|live|cloud)")
CORREO_MCP = re.compile(r"mcp__.*(?:mail|outlook|microsoft_365).*__(?=.*(?:get|read|search|list))(?=.*(?:thread|message|mail))", re.I)
PR_MCP = re.compile(r"mcp__.+__(create|merge)_pull_request$")
HEREDOC = re.compile(r"<<-?[ \t]*(?:'([^'\n]+)'|\"([^\"\n]+)\"|\\?([^\s;&|<>()'\"]+))")
ANTES = {"do", "then", "else", "elif", "if", "while", "until", "!", "{", "time"}  # palabras que van antes de un comando
ENVUELVEN = {"sudo", "command", "exec", "env", "nohup", "nice", "caffeinate", "timeout"}
NO_CORRIO = re.compile(rb"doesn't want to proceed|requested permissions to use|Permission to use|PreToolUse:\w+ hook error")


def segundos(iso: str) -> float:
    try:
        return dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


# --- Lo que hizo la sesión ------------------------------------------------------------------------

def comandos(s: str):
    """Los comandos simples de un script de shell, cada uno como lista de palabras; «(» y «)» marcan un subshell.

    Lo que va entre comillas, en un comentario o en un heredoc es texto y no un comando, salvo lo de adentro de un `$( )`.
    """
    sale, palabras, p, citado = [], [], None, False  # p: la palabra en curso; citado: adentro de comillas dobles
    pila, heredocs, ausentes, i = [], [], set(), 0

    def cerrar(comando=True):
        nonlocal palabras, p
        if p is not None:
            palabras.append(p)
            p = None
        if comando and palabras:
            sale.append(palabras)
            palabras = []

    def entrar(tipo):
        nonlocal palabras, p, citado
        if tipo == "(":
            cerrar()
        pila.append((tipo, i, palabras, p, citado))
        palabras, p, citado = [], None, False
        sale.append("(")

    def salir():
        nonlocal palabras, p, citado
        cerrar()
        sale.append(")")
        tipo, desde, palabras, p, citado = pila.pop()
        if tipo != "(":
            p = (p or "") + s[desde:i + 1]  # queda escrito, sin resolver

    while i < len(s):
        c = s[i]
        if c == "\\":
            if s[i + 1:i + 2] != "\n":
                p = (p or "") + s[i + 1:i + 2]
            i += 1
        elif c == "`":
            salir() if pila and pila[-1][0] == "`" else entrar("`")
        elif c == "$" and s[i + 1:i + 2] == "(":
            entrar("$")
            i += 1
        elif c == '"':
            p, citado = p or "", not citado
        elif citado:
            p = (p or "") + c
        elif c == "'":
            fin = s.find("'", i + 1)
            fin = len(s) if fin < 0 else fin
            p, i = (p or "") + s[i + 1:fin], fin
        elif c == "(":
            entrar("(")
        elif c == ")":
            salir() if pila and pila[-1][0] != "`" else cerrar()
        elif c == "#" and p is None:
            fin = s.find("\n", i)
            i = (len(s) if fin < 0 else fin) - 1
        elif c == "<" and s[i:i + 3] == "<<<":
            cerrar(False)
            i += 2
        elif c == "<" and HEREDOC.match(s, i):
            m = HEREDOC.match(s, i)
            heredocs.append(m[1] or m[2] or m[3])
            cerrar(False)
            i = m.end() - 1
        elif c == "&" and ((p or "")[-1:] in ("<", ">") and p or s[i + 1:i + 2] == ">"):
            p = (p or "") + c  # 2>&1, &>archivo
        elif c in ";&|\n":
            cerrar()
            while c == "\n" and heredocs:
                d = heredocs.pop(0)
                fin = None if d in ausentes else re.compile(rf"^[ \t]*{re.escape(d)}[ \t]*$", re.M).search(s, i + 1)
                if fin:
                    i = fin.end()
                else:
                    ausentes.add(d)
        elif c.isspace():
            cerrar(False)
        else:
            p = (p or "") + c
        i += 1
    while pila:  # quedó algo sin cerrar
        salir()
    cerrar()
    return sale


def ruta(texto: str, base: str) -> str:
    t = os.path.expanduser(texto)
    return t if os.path.isabs(t) or "$" in t or "`" in t else os.path.normpath(os.path.join(base or "/", t))


def correr_git(carpeta, *args: str) -> str:
    entorno = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    return subprocess.run(["git", "-C", str(carpeta), *args], capture_output=True, text=True, errors="replace", env=entorno).stdout


@functools.lru_cache(maxsize=None)
def repo_de(carpeta: str) -> str | None:
    """Nombre del repo de una carpeta: el de su remoto `origin`, o el de la carpeta si no tiene."""
    if "$" in carpeta or "`" in carpeta:
        return None
    real = Path(carpeta).resolve()
    for propio, nombre in ((VAULT.resolve(), "second-brain"), (REPO, "second-brain-system")):
        if propio == real or propio in real.parents:
            return nombre  # aunque su remoto se llame distinto
    url = correr_git(carpeta, "remote", "get-url", "origin").strip()
    if url:
        return re.sub(r"\.git$", "", re.split(r"[/:]", url)[-1]).lower()
    m = re.search(r"/code/(\w[^/]*)", carpeta)  # worktree ya borrado, o repo sin remoto
    return re.sub(r"-wt$", "", m.group(1)).lower() if m else None


def trabajo(comando: str, cwd: str) -> list[tuple[str, str, bool]]:
    """[(repo, qué se hizo, es un merge)] de un comando de Bash. Los mensajes leídos van como el repo `EXTERNO`."""
    hechos: list = []
    aca, antes, pila, variables = cwd, cwd, [], {"HOME": str(Path.home()), "PWD": cwd}

    def valor(texto):
        return re.sub(r"\$(?:(\w+)|\{(\w+)\})", lambda m: variables.get(m[1] or m[2], m[0]), texto)

    for w in comandos(comando):
        if w == "(":
            pila.append(aca)
            continue
        if w == ")":
            aca = pila.pop()
            continue
        while w and (w[0] in ANTES or re.match(r"\w+=", w[0]) or w[0] in ENVUELVEN or w[0] == "export"):
            if "=" in w[0]:
                nombre, _, v = w[0].partition("=")
                variables[nombre] = valor(v)
            opciones = w[0] in ENVUELVEN
            w = w[1:]
            while opciones and w and re.match(r"-|\d+\w?$", w[0]):
                w = w[1:]
        if not w:
            continue
        que, args = os.path.basename(w[0]), w[1:]
        if que in ("sh", "bash", "zsh"):
            k = next((k for k, a in enumerate(args) if re.match(r"-\w*c$", a)), None)
            if k is not None and args[k + 1:]:
                hechos += trabajo(args[k + 1], aca)
        elif que in ("cd", "pushd"):
            destino = next((valor(a) for a in args if a != "--" and not re.match(r"-\w", a)), "~")
            if "git rev-parse --show-toplevel" not in destino:  # ése es el mismo repo
                antes, aca = aca, antes if destino == "-" else ruta(destino, aca)
        elif que == "git":
            donde = aca
            while args and args[0].startswith("-"):
                if args[0] == "-C" and args[1:]:
                    donde = ruta(valor(args[1]), donde)
                args = args[2 if args[0] in ("-C", "-c", "--git-dir", "--work-tree") else 1:]
            if args[:1] in (["commit"], ["push"]) and not {"--dry-run", "--help", "-n" if args[0] == "push" else ""} & set(args):
                hechos.append((repo_de(donde), args[0], False))
        elif que == "gh" and args[:1] == ["pr"] and args[1:2] in (["merge"], ["create"]) and not {"--dry-run", "--help"} & set(args):
            m = re.search(r"(?:^| )(?:(?:-R|--repo)[ =]?|https://github\.com/)([^\s/]+/)?([^\s/]+)(?:/pull/|/?(?: |$))", valor(" ".join(args[2:])))
            repo = (None if "$" in m[0] else re.sub(r"\.git$", "", m[2]).lower()) if m else repo_de(aca)
            hechos.append((repo, f"pr {args[1]}", args[1] == "merge"))
        elif que == "wacli" and args[:1] == ["messages"] and args[1:2] in (["list"], ["search"]) or \
                any(a.endswith("wa.py") and b in ("read", "listen") for a, b in zip(w, args)):
            hechos.append((EXTERNO, "leídos", False))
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
    return {"leido": 0, "agente": None, "pend": {}, "vault": 0.0, "commits": [], "aviso": 0.0}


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
        if nombre.startswith("mcp__claude-in-chrome__") and CORREO.search(json.dumps(entrada)) or CORREO_MCP.match(nombre):
            hechos.append((EXTERNO, "leídos", False))
        pr = PR_MCP.match(nombre)
        if pr and entrada.get("repo"):
            hechos.append((str(entrada["repo"]).lower(), f"pr {pr[1]}", pr[1] == "merge"))
        for repo, que, fuerte in hechos:
            if (repo, que) == ("second-brain", "commit"):
                e["commits"] = [*e["commits"][-50:], t]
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
    for p in sorted(p for p in (VAULT / "Projects").rglob("*.md") if p.is_file()):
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
                notas = mapa.setdefault(re.sub(r"\.git$", "", os.path.basename(r)).lower(), [])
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


def anoto(e: dict, desde: float) -> bool:
    """¿Esta sesión escribió en el vault algo de un proyecto, una persona…? Lo que hizo por Bash se ve en sus commits."""
    return e["vault"] >= desde or any(git("log", f"--since={int(t) - 5}", f"--until={int(t) + 180}", "--format=%h", "--", *CARPETAS)
                                      for t in e["commits"] if t >= desde)


def faltan(e: dict, ahora: float, mapa: dict[str, list[str]], hasta: float | None = None, avisado=lambda repo: 0.0) -> list[dict]:
    """Lo pendiente que el vault no tiene. Saca de `e` lo que ya está, lo muy viejo y el repo sin nota ya avisado."""
    lista = []
    for repo, p in list(e["pend"].items()):
        hace = ahora - (avisado(repo) if repo != EXTERNO and not mapa.get(repo) else 0)
        if p["t"] < ahora - VIEJO or hace < DIAS_SIN_NOTA * 86400:
            del e["pend"][repo]
            continue
        notas = mapa.get(repo, [])
        al_dia = any(cambio(n, p["t"] - MARGEN, hasta) for n in notas) if notas else anoto(e, p["t"] - MARGEN)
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
    def marca(repo):  # un archivo vacío por repo sin nota ya avisado: su fecha es la del aviso
        return ESTADO / "sin-nota" / re.sub(r"[^\w.-]", "_", repo)

    lista = []
    corriendo = [t for t in evento.get("background_tasks") or []
                 if t.get("status") not in ("completed", "failed", "killed", "stopped", "cancelled", "canceled")]
    viejo = min((p["desde"] for p in e["pend"].values()), default=time.time()) < time.time() - CON_ALGO_CORRIENDO
    if not e["agente"] and e["pend"] and not evento.get("stop_hook_active") and (viejo or not corriendo):
        lista = faltan(e, time.time(), notas_por_repo(), avisado=lambda r: marca(r).stat().st_mtime if marca(r).exists() else 0.0)
    if lista:
        e["aviso"], e["pend"] = time.time(), {}
    ESTADO.mkdir(parents=True, exist_ok=True)
    for x in lista:
        if not x["notas"] and x["repo"] != EXTERNO:
            marca(x["repo"]).parent.mkdir(exist_ok=True)
            marca(x["repo"]).touch()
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
