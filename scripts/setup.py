#!/usr/bin/env python3
"""Qué hay instalado del sistema, qué falta, y las partes que se arman solas.

    python3 scripts/setup.py             qué hay y qué falta; sólo mira
    python3 scripts/setup.py vault       arma el vault en ~/second-brain; lo que ya existe no se toca
    python3 scripts/setup.py agente      conecta Claude Code con el vault, para todas las carpetas
    ... --dry-run                        dice qué haría, sin escribir nada

`agente` toca cuatro cosas de ~/.claude, y cada una se saltea con `--sin <cual>`: `skills` (cinco enlaces a este repo),
`hooks` (dos entradas en settings.json, con copia antes), `mcp` (el servidor que lee y escribe el vault) y `claude-md` (una
sección al final de CLAUDE.md). Guía completa: docs/setup.es.md. Sólo stdlib.
"""
import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CASA = Path.home()
VAULT = CASA / "second-brain"
CLAUDE = CASA / ".claude"
MAC = sys.platform == "darwin"

SKILLS = ("entrada", "panorama", "second-brain", "yogurt-os", "escuchar-audios")
PLUGINS = {"dataview": "Dataview", "templater-obsidian": "Templater", "obsidian-tasks-plugin": "Tasks", "obsidian-git": "Git"}
CARPETAS = ("People", "Companies", "Projects", "Meetings", "Notes", "Inbox", "Archive", "Library/Models", "Library/Papers",
            "Library/Datasets", "Library/Concepts", "Brain/Decisions", "Brain/Stack", "_meta/Attachments")
MARCA = "<!-- second-brain-system -->"
MCP = ("npx", "-y", "@bitbonsai/mcpvault@latest")

SI, NO, OPCIONAL, INFO = "✓", "✗", "–", "?"


# --- Mirar ------------------------------------------------------------------------------------------

