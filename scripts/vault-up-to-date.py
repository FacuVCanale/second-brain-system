#!/usr/bin/env python3
"""Claude Code `Stop` hook: a session that did work doesn't close while the project's note is still untouched.

It collects from the transcript what changes the state of a project (commit, push, PR created or merged, messages and mail from
others) and checks whether the note in `Projects/` that names that repo in its `repos:` changed afterwards. If it didn't, it blocks the
close **once** and says which note is missing it. If the agent answers that there was nothing to write down, it closes. Small things warn at
most every two hours, and with something running in the background they wait up to three; a merge, always; a repo no note names, once a
week. A repo with no remote is called what its folder is called; in a temporary folder, it doesn't count.

    vault-up-to-date.py hook                       what Claude Code runs (reads the event from stdin)
    vault-up-to-date.py simulate <session.jsonl>…  when it would have blocked, without touching anything

`scripts/setup.py agent` installs it in `hooks.Stop` of `~/.claude/settings.json`; to take it out, delete that entry. It doesn't
block `claude -p`, or subagents (what they merge does count, when the session closes), or anything if there is no vault. In
`state/config.json`, optional, `vault_up_to_date`: `no_note` (the repos that have no note), `agents` (regex: how the first message of a
session opened by another agent starts) and `days_without_note` (how many days until it insists on a repo no note names: 7; with 0,
always). Those keys and the sections of the notes can be in any language listed in `vocabulary.json`.
"""
from __future__ import annotations

import datetime as dt
import functools
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
CONFIG_FILE = REPO / "state/config.json"


def user_words() -> tuple:
    """(the names of `## Current state`, a regex of those of `## Active tasks`, what puts config keys in English, what is wrong).

    The notes and the config can use other words: `vocabulary.json` lists them. If it is missing or written wrong, only the English
    ones count; as with a typo in the config, that doesn't break the close: it is said when blocking.
    """
    try:
        sys.path.insert(0, str(REPO / "scripts"))
        import vocabulary
        for section in ("config", "vault"):
            for word, others in vocabulary.WORDS[section].items():
                if not isinstance(others, list) or not all(isinstance(o, str) and o.strip() for o in others):
                    raise ValueError(f"`{word}` needs a list of words")
        return vocabulary.words("vault", "Current state"), vocabulary.alt("vault", "Active tasks"), vocabulary.canon_keys, ""
    except Exception as ex:
        return ["Current state"], "Active tasks", lambda section, d: d, f"{type(ex).__name__}: {ex}"


CURRENT_STATE, ACTIVE_TASKS, canon_keys, BAD_WORDS = user_words()


def as_written(d: dict, key: str) -> str:
    """What the config calls that key: whoever fixes it has to find it, and two names for the same thing would hide one of them."""
    return next((k for k in d if key in canon_keys("config", {k: 0})), key)


def config() -> tuple[dict, dict, str, str, str]:
    """(this hook's part, the overview's, what is written wrong, where the repos without a note go, what the agents' regex is called).

    A typo doesn't break the close: it is said when blocking.
    """
    try:
        c = json.loads(CONFIG_FILE.read_text(encoding="utf-8-sig"))
    except OSError:
        return {}, {}, "", "vault_up_to_date.no_note", "agents"
    except ValueError as ex:
        return {}, {}, f"it isn't valid JSON ({ex})", "vault_up_to_date.no_note", "agents"
    c = c if isinstance(c, dict) else {}
    name, c = as_written(c, "vault_up_to_date"), canon_keys("config", c)
    own, overview = (c.get(k) or {} for k in ("vault_up_to_date", "overview"))
    wrong = "" if isinstance(own, dict) else f"`{name}` has to be an object"
    own = own if isinstance(own, dict) else {}
    return (canon_keys("config", own), overview if isinstance(overview, dict) else {}, wrong,
            f"{name}.{as_written(own, 'no_note')}", as_written(own, "agents"))


def names(value) -> set[str]:
    """["Repo", "owner/repo"], or a single one without brackets."""
    return {str(r).rstrip("/").split("/")[-1].lower() for r in (value if isinstance(value, list) else [value] if value else [])}


OWN, OVERVIEW, BAD_CONFIG, NO_NOTE_KEY, AGENTS_KEY = config()
VAULT = Path(os.environ.get("VAULT_HOOK_VAULT") or str(OVERVIEW.get("vault") or "~/second-brain")).expanduser()
STATE = Path(os.environ.get("VAULT_HOOK_STATE", Path.home() / ".local/state/vault-up-to-date"))

# Without a project note on purpose: the vault, the planner and whatever the configuration says.
NO_NOTE = {"second-brain", "second-brain-system", "cc-life-planner", *names(OWN.get("no_note"))}
FOLDERS = ("Projects", "Companies", "People", "Meetings", "Notes", "Inbox")
MARGIN = 15 * 60  # the note written a while before the last push already tells it
BETWEEN_WARNINGS = 2 * 60 * 60  # small things (commits, messages) warn at most every two hours; a merge, always
WITH_SOMETHING_RUNNING = 3 * 60 * 60  # with agents or runs in the background the session goes on: small things wait this long; a merge doesn't
OLD = 2 * 86400  # when a session from weeks ago is resumed, what happened then is no longer asked for
DAYS_WITHOUT_NOTE = OWN["days_without_note"] if isinstance(OWN.get("days_without_note"), (int, float)) else 7
READ_MAX = 30_000_000  # first pass over a session that is already long: only the end
SUBAGENTS_MAX = 150_000_000  # per close, all of them together: Claude Code cuts the hook off at 20 seconds

EXTERNAL = "messages or mail from others"
try:
    AGENT = re.compile(str(OWN.get("agents") or r"(?!)"))  # not configured: none
except re.error as ex:
    AGENT, BAD_CONFIG = re.compile(r"(?!)"), f"`{AGENTS_KEY}` isn't a valid regex ({ex})"
