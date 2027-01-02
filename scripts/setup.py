#!/usr/bin/env python3
"""What is installed of the system, what is missing, and the parts that set themselves up.

    python3 scripts/setup.py             what is there and what is missing; it only looks
    python3 scripts/setup.py vault       builds the vault in ~/second-brain; what already exists is left alone
    python3 scripts/setup.py agent       connects Claude Code to the vault, for every folder
    ... --dry-run                        says what it would do, without writing anything

`agent` touches five things in Claude Code's configuration, and each one can be skipped with `--skip <which>`: `skills` (five links to
this repo), `hooks` (two entries in settings.json, with a copy first), `mail` (in that same file, the rules that keep the Gmail
connector from sending or deleting), `mcp` (the server that reads and writes the vault) and `claude-md` (a section at the end of CLAUDE.md, with a copy first). Full guide: docs/setup.en.md. Stdlib only.
"""
import argparse
import json
import os
import plistlib
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
from vocabulary import WORDS  # noqa: E402

HOME = Path.home()
VAULT = HOME / "second-brain"
CLAUDE = Path(os.environ.get("CLAUDE_CONFIG_DIR") or HOME / ".claude").expanduser()
CLAUDE_JSON = (CLAUDE if os.environ.get("CLAUDE_CONFIG_DIR") else HOME) / ".claude.json"
AGENTS = (CLAUDE, *(HOME / x for x in (".codex", ".gemini", ".agents")))  # the folders with skills
MAC = sys.platform == "darwin"

SKILLS = ("intake", "overview", "second-brain", "yogurt-os", "transcribe-audio")
PLUGINS = {"dataview": "Dataview", "templater-obsidian": "Templater", "obsidian-tasks-plugin": "Tasks", "obsidian-git": "Git"}
FOLDERS = ("People", "Companies", "Projects", "Meetings", "Notes", "Inbox", "Archive", "Library/Models", "Library/Papers",
           "Library/Datasets", "Library/Concepts", "Brain/Decisions", "Brain/Stack", "_meta/Attachments")
SECRETS = (".env", ".env.*", "**/.obsidian/plugins/*/data.json", "**/.claude/settings.local.json")  # what usually holds one, in any folder
MARK = "<!-- second-brain-system -->"
# The asterisk in "Gmail*" is for the other accounts: each one arrives as one more connector, "Gmail" and a few letters. A filter keeps hiding mail after the session.
# "sensitive" is apply_sensitive_*_label, which only sets trash or spam. label_* doesn't rule those two out, and it also labels what
# reaches the thread later; update_message_labels is left for labelling. update_label and update_draft change what the user already had.
MAIL = tuple(f"mcp__claude_ai_Gmail*__{x}" for x in ("*send*", "*reply*", "*forward*", "*create_filter*", "*delete*", "*trash*", "*spam*", "*sensitive*", "label_*", "update_label", "update_draft"))
MCP = ("npx", "-y", "@bitbonsai/mcpvault@latest")

FIRST_COMMIT = tuple(("git", "-C", str(VAULT), *a) for a in (("init",), ("symbolic-ref", "HEAD", "refs/heads/main"), ("add", "-A", "."), ("commit", "-m", "Initial vault")))

YES, NO, OPTIONAL, INFO = "✓", "✗", "–", "?"


# --- Looking ----------------------------------------------------------------------------------------

def run(*cmd, timeout=20):
    """(it went well, stdout). A program that isn't there, or that hangs, is a 'no'."""
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")}
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout, env=env, stdin=subprocess.DEVNULL)
        return r.returncode == 0, r.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return False, ""


def read_json(path):
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def problem(path):
    """What is wrong with a file that should hold a JSON object. Nothing, if it's empty or it isn't there."""
    try:
        text = path.read_text(encoding="utf-8")
        return None if not text.strip() or isinstance(json.loads(text), dict) else "has to be a JSON object, between { and }"
    except FileNotFoundError:
        return None
    except OSError:
        return "can't be read"
    except ValueError:
        return "isn't valid JSON: it takes no comments and no trailing commas"


def present(path):
    """Also if it is a broken link: it's the user's and it isn't overwritten."""
    return path.exists() or path.is_symlink()


def read_plist(path):
    try:
        d = plistlib.loads(path.read_bytes())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError, plistlib.InvalidFileException):
        return {}


def broken(link):
    return link.is_symlink() and not link.exists()


def no_skill(link):
    """A link that leads to no skill. The folder of a renamed one can survive with a `__pycache__` in it."""
    return link.is_symlink() and not os.path.exists(link / "SKILL.md")


def real_file(file):
    """The file a link leads to: that one is written and the link stays."""
    try:
        real = file.resolve()
    except RuntimeError as e:
        raise OSError(e)
    if real.is_symlink():
        raise OSError(f"{file} is a link that goes in circles")
    return real


def old_names(name):
    """What something of this repo was called before: whoever installed it back then still has it under that name."""
    return WORDS["setup"].get(name, [])


def brew(formula):
    return f"brew install {formula}" if MAC else "with your system's package manager"


def claude():
    """How to call it: its installer leaves it in ~/.local/bin, where the terminal of a new Mac doesn't look."""
    loose = HOME / ".local/bin/claude"
    return "claude" if shutil.which("claude") else str(loose) if loose.exists() else None


def old_claude():
    """Before 2.1.166 the rules with an asterisk are ignored without a warning. If the version isn't known, it isn't an 'old' one."""
    version = re.match(r"(\d+)\.(\d+)\.(\d+)", run(claude() or "claude", "--version")[1])
    return bool(version) and tuple(map(int, version.groups())) < (2, 1, 166)


