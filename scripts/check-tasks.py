#!/usr/bin/env python3
"""Checks `state/tasks.md` without an LLM: flags what has gone stale. Read-only.

Usage:
  python3 scripts/check-tasks.py                  # markdown on stdout, for this repo
  python3 scripts/check-tasks.py --json
  python3 scripts/check-tasks.py --root <repo> --today YYYY-MM-DD --no-gh

Alerts:
  closed-ref        an open task cites an issue or PR that is already closed or merged
  pr-with-id        a merged PR names the id of an open task
  broken-depends    `depends:` points to something archived, paused, closed or missing, or isn't an id
  overdue           `due` is before today (Buenos Aires time)
  long-wait         "waiting on … since …" is more than 14 days old
  no-closes-when    active milestone without `closes when:`; if the value starts with "—", the user decided it
                    has no closing condition for now, and it isn't flagged

The words of tasks.md can be in any language listed in vocabulary.json; what comes out is always in English.
The first two use `gh`. Without network or `gh` they are skipped, and the output says so.
Exits 0 even when there are alerts; 2 if it couldn't read the data.
"""

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

from vocabulary import alt, canon, words

ROOT = str(Path(__file__).resolve().parent.parent)
WAIT_DAYS = 14
PR_LIMIT = 300  # per repo, the latest merged ones; the output says when that wasn't enough

TITLES = {
    "closed-ref": "Cited issue or PR that is already closed",
    "pr-with-id": "Merged PR that names an open task",
    "broken-depends": "Broken `depends:`",
    "overdue": "Overdue",
    "long-wait": "Waiting for more than %d days" % WAIT_DAYS,
    "no-closes-when": "Active milestones without `closes when:`",
}

WAITING, SINCE, DUE = alt("tasks", "waiting on"), alt("tasks", "since"), alt("tasks", "due")

RE_ID = re.compile(r"\(id:\s*([\w.-]+)\s*\)")
RE_TASK = re.compile(r"^\s*- \[( |x|X)\]\s+(.*)$")
RE_WAIT = re.compile(r"%s\s+(.+?)\s+%s\s+(\d{4}-\d{2}-\d{2})" % (WAITING, SINCE))
RE_ID_SHAPE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)+$")


class CouldNotRead(Exception):
    pass


class GhUnavailable(Exception):
    """No `gh`, session or network: no query is going to work."""


class GhFailed(Exception):
    """One query failed (no access to the repo, a number that doesn't exist)."""


# ---------- reading state/ ----------

def parse_tasks(text):
    """Milestones with their tasks. Indented lines under a task are its sub-items."""
    milestones, ms, task, project = [], None, None, None
    for line in text.splitlines():
        if line.startswith("## "):
            project, ms, task = line[3:].strip(), None, None
            continue
        if line.startswith("### "):
            m = RE_ID.search(line)
            ms = {
                "id": m.group(1) if m else None,
                "name": RE_ID.sub("", line[4:]).strip(),
                "project": project, "priority": "", "status": "", "due": None,
                "note": None, "closes_when": None, "tasks": [],
            }
            milestones.append(ms)
            task = None
            continue
        if ms is None:
            continue
        m = RE_TASK.match(line)
        if m and (not line[0].isspace() or RE_ID.search(line)):
            body = m.group(2)
            mid = RE_ID.search(body)
            task = {
                "id": mid.group(1) if mid else None,
                "open": m.group(1) == " ",
                "text": body,
                "title": title_of(body),
                "subitems": [],
            }
            ms["tasks"].append(task)
        elif task is not None and line[:1].isspace() and line.strip():
            task["subitems"].append(line.strip())
        elif re.match(r"%s:" % alt("tasks", "priority"), line):
            ms["priority"] = canon("tasks", field(line, "priority") or "")
            ms["status"] = canon_status(field(line, "status") or "")
            ms["due"] = date_in(field(line, "due"))
            note = re.search(r"\[\[([^\]|]+)", field(line, "note") or "")
            ms["note"] = note.group(1).strip() if note else None
        elif re.match(r"%s:" % alt("tasks", "closes when"), line, re.I):
            ms["closes_when"] = line.split(":", 1)[1].strip() or None
        if line.strip() and not line[0].isspace() and not RE_TASK.match(line):
            task = None
    return milestones


