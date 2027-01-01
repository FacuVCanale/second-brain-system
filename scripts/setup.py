#!/usr/bin/env python3
"""Qué hay instalado del sistema, qué falta, y las partes que se arman solas.

    python3 scripts/setup.py             qué hay y qué falta; sólo mira
    python3 scripts/setup.py vault       arma el vault en ~/second-brain; lo que ya existe no se toca
    python3 scripts/setup.py agente      conecta Claude Code con el vault, para todas las carpetas
    ... --dry-run                        dice qué haría, sin escribir nada

`agente` toca cinco cosas de la configuración de Claude Code, y cada una se saltea con `--sin <cual>`: `skills` (cinco enlaces a este repo),
`hooks` (dos entradas en settings.json, con copia antes), `mail` (ahí mismo, las reglas que no dejan mandar ni borrar por el
conector de Gmail), `mcp` (el servidor que lee y escribe el vault) y `claude-md` (una sección al final de CLAUDE.md, con copia antes). Guía completa: docs/setup.es.md. Sólo stdlib.
"""
import argparse
import json
import os
import plistlib
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CASA = Path.home()
VAULT = CASA / "second-brain"
CLAUDE = Path(os.environ.get("CLAUDE_CONFIG_DIR") or CASA / ".claude").expanduser()
CLAUDE_JSON = (CLAUDE if os.environ.get("CLAUDE_CONFIG_DIR") else CASA) / ".claude.json"
MAC = sys.platform == "darwin"

SKILLS = ("entrada", "panorama", "second-brain", "yogurt-os", "escuchar-audios")
PLUGINS = {"dataview": "Dataview", "templater-obsidian": "Templater", "obsidian-tasks-plugin": "Tasks", "obsidian-git": "Git"}
CARPETAS = ("People", "Companies", "Projects", "Meetings", "Notes", "Inbox", "Archive", "Library/Models", "Library/Papers",
            "Library/Datasets", "Library/Concepts", "Brain/Decisions", "Brain/Stack", "_meta/Attachments")
CLAVES = (".env", ".env.*", "**/.obsidian/plugins/*/data.json", "**/.claude/settings.local.json")  # lo que suele guardar alguna, en cualquier carpeta
MARCA = "<!-- second-brain-system -->"
# El asterisco de «Gmail*» es por las otras cuentas: cada una llega como un conector más, «Gmail» y unas letras. Un filtro sigue escondiendo mails después de la sesión.
# «sensitive» es apply_sensitive_*_label, que sólo pone papelera o spam. label_* no descarta esas dos, y etiqueta también lo que
# llegue después al hilo; para etiquetar queda update_message_labels. update_label y update_draft cambian lo que el usuario ya tenía.
MAIL = tuple(f"mcp__claude_ai_Gmail*__{x}" for x in ("*send*", "*reply*", "*forward*", "*create_filter*", "*delete*", "*trash*", "*spam*", "*sensitive*", "label_*", "update_label", "update_draft"))
MCP = ("npx", "-y", "@bitbonsai/mcpvault@latest")

PRIMER_COMMIT = tuple(("git", "-C", str(VAULT), *a) for a in (("init",), ("symbolic-ref", "HEAD", "refs/heads/main"), ("add", "-A", "."), ("commit", "-m", "Vault inicial")))

SI, NO, OPCIONAL, INFO = "✓", "✗", "–", "?"


# --- Mirar ------------------------------------------------------------------------------------------

def correr(*cmd, espera=20):
    """(salió bien, stdout). Un programa que no está, o que se cuelga, es «no»."""
    entorno = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=espera, env=entorno, stdin=subprocess.DEVNULL)
        return r.returncode == 0, r.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return False, ""


def leer_json(ruta):
    try:
        d = json.loads(ruta.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def hay(ruta):
    """También si es un enlace roto: es del usuario y no se pisa."""
    return ruta.exists() or ruta.is_symlink()


def leer_plist(ruta):
    try:
        d = plistlib.loads(ruta.read_bytes())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError, plistlib.InvalidFileException):
        return {}


def roto(enlace):
    return enlace.is_symlink() and not enlace.exists()


def de_verdad(archivo):
    """El archivo al que lleva un enlace: se escribe ese y el enlace queda."""
    try:
        real = archivo.resolve()
    except RuntimeError as e:
        raise OSError(e)
    if real.is_symlink():
        raise OSError(f"{archivo} es un enlace que da vueltas")
    return real


def brew(formula):
    return f"brew install {formula}" if MAC else "con el gestor de paquetes de tu sistema"


def claude():
    """Cómo se lo llama: su instalador lo deja en ~/.local/bin, donde la terminal de una Mac nueva no busca."""
    suelto = CASA / ".local/bin/claude"
    return "claude" if shutil.which("claude") else str(suelto) if suelto.exists() else None