def add_to_path():
    profile = {"zsh": "~/.zshrc", "bash": "~/.bash_profile" if MAC else "~/.bashrc"}.get(Path(os.environ.get("SHELL", "")).name)
    return "run this and open another terminal: " + f"""echo 'export PATH="$HOME/.local/bin:$PATH"' >> {profile}""" if profile else \
        "add ~/.local/bin to the PATH"


def identity():
    """Without it git signs with a made-up email, or doesn't commit. Checked from the vault: this repo may have another one."""
    where = str(VAULT if VAULT.is_dir() else HOME)
    return all(run("git", "-C", where, "config", "--get", c)[1] for c in ("user.name", "user.email"))


def basics():
    def version(cmd, minimum):
        parts = [int(n) for n in re.findall(r"\d+", run(cmd, "--version")[1])[:2]]
        return parts >= minimum if parts else False

    has_git = run("git", "--version")[0]
    yield (YES if has_git and identity() else NO, "git, with your name and your email",
           'git config --global user.name "Your name" && git config --global user.email "you@example.com"' if has_git else
           "xcode-select --install" if MAC else brew("git"))
    yield YES if version("node", [18]) else NO, "Node 18 or later", brew("node")
    yield YES if sys.version_info >= (3, 9) else NO, "Python 3.9 or later", brew("python")
    yield (YES if claude() == "claude" else NO, "Claude Code",
           f"it's there, but the terminal doesn't find it; {add_to_path()}" if claude() else "curl -fsSL https://claude.ai/install.sh | bash")
    has_gh = shutil.which("gh")
    yield (YES if has_gh and run("gh", "auth", "status")[0] else OPTIONAL, "gh, with your GitHub account",
           "gh auth login" if has_gh else f"{brew('gh')} && gh auth login" if MAC else f"{brew('gh')}, and then gh auth login")


def not_ignored(*lines):
    """Which of those lines aren't in the vault's .gitignore. One that covers all of `.obsidian` is enough, if it leaves nothing out."""
    try:
        there = {x.strip() for x in (VAULT / ".gitignore").read_text(encoding="utf-8", errors="replace").splitlines()}
    except OSError:
        there = set()
    covered = there & {".obsidian", ".obsidian/"} and not any(x[0] == "!" and ("obsidian" in x or "plugins" in x) for x in there if x)
    return [c for c in lines if not {c, c.lstrip("/")} & there and not (".obsidian/" in c and covered)]


def secrets_going_in(has_commits):
    """What usually holds secrets and would enter the history, according to the .gitignore. Without a history it looks with a borrowed, empty one."""
    def look(*g):
        return run("git", "-C", str(VAULT), *g, "-c", "core.quotepath=off", "ls-files", "--others", "--exclude-standard", "--", *for_git(SECRETS))[1].splitlines()
    if has_commits:
        secrets = look()
    else:
        try:
            with tempfile.TemporaryDirectory() as borrowed:
                run("git", "init", "-q", "--bare", borrowed)
                secrets = look(f"--git-dir={borrowed}", f"--work-tree={VAULT}")
        except OSError as e:
            return INFO, "couldn't check whether any secrets are about to enter the history", f"{e}"
    if secrets and not_ignored(*SECRETS):
        return NO, f"files that usually hold secrets, about to enter the history ({len(secrets)})", "to leave them out: python3 scripts/setup.py vault"
    return secrets and (INFO, f"about to enter the history, because your .gitignore lets them through: {name_some(secrets)}",
                        "look at them before you save what's new: they usually hold secrets")


def already_in_git(secrets):
    return (INFO, f"something that usually holds secrets changed and is already in git: {name_some(secrets)}",
            f"look at it before you save what's new. If any of it is a secret: {shlex.join(('git', '-C', str(VAULT), 'rm', '--cached', '-f', '--', *secrets))} && python3 scripts/setup.py vault")


def name_some(files):
    return ", ".join(files[:5]) + ("…" if files[5:] else "")


def for_git(lines):
    """The same lines, the way a git command asks for them: the vault can be a folder of the repo. An example `.env` holds no secrets."""
    return [f":(glob)**/{c}" for c in lines] + [f":(exclude,glob)**/.env.{c}" for c in ("example", "sample", "template")]


def git_folder(folder):
    """Where a folder keeps its history: a worktree has the one of the main checkout."""
    there = run("git", "-C", str(folder), "rev-parse", "--git-common-dir")[1]
    return Path(folder) / there if there else None


def same(a, b):
    """The same folder, even if it is written with another capital letter or with the accent encoded another way."""
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def vault_git():
    """(git can read it, the root of the repo that keeps it, whether it has saved anything yet). An outer repo that ignores it doesn't keep it."""
    g = ("git", "-C", str(VAULT))
    root = run(*g, "rev-parse", "--show-toplevel")[1]
    works = run("git", "--version")[0] and bool(root or not present(VAULT / ".git"))
    saved = bool(root and run(*g, "log", "-1", "--format=%h", "--", ".")[1])
    if root and not saved and not same(root, VAULT):
        if same(root, HOME) or run("git", "-C", root, "check-ignore", "-q", str(VAULT.resolve() / "_meta/taxonomy.md"))[0]:
            root = ""
    return works, root, saved


CANT_READ = "git can't read the vault", f"to see why: {shlex.join(('git', '-C', str(VAULT), 'status'))}"