def field(line, name):
    """Value of a field of the metadata line; allows " · " inside the value."""
    m = re.search(
        r"(?:^|\s·\s)%s:\s*(.*?)(?=\s·\s%s:|$)"
        % (alt("tasks", name), alt("tasks", "priority", "status", "due", "note")), line)
    return m.group(1).strip() if m else None


def canon_status(text):
    """The status with its own words in English; who, what and any other text stay as they are."""
    for word in ("active", "paused", "closed", "waiting on"):
        m = re.match(r"%s\b" % alt("tasks", word), text)
        if m:
            text = word + text[m.end():]
            break
    m = re.match(r"(waiting on\s.+?)\s+%s(:?)\s+(\d{4}-\d{2}-\d{2}|%s)" % (SINCE, alt("tasks", "unknown")), text)
    return "%s since%s %s" % (m[1], m[2], canon("tasks", m[3])) + text[m.end():] if m else text


def date_in(text):
    m = re.search(r"\d{4}-\d{2}-\d{2}", text or "")
    if not m:
        return None
    try:
        return dt.date.fromisoformat(m.group(0))
    except ValueError:
        return None


def title_of(body):
    t = re.split(r"\s+—\s+(?=%s\b|%s\b|%s:|%s\b)" % (DUE, alt("tasks", "est"), alt("tasks", "depends"), WAITING),
                 RE_ID.sub("", body))[0]
    t = re.sub(r"\s+", " ", t).strip(" —")
    return t if len(t) <= 90 else t[:87].rstrip() + "…"


def is_live(ms):
    """Neither paused nor closed: what is still alive in tasks.md, waits included."""
    return not re.match(alt("tasks", "paused", "closed"), ms["status"])


def open_tasks(milestones):
    return [(ms, t) for ms in milestones for t in ms["tasks"] if t["open"]]


def read(path, optional=False):
    """`optional`: it's normal for it not to exist yet (nothing paused or archived), and it counts as empty."""
    if optional and not path.exists():
        return ""
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise CouldNotRead("could not read %s: %s" % (path, e))


def paused_file(state):
    """tasks-paused.md, or the one with the old Spanish name when that is the one there."""
    new, old = state / "tasks-paused.md", state / "tasks-pausadas.md"
    return old if old.exists() and not new.exists() else new


# ---------- local alerts ----------

def alert(type_, id_, text, **extra):
    return dict({"type": type_, "id": id_, "text": text}, **extra)


def ms_ref(ms):
    return ms["id"] or ms["name"]


def task_ref(ms, t):
    return t["id"] or "(no id, in %s)" % ms_ref(ms)


def depends_alerts(milestones, paused, archived):
    ms_ids = {ms["id"] for ms in milestones if ms["id"]}
    opened = {t["id"] for _, t in open_tasks(milestones) if t["id"]}
    done = {t["id"] for ms in milestones for t in ms["tasks"] if t["id"] and not t["open"]}
    out = []
    for ms, t in open_tasks(milestones):
        m = re.search(r"\b%s:\s*(.+?)(?=\s+—\s|\s*\(id:|$)" % alt("tasks", "depends"), t["text"])
        if not m or m.group(1).strip() in (*words("tasks", "none"), "—", "-"):
            continue
        loose = []
        for dep in (d.strip().strip("`") for d in m.group(1).split(",")):
            if not dep or dep in opened:
                continue
            if dep in done:
                reason = "is already marked done in tasks.md: remove the dependency"
            elif dep in ms_ids:
                reason = "is a milestone, not a task: point to the task that blocks it"
            elif dep in paused:
                reason = "is paused: reactivate it or remove the dependency"
            elif dep in archived:
                reason = "is archived: remove the dependency"
            elif RE_ID_SHAPE.match(dep):
                reason = "doesn't exist in tasks, paused or archive: fix the id"
            else:
                loose.append(dep)
                continue
            out.append(alert("broken-depends", t["id"],
                             "%s depends on `%s`, which %s" % (task_ref(ms, t), dep, reason)))
        if loose:
            out.append(alert(
                "broken-depends", t["id"],
                "%s depends on \"%s\", which isn't an id: if it's a person or something external, write it as "
                "`waiting on <who> (<what>) since <date>`" % (task_ref(ms, t), ", ".join(loose))))
    return out


