"""What the intake (input/intake.py) and the overview share to read each source. Nothing in here writes."""
from __future__ import annotations

import json
import shlex
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from vocabulary import canon_keys  # noqa: E402

CHATS = ROOT / "state/chats.txt"
MAX_LEN = 420  # only for the overview; the intake shows the whole message


def run(cmd: list[str], limit: int = 60, cwd: Path | None = None) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=limit, cwd=cwd)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[-300:] or f"exited with {r.returncode}")
    return r.stdout.strip()


def read_config(text: str) -> dict:
    """The `overview` key of state/config.json, with its defaults."""
    c = canon_keys("config", canon_keys("config", json.loads(text)).get("overview") or {})
    return {"vault": Path(c.get("vault") or "~/second-brain").expanduser(),
            "agents": [str(Path(x).expanduser()) if x.startswith("~") else x
                       for x in shlex.split(c.get("agents") or "")]}


def config() -> dict:
    file = ROOT / "state/config.json"
    return read_config(file.read_text() if file.exists() else "{}")


# --- WhatsApp ----------------------------------------------------------------

def read_chats(text: str) -> list[tuple[str, str]]:
    pairs: dict[str, str] = {}
    for line in text.splitlines():
        if line.strip() and not line.startswith("#"):
            jid, _, name = line.partition("|")
            pairs.setdefault(jid.strip(), name.strip() or jid.strip())
    return list(pairs.items())


def moment(m: dict) -> datetime:
    return datetime.fromisoformat(m["Timestamp"].replace("Z", "+00:00"))


def message_line(m: dict, zone, max_len: int | None = MAX_LEN) -> str | None:
    if m.get("ReactionToID") or m.get("Revoked"):
        return None
    # The other person picks their name: no line breaks, and nobody passes for the user.
    other = " ".join((m.get("SenderName") or "?").split())
    who = "USER" if m["FromMe"] else other + " (contact)" * other.upper().startswith("USER")
    text = " ".join((m.get("Text") or m.get("MediaCaption") or "").split())
    if not text and not m.get("MediaType"):  # polls, contacts and the like
        text = " ".join((m.get("DisplayText") or "").split())
    if max_len and len(text) > max_len:
        text = text[:max_len] + " […]"
    media = f"[{m['MediaType']} {m['MsgID']}] " if m.get("MediaType") == "audio" else (
        f"[{m['MediaType']}] " if m.get("MediaType") else "")
    return f"{moment(m).astimezone(zone):%Y-%m-%d %H:%M} {who}: {media}{text}" if (text or media) else None


def sync_whatsapp() -> bool:
    """True only if it downloaded everything pending. What is already here can be used either way."""
    awake = ["caffeinate", "-i"] if shutil.which("caffeinate") else []
    try:
        r = subprocess.run([*awake, "wacli", "sync", "--once", "--events"],
                           capture_output=True, text=True, timeout=90)
    except subprocess.TimeoutExpired:
        return False
    return "idle_exit" in r.stdout + r.stderr


def messages(jid: str, since: datetime) -> list[dict]:
    """Every message from that moment on, oldest to newest, without stopping at the first page."""
    base = ["wacli", "messages", "list", "--chat", jid, "--after", since.isoformat(timespec="seconds"),
            "--limit", "200", "--asc", "--json", "--read-only"]
    every: list[dict] = []
    cursor = ""
    while True:
        d = json.loads(run([*base, *(["--cursor", cursor] if cursor else [])]))["data"]
        every += d["messages"] or []
        page = d.get("page") or {}
        following = page.get("next_cursor") or ""
        if not page.get("has_more"):
            return every
        if not following or following == cursor:
            raise RuntimeError("wacli says there are more messages and doesn't say how to ask for them")
        cursor = following