def claude_viejo():
    """Antes de la 2.1.166 las reglas con asterisco se ignoran sin avisar. Si no se sabe la versión, no es un «viejo»."""
    version = re.match(r"(\d+)\.(\d+)\.(\d+)", correr(claude() or "claude", "--version")[1])
    return bool(version) and tuple(map(int, version.groups())) < (2, 1, 166)


def al_path():
    perfil = {"zsh": "~/.zshrc", "bash": "~/.bash_profile" if MAC else "~/.bashrc"}.get(Path(os.environ.get("SHELL", "")).name)
    return "corré esto y abrí otra terminal: " + f"""echo 'export PATH="$HOME/.local/bin:$PATH"' >> {perfil}""" if perfil else \
        "sumá ~/.local/bin al PATH"


def identidad():
    """Sin esto git firma con un mail inventado, o no commitea. Se mira desde el vault: este repo puede tener otra."""
    donde = str(VAULT if VAULT.is_dir() else CASA)
    return all(correr("git", "-C", donde, "config", "--get", c)[1] for c in ("user.name", "user.email"))


def base():
    def version(cmd, minimo):
        partes = [int(n) for n in re.findall(r"\d+", correr(cmd, "--version")[1])[:2]]
        return partes >= minimo if partes else False

    hay_git = correr("git", "--version")[0]
    yield (SI if hay_git and identidad() else NO, "git, con tu nombre y tu mail",
           'git config --global user.name "Tu nombre" && git config --global user.email "tu@mail.com"' if hay_git else
           "xcode-select --install" if MAC else brew("git"))
    yield SI if version("node", [18]) else NO, "Node 18 o más", brew("node")
    yield SI if sys.version_info >= (3, 9) else NO, "Python 3.9 o más", brew("python")
    yield (SI if claude() == "claude" else NO, "Claude Code",
           f"está, pero la terminal no lo encuentra; {al_path()}" if claude() else "curl -fsSL https://claude.ai/install.sh | bash")
    hay_gh = shutil.which("gh")
    yield (SI if hay_gh and correr("gh", "auth", "status")[0] else OPCIONAL, "gh, con tu cuenta de GitHub",
           "gh auth login" if hay_gh else f"{brew('gh')} && gh auth login" if MAC else f"{brew('gh')}, y después gh auth login")


def sin_ignorar(*lineas):
    """Cuáles de esas líneas no están en el .gitignore del vault. El que tapa `.obsidian` entero alcanza, si no deja afuera nada."""
    try:
        estan = {x.strip() for x in (VAULT / ".gitignore").read_text(encoding="utf-8", errors="replace").splitlines()}
    except OSError:
        estan = set()
    tapado = estan & {".obsidian", ".obsidian/"} and not any(x[0] == "!" and ("obsidian" in x or "plugins" in x) for x in estan if x)
    return [c for c in lineas if not {c, c.lstrip("/")} & estan and not (".obsidian/" in c and tapado)]


def claves_por_entrar(hay_commits):
    """Lo que suele guardar claves y entraría al historial, según el .gitignore. Sin historial lo mira con uno prestado, vacío."""
    def mirar(*g):
        return correr("git", "-C", str(VAULT), *g, "-c", "core.quotepath=off", "ls-files", "--others", "--exclude-standard", "--", *por_git(CLAVES))[1].splitlines()
    if hay_commits:
        claves = mirar()
    else:
        try:
            with tempfile.TemporaryDirectory() as prestado:
                correr("git", "init", "-q", "--bare", prestado)
                claves = mirar(f"--git-dir={prestado}", f"--work-tree={VAULT}")
        except OSError as e:
            return INFO, "no pude revisar si hay claves por entrar al historial", f"{e}"
    if claves and sin_ignorar(*CLAVES):
        return NO, f"archivos que suelen guardar claves, por entrar al historial ({len(claves)})", "para dejarlos afuera: python3 scripts/setup.py vault"
    return claves and (INFO, f"por entrar al historial, porque tu .gitignore los deja pasar: {nombrar(claves)}",
                       "miralos antes de guardar lo nuevo: suelen guardar claves")


def ya_en_git(claves):
    return (INFO, f"cambió algo que suele guardar claves y ya está en git: {nombrar(claves)}",
            f"miralo antes de guardar lo nuevo. Si alguno tiene una clave: {shlex.join(('git', '-C', str(VAULT), 'rm', '--cached', '-f', '--', *claves))} && python3 scripts/setup.py vault")


def nombrar(archivos):
    return ", ".join(archivos[:5]) + ("…" if archivos[5:] else "")


def por_git(lineas):
    """Las mismas líneas, como las pide un comando de git: el vault puede ser una carpeta del repo. Un `.env` de ejemplo no tiene claves."""
    return [f":(glob)**/{c}" for c in lineas] + [f":(exclude,glob)**/.env.{c}" for c in ("example", "sample", "template")]