def overdue_alerts(milestones, today):
    out = []
    for ms in milestones:
        if not is_live(ms):
            continue
        if ms["due"] and ms["due"] < today:
            out.append(alert("overdue", ms["id"], "milestone %s was due on %s: close it or set the new date"
                             % (ms_ref(ms), ms["due"])))
        for t in ms["tasks"]:
            m = re.search(r"—\s*%s\s+(\d{4}-\d{2}-\d{2})" % DUE, t["text"])
            d = date_in(m.group(1)) if m else None
            if t["open"] and d and d < today:
                out.append(alert("overdue", t["id"], "%s was due on %s: close it or set the new date (%s)"
                                 % (task_ref(ms, t), d, t["title"])))
    return out


def wait_in(text):
    m = RE_WAIT.search(text)
    return (m.group(1), date_in(m.group(2))) if m else None


def same_wait(a, b):
    """Same who and same date: the format repeats the milestone's wait on the task that receives it."""
    return b is not None and (a[0].split(" (")[0], a[1]) == (b[0].split(" (")[0], b[1])


def wait_alerts(milestones, today):
    """Returns (alerts, ids that are waiting with no readable date)."""
    out, undated = [], []

    def review(id_, name, text):
        w = wait_in(text)
        if w is None or w[1] is None:
            undated.append(name)
            return
        days = (today - w[1]).days
        if days > WAIT_DAYS:
            out.append(alert("long-wait", id_,
                             "%s has been waiting on %s for %d days (since %s): follow up or find another way"
                             % (name, w[0], days, w[1])))

    for ms in milestones:
        if not is_live(ms):
            continue
        ms_wait = None
        if re.match(WAITING, ms["status"]):
            review(ms["id"], "milestone " + ms_ref(ms), ms["status"])
            ms_wait = wait_in(ms["status"])
        for t in ms["tasks"]:
            m = re.search(r"—\s*(%s\s.*)$" % WAITING, t["text"])
            if t["open"] and m and not (ms_wait and same_wait(ms_wait, wait_in(m.group(1)))):
                review(t["id"], task_ref(ms, t), m.group(1))
    return out, undated


def closing_alerts(milestones):
    return [alert("no-closes-when", ms["id"],
                  "%s (%s) doesn't say when it closes: add `closes when:`"
                  % (ms_ref(ms), ms["name"]))
            for ms in milestones
            if re.match(r"%s\b" % alt("tasks", "active"), ms["status"]) and not ms["closes_when"]]


# ---------- GitHub ----------

class Gh:
    """The two queries needed, through subprocess. The tests pass a fake one."""

    def _run(self, args):
        if not shutil.which("gh"):
            raise GhUnavailable("`gh` is not installed")
        try:
            p = subprocess.run(["gh"] + args, capture_output=True, text=True, timeout=90)
        except subprocess.TimeoutExpired:
            raise GhUnavailable("`gh` didn't answer in 90 s")
        if p.returncode:
            err = (p.stderr or p.stdout).strip().splitlines()
            err = err[0] if err else "exited with %d" % p.returncode
            if re.search(r"error connecting|no such host|dial tcp|network|timeout|auth login|HTTP 401", p.stderr):
                raise GhUnavailable(err)
            raise GhFailed(err)
        return json.loads(p.stdout)

    def state(self, slug, number):
        """("open" | "closed" | "merged", is_pr, title)"""
        d = self._run(["api", "repos/%s/issues/%d" % (slug, number)])
        pr = d.get("pull_request")
        if d["state"] == "open":
            state = "open"
        else:
            state = "merged" if pr and pr.get("merged_at") else "closed"
        return state, bool(pr), d["title"]

    def merged_prs(self, slug):
        return self._run(["pr", "list", "--repo", slug, "--state", "merged", "--limit", str(PR_LIMIT),
                          "--json", "number,title,body,headRefName,mergedAt"])


