"""The gate at a pretend time, and the whole run with fake claude, drive-sync and osascript."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "weekly-cleanup.sh"
SUNDAY = "2026-12-20 06:01"

FAKE_CLAUDE = r"""#!/bin/bash
echo x >> "$RECORD/claude"
printf '%s\n' "$@" > "$RECORD/args"
cat > "$RECORD/assignment"
[ -f "$RECORD/claude-fails" ] && { echo "out of quota" >&2; exit 1; }
cat "$RECORD/answer.json"
"""
FAKE_DRIVE = r"""#!/bin/bash
echo "$1" >> "$RECORD/drive"
[ -f "$RECORD/fails-$1" ] && exit 2
exit 0
"""
FAKE_OSASCRIPT = r"""#!/bin/bash
echo "${@: -2}" >> "$RECORD/notifications"
"""


def epoch(time):
    return subprocess.run(["/bin/date", "-j", "-f", "%Y-%m-%d %H:%M:%S", time + ":00", "+%s"], check=True,
                          env={"TZ": "Europe/Lisbon"}, capture_output=True, text=True).stdout.strip()


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.repo, self.rec, self.cache = self.dir / "repo", self.dir / "rec", self.dir / "cache"
        for p in (self.repo / "scripts", self.repo / "reviews", self.rec, self.cache, self.dir / "code/r/.git"):
            p.mkdir(parents=True)
        shutil.copytree(HERE / "fixtures/state", self.repo / "state")
        for f in ("check-tasks.py", "vocabulary.py"):
            shutil.copy(HERE.parent / f, self.repo / "scripts")
        shutil.copy(HERE.parents[1] / "vocabulary.json", self.repo)
        # the check, with no network
        real = self.repo / "scripts/check-tasks.py"
        real.write_text(real.read_text().replace("a.no_gh else Gh()", "True else Gh()"))
        self.zone("Europe/Lisbon")
        self.executable(self.repo / "scripts/drive-sync.sh", FAKE_DRIVE)
        self.claude = self.executable(self.dir / "claude", FAKE_CLAUDE)
        self.osa = self.executable(self.dir / "osascript", FAKE_OSASCRIPT)
        self.answer("## To close\n1. `ms-fine`, fine-due-today, fine-other, fine-wait, ms-bad, bad-overdue, "
                    "bad-wait, bad-cite, bad-depends, bad-no-date, ms-no-closing, no-repo, "
                    "bad-same-wait, ms-no-closing-decided")

    def zone(self, name, key="cleanup_timezone"):
        (self.repo / "state/config.json").write_text(json.dumps({key: name}))

    def executable(self, path, text):
        path.write_text(text)
        path.chmod(0o755)
        return path

    def answer(self, text, **extra):
        (self.rec / "answer.json").write_text(json.dumps(dict({"result": text, "is_error": False}, **extra)))

    def set_mark(self, time):
        (self.cache / "last").write_text(epoch(time) + "\n")

    def mark(self):
        f = self.cache / "last"
        return f.read_text().strip() if f.exists() else None

    def run_script(self, time, *args, tz="America/Argentina/Buenos_Aires"):
        env = {"HOME": str(self.dir), "PATH": "/usr/bin:/bin", "TZ": tz, "RECORD": str(self.rec),
               "CLEANUP_NOW": time, "CLEANUP_REPO": str(self.repo), "CLEANUP_CACHE": str(self.cache),
               "CLEANUP_LOG": str(self.dir / "log"), "CLEANUP_CLAUDE": str(self.claude),
               "CLEANUP_OSASCRIPT": str(self.osa), "CLEANUP_CODE": str(self.dir / "code"),
               "CLEANUP_VAULT": str(self.dir / "vault")}
        return subprocess.run(["/bin/bash", str(SCRIPT)] + list(args), env=env, capture_output=True, text=True)

    def lines(self, name):
        f = self.rec / name
        return f.read_text().splitlines() if f.exists() else []

    def output(self, date="2026-12-20"):
        return self.repo / ("reviews/weekly-cleanup-%s.md" % date)


class Gate(Base):
    def decides(self, time, mark=None, **kw):
        if mark:
            self.set_mark(mark)
        p = self.run_script(time, "--dry-run", **kw)
        self.assertEqual(p.returncode, 0, p.stderr)
        return "decision:      RUNS" in p.stdout

    def test_times(self):
        old, new = "2026-12-13 06:05", "2026-12-20 06:05"
        for time, mark, runs in [
            ("2026-12-19 12:00", old, False),     # Saturday
            ("2026-12-20 05:59", old, False),
            ("2026-12-20 06:00", old, True),
            ("2026-12-20 06:01", old, True),
            ("2026-12-21 09:00", old, True),      # Monday: the Mac was asleep on Sunday
            ("2026-12-21 09:00", new, False),
            ("2026-12-26 23:00", old, True),      # next Saturday, still hasn't run
            ("2027-03-28 05:59", "2027-03-21 06:05", False),  # Sunday when the clocks change
            ("2027-03-28 06:01", "2027-03-21 06:05", True),
            ("2027-07-04 06:01", "2027-06-27 06:05", True),   # daylight saving time
        ]:
            for tz in ("Europe/Lisbon", "America/Argentina/Buenos_Aires", "Asia/Tokyo"):
                with self.subTest(time=time, mark=mark, tz=tz):
                    self.assertEqual(self.decides(time, mark, tz=tz), runs)

    def test_no_mark(self):
        self.assertFalse(self.decides("2026-12-16 10:00"))  # just installed, on a Wednesday
        self.assertTrue(self.decides("2026-12-20 06:01"))

    def test_the_mark_from_before_the_repo_was_in_english(self):
        old = self.cache.parent / "planner-limpieza"
        old.mkdir()
        (old / "ultima").write_text(epoch("2026-12-20 06:05") + "\n")
        self.assertFalse(self.decides("2026-12-20 12:05"))
        self.assertTrue(self.decides("2026-12-27 06:05"))
        self.assertTrue(self.decides("2026-12-29 10:00"))   # the Mac was asleep on Sunday
        self.assertFalse(self.decides("2027-03-10 10:00"))  # installed again months later, on a Wednesday
        self.assertTrue(self.decides("2026-12-20 12:05", mark="2026-12-13 06:05"))  # with a new one, the old one doesn't count

    def test_zone(self):
        for config in (None, "{}", "{"):  # no config, without the key and broken: Buenos Aires
            with self.subTest(config=config):
                (self.repo / "state/config.json").unlink(missing_ok=True)
                if config:
                    (self.repo / "state/config.json").write_text(config)
                self.assertIn("-03", self.run_script(SUNDAY, "--dry-run").stdout)
        for key in ("cleanup_timezone", "limpieza_zona"):  # the second one, in a Spanish config
            with self.subTest(key=key):
                self.zone("Asia/Tokyo", key)
                self.assertIn("JST", self.run_script(SUNDAY, "--dry-run").stdout)

    def test_dry_run_touches_nothing(self):
        self.decides(SUNDAY)
        self.assertIsNone(self.mark())
        self.assertFalse((self.dir / "log").exists())
        self.assertEqual(self.lines("drive"), [])

    def test_pretend_time_never_runs_for_real(self):
        # the future mark is the safety net: without the guard, this would go against the real repo
        self.set_mark("2027-12-20 06:05")
        p = subprocess.run(["/bin/bash", str(SCRIPT)], capture_output=True, text=True,
                           env={"HOME": str(self.dir), "CLEANUP_NOW": SUNDAY,
                                "CLEANUP_CACHE": str(self.cache), "CLEANUP_LOG": str(self.dir / "log")})
        self.assertEqual(p.returncode, 64)


class Run(Base):
    def test_goes_well(self):
        p = self.run_script(SUNDAY)
        self.assertEqual(p.returncode, 0, (self.dir / "log").read_text())
        text = self.output().read_text()
        self.assertIn("\nstatus: pending\n", text)
        self.assertNotIn("without a verdict", text)
        self.assertEqual(self.lines("drive"), ["pull", "push"])
        self.assertEqual(self.mark(), epoch(SUNDAY))
        self.assertIn("ready", self.lines("notifications")[0])
        assignment = (self.rec / "assignment").read_text()
        self.assertIn("bad-overdue was due on", assignment)
        self.assertIn("Repos: `%s/code/<repo>`. Vault: `%s/vault`." % (self.dir, self.dir), assignment)
        self.assertNotIn("ms-paused", assignment)
        self.assertRegex(assignment, r"ms-no-closing \(.*MISSING")
        self.assertRegex(assignment, r"ms-no-closing-decided \(.*none, by the user's decision")
        self.assertFalse((self.cache / "lock").exists())
        # an hour later it doesn't run again
        self.run_script("2026-12-20 07:05")
        self.assertEqual(len(self.lines("claude")), 1)

    def test_spanish_data(self):
        shutil.rmtree(self.repo / "state")
        shutil.copytree(HERE / "fixtures/state-es", self.repo / "state")
        self.zone("Europe/Lisbon", "limpieza_zona")
        self.assertEqual(self.run_script(SUNDAY).returncode, 0, (self.dir / "log").read_text())
        self.assertEqual(self.mark(), epoch(SUNDAY))
        assignment = (self.rec / "assignment").read_text()
        for line in (r"ms-sano \(must, active; closes when: el pedido está entregado\): sano-vence-hoy, sano-otra, sano-espera\n",
                     r"ms-roto \(should, waiting on Beto \(el paper · y la revista\) since 2026-11-30; closes when: MISSING",
                     r"ms-sin-cierre-decidido \(.*none, by the user's decision.*no open tasks"):
            self.assertRegex(assignment, line)
        self.assertNotIn("ms-pausado", assignment)
        self.assertIn("**Left without a verdict:** ms-sano, sano-vence-hoy", self.output().read_text())

    def test_read_only_permissions(self):
        self.run_script(SUNDAY)
        args = self.lines("args")
        self.assertIn("--restricted", args)
        self.assertIn("dontAsk", args)
        self.assertEqual(args[args.index("--tools") + 1], "Read,Grep,Glob,Bash")
        self.assertIn("Bash(git -C %s/code/r log *)" % self.dir, args)
        self.assertFalse([a for a in args if "dangerously" in a or "git -C *" in a or a in ("Bash", "Edit", "Write")])
        forbidden = args[args.index("--disallowedTools") + 1:]
        for folder in ("Finances", "Finanzas"):
            self.assertIn("Read(/%s/vault/%s/**)" % (self.dir, folder), forbidden)

    def test_a_missing_verdict_is_noted(self):
        self.answer("Hello.\n## To close\n1. fine-other")
        self.run_script(SUNDAY)
        text = self.output().read_text()
        self.assertIn("bad-cite", text.split("## To close")[0])
        self.assertNotIn("Hello", text)

    def test_claude_fails(self):
        (self.rec / "claude-fails").touch()
        for time in ("06:05", "07:05", "08:05", "09:05"):
            self.run_script("2026-12-20 " + time)
        self.assertEqual(len(self.lines("claude")), 3)  # the cap
        self.assertIsNone(self.mark())
        self.assertFalse(self.output().exists())
        self.assertEqual(len(self.lines("notifications")), 3)
        self.assertIn("out of quota", (self.dir / "log").read_text())
        (self.rec / "claude-fails").unlink()
        self.run_script("2026-12-27 06:05")  # new cycle: it tries again
        self.assertTrue(self.output("2026-12-27").exists())

    def test_an_invalid_answer_is_not_a_success(self):
        for extra in ({"text": "I couldn't."}, {"text": "## To close\n1. x", "is_error": True}):
            with self.subTest(extra):
                self.answer(extra.pop("text"), **extra)
                self.assertEqual(self.run_script(SUNDAY).returncode, 1)
                self.assertFalse(self.output().exists())
                self.assertIsNone(self.mark())

    def test_pull_fails(self):
        (self.rec / "fails-pull").touch()
        self.assertEqual(self.run_script(SUNDAY).returncode, 1)
        self.assertEqual(self.lines("claude"), [])
        self.assertIsNone(self.mark())

    def test_push_fails_and_retries_without_claude(self):
        (self.rec / "fails-push").touch()
        self.assertEqual(self.run_script(SUNDAY).returncode, 1)
        self.assertIsNone(self.mark())
        (self.rec / "fails-push").unlink()
        self.assertEqual(self.run_script("2026-12-20 07:05").returncode, 0)
        self.assertEqual(len(self.lines("claude")), 1)
        self.assertEqual(self.mark(), epoch("2026-12-20 07:05"))

    def test_just_installed_seeds_the_mark(self):
        self.run_script("2026-12-16 10:05")
        self.assertEqual(self.lines("claude"), [])
        self.assertEqual(self.mark(), epoch("2026-12-16 10:05"))
        self.run_script(SUNDAY)
        self.assertEqual(len(self.lines("claude")), 1)

    def test_lock(self):
        (self.cache / "lock").mkdir()
        other = subprocess.Popen(["weekly-cleanup", "30"], executable="/bin/sleep")
        self.addCleanup(other.wait)
        self.addCleanup(other.kill)
        (self.cache / "lock/pid").write_text(str(other.pid))
        self.assertEqual(self.run_script(SUNDAY).returncode, 0)
        self.assertEqual(self.lines("claude"), [])
        (self.cache / "lock/pid").write_text(str(os.getpid()))  # alive, but it isn't the cleanup
        self.run_script(SUNDAY)
        self.assertEqual(len(self.lines("claude")), 1)


if __name__ == "__main__":
    unittest.main()