MAIL = re.compile(r"mail\.google\.com|outlook\.(office|live|cloud)")
MAIL_MCP = re.compile(r"mcp__.*(?:mail|outlook|microsoft_365).*__(?=.*(?:get|read|search|list))(?=.*(?:thread|message|mail))", re.I)
PR_MCP = re.compile(r"mcp__.+__(create|merge)_pull_request$")
HEREDOC = re.compile(r"<<(-?)[ \t]*(?:'([^'\n]+)'|\"([^\"\n]+)\"|\\?([^\s;&|<>()'\"]+))")
REDIRECTION = re.compile(r"&?[<>]{1,2}[&|]?")
C_QUOTES = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.S)
QUOTED, BARE = re.compile(r'[^"\\$`]+'), re.compile(r"[^\s\\$`\"'()<>;&|#]+")
VARIABLE = re.compile(r"\$(?:(\d|[A-Za-z_]\w*)|\{(\w+)(%/|:-(?:[^{}]|\$\{\w+\})*)?\})")
THIS_REPO = re.compile(r"""(?:\$\(|`)\s*(?:pwd|git(?:\s+-C\s+("[^"]*"|'[^']*'|[^\s"']+))?\s+rev-parse\s+--show-toplevel)\s*(?:2>\s*/dev/null\s*)?[)`]""")
SHELLS = {"sh", "bash", "zsh"}
LEADING = {"do", "then", "else", "elif", "if", "while", "until", "!", "{", "export", "local", "declare", "readonly"}  # and then, a command
WRAPPERS = {"sudo": ("-u", "-g"), "env": ("-u", "-C"), "exec": ("-a",), "timeout": ("-s", "-k", "--signal", "--kill-after"),
            "gtimeout": ("-s", "-k", "--signal", "--kill-after"), "stdbuf": ("-i", "-o", "-e"), "arch": (), "caffeinate": ("-t", "-w"),
            "nice": ("-n",), "xargs": ("-n", "-P", "-I", "-L", "-s", "-a", "-d", "-E", "-J", "-R", "-S"), "time": (), "command": (), "nohup": ()}  # and which of their options take a value
WITH_SEPARATOR = {"op", "doppler", "infisical", "mise"}  # op run -- command
WITH_VALUE = {"-a", "-A", "-b", "-B", "-F", "-H", "-l", "-m", "-p", "-r", "-t", "-T", "--assignee", "--author-email", "--base", "--body",
             "--body-file", "--head", "--label", "--match-head-commit", "--milestone", "--project", "--recover", "--reviewer", "--subject",
             "--template", "--title"}  # of `gh pr create` and `gh pr merge`
QUICK = {"echo", "printf", "true", "git", "gh", "cd", "done", "fi", "}"}  # what ends by itself, after a merge
LIMIT = 5000  # commands walked: from there on a `for` goes round once and a function isn't opened
DID_NOT_RUN = re.compile(r"\s*(?:<tool_use_error>)?(?:The user doesn't want to (?:proceed|take this action)|Claude requested permissions to use|"
                         r"Permission (?:to use|for this) |PreToolUse:\w+ hook error|Cancelled: parallel tool call)")
MERGE_API = re.compile(r"(?:https?://[^/]+/)?/?repos/(?:([^/]+)/)?([^/]+)/pulls/[^/]+/merge$")
CUT = re.compile(r"… \[\+\d+ chars\]$")  # how Claude Code cuts a long command in `background_tasks`
ENTRYPOINT = re.compile(rb'"entrypoint": ?"(sdk)?')  # how it was opened: `claude -p` and the SDK aren't blocked
TEMPORARY = {str(Path(d).resolve()) for d in ("/tmp", tempfile.gettempdir())}  # a test repo is not a project
WORKTREES: dict[str, str] = {}  # the ones the session created: by the time it closes, many are already deleted
RUNNING: list[dict] = []  # `background_tasks` of the event: what is still going in the background
JUST_READ: dict[str, dict] = {}  # the ones read in this pass: when they finished may come a few lines later
WAITING: dict[str, dict] = {}  # merges that haven't happened yet, from any session, by the id of the call that launched them


def seconds(iso: str) -> float:
    try:
        return dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


# --- What the session did -------------------------------------------------------------------------

def commands(s: str) -> list:
    """The simple commands of a shell script, each one as a list of words; "(" and ")" mark a subshell.

    What is in quotes, in a comment or in a heredoc is text and not a command, except what is inside a `$( )`
    and the heredoc that a `bash` reads, which ends up as `bash -c`. Redirections don't appear.
    """
    s = s.replace("\r\n", "\n")
    out, words, p, quoted, target = [], [], None, False, False  # p: the word in progress; target: it is the one of a `>`
    stack, heredocs, absent, i = [], [], set(), 0

    def append_text(text):
        nonlocal p
        p = p or []
        p.append(text)

    def close(command=True):
        nonlocal words, p, target
        if p is not None:
            if not target:
                words.append("".join(p))
            p, target = None, False
        if command:
            target = False
            if words:
                out.append(words)
                words = []

    def enter(kind):
        nonlocal words, p, quoted, target
        if kind == "(":
            close()
        stack.append((kind, i, words, p, quoted, target))
        words, p, quoted, target = [], None, False, False
        out.append("(")

    def leave():
        nonlocal words, p, quoted, target
        close()
        out.append(")")
        kind, start, words, p, quoted, target = stack.pop()
        if kind != "(":
            append_text(s[start:i + 1] if len(stack) < 20 else "$()")  # it stays as written, unresolved

    while i < len(s):
        c = s[i]
        if c == "\\":
            if s[i + 1:i + 2] != "\n":
                append_text(s[i + 1:i + 2])
            i += 1
        elif c == "`":
            leave() if stack and stack[-1][0] == "`" else enter("`")
        elif s.startswith("$(", i):
            enter("$")
            i += 1
        elif c == '"':
            p, quoted = p or [], not quoted
        elif quoted:
            m = QUOTED.match(s, i)
            append_text(m[0] if m else c)
            i = m.end() - 1 if m else i
        elif c == "$" and C_QUOTES.match(s, i):
            m = C_QUOTES.match(s, i)
            append_text(m[1])
            i = m.end() - 1
        elif c == "'":
            end = s.find("'", i + 1)
            end = len(s) if end < 0 else end
            append_text(s[i + 1:end])
            i = end
        elif c == "(":
            enter("(")
        elif c == ")":
            leave() if stack and stack[-1][0] != "`" else close()
        elif c == "#" and p is None:
            end = s.find("\n", i)
            i = (len(s) if end < 0 else end) - 1
        elif c in "<>" or s.startswith("&>", i):
            if p and "".join(p).isdigit():
                p = None  # the 2 of `2>`
            close(False)
            m = HEREDOC.match(s, i)
            if s.startswith("<<<", i):
                i, target = i + 2, True
            elif m:
                heredocs.append((m[1], m[2] or m[3] or m[4], words))
                i = m.end() - 1
            else:
                i, target = REDIRECTION.match(s, i).end() - 1, True
        elif c in ";&|\n":
            close()
            while c == "\n" and heredocs:
                dash, d, owner = heredocs.pop(0)
                end = None if d in absent else re.compile(("^\t*" if dash else "^") + re.escape(d) + "$", re.M).search(s, i + 1)
                if not end:
                    absent.add(d)
                    continue
                if os.path.basename(next((x for x in reversed(owner) if x[:1] != "-"), "")) in SHELLS:
                    owner += ["-c", s[i + 1:end.start()]]
                i = end.end()
        elif c.isspace():
            close(False)
        else:
            m = BARE.match(s, i)
            append_text(m[0] if m else c)
            i = m.end() - 1 if m else i
        i += 1
    while stack:  # something was left open
        leave()
    close()
    return out