def mismo(a, b):
    """La misma carpeta, aunque esté escrita con otra mayúscula o con el tilde de otra forma."""
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def git_del_vault():
    """(git lo puede leer, la raíz del repo que lo guarda, si ya guardó algo). Un repo de afuera que lo ignora no lo guarda."""
    g = ("git", "-C", str(VAULT))
    raiz = correr(*g, "rev-parse", "--show-toplevel")[1]
    anda = correr("git", "--version")[0] and bool(raiz or not hay(VAULT / ".git"))
    guardo = bool(raiz and correr(*g, "log", "-1", "--format=%h", "--", ".")[1])
    if raiz and not guardo and not mismo(raiz, VAULT):
        if mismo(raiz, CASA) or correr("git", "-C", raiz, "check-ignore", "-q", str(VAULT.resolve() / "_meta/taxonomy.md"))[0]:
            raiz = ""
    return anda, raiz, guardo


NO_LEE = "git no puede leer el vault", f"para ver por qué: {shlex.join(('git', '-C', str(VAULT), 'status'))}"


def vault():
    if not (VAULT / "_meta/taxonomy.md").exists():
        yield NO, f"el vault, en {VAULT}", "python3 scripts/setup.py vault"
        return
    yield SI, f"el vault, en {VAULT}", ""
    anda, raiz, guardo = git_del_vault()
    if not anda:
        yield (NO, *NO_LEE)
    elif not guardo and (not raiz or mismo(raiz, VAULT)):
        agregadas = correr("git", "-C", str(VAULT), "-c", "core.quotepath=off", "ls-files", "--", *por_git(CLAVES))[1].splitlines() if raiz else []
        if agregadas:  # con un `git add`, todavía sin commit
            yield ya_en_git(agregadas)
        claves = claves_por_entrar(False)
        if claves:
            yield claves
        if not claves or claves[0] == INFO:
            yield NO, "historial de git del vault", " && ".join(shlex.join(c) for c in PRIMER_COMMIT)
    else:
        g = ("git", "-C", str(VAULT))

        def con_claves(*cuales):
            """Lo que suele guardar claves en esos commits, para decirlo. Mira todo el repo, que es lo que sube un push."""
            pudo, salida = correr("git", "-C", raiz, "-c", "core.quotepath=off", "log", *cuales, "--full-history", "--diff-filter=d", "--format=", "--name-only", "--", *por_git(CLAVES), espera=90)
            viejas = sorted(set(salida.splitlines()))
            return f"hay archivos que suelen guardar claves: {nombrar(viejas)}" if viejas else "" if pudo else "no pude revisar si hay claves, porque es muy largo"
        remoto = re.sub(r"//[^/@]*@", "//", correr(*g, "remote", "get-url", "origin")[1])  # puede traer un token
        en_github = not remoto.startswith(("/", "file:")) and re.search(r"github[^/:]*[/:]+([^/]+/[^/]+?)(?:\.git)?/*$", remoto, re.I)  # también con un alias de ssh
        ve = correr("gh", "repo", "view", en_github[1], "--json", "visibility", "--jq", ".visibility")[1] if en_github else \
            "LOCAL" if remoto.startswith(("/", "file:")) else ""
        if ve == "PUBLIC":
            yield NO, "el vault está PÚBLICO en GitHub: lo puede leer cualquiera", "pasalo a privado en Settings del repo → Danger Zone"
        elif ve:
            yield SI, "copia del vault" + (" en GitHub" if en_github else ""), ""
        elif remoto:
            yield INFO, "copia del vault", f"no pude ver si es privada: miralo en {remoto}"
        elif not mismo(raiz, VAULT):
            yield OPCIONAL, "copia del vault en GitHub", f"es una carpeta de otro repo, {raiz}: la copia es la de ese repo"
        else:
            viejas = con_claves("--all")
            if viejas:
                yield (INFO, f"en el historial del vault {viejas}",
                       "miralo antes de crear la copia, que sube todo el historial. Si alguno tiene una clave, pedile al agente que lo saque de ahí")
            yield (OPCIONAL, "copia del vault en GitHub",
                   shlex.join(("gh", "repo", "create", "second-brain", "--private", "--source", str(VAULT), "--remote", "origin", "--push")))
        cambios = len(correr(*g, "status", "--porcelain", ".")[1].splitlines())  # el punto: puede ser una carpeta de otro repo
        tocadas = correr(*g, "-c", "core.quotepath=off", "diff", "--relative", "--name-only", "--diff-filter=d", "HEAD", "--", *por_git(CLAVES))[1].splitlines()
        if tocadas:
            yield ya_en_git(tocadas)
        claves = claves_por_entrar(True)
        if claves:
            yield claves
        if claves and claves[0] == NO:
            pass
        elif cambios and ve == "PUBLIC":
            yield INFO, f"hay cambios del vault sin guardar en git ({cambios})", "guardalos cuando el repo sea privado"
        elif cambios:
            yield NO, f"guardar en git lo nuevo del vault ({cambios})", f"{shlex.join((*g, 'add', '-A', '.'))} && {shlex.join((*g, 'commit', '-m', 'Mi vault'))}"
        otros = sorted({p.parent.name for n in ("*/.git", "*/*/.git") for p in VAULT.resolve().glob(n)
                        if not (p.parent.is_symlink() or p.parent.parent.is_symlink())})
        if otros and not (VAULT / ".gitmodules").exists():
            yield INFO, f"hay otro repo adentro del vault: {', '.join(otros)}", "el historial del vault no guarda lo que tiene adentro"
        if remoto and correr(*g, "log", "--format=%h", "HEAD", "--not", "--remotes")[1]:
            viejas = con_claves("HEAD", "--not", "--remotes")
            if ve in ("PUBLIC", ""):  # subirlo no tiene vuelta atrás
                yield INFO, "hay commits del vault sin subir", "no los subas hasta saber que la copia es privada"
            elif viejas:
                yield (NO, f"en los commits del vault sin subir {viejas}",
                       "miralo antes de subirlos. Si alguno tiene una clave, pedile al agente que lo saque de esos commits")
            else:
                yield NO, "subir a la copia los últimos commits del vault", shlex.join((*g, "push", "-u", "origin", "HEAD"))
    if roto(VAULT / "life-planner"):
        yield NO, "el planner adentro del vault", "python3 scripts/setup.py vault"
    obsidian = Path("/Applications/Obsidian.app").exists() or shutil.which("obsidian")
    yield SI if obsidian else OPCIONAL if MAC else INFO, "Obsidian, para verlo", brew("--cask obsidian") if MAC else "https://obsidian.md"
    faltan = [n for i, n in PLUGINS.items() if not (VAULT / ".obsidian/plugins" / i / "manifest.json").exists()]
    yield (SI if not faltan else OPCIONAL, "plugins de Obsidian",
           f"faltan {', '.join(faltan)}: Settings → Community plugins → Browse")


