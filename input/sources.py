"""Lo que comparten la entrada (input/entrada.py) y el panorama para leer cada fuente. Nada de acá escribe."""
from __future__ import annotations

import json
import shlex
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
CHATS = RAIZ / "state/chats.txt"
LARGO = 420  # sólo para el panorama; la entrada muestra el mensaje entero


def correr(cmd: list[str], plazo: int = 60, cwd: Path | None = None) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=plazo, cwd=cwd)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[-300:] or f"salió {r.returncode}")
    return r.stdout.strip()


def leer_config(texto: str) -> dict:
    """La clave `panorama` de state/config.json, con sus defaults."""
    c = json.loads(texto).get("panorama") or {}
    return {"vault": Path(c.get("vault") or "~/second-brain").expanduser(),
            "agentes": [str(Path(x).expanduser()) if x.startswith("~") else x
                        for x in shlex.split(c.get("agentes") or "")]}


def config() -> dict:
    archivo = RAIZ / "state/config.json"
    return leer_config(archivo.read_text() if archivo.exists() else "{}")


# --- WhatsApp ----------------------------------------------------------------

def leer_chats(texto: str) -> list[tuple[str, str]]:
    pares: dict[str, str] = {}
    for linea in texto.splitlines():
        if linea.strip() and not linea.startswith("#"):
            jid, _, nombre = linea.partition("|")
            pares.setdefault(jid.strip(), nombre.strip() or jid.strip())
    return list(pares.items())


def momento(m: dict) -> datetime:
    return datetime.fromisoformat(m["Timestamp"].replace("Z", "+00:00"))


def renglon(m: dict, zona, largo: int | None = LARGO) -> str | None:
    if m.get("ReactionToID") or m.get("Revoked"):
        return None
    # El nombre lo elige el otro: sin saltos de línea, y nadie se hace pasar por el usuario.
    otro = " ".join((m.get("SenderName") or "?").split())
    quien = "USUARIO" if m["FromMe"] else otro + " (contacto)" * otro.upper().startswith("USUARIO")
    texto = " ".join((m.get("Text") or m.get("MediaCaption") or "").split())
    if not texto and not m.get("MediaType"):  # encuestas, contactos y demás
        texto = " ".join((m.get("DisplayText") or "").split())
    if largo and len(texto) > largo:
        texto = texto[:largo] + " […]"
    medio = f"[{m['MediaType']} {m['MsgID']}] " if m.get("MediaType") == "audio" else (
        f"[{m['MediaType']}] " if m.get("MediaType") else "")
    return f"{momento(m).astimezone(zona):%d/%m %H:%M} {quien}: {medio}{texto}" if (texto or medio) else None


def sincronizar_whatsapp() -> bool:
    """True sólo si bajó todo lo pendiente. Lo ya bajado sirve igual."""
    despierta = ["caffeinate", "-i"] if shutil.which("caffeinate") else []
    try:
        r = subprocess.run([*despierta, "wacli", "sync", "--once", "--events"],
                           capture_output=True, text=True, timeout=90)
    except subprocess.TimeoutExpired:
        return False
    return "idle_exit" in r.stdout + r.stderr


def mensajes(jid: str, desde: datetime) -> list[dict]:
    """Todos los mensajes desde ese momento, del más viejo al más nuevo, sin cortar en la primera página."""
    base = ["wacli", "messages", "list", "--chat", jid, "--after", desde.isoformat(timespec="seconds"),
            "--limit", "200", "--asc", "--json", "--read-only"]
    todos: list[dict] = []
    cursor = ""
    while True:
        d = json.loads(correr([*base, *(["--cursor", cursor] if cursor else [])]))["data"]
        todos += d["messages"] or []
        pagina = d.get("page") or {}
        siguiente = pagina.get("next_cursor") or ""
        if not pagina.get("has_more"):
            return todos
        if not siguiente or siguiente == cursor:
            raise RuntimeError("wacli dice que hay más mensajes y no da cómo pedirlos")
        cursor = siguiente