def resolve_path(text: str, base: str) -> str:
    t = os.path.expanduser(text)
    return t if os.path.isabs(t) or "$" in t or "`" in t else os.path.normpath(os.path.join(base or "/", t))


def run_git(folder, *args: str) -> str:
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    return subprocess.run(["git", "-c", "log.showSignature=false", "-C", str(folder), *args], capture_output=True, text=True, errors="replace", env=env).stdout


def inside(p: Path, folder: Path) -> bool:
    """By the disk and not by the text: on a Mac the same path can be written in another case, or with its accents encoded another way."""
    try:
        wanted = folder.stat()
    except OSError:
        return False
    for x in (p, *p.parents):
        try:
            if os.path.samestat(x.stat(), wanted):
                return True
        except OSError:
            continue
    return False


def is_temporary(p: Path) -> bool:
    return bool(TEMPORARY & {str(x) for x in p.parents})


@functools.lru_cache(maxsize=None)
def repo_of(folder: str) -> str | None:
    """Name of a folder's repo: that of its `origin` remote, or the folder's if it has none."""
    if "$" in folder or "`" in folder:
        return None
    real = Path(folder).resolve()
    for own, name in ((VAULT, "second-brain"), (REPO, "second-brain-system")):
        if inside(real, own):
            return name  # even if its remote has another name
    if not real.exists():
        return repo_of_deleted(real)
    url = run_git(folder, "remote", "get-url", "origin").strip().rstrip("/")
    if url.startswith(("/", ".", "file:")) and is_temporary(Path(real, re.sub(r"^file:(//)?", "", url)).resolve()):
        return None
    if url:
        return re.sub(r"\.git$", "", re.split(r"[/:]", url)[-1]).lower()
    common = run_git(folder, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()  # from a worktree, the main one's
    if not common:
        return by_name(real)
    root = Path(re.sub(r"/?\.git$", "", common))
    return None if is_temporary(root) else root.name.lower()


def by_name(real: Path) -> str | None:
    """~/code/aurora-wt/login → aurora."""
    m = re.search(r"/code/(\w[^/]*)", str(real))
    return re.sub(r"-wt$", "", m[1]).lower() if m else None


def repo_of_deleted(real: Path) -> str | None:
    """That of a folder that is gone: almost always, a worktree deleted on merging."""
    for p in (real, *real.parents):
        if str(p) in WORKTREES:
            return WORKTREES[str(p)]
    otherwise = by_name(real)
    while not real.parent.exists():
        real = real.parent
    name = real.name
    while "-" in name:  # app-login, next to app
        name = name.rpartition("-")[0]
        if name and (real.parent / name / ".git").exists():
            return repo_of(str(real.parent / name))
    root = run_git(real.parent, "rev-parse", "--show-toplevel").strip()
    if root and Path(root) != Path.home().resolve():  # app/.claude/worktrees/login
        return repo_of(root)
    return otherwise


def repo_of_pr(args: list[str]) -> str | None:
    """The repo a `gh pr create|merge` names: in `-R`, or in the link of the PR. What the title or the body says doesn't count."""
    rest = iter(args)
    for a in rest:
        m = re.match(r"(?:--repo=|-R=?)(.+)", a) or re.match(r"https?://[^/]+/([^/]+/[^/]+)/pull/\d", a)
        if m or a in ("-R", "--repo"):
            repo = re.sub(r"\.git$", "", (m[1] if m else next(rest, "")).rstrip("/"))
            return None if re.match(r"\$(\w+|\{\w+\}|\(.*\))$", repo, re.S) else repo.split("/")[-1].lower()  # R=$(gh repo view …): the one here
        if a in WITH_VALUE:
            next(rest, None)
    return None


def work(command: str, cwd: str, variables: dict | None = None) -> list[tuple[str, str, bool]]:
    """[(repo, what was done, is it a merge)] of a Bash command. Messages read go as the repo `EXTERNAL`.

    It follows the `cd`s, the variables, the `for`s whose list is written out and the functions: what it takes to know which repo it was.
    """
    cmds, done, steps = commands(command), [], 0
    here, before, pushed, functions, in_progress = cwd, cwd, [], {}, set()
    variables = dict(variables or {"HOME": str(Path.home())})

    def value(text):
        def one(m):
            name, default = m[1] or m[2], m[3] or ""
            v = here if name == "PWD" else variables.get(name)
            return (v or value(default[2:])) if default[:2] == ":-" else m[0] if v is None else v.rstrip("/") if default else v
        text = THIS_REPO.sub(lambda m: resolve_path(value(m[1].strip("\"'")), here) if m[1] else here, text)
        text = VARIABLE.sub(one, text)
        return text if len(text) < 4000 else "$"  # A=$A$A many times

    def end_of_block(i, stop, openers, closer):
        """Where the block that command `i` opens ends."""
        depth = 0
        for k in range(i, stop):
            for x in cmds[k] if isinstance(cmds[k], list) else ():
                depth += (x in openers) - (x == closer)
                if x == closer and depth <= 0:
                    return k
                if x not in LEADING:
                    break
        return stop

    def walk(i, stop):
        nonlocal here, before, variables, steps
        stack = []
        while i < stop:
            w, i, steps = cmds[i], i + 1, steps + 1
            if w == "(":
                stack.append((here, before, dict(variables)))
            elif w == ")":
                here, before, variables = stack.pop() if stack else (here, before, variables)
            else:
                i = single(w, i, stop)

    def single(w, i, stop):
        """A simple command. Returns where to go on from: a `for` or a function takes its whole block."""
        nonlocal here, before
        gh_repo = variables.get("GH_REPO", "")
        while w and (w[0] in LEADING or re.match(r"-\w+$", w[0])):  # declare -x R=…
            w = w[1:]
        defines = w[:1] == ["function"] and w[1:] or cmds[i:i + 2] == ["(", ")"] and len(w) == 1 and w
        if defines:
            body = next((k for k in range(i, min(i + 3, stop)) if cmds[k][0] == "{"), None)
            if defines[1:2] == ["{"]:
                body, cmds[i - 1] = i - 1, defines[1:]
            if body is not None:
                end = end_of_block(body, stop, {"{"}, "}")
                functions[defines[0]] = (body, end)
                return end + 1
        while w:
            m = re.match(r"(\w+)=", w[0])
            if m:
                variables[m[1]] = value(w[0][m.end():])
            if m or w[0] in LEADING:
                w = w[1:]
            elif os.path.basename(w[0]) in WRAPPERS:
                with_value, w = WRAPPERS[os.path.basename(w[0])], w[1:]
                while w and re.match(r"-|[\d.]+[smhd]?$", w[0]):
                    w = w[2 if w[0] in with_value else 1:]
            elif w[0] in WITH_SEPARATOR and "--" in w:
                w = w[w.index("--") + 1:]
            else:
                break
        if not w:
            return i
        variables["GH_REPO"], gh_repo = gh_repo, variables.get("GH_REPO", "")  # in front of a command it only holds for that one
        prog, args = os.path.basename(w[0]), w[1:]
        repo_here = repo_of_pr(["-R", gh_repo]) if gh_repo and "$" not in gh_repo else repo_of(here) if prog == "gh" else None
        if prog == "gh" and args[1:2] in (["-R"], ["--repo"]):  # gh pr -R acme/faro merge 3
            args = [args[0], *args[3:4], *args[1:3], *args[4:]]
        only_shows = {"--dry-run", "--help"} & set(args)
        if prog == "for" and args:
            end = end_of_block(i - 1, stop, {"for", "while", "until", "select"}, "done")
            rounds = " ".join(value(a) for a in args[2:]).split() if args[1:2] == ["in"] else []
            if not rounds or re.search(r"[$`*?{]", "".join(rounds)):
                rounds = [""]  # no way to know what it loops over: the body is looked at once, without the variable
            for v in rounds[:30 if steps < LIMIT else 1]:
                variables[args[0]] = v
                if not v:
                    del variables[args[0]]
                walk(i, end)
            return end + 1
        if prog in functions and prog not in in_progress and steps < LIMIT:
            outer = {str(k): variables.get(str(k), "") for k in range(1, 10)}
            variables.update({k: "" for k in outer}, **{str(k): v for k, v in enumerate([value(a) for a in args[:9]], 1)})
            in_progress.add(prog)
            walk(*functions[prog])
            in_progress.discard(prog)
            variables.update(outer)
        elif prog in SHELLS or prog == "eval":
            k = -1 if prog == "eval" else next((k for k, a in enumerate(args) if re.match(r"-\w*c$", a)), len(args))
            if args[k + 1:]:
                done.extend(work(value(" ".join(args)) if prog == "eval" else args[k + 1], here, {**variables, "GH_REPO": gh_repo}))
        elif prog == "unset":
            for a in args:
                variables.pop(a, None)
        elif prog == "popd":
            here = pushed.pop() if pushed else here
        elif prog in ("cd", "pushd"):
            target = next((value(a) for a in args if a != "--" and not re.match(r"-\w", a)), "~")
            if prog == "pushd":
                pushed.append(here)
            before, here = here, before if target == "-" else resolve_path(target, here)
        elif prog == "git":
            where = here
            while args and args[0].startswith("-"):
                if args[0] == "-C" and args[1:]:
                    where = resolve_path(value(args[1]), where)
                args = args[2 if args[0] in ("-C", "-c", "--git-dir", "--work-tree") else 1:]
            if args[:2] == ["worktree", "add"]:
                rest = iter(args[2:])
                new_tree = next((value(a) for a in rest if a[:1] != "-" or a in ("-b", "-B", "--reason") and not next(rest, "")), "$")
                new_tree = resolve_path(new_tree, where)
                if "$" not in new_tree and repo_of(where):
                    WORKTREES[str(Path(new_tree).resolve())] = repo_of(where)
            if args[:1] in (["commit"], ["push"]) and not only_shows and not (args[0] == "push" and "-n" in args):
                done.append((repo_of(where), args[0], False))
        elif prog == "gh" and args[:1] == ["pr"] and args[1:2] in (["merge"], ["create"]) and not only_shows and "--disable-auto" not in args:
            repo = repo_of_pr([args[k] if len(args[k]) > 200 else value(args[k]) for k in range(2, len(args))])
            done.append((None if "$" in (repo or "") else repo or repo_here, f"pr {args[1]}", args[1] == "merge"))
        elif prog == "gh" and args[:1] == ["api"] and re.search(r"(?:-X|--method)[ =]?PUT\b", " ".join(args)):
            m = next((m for m in (MERGE_API.match(value(a)) for a in args[1:] if len(a) < 200) if m), None)
            if m:  # repos/{owner}/{repo}, repos/:owner/:repo and repos/$R are the one here
                done.append((repo_here if not m[1] or m[2][0] in "{:" else None if "$" in m[2] else m[2].lower(), "pr merge", True))
        elif prog == "wacli" and args[:1] == ["messages"] and args[1:2] in (["list"], ["search"]) or \
                any(a.endswith("wa.py") and b in ("read", "listen") for a, b in zip(w, args)):
            done.append((EXTERNAL, "read", False))
        return i

    walk(0, len(cmds))
    return [h for h in done if h[0]]


def writes_vault(name: str, tool_input: dict) -> bool:
    """Does this call write knowledge about a project (not a lesson or a convention)?"""
    if name in ("Edit", "Write", "MultiEdit"):
        p = str(tool_input.get("file_path", ""))
        return any(p.startswith(f"{v}/") and p[len(str(v)) + 1:].split("/")[0] in FOLDERS for v in (VAULT, VAULT.resolve()))
    if re.match(r"mcp__.+__(write_note|patch_note)$", name):  # the server may have another name
        return str(tool_input.get("path", "")).split("/")[0] in FOLDERS
    c = str(tool_input.get("command", "")) if name == "Bash" else ""
    return VAULT.name in c and bool(re.search(r"\bcommit\b", c)) and any(f"{x}/" in c for x in FOLDERS)


def new_state() -> dict:
    return {"session": "", "read": 0, "subagents": {}, "agent": None, "sdk": False, "pending": {}, "vault": 0.0, "commits": [], "warned": 0.0, "worktrees": {}}


def text_of(content) -> str:
    return content if isinstance(content, str) else " ".join(str(b.get("text") or "") for b in content or [] if isinstance(b, dict))


def rejections(line: bytes) -> set[str]:
    """The tool_use that never ran: the user, a permission or a hook rejected them."""
    if b'"is_error":true' not in line.replace(b'": ', b'":'):
        return set()
    content = (load(line).get("message") or {}).get("content")
    return {b.get("tool_use_id") for b in content if isinstance(b, dict) and b.get("is_error")
            and DID_NOT_RUN.match(text_of(b.get("content")))} if isinstance(content, list) else set()


def add(s: dict, d: dict, not_run: frozenset | set = frozenset(), subagent: str = "") -> None:
    """One line of the transcript: updates what the session has pending. One that makes no sense is skipped, and the rest goes on."""
    try:
        _add(s, d, not_run, subagent)
    except Exception as ex:
        print(f"vault-up-to-date: a line left unread: {ex!r}", file=sys.stderr)


def _add(s: dict, d: dict, not_run: frozenset | set, subagent: str) -> None:
    if d.get("isSidechain") and not subagent:
        return
    if d.get("entrypoint") and not subagent:
        s["sdk"] = str(d["entrypoint"]).startswith("sdk")  # the last one: a session can be continued some other way
    if not subagent and s["agent"] is None and d.get("type") == "user" and not d.get("isMeta"):
        t = text_of((d.get("message") or {}).get("content"))
        if t.strip() and not t.lstrip().startswith("<"):
            s["agent"] = bool(AGENT.match(t))
    if d.get("type") != "assistant":
        return
    t = seconds(d.get("timestamp", ""))
    for b in (d.get("message") or {}).get("content") or []:
        if not isinstance(b, dict) or b.get("type") != "tool_use" or b.get("id") in not_run:
            continue
        name, tool_input = b.get("name", ""), b.get("input") or {}
        if writes_vault(name, tool_input):
            s["vault"] = max(s["vault"], t)
        done = work(str(tool_input.get("command") or ""), str(d.get("cwd") or "")) if name in ("Bash", "Monitor") else []
        if name.startswith("mcp__claude-in-chrome__") and MAIL.search(json.dumps(tool_input)) or MAIL_MCP.match(name):
            done.append((EXTERNAL, "read", False))
        pr = PR_MCP.match(name)
        if pr and tool_input.get("repo"):
            done.append((str(tool_input["repo"]).lower(), f"pr {pr[1]}", pr[1] == "merge"))
        s["worktrees"] = {**s["worktrees"], **WORKTREES}
        done = [h for h in done if h[2] or not subagent or h[0] == "second-brain"]
        merges, call, command = [h for h in done if h[2]], str(b.get("id")), str(tool_input.get("command") or "")
        if merges:  # they count when they happen; the rest, now
            tasks = depends_on(command, subagent)
            x = {"done": merges, "t": t}
            if tasks:
                wait_for(call, {**x, "until": until_when(command, t), "tasks": tasks, "session": s["session"], "agent": not is_a_command(tasks)})
                done = [h for h in done if not h[2]]
            else:
                JUST_READ[call] = {**x, "agent": bool(subagent) and not tool_input.get("run_in_background")}
        record(s, t, done)


# --- What is still going in the background --------------------------------------------------------

def is_a_command(tasks: list[str]) -> bool:
    return any(t.get("id") in tasks and t.get("command") for t in RUNNING)


def depends_on(command: str, subagent: str) -> list[str]:
    """The background tasks running this call. If it has in fact finished already, the result comes a few lines later."""
    def matches(c):
        return command.strip() == c or CUT.search(c) and command.strip().startswith(CUT.sub("", c))
    mine = [t["id"] for t in RUNNING if t.get("command") and matches(str(t["command"]).strip())]
    if mine or not subagent:
        return mine
    return [t["id"] for t in RUNNING if t["id"] == subagent] or [t["id"] for t in RUNNING if t.get("type") in ("workflow", "teammate")]


def is_the_merge(w) -> bool:
    return isinstance(w, list) and any(os.path.basename(a) == "gh" for a in w) and any(re.search(r"(^|/)merge$", a) for a in w)


def until_when(command: str, t: float) -> float:
    """`gh pr merge 3 && npm run dev`: it merged long ago, and what follows never ends. If the merge comes last, we wait as long as it takes."""
    for w in reversed(commands(command)):
        if is_the_merge(w):
            return t + 40 * 86400
        if isinstance(w, list) and w[0] not in QUICK:
            break
    return t + WITH_SOMETHING_RUNNING


def wait_for(call: str, x: dict) -> None:
    """It goes to a separate file: after a `/clear`, what is in the background goes on and ends in another session."""
    WAITING[call] = x
    file = STATE / "waiting" / re.sub(r"[^\w.-]", "_", call)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(x))