def partes(comando):
    """Las palabras de un comando. El de otro hook puede ser cualquier cosa: si no se entiende, ninguna."""
    try:
        return shlex.split(comando) if isinstance(comando, str) else []
    except ValueError:
        return []


def apunta_a(comando, script):
    """¿El comando de un hook corre este script? Por otra ruta también vale, y desde otra copia del repo: dos avisarían doble."""
    rutas = [Path(q).expanduser() for p in partes(comando) if p.endswith(".py") for q in (p, os.path.expandvars(p))]
    return any(r.exists() and (r.resolve() == script.resolve() or r.name == script.name) for r in rutas)


def hooks():
    """Los dos hooks: (evento, matcher, script, argumento)."""
    return (("Stop", None, REPO / "scripts/vault-al-dia.py", "hook"),
            ("PostToolUse", "Edit|Write|MultiEdit|mcp__second-brain__(write|patch)_note", VAULT / "_meta/scripts/check_conventions.py", "--hook"))


def ordenes(ajustes, evento):
    """Los hooks de un evento. Lo que no tiene la forma esperada se saltea: es de otro."""
    todos = ajustes.get("hooks")
    grupos = todos.get(evento) if isinstance(todos, dict) else None
    listas = [g.get("hooks") for g in grupos if isinstance(g, dict)] if isinstance(grupos, list) else []
    return [h for x in listas if isinstance(x, list) for h in x if isinstance(h, dict)]


def hook_puesto(ajustes, evento, script):
    return any(apunta_a(h.get("command", ""), script) for h in ordenes(ajustes, evento))


def hook_movido(ajustes, evento, script):
    """El que puso `agente` cuando el script estaba en una carpeta que ya no existe."""
    for h in ordenes(ajustes, evento):
        p = partes(h.get("command"))
        if p[:2] == ["[", "-f"] and "exec" in p and Path(p[2]).name == script.name and not Path(p[2]).exists():
            return h
    return None


def nombra_el_vault(texto):
    return re.search(rf"(~|\$HOME|{re.escape(str(CASA))})/second-brain(?![\w-])", texto)


def repo_viejo(texto):
    """La carpeta de este repo que quedó escrita en la sección que puso `agente`, si ya no existe."""
    m = re.search(rf"{MARCA}.*?`([^`\n]+)/state/tasks\.md`.*?{MARCA}", texto, re.S)
    return m[1] if m and not Path(m[1]).expanduser().exists() else None


def mcp_puesto():
    """Sólo los nombres y los argumentos: ese archivo guarda claves y no se imprime."""
    servidores = leer_json(CLAUDE_JSON).get("mcpServers")
    return isinstance(servidores, dict) and any(
        nombre == "second-brain" or isinstance(s, dict) and str(VAULT) in [str(a).rstrip("/") for a in s.get("args") or []]
        for nombre, s in servidores.items())