def vault():
    if not (VAULT / "_meta/taxonomy.md").exists():
        yield NO, f"the vault, in {VAULT}", "python3 scripts/setup.py vault"
        return
    yield YES, f"the vault, in {VAULT}", ""
    works, root, saved = vault_git()
    if not works:
        yield (NO, *CANT_READ)
    elif not saved and (not root or same(root, VAULT)):
        added = run("git", "-C", str(VAULT), "-c", "core.quotepath=off", "ls-files", "--", *for_git(SECRETS))[1].splitlines() if root else []
        if added:  # with a `git add`, not committed yet
            yield already_in_git(added)
        secrets = secrets_going_in(False)
        if secrets:
            yield secrets
        if not secrets or secrets[0] == INFO:
            yield NO, "the vault's git history", " && ".join(shlex.join(c) for c in FIRST_COMMIT)
    else:
        g = ("git", "-C", str(VAULT))

        def with_secrets(*which):
            """What usually holds secrets in those commits, to say so. It looks at the whole repo, which is what a push uploads."""
            could, output = run("git", "-C", root, "-c", "core.quotepath=off", "log", *which, "--full-history", "--diff-filter=d", "--format=", "--name-only", "--", *for_git(SECRETS), timeout=90)
            old = sorted(set(output.splitlines()))
            return f"there are files that usually hold secrets: {name_some(old)}" if old else "" if could else "there was too much to check for secrets"
        remote = re.sub(r"//[^/@]*@", "//", run(*g, "remote", "get-url", "origin")[1])  # it may carry a token
        on_github = not remote.startswith(("/", "file:")) and re.search(r"github[^/:]*[/:]+([^/]+/[^/]+?)(?:\.git)?/*$", remote, re.I)  # also with an ssh alias
        sees = run("gh", "repo", "view", on_github[1], "--json", "visibility", "--jq", ".visibility")[1] if on_github else \
            "LOCAL" if remote.startswith(("/", "file:")) else ""
        if sees == "PUBLIC":
            yield NO, "the vault is PUBLIC on GitHub: anyone can read it", "make it private in the repo's Settings → Danger Zone"
        elif sees:
            yield YES, "copy of the vault" + (" on GitHub" if on_github else ""), ""
        elif remote:
            yield INFO, "copy of the vault", f"couldn't see whether it's private: check at {remote}"
        elif not same(root, VAULT):
            yield OPTIONAL, "copy of the vault on GitHub", f"it's a folder of another repo, {root}: the copy is that repo's"
        else:
            old = with_secrets("--all")
            if old:
                yield (INFO, f"in the vault's history {old}",
                       "look at it before you create the copy, which uploads the whole history. If any of it is a secret, ask the agent to take it out of there")
            yield (OPTIONAL, "copy of the vault on GitHub",
                   shlex.join(("gh", "repo", "create", "second-brain", "--private", "--source", str(VAULT), "--remote", "origin", "--push")))
        changes = len(run(*g, "status", "--porcelain", ".")[1].splitlines())  # the dot: it can be a folder of another repo
        touched = run(*g, "-c", "core.quotepath=off", "diff", "--relative", "--name-only", "--diff-filter=d", "HEAD", "--", *for_git(SECRETS))[1].splitlines()
        if touched:
            yield already_in_git(touched)
        secrets = secrets_going_in(True)
        if secrets:
            yield secrets
        if secrets and secrets[0] == NO:
            pass
        elif changes and sees == "PUBLIC":
            yield INFO, f"the vault has changes that aren't saved in git ({changes})", "save them once the repo is private"
        elif changes:
            yield NO, f"save what's new in the vault in git ({changes})", f"{shlex.join((*g, 'add', '-A', '.'))} && {shlex.join((*g, 'commit', '-m', 'My vault'))}"
        others = sorted({p.parent.name for n in ("*/.git", "*/*/.git") for p in VAULT.resolve().glob(n)
                         if not (p.parent.is_symlink() or p.parent.parent.is_symlink())})
        if others and not (VAULT / ".gitmodules").exists():
            yield INFO, f"there's another repo inside the vault: {', '.join(others)}", "the vault's history doesn't keep what's in it"
        if remote and run(*g, "log", "--format=%h", "HEAD", "--not", "--remotes")[1]:
            old = with_secrets("HEAD", "--not", "--remotes")
            if sees in ("PUBLIC", ""):  # there's no way back from uploading it
                yield INFO, "there are vault commits that aren't uploaded", "don't upload them until you know the copy is private"
            elif old:
                yield (NO, f"in the vault commits that aren't uploaded {old}",
                       "look at it before you upload them. If any of it is a secret, ask the agent to take it out of those commits")
            else:
                yield NO, "upload the vault's latest commits to the copy", shlex.join((*g, "push", "-u", "origin", "HEAD"))
    if broken(VAULT / "life-planner"):
        yield NO, "the planner inside the vault", "python3 scripts/setup.py vault"
    obsidian = Path("/Applications/Obsidian.app").exists() or shutil.which("obsidian")
    yield YES if obsidian else OPTIONAL if MAC else INFO, "Obsidian, to see it", brew("--cask obsidian") if MAC else "https://obsidian.md"
    missing = [n for i, n in PLUGINS.items() if not (VAULT / ".obsidian/plugins" / i / "manifest.json").exists()]
    yield (YES if not missing else OPTIONAL, "Obsidian plugins",
           f"missing {', '.join(missing)}: Settings → Community plugins → Browse")


def split(command):
    """The words of a command. Another hook's can be anything: if it can't be parsed, none."""
    try:
        return shlex.split(command) if isinstance(command, str) else []
    except ValueError:
        return []