def load_waiting() -> None:
    WAITING.clear()
    JUST_READ.clear()
    for p in (STATE / "waiting").glob("*"):
        try:
            x = json.loads(p.read_text())
            if {"done", "until", "tasks", "session", "agent"} <= set(x):
                WAITING[p.name] = {**x, "seen": p.stat().st_mtime}
        except (OSError, ValueError, TypeError):
            continue


def since_when(x: dict, end: float) -> float:
    """It happened at some point up to `end`: what the note says from then on tells it; what it said before doesn't. One that a subagent
    ran without waiting for anything is like one of the session's: it keeps the margin."""
    return x["t"] - MARGIN if x["agent"] and end - x.get("t", 0) < 60 else end


def release(s: dict, call: str, t: float, note: float | None = None, happened: bool = True) -> None:
    x = WAITING.pop(call)
    try:
        (STATE / "waiting" / call).unlink()
    except OSError:  # another session already warned about it
        return
    if happened:
        record(s, t, x["done"], t if note is None else note)


def check_finished(s: dict, line: bytes) -> None:
    """A background command ends with a `<task-notification>` that names the call; a subagent's, with its result."""
    notices = re.findall(rb"<tool-use-id>([^<]+)</tool-use-id>", line[:max(line.rfind(b"<status>"), 0)])
    results = re.findall(rb'"tool_use_id": ?"([^"]+)"', line) if b'"tool_use_id"' in line else []
    for k in {*notices, *results}:
        call = k.decode(errors="replace")
        x = WAITING.get(call) or JUST_READ.get(call)
        if not x or k not in notices and not x["agent"]:
            continue
        end = seconds(str(load(line).get("timestamp") or "")) or time.time()
        if call in WAITING:
            release(s, call, end, since_when(x, end), call not in rejections(line))
        else:
            record(s, end, JUST_READ.pop(call)["done"], since_when(x, end))