def la_pone(s):
    """Si `setup.py agente` puede enlazar esa skill: no hay nada con ese nombre, o es un enlace de este repo antes de moverlo."""
    enlace = CLAUDE / "skills" / s
    return roto(enlace) and os.readlink(enlace).endswith(f".claude/skills/{s}") or not (enlace.exists() or enlace.is_symlink())


def reglas_que_faltan(ajustes):
    permisos = ajustes.get("permissions")
    puestas = permisos.get("deny") if isinstance(permisos, dict) else None
    return [x for x in MAIL if x not in (puestas if isinstance(puestas, list) else ())]


def agente():
    falta = "python3 scripts/setup.py agente"
    sin = [s for s in SKILLS if not (CLAUDE / "skills" / s / "SKILL.md").exists()]
    ajenas = [s for s in SKILLS if s not in sin and (CLAUDE / "skills" / s).resolve() != (REPO / ".claude/skills" / s).resolve()]
    estorban = [str(CLAUDE / "skills" / s) for s in sin if not la_pone(s)]
    if estorban:
        yield NO, "hay algo que no es una skill donde van las de este repo", f"mové o borrá {', '.join(estorban)}, y después: {falta}"
        sin = [s for s in sin if la_pone(s)]
    if sin or not (ajenas or estorban):
        yield SI if not sin else NO, "las skills, desde cualquier carpeta", f"faltan {', '.join(sin)}: {falta}"
    if ajenas:
        yield INFO, f"skills que no son las de este repo: {', '.join(ajenas)}", f"ya tenías otras con ese nombre en {CLAUDE / 'skills'}; las de acá andan con Claude Code abierto en {REPO}"
    ajustes = leer_json(CLAUDE / "settings.json")
    if ajustes.get("disableAllHooks") is True:
        yield NO, "los hooks están apagados", f"sacá `disableAllHooks` de {CLAUDE / 'settings.json'}"
    for (evento, _, script, _), nombre in zip(hooks(), ("aviso al cerrar sin anotar", "control de las convenciones")):
        yield SI if hook_puesto(ajustes, evento, script) else NO, f"hook: {nombre}", falta
    sin_reglas = reglas_que_faltan(ajustes)
    yield (NO if sin_reglas or claude_viejo() else SI, "en la terminal, el conector de Gmail no puede mandar ni borrar",
           falta if sin_reglas else "esta versión de Claude Code no entiende esas reglas: claude update")
    yield SI if mcp_puesto() else NO, "el vault como herramienta (MCP)", falta
    md = CLAUDE / "CLAUDE.md"
    texto = md.read_text(encoding="utf-8", errors="replace") if md.exists() else ""
    yield SI if nombra_el_vault(texto) and not repo_viejo(texto) else NO, "tu CLAUDE.md nombra el vault y este repo", falta


def planner():
    archivo = REPO / "state/config.json"
    config = leer_json(archivo)
    if archivo.exists() and not config:
        yield NO, "state/config.json está mal escrito", "que sea JSON válido: un objeto, sin comas de más"
    hay = all((REPO / "state" / f).exists() for f in ("config.json", "context.md", "goals.md", "tasks.md"))
    yield SI if hay else NO, "tus datos del planner", "/onboarding, en Claude Code"
    if config.get("drive") is False or not config:
        yield OPCIONAL, "copia del planner en Google Drive", "docs/SYNC.md"
    else:
        cache = re.search(r"Cache dir:\s*(.+)", correr("rclone", "config", "paths")[1])
        clave = re.sub(r"[\s\\/:?*]", "_", str(REPO / "state")).strip("_")  # así nombra rclone lo que ya sincronizó
        ok = cache and any(p.name.startswith(clave + "..") and p.suffix == ".lst" for p in Path(cache[1].strip(), "bisync").glob("*"))
        yield SI if ok else NO, "copia del planner en Google Drive", "docs/SYNC.md; si ya está configurada, ./scripts/drive-sync.sh resync"
    if MAC:
        plists = [leer_plist(p) for p in (CASA / "Library/LaunchAgents").glob("*limpieza-semanal*.plist")]
        ok = any(Path(str(a)).exists() for p in plists for a in p.get("ProgramArguments") or [] if "limpieza-semanal.sh" in str(a))
        yield (SI if ok else NO if plists else OPCIONAL, "limpieza de los domingos",
               ("apunta a una carpeta que ya no está; instalala de nuevo: " if plists else "") + "docs/PLANNER.md")