def runs(command, script):
    """Does a hook's command run this script? Through another path it counts too, and from another copy of the repo: two would remind twice."""
    paths = [Path(q).expanduser() for p in split(command) if p.endswith(".py") for q in (p, os.path.expandvars(p))]
    return any(r.exists() and (r.resolve() == script.resolve() or r.name in (script.name, *old_names(script.name))) for r in paths)


def hooks():
    """The two hooks: (event, matcher, script, argument)."""
    return (("Stop", None, REPO / "scripts/vault-up-to-date.py", "hook"),
            ("PostToolUse", "Edit|Write|MultiEdit|mcp__second-brain__(write|patch)_note", VAULT / "_meta/scripts/check_conventions.py", "--hook"))


def entries(settings, event):
    """The hooks of an event. What doesn't have the expected shape is skipped: it's someone else's."""
    every = settings.get("hooks")
    groups = every.get(event) if isinstance(every, dict) else None
    lists = [g.get("hooks") for g in groups if isinstance(g, dict)] if isinstance(groups, list) else []
    return [h for x in lists if isinstance(x, list) for h in x if isinstance(h, dict)]


def hook_installed(settings, event, script):
    return any(runs(h.get("command", ""), script) for h in entries(settings, event))


def moved_hook(settings, event, script):
    """One that runs this script from a folder, or under a name, that no longer exists: the one `agent` left, or one by hand that does nothing else.
    The second one gives an error at every close."""
    around = {"[", "-f", "]", "&&", "||", "command", "-v", ">/dev/null", "exit", "0;", "exec", "/usr/bin/env", "-u", "hook", "--hook"}
    for h in entries(settings, event):
        p = split(h.get("command"))
        gone = gone_script(p, script)
        if gone and all(x in around or x == gone or re.fullmatch(r"python[\d.]*", Path(x).name) for x in p):
            return h
    return None


def gone_script(words, script):
    """The path in a hook's command that led to this script and no longer does. A relative one, or one inside each project, is someone else's."""
    for x in words:
        path = Path(os.path.expandvars(x)).expanduser()
        if path.name in (script.name, *old_names(script.name)) and path.is_absolute() and "CLAUDE_PROJECT_DIR" not in x and not os.path.exists(path):
            return x
    return None


def names_the_vault(text):
    return re.search(rf"(~|\$HOME|{re.escape(str(HOME))})/second-brain(?![\w-])", text)


def old_repo(text):
    """This repo's folder as written in the section `agent` added, if it no longer exists."""
    m = re.search(rf"{MARK}.*?`([^`\n]+)/state/tasks\.md`.*?{MARK}", text, re.S)
    return m[1] if m and not Path(m[1]).expanduser().exists() else None


def mcp_installed():
    """Only the names and the arguments: that file holds secrets and isn't printed."""
    servers = read_json(CLAUDE_JSON).get("mcpServers")
    return isinstance(servers, dict) and any(
        name == "second-brain" or isinstance(s, dict) and str(VAULT) in [str(a).rstrip("/") for a in s.get("args") or []]
        for name, s in servers.items())


def other_copy(path):
    """The other copy of this repo a path is in, if it is in one: whoever clones again leaves the old folder next to the new one.
    A worktree isn't another copy: it lives off the main checkout, and the data stays there."""
    real = Path(os.path.realpath(path))
    for root in (real, *real.parents):
        if os.path.exists(root / "viewer/serve.js") and os.path.exists(root / "scripts/drive-sync.sh"):
            theirs, ours = git_folder(root), git_folder(REPO)
            return None if same(root, REPO) or theirs and ours and same(theirs, ours) else root
    return None


def in_other_copies(settings, text):
    """{another copy: what still uses it}. Those pieces work, so nothing else gives them away: they read and write the data over there."""
    found = {}

    def look(path, what):
        root = other_copy(path)
        if root and what not in found.setdefault(root, []):
            found[root].append(what)

    for event, _, script, _ in hooks():
        for h in entries(settings, event):
            if runs(h.get("command", ""), script):
                for p in split(h["command"]):
                    if p.endswith(".py"):
                        look(Path(os.path.expandvars(p)).expanduser(), "the reminder when closing")
    section = re.search(rf"{MARK}.*?`([^`\n]+)/state/tasks\.md`.*?{MARK}", text, re.S)
    if section:
        look(Path(section[1]).expanduser(), "your CLAUDE.md")
    look(VAULT / "life-planner", "the vault's link to the planner")
    for plist in cleanups():
        for a in read_plist(plist).get("ProgramArguments") or []:
            if str(a).endswith(".sh"):
                look(a, "the Sunday cleanup")
    for folder in AGENTS:
        for link in sorted((folder / "skills").glob("*")):
            if link.is_symlink() and os.path.exists(link):
                look(link, f"the skill {link.name}")
    return found


def dead_link(name):
    """A link to a skill of this repo that leads nowhere: the repo moved, or the skill has another name now."""
    link = CLAUDE / "skills" / name
    return no_skill(link) and os.readlink(link).endswith(f".claude/skills/{name}")


def leftovers():
    """Links to this repo's skills that lead nowhere, in any of the agents' folders and under any name: the skill was renamed, or the folder moved."""
    ours = {n for s in (REPO / ".claude/skills").iterdir() for n in (s.name, *old_names(s.name))}
    links = [(p, Path(os.path.realpath(p))) for d in AGENTS for p in sorted((d / "skills").glob("*")) if no_skill(p)]
    return [p for p, to in links if to.parent.parts[-2:] == (".claude", "skills") and to.name in ours
            and not (p.parent == CLAUDE / "skills" and p.name in SKILLS)]  # those, `agent` links again


