#!/usr/bin/env python3
"""Junta en un archivo lo que hace falta para el panorama. Sólo lee, salvo el pull del planner.

    juntar.py [--atras 7] [--adelante 7] --salida ARCHIVO

Las fuentes lentas corren a la vez. La que falla queda escrita como `NO SE PUDO`, sin frenar al resto; la que
no está instalada o configurada va en «Sin configurar». Las opcionales se prenden en state/ (ver SKILL.md).
El calendario, las reuniones y los audios no están acá: van por sus conectores.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

PLANNER = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PLANNER / "input"))
from fuentes import CHATS, correr, leer_chats, leer_config, renglon, sincronizar_whatsapp  # noqa: E402

FECHA = r"(\d{4}-\d{2}-\d{2})"


# --- planner -----------------------------------------------------------------

def leer_tareas(texto: str) -> list[dict]:
    """Milestones y tareas de primer nivel de tasks.md, en orden."""
    salida: list[dict] = []
    ms: dict = {}
    for linea in texto.splitlines():
        if linea.startswith("## "):
            ms = {}
        elif m := re.match(r"### (.+?) \(id: ([\w-]+)\)", linea):
            ms = {"tipo": "milestone", "titulo": m[1], "id": m[2], "hecha": False}
            salida.append(ms)
        elif linea.startswith("prioridad:") and ms:
            ms["prioridad"] = linea.split("·")[0].removeprefix("prioridad:").strip()
            ms.update(_fechas(linea))
        elif linea.startswith("próxima:") and ms:
            ms["proxima"] = linea.removeprefix("próxima:").strip()
        elif m := re.match(r"- \[(.)\] (.+)", linea):
            i = re.search(r"\(id: ([\w-]+)\)", m[2])
            salida.append({"tipo": "tarea", "titulo": m[2].split(" (id:")[0].split(" — esperando a")[0],
                           "id": i[1] if i else "", "hecha": m[1] == "x", "ms": ms.get("titulo", ""),
                           **_fechas(m[2])})
    return salida


def _fechas(linea: str) -> dict:
    d: dict = {}
    if m := re.search(r"vence:? " + FECHA, linea):
        d["vence"] = date.fromisoformat(m[1])
    if m := re.search(r"esperando a(l)? (.+?) desde " + FECHA, linea):
        d["espera"], d["desde"] = ("el " if m[1] else "") + m[2], date.fromisoformat(m[3])
    return d


def planner(hoy: date, adelante: int) -> str:
    aviso = ""
    try:
        correr(["./scripts/drive-sync.sh", "pull"], 60, PLANNER)
    except Exception as e:  # el archivo local igual sirve
        aviso = f"NO SE PUDO sincronizar con Drive, va lo local: {e}\n\n"
    filas = leer_tareas((PLANNER / "state/tasks.md").read_text())
    abiertas = sorted((f for f in filas if not f["hecha"]), key=lambda f: f.get("vence") or date.max)
    hasta = hoy + timedelta(days=adelante - 1)
    def nombre(f):
        return f"{f['titulo'][:230]} ({f.get('ms') or 'milestone'}, {f['id']})"
    partes = {
        "Vencidas": [f"{f['vence']} {nombre(f)}" for f in abiertas if f.get("vence") and f["vence"] < hoy],
        "Vencen en la ventana": [f"{f['vence']} {nombre(f)}" for f in abiertas
                                 if f.get("vence") and hoy <= f["vence"] <= hasta],
        "Vencen en la semana siguiente": [f"{f['vence']} {nombre(f)}" for f in abiertas
                                          if f.get("vence") and hasta < f["vence"] <= hasta + timedelta(days=8)],
        "Esperas": [f"{(hoy - f['desde']).days} días, {f['espera'][:200]}: {nombre(f)}"
                    for f in abiertas if f.get("espera")],
        "Próxima de cada «tengo que»": [f"{f['titulo']}: {f.get('proxima', 'sin próxima')}" for f in abiertas
                                        if f["tipo"] == "milestone" and f.get("prioridad") == "tengo que"],
        "Marcadas hechas, sin archivar": [nombre(f) for f in filas if f["hecha"]],
    }
    return aviso + "\n\n".join(
        f"### {t}\n" + ("\n".join(f"- {x}" for x in xs) or "- nada") for t, xs in partes.items())


# --- WhatsApp ----------------------------------------------------------------

def un_chat(jid: str, nombre: str, desde: date, zona) -> str:
    try:
        crudo = correr(["wacli", "messages", "list", "--chat", jid, "--after", desde.isoformat(),
                        "--limit", "120", "--json", "--read-only"])
        filas = [r for m in reversed(json.loads(crudo)["data"]["messages"] or []) if (r := renglon(m, zona))]
    except Exception as e:
        return f"### {nombre}\nNO SE PUDO: {e}"
    return f"### {nombre} ({jid})\n" + "\n".join(filas) if filas else ""


def whatsapp(desde: date, zona) -> str:
    aviso = ""
    if not sincronizar_whatsapp():
        aviso = "NO SE PUDO confirmar que WhatsApp quedó al día: puede faltar lo último.\n\n"
    chats = leer_chats(CHATS.read_text())
    with ThreadPoolExecutor(4) as ex:
        bloques = [b for b in ex.map(lambda c: un_chat(*c, desde, zona), chats) if b]
    abiertos = {jid for jid, _ in chats}
    otros = []
    for c in json.loads(correr(["wacli", "chats", "list", "--no-archived", "--no-muted", "--limit", "60",
                                "--json", "--read-only"]))["data"] or []:
        jid = c.get("jid") or c.get("JID") or ""
        ultimo = str(c.get("last_message_ts") or c.get("LastMessageTS") or "")[:10]
        if jid.endswith("@call"):
            continue
        if jid not in abiertos and ultimo >= desde.isoformat():
            otros.append(c.get("name") or c.get("Name") or jid)
    return aviso + "\n\n".join(bloques) + "\n\n### Con movimiento, sin abrir\n" + (", ".join(otros) or "ninguno")


# --- lo demás ----------------------------------------------------------------

def vault(desde: date, carpeta: Path) -> str:
    aviso = ""
    try:
        if correr(["git", "remote"], cwd=carpeta):  # la copia en GitHub es opcional
            correr(["git", "pull", "-q", "--ff-only"], 40, carpeta)
    except Exception as e:  # lo local igual sirve
        aviso = f"NO SE PUDO actualizar el vault, va lo local: {e}\n\n"
    notas = correr(["git", "-c", "core.quotepath=off", "log", f"--since={desde}", "--name-only", "--pretty="],
                   cwd=carpeta)
    cuenta: dict[str, int] = {}
    for n in notas.splitlines():
        if n.endswith(".md"):
            cuenta[n] = cuenta.get(n, 0) + 1
    log = correr(["git", "log", f"--since={desde}", "--pretty=%ad %s", "--date=format:%d/%m %H:%M", "-70"],
                 cwd=carpeta)
    top = sorted(cuenta.items(), key=lambda x: -x[1])[:25]
    return aviso + "### Notas tocadas\n" + "\n".join(f"- {v}× {k}" for k, v in top) + "\n\n### Commits\n" + log


def prs(desde: date) -> str:
    return correr(["gh", "search", "prs", "--author", "@me", "--state", "open", f"--updated=>={desde}",
                   "--limit", "30", "--json", "repository,number,title,updatedAt", "--jq",
                   '.[] | "- \\(.repository.nameWithOwner)#\\(.number) \\(.title) (\\(.updatedAt[:10]))"']) or "ninguna"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--atras", type=int, default=7)
    p.add_argument("--adelante", type=int, default=7)
    p.add_argument("--salida", type=Path, required=True)
    a = p.parse_args()
    ahora = datetime.now().astimezone()
    hoy, zona = ahora.date(), ahora.tzinfo
    desde = hoy - timedelta(days=a.atras)
    archivo = PLANNER / "state/config.json"
    config = leer_config(archivo.read_text() if archivo.exists() else "{}")
    fuentes = {
        "Planner": lambda: planner(hoy, a.adelante),
        "Control de tareas": lambda: correr([sys.executable, "scripts/control-tareas.py"], 90, PLANNER),
        "Agentes": lambda: correr(config["agentes"]),
        "PRs abiertas": lambda: prs(desde),
        "Vault": lambda: vault(desde, config["vault"]),
        "WhatsApp": lambda: whatsapp(desde, zona),
    }
    disponible = {
        "Agentes": bool(config["agentes"]),
        "PRs abiertas": bool(shutil.which("gh")) and subprocess.run(["gh", "auth", "token"], capture_output=True).returncode == 0,
        "Vault": (config["vault"] / ".git").exists(),
        "WhatsApp": bool(shutil.which("wacli")) and CHATS.exists(),
    }
    faltan = [n for n in fuentes if not disponible.get(n, True)]
    for n in faltan:
        del fuentes[n]
    ba = ahora.astimezone(ZoneInfo("America/Argentina/Buenos_Aires"))
    partes = [f"# Panorama crudo\n\nEsta máquina: {ahora:%a %d/%m/%Y %H:%M %Z}. Buenos Aires: {ba:%a %d/%m %H:%M}. "
              f"Atrás desde {desde}; adelante hasta {hoy + timedelta(days=a.adelante - 1)}."]
    if faltan:
        partes.append(f"Sin configurar: {', '.join(faltan)}.")
    fallaron = []
    with ThreadPoolExecutor(len(fuentes)) as ex:
        tareas = {n: ex.submit(f) for n, f in fuentes.items()}
        for n, t in tareas.items():
            try:
                cuerpo = t.result()
            except Exception as e:
                cuerpo, _ = f"NO SE PUDO: {e}", fallaron.append(n)
            partes.append(f"## {n}\n\n{cuerpo}")
    a.salida.write_text("\n\n".join(partes) + "\n")
    print(f"{a.salida} ({a.salida.stat().st_size // 1024} KB)" + (f". NO SE PUDO: {', '.join(fallaron)}" if fallaron else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