def fuentes():
    if MAC:
        yield (SI if Path("/Applications/Yogurt.app").exists() else OPCIONAL, "reuniones: Yogurt", brew("--cask yogurt"))
    if not shutil.which("wacli"):
        yield OPCIONAL, "WhatsApp: wacli", "brew install openclaw/tap/wacli"
    else:
        # sin su carpeta no hay nada vinculado, y preguntarle a wacli la crearía
        carpetas = (os.environ.get("WACLI_STORE_DIR"), CASA / ".wacli", CASA / ".local/state/wacli")
        ok, texto = correr("wacli", "auth", "status", "--json") if any(c and Path(c).exists() for c in carpetas) else (False, "")
        vinculado = ok and '"authenticated":true' in texto.replace(" ", "")
        yield SI if vinculado else NO, "WhatsApp: teléfono vinculado", "escaneá con el teléfono el QR que muestra: wacli auth"
        chats = REPO / "state/chats.txt"
        lineas = chats.read_text(encoding="utf-8").splitlines() if chats.exists() else []
        hay = any(x.strip() and not x.startswith("#") for x in lineas)
        yield SI if hay else NO, "WhatsApp: qué chats se pueden leer", "/onboarding, en Claude Code"
    sin = [p for p in ("uv", "ffmpeg") if not shutil.which(p)]
    yield SI if not sin else OPCIONAL, "audios a texto: uv y ffmpeg", brew(" ".join(sin))
    yield INFO, "calendario y mail", "no se ven desde acá: /mcp, en Claude Code"


def estado():
    for titulo, partes in (("Lo básico", base), ("El vault: lo que sabés", vault), ("El agente", agente),
                           ("El planner: lo que tenés que hacer", planner), ("Las fuentes", fuentes)):
        print(f"\n{titulo}")
        for marca, nombre, como in partes():
            print(f"  {marca} {nombre}" + (f"  →  {como}" if marca != SI and como else ""))
    print(f"\n{SI} está   {NO} falta   {OPCIONAL} opcional, no está   {INFO} hay que mirarlo a mano")


# --- Armar el vault ---------------------------------------------------------------------------------

def piezas_del_vault():
    """(origen, destino relativo). Las plantillas y el schema tienen una sola copia en el repo."""
    ajustes_propios = (VAULT / ".obsidian").exists()
    for p in sorted((REPO / "vault").rglob("*")):
        if ajustes_propios and ".obsidian" in p.parts:
            continue
        if p.is_file() and "__pycache__" not in p.parts and p.name != ".DS_Store":
            yield p, p.relative_to(REPO / "vault")
    for p in sorted((REPO / "templates").glob("*.md")):
        yield p, Path("Templates") / p.name
    yield REPO / "docs/schema.es.md", Path("_meta/taxonomy.md")


def armar_vault(seco):
    if (VAULT.exists() or VAULT.is_symlink()) and not VAULT.is_dir():
        print(f"{VAULT} existe y no es una carpeta" + (": es un enlace roto" if roto(VAULT) else "") + ". No lo toco.")
        return 1
    vacio = not VAULT.exists() or not any(VAULT.iterdir())
    armado = (VAULT / "_meta/taxonomy.md").exists()  # se copia al final: si está, lo que falta lo sacó el usuario
    nuevos = [] if armado else [(o, d) for o, d in piezas_del_vault() if not hay(VAULT / d)]
    carpetas = [] if armado else [c for c in CARPETAS if not hay(VAULT / c)]
    print(f"{VAULT}: " + ("vault nuevo" if vacio else "ya está armado; miro sólo el enlace al planner" if armado else
                          "ya tiene cosas; agrego sólo lo que falta y no toco nada de lo que hay"))
    for _, d in nuevos:
        print(f"  + {d}")
    for c in carpetas:
        print(f"  + {c}/")
    enlace = VAULT / "life-planner"
    enlazar = roto(enlace) or not enlace.exists()
    if enlazar:
        print(f"  + life-planner → {REPO}")
    ignorados = VAULT / ".gitignore"
    previo = ignorados.read_bytes() if ignorados.exists() else b""
    ignorar = [] if Path(".gitignore") in [d for _, d in nuevos] else \
        sin_ignorar(*(["/life-planner"] if enlazar or enlace.is_symlink() else []), *CLAVES)
    if ignorar:
        print(f"  + en tu .gitignore: {', '.join(ignorar)} (el enlace vale sólo en esta máquina; lo demás suele guardar claves)")
    if not (nuevos or carpetas or enlazar or ignorar):
        print("  no falta nada")
    if seco:
        print("No escribí nada.")
        return 0
    for c in carpetas:
        (VAULT / c).mkdir(parents=True, exist_ok=True)
        (VAULT / c / ".gitkeep").touch()  # git no guarda carpetas vacías
    for o, d in nuevos:
        (VAULT / d).parent.mkdir(parents=True, exist_ok=True)
        tmp = VAULT / d.with_name(d.name + ".tmp")  # si se corta, no queda una nota a medias que después parezca tuya
        shutil.copyfile(o, tmp)
        tmp.replace(VAULT / d)
    if enlazar:
        try:
            if roto(enlace):  # el repo se movió
                enlace.unlink()
            enlace.symlink_to(REPO, target_is_directory=True)
        except OSError as e:
            print(f"  no pude crear el enlace al planner ({e}); el resto quedó")
    if ignorar:  # arriba de lo que había: en git gana la última línea, y así una excepción tuya sigue valiendo
        reemplazar(ignorados.resolve(), "".join(f"{c}\n" for c in ignorar).encode() + previo.removeprefix(b"\xef\xbb\xbf"))
    if vacio and git_del_vault()[1]:
        print(f"Es una carpeta de otro repo, {git_del_vault()[1]}: su historial es el de ese repo. Guardá ahí lo nuevo.")
    elif vacio:
        if identidad() and all(correr(*c)[0] for c in PRIMER_COMMIT):
            print("Primer commit hecho.")
        else:
            print("Quedó sin commit. Si a git le falta tu nombre y tu mail, ponelos (python3 scripts/setup.py dice cómo) y después corré:")
            print("  " + " && ".join(shlex.join(c) for c in PRIMER_COMMIT))
    elif not armado and not git_del_vault()[0]:
        print(": ".join(NO_LEE))
    elif not armado and not git_del_vault()[1]:
        claves = claves_por_entrar(False)
        if claves:
            print(f"Ojo, {claves[1]} ({claves[2]}).")
        print("No tiene git. Para que tenga historial: " + " && ".join(shlex.join(c) for c in PRIMER_COMMIT))
    return 0