def correr(*cmd, espera=20):
    """(salió bien, stdout). Un programa que no está, o que se cuelga, es «no»."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=espera)
        return r.returncode == 0, r.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return False, ""


def leer_json(ruta):
    try:
        d = json.loads(ruta.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def brew(formula):
    return f"brew install {formula}" if MAC else "con el gestor de paquetes de tu sistema"


def base():
    def version(cmd, minimo):
        partes = [int(n) for n in re.findall(r"\d+", correr(cmd, "--version")[1])[:2]]
        return partes >= minimo if partes else False

    yield SI if correr("git", "--version")[0] else NO, "git", "xcode-select --install" if MAC else brew("git")
    yield SI if version("node", [18]) else NO, "Node 18 o más", brew("node")
    yield SI if sys.version_info >= (3, 9) else NO, "Python 3.9 o más", brew("python")
    yield SI if shutil.which("claude") else NO, "Claude Code", "curl -fsSL https://claude.ai/install.sh | bash"
    hay_gh = shutil.which("gh")
    yield (SI if hay_gh and correr("gh", "auth", "status")[0] else OPCIONAL, "gh, con tu cuenta de GitHub",
           "gh auth login" if hay_gh else f"{brew('gh')} y después gh auth login")


def vault():
    if not (VAULT / "_meta/taxonomy.md").exists():
        yield NO, f"el vault, en {VAULT}", "python3 scripts/setup.py vault"
        return
    yield SI, f"el vault, en {VAULT}", ""
    if not (VAULT / ".git").exists():
        yield NO, "historial de git del vault", f"git -C {VAULT} init -b main"
    else:
        yield (SI if correr("git", "-C", str(VAULT), "remote")[1] else OPCIONAL, "copia privada del vault en GitHub",
               f"gh repo create second-brain --private --source {VAULT} --remote origin --push")
    obsidian = Path("/Applications/Obsidian.app").exists() or shutil.which("obsidian")
    yield SI if obsidian else OPCIONAL if MAC else INFO, "Obsidian, para verlo", brew("--cask obsidian") if MAC else "https://obsidian.md"
    faltan = [n for i, n in PLUGINS.items() if not (VAULT / ".obsidian/plugins" / i / "manifest.json").exists()]
    yield (SI if not faltan else OPCIONAL, "plugins de Obsidian",
           f"faltan {', '.join(faltan)}: Settings → Community plugins → Browse")


def apunta_a(comando, script):
    """¿El comando de un hook corre este script? Resuelve enlaces: puede estar llamado por otra ruta."""
    try:
        partes = shlex.split(comando)
    except ValueError:
        return False
    rutas = [Path(os.path.expandvars(p)).expanduser() for p in partes if p.endswith(".py")]
    return any(r.exists() and r.resolve() == script.resolve() for r in rutas)


def hooks():
    """Los dos hooks: (evento, matcher, script, argumento)."""
    return (("Stop", None, REPO / "scripts/vault-al-dia.py", "hook"),
            ("PostToolUse", "Edit|Write|MultiEdit|mcp__second-brain__.*", VAULT / "_meta/scripts/check_conventions.py", "--hook"))


def hook_puesto(ajustes, evento, script):
    return any(apunta_a(h.get("command", ""), script)
               for g in (ajustes.get("hooks") or {}).get(evento) or [] for h in g.get("hooks") or [])


def mcp_puesto():
    """Sólo los nombres y los argumentos: ese archivo guarda claves y no se imprime."""
    for nombre, s in (leer_json(CASA / ".claude.json").get("mcpServers") or {}).items():
        if nombre == "second-brain" or any(str(a).rstrip("/") == str(VAULT) for a in s.get("args") or []):
            return True
    return False


def agente():
    falta = "python3 scripts/setup.py agente"
    sin = [s for s in SKILLS if not (CLAUDE / "skills" / s / "SKILL.md").exists()]
    yield SI if not sin else NO, "las skills, desde cualquier carpeta", f"faltan {', '.join(sin)}: {falta}"
    ajustes = leer_json(CLAUDE / "settings.json")
    for (evento, _, script, _), nombre in zip(hooks(), ("aviso al cerrar sin anotar", "control de las convenciones")):
        yield SI if hook_puesto(ajustes, evento, script) else NO, f"hook: {nombre}", falta
    yield SI if mcp_puesto() else NO, "el vault como herramienta (MCP)", falta
    md = CLAUDE / "CLAUDE.md"
    yield (SI if md.exists() and "second-brain" in md.read_text(encoding="utf-8", errors="replace") else NO,
           "tu CLAUDE.md nombra el vault", falta)


def planner():
    config = leer_json(REPO / "state/config.json")
    hay = all((REPO / "state" / f).exists() for f in ("config.json", "context.md", "goals.md", "tasks.md"))
    yield SI if hay else NO, "tus datos del planner", "/onboarding, en Claude Code"
    if config.get("drive") is False or not config:
        yield OPCIONAL, "copia del planner en Google Drive", "docs/SYNC.md"
    else:
        ok = "gdrive:" in correr("rclone", "listremotes")[1].split()
        yield SI if ok else NO, "copia del planner en Google Drive", "docs/SYNC.md"
    if MAC:
        ok = any("limpieza-semanal" in p.name for p in (CASA / "Library/LaunchAgents").glob("*.plist"))
        yield SI if ok else OPCIONAL, "limpieza de los domingos", "docs/PLANNER.md"


def fuentes():
    if MAC:
        yield (SI if Path("/Applications/Yogurt.app").exists() else OPCIONAL, "reuniones: Yogurt", brew("--cask yogurt"))
    if not shutil.which("wacli"):
        yield OPCIONAL, "WhatsApp: wacli", "brew install openclaw/tap/wacli"
    else:
        ok, texto = correr("wacli", "auth", "status", "--json")
        vinculado = ok and '"authenticated":true' in texto.replace(" ", "")
        yield SI if vinculado else NO, "WhatsApp: teléfono vinculado", "wacli auth, y escanear el QR con el teléfono"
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
    for p in sorted((REPO / "vault").rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts and p.name != ".DS_Store":
            yield p, p.relative_to(REPO / "vault")
    for p in sorted((REPO / "templates").glob("*.md")):
        yield p, Path("Templates") / p.name
    yield REPO / "docs/schema.es.md", Path("_meta/taxonomy.md")


def armar_vault(seco):
    vacio = not VAULT.exists() or not any(VAULT.iterdir())
    nuevos = [(o, d) for o, d in piezas_del_vault() if not (VAULT / d).exists()]
    carpetas = [c for c in CARPETAS if not (VAULT / c).exists()]
    print(f"{VAULT}: " + ("vault nuevo" if vacio else "ya tiene cosas; agrego sólo lo que falta y no toco nada de lo que hay"))
    for _, d in nuevos:
        print(f"  + {d}")
    for c in carpetas:
        print(f"  + {c}/")
    enlace = VAULT / "life-planner"
    enlazar = not (enlace.exists() or enlace.is_symlink())
    if enlazar:
        print(f"  + life-planner → {REPO}")
    if not (nuevos or carpetas or enlazar):
        print("  no falta nada")
    if seco:
        print("No escribí nada.")
        return 0
    for o, d in nuevos:
        (VAULT / d).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(o, VAULT / d)
    for c in carpetas:
        (VAULT / c).mkdir(parents=True, exist_ok=True)
        (VAULT / c / ".gitkeep").touch()  # git no guarda carpetas vacías
    if enlazar:
        try:
            enlace.symlink_to(REPO, target_is_directory=True)
        except OSError as e:
            print(f"  no pude crear el enlace al planner ({e}); el resto quedó")
    if vacio:
        g = ("git", "-C", str(VAULT))
        ok = all(correr(*g, *a)[0] for a in (("init", "-b", "main"), ("add", "-A"), ("commit", "-m", "Vault inicial")))
        print("Primer commit hecho." if ok else
              "Quedó sin commit: a git le falta tu nombre y tu mail (git config --global user.name y user.email).")
    elif not (VAULT / ".git").exists():
        print(f"No tiene git. Para que tenga historial: git -C {VAULT} init -b main")
    return 0


# --- Conectar el agente -----------------------------------------------------------------------------

def poner_skills(seco):
    destino = CLAUDE / "skills"
    for s in SKILLS:
        enlace, origen = destino / s, REPO / ".claude/skills" / s
        if enlace.exists() and enlace.resolve() == origen.resolve():
            continue
        if enlace.exists() or enlace.is_symlink():
            print(f"  skills: ya tenés otra «{s}» en {enlace}; no la toco")
            continue
        print(f"  + skill {s} → {origen}")
        if not seco:
            destino.mkdir(parents=True, exist_ok=True)
            enlace.symlink_to(origen, target_is_directory=True)


def poner_hooks(seco):
    archivo = (CLAUDE / "settings.json").resolve()  # puede ser un enlace: se escribe el de verdad
    texto = archivo.read_text(encoding="utf-8") if archivo.exists() else ""
    try:
        ajustes = json.loads(texto or "{}")
        faltan = [h for h in hooks() if not hook_puesto(ajustes, h[0], h[2])]
    except (ValueError, AttributeError):
        print(f"  hooks: no entiendo {archivo}; no lo toco")
        return 1
    for evento, matcher, script, arg in faltan:
        if not script.exists():
            print(f"  hooks: falta {script}; primero va `setup.py vault`")
            continue
        print(f"  + hook {evento}: {script.name}")
        q = shlex.quote(str(script))
        # si el archivo se movió, deja pasar en vez de romper cada sesión
        orden = {"type": "command", "command": f"[ -f {q} ] || exit 0; exec python3 {q} {arg}", "timeout": 20}
        grupo = {**({"matcher": matcher} if matcher else {}), "hooks": [orden]}
        ajustes.setdefault("hooks", {}).setdefault(evento, []).append(grupo)
    nuevo = json.dumps(ajustes, ensure_ascii=False, indent=2) + "\n"
    if seco or ajustes == json.loads(texto or "{}"):
        return 0
    archivo.parent.mkdir(parents=True, exist_ok=True)
    if texto:
        copia = archivo.with_name(f"{archivo.name}.{time.strftime('%Y%m%d-%H%M%S')}.bak")
        shutil.copy2(archivo, copia)
        print(f"    copia del anterior: {copia}")
    tmp = archivo.with_name(f"{archivo.name}.tmp")
    tmp.write_text(nuevo, encoding="utf-8")
    if texto:
        shutil.copymode(archivo, tmp)
    tmp.replace(archivo)
    return 0


def poner_mcp(seco):
    if mcp_puesto():
        return 0
    cmd = ("claude", "mcp", "add", "--scope", "user", "second-brain", "--", *MCP, str(VAULT))
    print(f"  + {shlex.join(cmd)}")
    if seco:
        return 0
    if correr(*cmd, espera=60)[0]:
        return 0
    print("    no salió; corré esa línea a mano")
    return 1


def poner_claude_md(seco):
    md = (CLAUDE / "CLAUDE.md").resolve()
    texto = md.read_text(encoding="utf-8") if md.exists() else ""
    if "second-brain" in texto:
        return
    print(f"  + sección «Second brain» al final de {md}")
    if seco:
        return
    bloque = (REPO / "examples/claude-md.example.md").read_text(encoding="utf-8").replace("<REPO>", str(REPO))
    md.parent.mkdir(parents=True, exist_ok=True)
    md.write_text((texto.rstrip() + "\n\n" if texto.strip() else "") + f"{MARCA}\n{bloque.strip()}\n{MARCA}\n", encoding="utf-8")


def conectar_agente(seco, sin):
    if not (VAULT / "_meta/taxonomy.md").exists():
        print(f"Primero el vault: no hay uno en {VAULT}. python3 scripts/setup.py vault")
        return 1
    print(f"{CLAUDE}:")
    mal = 0
    for nombre, poner in (("skills", poner_skills), ("hooks", poner_hooks), ("mcp", poner_mcp), ("claude-md", poner_claude_md)):
        if nombre not in sin:
            mal |= poner(seco) or 0
    print("No escribí nada." if seco else "Lo que no aparece arriba ya estaba. Vale desde la próxima sesión de Claude Code.")
    return mal


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("que", nargs="?", choices=("estado", "vault", "agente"), default="estado")
    ap.add_argument("--dry-run", action="store_true", help="dice qué haría, sin escribir")
    ap.add_argument("--sin", action="append", default=[], choices=("skills", "hooks", "mcp", "claude-md"),
                    help="sólo con `agente`: qué saltear; se puede repetir")
    a = ap.parse_args()
    if a.que == "vault":
        return armar_vault(a.dry_run)
    if a.que == "agente":
        return conectar_agente(a.dry_run, a.sin)
    return estado() or 0


if __name__ == "__main__":
    sys.exit(main())
