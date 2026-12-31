#!/usr/bin/env python3
"""Lee lo que guarda Yogurt en la Mac. Nunca escribe en los datos de la app.

  yogurt.py lista [--dias 14] [--todas]          reuniones, la más nueva primero
  yogurt.py ver <ref>                            datos, resumen de la app y notas del usuario
  yogurt.py transcript <ref> [--salida f.md]     turnos con hora y hablante
  yogurt.py audio <ref> --desde 50:37 --dur 80 --salida x.wav   un tramo, las dos pistas juntas
  yogurt.py capturas <ref>                       capturas de pantalla sacadas durante la reunión

<ref>: «ultima», el principio del id, o parte del título (sin tildes ni mayúsculas).
Sólo stdlib; `audio` usa ffmpeg. El nombre del usuario sale de "nombre" en state/config.json.
"""
import argparse, json, os, re, sqlite3, subprocess, sys, time, unicodedata
from datetime import datetime
from pathlib import Path

DATOS = Path(os.environ.get("YOGURT_DIR", Path.home() / "Library/Application Support/Yogurt"))


def carpeta_de_capturas():
    """Donde la Mac guarda las capturas: el Escritorio, salvo que se haya elegido otra."""
    elegida = os.environ.get("CAPTURAS_DIR")
    if not elegida:
        try:
            elegida = subprocess.run(["defaults", "read", "com.apple.screencapture", "location"], capture_output=True, text=True).stdout.strip()
        except OSError:  # no es una Mac
            pass
    return Path(elegida or "~/Desktop").expanduser()


def nombre():
    try:
        return json.loads((Path(__file__).resolve().parents[1] / "state/config.json").read_text())["nombre"]
    except (OSError, ValueError, KeyError):
        return "Usuario"


NOMBRE = os.environ.get("USUARIO_NOMBRE") or nombre()
MIC = f"{NOMBRE} (mic)"
TERMINADA = ("done", "stopped")  # «stopped»: terminó y falta el resumen, si está en manual
AUDIO = (".m4a", ".wav")
BLOQUE_MS = 45_000  # un turno largo se corta acá, para que la hora sirva para citar


def abrir():
    db = DATOS / "yogurt.db"
    if not db.exists():
        sys.exit(f"No está la base de Yogurt en {db}")
    # Con la app cerrada no hay -wal, y abrir con mode=ro lo crearía: ahí se lee como inmutable.
    modo = "mode=ro" if Path(f"{db}-wal").exists() else "immutable=1"
    con = sqlite3.connect(f"{db.as_uri()}?{modo}", uri=True)
    con.row_factory = sqlite3.Row
    return con