# --- Conectar el agente -----------------------------------------------------------------------------

def leer(archivo):
    """El texto con sus saltos de línea como están, o None si no es UTF-8."""
    if not archivo.exists():
        return ""
    try:
        with open(archivo, encoding="utf-8", newline="") as f:
            return f.read()
    except UnicodeDecodeError:
        return None


def reemplazar(archivo, datos, copiar=False):
    """De una: si se corta, queda el viejo entero."""
    permisos = 0o644
    if archivo.exists():
        if not os.access(archivo, os.W_OK):
            raise PermissionError(f"{archivo} es de sólo lectura")
        permisos = stat.S_IMODE(archivo.stat().st_mode)
        if copiar:
            copia = archivo.with_name(f"{archivo.name}.{time.strftime('%Y%m%d-%H%M%S')}.bak")
            shutil.copy2(archivo, copia)
            print(f"    copia del anterior: {copia}")
    abierto, nombre = tempfile.mkstemp(prefix=f"{archivo.name}.", suffix=".tmp", dir=archivo.parent)  # puede traer claves: nadie más lo lee
    try:
        with open(abierto, "wb") as f:
            f.write(datos)
        Path(nombre).chmod(permisos)
        Path(nombre).replace(archivo)
    except OSError:
        Path(nombre).unlink()
        raise


def escribir(archivo, texto):
    archivo.parent.mkdir(parents=True, exist_ok=True)
    reemplazar(archivo, texto.encode("utf-8"), copiar=True)


def poner_skills(seco):
    destino = CLAUDE / "skills"
    for s in SKILLS:
        enlace, origen = destino / s, REPO / ".claude/skills" / s
        if enlace.exists() and enlace.resolve() == origen.resolve():
            continue
        if not la_pone(s):
            print(f"  skills: ya tenés otra «{s}» en {enlace}; no la toco")
            continue
        print(f"  + skill {s} → {origen}")
        if not seco:
            destino.mkdir(parents=True, exist_ok=True)
            if enlace.is_symlink():
                enlace.unlink()
            enlace.symlink_to(origen, target_is_directory=True)


def poner_ajustes(seco, sin):
    """Los hooks y las reglas del mail van en el mismo archivo: una sola escritura y una sola copia."""
    partes = [p for p in (("hooks", "hooks", [e for e, *_ in hooks()], sumar_hooks), ("mail", "permissions", ["deny"], sumar_mail)) if p[0] not in sin]
    if not partes:
        return 0
    archivo = de_verdad(CLAUDE / "settings.json")
    texto = leer(archivo)
    try:
        ajustes = json.loads("no" if texto is None else texto.strip() or "{}")
        if not isinstance(ajustes, dict):
            raise ValueError
    except ValueError:
        print(f"  {' y '.join(p[0] for p in partes)}: no entiendo {archivo}; no lo toco")
        return 1
    antes, mal = json.dumps(ajustes), 0
    for nombre, seccion, listas, sumar in partes:
        actual = ajustes.get(seccion) or {}
        if isinstance(actual, dict) and all(isinstance(actual.get(x) or [], list) for x in listas):
            sumar(ajustes)
        else:
            print(f"  {nombre}: no entiendo `{seccion}` en {archivo}; no lo toco")
            mal = 1
    if not seco and json.dumps(ajustes) != antes:
        nuevo = json.dumps(ajustes, ensure_ascii=False, indent=2)
        if nuevo != nuevo.encode("utf-8", "replace").decode():  # un emoji cortado a la mitad: sólo se puede escribir como \ud83d
            nuevo = json.dumps(ajustes, indent=2)
        escribir(archivo, nuevo + "\n")
    return mal