def release_what_stopped(s: dict) -> None:
    """With no notice that it ended (Claude Code was closed, for example): since the last time it was seen running."""
    still = {t["id"] for t in RUNNING}
    for call, x in list(WAITING.items()):
        if still & set(x["tasks"]) and x["until"] < time.time():
            release(s, call, x["until"] - WITH_SOMETHING_RUNNING)
        elif still & set(x["tasks"]):
            wait_for(call, {**x, "session": s["session"]})
        elif x["session"] == s["session"]:
            release(s, call, x.get("seen") or time.time())


def record(s: dict, t: float, done: list, note: float | None = None) -> None:
    """`note`: since when what the note says counts. If it isn't given, the margin stays."""
    for repo, what, strong in done:
        if (repo, what) == ("second-brain", "commit"):
            s["commits"] = [*s["commits"][-50:], t]
        if repo in NO_NOTE:
            continue
        p = s["pending"].setdefault(repo, {"since": t, "t": t, "what": [], "strong": False})
        p["note"] = max(p.get("note", p["t"] - MARGIN), t - MARGIN if note is None else note)
        p["since"], p["t"], p["strong"] = min(p["since"], t), max(p["t"], t), p["strong"] or strong  # subagents don't come in order
        if what not in p["what"]:
            p["what"].append(what)


