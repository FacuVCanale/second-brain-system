#!/usr/bin/env python3
"""Hook `Stop` de Claude Code: una sesión con trabajo hecho no cierra con la nota del proyecto sin tocar.

Junta del transcript lo que cambia el estado de un proyecto (commit, push, PR creado o mergeado, mensajes y mails de otros) y
mira si después cambió la nota de `Projects/` que nombra ese repo en su `repos:`. Si no, frena el cierre **una vez** y dice qué
nota falta. Si el agente contesta que no había nada para anotar, cierra. Lo chico avisa a lo sumo cada dos horas, y con algo
corriendo de fondo espera hasta tres; un merge, siempre; un repo que ninguna nota nombra, una vez por semana. Un repo sin
remoto se llama como su carpeta; en una temporal, no cuenta.

    vault-al-dia.py hook                     lo que corre Claude Code (lee el evento por stdin)
    vault-al-dia.py simular <sesion.jsonl>…  cuándo habría frenado, sin tocar nada

Lo instala `scripts/setup.py agente` en `hooks.Stop` de `~/.claude/settings.json`; para sacarlo, se borra esa entrada. No
frena a `claude -p`, ni a los subagentes (lo que mergean sí cuenta, al cerrar la sesión), ni si no hay vault. En `state/config.json`, opcional, `vault_al_dia`: `sin_nota` (los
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
import tempfile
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
CON_ALGO_CORRIENDO = 3 * 60 * 60  # con agentes o corridas de fondo la sesión sigue: lo chico espera hasta acá; un merge, no
VIEJO = 2 * 86400  # al retomar una sesión de hace semanas, lo de entonces ya no se reclama
DIAS_SIN_NOTA = PROPIO["dias_sin_nota"] if isinstance(PROPIO.get("dias_sin_nota"), (int, float)) else 7
LECTURA_MAX = 30_000_000  # primera pasada sobre una sesión ya larga: sólo el final
SUBAGENTES_MAX = 150_000_000  # por cierre, entre todos: Claude Code corta el hook a los 20 segundos

EXTERNO = "mensajes o mails de otros"
try:
    AGENTE = re.compile(str(PROPIO.get("agentes") or r"(?!)"))  # sin configurar, ninguna
except re.error as ex:
    AGENTE, MAL_CONFIG = re.compile(r"(?!)"), f"`agentes` no es una regex válida ({ex})"
CORREO = re.compile(r"mail\.google\.com|outlook\.(office|live|cloud)")
CORREO_MCP = re.compile(r"mcp__.*(?:mail|outlook|microsoft_365).*__(?=.*(?:get|read|search|list))(?=.*(?:thread|message|mail))", re.I)
PR_MCP = re.compile(r"mcp__.+__(create|merge)_pull_request$")
HEREDOC = re.compile(r"<<(-?)[ \t]*(?:'([^'\n]+)'|\"([^\"\n]+)\"|\\?([^\s;&|<>()'\"]+))")
REDIRECCION = re.compile(r"&?[<>]{1,2}[&|]?")
COMILLAS_C = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.S)
CITADO, SUELTO = re.compile(r'[^"\\$`]+'), re.compile(r"[^\s\\$`\"'()<>;&|#]+")
VARIABLE = re.compile(r"\$(?:(\d|[A-Za-z_]\w*)|\{(\w+)(%/|:-(?:[^{}]|\$\{\w+\})*)?\})")
ESTE_REPO = re.compile(r"""(?:\$\(|`)\s*(?:pwd|git(?:\s+-C\s+("[^"]*"|'[^']*'|[^\s"']+))?\s+rev-parse\s+--show-toplevel)\s*(?:2>\s*/dev/null\s*)?[)`]""")
SHELLS = {"sh", "bash", "zsh"}
ANTES = {"do", "then", "else", "elif", "if", "while", "until", "!", "{", "export", "local", "declare", "readonly"}  # y después, un comando
ENVUELVEN = {"sudo": ("-u", "-g"), "env": ("-u", "-C"), "exec": ("-a",), "timeout": ("-s", "-k", "--signal", "--kill-after"),
             "gtimeout": ("-s", "-k", "--signal", "--kill-after"), "stdbuf": ("-i", "-o", "-e"), "arch": (), "caffeinate": ("-t", "-w"),
             "nice": ("-n",), "xargs": ("-n", "-P", "-I", "-L", "-s", "-a", "-d", "-E", "-J", "-R", "-S"), "time": (), "command": (), "nohup": ()}  # y qué opciones suyas llevan un valor
CON_SEPARADOR = {"op", "doppler", "infisical", "mise"}  # op run -- comando
CON_VALOR = {"-a", "-A", "-b", "-B", "-F", "-H", "-l", "-m", "-p", "-r", "-t", "-T", "--assignee", "--author-email", "--base", "--body",
             "--body-file", "--head", "--label", "--match-head-commit", "--milestone", "--project", "--recover", "--reviewer", "--subject",
             "--template", "--title"}  # de `gh pr create` y `gh pr merge`
ENSEGUIDA = {"echo", "printf", "true", "git", "gh", "cd", "done", "fi", "}"}  # lo que termina solo, después de un merge
TOPE = 5000  # comandos recorridos: de ahí en más un `for` da una vuelta y una función no se abre
NO_CORRIO = re.compile(r"\s*(?:<tool_use_error>)?(?:The user doesn't want to (?:proceed|take this action)|Claude requested permissions to use|"
                       r"Permission (?:to use|for this) |PreToolUse:\w+ hook error|Cancelled: parallel tool call)")
MERGE_API = re.compile(r"(?:https?://[^/]+/)?/?repos/(?:([^/]+)/)?([^/]+)/pulls/[^/]+/merge$")
RECORTADO = re.compile(r"… \[\+\d+ chars\]$")  # así corta Claude Code un comando largo de `background_tasks`
ENTRADA = re.compile(rb'"entrypoint": ?"(sdk)?')  # cómo se abrió: `claude -p` y el SDK no se frenan
TEMPORALES = {str(Path(d).resolve()) for d in ("/tmp", tempfile.gettempdir())}  # un repo de prueba no es un proyecto
WORKTREES: dict[str, str] = {}  # los que creó la sesión: al cerrar, muchos ya se borraron
CORRIENDO: list[dict] = []  # `background_tasks` del evento: lo que sigue de fondo
YA: dict[str, dict] = {}  # los leídos en esta pasada: cuándo terminaron puede venir unos renglones después
ESPERA: dict[str, dict] = {}  # merges que todavía no ocurrieron, de cualquier sesión, por el id de la llamada que los lanzó


def segundos(iso: str) -> float:
    try:
        return dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


# --- Lo que hizo la sesión ------------------------------------------------------------------------

def comandos(s: str) -> list:
    """Los comandos simples de un script de shell, cada uno como lista de palabras; «(» y «)» marcan un subshell.

    Lo que va entre comillas, en un comentario o en un heredoc es texto y no un comando, salvo lo de adentro de un `$( )`
    y el heredoc que lee un `bash`, que queda como `bash -c`. Las redirecciones no aparecen.
    """
    s = s.replace("\r\n", "\n")
    sale, palabras, p, citado, destino = [], [], None, False, False  # p: la palabra en curso; destino: es el de un `>`
    pila, heredocs, ausentes, i = [], [], set(), 0

    def sumar_a(texto):
        nonlocal p
        p = p or []
        p.append(texto)

    def cerrar(comando=True):
        nonlocal palabras, p, destino
        if p is not None:
            if not destino:
                palabras.append("".join(p))
            p, destino = None, False
        if comando:
            destino = False
            if palabras:
                sale.append(palabras)
                palabras = []

    def entrar(tipo):
        nonlocal palabras, p, citado, destino
        if tipo == "(":
            cerrar()
        pila.append((tipo, i, palabras, p, citado, destino))
        palabras, p, citado, destino = [], None, False, False
        sale.append("(")

    def salir():
        nonlocal palabras, p, citado, destino
        cerrar()
        sale.append(")")
        tipo, desde, palabras, p, citado, destino = pila.pop()
        if tipo != "(":
            sumar_a(s[desde:i + 1] if len(pila) < 20 else "$()")  # queda escrito, sin resolver

    while i < len(s):
        c = s[i]
        if c == "\\":
            if s[i + 1:i + 2] != "\n":
                sumar_a(s[i + 1:i + 2])
            i += 1
        elif c == "`":
            salir() if pila and pila[-1][0] == "`" else entrar("`")
        elif s.startswith("$(", i):
            entrar("$")
            i += 1
        elif c == '"':
            p, citado = p or [], not citado
        elif citado:
            m = CITADO.match(s, i)
            sumar_a(m[0] if m else c)
            i = m.end() - 1 if m else i
        elif c == "$" and COMILLAS_C.match(s, i):
            m = COMILLAS_C.match(s, i)
            sumar_a(m[1])
            i = m.end() - 1
        elif c == "'":
            fin = s.find("'", i + 1)
            fin = len(s) if fin < 0 else fin
            sumar_a(s[i + 1:fin])
            i = fin
        elif c == "(":
            entrar("(")
        elif c == ")":
            salir() if pila and pila[-1][0] != "`" else cerrar()
        elif c == "#" and p is None:
            fin = s.find("\n", i)
            i = (len(s) if fin < 0 else fin) - 1
        elif c in "<>" or s.startswith("&>", i):
            if p and "".join(p).isdigit():
                p = None  # el 2 de `2>`
            cerrar(False)
            m = HEREDOC.match(s, i)
            if s.startswith("<<<", i):
                i, destino = i + 2, True
            elif m:
                heredocs.append((m[1], m[2] or m[3] or m[4], palabras))
                i = m.end() - 1
            else:
                i, destino = REDIRECCION.match(s, i).end() - 1, True
        elif c in ";&|\n":
            cerrar()
            while c == "\n" and heredocs:
                guion, d, dueno = heredocs.pop(0)
                fin = None if d in ausentes else re.compile(("^\t*" if guion else "^") + re.escape(d) + "$", re.M).search(s, i + 1)
                if not fin:
                    ausentes.add(d)
                    continue
                if os.path.basename(next((x for x in reversed(dueno) if x[:1] != "-"), "")) in SHELLS:
                    dueno += ["-c", s[i + 1:fin.start()]]
                i = fin.end()
        elif c.isspace():
            cerrar(False)
        else:
            m = SUELTO.match(s, i)
            sumar_a(m[0] if m else c)
            i = m.end() - 1 if m else i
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
    return subprocess.run(["git", "-c", "log.showSignature=false", "-C", str(carpeta), *args], capture_output=True, text=True, errors="replace", env=entorno).stdout


def adentro(p: Path, carpeta: Path) -> bool:
    """Por el disco y no por el texto: en Mac la misma ruta se puede escribir con otra mayúscula o con el tilde de otra forma."""
    try:
        esa = carpeta.stat()
    except OSError:
        return False
    for x in (p, *p.parents):
        try:
            if os.path.samestat(x.stat(), esa):
                return True
        except OSError:
            continue
    return False


def temporal(p: Path) -> bool:
    return bool(TEMPORALES & {str(x) for x in p.parents})


@functools.lru_cache(maxsize=None)
def repo_de(carpeta: str) -> str | None:
    """Nombre del repo de una carpeta: el de su remoto `origin`, o el de la carpeta si no tiene."""
    if "$" in carpeta or "`" in carpeta:
        return None
    real = Path(carpeta).resolve()
    for propio, nombre in ((VAULT, "second-brain"), (REPO, "second-brain-system")):
        if adentro(real, propio):
            return nombre  # aunque su remoto se llame distinto
    if not real.exists():
        return repo_borrado(real)
    url = correr_git(carpeta, "remote", "get-url", "origin").strip().rstrip("/")
    if url.startswith(("/", ".", "file:")) and temporal(Path(real, re.sub(r"^file:(//)?", "", url)).resolve()):
        return None
    if url:
        return re.sub(r"\.git$", "", re.split(r"[/:]", url)[-1]).lower()
    comun = correr_git(carpeta, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()  # desde un worktree, el del principal
    if not comun:
        return por_nombre(real)
    raiz = Path(re.sub(r"/?\.git$", "", comun))
    return None if temporal(raiz) else raiz.name.lower()


def por_nombre(real: Path) -> str | None:
    """~/code/aurora-wt/login → aurora."""
    m = re.search(r"/code/(\w[^/]*)", str(real))
    return re.sub(r"-wt$", "", m[1]).lower() if m else None


def repo_borrado(real: Path) -> str | None:
    """El de una carpeta que ya no está: casi siempre, un worktree que se borró al mergear."""
    for p in (real, *real.parents):
        if str(p) in WORKTREES:
            return WORKTREES[str(p)]
    si_no = por_nombre(real)
    while not real.parent.exists():
        real = real.parent
    nombre = real.name
    while "-" in nombre:  # app-login, al lado de app
        nombre = nombre.rpartition("-")[0]
        if nombre and (real.parent / nombre / ".git").exists():
            return repo_de(str(real.parent / nombre))
    raiz = correr_git(real.parent, "rev-parse", "--show-toplevel").strip()
    if raiz and Path(raiz) != Path.home().resolve():  # app/.claude/worktrees/login
        return repo_de(raiz)
    return si_no


def repo_del_pr(args: list[str]) -> str | None:
    """El repo que nombra un `gh pr create|merge`: en `-R`, o en el link del PR. Lo que dice el título o el cuerpo no cuenta."""
    resto = iter(args)
    for a in resto:
        m = re.match(r"(?:--repo=|-R=?)(.+)", a) or re.match(r"https?://[^/]+/([^/]+/[^/]+)/pull/\d", a)
        if m or a in ("-R", "--repo"):
            repo = re.sub(r"\.git$", "", (m[1] if m else next(resto, "")).rstrip("/"))
            return None if re.match(r"\$(\w+|\{\w+\}|\(.*\))$", repo, re.S) else repo.split("/")[-1].lower()  # R=$(gh repo view …): el de acá
        if a in CON_VALOR:
            next(resto, None)
    return None


def trabajo(comando: str, cwd: str, variables: dict | None = None) -> list[tuple[str, str, bool]]:
    """[(repo, qué se hizo, es un merge)] de un comando de Bash. Los mensajes leídos van como el repo `EXTERNO`.

    Sigue los `cd`, las variables, los `for` con la lista escrita y las funciones: lo que hace falta para saber en qué repo fue.
    """
    lista, hechos, pasos = comandos(comando), [], 0
    aca, antes, apiladas, funciones, en_curso = cwd, cwd, [], {}, set()
    variables = dict(variables or {"HOME": str(Path.home())})

    def valor(texto):
        def una(m):
            nombre, si = m[1] or m[2], m[3] or ""
            v = aca if nombre == "PWD" else variables.get(nombre)
            return (v or valor(si[2:])) if si[:2] == ":-" else m[0] if v is None else v.rstrip("/") if si else v
        texto = ESTE_REPO.sub(lambda m: ruta(valor(m[1].strip("\"'")), aca) if m[1] else aca, texto)
        texto = VARIABLE.sub(una, texto)
        return texto if len(texto) < 4000 else "$"  # A=$A$A muchas veces

    def cierre(i, hasta, abren, cierra):
        """Dónde termina el bloque que abre el comando `i`."""
        abiertos = 0
        for k in range(i, hasta):
            for x in lista[k] if isinstance(lista[k], list) else ():
                abiertos += (x in abren) - (x == cierra)
                if x == cierra and abiertos <= 0:
                    return k
                if x not in ANTES:
                    break
        return hasta

    def recorrer(i, hasta):
        nonlocal aca, antes, variables, pasos
        pila = []
        while i < hasta:
            w, i, pasos = lista[i], i + 1, pasos + 1
            if w == "(":
                pila.append((aca, antes, dict(variables)))
            elif w == ")":
                aca, antes, variables = pila.pop() if pila else (aca, antes, variables)
            else:
                i = uno(w, i, hasta)

    def uno(w, i, hasta):
        """Un comando simple. Devuelve por dónde seguir: un `for` o una función se llevan su bloque entero."""
        nonlocal aca, antes
        gh_repo = variables.get("GH_REPO", "")
        while w and (w[0] in ANTES or re.match(r"-\w+$", w[0])):  # declare -x R=…
            w = w[1:]
        define = w[:1] == ["function"] and w[1:] or lista[i:i + 2] == ["(", ")"] and len(w) == 1 and w
        if define:
            cuerpo = next((k for k in range(i, min(i + 3, hasta)) if lista[k][0] == "{"), None)
            if define[1:2] == ["{"]:
                cuerpo, lista[i - 1] = i - 1, define[1:]
            if cuerpo is not None:
                fin = cierre(cuerpo, hasta, {"{"}, "}")
                funciones[define[0]] = (cuerpo, fin)
                return fin + 1
        while w:
            m = re.match(r"(\w+)=", w[0])
            if m:
                variables[m[1]] = valor(w[0][m.end():])
            if m or w[0] in ANTES:
                w = w[1:]
            elif os.path.basename(w[0]) in ENVUELVEN:
                con_valor, w = ENVUELVEN[os.path.basename(w[0])], w[1:]
                while w and re.match(r"-|[\d.]+[smhd]?$", w[0]):
                    w = w[2 if w[0] in con_valor else 1:]
            elif w[0] in CON_SEPARADOR and "--" in w:
                w = w[w.index("--") + 1:]
            else:
                break
        if not w:
            return i
        variables["GH_REPO"], gh_repo = gh_repo, variables.get("GH_REPO", "")  # adelante de un comando vale sólo para ése
        que, args = os.path.basename(w[0]), w[1:]
        el_de_aca = repo_del_pr(["-R", gh_repo]) if gh_repo and "$" not in gh_repo else repo_de(aca) if que == "gh" else None
        if que == "gh" and args[1:2] in (["-R"], ["--repo"]):  # gh pr -R acme/faro merge 3
            args = [args[0], *args[3:4], *args[1:3], *args[4:]]
        ayuda = {"--dry-run", "--help"} & set(args)
        if que == "for" and args:
            fin = cierre(i - 1, hasta, {"for", "while", "until", "select"}, "done")
            vueltas = " ".join(valor(a) for a in args[2:]).split() if args[1:2] == ["in"] else []
            if not vueltas or re.search(r"[$`*?{]", "".join(vueltas)):
                vueltas = [""]  # no se sabe qué recorre: el cuerpo se mira una vez, sin la variable
            for v in vueltas[:30 if pasos < TOPE else 1]:
                variables[args[0]] = v
                if not v:
                    del variables[args[0]]
                recorrer(i, fin)
            return fin + 1
        if que in funciones and que not in en_curso and pasos < TOPE:
            suyos = {str(k): variables.get(str(k), "") for k in range(1, 10)}
            variables.update({k: "" for k in suyos}, **{str(k): v for k, v in enumerate([valor(a) for a in args[:9]], 1)})
            en_curso.add(que)
            recorrer(*funciones[que])
            en_curso.discard(que)
            variables.update(suyos)
        elif que in SHELLS or que == "eval":
            k = -1 if que == "eval" else next((k for k, a in enumerate(args) if re.match(r"-\w*c$", a)), len(args))
            if args[k + 1:]:
                hechos.extend(trabajo(valor(" ".join(args)) if que == "eval" else args[k + 1], aca, {**variables, "GH_REPO": gh_repo}))
        elif que == "unset":
            for a in args:
                variables.pop(a, None)
        elif que == "popd":
            aca = apiladas.pop() if apiladas else aca
        elif que in ("cd", "pushd"):
            destino = next((valor(a) for a in args if a != "--" and not re.match(r"-\w", a)), "~")
            if que == "pushd":
                apiladas.append(aca)
            antes, aca = aca, antes if destino == "-" else ruta(destino, aca)
        elif que == "git":
            donde = aca
            while args and args[0].startswith("-"):
                if args[0] == "-C" and args[1:]:
                    donde = ruta(valor(args[1]), donde)
                args = args[2 if args[0] in ("-C", "-c", "--git-dir", "--work-tree") else 1:]
            if args[:2] == ["worktree", "add"]:
                resto = iter(args[2:])
                nueva = next((valor(a) for a in resto if a[:1] != "-" or a in ("-b", "-B", "--reason") and not next(resto, "")), "$")
                nueva = ruta(nueva, donde)
                if "$" not in nueva and repo_de(donde):
                    WORKTREES[str(Path(nueva).resolve())] = repo_de(donde)
            if args[:1] in (["commit"], ["push"]) and not ayuda and not (args[0] == "push" and "-n" in args):
                hechos.append((repo_de(donde), args[0], False))
        elif que == "gh" and args[:1] == ["pr"] and args[1:2] in (["merge"], ["create"]) and not ayuda and "--disable-auto" not in args:
            repo = repo_del_pr([args[k] if len(args[k]) > 200 else valor(args[k]) for k in range(2, len(args))])
            hechos.append((None if "$" in (repo or "") else repo or el_de_aca, f"pr {args[1]}", args[1] == "merge"))
        elif que == "gh" and args[:1] == ["api"] and re.search(r"(?:-X|--method)[ =]?PUT\b", " ".join(args)):
            m = next((m for m in (MERGE_API.match(valor(a)) for a in args[1:] if len(a) < 200) if m), None)
            if m:  # repos/{owner}/{repo}, repos/:owner/:repo y repos/$R son el de acá
                hechos.append((el_de_aca if not m[1] or m[2][0] in "{:" else None if "$" in m[2] else m[2].lower(), "pr merge", True))
        elif que == "wacli" and args[:1] == ["messages"] and args[1:2] in (["list"], ["search"]) or \
                any(a.endswith("wa.py") and b in ("read", "listen") for a, b in zip(w, args)):
            hechos.append((EXTERNO, "leídos", False))
        return i

    recorrer(0, len(lista))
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
    return {"sesion": "", "leido": 0, "subagentes": {}, "agente": None, "sdk": False, "pend": {}, "vault": 0.0, "commits": [], "aviso": 0.0, "worktrees": {}}


def texto_de(contenido) -> str:
    return contenido if isinstance(contenido, str) else " ".join(str(b.get("text") or "") for b in contenido or [] if isinstance(b, dict))


def rechazos(linea: bytes) -> set[str]:
    """Los tool_use que no llegaron a correr: los rechazó el usuario, un permiso o un hook."""
    if b'"is_error":true' not in linea.replace(b'": ', b'":'):
        return set()
    contenido = (cargar(linea).get("message") or {}).get("content")
    return {b.get("tool_use_id") for b in contenido if isinstance(b, dict) and b.get("is_error")
            and NO_CORRIO.match(texto_de(b.get("content")))} if isinstance(contenido, list) else set()


def sumar(e: dict, d: dict, no_corrio: frozenset | set = frozenset(), subagente: str = "") -> None:
    """Un renglón del transcript: actualiza lo pendiente de la sesión. Uno que no se entiende se saltea, y sigue el resto."""
    try:
        _sumar(e, d, no_corrio, subagente)
    except Exception as ex:
        print(f"vault-al-dia: un renglón sin leer: {ex!r}", file=sys.stderr)


def _sumar(e: dict, d: dict, no_corrio: frozenset | set, subagente: str) -> None:
    if d.get("isSidechain") and not subagente:
        return
    if d.get("entrypoint") and not subagente:
        e["sdk"] = str(d["entrypoint"]).startswith("sdk")  # el último: una sesión se puede seguir de otra forma
    if not subagente and e["agente"] is None and d.get("type") == "user" and not d.get("isMeta"):
        t = texto_de((d.get("message") or {}).get("content"))
        if t.strip() and not t.lstrip().startswith("<"):
            e["agente"] = bool(AGENTE.match(t))
    if d.get("type") != "assistant":
        return
    t = segundos(d.get("timestamp", ""))
    for b in (d.get("message") or {}).get("content") or []:
        if not isinstance(b, dict) or b.get("type") != "tool_use" or b.get("id") in no_corrio:
            continue
        nombre, entrada = b.get("name", ""), b.get("input") or {}
        if escribe_vault(nombre, entrada):
            e["vault"] = max(e["vault"], t)
        hechos = trabajo(str(entrada.get("command") or ""), str(d.get("cwd") or "")) if nombre in ("Bash", "Monitor") else []
        if nombre.startswith("mcp__claude-in-chrome__") and CORREO.search(json.dumps(entrada)) or CORREO_MCP.match(nombre):
            hechos.append((EXTERNO, "leídos", False))
        pr = PR_MCP.match(nombre)
        if pr and entrada.get("repo"):
            hechos.append((str(entrada["repo"]).lower(), f"pr {pr[1]}", pr[1] == "merge"))
        e["worktrees"] = {**e["worktrees"], **WORKTREES}
        hechos = [h for h in hechos if h[2] or not subagente or h[0] == "second-brain"]
        merges, llamada, comando = [h for h in hechos if h[2]], str(b.get("id")), str(entrada.get("command") or "")
        if merges:  # cuentan cuando ocurren; lo demás ya
            tareas = de_que_depende(comando, subagente)
            x = {"hechos": merges, "t": t}
            if tareas:
                esperar(llamada, {**x, "hasta": hasta_cuando(comando, t), "tareas": tareas, "sesion": e["sesion"], "agente": not comando_de(tareas)})
                hechos = [h for h in hechos if not h[2]]
            else:
                YA[llamada] = {**x, "agente": bool(subagente) and not entrada.get("run_in_background")}
        anotar(e, t, hechos)


# --- Lo que sigue de fondo ------------------------------------------------------------------------

def comando_de(tareas: list[str]) -> bool:
    return any(t.get("id") in tareas and t.get("command") for t in CORRIENDO)


def de_que_depende(comando: str, subagente: str) -> list[str]:
    """Las tareas de fondo que corren esta llamada. Si en realidad ya terminó, el resultado viene unos renglones después."""
    def es(c):
        return comando.strip() == c or RECORTADO.search(c) and comando.strip().startswith(RECORTADO.sub("", c))
    suyas = [t["id"] for t in CORRIENDO if t.get("command") and es(str(t["command"]).strip())]
    if suyas or not subagente:
        return suyas
    return [t["id"] for t in CORRIENDO if t["id"] == subagente] or [t["id"] for t in CORRIENDO if t.get("type") in ("workflow", "teammate")]


def es_el_merge(w) -> bool:
    return isinstance(w, list) and any(os.path.basename(a) == "gh" for a in w) and any(re.search(r"(^|/)merge$", a) for a in w)


def hasta_cuando(comando: str, t: float) -> float:
    """`gh pr merge 3 && npm run dev`: mergeó hace rato, y lo que sigue no termina. Si el merge es lo último, se espera lo que tarde."""
    for w in reversed(comandos(comando)):
        if es_el_merge(w):
            return t + 40 * 86400
        if isinstance(w, list) and w[0] not in ENSEGUIDA:
            break
    return t + CON_ALGO_CORRIENDO


def esperar(llamada: str, x: dict) -> None:
    """Va a un archivo aparte: con `/clear`, lo de fondo sigue y termina en otra sesión."""
    ESPERA[llamada] = x
    archivo = ESTADO / "espera" / re.sub(r"[^\w.-]", "_", llamada)
    archivo.parent.mkdir(parents=True, exist_ok=True)
    archivo.write_text(json.dumps(x))


def cargar_espera() -> None:
    ESPERA.clear()
    YA.clear()
    for p in (ESTADO / "espera").glob("*"):
        try:
            x = json.loads(p.read_text())
            if {"hechos", "hasta", "tareas", "sesion", "agente"} <= set(x):
                ESPERA[p.name] = {**x, "visto": p.stat().st_mtime}
        except (OSError, ValueError, TypeError):
            continue


def desde_cuando(x: dict, fin: float) -> float:
    """Ocurrió en algún momento hasta `fin`: lo que dice la nota desde ahí lo cuenta; lo de antes, no. Un subagente que lo corrió
    sin esperar nada es como uno de la sesión: le queda el margen."""
    return x["t"] - MARGEN if x["agente"] and fin - x.get("t", 0) < 60 else fin


def soltar(e: dict, llamada: str, t: float, nota: float | None = None, ocurrio: bool = True) -> None:
    x = ESPERA.pop(llamada)
    try:
        (ESTADO / "espera" / llamada).unlink()
    except OSError:  # ya lo avisó otra sesión
        return
    if ocurrio:
        anotar(e, t, x["hechos"], t if nota is None else nota)


def ver_si_termino(e: dict, linea: bytes) -> None:
    """Un comando de fondo termina con un `<task-notification>` que nombra la llamada; el de un subagente, con su resultado."""
    avisos = re.findall(rb"<tool-use-id>([^<]+)</tool-use-id>", linea[:max(linea.rfind(b"<status>"), 0)])
    resultados = re.findall(rb'"tool_use_id": ?"([^"]+)"', linea) if b'"tool_use_id"' in linea else []
    for k in {*avisos, *resultados}:
        llamada = k.decode(errors="replace")
        x = ESPERA.get(llamada) or YA.get(llamada)
        if not x or k not in avisos and not x["agente"]:
            continue
        fin = segundos(str(cargar(linea).get("timestamp") or "")) or time.time()
        if llamada in ESPERA:
            soltar(e, llamada, fin, desde_cuando(x, fin), llamada not in rechazos(linea))
        else:
            anotar(e, fin, YA.pop(llamada)["hechos"], desde_cuando(x, fin))


def soltar_lo_que_ya_no_corre(e: dict) -> None:
    """Sin aviso de que terminó (se cerró Claude Code, por ejemplo): desde la última vez que se lo vio corriendo."""
    siguen = {t["id"] for t in CORRIENDO}
    for llamada, x in list(ESPERA.items()):
        if siguen & set(x["tareas"]) and x["hasta"] < time.time():
            soltar(e, llamada, x["hasta"] - CON_ALGO_CORRIENDO)
        elif siguen & set(x["tareas"]):
            esperar(llamada, {**x, "sesion": e["sesion"]})
        elif x["sesion"] == e["sesion"]:
            soltar(e, llamada, x.get("visto") or time.time())


def anotar(e: dict, t: float, hechos: list, nota: float | None = None) -> None:
    """`nota`: desde cuándo cuenta lo que dice la nota. Si no se dice, queda el margen."""
    for repo, que, fuerte in hechos:
        if (repo, que) == ("second-brain", "commit"):
            e["commits"] = [*e["commits"][-50:], t]
        if repo in SIN_NOTA:
            continue
        p = e["pend"].setdefault(repo, {"desde": t, "t": t, "que": [], "fuerte": False})
        p["nota"] = max(p.get("nota", p["t"] - MARGEN), t - MARGEN if nota is None else nota)
        p["desde"], p["t"], p["fuerte"] = min(p["desde"], t), max(p["t"], t), p["fuerte"] or fuerte  # los subagentes no vienen en orden
        if que not in p["que"]:
            p["que"].append(que)


# --- Lo que sabe el vault -------------------------------------------------------------------------

def notas_por_repo() -> dict[str, list[str]]:
    """Las notas de proyecto o entregable que nombran cada repo en su frontmatter (`repos:` o `repo:`)."""
    mapa: dict[str, list[str]] = {}
    for p in sorted(p for p in (VAULT / "Projects").rglob("*.md") if p.is_file()):
        try:
            with open(p, encoding="utf-8-sig", errors="replace") as f:
                cabeza = f.read(4000)
        except OSError:  # una nota que no se puede leer no apaga el resto
            continue
        if not cabeza.startswith("---"):
            continue
        fm = cabeza.split("\n---", 1)[0]
        if not re.search(r"^type:\s*[\"']?(project|entregable)\b", fm, re.M):
            continue
        for valor in re.findall(r"^repos?:[ \t]*(.*(?:\n[ \t]*- .+)*)", fm, re.M):
            enteros = [x for c in re.findall(r"\"([^\"\n]+)\"|'([^'\n]+)'", valor) for x in c if x]  # con espacios, entre comillas
            for r in [*enteros, *re.findall(r"[\w./~-]*\w", valor)]:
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


def cambio(nota: str, desde: float, hasta: float | None = None) -> bool:
    """¿Cambió lo que dice la nota después de `desde`?"""
    def dice(commit):
        return sin_tareas(git("show", f"{commit}:./{nota}"))  # con ./ el vault puede ser una carpeta de otro repo
    p = VAULT / nota
    if hasta is None and p.exists() and p.stat().st_mtime > desde and sin_tareas(p.read_text(errors="replace")) != dice("HEAD"):
        return True
    topes = [f"--since={int(desde)}"] + ([f"--until={int(hasta)}"] if hasta else [])
    commits = git("log", *topes, "--format=%H", "--", nota).split()
    return bool(commits) and dice(commits[0]) != dice(f"{commits[-1]}^")


def anoto(e: dict, desde: float) -> bool:
    """¿Esta sesión escribió en el vault algo de un proyecto, una persona…? Lo que hizo por Bash se ve en sus commits."""
    return e["vault"] >= desde or any(git("log", f"--since={int(t) - 5}", f"--until={int(t) + 600}", "--format=%h", "--", *CARPETAS)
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
        nota = p.get("nota", p["t"] - MARGEN)  # la versión anterior no lo guardaba
        al_dia = any(cambio(n, nota, hasta) for n in notas) if notas else anoto(e, nota)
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
            if ESPERA or YA:
                ver_si_termino(e, linea)
            como = ENTRADA.search(linea)
            if e["agente"] is None or b'"tool_use"' in linea or como and bool(como[1]) != e["sdk"]:
                sumar(e, cargar(linea), no_corrio)


def leer_subagentes(transcript: Path, e: dict) -> None:
    """Cada subagente escribe en un archivo aparte. De ahí cuentan los merges y lo que anotó en el vault."""
    archivos = []
    for p in (transcript.with_suffix("") / "subagents").rglob("agent-*.jsonl"):
        try:
            archivos.append((p.stat().st_mtime, p.stat().st_size, p))
        except OSError:
            continue
    queda, claves = SUBAGENTES_MAX, (b"merge", b"worktree", VAULT.name.encode(), VAULT.resolve().name.encode())
    for fecha, tam, p in sorted(archivos, reverse=True):
        desde = e["subagentes"].get(p.name, 0)
        desde = max(0 if desde > tam else desde, tam - LECTURA_MAX)
        if fecha < time.time() - VIEJO or queda <= 0:
            break  # lo que no entró se lee en el próximo cierre
        if desde == tam:
            continue
        with open(p, "rb") as f:
            f.seek(desde)
            datos = f.read(tam - desde)
        datos = datos[:datos.rfind(b"\n") + 1]  # el último renglón puede estar a medio escribir
        queda -= len(datos)
        lineas = datos.splitlines(True)
        no_corrio = {i for linea in lineas for i in rechazos(linea)}
        for linea in lineas:
            if ESPERA or YA:
                ver_si_termino(e, linea)
            if b'"tool_use"' in linea and any(x in linea for x in claves):
                sumar(e, cargar(linea), no_corrio, p.stem[len("agent-"):])
        e["subagentes"][p.name] = desde + len(datos)


def proceso(transcript: Path) -> str:
    """Quién la escribió por última vez. El `session_id` de un renglón es el de la primera sesión de esa terminal: `/clear` no lo cambia."""
    with open(transcript, "rb") as f:
        f.seek(max(0, transcript.stat().st_size - 2_000_000))
        for linea in reversed(f.readlines()):
            quien = cargar(linea).get("session_id") if b'"session_id"' in linea else None
            if quien:
                return str(quien)
    return transcript.stem


def anterior(transcript: Path, siguientes: tuple) -> Path | None:
    """La sesión de antes de un `/clear`: de las que escribió la misma terminal, la última."""
    este, otras = proceso(transcript), []
    if este == transcript.stem:
        return None
    for p in transcript.parent.parent.glob("*/*.jsonl"):
        try:
            fecha = p.stat().st_mtime
        except OSError:
            continue
        if fecha > time.time() - VIEJO and p not in (transcript, *siguientes):
            otras.append((fecha, p))
    return next((p for _, p in sorted(otras, reverse=True) if proceso(p) == este), None)


def leer(transcript: Path, siguientes: tuple = ()) -> dict:
    """Lo que se sabe de la sesión, al día. Tras un `/clear` empieza con lo que la otra no llegó a avisar: ya no va a cerrar."""
    e = previo(ESTADO / f"{transcript.stem}.json")
    vieja = None if e["leido"] else anterior(transcript, siguientes)
    if vieja:
        a = leer(vieja, (*siguientes, transcript))
        if not (a["agente"] or a["sdk"]):
            e.update({k: a[k] for k in ("pend", "vault", "commits", "aviso", "worktrees")})
    e["sesion"] = transcript.stem
    WORKTREES.update(e["worktrees"])
    leer_nuevo(transcript, e)
    leer_subagentes(transcript, e)
    return e


def cargar(linea: bytes) -> dict:
    try:
        d = json.loads(linea)
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def previo(archivo: Path) -> dict:
    """Lo que se sabía de la sesión. Si no se entiende, se empieza de cero."""
    try:
        e = {**nuevo(), **json.loads(archivo.read_text())}
        return e if all({"desde", "t", "que", "fuerte"} <= set(p) for p in e["pend"].values()) else nuevo()
    except (OSError, ValueError, TypeError, AttributeError):
        return nuevo()


def hook() -> int:
    evento = json.load(sys.stdin)
    transcript = Path(evento.get("transcript_path") or "")
    if not transcript.is_file() or not (VAULT / "Projects").is_dir():
        return 0
    CORRIENDO[:] = [{**t, "id": str(t.get("id"))} for t in evento.get("background_tasks") or []
                    if t.get("status") not in ("completed", "failed", "killed", "stopped", "cancelled", "canceled")]
    cargar_espera()
    e = leer(transcript)
    soltar_lo_que_ya_no_corre(e)

    def marca(repo, tipo="sin-nota"):  # un archivo vacío por cada cosa ya avisada: su fecha es la del aviso
        return ESTADO / tipo / re.sub(r"[^\w.-]", "_", repo)

    def esta_vez(x):  # una sesión bifurcada copia el transcript: lo mismo, a la misma hora, ya se avisó en la otra
        return marca(f"{x['repo']}-{int(x['t'] * 1000)}", "avisado")

    lista = []
    viejo = min((p["desde"] for p in e["pend"].values()), default=time.time()) < time.time() - CON_ALGO_CORRIENDO
    merge = any(p["fuerte"] for p in e["pend"].values())
    if not (e["agente"] or e["sdk"]) and e["pend"] and not evento.get("stop_hook_active") and (viejo or merge or not CORRIENDO):
        lista = faltan(e, time.time(), notas_por_repo(), avisado=lambda r: marca(r).stat().st_mtime if marca(r).exists() else 0.0)
        for x in [x for x in lista if esta_vez(x).exists()]:
            lista.remove(x)
            del e["pend"][x["repo"]]
    if lista:
        e["aviso"], e["pend"] = time.time(), {}
    ESTADO.mkdir(parents=True, exist_ok=True)
    for x in lista:
        for f in [esta_vez(x)] + ([marca(x["repo"])] if not x["notas"] and x["repo"] != EXTERNO else []):
            f.parent.mkdir(exist_ok=True)
            f.touch()
    for f in (*ESTADO.glob("*.json"), *ESTADO.glob("avisado/*"), *ESTADO.glob("espera/*")):  # Claude Code borra las sesiones a los 30 días
        try:
            if time.time() - f.stat().st_mtime > 40 * 86400:
                f.unlink()
        except OSError:  # otra sesión que cierra a la vez ya la borró
            continue
    archivo = ESTADO / f"{transcript.stem}.json"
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
                if e["agente"] or e["sdk"] or not e["pend"]:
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
    os.umask(0o077)  # como los transcripts: sólo los lee su dueño
    try:
        return hook()
    except Exception as ex:  # un hook nunca rompe el cierre de una sesión
        print(f"vault-al-dia: {ex!r}", file=sys.stderr)
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