def under_old_name(s):
    """Whether this repo's skill is linked under the name it had: it works the same, so the link stays as the user has it."""
    skill = (REPO / ".claude/skills" / s).resolve()
    return any((CLAUDE / "skills" / old).exists() and (CLAUDE / "skills" / old).resolve() == skill for old in old_names(s))


def can_link(s):
    """Whether `setup.py agent` can link that skill: there's nothing under that name, or it's a link of this repo from before it moved."""
    return dead_link(s) or not present(CLAUDE / "skills" / s)


def missing_rules(settings):
    permissions = settings.get("permissions")
    there = permissions.get("deny") if isinstance(permissions, dict) else None
    return [x for x in MAIL if x not in (there if isinstance(there, list) else ())]


def agent():
    fix = "python3 scripts/setup.py agent"
    to_check = [s for s in SKILLS if not under_old_name(s)]
    missing = [s for s in to_check if not (CLAUDE / "skills" / s / "SKILL.md").exists()]
    elsewhere = [s for s in to_check if s not in missing and other_copy(CLAUDE / "skills" / s)]
    foreign = [s for s in to_check if s not in (*missing, *elsewhere) and (CLAUDE / "skills" / s).resolve() != (REPO / ".claude/skills" / s).resolve()]
    in_the_way = [str(CLAUDE / "skills" / s) for s in missing if not can_link(s)]
    if in_the_way:
        yield NO, "something that isn't a skill is where this repo's go", f"move or delete {', '.join(in_the_way)}, and then: {fix}"
        missing = [s for s in missing if can_link(s)]
    if missing or not (foreign or in_the_way or elsewhere):
        yield YES if not missing else NO, "the skills, from any folder", f"missing {', '.join(missing)}: {fix}"
    if foreign:
        yield INFO, f"skills that aren't this repo's: {', '.join(foreign)}", f"you already had others with that name in {CLAUDE / 'skills'}; the ones here work with Claude Code open in {REPO}"
    renamed = [(old, s) for s in SKILLS for old in old_names(s)]
    dead = [(old, s) for old, s in renamed if dead_link(old)]
    if dead:
        yield (INFO, f"links to skills that have another name now: {now_called(dead)}",
               f"they no longer lead anywhere; delete them: {shlex.join(('rm', *(str(CLAUDE / 'skills' / old) for old, _ in dead)))}")
    rest = [p for p in leftovers() if p not in [CLAUDE / "skills" / old for old, _ in dead]]
    if rest:
        yield (INFO, f"{len(rest)} more links to skills that lead nowhere now: {', '.join(sorted({p.name for p in rest}))}",
               f"the skills are in {REPO / '.claude/skills'}, under the names of today; link those, and delete these, if they were for this repo: {shlex.join(('rm', *map(str, rest)))}")
    settings = read_json(CLAUDE / "settings.json")
    wrong = problem(CLAUDE / "settings.json")
    if wrong:  # `agent` leaves it alone: saying to run it would go in circles
        yield NO, f"{CLAUDE / 'settings.json'} {wrong}", f"fix it by hand, and then: {fix}"
    if settings.get("disableAllHooks") is True:
        yield NO, "the hooks are turned off", f"take `disableAllHooks` out of {CLAUDE / 'settings.json'}"
    for (event, _, script, _), name in zip(hooks(), ("reminder when closing without writing things down", "check on the conventions")):
        yield YES if hook_installed(settings, event, script) else NO, f"hook: {name}", fix
        for h in entries(settings, event):
            gone = gone_script(split(h.get("command")), script)
            if gone and (hook_installed(settings, event, script) or h is not moved_hook(settings, event, script)):  # the rest, `agent` fixes
                yield NO, f"a hook of yours runs {gone}, which isn't there any more", f"take it out of `hooks.{event}` in {CLAUDE / 'settings.json'}"
    no_rules = missing_rules(settings)
    yield (NO if no_rules or old_claude() else YES, "in the terminal, the Gmail connector can't send or delete",
           fix if no_rules else "this version of Claude Code doesn't understand those rules: claude update")
    yield YES if mcp_installed() else NO, "the vault as a tool (MCP)", fix
    md = CLAUDE / "CLAUDE.md"
    text = md.read_text(encoding="utf-8", errors="replace") if md.exists() else ""
    yield YES if names_the_vault(text) and not old_repo(text) else NO, "your CLAUDE.md names the vault and this repo", fix
    stale = [(old, s) for old, s in renamed if f"`{old}`" in text and not (CLAUDE / "skills" / old / "SKILL.md").exists()]
    if stale and names_the_vault(text):
        yield INFO, f"your CLAUDE.md names skills that have another name now: {now_called(stale)}", f"change them by hand in {md}"
    for root, pieces in in_other_copies(settings, text).items():
        how = (f"to bring it here, set that folder aside: {shlex.join(('mv', str(root), f'{root}-old'))} && "
               f"python3 scripts/setup.py vault && {fix}; python3 scripts/setup.py")
        newer = newer_there(root)
        if newer or not has_data():  # the skills still linked to the other one went on writing there
            what = f"that one has newer data: {', '.join(newer[:5])}{f' and {len(newer) - 5} more' if len(newer) > 5 else ''}" if has_data() else "your data isn't in this one"
            how = f"{what}. Bring it first, and run this again: docs/PLANNER.md#if-you-already-had-it"
        yield INFO, f"what still uses another copy of this repo, {root}: {', '.join(pieces)}", how