# --- What the vault knows -------------------------------------------------------------------------

def notes_by_repo() -> dict[str, list[str]]:
    """The project or deliverable notes that name each repo in their frontmatter (`repos:` or `repo:`)."""
    notes_map: dict[str, list[str]] = {}
    for p in sorted(p for p in (VAULT / "Projects").rglob("*.md") if p.is_file()):
        try:
            with open(p, encoding="utf-8-sig", errors="replace") as f:
                head = f.read(4000)
        except OSError:  # a note that can't be read doesn't switch off the rest
            continue
        if not head.startswith("---"):
            continue
        fm = head.split("\n---", 1)[0]
        if not re.search(r"^type:\s*[\"']?(project|deliverable|entregable)\b", fm, re.M):
            continue
        for value in re.findall(r"^repos?:[ \t]*(.*(?:\n[ \t]*- .+)*)", fm, re.M):
            whole = [x for c in re.findall(r"\"([^\"\n]+)\"|'([^'\n]+)'", value) for x in c if x]  # with spaces, in quotes
            for r in [*whole, *re.findall(r"[\w./~-]*\w", value)]:
                rel = str(p.relative_to(VAULT))
                notes = notes_map.setdefault(re.sub(r"\.git$", "", os.path.basename(r)).lower(), [])
                if rel not in notes:
                    notes.append(rel)
    return notes_map


def without_tasks(text: str) -> str:
    """The note without `## Active tasks`, which the planner regenerates and doesn't count as state."""
    return re.sub(rf"^## {ACTIVE_TASKS}\b.*?(?=^## |\Z)", "", text, flags=re.S | re.M).strip()


def git(*args: str) -> str:
    return run_git(VAULT, *args)


def changed(note: str, since: float, until: float | None = None) -> bool:
    """Did what the note says change after `since`?"""
    def says(commit):
        return without_tasks(git("show", f"{commit}:./{note}"))  # with ./ the vault can be a folder of another repo
    p = VAULT / note
    if until is None and p.exists() and p.stat().st_mtime > since and without_tasks(p.read_text(errors="replace")) != says("HEAD"):
        return True
    limits = [f"--since={int(since)}"] + ([f"--until={int(until)}"] if until else [])
    commits = git("log", *limits, "--format=%H", "--", note).split()
    return bool(commits) and says(commits[0]) != says(f"{commits[-1]}^")


def wrote_it_down(s: dict, since: float) -> bool:
    """Did this session write something in the vault about a project, a person…? What it did through Bash shows in its commits."""
    return s["vault"] >= since or any(git("log", f"--since={int(t) - 5}", f"--until={int(t) + 600}", "--format=%h", "--", *FOLDERS)
                                     for t in s["commits"] if t >= since)


def missing(s: dict, now: float, notes_map: dict[str, list[str]], until: float | None = None, warned_at=lambda repo: 0.0) -> list[dict]:
    """What is pending and the vault doesn't have. Takes out of `s` what is already there, what is too old and a repo with no note that
    was already warned about."""
    items = []
    for repo, p in list(s["pending"].items()):
        elapsed = now - (warned_at(repo) if repo != EXTERNAL and not notes_map.get(repo) else 0)
        if p["t"] < now - OLD or elapsed < DAYS_WITHOUT_NOTE * 86400:
            del s["pending"][repo]
            continue
        notes = notes_map.get(repo, [])
        note = p.get("note", p["t"] - MARGIN)  # the previous version didn't save it
        up_to_date = any(changed(n, note, until) for n in notes) if notes else wrote_it_down(s, note)
        if up_to_date:
            del s["pending"][repo]
        else:
            items.append({"repo": repo, "notes": notes, **p})
    if not any(x["strong"] for x in items) and now - s["warned"] < BETWEEN_WARNINGS:
        return []
    return items


