#!/usr/bin/env python3
"""The single way in: what is new in each source since the last time it was processed.

    intake.py gather --out batch.md [--days 7] [--only SOURCE]    what is new, to a file; batch.json goes next to it
    intake.py done batch.json [--except ID] [--mail ACCOUNT] [--missed ACCOUNT]
    intake.py status                                 when it was processed and how far

`gather` marks nothing as seen: if the process is cut short, the same things come out again. `done` marks only what
that batch showed. The memory lives in state/intake.json. --days counts the first time a source or a chat appears;
after that, nothing is left out for being old. The exception: a chat message that arrives more than OVERLAP late.
The agent reads the mail; here we remember how far, account by account.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "scripts")]
import sources  # noqa: E402
import yogurt  # noqa: E402
from vocabulary import alt, canon_keys, words  # noqa: E402

MARKS = sources.ROOT / "state/intake.json"
OLD_MARKS = sources.ROOT / "state/entrada.json"  # its name until this repo moved to English
TASKS = sources.ROOT / "state/tasks.md"
OVERLAP = timedelta(days=7)  # a message can arrive late, with a time before the last one read
CONTEXT = 4
WINDOW = timedelta(days=7)  # how far back it looks the first time
SOURCES = {"meetings": "Meetings", "whatsapp": "WhatsApp", "inbox": "Vault inbox",
           "unsorted": "Unsorted", "calendar": "Calendar", "mail": "Mail"}
# On a local model (scripts/local.sh) there are no connectors: what nobody could read must not end up marked as read.
LOCAL = bool(os.environ.get("LOCAL_SESSION"))


def iso(d: datetime) -> str:
    """Always in UTC and of the same length, so that comparing as text is comparing the time."""
    return d.astimezone(timezone.utc).isoformat(timespec="seconds")


# --- memory ------------------------------------------------------------------
# {"started": time, "processed": time of the last batch closed, "meetings": {id: duration in ms},
#  "mail": {account: how far it was read; "": since when to ask for one that isn't there},
#  "whatsapp": {jid: {"from": time, "to": time, "seen": {id: [time, fingerprint of the text]}}}}

def conflicts(p: Path) -> list[Path]:
    """What drive-sync leaves when the file changed on two machines: the original disappears."""
    return sorted(p.parent.glob(p.name + ".conflict-*"))


def marks_files() -> list[Path]:
    """The memory on disk. The old name counts only while there is nothing under the new one: it is never written again,
    and merging it in would take the mail back to where it was."""
    return next((found for p in (MARKS, OLD_MARKS) if (found := [p] * p.exists() + conflicts(p))), [])


def in_english(m: dict) -> dict:
    m = canon_keys("intake", m)
    if "whatsapp" in m:
        m["whatsapp"] = {jid: canon_keys("intake", x) for jid, x in m["whatsapp"].items()}
    return m


def span(a: tuple[str, str], b: tuple[str, str]) -> tuple[str, str]:
    """What two machines read, each one (from, to). With a gap in the middle only the first one counts."""
    a, b = sorted((a, b))
    return (a[0], max(a[1], b[1])) if b[0] <= a[1] else a


def add_meetings(m: dict, others: dict) -> None:
    own = m.setdefault("meetings", {})
    for ident, length in others.items():
        own[ident] = max(length, own.get(ident, 0))


def merge(a: dict, b: dict) -> dict:
    """Two memories in one: what either of them already read, without skipping what neither read."""
    if not a or not b:
        return a or b
    m: dict = {"started": min(a["started"], b["started"])}
    if last := max(a.get("processed", ""), b.get("processed", "")):
        m["processed"] = last
    add_meetings(m, a.get("meetings", {}))
    add_meetings(m, b.get("meetings", {}))
    mails = [x.get("mail", {}) for x in (a, b)]
    if any(mails):  # if they differ, the one that read less counts: better to repeat an email than to lose it
        m["mail"] = {c: min(x[c] for x in mails if c in x) for c in {**mails[0], **mails[1]}}
    for jid in {**a.get("whatsapp", {}), **b.get("whatsapp", {})}:
        chats = [x["whatsapp"][jid] for x in (a, b) if jid in x.get("whatsapp", {})]
        start, end = span(*((x["from"], x.get("to") or x["from"]) for x in (chats[0], chats[-1])))
        m.setdefault("whatsapp", {})[jid] = {
            "from": start, **({"to": end} if end > start else {}),
            "seen": {k: v for x in chats for k, v in x.get("seen", {}).items()}}
    return m


def read_marks() -> dict:
    m: dict = {}
    for p in marks_files():
        try:
            one = in_english(json.loads(p.read_text()))
            if isinstance(one.get("mail"), str):  # from when there was a single mark for all the accounts
                one["mail"] = {"": one["mail"]}
            m = merge(m, one)
        except ValueError:
            sys.exit(f"{p} is broken. Recover it from .drive-backups/ before going on; without it everything is processed again.")
    return m


def save_marks(m: dict) -> None:
    old, text = conflicts(MARKS) + conflicts(OLD_MARKS), json.dumps(m, ensure_ascii=False, sort_keys=True) + "\n"
    if not old and MARKS.exists() and MARKS.read_text() == text:
        return  # rewriting it the same changes its date, and the sync takes that as a change
    tmp = MARKS.with_suffix(".tmp")
    tmp.write_text(text)
    os.replace(tmp, MARKS)
    for p in old:  # they are already in, or under the old name and no longer count
        p.unlink()


# --- each source returns (text, batch) ---------------------------------------

def fingerprint(m: dict) -> int:
    return zlib.crc32("|".join(str(m.get(k) or "") for k in ("Text", "MediaCaption", "MediaType", "Revoked")).encode())


def one_chat(jid: str, name: str, mark: dict, zone) -> tuple[str, dict]:
    since = datetime.fromisoformat(mark["from"])
    if mark.get("to"):
        since = max(since, datetime.fromisoformat(mark["to"]) - OVERLAP)
    seen, rows, fresh = mark.get("seen", {}), [], {}
    for m in sources.messages(jid, since):
        before = seen.get(m["MsgID"])
        new = not before or before[1] != fingerprint(m)
        if new:
            fresh[m["MsgID"]] = [iso(sources.moment(m)), fingerprint(m)]
        if m.get("ReactionToID") or (m.get("Revoked") and not (new and before)):
            continue
        if m.get("Revoked"):  # it had already been processed: it may have left a task
            r = sources.message_line({**m, "Revoked": False, "Text": m.get("Text") or "[message]"}, zone, None)
            rows.append((True, r + " (deleted after processing)"))
            continue
        r = sources.message_line(m, zone, None) or sources.message_line({**m, "Text": "[message with no text]"}, zone, None)
        rows.append((new, ("" if new else "(already seen) ") + r + (" (edited)" if new and before else "")))
    first = next((i for i, (new, _) in enumerate(rows) if new), None)
    if first is None:
        return "", fresh
    return f"### {name} ({jid})\n" + "\n".join(r for _, r in rows[max(0, first - CONTEXT):]), fresh


def whatsapp(marks: dict, zone) -> tuple[str, dict, list[str]]:
    if not sources.CHATS.exists():
        raise RuntimeError("state/chats.txt ended up in conflict between two machines: the two versions have to be merged")
    warning = "" if sources.sync_whatsapp() else \
        "COULD NOT confirm that WhatsApp is up to date: the latest may be missing.\n\n"
    blocks, batch, failed = [], {}, []

    def read(c):
        try:
            return c, *one_chat(*c, marks["whatsapp"][c[0]], zone), False
        except Exception as e:  # a chat that fails neither stops the others nor gets marked
            return c, f"### {c[1]}\nCOULD NOT: {e}", {}, True
    with ThreadPoolExecutor(4) as ex:
        for (jid, _), text, ids, bad in ex.map(read, sources.read_chats(sources.CHATS.read_text())):
            if text:
                blocks.append(text)
            if ids:
                batch[jid] = ids
            if bad:
                failed.append(jid)
    return warning + ("\n\n".join(blocks) or "nothing new"), batch, failed


def with_note(vault: Path) -> set[str]:
    """Ids of meetings that already have a note in the vault: `yogurt: <id>` in the frontmatter, one or a list."""
    ids: set[str] = set()
    for p in vault.rglob("*.md"):
        if any(x.startswith(".") for x in p.relative_to(vault).parts):
            continue
        try:
            head = re.match(r"---\n(.*?)\n---", p.read_text(errors="replace"), re.S)
        except OSError:  # a broken link doesn't stop the others
            continue
        if head and (m := re.search(r"^yogurt:(.*(?:\n\s*- .*)*)", head[1], re.M)):
            ids.update(re.findall(r"[0-9a-f][0-9a-f-]{7,}", m[1].lower()))
    return ids


def meetings(marks: dict, vault: Path) -> tuple[str, dict, list[str]]:
    notes, lines, batch = with_note(vault), [], {}
    pending = []
    since = datetime.fromisoformat(marks["started"]).timestamp() * 1000
    con = yogurt.connect()
    for m in yogurt.meetings(con):
        if m["source"] == "import" or m["state"] == "prepared" or m["started_at"] < since:
            continue
        length, before, warning = m["duration_ms"] or 0, marks.get("meetings", {}).get(m["id"]), ""
        if before is not None:
            if length - before < 60_000:
                continue
            warning = "  (went on after it was processed: the end is missing)"
        elif any(m["id"].lower().startswith(n) for n in notes):  # the note alone doesn't prove it was finished
            warning = "  (already has a note: confirm that it is whole and that its tasks were recorded)"
        lines.append("- " + yogurt.meeting_line(m) + warning)
        if yogurt.not_ready(m):
            pending.append(m["id"])
        else:
            batch[m["id"]] = length
    con.close()
    return "\n".join(lines) or "nothing new", batch, pending


def inbox(vault: Path) -> str:
    every = sorted(p.relative_to(vault) for p in (vault / "Inbox").rglob("*") if p.is_file() and not p.name.startswith("."))
    notes = [p for p in every if "transcripts" not in p.parts]
    apart = len(every) - len(notes)
    return ("\n".join(f"- {vault / n}" for n in notes) or "empty") + (f"\n\nApart from these, {apart} in `transcripts/`." if apart else "")


def unsorted() -> str:
    if not TASKS.exists():
        raise RuntimeError("state/tasks.md ended up in conflict between two machines: the two versions have to be merged")
    m = re.search(rf"^## {alt('tasks', 'Unsorted')}[ \t]*\n(.*?)(?=^## |\Z)", TASKS.read_text(), re.M | re.S)
    return "\n".join(l for l in (m[1] if m else "").splitlines()
                     if l.strip() and not any(w in l for w in words("tasks", "_empty_"))) or "empty"


# --- commands ----------------------------------------------------------------

def gather(a) -> int:
    sidecar = a.out.with_suffix(".json")
    if a.out.suffix != ".md":
        sys.exit("--out has to end in .md: the .json goes next to it")
    if a.out.exists() or sidecar.exists():
        sys.exit(f"{a.out} already exists. Use another name: that batch may be half processed.")
    now = datetime.now().astimezone()
    start, marks, vault = iso(now - (timedelta(days=a.days) if a.days else WINDOW)), read_marks(), sources.config()["vault"]
    if a.days and marks:
        print("Careful: --days only counts for a new chat; the rest goes on from where it was.")
    # Since when to look at something never processed is set only once, or what is in between grows old and is lost.
    marks.setdefault("started", start)
    has_wa = bool(shutil.which("wacli")) and any(sources.CHATS.parent.glob(sources.CHATS.name + "*"))
    for jid, _ in sources.read_chats(sources.CHATS.read_text()) if has_wa and sources.CHATS.exists() else []:
        marks.setdefault("whatsapp", {}).setdefault(jid, {}).setdefault("from", start)
    marks.setdefault("mail", {}).setdefault("", marks["started"])
    save_marks(marks)
    available = {
        "Meetings": ((yogurt.DATA / "yogurt.db").exists(), lambda: meetings(marks, vault)),
        "WhatsApp": (has_wa, lambda: whatsapp(marks, now.tzinfo)),
        "Vault inbox": ((vault / "Inbox").is_dir(), lambda: (inbox(vault), {}, [])),
        "Unsorted": (any(TASKS.parent.glob(TASKS.name + "*")), lambda: (unsorted(), {}, [])),
    }
    wanted = [x for x in a.only or SOURCES if not (LOCAL and x in ("calendar", "mail"))]
    if not wanted:
        sys.exit("The calendar and the mail need Claude as the model.")
    asked = {SOURCES[x] for x in wanted}
    available = {n: x for n, x in available.items() if n in asked}
    parts, batch = [], {"gathered": iso(now), "sources": wanted, "failed": [], "pending": []}
    with ThreadPoolExecutor() as ex:
        jobs = {n: ex.submit(f) for n, (there, f) in available.items() if there}
        for n, t in jobs.items():
            try:
                text, ids, bad = t.result()
            except Exception as e:
                text, ids, bad = f"COULD NOT: {e}", {}, [n]
            parts.append(f"## {n}\n\n{text}")
            batch["pending" if n == "Meetings" and n not in bad else "failed"] += bad
            if ids:
                batch[n.lower()] = ids
    if "Calendar" in asked:
        parts.append("## Calendar\n\nThrough its connector: everything from today to 30 days ahead, against what is already written down.")
    if "Mail" in asked:
        batch["mail"] = marks["mail"]
        parts.append("## Mail\n\nThe way `## Intake` says, what arrived or changed in each account:\n\n" + "\n".join(
            f"- {c or 'Any other in `## Intake`'}: since {d:%Y-%m-%d %H:%M %Z} (in Gmail, `after:{d.timestamp():.0f}`)."
            for c, d in ((c, datetime.fromisoformat(h).astimezone()) for c, h in sorted(batch["mail"].items(), reverse=True))))
    absent = [n for n, (there, _) in available.items() if not there]
    head = f"# Intake\n\nGathered {now:%a %Y-%m-%d %H:%M %Z}." + (f" Not set up: {', '.join(absent)}." if absent else "") + (
        " Calendar and Mail are skipped: they need Claude as the model." if LOCAL else "")
    a.out.write_text("\n\n".join([head, *parts]) + "\n")
    sidecar.write_text(json.dumps(batch, ensure_ascii=False) + "\n")
    print(f"{a.out}\n{sidecar}" + (f"\nCOULD NOT: {', '.join(batch['failed'])}" if batch["failed"] else ""))
    return 0


def resolve(left_out: list[str], batch: dict) -> set[str]:
    """The full ids of what is left out. The batch shows them short: the beginning will do, if only one matches."""
    every = [*batch.get("meetings", {}), *batch.get("whatsapp", {}), *batch.get("failed", []),
             *batch.get("pending", [])]
    out = set()
    for x in left_out:
        hits = [t for t in every if t == x] or [t for t in every if x and t.startswith(x)]
        if len(hits) != 1:
            sys.exit(f"--except {x!r} matches {len(hits)} things in the batch. Nothing was marked.")
        out.add(hits[0])
    return out


def mark_mail(marks: dict, batch: dict, read: list[str], missed: list[str]) -> None:
    """Moves forward only the account that was read whole. The one that was missed stays where the batch asked for it."""
    m = marks.setdefault("mail", {})
    for c in read:
        since = batch["mail"].get(c, batch["mail"][""])
        if since <= m.get(c, since):  # otherwise, between the mark and what this batch asked for there is unread mail
            m[c] = max(m.get(c, ""), batch["gathered"])
    for c in missed:  # it also undoes a --mail given by mistake
        since = batch["mail"].get(c, batch["mail"][""])
        m[c] = min(m.get(c, since), since)
    # The ones there were when gathering are already named: the next one to appear starts with its own window.
    m[""] = max(m.get("", ""), iso(datetime.fromisoformat(batch["gathered"]) - WINDOW))


def apply(marks: dict, batch: dict, left_out: set[str], read: list[str] = (), missed: list[str] = ()) -> dict:
    add_meetings(marks, {i: d for i, d in batch.get("meetings", {}).items() if i not in left_out})
    for jid, ids in batch.get("whatsapp", {}).items():
        if jid in left_out:
            continue
        m = marks.setdefault("whatsapp", {}).setdefault(jid, {})
        seen = {**m.get("seen", {}), **ids}
        # A message with a time in the future must not hide what arrives before it.
        m["to"] = max(m.get("to", ""), min(max(t for t, _ in ids.values()), batch["gathered"]))
        floor = iso(datetime.fromisoformat(m["to"]) - OVERLAP)
        m["seen"] = {i: v for i, v in seen.items() if v[0] >= floor}
        m.setdefault("from", min(t for t, _ in ids.values()))
    if read or missed:
        mark_mail(marks, batch, read, missed)
    if set(SOURCES) <= set(batch["sources"]) and not batch["failed"]:  # if something was missing, not everything is up to date
        marks["processed"] = max(marks.get("processed", ""), batch["gathered"])
    return marks


def done(a) -> int:
    batch = json.loads(a.batch.read_text())
    if "gathered" not in batch:
        sys.exit("This batch was gathered by an older version: gather again. Nothing was marked.")
    left_out = resolve(a.left_out, batch)
    if LOCAL and a.mail:
        sys.exit("On a local model nobody read the mail. Nothing was marked.")
    if "" in [*a.mail, *a.missed]:
        sys.exit("Say which account. Nothing was marked.")
    if (a.mail or a.missed) and "mail" not in batch:
        sys.exit("This batch didn't ask for the mail. Nothing was marked.")
    save_marks(apply(read_marks(), batch, left_out, a.mail, a.missed))
    return status(a)


def status(_) -> int:
    m, names = read_marks(), dict(sources.read_chats(sources.CHATS.read_text())) if sources.CHATS.exists() else {}

    def local(h, word="up to "):
        return f"{word}{datetime.fromisoformat(h).astimezone():%Y-%m-%d %H:%M}" if h else "never"
    print(f"Last full batch: {local(m.get('processed'), '')}")
    print(f"Meetings processed: {len(m.get('meetings', {}))}")
    for jid, x in m.get("whatsapp", {}).items():
        print(f"WhatsApp, {names.get(jid, jid)}: {local(x['to']) if x.get('to') else 'no messages'}")
    mail = dict(m.get("mail", {}))
    rest = mail.pop("", None)
    print("\n".join(f"Mail, {c}: {local(h)}" for c, h in mail.items()) or "Mail: never")
    if rest:
        print(f"Mail, any other account: {local(rest, 'starts from ')}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(required=True)
    g = sub.add_parser("gather")
    g.add_argument("--out", type=Path, required=True)
    g.add_argument("--days", type=int, help="how far back to look the first time (7)")
    g.add_argument("--only", action="append", choices=SOURCES, help="only that source; can be repeated")
    g.set_defaults(f=gather)
    d = sub.add_parser("done")
    d.add_argument("batch", type=Path)
    d.add_argument("--except", dest="left_out", action="append", default=[], metavar="ID",
                   help="id of a meeting or JID that was left unprocessed; the beginning will do")
    for option, text in (("--mail", "an account that was read whole"), ("--missed", "an account that could not be read whole")):
        d.add_argument(option, action="append", default=[], type=str.lower, metavar="ACCOUNT", help=text + "; can be repeated")
    d.set_defaults(f=done)
    sub.add_parser("status").set_defaults(f=status)
    a = p.parse_args()
    return a.f(a)


if __name__ == "__main__":
    sys.exit(main())