def plano(t):
    t = unicodedata.normalize("NFD", (t or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def hora(ms):
    s = max(0, int(ms // 1000))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def segundos(txt):
    partes = [float(p) for p in txt.split(":")]
    if len(partes) > 3:
        raise ValueError(txt)
    return sum(p * 60 ** i for i, p in enumerate(reversed(partes)))


def limpio(t):
    """«el14 de enero» → «el 14 de enero». No toca R2, MP3, CO2, ch4 ni un link."""
    def separar(m):
        p = m[1]
        sigla = p in ("co", "no") or not re.search("[aeiouáéíóú]", p.lower())
        return m[0] if sigla or (p != p.lower() and p not in ("El", "Al", "De", "En")) else f"{p} {m[2]}"
    t = re.sub(r"(?:(?<=\s)|(?<=[¿¡(])|^)([^\W\d_]{2,})(\d)", separar, t)
    return re.sub(r"\s+", " ", t).strip()


def reuniones(con):
    return con.execute(
        """select m.*, (select count(*) from segments s where s.meeting_id = m.id and s.hidden = 0) as tramos
           from meetings m where m.trashed_at is null order by m.started_at desc""").fetchall()


def elegir(con, ref):
    todas = reuniones(con)
    if plano(ref) == "ultima":
        # «prepared» es una nota armada para un evento que todavía no pasó.
        hits = [m for m in todas if m["source"] != "import" and m["state"] != "prepared"][:1]
    else:
        hits = [m for m in todas if m["id"].startswith(ref)] or [m for m in todas if plano(ref) in plano(m["title"])]
    if not hits:
        sys.exit(f"Ninguna reunión de Yogurt coincide con «{ref}». Probá `lista --todas`.")
    if len(hits) > 1:
        print(f"«{ref}» coincide con {len(hits)}; elegí por id:", file=sys.stderr)
        for m in hits:
            print("  " + renglon(m), file=sys.stderr)
        sys.exit(2)
    return hits[0]


def falta(m):
    """Por qué todavía no se puede usar el transcript, o None."""
    if m["state"] == "prepared":
        return "preparada, todavía no pasó"
    if m["state"] not in TERMINADA:
        return f"en curso ({m['state']})"
    if m["transcription_pending"] or m["transcription_deferred"] or (m["transcription_state"] or "done") != "done":
        return f"transcripción sin terminar ({m['transcription_state'] or 'pendiente'})"


def estado(m):
    if falta(m):
        return falta(m)
    if not m["tramos"]:
        return "sólo resumen (importada)" if m["source"] == "import" else "SIN TRANSCRIPT"
    return f"{m['tramos']} tramos"


def renglon(m):
    d = datetime.fromtimestamp(m["started_at"] / 1000)
    dur = f"{round((m['duration_ms'] or 0) / 60000)} min" if m["duration_ms"] else "-"
    return f"{m['id'][:8]}  {d:%Y-%m-%d %H:%M}  {dur:>7}  {m['title']}  [{estado(m)}]"


def turnos(con, mid):
    out = []
    for s in con.execute("""select track, speaker, start_ms, end_ms, text from segments
                            where meeting_id = ? and hidden = 0 order by start_ms, id""", (mid,)):
        if s["track"] == "me":  # en una reunión presencial el micrófono junta a varios y la app los numera
            quien = f"{s['speaker']} (mic de {NOMBRE})" if s["speaker"] not in (None, "", "me") else MIC
        else:
            quien = s["speaker"] or "Sin identificar"
        if out and out[-1][1] == quien and s["start_ms"] - out[-1][0] < BLOQUE_MS:
            out[-1][2] += " " + s["text"]
        else:
            out.append([s["start_ms"], quien, s["text"]])
    return [(a, q, limpio(t)) for a, q, t in out if limpio(t)]


def pistas(m):
    return sorted(p for p in (DATOS / "meetings" / m["id"]).glob("*") if p.stem in ("me", "them") and p.suffix in AUDIO)


def exigir_lista(m):
    if falta(m):
        sys.exit(f"{renglon(m)}\nTodavía no se puede usar: {falta(m)}.")


def cmd_lista(con, a):
    desde = 0 if a.todas else (time.time() - a.dias * 86400) * 1000
    filas = [m for m in reuniones(con) if m["started_at"] >= desde]
    print("\n".join(renglon(m) for m in filas) or f"Nada en los últimos {a.dias} días.")


def cmd_ver(con, a):
    m = elegir(con, a.ref)
    print(renglon(m))
    print("id:", m["id"])
    hablan = [h for h in json.loads(m["speaker_order"] or "[]")]
    print("hablaron:", ", ".join(hablan) or "(sin datos)")
    print("invitados y nombres leídos de la ventana:",
          ", ".join(x["name"] for x in json.loads(m["attendees"] or "[]")) or "(sin datos)")
    print("audio:", ", ".join(map(str, pistas(m))) or "no quedó guardado")
    n = con.execute("select mine, enhanced from notes where meeting_id = ?", (m["id"],)).fetchone()
    print(f"\n## Notas de {NOMBRE}\n" + ((n and n["mine"]) or "(vacías)"))
    print("\n## Resumen de la app (orienta; no es fuente)\n" + ((n and n["enhanced"]) or "(no hay)"))


def cmd_transcript(con, a):
    m = elegir(con, a.ref)
    exigir_lista(m)
    ts = turnos(con, m["id"])
    if not ts:
        sys.exit(f"{renglon(m)}\nNo hay transcript.")
    txt = "\n\n".join(f"[{hora(ms)}] **{q}:** {t}" for ms, q, t in ts) + "\n"
    if a.salida:
        Path(a.salida).write_text(txt)
        print(f"{a.salida}: {len(ts)} turnos, {len(txt.split())} palabras, "
              f"de {hora(ts[0][0])} a {hora(ts[-1][0])} (la reunión dura {hora(m['duration_ms'] or 0)})")
    else:
        print(txt)


def cmd_audio(con, a):
    m = elegir(con, a.ref)
    ps = pistas(m)
    if not ps:
        sys.exit("Esta reunión no tiene audio guardado.")
    if m["duration_ms"] and segundos(a.desde) * 1000 >= m["duration_ms"]:
        sys.exit(f"--desde {a.desde} cae después del final ({hora(m['duration_ms'])}).")
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
    for p in ps:
        cmd += ["-ss", str(segundos(a.desde)), "-t", str(segundos(a.dur)), "-i", str(p)]
    if len(ps) > 1:
        cmd += ["-filter_complex", f"amix=inputs={len(ps)}:normalize=0"]
    subprocess.run(cmd + ["-ac", "1", "-ar", "16000", a.salida], check=True)
    print(a.salida)


def cmd_capturas(con, a):
    m = elegir(con, a.ref)
    exigir_lista(m)
    ini = m["started_at"] / 1000
    fin = (m["ended_at"] or m["started_at"] + (m["duration_ms"] or 0)) / 1000
    def sacada(p):
        st = p.stat()
        return min(st.st_mtime, getattr(st, "st_birthtime", st.st_mtime))  # editarla después no la mueve
    carpeta = carpeta_de_capturas()
    try:
        archivos = list(carpeta.iterdir())
    except OSError as e:  # la Mac puede no dejar que la terminal lea el Escritorio
        sys.exit(f"No pude leer las capturas de {carpeta}: {e.strerror}. Si están en otra, va en CAPTURAS_DIR.")
    fotos = sorted((sacada(p), p) for p in archivos if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".heic") and p.exists())
    fotos = [(t, p) for t, p in fotos if ini <= t <= fin + 60]
    cortada = fin - ini - (m["duration_ms"] or 0) / 1000 > 120
    if cortada and fotos:
        print("Ojo: la grabación se cortó y se retomó. Va la hora de reloj, que no coincide con la del transcript;\n"
              "puede haber capturas del intervalo.")
    for t, p in fotos:
        print(f"[{datetime.fromtimestamp(t):%H:%M:%S}]" if cortada else f"[{hora((t - ini) * 1000)}]", p)
    if not fotos:
        print(f"Ninguna captura en {carpeta} durante la reunión.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("lista"); p.add_argument("--dias", type=int, default=14); p.add_argument("--todas", action="store_true")
    for n in ("ver", "transcript", "audio", "capturas"):
        p = sub.add_parser(n); p.add_argument("ref")
        if n == "transcript":
            p.add_argument("--salida")
        if n == "audio":
            p.add_argument("--desde", required=True); p.add_argument("--dur", default="60"); p.add_argument("--salida", required=True)
    a = ap.parse_args()
    globals()[f"cmd_{a.cmd}"](abrir(), a)


if __name__ == "__main__":
    main()