def now_called(pairs):
    return ", ".join(f"{old} (now {s})" for old, s in pairs)


def has_data():
    return all((REPO / "state" / f).exists() for f in ("config.json", "context.md", "goals.md", "tasks.md"))


def written(repo):
    """The planner's data in a copy of the repo: {file: when it was last written}."""
    return {str(p.relative_to(repo)): p.stat().st_mtime for d in ("state", "plans", "log", "reviews") for p in sorted((repo / d).rglob("*"))
            if p.is_file() and not p.name.startswith(".")}


def newer_there(root):
    """What the other copy has and this one doesn't: what was written later, and the days that are only there. In `state/`, a file that is
    only there can be one that changed its name: it counts if it's the last thing written."""
    there, here = written(root), written(REPO)
    last = max(here.values(), default=0)
    return [f for f, when in there.items() if (when > here[f] + 2 if f in here else not f.startswith("state/") or when > last + 2)]


def cleanups():
    """The Sunday cleanup, as it was installed: under today's name or the one it had."""
    return [p for n in ("weekly-cleanup", *old_names("weekly-cleanup")) for p in sorted((HOME / "Library/LaunchAgents").glob(f"*{n}*.plist"))] if MAC else []


def planner():
    file = REPO / "state/config.json"
    config = read_json(file)
    if file.exists() and not config:
        yield NO, "state/config.json is malformed", "make it valid JSON: an object, with no trailing commas"
    yield YES if has_data() else NO, "your planner data", "/onboarding, in Claude Code"
    if config.get("drive") is False or not config:
        yield OPTIONAL, "copy of the planner on Google Drive", "docs/SYNC.md"
    else:
        cache = re.search(r"Cache dir:\s*(.+)", run("rclone", "config", "paths")[1])
        key = re.sub(r"[\s\\/:?*]", "_", str(REPO / "state")).strip("_")  # how rclone names what it has already synced
        ok = cache and any(p.name.startswith(key + "..") and p.suffix == ".lst" for p in Path(cache[1].strip(), "bisync").glob("*"))
        yield YES if ok else NO, "copy of the planner on Google Drive", "docs/SYNC.md; if it's already configured, ./scripts/drive-sync.sh resync"
    if MAC:
        names = ("weekly-cleanup", *old_names("weekly-cleanup"))
        plists = [(p, any(Path(str(a)).exists() for a in read_plist(p).get("ProgramArguments") or [] if any(f"{x}.sh" in str(a) for x in names)))
                  for p in cleanups()]
        yield (YES if any(ok for _, ok in plists) else NO if plists else OPTIONAL, "Sunday cleanup",
               ("it points to a script that isn't there any more; install it again: " if plists else "") + "docs/PLANNER.md")
        dead = shlex.join(str(p) for p, ok in plists if names[0] not in p.name and not ok)
        if dead:  # the new one is another file: installing it doesn't take this one out
            yield INFO, "the Sunday cleanup is still installed under its old name, and does nothing", f"remove it: launchctl bootout gui/$(id -u) {dead}; rm {dead}"


def sources():
    if MAC:
        yield (YES if Path("/Applications/Yogurt.app").exists() else OPTIONAL, "meetings: Yogurt", brew("--cask yogurt"))
    if not shutil.which("wacli"):
        yield OPTIONAL, "WhatsApp: wacli", "brew install openclaw/tap/wacli"
    else:
        # without its folder nothing is linked, and asking wacli would create it
        folders = (os.environ.get("WACLI_STORE_DIR"), HOME / ".wacli", HOME / ".local/state/wacli")
        ok, text = run("wacli", "auth", "status", "--json") if any(c and Path(c).exists() for c in folders) else (False, "")
        linked = ok and '"authenticated":true' in text.replace(" ", "")
        yield YES if linked else NO, "WhatsApp: phone linked", "scan with your phone the QR code this shows: wacli auth"
        chats = REPO / "state/chats.txt"
        lines = chats.read_text(encoding="utf-8").splitlines() if chats.exists() else []
        there = any(x.strip() and not x.startswith("#") for x in lines)
        yield YES if there else NO, "WhatsApp: which chats can be read", "/onboarding, in Claude Code"
    missing = [p for p in ("uv", "ffmpeg") if not shutil.which(p)]
    yield YES if not missing else OPTIONAL, "audio to text: uv and ffmpeg", brew(" ".join(missing))
    yield INFO, "calendar and mail", "they can't be seen from here: /mcp, in Claude Code"


def status():
    for title, parts in (("The basics", basics), ("The vault: what you know", vault), ("The agent", agent),
                         ("The planner: what you have to do", planner), ("The sources", sources)):
        print(f"\n{title}")
        for mark, name, how in parts():
            print(f"  {mark} {name}" + (f"  →  {how}" if mark != YES and how else ""))
    print(f"\n{YES} there   {NO} missing   {OPTIONAL} optional, not there   {INFO} check it yourself")


# --- Building the vault -----------------------------------------------------------------------------

def vault_pieces():
    """(source, relative destination). The templates and the schema have a single copy in the repo."""
    own_settings = (VAULT / ".obsidian").exists()
    for p in sorted((REPO / "vault").rglob("*")):
        if own_settings and ".obsidian" in p.parts:
            continue
        if p.is_file() and "__pycache__" not in p.parts and p.name != ".DS_Store":
            yield p, p.relative_to(REPO / "vault")
    for p in sorted((REPO / "templates").glob("*.md")):
        yield p, Path("Templates") / p.name
    yield REPO / "docs/schema.en.md", Path("_meta/taxonomy.md")