def headings(items: list[dict]) -> list[str]:
    """What their notes call the section to update: `## Current state`, or its name in the user's language. If none has it, every name."""
    found = []
    for n in dict.fromkeys(n for x in items for n in x["notes"][:3]):
        try:
            text = (VAULT / n).read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        found += [h for h in CURRENT_STATE if h not in found and re.search(rf"^## {re.escape(h)}\b", text, re.M)]
    return found or CURRENT_STATE


def message(items: list[dict]) -> str:
    parts = []
    for x in items:
        what = ", ".join(x["what"])
        if x["repo"] == EXTERNAL:
            parts.append(f"- {what} {EXTERNAL}: whatever they change goes in the note of the project, the person or the company.")
        elif x["notes"]:
            parts.append(f"- {x['repo']} ({what}): {' or '.join(str(VAULT / n) for n in x['notes'][:3])}")
        else:
            parts.append(f"- {x['repo']} ({what}): no note names it in `repos:`. Find the project's and add it there. "
                         f"If it is a repo that has no note, tell the user: it is excluded in `{NO_NOTE_KEY}` of {CONFIG_FILE}.")
    if BAD_CONFIG:
        parts.append(f"- Besides, {CONFIG_FILE} is written wrong and I'm not using it: {BAD_CONFIG}.")
    if BAD_WORDS:
        parts.append(f"- Besides, {REPO / 'vocabulary.json'} can't be used and I'm only reading the English words: {BAD_WORDS}.")
    return ("The vault doesn't have the latest from this session:\n" + "\n".join(parts) +
            f"\nBefore closing, open the note and update {' or '.join(f'`## {h}`' for h in headings(items))} (what changed, why, what comes "
            "next), with a commit and a push. Test: a new session that reads only that note knows where we are. If none of this changes the "
            "state of a project, don't write anything. The user has already read your previous message: don't repeat it or ask them "
            "anything; close with one line, in the language they write in, that says what you wrote down, or that there was nothing to "
            "write down.")


# --- Entry points ---------------------------------------------------------------------------------

def read_new(transcript: Path, s: dict) -> None:
    size = transcript.stat().st_size
    if s["read"] > size:
        s["read"] = 0
    with open(transcript, "rb") as f:
        f.seek(max(s["read"], size - READ_MAX))
        not_run = {i for line in f for i in rejections(line)}
        f.seek(0)
        if s["read"] == 0 and size > READ_MAX:
            for _ in range(200):  # who opened it: the user or another agent
                line = f.readline()
                if s["agent"] is not None or not line:
                    break
                add(s, load(line))
            f.seek(size - READ_MAX)
            s["read"] = size - READ_MAX + len(f.readline())
        else:
            f.seek(s["read"])
        for line in f:
            if not line.endswith(b"\n"):
                break  # half written: it is read next time
            s["read"] += len(line)
            if WAITING or JUST_READ:
                check_finished(s, line)
            how = ENTRYPOINT.search(line)
            if s["agent"] is None or b'"tool_use"' in line or how and bool(how[1]) != s["sdk"]:
                add(s, load(line), not_run)


def read_subagents(transcript: Path, s: dict) -> None:
    """Each subagent writes to a separate file. From there, the merges count, and what it wrote in the vault."""
    files = []
    for p in (transcript.with_suffix("") / "subagents").rglob("agent-*.jsonl"):
        try:
            files.append((p.stat().st_mtime, p.stat().st_size, p))
        except OSError:
            continue
    left, keys = SUBAGENTS_MAX, (b"merge", b"worktree", VAULT.name.encode(), VAULT.resolve().name.encode())
    for mtime, size, p in sorted(files, reverse=True):
        start = s["subagents"].get(p.name, 0)
        start = max(0 if start > size else start, size - READ_MAX)
        if mtime < time.time() - OLD or left <= 0:
            break  # what didn't fit is read at the next close
        if start == size:
            continue
        with open(p, "rb") as f:
            f.seek(start)
            data = f.read(size - start)
        data = data[:data.rfind(b"\n") + 1]  # the last line may be half written
        left -= len(data)
        lines = data.splitlines(True)
        not_run = {i for line in lines for i in rejections(line)}
        for line in lines:
            if WAITING or JUST_READ:
                check_finished(s, line)
            if b'"tool_use"' in line and any(x in line for x in keys):
                add(s, load(line), not_run, p.stem[len("agent-"):])
        s["subagents"][p.name] = start + len(data)


def writer(transcript: Path) -> str:
    """Who wrote it last. The `session_id` of a line is that of the first session in that terminal: `/clear` doesn't change it."""
    with open(transcript, "rb") as f:
        f.seek(max(0, transcript.stat().st_size - 2_000_000))
        for line in reversed(f.readlines()):
            who = load(line).get("session_id") if b'"session_id"' in line else None
            if who:
                return str(who)
    return transcript.stem


def previous_session(transcript: Path, later: tuple) -> Path | None:
    """The session before a `/clear`: of the ones the same terminal wrote, the last."""
    this, others = writer(transcript), []
    if this == transcript.stem:
        return None
    for p in transcript.parent.parent.glob("*/*.jsonl"):
        try:
            mtime = p.stat().st_mtime
        except OSError:
            continue
        if mtime > time.time() - OLD and p not in (transcript, *later):
            others.append((mtime, p))
    return next((p for _, p in sorted(others, reverse=True) if writer(p) == this), None)


def read(transcript: Path, later: tuple = ()) -> dict:
    """What is known about the session, up to date. After a `/clear` it starts with what the other one never got to warn about: that one
    won't close any more."""
    s = saved(STATE / f"{transcript.stem}.json")
    old_one = None if s["read"] else previous_session(transcript, later)
    if old_one:
        a = read(old_one, (*later, transcript))
        if not (a["agent"] or a["sdk"]):
            s.update({k: a[k] for k in ("pending", "vault", "commits", "warned", "worktrees")})
    s["session"] = transcript.stem
    WORKTREES.update(s["worktrees"])
    read_new(transcript, s)
    read_subagents(transcript, s)
    return s


def load(line: bytes) -> dict:
    try:
        d = json.loads(line)
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