def sumar_hooks(ajustes):
    faltan = [h for h in hooks() if not hook_puesto(ajustes, h[0], h[2])]
    for evento, matcher, script, arg in faltan:
        if not script.exists():
            print(f"  hooks: falta {script}; primero va `setup.py vault`")
            continue
        movido = hook_movido(ajustes, evento, script)
        print(f"  {'~' if movido else '+'} hook {evento}: {script.name}")
        q = shlex.quote(str(script))
        # si el archivo se movió o no hay python3, deja pasar en vez de romper cada sesión
        orden = {"type": "command", "command": f"[ -f {q} ] && command -v python3 >/dev/null || exit 0; exec python3 {q} {arg}", "timeout": 20}
        if movido:
            movido.update(orden)
            continue
        grupo = {**({"matcher": matcher} if matcher else {}), "hooks": [orden]}
        ajustes["hooks"] = ajustes.get("hooks") or {}
        ajustes["hooks"][evento] = [*(ajustes["hooks"].get(evento) or []), grupo]


def sumar_mail(ajustes):
    faltan = reglas_que_faltan(ajustes)
    if faltan:
        print(f"  + mail: {len(faltan)} reglas para que el conector de Gmail no mande ni borre")
        permisos = ajustes["permissions"] = ajustes.get("permissions") or {}
        permisos["deny"] = [*(permisos.get("deny") or []), *faltan]


def poner_mcp(seco):
    if mcp_puesto():
        return 0
    cmd = (claude() or "claude", "mcp", "add", "--scope", "user", "second-brain", "--", *MCP, str(VAULT))
    print(f"  + {shlex.join(cmd)}")
    if seco:
        return 0
    if correr(*cmd, espera=60)[0]:
        return 0
    print("    no salió; corré esa línea a mano" if claude() else "    falta Claude Code; python3 scripts/setup.py dice cómo instalarlo")
    return 1


def poner_claude_md(seco):
    md = de_verdad(CLAUDE / "CLAUDE.md")
    texto = leer(md)
    if texto is None:
        print(f"  claude-md: {md} no está en UTF-8; no lo toco")
        return 1
    viejo = repo_viejo(texto)
    if viejo:
        print(f"  ~ {md}: {viejo} → {REPO}")
        if not seco:  # sólo la ruta y sólo en la sección: lo que el usuario le haya sumado queda
            a, seccion, b = texto.split(MARCA, 2)
            escribir(md, MARCA.join((a, seccion.replace(viejo, str(REPO)), b)))
        return 0
    if nombra_el_vault(texto):
        return 0
    print(f"  + sección «Second brain» al final de {md}")
    if seco:
        return 0
    bloque = (REPO / "examples/claude-md.example.md").read_text(encoding="utf-8").replace("<REPO>", str(REPO))
    seccion = f"{MARCA}\n{bloque.strip()}\n{MARCA}\n"
    salto = "\r\n" if "\r\n" in texto else "\n"
    escribir(md, (texto.rstrip() + salto * 2 if texto.strip() else "") + seccion.replace("\n", salto))
    return 0


def conectar_agente(seco, sin):
    if not (VAULT / "_meta/taxonomy.md").exists():
        print(f"Primero el vault: no hay uno en {VAULT}. python3 scripts/setup.py vault")
        return 1
    print(f"{CLAUDE}:")
    mal = 0
    for nombre, poner in (("skills", poner_skills), ("settings.json", lambda seco: poner_ajustes(seco, sin)), ("mcp", poner_mcp), ("claude-md", poner_claude_md)):
        if nombre not in sin:
            try:
                mal |= poner(seco) or 0
            except OSError as e:  # una carpeta de sólo lectura, el disco lleno: las otras partes siguen
                print(f"  {nombre}: no pude ({e})")
                mal = 1
    print("No escribí nada." if seco else "Lo que no aparece arriba ya estaba. Vale desde la próxima sesión de Claude Code.")
    return mal


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("que", nargs="?", choices=("estado", "vault", "agente"), default="estado")
    ap.add_argument("--dry-run", action="store_true", help="dice qué haría, sin escribir")
    ap.add_argument("--sin", action="append", default=[], choices=("skills", "hooks", "mail", "mcp", "claude-md"),
                    help="sólo con `agente`: qué saltear; se puede repetir")
    a = ap.parse_args()
    if a.que == "vault":
        return armar_vault(a.dry_run)
    if a.que == "agente":
        return conectar_agente(a.dry_run, a.sin)
    return estado() or 0


if __name__ == "__main__":
    sys.exit(main())