def in_vault(piece):
    """Whether the vault has that piece, in English or under the name it has in another language: a vault built in Spanish gets no second copy."""
    return any(present(VAULT / name) for name in (piece, *WORDS["vault_files"].get(piece.as_posix(), [])))


def build_vault(dry):
    if (VAULT.exists() or VAULT.is_symlink()) and not VAULT.is_dir():
        print(f"{VAULT} exists and isn't a folder" + (": it's a broken link" if broken(VAULT) else "") + ". I'm leaving it alone.")
        return 1
    empty = not VAULT.exists() or not any(VAULT.iterdir())
    built = (VAULT / "_meta/taxonomy.md").exists()  # it's copied last: if it's there, whatever is missing was taken out by the user
    new = [] if built else [(o, d) for o, d in vault_pieces() if not in_vault(d)]
    folders = [] if built else [c for c in FOLDERS if not present(VAULT / c)]
    print(f"{VAULT}: " + ("new vault" if empty else "already built; I only check the link to the planner" if built else
                          "already has things in it; I add only what's missing and don't touch anything that's there"))
    for _, d in new:
        print(f"  + {d}")
    for c in folders:
        print(f"  + {c}/")
    link = VAULT / "life-planner"
    to_link = broken(link) or not link.exists()
    if to_link:
        print(f"  + life-planner → {REPO}")
    ignored = VAULT / ".gitignore"
    previous = ignored.read_bytes() if ignored.exists() else b""
    to_ignore = [] if Path(".gitignore") in [d for _, d in new] else \
        not_ignored(*(["/life-planner"] if to_link or link.is_symlink() else []), *SECRETS)
    if to_ignore:
        print(f"  + in your .gitignore: {', '.join(to_ignore)} (the link is only good on this machine; the rest usually holds secrets)")
    if not (new or folders or to_link or to_ignore):
        print("  nothing is missing")
    if dry:
        print("I wrote nothing.")
        return 0
    for c in folders:
        (VAULT / c).mkdir(parents=True, exist_ok=True)
        (VAULT / c / ".gitkeep").touch()  # git doesn't keep empty folders
    for o, d in new:
        (VAULT / d).parent.mkdir(parents=True, exist_ok=True)
        tmp = VAULT / d.with_name(d.name + ".tmp")  # if it's cut short, there's no half-written note that later looks like yours
        shutil.copyfile(o, tmp)
        tmp.replace(VAULT / d)
    if to_link:
        try:
            if broken(link):  # the repo moved
                link.unlink()
            link.symlink_to(REPO, target_is_directory=True)
        except OSError as e:
            print(f"  couldn't create the link to the planner ({e}); the rest is in place")
    if to_ignore:  # above what was there: in git the last line wins, and that way an exception of yours still counts
        replace(ignored.resolve(), "".join(f"{c}\n" for c in to_ignore).encode() + previous.removeprefix(b"\xef\xbb\xbf"))
    if empty and vault_git()[1]:
        print(f"It's a folder of another repo, {vault_git()[1]}: its history is that repo's. Save what's new there.")
    elif empty:
        if identity() and all(run(*c)[0] for c in FIRST_COMMIT):
            print("First commit done.")
        else:
            print("Nothing was committed. If git doesn't have your name and your email, set them (python3 scripts/setup.py says how) and then run:")
            print("  " + " && ".join(shlex.join(c) for c in FIRST_COMMIT))
    elif not built and not vault_git()[0]:
        print(": ".join(CANT_READ))
    elif not built and not vault_git()[1]:
        secrets = secrets_going_in(False)
        if secrets:
            print(f"Careful, {secrets[1]} ({secrets[2]}).")
        print("It has no git. To give it a history: " + " && ".join(shlex.join(c) for c in FIRST_COMMIT))
    return 0


# --- Connecting the agent ---------------------------------------------------------------------------

def read(file):
    """The text with its line breaks as they are, or None if it isn't UTF-8."""
    if not file.exists():
        return ""
    try:
        with open(file, encoding="utf-8", newline="") as f:
            return f.read()
    except UnicodeDecodeError:
        return None


def replace(file, data, copy=False):
    """In one go: if it's cut short, the old one stays whole."""
    mode = 0o644
    if file.exists():
        if not os.access(file, os.W_OK):
            raise PermissionError(f"{file} is read-only")
        mode = stat.S_IMODE(file.stat().st_mode)
        if copy:
            backup = file.with_name(f"{file.name}.{time.strftime('%Y%m%d-%H%M%S')}.bak")
            shutil.copy2(file, backup)
            print(f"    copy of the previous one: {backup}")
    opened, name = tempfile.mkstemp(prefix=f"{file.name}.", suffix=".tmp", dir=file.parent)  # it may hold secrets: nobody else reads it
    try:
        with open(opened, "wb") as f:
            f.write(data)
        Path(name).chmod(mode)
        Path(name).replace(file)
    except OSError:
        Path(name).unlink()
        raise


def write(file, text):
    file.parent.mkdir(parents=True, exist_ok=True)
    replace(file, text.encode("utf-8"), copy=True)


def add_skills(dry):
    target = CLAUDE / "skills"
    for s in SKILLS:
        link, origin = target / s, REPO / ".claude/skills" / s
        if under_old_name(s) or link.exists() and link.resolve() == origin.resolve():
            continue
        if not can_link(s):
            print(f"  skills: you already have another `{s}` in {link}; I'm leaving it alone")
            continue
        print(f"  + skill {s} → {origin}")
        if not dry:
            target.mkdir(parents=True, exist_ok=True)
            if link.is_symlink():
                link.unlink()
            link.symlink_to(origin, target_is_directory=True)