# The names in the state of the Spanish version, `vault-al-dia.py`. They are the script's own, not the user's: so they aren't in the vocabulary.
SPANISH_STATE = {"espera": "waiting", "avisado": "warned", "sin-nota": "no-note", "sesion": "session", "leido": "read", "subagentes": "subagents",
                 "agente": "agent", "pend": "pending", "aviso": "warned", "desde": "since", "que": "what", "fuerte": "strong", "nota": "note",
                 "hechos": "done", "hasta": "until", "tareas": "tasks", "visto": "seen", "leídos": "read", "mensajes o mails de otros": EXTERNAL}


def carry_over() -> None:
    """The first time, what the Spanish version left in its folder, translated: without it, every open session would be warned again."""
    old = STATE.with_name("vault-al-dia")
    if STATE.exists() or not old.is_dir():
        return

    def english(x):
        if isinstance(x, dict):
            return {english(k): english(v) for k, v in x.items()}
        return [english(y) for y in x] if isinstance(x, list) else SPANISH_STATE.get(x, x) if isinstance(x, str) else x

    try:
        with tempfile.TemporaryDirectory(dir=STATE.parent) as d:  # all of it or nothing: another session may be closing
            for p in [p for p in old.rglob("*") if p.is_file()]:
                try:
                    text = p.read_text()
                    text = json.dumps(english(json.loads(text)), ensure_ascii=False) if text else ""
                except ValueError:  # half written: that one stays behind
                    continue
                new = Path(d, "state", *map(english, p.relative_to(old).parts))
                new = new.with_name(new.name.replace("mensajes_o_mails_de_otros", EXTERNAL.replace(" ", "_")))
                new.parent.mkdir(parents=True, exist_ok=True)
                new.write_text(text)
                os.utime(new, (p.stat().st_mtime,) * 2)  # the date of a file is that of the warning
            Path(d, "state").rename(STATE)
    except OSError as ex:  # then it starts from scratch
        print(f"vault-up-to-date: the previous state couldn't be read: {ex!r}", file=sys.stderr)


def saved(file: Path) -> dict:
    """What was known about the session. If it makes no sense, we start from scratch."""
    try:
        s = {**new_state(), **json.loads(file.read_text())}
        return s if all({"since", "t", "what", "strong"} <= set(p) for p in s["pending"].values()) else new_state()
    except (OSError, ValueError, TypeError, AttributeError):
        return new_state()


def hook() -> int:
    event = json.load(sys.stdin)
    transcript = Path(event.get("transcript_path") or "")
    if not transcript.is_file() or not (VAULT / "Projects").is_dir():
        return 0
    RUNNING[:] = [{**t, "id": str(t.get("id"))} for t in event.get("background_tasks") or []
                  if t.get("status") not in ("completed", "failed", "killed", "stopped", "cancelled", "canceled")]
    carry_over()
    load_waiting()
    s = read(transcript)
    release_what_stopped(s)

    def mark(repo, kind="no-note"):  # an empty file for each thing already warned about: its date is that of the warning
        return STATE / kind / re.sub(r"[^\w.-]", "_", repo)

    def this_time(x):  # a forked session copies the transcript: the same thing, at the same time, was already warned about in the other
        return mark(f"{x['repo']}-{int(x['t'] * 1000)}", "warned")

    items = []
    old = min((p["since"] for p in s["pending"].values()), default=time.time()) < time.time() - WITH_SOMETHING_RUNNING
    merge = any(p["strong"] for p in s["pending"].values())
    if not (s["agent"] or s["sdk"]) and s["pending"] and not event.get("stop_hook_active") and (old or merge or not RUNNING):
        items = missing(s, time.time(), notes_by_repo(), warned_at=lambda r: mark(r).stat().st_mtime if mark(r).exists() else 0.0)
        for x in [x for x in items if this_time(x).exists()]:
            items.remove(x)
            del s["pending"][x["repo"]]
    if items:
        s["warned"], s["pending"] = time.time(), {}
    STATE.mkdir(parents=True, exist_ok=True)
    for x in items:
        for f in [this_time(x)] + ([mark(x["repo"])] if not x["notes"] and x["repo"] != EXTERNAL else []):
            f.parent.mkdir(exist_ok=True)
            f.touch()
    for f in (*STATE.glob("*.json"), *STATE.glob("warned/*"), *STATE.glob("waiting/*")):  # Claude Code deletes sessions after 30 days
        try:
            if time.time() - f.stat().st_mtime > 40 * 86400:
                f.unlink()
        except OSError:  # another session closing at the same time already deleted it
            continue
    file = STATE / f"{transcript.stem}.json"
    tmp = file.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(s, ensure_ascii=False))
    tmp.replace(file)
    if items:
        print(json.dumps({"decision": "block", "reason": message(items)}, ensure_ascii=False))
    return 0


def simulate(paths: list[str]) -> int:
    notes_map = notes_by_repo()
    for r in paths:
        s, closes, blocks = new_state(), 0, []
        with open(r, "rb") as f:
            not_run = {i for line in f for i in rejections(line)}
            f.seek(0)
            for line in f:
                if b'"tool_use"' not in line and b"stop_hook_summary" not in line and s["agent"] is not None:
                    continue
                d = load(line)
                add(s, d, not_run)
                if d.get("subtype") != "stop_hook_summary":
                    continue
                closes += 1
                t = seconds(d.get("timestamp", ""))
                if s["agent"] or s["sdk"] or not s["pending"]:
                    continue
                items = missing(s, t, notes_map, until=t)
                if items:
                    s["warned"], s["pending"] = t, {}
                    blocks.append((t, items))
        print(f"{Path(r).stem[:8]} {'agent' if s['agent'] else 'user'} closes={closes} blocks={len(blocks)}")
        for t, items in blocks:
            print("   ", dt.datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M"),
                  " | ".join(f"{x['repo']}: {','.join(x['what'])}{' (no note)' if not x['notes'] else ''}" for x in items))
    return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["simulate"]:
        return simulate(argv[1:])
    if argv not in ([], ["hook"]):  # without this it would sit waiting for an event that isn't coming
        print("usage: vault-up-to-date.py hook | simulate <session.jsonl>…", file=sys.stderr)
        return 64
    os.umask(0o077)  # like the transcripts: only their owner reads them
    try:
        return hook()
    except Exception as ex:  # a hook never breaks the close of a session
        print(f"vault-up-to-date: {ex!r}", file=sys.stderr)
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