def read_repos(root, code_dir):
    """{name: {slug, module}} from repo-map.json; the slug comes from the clone's remote, in the folder that holds this repo."""
    repo_map = json.loads(read(root / "state" / "repo-map.json"))["repos"]
    repos = {}
    for name, info in repo_map.items():
        slug = None
        if (code_dir / name / ".git").exists():
            p = subprocess.run(["git", "-C", str(code_dir / name), "remote", "get-url", "origin"],
                               capture_output=True, text=True)
            m = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$", p.stdout.strip())
            slug = m.group(1) if m else None
        repos[name] = {"slug": slug, "module": info.get("module")}
    return repos


def mentions(text, word):
    return re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(word), text, re.I) is not None


def refs_in(text, note, repos):
    """(refs {(slug, n)}, numbers with no known repo).

    The repo comes, in this order, from the URL, from `owner/repo#N` or `Repo #N`, from the only repo of the
    map that the text names, or from the only repo whose `module` is the milestone's note. If that isn't
    enough, it isn't flagged.
    """
    refs, loose = set(), []
    for m in re.finditer(r"github\.com/([\w.-]+/[\w.-]+)/(?:issues|pull)/(\d+)", text):
        refs.add((m.group(1), int(m.group(2))))
    by_name = {n.lower(): r["slug"] for n, r in repos.items() if r["slug"]}
    named = {r["slug"] for n, r in repos.items() if r["slug"] and mentions(text, n)}
    of_module = {r["slug"] for r in repos.values() if r["slug"] and note and r["module"] == note}
    for m in re.finditer(r"(?:([\w.-]+/[\w.-]+)|([\w.-]+)\s?)?#(\d+)\b", text):
        n = int(m.group(3))
        rest = text[m.end():]
        if m.group(1):
            refs.add((m.group(1), n))
        elif (m.group(2) or "").lower() in by_name:
            refs.add((by_name[m.group(2).lower()], n))
        elif re.match(r"\s+%s\s+%s\s+repo" % (alt("other_repo", "in"), alt("other_repo", "their")), rest):
            loose.append(n)
        elif len(named) == 1:
            refs.add((next(iter(named)), n))
        elif not named and len(of_module) == 1:
            refs.add((next(iter(of_module)), n))
        else:
            loose.append(n)
    return refs, loose


def github_alerts(milestones, repos, gh):
    """Returns (alerts, notes). Raises GhUnavailable if there is no `gh` or network."""
    out, notes = [], []
    opened = [(ms, t) for ms, t in open_tasks(milestones) if is_live(ms)]

    seen, no_repo = {}, []
    for ms, t in opened:
        refs, loose = refs_in(" ".join([t["text"]] + t["subitems"]), ms["note"], repos)
        no_repo += ["#%d (%s)" % (n, task_ref(ms, t)) for n in loose]
        for slug, n in sorted(refs):
            if (slug, n) not in seen:
                try:
                    seen[slug, n] = gh.state(slug, n)
                except GhFailed as e:
                    seen[slug, n] = None
                    notes.append("could not query %s#%d: %s" % (slug, n, e))
            if not seen[slug, n] or seen[slug, n][0] == "open":
                continue
            state, is_pr, title = seen[slug, n]
            out.append(alert(
                "closed-ref", t["id"], "%s cites %s %s#%d, which is already %s (\"%s\"): close it or update it"
                % (task_ref(ms, t), "PR" if is_pr else "issue", slug, n, state, title)))
    if no_repo:
        notes.append("citations whose repo can't be identified, not checked: " + ", ".join(no_repo))

    no_slug = sorted(n for n, r in repos.items() if not r["slug"])
    if no_slug:
        notes.append("repos of the map with no clone or no GitHub remote, not looked at: " + ", ".join(no_slug))
    with_id = [(ms, t) for ms, t in opened if t["id"]]
    for slug in sorted({r["slug"] for r in repos.values() if r["slug"]}):
        try:
            prs = gh.merged_prs(slug)
        except GhFailed as e:
            notes.append("could not list the PRs of %s: %s" % (slug, e))
            continue
        if len(prs) >= PR_LIMIT:
            notes.append("%s: looked at the last %d merged PRs (since %s)"
                         % (slug, len(prs), min(p["mergedAt"] for p in prs)[:10]))
        for ms, t in with_id:
            found = [p for p in prs
                     if mentions(" ".join([p["title"], p["body"] or "", p["headRefName"]]), t["id"])]
            if found:
                out.append(alert(
                    "pr-with-id", t["id"], "%s appears in %s: if that was the whole job, close it" % (
                        t["id"], "; ".join("%s#%d, merged on %s (\"%s\")" % (
                            slug, p["number"], p["mergedAt"][:10], p["title"]) for p in found))))
    return out, notes


