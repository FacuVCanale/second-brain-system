#!/usr/bin/env python3
"""Reads what Yogurt keeps on the Mac. It never writes to the app's data.

  yogurt.py list [--days 14] [--all]             meetings, newest first
  yogurt.py show <ref>                           details, the app's summary and the user's notes
  yogurt.py transcript <ref> [--out f.md]        turns with time and speaker
  yogurt.py audio <ref> --from 50:37 --dur 80 --out x.wav   a stretch, both tracks together
  yogurt.py screenshots <ref>                    screenshots taken during the meeting

<ref>: "latest", the beginning of the id, or part of the title (accents and capitals don't matter).
Stdlib only; `audio` uses ffmpeg. The user's name comes from "name" in state/config.json.
"""
import argparse, json, os, re, sqlite3, subprocess, sys, time, unicodedata
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from vocabulary import canon_keys  # noqa: E402

DATA = Path(os.environ.get("YOGURT_DIR", Path.home() / "Library/Application Support/Yogurt"))


def screenshots_folder():
    """Where the Mac keeps screenshots: the Desktop, unless another folder was chosen."""
    chosen = os.environ.get("SCREENSHOTS_DIR")
    if not chosen:
        try:
            chosen = subprocess.run(["defaults", "read", "com.apple.screencapture", "location"], capture_output=True, text=True).stdout.strip()
        except OSError:  # it isn't a Mac
            pass
    return Path(chosen or "~/Desktop").expanduser()


def read_name(file):
    try:
        return canon_keys("config", json.loads(file.read_text()))["name"]
    except (OSError, ValueError, KeyError):
        return "User"


NAME = os.environ.get("PLANNER_USER_NAME") or read_name(ROOT / "state/config.json")
MIC = f"{NAME} (mic)"
FINISHED = ("done", "stopped")  # "stopped": it ended and the summary is missing, if that is set to manual
AUDIO = (".m4a", ".wav")
BLOCK_MS = 45_000  # a long turn is cut here, so that the time is good enough to quote


def connect():
    db = DATA / "yogurt.db"
    if not db.exists():
        sys.exit(f"Yogurt's database isn't at {db}")
    # With the app closed there is no -wal, and opening with mode=ro would create it: then it is read as immutable.
    mode = "mode=ro" if Path(f"{db}-wal").exists() else "immutable=1"
    con = sqlite3.connect(f"{db.as_uri()}?{mode}", uri=True)
    con.row_factory = sqlite3.Row
    return con