def add_settings(dry, skip):
    """The hooks and the mail rules go in the same file: a single write and a single copy."""
    parts = [p for p in (("hooks", "hooks", [e for e, *_ in hooks()], add_hooks), ("mail", "permissions", ["deny"], add_mail)) if p[0] not in skip]
    if not parts:
        return 0
    file = real_file(CLAUDE / "settings.json")
    text = read(file)
    try:
        settings = json.loads("no" if text is None else text.strip() or "{}")
        if not isinstance(settings, dict):
            raise ValueError
    except ValueError:
        print(f"  {' and '.join(p[0] for p in parts)}: I can't make sense of {file}; I'm leaving it alone")
        return 1
    before, bad = json.dumps(settings), 0
    for name, section, lists, add in parts:
        current = settings.get(section) or {}
        if isinstance(current, dict) and all(isinstance(current.get(x) or [], list) for x in lists):
            add(settings)
        else:
            print(f"  {name}: I can't make sense of `{section}` in {file}; I'm leaving it alone")
            bad = 1
    if not dry and json.dumps(settings) != before:
        new = json.dumps(settings, ensure_ascii=False, indent=2)
        if new != new.encode("utf-8", "replace").decode():  # an emoji cut in half: it can only be written as \ud83d
            new = json.dumps(settings, indent=2)
        write(file, new + "\n")
    return bad


def add_hooks(settings):
    missing = [h for h in hooks() if not hook_installed(settings, h[0], h[2])]
    for event, matcher, script, arg in missing:
        if not script.exists():
            print(f"  hooks: {script} is missing; `setup.py vault` goes first")
            continue
        moved = moved_hook(settings, event, script)
        print(f"  {'~' if moved else '+'} hook {event}: {script.name}")
        q = shlex.quote(str(script))
        # if the file moved or there's no python3, it lets things through instead of breaking every session
        entry = {"type": "command", "command": f"[ -f {q} ] && command -v python3 >/dev/null || exit 0; exec python3 {q} {arg}", "timeout": 20}
        if moved:
            moved.update(entry)
            continue
        group = {**({"matcher": matcher} if matcher else {}), "hooks": [entry]}
        settings["hooks"] = settings.get("hooks") or {}
        settings["hooks"][event] = [*(settings["hooks"].get(event) or []), group]


def add_mail(settings):
    missing = missing_rules(settings)
    if missing:
        print(f"  + mail: {len(missing)} rules so the Gmail connector doesn't send or delete")
        permissions = settings["permissions"] = settings.get("permissions") or {}
        permissions["deny"] = [*(permissions.get("deny") or []), *missing]


def add_mcp(dry):
    if mcp_installed():
        return 0
    cmd = (claude() or "claude", "mcp", "add", "--scope", "user", "second-brain", "--", *MCP, str(VAULT))
    print(f"  + {shlex.join(cmd)}")
    if dry:
        return 0
    if run(*cmd, timeout=60)[0]:
        return 0
    print("    it didn't work; run that line by hand" if claude() else "    Claude Code is missing; python3 scripts/setup.py says how to install it")
    return 1


def add_claude_md(dry):
    md = real_file(CLAUDE / "CLAUDE.md")
    text = read(md)
    if text is None:
        print(f"  claude-md: {md} isn't in UTF-8; I'm leaving it alone")
        return 1
    old = old_repo(text)
    if old:
        print(f"  ~ {md}: {old} → {REPO}")
        if not dry:  # only the path and only in the section: whatever the user added to it stays
            a, section, b = text.split(MARK, 2)
            write(md, MARK.join((a, section.replace(old, str(REPO)), b)))
        return 0
    if names_the_vault(text):
        return 0
    print(f"  + `Second brain` section at the end of {md}")
    if dry:
        return 0
    block = (REPO / "examples/claude-md.example.md").read_text(encoding="utf-8").replace("<REPO>", str(REPO))
    section = f"{MARK}\n{block.strip()}\n{MARK}\n"
    newline = "\r\n" if "\r\n" in text else "\n"
    write(md, (text.rstrip() + newline * 2 if text.strip() else "") + section.replace("\n", newline))
    return 0


def connect_agent(dry, skip):
    if not (VAULT / "_meta/taxonomy.md").exists():
        print(f"The vault goes first: there isn't one in {VAULT}. python3 scripts/setup.py vault")
        return 1
    print(f"{CLAUDE}:")
    bad = 0
    for name, add in (("skills", add_skills), ("settings.json", lambda dry: add_settings(dry, skip)), ("mcp", add_mcp), ("claude-md", add_claude_md)):
        if name not in skip:
            try:
                bad |= add(dry) or 0
            except OSError as e:  # a read-only folder, a full disk: the other parts go on
                print(f"  {name}: couldn't do it ({e})")
                bad = 1
    print("I wrote nothing." if dry else "Anything not listed above was already there. It applies from the next Claude Code session.")
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", nargs="?", choices=("status", "vault", "agent"), default="status")
    ap.add_argument("--dry-run", action="store_true", help="say what it would do, without writing")
    ap.add_argument("--skip", action="append", default=[], choices=("skills", "hooks", "mail", "mcp", "claude-md"),
                    help="only with `agent`: what to skip; can be repeated")
    a = ap.parse_args()
    if a.what == "vault":
        return build_vault(a.dry_run)
    if a.what == "agent":
        return connect_agent(a.dry_run, a.skip)
    return status() or 0


if __name__ == "__main__":
    sys.exit(main())