# ---------- putting it together ----------

def check(root, today, gh=None, code_dir=None):
    """`gh=None` skips the GitHub alerts."""
    state = root / "state"
    milestones = parse_tasks(read(state / "tasks.md"))
    if not milestones:
        raise CouldNotRead("%s has no milestones: the format changed or it's empty" % (state / "tasks.md"))
    paused = set(RE_ID.findall(read(paused_file(state), optional=True)))
    archived = set(RE_ID.findall(read(state / "tasks-archive.md", optional=True)))

    waits, undated = wait_alerts(milestones, today)
    alerts = (overdue_alerts(milestones, today) + waits
              + depends_alerts(milestones, paused, archived) + closing_alerts(milestones))
    notes, github = [], "ok"
    if undated:
        notes.append("waits without `since YYYY-MM-DD`, no way to tell how long they've been: " + ", ".join(undated))
    if gh is None:
        github = "skipped with --no-gh"
    else:
        try:
            repos = read_repos(root, code_dir or root.parent)
            from_gh, gh_notes = github_alerts(milestones, repos, gh)
            alerts += from_gh
            notes += gh_notes
        except GhUnavailable as e:
            github = "skipped: %s" % e
        except (CouldNotRead, KeyError, ValueError) as e:
            github = "skipped, could not use state/repo-map.json or gh's answer: %s" % e
    if github != "ok":
        notes.insert(0, "did not check the cited issues and PRs or the PRs that name tasks (%s)" % github)

    order = list(TITLES)
    alerts.sort(key=lambda a: order.index(a["type"]))
    return {
        "date": today.isoformat(), "github": github, "alerts": alerts, "notes": notes,
        "milestones": [{"id": ms["id"], "name": ms["name"], "priority": ms["priority"],
                        "status": ms["status"], "closes_when": ms["closes_when"],
                        "tasks": [t["id"] or t["title"] for t in ms["tasks"] if t["open"]]}
                       for ms in milestones],
    }


def to_markdown(r):
    lines = ["# Task check %s" % r["date"], "",
             "%d milestones, %d open tasks, %d alerts." % (
                 len(r["milestones"]), sum(len(m["tasks"]) for m in r["milestones"]), len(r["alerts"]))]
    for type_, title in TITLES.items():
        of_type = [a for a in r["alerts"] if a["type"] == type_]
        if of_type:
            lines += ["", "## %s (%d)" % (title, len(of_type)), ""] + ["- " + a["text"] for a in of_type]
    if r["notes"]:
        lines += ["", "## Could not check", ""] + ["- " + n for n in r["notes"]]
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=ROOT, help="repo that holds state/ (default: this script's)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--today", help="YYYY-MM-DD; default, today in Buenos Aires")
    ap.add_argument("--no-gh", action="store_true", help="skip the alerts that query GitHub")
    a = ap.parse_args(argv)
    today = (dt.date.fromisoformat(a.today) if a.today
             else dt.datetime.now(ZoneInfo("America/Argentina/Buenos_Aires")).date())
    try:
        r = check(Path(a.root).resolve(), today, None if a.no_gh else Gh())
    except CouldNotRead as e:
        print("check-tasks: %s" % e, file=sys.stderr)
        return 2
    print(json.dumps(r, ensure_ascii=False, indent=2) if a.json else to_markdown(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