def plain(t):
    t = unicodedata.normalize("NFD", (t or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def clock(ms):
    s = max(0, int(ms // 1000))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def seconds(txt):
    parts = [float(p) for p in txt.split(":")]
    if len(parts) > 3:
        raise ValueError(txt)
    return sum(p * 60 ** i for i, p in enumerate(reversed(parts)))


def clean(t):
    """Takes a number off the word it got glued to: "el14 de enero" → "el 14 de enero". Leaves R2, MP3, CO2, ch4 and links alone."""
    def split(m):
        p = m[1]
        acronym = p in ("co", "no") or not re.search("[aeiouáéíóú]", p.lower())
        return m[0] if acronym or (p != p.lower() and p not in ("El", "Al", "De", "En")) else f"{p} {m[2]}"
    t = re.sub(r"(?:(?<=\s)|(?<=[¿¡(])|^)([^\W\d_]{2,})(\d)", split, t)
    return re.sub(r"\s+", " ", t).strip()


def meetings(con):
    return con.execute(
        """select m.*, (select count(*) from segments s where s.meeting_id = m.id and s.hidden = 0) as segment_count
           from meetings m where m.trashed_at is null order by m.started_at desc""").fetchall()


def pick(con, ref):
    every = meetings(con)
    if plain(ref) == "latest":
        # "prepared" is a note set up for an event that hasn't happened yet.
        hits = [m for m in every if m["source"] != "import" and m["state"] != "prepared"][:1]
    else:
        hits = [m for m in every if m["id"].startswith(ref)] or [m for m in every if plain(ref) in plain(m["title"])]
    if not hits:
        sys.exit(f'No Yogurt meeting matches "{ref}". Try `list --all`.')
    if len(hits) > 1:
        print(f'"{ref}" matches {len(hits)}; choose by id:', file=sys.stderr)
        for m in hits:
            print("  " + meeting_line(m), file=sys.stderr)
        sys.exit(2)
    return hits[0]


def not_ready(m):
    """Why the transcript can't be used yet, or None."""
    if m["state"] == "prepared":
        return "prepared, it hasn't happened yet"
    if m["state"] not in FINISHED:
        return f"in progress ({m['state']})"
    if m["transcription_pending"] or m["transcription_deferred"] or (m["transcription_state"] or "done") != "done":
        return f"transcription not finished ({m['transcription_state'] or 'pending'})"


def describe(m):
    if not_ready(m):
        return not_ready(m)
    if not m["segment_count"]:
        return "summary only (imported)" if m["source"] == "import" else "NO TRANSCRIPT"
    return f"{m['segment_count']} segments"


def meeting_line(m):
    d = datetime.fromtimestamp(m["started_at"] / 1000)
    dur = f"{round((m['duration_ms'] or 0) / 60000)} min" if m["duration_ms"] else "-"
    return f"{m['id'][:8]}  {d:%Y-%m-%d %H:%M}  {dur:>7}  {m['title']}  [{describe(m)}]"


def turns(con, mid):
    out = []
    for s in con.execute("""select track, speaker, start_ms, end_ms, text from segments
                            where meeting_id = ? and hidden = 0 order by start_ms, id""", (mid,)):
        if s["track"] == "me":  # in an in-person meeting the microphone picks up several people and the app numbers them
            who = f"{s['speaker']} ({NAME}'s mic)" if s["speaker"] not in (None, "", "me") else MIC
        else:
            who = s["speaker"] or "Unidentified"
        if out and out[-1][1] == who and s["start_ms"] - out[-1][0] < BLOCK_MS:
            out[-1][2] += " " + s["text"]
        else:
            out.append([s["start_ms"], who, s["text"]])
    return [(a, q, clean(t)) for a, q, t in out if clean(t)]


def tracks(m):
    return sorted(p for p in (DATA / "meetings" / m["id"]).glob("*") if p.stem in ("me", "them") and p.suffix in AUDIO)


def require_ready(m):
    if not_ready(m):
        sys.exit(f"{meeting_line(m)}\nIt can't be used yet: {not_ready(m)}.")


def cmd_list(con, a):
    since = 0 if a.all else (time.time() - a.days * 86400) * 1000
    rows = [m for m in meetings(con) if m["started_at"] >= since]
    print("\n".join(meeting_line(m) for m in rows) or f"Nothing in the last {a.days} days.")


def cmd_show(con, a):
    m = pick(con, a.ref)
    print(meeting_line(m))
    print("id:", m["id"])
    speakers = [h for h in json.loads(m["speaker_order"] or "[]")]
    print("spoke:", ", ".join(speakers) or "(no data)")
    print("guests and names read from the window:",
          ", ".join(x["name"] for x in json.loads(m["attendees"] or "[]")) or "(no data)")
    print("audio:", ", ".join(map(str, tracks(m))) or "wasn't kept")
    n = con.execute("select mine, enhanced from notes where meeting_id = ?", (m["id"],)).fetchone()
    print(f"\n## {NAME}'s notes\n" + ((n and n["mine"]) or "(empty)"))
    print("\n## The app's summary (for orientation; not a source)\n" + ((n and n["enhanced"]) or "(none)"))


def cmd_transcript(con, a):
    m = pick(con, a.ref)
    require_ready(m)
    ts = turns(con, m["id"])
    if not ts:
        sys.exit(f"{meeting_line(m)}\nThere is no transcript.")
    txt = "\n\n".join(f"[{clock(ms)}] **{q}:** {t}" for ms, q, t in ts) + "\n"
    if a.out:
        Path(a.out).write_text(txt)
        print(f"{a.out}: {len(ts)} turns, {len(txt.split())} words, "
              f"from {clock(ts[0][0])} to {clock(ts[-1][0])} (the meeting lasts {clock(m['duration_ms'] or 0)})")
    else:
        print(txt)


def cmd_audio(con, a):
    m = pick(con, a.ref)
    ps = tracks(m)
    if not ps:
        sys.exit("This meeting has no audio kept.")
    if m["duration_ms"] and seconds(a.start) * 1000 >= m["duration_ms"]:
        sys.exit(f"--from {a.start} falls after the end ({clock(m['duration_ms'])}).")
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
    for p in ps:
        cmd += ["-ss", str(seconds(a.start)), "-t", str(seconds(a.dur)), "-i", str(p)]
    if len(ps) > 1:
        cmd += ["-filter_complex", f"amix=inputs={len(ps)}:normalize=0"]
    subprocess.run(cmd + ["-ac", "1", "-ar", "16000", a.out], check=True)
    print(a.out)


def cmd_screenshots(con, a):
    m = pick(con, a.ref)
    require_ready(m)
    start = m["started_at"] / 1000
    end = (m["ended_at"] or m["started_at"] + (m["duration_ms"] or 0)) / 1000
    def taken(p):
        st = p.stat()
        return min(st.st_mtime, getattr(st, "st_birthtime", st.st_mtime))  # editing it later doesn't move it
    folder = screenshots_folder()
    try:
        files = list(folder.iterdir())
    except OSError as e:  # the Mac may not let the terminal read the Desktop
        sys.exit(f"Could not read the screenshots in {folder}: {e.strerror}. If they are in another folder, set SCREENSHOTS_DIR.")
    shots = sorted((taken(p), p) for p in files if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".heic") and p.exists())
    shots = [(t, p) for t, p in shots if start <= t <= end + 60]
    interrupted = end - start - (m["duration_ms"] or 0) / 1000 > 120
    if interrupted and shots:
        print("Careful: the recording was stopped and resumed. This is the clock time, which doesn't match the transcript's;\n"
              "there may be screenshots from the break.")
    for t, p in shots:
        print(f"[{datetime.fromtimestamp(t):%H:%M:%S}]" if interrupted else f"[{clock((t - start) * 1000)}]", p)
    if not shots:
        print(f"No screenshots in {folder} during the meeting.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list"); p.add_argument("--days", type=int, default=14); p.add_argument("--all", action="store_true")
    for n in ("show", "transcript", "audio", "screenshots"):
        p = sub.add_parser(n); p.add_argument("ref")
        if n == "transcript":
            p.add_argument("--out")
        if n == "audio":
            p.add_argument("--from", dest="start", required=True); p.add_argument("--dur", default="60"); p.add_argument("--out", required=True)
    a = ap.parse_args()
    globals()[f"cmd_{a.cmd}"](connect(), a)


if __name__ == "__main__":
    main()
