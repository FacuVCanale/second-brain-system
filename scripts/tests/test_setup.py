"""python3 -m unittest discover -s scripts/tests"""

import contextlib
import fnmatch
import importlib.util
import io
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
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]


class Base(unittest.TestCase):
    """Each test runs in an empty home: the module is loaded with HOME pointing there."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="Ana O'Neil ")  # with a space and a quote: paths get quoted
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        (self.home / ".gitconfig").write_text("[user]\n\tname = Ana\n\temail = ana@example.com\n[commit]\n\tgpgsign = false\n")
        env = mock.patch.dict(os.environ, {"HOME": str(self.home), "GIT_CONFIG_GLOBAL": str(self.home / ".gitconfig")})
        env.start()
        os.environ.pop("CLAUDE_CONFIG_DIR", None)
        self.addCleanup(env.stop)
        spec = importlib.util.spec_from_file_location("setup_sbs", REPO / "scripts/setup.py")
        self.s = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.s)
        self.vault, self.claude = self.home / "second-brain", self.home / ".claude"
        self.mcp, self.version = [], "2.1.358 (Claude Code)"
        real = self.s.run

        def run(*cmd, **k):  # `claude mcp add` isn't run: it's written down
            if cmd[0].endswith("claude") and cmd[1:3] == ("mcp", "add"):
                self.mcp.append(cmd)
                (self.home / ".claude.json").write_text(json.dumps({"mcpServers": {"second-brain": {"args": []}}}))
                return True, ""
            if cmd[0].endswith("claude") and cmd[1:] == ("--version",):
                return True, self.version
            return real(*cmd, **k)
        self.s.run = run

    def run_setup(self, *args):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["setup.py", *args]), contextlib.redirect_stdout(out):
            self.code = self.s.main()
        return out.getvalue()

    def git(self, *a):
        return subprocess.run(["git", "-C", str(self.vault), *a], capture_output=True, text=True).stdout.strip()

    def snapshot(self):
        return {str(p.relative_to(self.home)): p.read_bytes() for p in self.home.rglob("*") if p.is_file() and not p.is_symlink()}


class Vault(Base):
    def test_a_new_one_ends_up_complete_and_committed(self):
        self.run_setup("vault")
        for f in ("Home.md", "_meta/taxonomy.md", "Templates/person.md", "People/.gitkeep", ".obsidian/app.json"):
            self.assertTrue((self.vault / f).exists(), f)
        self.assertEqual((self.vault / "life-planner").resolve(), REPO)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertNotIn("life-planner", self.git("ls-files"))
        self.assertEqual(self.git("branch", "--show-current"), "main")

    def test_the_new_vault_passes_its_own_checks(self):
        self.run_setup("vault")
        for script in ("check-links.py", "check_conventions.py"):
            r = subprocess.run([sys.executable, str(self.vault / "_meta/scripts" / script)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_in_one_that_already_exists_it_neither_overwrites_nor_commits(self):
        self.vault.mkdir()
        (self.vault / "Home.md").write_text("mine")
        self.run_setup("vault")
        self.assertEqual((self.vault / "Home.md").read_text(), "mine")
        self.assertTrue((self.vault / "_meta/taxonomy.md").exists())
        self.assertFalse((self.vault / ".git").exists())

    def test_one_in_spanish_gets_no_second_copy_in_english(self):
        spanish = ("MOCs/Trabajo.md", "MOCs/Vida.md", "Templates/viaje.md")
        for f in spanish:
            (self.vault / f).parent.mkdir(parents=True, exist_ok=True)
            (self.vault / f).write_text("mío")
        self.assertNotIn("Work.md", self.run_setup("vault", "--dry-run"))
        self.run_setup("vault")
        self.assertEqual(sorted(p.name for p in (self.vault / "MOCs").iterdir()), ["Study.md", "Trabajo.md", "Vida.md"])  # Study had no other
        self.assertFalse((self.vault / "Templates/trip.md").exists())
        self.assertTrue((self.vault / "Templates/person.md").exists())
        self.assertEqual({(self.vault / f).read_text() for f in spanish}, {"mío"})

    def test_dry_run_does_not_write(self):
        before = self.snapshot()
        self.assertIn("+ Home.md", self.run_setup("vault", "--dry-run"))
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(self.vault.exists())

    def test_without_a_git_identity_it_does_not_sign_with_a_made_up_email(self):
        (self.home / ".gitconfig").write_text("[user]\n\tname = Ana\n")
        with mock.patch.dict(os.environ, {"GIT_CONFIG_NOSYSTEM": "1"}):
            output = self.run_setup("vault")
            self.assertIn("Nothing was committed", output)
            self.assertFalse((self.vault / ".git").exists())
            (self.home / ".gitconfig").write_text("[user]\n\tname = Ana\n\temail = ana@example.com\n")
            subprocess.run(output.splitlines()[-1], shell=True, capture_output=True)  # the command it shows is enough
        self.assertEqual(self.git("log", "--format=%s"), "Initial vault")

    def test_with_its_own_git_it_does_not_commit_what_was_uncommitted(self):
        self.vault.mkdir()
        self.git("init", "-b", "main")
        (self.vault / "draft.md").write_text("half done")
        (self.vault / ".obsidian").mkdir()
        self.run_setup("vault")
        self.assertIn("?? draft.md", self.git("status", "--porcelain"))
        self.assertEqual(self.git("rev-list", "--all"), "")
        self.assertFalse((self.vault / ".obsidian/app.json").exists())  # their Obsidian settings are theirs

    def test_a_broken_link_inside_is_the_users(self):
        self.vault.mkdir()
        (self.vault / "People").symlink_to("/external/disk/People")
        self.run_setup("vault")
        self.assertEqual((self.code, os.readlink(self.vault / "People")), (0, "/external/disk/People"))

    def test_a_copy_cut_short_does_not_leave_a_half_written_note(self):
        def cut(source, target):
            Path(target).write_text("half do")
            raise OSError("disk full")
        with mock.patch.object(self.s.shutil, "copyfile", cut), self.assertRaises(OSError):
            self.run_setup("vault")
        self.assertFalse((self.vault / ".gitignore").exists() or (self.vault / "Home.md").exists())
        self.run_setup("vault")
        self.assertIn("Index of the vault", (self.vault / "Home.md").read_text())

    def test_it_does_not_commit_in_another_repo(self):
        other = self.home / "other"
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        with mock.patch.dict(os.environ, {"GIT_DIR": str(other / ".git")}):
            self.run_setup("vault")
        self.assertEqual(subprocess.run(["git", "-C", str(other), "rev-list", "--all"], capture_output=True, text=True).stdout, "")
        self.assertEqual(self.git("log", "--format=%s"), "Initial vault")

    def test_if_it_is_not_a_folder_it_is_left_alone(self):
        self.vault.symlink_to(self.home / "not-here")
        self.assertIn("broken link", self.run_setup("vault"))
        self.assertEqual(self.code, 1)
        self.assertTrue(self.vault.is_symlink())

    def test_in_one_already_built_what_was_taken_out_does_not_come_back(self):
        self.run_setup("vault")
        (self.vault / "MOCs/Life.md").unlink()
        (self.vault / "life-planner").unlink()  # how it is after cloning it on another machine
        self.run_setup("vault")
        self.assertFalse((self.vault / "MOCs/Life.md").exists())
        self.assertEqual((self.vault / "life-planner").resolve(), REPO)

    def test_the_link_to_the_planner_is_not_uploaded_from_their_own_vault(self):
        self.vault.mkdir()
        secrets = ".env\n.env.*\n**/.obsidian/plugins/*/data.json\n**/.claude/settings.local.json\n"
        for before, after in (("*.tmp", "/life-planner\n" + secrets + "*.tmp"), ("\ufeff*.tmp\n", "/life-planner\n" + secrets + "*.tmp\n"), ("life-planner/\n" + secrets, "/life-planner\nlife-planner/\n" + secrets),
                              ("life-planner\n.env/\n", secrets + "life-planner\n.env/\n"),
                              ("/life-planner\n.obsidian/\n.env\n", ".env.*\n**/.claude/settings.local.json\n/life-planner\n.obsidian/\n.env\n"),
                              ("/life-planner/\n/.env\n.env.*\n", "/life-planner\n.env\n**/.obsidian/plugins/*/data.json\n**/.claude/settings.local.json\n/life-planner/\n/.env\n.env.*\n")):
            (self.vault / ".gitignore").write_text(before)
            self.run_setup("vault", "--dry-run")
            self.assertEqual((self.vault / ".gitignore").read_text(), before)
            for _ in range(2):
                self.run_setup("vault")
                self.assertEqual((self.vault / ".gitignore").read_text(), after)

    def test_a_life_planner_folder_of_the_users_is_uploaded(self):
        (self.vault / "life-planner").mkdir(parents=True)
        (self.vault / ".gitignore").write_text("*.tmp\n")
        self.run_setup("vault")
        self.assertNotIn("life-planner", (self.vault / ".gitignore").read_text())

    def test_drive_is_there_only_after_the_resync(self):
        fake = self.home / "my repo"
        (fake / "state").mkdir(parents=True)
        (fake / "state/config.json").write_text('{"drive": true}')
        cache = self.home / "rclone cache"
        (cache / "bisync").mkdir(parents=True)
        self.s.REPO, before = fake, self.s.run
        self.s.run = lambda *c, **k: (True, f"Config file: /x\nCache dir:   {cache}\nTemp dir: /y") if c[0] == "rclone" else before(*c, **k)
        def mark():
            return [m for m, n, _ in self.s.planner() if "Drive" in n]
        (cache / "bisync/other_repo_state..gdrive_life-planner_state.path1.lst").touch()
        self.assertEqual(mark(), [self.s.NO])
        (cache / "bisync" / (str(fake / "state").strip("/").replace("/", "_").replace(" ", "_") + "..gdrive_life-planner_state.path1.lst")).touch()
        self.assertEqual(mark(), [self.s.YES])

    def test_planner_data_in_spanish_is_not_missing(self):
        self.s.REPO = self.home / "repo"
        shutil.copytree(REPO / "scripts/tests/fixtures/state-es", self.s.REPO / "state")
        for f, text in {"config.json": '{"nombre": "Ana", "categorias": {"por_modulo": {"aurora": "laburo"}}, "drive": false}',
                        "context.md": "## Calendarios\n- x\n", "goals.md": "## Corto plazo\n- x\n", "chats.txt": "# los que se leen\n5491100000000@s.whatsapp.net\n"}.items():
            (self.s.REPO / "state" / f).write_text(text)
        self.assertEqual([m for m, n, _ in self.s.planner() if "data" in n], [self.s.YES])
        self.assertEqual([m for m, *_ in self.s.planner() if m in (self.s.NO, self.s.INFO)], [])
        with mock.patch.object(self.s.shutil, "which", lambda p: f"/x/{p}"):
            self.assertEqual([m for m, n, _ in self.s.sources() if "chats" in n], [self.s.YES])

    def test_it_warns_if_the_vault_is_public(self):
        self.run_setup("vault")
        self.git("remote", "add", "origin", "https://github.com/ana/second-brain.git")
        before = self.s.run
        for sees, mark, uploads in (("PUBLIC", self.s.NO, False), ("PRIVATE", self.s.YES, True), ("", self.s.INFO, False)):
            self.s.run = lambda *c, **k: (True, sees) if c[:3] == ("gh", "repo", "view") else before(*c, **k)
            says = list(self.s.vault())
            self.assertEqual([m for m, n, _ in says if n.startswith("copy") or "PUBLIC" in n], [mark])
            self.assertEqual(any("push" in how for _, _, how in says), uploads, sees)  # to a public one it proposes uploading nothing
            self.assertTrue([n for _, n, _ in says if re.search("vault.* commits", n)])

    def test_a_token_in_the_url_is_not_shown(self):
        self.run_setup("vault")
        self.git("remote", "add", "origin", "https://ana:ghp_FAKE@github.com/ana/second-brain.git")
        before = self.s.run
        self.s.run = lambda *c, **k: (False, "") if c[0] == "gh" else before(*c, **k)
        output = self.run_setup()
        self.assertIn("check at https://github.com/ana/second-brain.git", output)
        self.assertNotIn("FAKE", output)

    def test_in_a_folder_of_another_repo_it_does_not_save_what_is_outside(self):
        notes = self.home / "notes"
        (notes / "vault").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(notes)], check=True)
        (notes / "vault/a.md").write_text("x")
        self.vault.symlink_to(notes / "vault")
        self.git("add", ".")
        self.git("commit", "-qm", "x")
        self.assertNotIn("git", self.run_setup("vault").splitlines()[-1])  # it already has a history: a second repo in there is one too many
        (notes / "secret.txt").write_text("x")
        self.assertFalse([c for _, _, c in self.s.vault() if "repo create" in c])  # the copy is the outer repo's
        how = next(c for _, n, c in self.s.vault() if "what's new" in n)
        subprocess.run(how, shell=True, capture_output=True)
        self.assertFalse([n for _, n, _ in self.s.vault() if "what's new" in n])
        self.assertIn("secret.txt", self.git("status", "--porcelain"))

    def test_a_new_folder_of_another_repo_gets_no_second_git(self):
        notes = self.home / "notes"
        (notes / "vault").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(notes)], check=True)
        self.vault.symlink_to(notes / "vault")
        (self.vault / "a.md").write_text("x")
        self.run_setup("vault")
        proposes = [c for m, _, c in self.s.vault() if m == self.s.NO]
        self.assertTrue(proposes)
        self.assertFalse([c for c in proposes if "init" in c])

    def test_nor_does_an_empty_folder_of_another_repo(self):
        notes = self.home / "notes"
        (notes / "vault").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(notes)], check=True)
        self.vault.symlink_to(notes / "vault")
        self.assertIn("another repo", self.run_setup("vault"))
        self.assertFalse((self.vault / ".git").exists())

    def test_if_the_outer_repo_ignores_it_it_gets_its_own(self):
        for full in (False, True):
            with self.subTest(full=full):
                notes = self.home / f"notes{full}"
                (notes / "vault").mkdir(parents=True)
                subprocess.run(["git", "init", "-q", str(notes)], check=True)
                (notes / ".gitignore").write_text("vault/\n")
                self.vault.unlink(missing_ok=True)
                self.vault.symlink_to(notes / "vault")
                if full:
                    (self.vault / "a.md").write_text("x")
                self.run_setup("vault")
                how = [c for m, _, c in self.s.vault() if m == self.s.NO and "init" in c]
                self.assertEqual(len(how), full)  # the empty one already got it
                for c in how:
                    subprocess.run(c, shell=True, capture_output=True)
                self.assertEqual(self.git("rev-parse", "--show-toplevel"), str(notes / "vault"))

    def test_an_outer_repo_that_ignores_what_is_inside(self):
        notes = self.home / "notes"
        (notes / "vault").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(notes)], check=True)
        (notes / ".gitignore").write_text("vault/*\n")
        self.vault.symlink_to(notes / "vault")
        (self.vault / "a.md").write_text("x")
        self.run_setup("vault")
        self.assertTrue([c for m, _, c in self.s.vault() if m == self.s.NO and "init" in c])
        self.assertFalse([c for _, _, c in self.s.vault() if "the copy is that repo's" in c])

    def test_something_that_is_not_a_skill_in_the_place_of_one(self):
        skills = self.s.CLAUDE / "skills"
        skills.mkdir(parents=True)
        (skills / "overview").symlink_to(self.home / "disk/not-here")
        (skills / "intake").mkdir()
        self.run_setup("vault")
        self.run_setup("agent")
        self.assertTrue((skills / "overview").is_symlink())
        missing = [(what, c) for m, what, c in self.s.agent() if m == self.s.NO]
        self.assertEqual(len(missing), 1, missing)
        self.assertFalse([what for m, what, _ in self.s.agent() if m == self.s.YES and "skills" in what])
        for s in ("overview", "intake"):
            self.assertIn(str(skills / s), missing[0][1])

    def test_a_home_in_git_that_already_keeps_the_vault(self):
        self.vault.mkdir()
        (self.vault / "a.md").write_text("x")
        for c in (["init", "-q"], ["add", "second-brain"], ["commit", "-qm", "x"]):
            subprocess.run(["git", "-C", str(self.home), *c], check=True)
        self.assertNotIn("It has no git", self.run_setup("vault"))
        self.assertTrue([c for _, _, c in self.s.vault() if "the copy is that repo's" in c])

    def test_a_whole_home_in_git_is_not_the_vaults_git(self):
        subprocess.run(["git", "init", "-q", str(self.home)], check=True)
        self.vault.mkdir()
        (self.vault / "a.md").write_text("x")
        self.assertIn("It has no git", self.run_setup("vault"))

    def test_git_not_working_is_not_a_vault_without_a_history(self):
        self.run_setup("vault")
        before = self.s.run
        for fails in (lambda c: c[0] == "git", lambda c: c[:2] == ("git", "-C")):  # the Xcode license; a folder with another owner
            self.s.run = lambda *c, **k: (False, "") if fails(c) else before(*c, **k)
            self.assertFalse([c for _, _, c in self.s.vault() if "init" in c])
            self.assertTrue([n for m, n, _ in self.s.vault() if m == self.s.NO and "can't read" in n])
            (self.vault / "_meta/taxonomy.md").unlink()
            output = self.run_setup("vault")
            self.assertIn("can't read", output)
            self.assertNotIn("init", output)

    def test_the_path_written_with_another_capital_letter(self):
        real = self.home / "Notes"
        real.mkdir()
        if not (self.home / "notes").exists():
            self.skipTest("this disk is case-sensitive")
        self.vault.symlink_to(self.home / "notes")
        self.run_setup("vault")
        self.assertTrue([c for _, _, c in self.s.vault() if "repo create" in c])

    def test_secrets_do_not_enter_the_history(self):
        self.run_setup("vault")
        for f in (".env", ".env.local", ".obsidian/plugins/ai/data.json", ".claude/settings.local.json"):
            (self.vault / f).parent.mkdir(parents=True, exist_ok=True)
            (self.vault / f).write_text("secret")
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_in_an_earlier_vault_secrets_do_not_enter_either(self):
        ai, other = (self.vault / f".obsidian/plugins/{p}/data.json" for p in ("ai", "other"))
        for f in (ai, other):
            f.parent.mkdir(parents=True)
        other.write_text("{}")
        (self.vault / ".gitignore").write_text(".obsidian/workspace.json\n")
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-qm", "x")
        (self.vault / "_meta").mkdir()
        (self.vault / "_meta/taxonomy.md").write_text("x")  # already built, from before this existed
        ai.write_text("secret")
        for _ in range(4):  # whatever it proposes, until it proposes nothing more
            how = next((c for m, n, c in self.s.vault() if m == self.s.NO and "secret" in n or "what's new" in n), None)
            if how and "setup.py vault" in how:
                self.assertNotIn("add", how)
                self.run_setup("vault")
            elif how:
                subprocess.run(how, shell=True, capture_output=True)
        self.assertIsNone(how)
        self.assertNotIn("plugins/ai", self.git("ls-files"))
        self.assertIn("plugins/other", self.git("ls-files"))  # what it already kept it still keeps
        with open(self.vault / ".gitignore", "a") as f:
            f.write("!.obsidian/plugins/ai/data.json\n")  # an exception made on purpose counts
        self.assertEqual([m for m, n, _ in self.s.vault() if "about to enter" in n and "ai/data.json" in n], [self.s.INFO])

    def test_an_exception_that_was_already_there_still_counts(self):
        plugin = self.vault / ".obsidian/plugins/dataview/data.json"
        plugin.parent.mkdir(parents=True)
        plugin.write_text("{}")
        (self.vault / "web").mkdir()
        for f in ("web/.env.local", ".env.example"):
            (self.vault / f).write_text("x")
        (self.vault / "_meta").mkdir()
        (self.vault / "_meta/taxonomy.md").write_text("x")
        (self.vault / ".gitignore").write_text(".env\n/.env.*\n!/.env.example\n.obsidian/plugins/*/data.json\n!.obsidian/plugins/dataview/data.json\n")
        self.git("init", "-q")
        for _ in range(2):
            self.run_setup("vault")
            self.git("add", "-A")
            saved = self.git("ls-files")
            self.assertIn("dataview/data.json", saved)
            self.assertIn(".env.example", saved)
            self.assertNotIn(".env.local", saved)
        self.assertEqual((self.vault / ".gitignore").read_text().count("**/.obsidian"), 1)
        self.assertTrue([n for _, n, _ in self.s.vault() if "about to enter" in n and "dataview" in n])
        self.git("commit", "-qm", "x")
        self.assertFalse([n for _, n, _ in self.s.vault() if "about to enter" in n])  # it's in already

    def test_the_first_commit_names_the_secrets_too(self):
        ai = self.vault / ".obsidian/plugins/AI/data.json"
        ai.parent.mkdir(parents=True)
        ai.write_text("secret")
        (self.vault / "_meta").mkdir()
        (self.vault / "_meta/taxonomy.md").write_text("x")
        (self.vault / ".gitignore").write_text("*.tmp\n")
        for with_git in (False, True):
            with self.subTest(with_git=with_git):
                if with_git:
                    self.git("init", "-q")
                (self.vault / ".gitignore").write_text("*.tmp\n")
                says = lambda: [(m, c) for m, n, c in self.s.vault() if "secrets" in n + c or "history" in n]
                self.assertEqual([(m, "setup.py vault" in c) for m, c in says()], [(self.s.NO, True)])  # before the commit
                (self.vault / ".gitignore").write_text("!.obsidian/plugins/*/data.json\n")
                if not with_git:
                    shutil.rmtree(self.vault / "_meta")  # only now being built: it says so right there
                self.assertEqual("plugins/AI/data.json" in self.run_setup("vault"), not with_git)
                self.assertEqual([m for m, _ in says()], [self.s.INFO, self.s.NO])
                self.assertIn("add -A", says()[1][1])
                self.assertEqual((self.vault / ".git").exists(), with_git)

    def test_if_it_is_cut_short_the_previous_gitignore_stays(self):
        aside = self.home / "aside"
        aside.write_text("*.tmp\n")
        aside.chmod(0o600)
        self.vault.mkdir()
        (self.vault / ".gitignore").symlink_to(aside)
        with mock.patch.object(self.s.Path, "chmod", side_effect=OSError("full")), self.assertRaises(OSError):
            self.s.replace(aside, b"x")
        self.assertFalse(list(self.home.glob("aside.*")))  # not a scrap next to it
        self.assertEqual(aside.read_text(), "*.tmp\n")
        self.run_setup("vault")
        self.assertTrue((self.vault / ".gitignore").is_symlink())
        self.assertIn(".env.*", aside.read_text())
        self.assertEqual(aside.stat().st_mode & 0o777, 0o600)

    def test_the_first_commit_names_the_secrets_already_added(self):
        self.vault.mkdir()
        (self.vault / ".env").write_text("secret")
        self.git("init", "-q")
        self.git("add", "-A")
        self.run_setup("vault")
        says = lambda: [(m, c) for m, n, c in self.s.vault() if "secrets" in n or "history" in n]
        self.assertEqual([m for m, _ in says()], [self.s.INFO, self.s.NO])
        subprocess.run(says()[0][1].split("is a secret: ")[1].split(" && ")[0], shell=True, capture_output=True)
        self.assertEqual([m for m, _ in says()], [self.s.NO])
        subprocess.run(says()[0][1], shell=True, capture_output=True)
        self.assertTrue(self.git("ls-files"))
        self.assertNotIn(".env", self.git("ls-files").splitlines())

    def test_with_nowhere_to_write_the_check_goes_on(self):
        self.run_setup("vault")
        with mock.patch.object(self.s.tempfile, "TemporaryDirectory", side_effect=FileNotFoundError("there is none")):
            self.assertFalse([n for _, n, _ in self.s.vault() if "couldn't check" in n])  # with commits it doesn't need one
            shutil.rmtree(self.vault / ".git")
            says = [(m, n) for m, n, _ in self.s.vault()]
            self.assertTrue([m for m, n in says if m == self.s.INFO and "couldn't check" in n])
            self.assertTrue([m for m, n in says if "git history" in n])

    def test_a_gitignore_that_leaves_the_plugins_out(self):
        secret = self.vault / ".obsidian/plugins/ai/data.json"
        secret.parent.mkdir(parents=True)
        secret.write_text("secret")
        for previous, adds in ((".obsidian/*\n!.obsidian/plugins\n", True), (".obsidian/\n", False), (".obsidian/*\n", True),
                               (".obsidian/*\n!/.obsidian/plugins/\n", True)):
            with self.subTest(previous):
                (self.vault / ".gitignore").write_text(previous)
                shutil.rmtree(self.vault / "_meta", ignore_errors=True)
                shutil.rmtree(self.vault / ".git", ignore_errors=True)
                output = self.run_setup("vault")
                self.assertEqual("**/.obsidian/plugins/*/data.json" in (self.vault / ".gitignore").read_text(), adds)
                subprocess.run(output.split("history: ")[1], shell=True, capture_output=True)
                self.assertTrue(self.git("ls-files"))
                self.assertNotIn("plugins/ai", self.git("ls-files"))

    def test_it_warns_about_secrets_already_in_the_history(self):
        self.vault.mkdir()
        self.git("init", "-q")
        (self.vault / ".env").write_text("secret")
        self.git("add", "-A")
        self.git("commit", "-qm", "x")
        self.git("rm", "-q", ".env")
        self.git("commit", "-qm", "deleted, but still in the history")
        self.run_setup("vault")
        says = [n for _, n, _ in self.s.vault()]
        warning = next(k for k, n in enumerate(says) if "history" in n and ".env" in n)
        self.assertLess(warning, says.index("copy of the vault on GitHub"))

    def test_the_secrets_of_a_merged_branch_and_those_outside_the_vault(self):
        notes = self.home / "notes"
        for outside in (False, True):
            with self.subTest(outside=outside):
                if outside:
                    shutil.rmtree(self.vault)
                    (notes / "vault").mkdir(parents=True)
                    subprocess.run(["git", "init", "-q", str(notes)], check=True)
                    self.vault.symlink_to(notes / "vault")
                self.run_setup("vault")
                root = notes if outside else self.vault
                def git(*a):
                    subprocess.run(["git", "-C", str(root), *a], check=True, capture_output=True)
                git("add", "-A")
                git("commit", "-qm", "base", "--allow-empty")
                git("remote", "add", "origin", "https://github.com/ana/second-brain.git")
                git("update-ref", "refs/remotes/origin/main", "HEAD")
                git("checkout", "-qb", "branch")
                (root / "Café").mkdir()
                (root / "Café/.env").write_text("secret")
                git("add", "-f", "Café/.env")
                git("commit", "-qm", "x")
                git("rm", "-q", "Café/.env")
                git("commit", "-qm", "out")
                git("checkout", "-q", "-")
                git("merge", "-q", "--no-ff", "-m", "branch", "branch")
                git("branch", "-D", "branch")
                before = self.s.run
                with mock.patch.object(self.s, "run", lambda *c, **k: (True, "PRIVATE") if c[:3] == ("gh", "repo", "view") else before(*c, **k)):
                    says = list(self.s.vault())
                self.assertFalse([c for _, _, c in says if "push" in c])
                self.assertTrue([n for m, n, _ in says if m == self.s.NO and "Café/.env" in n])
                git("update-ref", "refs/remotes/origin/main", "HEAD")  # and one of a plugin, in the vault
                (self.vault / ".obsidian/plugins/ai").mkdir(parents=True)
                (self.vault / ".obsidian/plugins/ai/data.json").write_text("secret")
                self.git("add", "-f", ".obsidian/plugins/ai/data.json")
                git("commit", "-qm", "x")
                with mock.patch.object(self.s, "run", lambda *c, **k: (True, "PRIVATE") if c[:3] == ("gh", "repo", "view") else before(*c, **k)):
                    says = list(self.s.vault())
                    self.assertFalse([c for _, _, c in says if "push" in c])
                    self.assertTrue([n for m, n, _ in says if m == self.s.NO and "ai/data.json" in n])
                    git("update-ref", "refs/remotes/origin/main", "HEAD")  # already uploaded: the commit that takes it out can be uploaded
                    self.git("rm", "-q", "--cached", ".obsidian/plugins/ai/data.json")
                    git("commit", "-qm", "out")
                    self.assertTrue([c for _, _, c in self.s.vault() if "push" in c])

    def test_a_secret_in_another_folder(self):
        deep = self.vault / "Archive/old/.obsidian/plugins/ai/data.json"
        for previous in (False, True):  # about to enter, or already in git
            with self.subTest(previous=previous):
                shutil.rmtree(self.vault, ignore_errors=True)
                deep.parent.mkdir(parents=True)
                (self.vault / ".gitignore").write_text("/.env\n.obsidian/plugins/*/data.json\n")
                (self.vault / "_meta").mkdir()
                (self.vault / "_meta/taxonomy.md").write_text("x")
                deep.write_text("{}" if previous else "")
                self.git("init", "-q")
                self.git("add", "-A" if previous else ".gitignore")
                self.git("commit", "-qm", "x")
                deep.write_text("secret")
                (self.vault / "Projects/x").mkdir(parents=True)
                (self.vault / "Projects/x/.env").write_text("secret")
                says = lambda: [c for _, n, c in self.s.vault() if "about to enter" in n or "already in git" in n]
                first = says()[0]
                self.assertFalse([c for _, _, c in self.s.vault() if "add -A" in c])
                self.assertEqual(len(says()), 1 + previous)  # what's about to enter, in a single warning
                if previous:
                    subprocess.run(first.split("is a secret: ")[1].split(" && ")[0], shell=True, capture_output=True)
                self.run_setup("vault")
                self.git("add", "-A", ".")
                self.assertNotIn("data.json", self.git("ls-files"))
                self.assertNotIn("Projects/x/.env", self.git("ls-files"))
                self.git("commit", "-qm", "x")
                self.assertFalse(says())

    def test_an_example_env_is_not_a_secret(self):
        self.run_setup("vault")
        self.git("init", "-q")
        (self.vault / "web").mkdir()
        (self.vault / "web/.env.example").write_text("SECRET=")
        self.git("add", "-A", "-f")
        self.git("commit", "-qm", "x")
        self.assertFalse([n for _, n, _ in self.s.vault() if "secrets" in n])

    def test_a_history_that_could_not_be_checked_is_reported(self):
        self.run_setup("vault")
        before = self.s.run
        with mock.patch.object(self.s, "run", lambda *c, **k: (False, "") if "--full-history" in c else before(*c, **k)):
            self.assertTrue([n for m, n, _ in self.s.vault() if m == self.s.INFO and "too much to check" in n])

    def test_a_secret_that_changes_in_a_file_that_was_already_in_git(self):
        for outside in (False, True):  # also in a folder of another repo
            with self.subTest(outside=outside):
                if outside:
                    shutil.rmtree(self.vault)
                    (self.home / "notes/vault").mkdir(parents=True)
                    self.vault.symlink_to(self.home / "notes/vault")
                    subprocess.run(["git", "init", "-q", str(self.home / "notes")], check=True)
                else:
                    self.vault.mkdir()
                    self.git("init", "-q")
                (self.vault / "Café").mkdir()
                (self.vault / "Café/.env").write_text("old")
                self.git("add", "-A")
                self.git("commit", "-qm", "x")
                self.run_setup("vault")
                says = lambda: [c for m, n, c in self.s.vault() if m == self.s.INFO and "already in git: Café/.env" in n]
                self.assertFalse(says())
                (self.vault / "Café/.env").write_text("half done")
                self.git("add", "-A", "-f")
                (self.vault / "Café/.env").write_text("new")
                subprocess.run(says()[0].split("is a secret: ")[1].split(" && ")[0], shell=True, capture_output=True, check=True)
                self.assertFalse(says())
                self.git("add", "-A")
                self.git("commit", "-qm", "y")
                self.assertEqual((self.vault / "Café/.env").read_text(), "new")
                self.assertNotIn(".env", self.git("ls-files"))

    def test_in_a_new_one_it_does_not_warn_about_secrets(self):
        self.run_setup("vault")
        self.assertFalse([n for _, n, _ in self.s.vault() if "secrets" in n])

    def test_a_copy_that_cannot_be_looked_at_is_not_a_yes(self):
        self.run_setup("vault")
        self.git("remote", "add", "origin", "x")
        before, asked = self.s.run, []
        self.s.run = lambda *c, **k: (asked.append(c[3]), (True, "PRIVATE"))[1] if c[:3] == ("gh", "repo", "view") else before(*c, **k)
        for url, mark in (("git@gitlab.com:ana/x.git", self.s.INFO), ("https://GitHub.com/ana/x", self.s.YES), ("git@github-personal:ana/x.git", self.s.YES)):
            self.git("remote", "set-url", "origin", url)
            says = list(self.s.vault())
            self.assertEqual([m for m, n, _ in says if n.startswith("copy")], [mark], url)
            self.assertEqual(any("push" in c for _, _, c in says), mark == self.s.YES, url)
        self.assertEqual(asked, ["ana/x"] * 2)

    def test_it_does_not_propose_uploading_secrets_or_saving_in_a_public_repo(self):
        self.run_setup("vault")
        self.git("remote", "add", "origin", "https://github.com/ana/second-brain.git")
        before, sees = self.s.run, "PRIVATE"
        self.s.run = lambda *c, **k: (True, sees) if c[:3] == ("gh", "repo", "view") else before(*c, **k)
        self.assertTrue([c for _, _, c in self.s.vault() if "push" in c])
        (self.vault / ".env").write_text("secret")
        self.git("add", "-f", ".env")
        self.git("commit", "-qm", "x")
        says = list(self.s.vault())
        self.assertFalse([c for _, _, c in says if "push" in c])
        self.assertTrue([n for m, n, _ in says if m == self.s.NO and "aren't uploaded" in n and ".env" in n])
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")  # it was already uploaded: what follows doesn't carry it
        (self.vault / "Notes/a.md").write_text("x")
        self.assertTrue([c for _, _, c in self.s.vault() if " commit " in c])
        self.git("add", "Notes/a.md")
        self.git("commit", "-qm", "x")
        self.assertTrue([c for _, _, c in self.s.vault() if "push" in c])
        (self.vault / "Notes/a.md").write_text("y")
        sees = "PUBLIC"
        self.assertFalse([c for _, _, c in self.s.vault() if " commit " in c or "push" in c])

    def test_another_repo_inside_the_vault(self):
        self.run_setup("vault")
        subprocess.run(["git", "init", "-q", str(self.vault / "Projects/thesis")], check=True)
        self.assertTrue([n for m, n, _ in self.s.vault() if m == self.s.INFO and n.endswith(": thesis")])

    def test_it_warns_about_what_is_not_saved_and_what_was_not_uploaded(self):
        remote = self.home / "copy.git"
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
        self.run_setup("vault")
        missing = lambda: [(n, how) for m, n, how in self.s.vault() if m == self.s.NO]
        self.assertEqual(missing(), [])
        (self.vault / "People/Ana.md").write_text("x")
        self.git("remote", "add", "origin", str(remote))
        names = []
        while missing() and len(names) < 5:  # each command it proposes is enough to solve its part
            name, how = missing()[0]
            names.append(name)
            subprocess.run(how, shell=True, capture_output=True)
        self.assertEqual(names, ["save what's new in the vault in git (1)", "upload the vault's latest commits to the copy"])
        self.assertIn("People/Ana.md", subprocess.run(["git", "-C", str(remote), "ls-tree", "-r", "--name-only", "main"], capture_output=True, text=True).stdout)

    @unittest.skipUnless(sys.platform == "darwin", "launchd")
    def test_a_cleanup_that_points_to_another_folder(self):
        plists = self.home / "Library/LaunchAgents"
        plists.mkdir(parents=True)
        for path, mark in ((REPO / "scripts/weekly-cleanup.sh", self.s.YES), ("/old/path/scripts/weekly-cleanup.sh", self.s.NO)):
            (plists / "com.x.weekly-cleanup.plist").write_bytes(plistlib.dumps({"ProgramArguments": ["/bin/bash", str(path)]}))
            self.assertEqual([m for m, n, _ in self.s.planner() if "cleanup" in n], [mark])

    @unittest.skipUnless(sys.platform == "darwin", "launchd")
    def test_a_cleanup_installed_under_its_spanish_name(self):
        plists = self.home / "Library/LaunchAgents"
        plists.mkdir(parents=True)
        def install(name):
            (plists / f"com.x.{name}.plist").write_bytes(plistlib.dumps({"ProgramArguments": ["/bin/bash", str(REPO / f"scripts/{name}.sh")]}))
        says = lambda: [(m, c) for m, n, c in self.s.planner() if "cleanup" in n]
        install("limpieza-semanal")
        self.assertEqual([m for m, _ in says()], [self.s.NO, self.s.INFO])
        self.assertIn("install it again", says()[0][1])
        install("weekly-cleanup")  # and the old one is still loaded
        self.assertEqual([m for m, _ in says()], [self.s.YES, self.s.INFO])
        subprocess.run(says()[1][1].split("; ")[1], shell=True, check=True)
        self.assertEqual([m for m, _ in says()], [self.s.YES])
        self.assertTrue((plists / "com.x.weekly-cleanup.plist").exists())

    @unittest.skipUnless(sys.platform == "darwin", "launchd")
    def test_a_cleanup_with_its_spanish_name_that_runs_the_script_of_today(self):
        plists = self.home / "Library/LaunchAgents"
        plists.mkdir(parents=True)
        (plists / "com.x.limpieza-semanal.plist").write_bytes(plistlib.dumps({"ProgramArguments": ["/bin/bash", str(REPO / "scripts/weekly-cleanup.sh")]}))
        self.assertEqual([m for m, n, _ in self.s.planner() if "cleanup" in n], [self.s.YES])


class Agent(Base):
    def setUp(self):
        super().setUp()
        self.run_setup("vault")
        self.settings = self.claude / "settings.json"

    def test_without_a_vault_it_connects_nothing(self):
        (self.vault / "_meta/taxonomy.md").unlink()
        self.assertIn("The vault goes first", self.run_setup("agent"))
        self.assertEqual(self.code, 1)
        self.assertFalse(self.claude.exists())

    def test_it_connects_the_five_things(self):
        self.run_setup("agent")
        self.assertEqual((self.claude / "skills/intake").resolve(), REPO / ".claude/skills/intake")
        self.assertEqual(self.mcp[0][-1], str(self.vault))
        self.assertIn(str(REPO), (self.claude / "CLAUDE.md").read_text())
        self.assertEqual({m for m, *_ in self.s.agent()}, {self.s.YES})

    def test_twice_does_not_duplicate(self):
        self.run_setup("agent")
        before = self.snapshot()
        self.run_setup("agent")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(len(self.mcp), 1)

    def test_it_keeps_what_was_there_and_leaves_a_copy(self):
        self.claude.mkdir()
        old = {"model": "opus", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "afplay x"}]}]}}
        self.settings.write_text(json.dumps(old))
        (self.claude / "CLAUDE.md").write_text("# My own\n")
        self.run_setup("agent")
        new = json.loads(self.settings.read_text())
        self.assertEqual(new["model"], "opus")
        self.assertEqual(new["hooks"]["Stop"][0], old["hooks"]["Stop"][0])
        self.assertEqual(len(new["hooks"]["Stop"]), 2)
        self.assertEqual([json.loads(p.read_text()) for p in self.claude.glob("settings.json.*.bak")], [old])
        self.assertEqual([p.read_text() for p in self.claude.glob("CLAUDE.md.*.bak")], ["# My own\n"])
        self.assertTrue((self.claude / "CLAUDE.md").read_text().startswith("# My own\n"))

    def test_if_the_repo_moved_it_fixes_it(self):
        self.run_setup("agent")
        md, old = self.claude / "CLAUDE.md", "/old/path/repo"
        md.write_text(md.read_text().replace(str(REPO), old).replace("- `workflow.md`", "- `mine.md`: my own.\n- `workflow.md`") + f"\noutside {old}\n")
        self.settings.write_text(self.settings.read_text().replace(str(REPO), old))
        for link, target in ((self.claude / "skills/intake", f"{old}/.claude/skills/intake"), (self.vault / "life-planner", old)):
            link.unlink()
            link.symlink_to(target)
        self.assertEqual([m for m, *_ in self.s.agent()].count(self.s.NO), 3)  # skills, hook and CLAUDE.md
        self.assertIn(self.s.NO, [m for m, n, _ in self.s.vault() if "planner" in n])
        self.run_setup("vault")
        self.run_setup("agent")
        self.assertEqual({m for m, *_ in self.s.agent()}, {self.s.YES})
        self.assertEqual((self.vault / "life-planner").resolve(), REPO)
        self.assertEqual(len(json.loads(self.settings.read_text())["hooks"]["Stop"]), 1)
        self.assertIn("- `mine.md`: my own.", md.read_text())
        self.assertIn(f"outside {old}", md.read_text())  # outside the section it touches nothing

    def test_one_installed_when_the_repo_was_in_spanish(self):
        self.run_setup("agent")
        md, skills = self.claude / "CLAUDE.md", self.claude / "skills"
        renamed = {"intake": "entrada", "overview": "panorama", "transcribe-audio": "escuchar-audios"}
        for new, old in renamed.items():
            (skills / new).unlink()
            (skills / old).symlink_to(REPO / ".claude/skills" / old)
            md.write_text(md.read_text().replace(f"`{new}`", f"`{old}`"))
        self.settings.write_text(self.settings.read_text().replace("vault-up-to-date.py", "vault-al-dia.py"))
        says = lambda mark: [(n, c) for m, n, c in self.s.agent() if m == mark]
        self.assertEqual([c for _, c in says(self.s.NO)], ["missing intake, overview, transcribe-audio: python3 scripts/setup.py agent", "python3 scripts/setup.py agent"])
        self.run_setup("agent")
        self.assertEqual(says(self.s.NO), [])
        self.assertEqual(len(json.loads(self.settings.read_text())["hooks"]["Stop"]), 1)  # the one that led nowhere, fixed
        self.assertIn("vault-up-to-date.py", self.settings.read_text())
        links, names = says(self.s.INFO)  # what `agent` doesn't touch, it says how to fix
        self.assertIn("entrada (now intake), panorama (now overview), escuchar-audios (now transcribe-audio)", links[0])
        self.assertIn("entrada (now intake), panorama (now overview)", names[0])
        self.assertIn(str(md), names[1])
        subprocess.run(links[1].split("delete them: ")[1], shell=True, check=True)
        for new, old in renamed.items():
            md.write_text(md.read_text().replace(f"`{old}`", f"`{new}`"))
        self.assertEqual({m for m, *_ in self.s.agent()}, {self.s.YES})
        self.assertEqual(sorted(p.name for p in skills.iterdir()), sorted(self.s.SKILLS))

    def test_old_names_that_lead_to_the_skills_of_today_are_enough(self):
        self.run_setup("agent")
        skills = self.claude / "skills"
        for new, old in (("intake", "entrada"), ("overview", "panorama")):
            (skills / new).unlink()
            (skills / old).symlink_to(REPO / ".claude/skills" / new)
        self.assertEqual({m for m, *_ in self.s.agent()}, {self.s.YES})
        self.run_setup("agent")  # and it doesn't link them twice
        self.assertFalse((skills / "intake").exists())

    def test_links_with_a_prefix_to_skills_that_were_renamed(self):
        self.run_setup("agent")
        for folder in (self.claude, self.home / ".codex"):
            (folder / "skills").mkdir(parents=True, exist_ok=True)
            (folder / "skills/life-planner-capturador").symlink_to(REPO / ".claude/skills/capturador")
            (folder / "skills/life-planner-capturer").symlink_to(REPO / ".claude/skills/capturer")
        said = [(n, c) for m, n, c in self.s.agent() if m == self.s.INFO]
        self.assertEqual([n for n, _ in said], ["2 more links to skills that lead nowhere now: life-planner-capturador"])
        subprocess.run(said[0][1].split("if they were for this repo: ")[1], shell=True, check=True)
        self.assertEqual({m for m, *_ in self.s.agent()}, {self.s.YES})
        self.assertTrue((self.home / ".codex/skills/life-planner-capturer").exists())

    def test_a_skill_of_theirs_with_an_old_name_is_not_a_leftover(self):
        self.run_setup("agent")
        (self.claude / "skills/panorama").mkdir()
        (self.claude / "skills/panorama/SKILL.md").write_text("mine")
        (self.claude / "skills/entrada").symlink_to("/external/disk/my-entrada")
        with open(self.claude / "CLAUDE.md", "a") as f:
            f.write("\nMy skill `panorama`.\n")
        self.assertEqual({m for m, *_ in self.s.agent()}, {self.s.YES})

    def test_a_claude_md_that_names_something_else_gets_the_section(self):
        self.claude.mkdir()
        (self.claude / "CLAUDE.md").write_text("Repo: ~/code/second-brain-system\n")
        self.run_setup("agent")
        self.assertIn(self.s.MARK, (self.claude / "CLAUDE.md").read_text())

    def test_a_broken_settings_file_is_left_alone(self):
        self.claude.mkdir()
        self.settings.write_text("{ this is not json")
        said = lambda: [n for m, n, _ in self.s.agent() if m == self.s.NO and "settings.json" in n]
        self.assertIn("isn't valid JSON", said()[0])
        for text, words in (("{ }", ""), ("\n", ""), ("{\n}\n", ""), ("[]", "has to be a JSON object"), ("null", "has to be a JSON object")):
            self.settings.write_text(text)
            self.assertEqual([words in n for n in said()], [True] if words else [], text)
        self.settings.chmod(0)
        self.assertIn("can't be read", said()[0])
        self.settings.chmod(0o600)
        self.settings.write_text("{ this is not json")
        self.run_setup("agent")
        self.assertEqual(self.code, 1)
        self.assertEqual(self.settings.read_text(), "{ this is not json")

    def test_a_settings_file_with_odd_shapes(self):
        self.claude.mkdir()
        for hooks, works in ((None, True), ([], True), ({"Stop": None}, True), ({"Stop": [None, {"hooks": [{"command": None}, {"command": "[ -f 'x ] || exit 0; exec python3 x"}]}]}, True),
                             ({"Stop": 5}, False), ({"Stop": {"a": 1}}, False), ("x", False)):
            with self.subTest(hooks):
                text = json.dumps({"hooks": hooks})
                self.settings.write_text(text)
                self.run_setup()  # looking doesn't crash either
                self.run_setup("agent")
                self.assertEqual(self.code, 0 if works else 1)
                self.assertTrue((self.claude / "CLAUDE.md").exists())  # the rest goes on
                if works:
                    self.assertEqual({m for m, *_ in self.s.agent()}, {self.s.YES})
                else:  # the mail rules go in anyway
                    self.assertEqual(json.loads(self.settings.read_text()), {"hooks": hooks, "permissions": {"deny": list(self.s.MAIL)}})
                    self.settings.write_text(text)
                    self.run_setup("agent", "--skip", "mail")
                    self.assertEqual((self.code, self.settings.read_text()), (1, text))

    def test_it_keeps_the_permissions_and_respects_a_read_only_one(self):
        self.claude.mkdir()
        self.settings.write_text("{}")
        for mode in (0o600, 0o640):
            self.settings.write_text("{}")
            self.settings.chmod(mode)
            self.run_setup("agent")
            self.assertEqual(stat.S_IMODE(self.settings.stat().st_mode), mode)
        self.assertEqual(stat.S_IMODE((self.claude / "CLAUDE.md").stat().st_mode), 0o644)
        for file, text in ((self.settings, "{}"), (self.claude / "CLAUDE.md", "my own")):
            file.write_text(text)
            file.chmod(0o444)
            self.assertIn("read-only", self.run_setup("agent"))
            self.assertEqual((self.code, file.read_text()), (1, text))

    def test_nobody_else_reads_the_secrets_while_it_writes(self):
        self.claude.mkdir()
        self.settings.write_text("{}")
        self.settings.chmod(0o600)
        seen, real = [], Path.chmod
        def chmod(tmp, mode, **k):  # it's written and hasn't taken the original's permissions yet
            seen.append((tmp.name, stat.S_IMODE(tmp.stat().st_mode), self.settings.read_text()))
            return real(tmp, mode, **k)
        with mock.patch.object(Path, "chmod", chmod):
            self.run_setup("agent", "--skip", "claude-md")
        self.assertEqual([(n[:14], *v) for n, *v in seen], [("settings.json.", 0o600, "{}")])  # until the last step, the old one is whole

    def test_with_two_copies_of_the_repo_it_does_not_remind_twice(self):
        self.run_setup("agent")
        for name in ("vault-up-to-date.py", "vault-al-dia.py"):  # the other copy can be from when it was in Spanish
            with self.subTest(name):
                other = self.home / f"another copy {name}"
                (other / "scripts").mkdir(parents=True)
                (other / "scripts" / name).write_text("")
                (other / "state").mkdir()
                md, settings = self.claude / "CLAUDE.md", json.loads(self.settings.read_text())
                md.write_text(md.read_text().replace(str(REPO), str(other)))
                settings["hooks"]["Stop"][0]["hooks"][0]["command"] = f"exec python3 {shlex.quote(str(other / 'scripts' / name))} hook"
                self.settings.write_text(json.dumps(settings))
                before = self.snapshot()
                self.run_setup("agent")
                self.assertEqual(self.snapshot(), before)

    def test_what_still_uses_another_copy_of_the_repo(self):
        other = self.home / "code/cc life planner"
        for name in ("viewer/serve.js", "scripts/drive-sync.sh", "scripts/vault-al-dia.py", "scripts/limpieza-semanal.sh",
                     *(f".claude/skills/{s}/SKILL.md" for s in ("entrada", "second-brain", "capturador"))):
            (other / name).parent.mkdir(parents=True, exist_ok=True)
            (other / name).write_text("")
        self.run_setup("agent")
        md, skills = self.claude / "CLAUDE.md", self.claude / "skills"
        self.assertEqual({m for m, *_ in self.s.agent()}, {self.s.YES})
        md.write_text(md.read_text().replace(str(REPO), str(other)))
        settings = json.loads(self.settings.read_text())
        script = shlex.quote(str(other / "scripts/vault-al-dia.py"))
        settings["hooks"]["Stop"][0]["hooks"][0]["command"] = f"[ -f {script} ] || exit 0; exec python3 {script} hook"
        self.settings.write_text(json.dumps(settings))
        for link, target in ((self.vault / "life-planner", other), (skills / "entrada", other / ".claude/skills/entrada"),
                             (skills / "second-brain", other / ".claude/skills/second-brain"),
                             (self.home / ".codex/skills/life-planner-capturador", other / ".claude/skills/capturador")):
            link.parent.mkdir(parents=True, exist_ok=True)
            link.unlink(missing_ok=True)
            link.symlink_to(target)
        pieces = ["the reminder when closing", "your CLAUDE.md", "the vault's link to the planner"]
        if sys.platform == "darwin":
            plists = self.home / "Library/LaunchAgents"
            plists.mkdir(parents=True)
            (plists / "com.x.limpieza-semanal.plist").write_bytes(plistlib.dumps({"ProgramArguments": ["/bin/bash", str(other / "scripts/limpieza-semanal.sh")]}))
            pieces.append("the Sunday cleanup")
        pieces += ["the skill entrada", "the skill second-brain", "the skill life-planner-capturador"]
        says = lambda: [(n, c) for m, n, c in self.s.agent() if "another copy" in n]
        self.s.has_data = lambda: False
        self.assertNotIn("mv ", says()[0][1])  # setting aside the only copy of the data, no
        self.s.has_data = lambda: True
        self.s.newer_there = lambda root: ["state/tasks.md"]
        self.assertIn("newer data: state/tasks.md. Bring it first", says()[0][1])
        self.s.newer_there = lambda root: []
        said = says()
        self.assertEqual([n for n, _ in said], [f"what still uses another copy of this repo, {other}: {', '.join(pieces)}"])
        # what it proposes is enough: with that folder set aside, the rest already knows how to fix itself
        subprocess.run(said[0][1].split("set that folder aside: ")[1].split(" && ")[0], shell=True, check=True)
        self.run_setup("vault")
        self.run_setup("agent")
        self.assertEqual([n for m, n, _ in self.s.agent() if m == self.s.NO or "another copy" in n], [])
        self.assertEqual((self.vault / "life-planner").resolve(), REPO)
        self.assertEqual((skills / "second-brain").resolve(), REPO / ".claude/skills/second-brain")
        dead = [c for m, n, c in self.s.agent() if "lead nowhere" in n]
        self.assertIn(".codex/skills/life-planner-capturador", dead[0])
        subprocess.run(dead[0].split("if they were for this repo: ")[1], shell=True, check=True)
        self.assertEqual([n for _, n, _ in self.s.agent() if "lead nowhere" in n], [])
        self.assertIn(str(REPO / "scripts/vault-up-to-date.py"), self.settings.read_text())
        self.assertIn(f"`{REPO}/state/tasks.md`", md.read_text())

    def test_what_the_other_copy_has_and_this_one_does_not(self):
        here, there = self.home / "here", self.home / "there"
        self.s.REPO = here
        for root, files in ((here, {"state/tasks.md": 50, "state/goals.md": 50, "state/intake.json": 90, "log/2026-12-30.json": 80}),
                            (there, {"state/tasks.md": 60, "state/goals.md": 51, "state/entrada.json": 70, "state/.DS_Store": 99, "log/2026-12-29.json": 40})):
            for name, when in files.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text("x")
                os.utime(root / name, (when, when))
        self.assertEqual(self.s.newer_there(there), ["state/tasks.md", "log/2026-12-29.json"])
        self.assertEqual(self.s.newer_there(here.with_name("nothing")), [])

    def test_a_worktree_is_not_another_copy(self):
        main, tree = self.home / "main", self.home / "tree"
        for name in ("viewer/serve.js", "scripts/drive-sync.sh"):
            (main / name).parent.mkdir(parents=True)
            (main / name).write_text("")
        git = lambda *a: subprocess.run(["git", "-C", str(main), "-c", "user.name=x", "-c", "user.email=x@example.com", *a], check=True, capture_output=True)
        git("init", "-q")
        self.s.REPO = tree
        self.assertEqual(self.s.other_copy(main / "scripts"), main.resolve())
        git("add", "-A")
        git("commit", "-qm", "x")
        git("worktree", "add", "-q", str(tree))
        self.assertIsNone(self.s.other_copy(main / "scripts"))

    def test_a_hook_by_hand_whose_script_is_gone(self):
        self.run_setup("agent")
        gone = shlex.quote(str(self.home / "old/scripts/vault-al-dia.py"))
        theirs = [("python3 scripts/vault-al-dia.py", 0), ('python3 "$CLAUDE_PROJECT_DIR"/scripts/vault-al-dia.py', 0),  # each project's own: not ours to judge
                  (f"python3 mine.py; python3 {gone} hook", 1), (f"[ -f {gone} ] || exit 0; echo hi; exec python3 {gone} hook", 1)]
        ours = [f"python3 {gone} hook", f"exec /usr/bin/python3 {gone}", f"/usr/bin/env python3 -u {gone} hook", f"[ -f {gone} ] || exit 0; exec python3 {gone} hook"]
        for command, warnings in (*theirs, *((c, None) for c in ours)):
            with self.subTest(command):
                settings = json.loads(self.settings.read_text())
                settings["hooks"]["Stop"] = [{"hooks": [{"type": "command", "command": command}]}]
                self.settings.write_text(json.dumps(settings))
                self.run_setup("agent")
                now = [h["command"] for g in json.loads(self.settings.read_text())["hooks"]["Stop"] for h in g["hooks"]]
                self.assertEqual(command in now, warnings is not None)
                self.assertIn(str(REPO / "scripts/vault-up-to-date.py"), now[-1])
                self.assertEqual(len([n for _, n, _ in self.s.agent() if "a hook of yours runs" in n]), warnings or 0)
        settings = json.loads(self.settings.read_text())  # next to one that works, `agent` doesn't touch it: it has to be said
        settings["hooks"]["Stop"].append({"hooks": [{"type": "command", "command": ours[0]}]})
        self.settings.write_text(json.dumps(settings))
        self.assertEqual(len([n for _, n, _ in self.s.agent() if "a hook of yours runs" in n]), 1)

    def test_a_renamed_skill_whose_folder_survives_empty(self):
        other = self.home / "moved"
        (other / ".claude/skills/panorama/__pycache__").mkdir(parents=True)
        self.run_setup("agent")
        (self.claude / "skills/panorama").symlink_to(other / ".claude/skills/panorama")
        self.assertIn("links to skills that have another name now: panorama (now overview)", [n for m, n, _ in self.s.agent() if m == self.s.INFO])

    def test_a_path_with_a_tilde_is_left_alone(self):
        self.run_setup("agent")
        md = self.claude / "CLAUDE.md"
        (self.home / "repo").symlink_to(REPO)
        md.write_text(md.read_text().replace(str(REPO), "~/repo"))
        before = md.read_text()
        self.run_setup("agent")
        self.assertEqual(md.read_text(), before)

    def test_someone_elses_broken_link_in_skills_is_left_alone(self):
        (self.claude / "skills").mkdir(parents=True)
        (self.claude / "skills/intake").symlink_to("/external/disk/my-intake")
        self.assertIn("leaving it alone", self.run_setup("agent"))
        self.assertEqual(os.readlink(self.claude / "skills/intake"), "/external/disk/my-intake")

    def test_if_it_cannot_write_claude_md_the_old_one_stays(self):
        self.claude.mkdir()
        (self.claude / "CLAUDE.md").write_text("# My own\n")
        with mock.patch.object(self.s.tempfile, "mkstemp", side_effect=OSError("full")):
            self.assertIn("claude-md: couldn't do it", self.run_setup("agent"))
        self.assertEqual(self.code, 1)
        self.assertEqual((self.claude / "CLAUDE.md").read_text(), "# My own\n")

    def test_claude_md_keeps_its_line_breaks_and_another_encoding_is_left_alone(self):
        self.claude.mkdir()
        md = self.claude / "CLAUDE.md"
        md.write_bytes(b"one\r\ntwo\r\n")
        self.run_setup("agent")
        self.assertTrue(md.read_bytes().startswith(b"one\r\ntwo\r\n"))
        self.assertNotRegex(md.read_bytes(), rb"[^\r]\n")
        md.write_bytes("café".encode("latin-1"))
        self.assertIn("UTF-8", self.run_setup("agent"))
        self.assertEqual(md.read_bytes(), "café".encode("latin-1"))

    def test_another_configuration_folder(self):
        other = self.home / "claude-work"
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(other)}):
            r = subprocess.run([sys.executable, str(REPO / "scripts/setup.py"), "agent", "--skip", "mcp"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((other / "settings.json").exists() and (other / "skills/intake").exists())
        self.assertFalse(self.claude.exists())

    def test_it_recognizes_the_mcp_under_another_name(self):
        (self.home / ".claude.json").write_text(json.dumps({"mcpServers": {"notes": {"args": ["x", f"{self.vault}/"]}}}))
        self.run_setup("agent")
        self.assertEqual(self.mcp, [])

    def test_a_linked_settings_file_stays_linked(self):
        self.claude.mkdir()
        real = self.home / "dotfiles.json"
        real.write_text("{}")
        self.settings.symlink_to(real)
        self.run_setup("agent")
        self.assertTrue(self.settings.is_symlink())
        self.assertIn("Stop", json.loads(real.read_text())["hooks"])

    def test_a_settings_file_that_cannot_be_written_as_it_is(self):
        self.claude.mkdir()
        self.settings.write_text('{"a": "\\ud83d", "disableAllHooks": true}')
        self.run_setup("agent")
        self.assertEqual(self.code, 0)
        d = json.loads(self.settings.read_text())
        self.assertEqual((d["a"], "Stop" in d["hooks"]), ("\ud83d", True))
        self.assertIn("the hooks are turned off", [n for m, n, _ in self.s.agent() if m == self.s.NO])
        self.settings.unlink()
        self.settings.symlink_to(self.settings)
        self.run_setup("agent", "--skip", "skills")
        self.assertEqual(self.code, 1)
        self.assertTrue(self.settings.is_symlink())

    def test_it_does_not_overwrite_a_skill_with_the_same_name(self):
        other = self.claude / "skills/intake"
        other.mkdir(parents=True)
        (other / "SKILL.md").write_text("mine")
        self.assertIn("leaving it alone", self.run_setup("agent"))
        self.assertEqual((other / "SKILL.md").read_text(), "mine")
        self.assertEqual([(m, n) for m, n, _ in self.s.agent() if "skills" in n], [(self.s.INFO, "skills that aren't this repo's: intake")])

    def test_it_recognizes_a_hook_called_through_a_link(self):
        self.claude.mkdir()
        link = self.home / "guard.py"
        link.symlink_to(REPO / "scripts/vault-up-to-date.py")
        q = shlex.quote(str(link))
        self.settings.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [{"command": f"[ -f {q} ] || exit 0; exec python3 {q} hook"}]}]}}))
        self.run_setup("agent")
        self.assertEqual(len(json.loads(self.settings.read_text())["hooks"]["Stop"]), 1)

    def test_the_gmail_connector_does_not_send_or_delete(self):
        # the 30 that gmailmcp.googleapis.com publishes and the 3 only seen with an account (2027-01-01): delete_* and download_*.
        # The second account arrives with a few letters at the end.
        stay = ("create_draft list_drafts get_draft get_thread get_message search_threads unlabel_thread "
                "list_labels update_message_labels unlabel_message create_label list_filters download_gmail_attachment").split()
        go = ("send_message reply forward trash_thread untrash_thread mark_thread_spam unmark_thread_spam trash_message "
              "untrash_message mark_message_spam unmark_message_spam create_filter "
              "apply_sensitive_thread_label apply_sensitive_message_label label_thread label_message update_label update_draft "
              "delete_draft delete_label").split()
        self.run_setup("agent")
        rules = json.loads(self.settings.read_text())["permissions"]["deny"]
        for account in ("claude_ai_Gmail", "claude_ai_Gmail_1a2b3c4d"):
            gone = {x for x in stay + go if any(fnmatch.fnmatchcase(f"mcp__{account}__{x}", r) for r in rules)}
            self.assertEqual(gone, set(go))
        self.assertFalse([x for x in ("mcp__claude_ai_Google_Calendar__create_event", "mcp__other__send_message", "SendMessage")
                          if any(fnmatch.fnmatchcase(x, r) for r in rules)])

    def test_the_mail_rules_are_added_to_the_ones_already_there(self):
        self.claude.mkdir()
        for permissions, before in (({"allow": ["Read"], "deny": ["Read(./.env)", self.s.MAIL[0]]}, ["Read(./.env)", self.s.MAIL[0]]),
                                    ({"deny": None}, []), (None, []), ([], [])):
            with self.subTest(permissions):
                self.settings.write_text(json.dumps({"permissions": permissions}))
                self.assertIn(self.s.NO, [m for m, n, _ in self.s.agent() if "Gmail" in n])
                self.run_setup("agent", "--skip", "hooks")
                new = json.loads(self.settings.read_text())
                self.assertEqual(new["permissions"]["deny"], before + [r for r in self.s.MAIL if r not in before])
                self.assertEqual(new["permissions"].get("allow"), (permissions or {}).get("allow"))
                self.assertNotIn("hooks", new)
        for permissions in ("x", {"deny": "Read"}, {"deny": {"a": 1}}):
            with self.subTest(permissions):
                text = json.dumps({"permissions": permissions})
                self.settings.write_text(text)
                self.run_setup()  # looking doesn't crash either
                self.run_setup("agent")
                self.assertEqual((self.code, json.loads(self.settings.read_text())["permissions"]), (1, permissions))
                self.settings.write_text(text)
                self.run_setup("agent", "--skip", "mail")  # and the hooks go in anyway
                self.assertEqual((self.code, sorted(json.loads(self.settings.read_text())["hooks"])), (0, ["PostToolUse", "Stop"]))

    def test_a_claude_code_that_ignores_the_rules(self):
        self.run_setup("agent")
        for self.version, mark in (("2.1.165 (Claude Code)", self.s.NO), ("2.0.999", self.s.NO), ("2.1.166 (Claude Code)", self.s.YES),
                                   ("2.2.0", self.s.YES), ("10.0.0", self.s.YES), ("", self.s.YES)):
            with self.subTest(self.version):
                self.assertEqual([(m, "claude update" in how) for m, n, how in self.s.agent() if "Gmail" in n], [(mark, True)])

    def test_skip_mail(self):
        self.run_setup("agent", "--skip", "mail")
        self.assertEqual(list(json.loads(self.settings.read_text())), ["hooks"])

    def test_skip(self):
        self.run_setup("agent", "--skip", "hooks", "--skip", "mail", "--skip", "mcp", "--skip", "claude-md")
        self.assertTrue((self.claude / "skills/intake").exists())
        self.assertFalse(self.settings.exists() or self.mcp or (self.claude / "CLAUDE.md").exists())

    def test_dry_run_does_not_write(self):
        before = self.snapshot()
        self.assertIn("+ hook Stop", self.run_setup("agent", "--dry-run"))
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(self.claude.exists() or self.mcp)

    def test_the_installed_hooks_run(self):
        self.run_setup("agent")
        h = json.loads(self.settings.read_text())["hooks"]
        stop, edit = h["Stop"][0]["hooks"][0]["command"], h["PostToolUse"][0]["hooks"][0]["command"]
        r = subprocess.run(["sh", "-c", stop], input="{}", capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        for name in ("Edit", "Write", "mcp__second-brain__patch_note"):
            self.assertTrue(re.fullmatch(h["PostToolUse"][0]["matcher"], name), name)
        self.assertFalse(re.fullmatch(h["PostToolUse"][0]["matcher"], "mcp__second-brain__read_note"))
        self.assertTrue(all(g[0]["hooks"][0]["timeout"] for g in h.values()))
        no_python = subprocess.run(["/bin/sh", "-c", stop], input="{}", capture_output=True, text=True, env={"PATH": "/nothing"})
        self.assertEqual(no_python.returncode, 0)
        rule = self.vault / "Brain/Conventions/workflow.md"
        event = json.dumps({"tool_input": {"file_path": str(rule)}})
        self.assertEqual(subprocess.run(["sh", "-c", edit], input=event, capture_output=True, text=True).returncode, 0)
        rule.write_text(rule.read_text() + "- Case 2026-01-02: something.\n")
        r = subprocess.run(["sh", "-c", edit], input=event, capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("holds a date", r.stderr)
        (self.vault / "_meta/scripts/check_conventions.py").unlink()  # if it moved, it doesn't break the session
        self.assertEqual(subprocess.run(["sh", "-c", edit], input=event, capture_output=True, text=True).returncode, 0)


class NewMac(Base):
    """Claude Code's installer leaves it in ~/.local/bin, which isn't in the PATH yet."""

    def setUp(self):
        super().setUp()
        self.program = self.home / ".local/bin/claude"
        self.program.parent.mkdir(parents=True)
        self.program.write_text("#!/bin/sh\necho works\n")
        self.program.chmod(0o755)
        env = mock.patch.dict(os.environ, {"PATH": "/usr/bin:/bin", "SHELL": "/bin/zsh"})
        env.start()
        self.addCleanup(env.stop)

    def line(self, output):
        return next(x for x in output.splitlines() if "Claude Code" in x and "onboarding" not in x)

    def test_what_it_proposes_is_enough(self):
        line = self.line(self.run_setup())
        self.assertIn(self.s.NO, line)
        self.assertNotIn("install.sh", line)
        zsh = shutil.which("zsh")
        if not zsh:
            self.skipTest("no zsh")
        env = {**os.environ, "ZDOTDIR": str(self.home)}
        subprocess.run([zsh, "-fc", line.split("terminal: ")[1]], env=env, check=True)
        another = subprocess.run([zsh, "-ic", "claude"], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertIn("works", another.stdout)

    def test_if_not_installed_it_proposes_installing_it(self):
        self.program.unlink()
        self.assertIn("install.sh", self.line(self.run_setup()))

    def test_the_profile_is_the_one_of_their_shell(self):
        for shell, profile in (("/bin/zsh", ">> ~/.zshrc"), ("/bin/bash", ">> ~/.bash"), ("/opt/homebrew/bin/fish", "add ~/.local/bin")):
            with self.subTest(shell), mock.patch.dict(os.environ, {"SHELL": shell}):
                self.assertIn(profile, self.line(self.run_setup()))

    def test_the_mcp_is_added_anyway(self):
        self.run_setup("vault")
        self.run_setup("agent")
        self.assertEqual(self.mcp[0][0], str(self.program))
        self.assertEqual(self.code, 0)


class Status(Base):
    def test_it_does_not_show_secrets(self):
        (self.home / ".claude.json").write_text(json.dumps({"mcpServers": {"x": {"args": ["--token", "SECRET"], "env": {"K": "SECRET"}}}}))
        self.claude.mkdir()
        (self.claude / "settings.json").write_text(json.dumps({"env": {"KEY": "SECRET"}, "hooks": {"Stop": [{"hooks": [{"command": "x SECRET"}]}]}}))
        self.assertNotIn("SECRET", self.run_setup())
        self.run_setup("vault")
        self.assertNotIn("SECRET", self.run_setup("agent"))

    def test_it_does_not_write(self):
        before = self.snapshot()
        self.run_setup()
        self.assertFalse((self.home / ".wacli").exists())
        self.assertEqual({k: v for k, v in self.snapshot().items() if k in before}, before)
        self.assertFalse(self.vault.exists() or self.claude.exists())


class Conventions(Base):
    def test_every_limit(self):
        self.run_setup("vault")
        rule = self.vault / "Brain/Conventions/workflow.md"
        for text, what in (("- Case: something.", "holds a case"), ("- Caso: algo.", "holds a case"), ('- Because *"that is how they said it"*.', "holds a quote"),
                           ("- On 2026-01-02.", "holds a date"), ("- " + "x" * 1200, "characters"), ("- short\n" * 4000, "bytes")):
            rule.write_text(text + "\n")
            r = subprocess.run([sys.executable, str(self.vault / "_meta/scripts/check_conventions.py")], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1, what)
            self.assertIn(what, r.stdout)
        rule.write_bytes("- café\n".encode("latin-1"))
        self.assertEqual(subprocess.run([sys.executable, str(self.vault / "_meta/scripts/check_conventions.py")], capture_output=True).returncode, 0)


class Links(Base):
    def test_broken_ambiguous_and_what_is_not_a_link(self):
        self.run_setup("vault")
        for path, text in {"Notes/a.md": "[[not-there]] and `[[code]]`\n```\n[[block]]\n```\n| [[Ana Pérez\\|Ana]] | [[#here]] |\n<!-- [[an example]]\n[[another]] -->",
                           "People/Ana Pérez.md": "[[double]] [[Notes/a]] [[ana pérez]]", "Notes/double.md": "", "Meetings/double.md": "",
                           "Notes/Jose\u0301.md": "", "Notes/z.md": "[[José]] [[Notes/José]]"}.items():
            (self.vault / path).write_text(text)
        (self.vault / "Notes/link.md").symlink_to("/not/here.md")
        r = subprocess.run([sys.executable, str(self.vault / "_meta/scripts/check-links.py")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout.splitlines(), ["Notes/a.md:1 -> [[not-there]]", "AMBIGUOUS People/Ana Pérez.md:1 -> [[double]]", "broken: 1 | ambiguous: 1"])


if __name__ == "__main__":
    unittest.main()
