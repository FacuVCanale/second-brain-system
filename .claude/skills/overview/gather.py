#!/usr/bin/env python3
"""Gathers into one file what the overview needs. It only reads, except for the planner's pull.

    gather.py [--back 7] [--ahead 7] --out FILE

The slow sources run at the same time. One that fails is written down as `COULD NOT`, without stopping the rest; one
that isn't installed or set up goes in "Not set up". The optional ones are turned on in state/ (see SKILL.md).
The calendar, the meetings and the audio aren't here: they go through their connectors.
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
sys.path[:0] = [str(PLANNER / "input"), str(PLANNER / "scripts")]
from sources import CHATS, message_line, read_chats, read_config, run, sync_whatsapp  # noqa: E402
from vocabulary import alt, canon  # noqa: E402

DATE = r"(\d{4}-\d{2}-\d{2})"


# --- planner -----------------------------------------------------------------

def read_tasks(text: str) -> list[dict]:
    """Milestones and top-level tasks of tasks.md, in order."""
    out: list[dict] = []
    ms: dict = {}
    for line in text.splitlines():
        if line.startswith("## "):
            ms = {}
        elif m := re.match(r"### (.+?) \(id: ([\w-]+)\)", line):
            ms = {"kind": "milestone", "title": m[1], "id": m[2], "done": False}
            out.append(ms)
        elif (m := re.match(alt("tasks", "priority") + r":([^·]*)", line)) and ms:
            ms["priority"] = canon("tasks", m[1].strip())
            ms.update(_dates(line))
        elif (m := re.match(alt("tasks", "next") + r":(.*)", line)) and ms:
            ms["next"] = m[1].strip()
        elif m := re.match(r"- \[(.)\] (.+)", line):
            i = re.search(r"\(id: ([\w-]+)\)", m[2])
            out.append({"kind": "task", "title": re.split(" — " + alt("tasks", "waiting on"), m[2].split(" (id:")[0])[0],
                        "id": i[1] if i else "", "done": m[1] == "x", "ms": ms.get("title", ""),
                        **_dates(m[2])})
    return out


def _dates(line: str) -> dict:
    d: dict = {}
    if m := re.search(rf"\b{alt('tasks', 'due')}:? " + DATE, line):
        d["due"] = date.fromisoformat(m[1])
    if m := re.search(rf"({alt('tasks', 'waiting on')}) (.+?) {alt('tasks', 'since')} " + DATE, line):
        # In Spanish "al" is "a" + "el": the article belongs to the name.
        d["waiting"], d["since"] = "el " * m[1].endswith(" al") + m[2], date.fromisoformat(m[3])
    return d


def planner(today: date, ahead: int) -> str:
    warning = ""
    try:
        run(["./scripts/drive-sync.sh", "pull"], 60, PLANNER)
    except Exception as e:  # the local file is still useful
        warning = f"COULD NOT sync with Drive, this is the local copy: {e}\n\n"
    rows = read_tasks((PLANNER / "state/tasks.md").read_text())
    still_open = sorted((f for f in rows if not f["done"]), key=lambda f: f.get("due") or date.max)
    until = today + timedelta(days=ahead - 1)
    def name(f):
        return f"{f['title'][:230]} ({f.get('ms') or 'milestone'}, {f['id']})"
    parts = {
        "Overdue": [f"{f['due']} {name(f)}" for f in still_open if f.get("due") and f["due"] < today],
        "Due in the window": [f"{f['due']} {name(f)}" for f in still_open
                              if f.get("due") and today <= f["due"] <= until],
        "Due the week after": [f"{f['due']} {name(f)}" for f in still_open
                               if f.get("due") and until < f["due"] <= until + timedelta(days=8)],
        "Waiting": [f"{(today - f['since']).days} days, {f['waiting'][:200]}: {name(f)}"
                    for f in still_open if f.get("waiting")],
        "Next action of each `must`": [f"{f['title']}: {f.get('next', 'no next action')}" for f in still_open
                                       if f["kind"] == "milestone" and f.get("priority") == "must"],
        "Marked done, not archived": [name(f) for f in rows if f["done"]],
    }
    return warning + "\n\n".join(
        f"### {t}\n" + ("\n".join(f"- {x}" for x in xs) or "- nothing") for t, xs in parts.items())


# --- WhatsApp ----------------------------------------------------------------

def one_chat(jid: str, name: str, since: date, zone) -> str:
    try:
        raw = run(["wacli", "messages", "list", "--chat", jid, "--after", since.isoformat(),
                   "--limit", "120", "--json", "--read-only"])
        rows = [r for m in reversed(json.loads(raw)["data"]["messages"] or []) if (r := message_line(m, zone))]
    except Exception as e:
        return f"### {name}\nCOULD NOT: {e}"
    return f"### {name} ({jid})\n" + "\n".join(rows) if rows else ""


def whatsapp(since: date, zone) -> str:
    warning = ""
    if not sync_whatsapp():
        warning = "COULD NOT confirm that WhatsApp is up to date: the latest may be missing.\n\n"
    chats = read_chats(CHATS.read_text())
    with ThreadPoolExecutor(4) as ex:
        blocks = [b for b in ex.map(lambda c: one_chat(*c, since, zone), chats) if b]
    opened = {jid for jid, _ in chats}
    others = []
    for c in json.loads(run(["wacli", "chats", "list", "--no-archived", "--no-muted", "--limit", "60",
                             "--json", "--read-only"]))["data"] or []:
        jid = c.get("jid") or c.get("JID") or ""
        last = str(c.get("last_message_ts") or c.get("LastMessageTS") or "")[:10]
        if jid.endswith("@call"):
            continue
        if jid not in opened and last >= since.isoformat():
            others.append(c.get("name") or c.get("Name") or jid)
    return warning + "\n\n".join(blocks) + "\n\n### With activity, not opened\n" + (", ".join(others) or "none")


# --- the rest ----------------------------------------------------------------

def vault(since: date, folder: Path) -> str:
    warning = ""
    try:
        if run(["git", "remote"], cwd=folder):  # the copy on GitHub is optional
            run(["git", "pull", "-q", "--ff-only"], 40, folder)
    except Exception as e:  # the local copy is still useful
        warning = f"COULD NOT update the vault, this is the local copy: {e}\n\n"
    notes = run(["git", "-c", "core.quotepath=off", "log", f"--since={since}", "--name-only", "--pretty="],
                cwd=folder)
    count: dict[str, int] = {}
    for n in notes.splitlines():
        if n.endswith(".md"):
            count[n] = count.get(n, 0) + 1
    log = run(["git", "log", f"--since={since}", "--pretty=%ad %s", "--date=format:%Y-%m-%d %H:%M", "-70"],
              cwd=folder)
    top = sorted(count.items(), key=lambda x: -x[1])[:25]
    return warning + "### Notes touched\n" + "\n".join(f"- {v}× {k}" for k, v in top) + "\n\n### Commits\n" + log


def prs(since: date) -> str:
    return run(["gh", "search", "prs", "--author", "@me", "--state", "open", f"--updated=>={since}",
                "--limit", "30", "--json", "repository,number,title,updatedAt", "--jq",
                '.[] | "- \\(.repository.nameWithOwner)#\\(.number) \\(.title) (\\(.updatedAt[:10]))"']) or "none"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--back", type=int, default=7)
    p.add_argument("--ahead", type=int, default=7)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    now = datetime.now().astimezone()
    today, zone = now.date(), now.tzinfo
    since = today - timedelta(days=a.back)
    file = PLANNER / "state/config.json"
    config = read_config(file.read_text() if file.exists() else "{}")
    sources = {
        "Planner": lambda: planner(today, a.ahead),
        "Task check": lambda: run([sys.executable, "scripts/check-tasks.py"], 90, PLANNER),
        "Agents": lambda: run(config["agents"]),
        "Open PRs": lambda: prs(since),
        "Vault": lambda: vault(since, config["vault"]),
        "WhatsApp": lambda: whatsapp(since, zone),
    }
    available = {
        "Agents": bool(config["agents"]),
        "Open PRs": bool(shutil.which("gh")) and subprocess.run(["gh", "auth", "token"], capture_output=True).returncode == 0,
        "Vault": (config["vault"] / ".git").exists(),
        "WhatsApp": bool(shutil.which("wacli")) and CHATS.exists(),
    }
    absent = [n for n in sources if not available.get(n, True)]
    for n in absent:
        del sources[n]
    ba = now.astimezone(ZoneInfo("America/Argentina/Buenos_Aires"))
    parts = [f"# Raw overview\n\nThis machine: {now:%a %Y-%m-%d %H:%M %Z}. Buenos Aires: {ba:%a %Y-%m-%d %H:%M}. "
             f"Back to {since}; ahead to {today + timedelta(days=a.ahead - 1)}."]
    if absent:
        parts.append(f"Not set up: {', '.join(absent)}.")
    failed = []
    with ThreadPoolExecutor(len(sources)) as ex:
        jobs = {n: ex.submit(f) for n, f in sources.items()}
        for n, t in jobs.items():
            try:
                body = t.result()
            except Exception as e:
                body, _ = f"COULD NOT: {e}", failed.append(n)
            parts.append(f"## {n}\n\n{body}")
    a.out.write_text("\n\n".join(parts) + "\n")
    print(f"{a.out} ({a.out.stat().st_size // 1024} KB)" + (f". COULD NOT: {', '.join(failed)}" if failed else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
