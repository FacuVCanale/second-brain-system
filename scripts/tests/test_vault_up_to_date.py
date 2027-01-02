"""python3 -m unittest discover -s scripts/tests

Each class stands on its own: to go faster, run them at the same time with `-k InTheBackground.`, `-k LetsClose.`…
"""

import datetime as dt
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

spec = importlib.util.spec_from_file_location("vault_up_to_date", Path(__file__).resolve().parents[1] / "vault-up-to-date.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)

NOTE = "Projects/Aurora/aurora-app.md"
BODY = "---\ntype: project\nrepos: [\"~/code/Aurora\"]\n---\n## Current state\n{}\n\n## Active tasks\n{}\n\n## Learnings\nx\n"
SPANISH = BODY.replace("Current state", "Estado actual").replace("Active tasks", "Tasks activas").replace("Learnings", "Aprendizajes")


def iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat().replace("+00:00", "Z")


class Base(unittest.TestCase):
    body = BODY

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        root = Path(self.dir.name).resolve()
        self.vault, self.state = root / "second-brain", root / "state"
        self.repo = root / "code/Aurora"
        for d in (self.vault, self.repo):
            d.mkdir(parents=True)
            self.git(d, "init", "-q", "-b", "main")
        self.git(self.repo, "remote", "add", "origin", "git@github.com:acme/Aurora.git")
        self.now = time.time()
        self.note("old", "- a", ago=86400)
        self.transcript = root / "projects/one/abc.jsonl"
        self.transcript.parent.mkdir(parents=True)
        self.lines = [self.user("hey, fix the login")]
        for k, v in (("VAULT", self.vault), ("STATE", self.state), ("AGENT", re.compile(r"^Read [/~]"))):
            p = mock.patch.object(guard, k, v)
            p.start()
            self.addCleanup(p.stop)
        guard.repo_of.cache_clear()
        guard.WORKTREES.clear()

    def git(self, d, *a, ago=0):
        f = f"{int(time.time() - ago)} +0000"
        subprocess.run(["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *a],
                       check=True, capture_output=True, env={**os.environ, "GIT_COMMITTER_DATE": f, "GIT_AUTHOR_DATE": f})

    def note(self, state, tasks, ago=0, commit=True):
        p = self.vault / NOTE
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(self.body.format(state, tasks))
        if commit:
            self.git(self.vault, "add", "-A")
            self.git(self.vault, "commit", "-qm", "x", ago=ago)
        os.utime(p, (self.now - ago,) * 2)

    def user(self, text, **k):
        return {"type": "user", "message": {"content": text}, "entrypoint": "cli", **k}

    def tool(self, name, ago=60, **tool_input):
        self.lines.append({"type": "assistant", "timestamp": iso(self.now - ago), "cwd": str(self.repo), "message": {
            "content": [{"type": "tool_use", "id": f"t{len(self.lines)}", "name": name, "input": tool_input}]}})

    def result(self, text, error=True):
        self.lines.append({"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": f"t{len(self.lines) - 1}", "is_error": error, "content": text}]}})

    def bash(self, command, ago=60):
        self.tool("Bash", ago, command=command)

    def close(self, **event):
        self.transcript.write_text("".join(json.dumps(x) + "\n" for x in self.lines))
        out = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps({"transcript_path": str(self.transcript), **event}))), \
                redirect_stdout(out):
            self.assertEqual(guard.hook(), 0)
        return json.loads(out.getvalue())["reason"] if out.getvalue() else None

    def ends(self, call="t1", state="completed", ago=0):
        """The line with which Claude Code says that something in the background ended."""
        self.lines.append({"type": "user", "timestamp": iso(self.now - ago), "entrypoint": "cli", "message": {"content":
            f"<task-notification>\n<task-id>b1</task-id>\n<tool-use-id>{call}</tool-use-id>\n<status>{state}</status>\n</task-notification>"}})

    def another_session(self, name="def", of=""):
        """A new transcript; what is in the background goes on. After a `/clear`, the lines name the first session in the terminal (`of`)."""
        if of:
            self.transcript.write_text("".join(json.dumps(x) + "\n" for x in self.lines))
        self.transcript = self.transcript.with_name(f"{name}.jsonl")
        self.lines = [self.user("something else"), *([{"type": "attachment", "sessionId": name, "session_id": of}] if of else [])]

    def from_a_subagent(self, *commands, name="agent-a1.jsonl", cut=""):
        """What a subagent wrote in its file. `cut`: what was left half written."""
        previous, self.lines = self.lines, []
        for c in commands:
            self.bash(c)
        written = "".join(json.dumps({**x, "isSidechain": True}) + "\n" for x in self.lines)
        self.lines = previous
        p = self.transcript.with_suffix("") / "subagents" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a") as f:
            f.write(written + cut)


class Blocks(Base):
    def test_push_with_the_old_note(self):
        self.bash("git push origin main")
        r = self.close()
        self.assertIn(NOTE, r)
        self.assertIn("aurora (push)", r)

    def test_only_once_per_piece_of_work(self):
        self.bash("gh pr merge 12")
        self.assertTrue(self.close())
        self.assertIsNone(self.close())

    def test_small_things_wait_two_hours_and_a_merge_does_not(self):
        self.bash("git push")
        self.assertTrue(self.close())
        self.bash("git commit -m y", ago=0)
        self.assertIsNone(self.close())
        self.bash("gh pr merge 12 --squash", ago=0)
        self.assertIn("pr merge", self.close())

    def test_what_waited_is_not_lost(self):
        self.bash("git push")
        self.close()
        self.bash("git commit -m y", ago=0)
        self.assertIsNone(self.close())
        f = self.state / "abc.json"
        s = json.loads(f.read_text())
        s["warned"] -= guard.BETWEEN_WARNINGS + 1
        f.write_text(json.dumps(s))
        self.assertIn("commit", self.close())

    def test_regenerating_the_tasks_does_not_count_as_state(self):
        self.bash("git push", ago=600)
        self.note("old", "- b")
        self.assertIn(NOTE, self.close())

    def test_messages_from_others(self):
        self.bash("python3 ~/.claude/skills/whatsapp/wa.py read 'Suppliers'")
        self.assertIn(guard.EXTERNAL, self.close())

    def test_a_repo_without_a_note_warns_once_a_week(self):
        self.git(self.repo, "remote", "set-url", "origin", "https://github.com/x/Newrepo.git")
        self.bash("gh pr merge 1")
        self.assertIn("no note names it", self.close())
        self.bash("gh pr merge 2", ago=30)
        self.assertIsNone(self.close())
        os.utime(self.state / "no-note/newrepo", (self.now - 8 * 86400,) * 2)
        self.bash("gh pr merge 3", ago=20)
        self.assertTrue(self.close())
        self.bash("gh pr merge 4", ago=10)
        with mock.patch.object(guard, "DAYS_WITHOUT_NOTE", 0):
            self.assertTrue(self.close())

    def test_mail_read_in_the_browser_or_through_a_connector(self):
        for name, tool_input in (("mcp__claude-in-chrome__navigate", {"url": "https://mail.google.com/mail"}),
                                ("mcp__claude_ai_Gmail__search_threads", {"query": "x"}),
                                ("mcp__claude_ai_Microsoft_365__outlook_email_search", {"query": "x"})):
            with self.subTest(name):
                self.lines = self.lines[:1]
                self.state.exists() and shutil.rmtree(self.state)
                self.tool(name, **tool_input)
                self.assertIn(guard.EXTERNAL, self.close())

    def test_a_pr_merged_through_mcp(self):
        self.tool("mcp__github__merge_pull_request", owner="acme", repo="Aurora", pullNumber=3)
        self.assertIn("aurora (pr merge)", self.close())

    def test_a_broken_link_in_projects_does_not_switch_it_off(self):
        (self.vault / "Projects/broken.md").symlink_to("/not/there.md")
        self.bash("git push")
        self.assertTrue(self.close())

    def test_a_push_that_failed_counts(self):
        self.bash("git push; false")
        self.result("Exit code 1")
        self.assertTrue(self.close())

    def test_what_was_half_written_is_read_later(self):
        self.bash("gh pr merge 1")
        whole = "".join(json.dumps(x) + "\n" for x in self.lines)
        self.transcript.write_text(whole[:-20])
        s = guard.new_state()
        guard.read_new(self.transcript, s)
        self.assertEqual(s["pending"], {})
        self.transcript.write_text(whole)
        guard.read_new(self.transcript, s)
        self.assertIn("aurora", s["pending"])

    def test_it_does_not_delete_the_state_of_other_sessions(self):
        self.state.mkdir()
        for name, days in (("other", 5), ("old", 50)):
            (self.state / f"{name}.json").write_text("{}")
            os.utime(self.state / f"{name}.json", (self.now - days * 86400,) * 2)
        self.close()
        self.assertTrue((self.state / "other.json").exists())
        self.assertFalse((self.state / "old.json").exists())

    def test_a_lesson_is_not_the_state(self):
        self.bash("wa.py read x", ago=300)
        self.tool("Write", file_path=str(self.vault / "Brain/Lessons/x.md"))
        self.assertTrue(self.close())

    def test_in_the_background_for_over_three_hours(self):
        self.bash("git push", ago=4 * 3600)
        self.assertTrue(self.close(background_tasks=[{"status": "running"}]))


class LetsClose(Base):
    def test_no_work(self):
        self.bash("git status && git log --oneline")
        self.assertIsNone(self.close())

    def test_note_updated_and_committed(self):
        self.bash("git push", ago=600)
        self.note("new", "- a")
        self.assertIsNone(self.close())

    def test_note_updated_without_committing(self):
        self.bash("git push", ago=600)
        self.note("new", "- a", commit=False)
        self.assertIsNone(self.close())

    def test_note_written_a_while_before_the_push(self):
        self.note("new", "- a", ago=600)
        self.bash("git push", ago=60)
        self.assertIsNone(self.close())

    def test_agent_with_a_brief(self):
        self.lines = [self.user("Read /code/x/BRIEF.md and do all of it.")]
        self.bash("git push")
        self.assertIsNone(self.close())

    def test_claude_p(self):
        for text in ("classify this", "<command-name>/merge</command-name>", "<task>merge the PR</task>"):
            with self.subTest(text):
                shutil.rmtree(self.state, ignore_errors=True)
                self.lines = [self.user(text, entrypoint="sdk-cli")]
                self.bash("gh pr merge 1")
                self.assertIsNone(self.close())
        self.lines.append(self.user("let's go on here"))  # resumed by hand, it no longer belongs to a script
        self.assertIsNotNone(self.close())
        self.bash("gh pr merge 2", ago=30)
        self.lines.append(self.user("and now", entrypoint="sdk-cli"))
        self.assertIsNone(self.close())

    def test_a_worktree_deleted_on_merging(self):
        dev = self.vault.parent / "dev"
        self.git(self.repo, "commit", "-q", "--allow-empty", "-m", "x")
        shutil.copytree(self.repo, dev / "app")
        for place, create in ((dev / "app/.claude/worktrees/login", ""), (dev / "app-login", ""), (dev / "app-other/web", ""), (dev / "login", f"cd {dev}/app && git worktree add -b login ../login"),
                             (dev / "wt/x", f"W={dev}/wt/x; git -C {dev}/app worktree add --reason 'a b' \"$W\" main")):
            with self.subTest(str(place)):
                guard.repo_of.cache_clear()
                guard.WORKTREES.clear()
                shutil.rmtree(self.state, ignore_errors=True)
                self.lines = self.lines[:1]
                self.bash(create or "ls")
                self.bash(f"cd {place} && gh pr merge 1 --delete-branch; cd /; git worktree remove {place}")
                self.assertIn("- aurora (pr merge): ", self.close())
        self.lines = self.lines[:1]  # the one created in one turn and deleted in another
        shutil.rmtree(self.state)
        self.bash(f"cd {dev}/app && git worktree add ../branch")
        self.assertIsNone(self.close())
        guard.repo_of.cache_clear()
        guard.WORKTREES.clear()
        self.bash(f"cd {dev}/branch && gh pr merge 1")
        self.assertIn("- aurora (pr merge): ", self.close())

    def test_with_the_home_in_git_a_deleted_folder_does_not_belong_to_that_repo(self):
        home = self.vault.parent / "home"
        shutil.copytree(self.repo, home)
        with mock.patch.dict(os.environ, {"HOME": str(home)}):
            self.assertIsNone(guard.repo_of_deleted(home / "dev/loose"))
        self.assertEqual(guard.repo_of_deleted(home / "dev/loose"), "aurora")

    def test_a_repo_without_a_remote(self):
        self.git(self.repo, "remote", "remove", "origin")
        self.git(self.repo, "commit", "-q", "--allow-empty", "-m", "x")
        self.git(self.repo, "worktree", "add", "-q", "../loose")
        for where in (self.repo, self.repo.parent / "loose"):
            guard.repo_of.cache_clear()
            self.assertIsNone(guard.repo_of(str(where)))  # in a temporary folder it is a test one
            guard.repo_of.cache_clear()
            with mock.patch.object(guard, "TEMPORARY", set()):
                self.assertEqual(guard.repo_of(str(where)), "aurora")

    def test_a_test_copiedof_another_test_one(self):
        copied = self.repo.parent / "copy"
        for origin, name in ((str(self.repo), None), (f"file://{self.repo}", None), ("../Aurora", None),
                               ("/Users/ana/code/Faro", "faro"), ("https://github.com/acme/faro", "faro")):
            with self.subTest(origin):
                shutil.rmtree(copied, ignore_errors=True)
                guard.repo_of.cache_clear()
                self.git(self.repo, "init", "-q", str(copied))
                self.git(copied, "remote", "add", "origin", origin)
                self.assertEqual(guard.repo_of(str(copied)), name)

    def test_a_note_with_a_bom(self):
        p = self.vault / NOTE
        p.write_bytes(b"\xef\xbb\xbf" + p.read_bytes())
        os.utime(p, (self.now - 86400,) * 2)
        self.git(self.vault, "commit", "-qam", "x", ago=86400)
        self.bash("gh pr merge 1")
        self.assertIn(NOTE, self.close())

    def test_a_note_that_cannot_be_read_does_not_switch_off_the_rest(self):
        other = self.vault / "Projects/a.md"
        other.write_text("x")
        other.chmod(0)
        self.addCleanup(other.chmod, 0o600)
        self.bash("gh pr merge 1")
        self.assertIn("aurora-app.md", self.close())

    def test_after_another_block(self):
        self.bash("git push")
        self.assertIsNone(self.close(stop_hook_active=True))
        self.assertTrue(self.close())

    def test_messages_with_the_note_of_the_person(self):
        self.bash("wa.py read x", ago=300)
        self.bash("git -C ~/second-brain add 'People/Ana Pérez.md' && git -C ~/second-brain commit -m x")
        self.assertIsNone(self.close())

    def test_messages_written_down_through_bash_in_two_steps(self):
        self.bash("wacli messages list --chat x", ago=60)
        self.bash(f"cat > {self.vault}/People/ana.md <<'E'\nx\nE", ago=40)
        self.assertTrue(self.close())
        self.bash("wacli messages list --chat x", ago=0)
        (self.vault / "People").mkdir()
        (self.vault / "People/ana.md").write_text("x")
        self.git(self.vault, "add", "-A")
        self.git(self.vault, "commit", "-qm", "ana")
        self.bash(f"cd {self.vault} && git add -A && git commit -m ana && git push", ago=0)
        s = json.loads((self.state / "abc.json").read_text())
        (self.state / "abc.json").write_text(json.dumps({**s, "warned": 0}))
        self.assertIsNone(self.close())

    def test_a_commit_of_a_lesson_does_not_count_as_writing_it_down(self):
        self.bash("wacli messages list --chat x", ago=5)
        (self.vault / "Brain").mkdir()
        (self.vault / "Brain/x.md").write_text("x")
        self.git(self.vault, "add", "Brain")
        self.git(self.vault, "commit", "-qm", "x")
        self.note("old", "- a", ago=86400, commit=False)
        self.bash(f"git -C {self.vault} commit -m x", ago=0)
        self.assertTrue(self.close())

    def test_reading_is_not_just_naming(self):
        self.bash('grep -rn "wacli messages list" docs/; echo wa.py')
        self.tool("mcp__claude_ai_Gmail__list_labels")
        self.assertIsNone(self.close())

    def test_subagent(self):
        self.bash("git push")
        self.lines[-1]["isSidechain"] = True
        self.assertIsNone(self.close())

    def test_the_merge_of_a_subagent(self):
        self.from_a_subagent("git commit -m 'merge of x' && git push")
        self.assertIsNone(self.close())
        self.from_a_subagent("gh pr merge 3", cut='{"type": "assis')
        r = self.close()
        self.assertIn("aurora (pr merge)", r)
        self.assertIn(NOTE, r)
        self.assertIsNone(self.close())
        self.from_a_subagent("gh pr merge 4 -R acme/faro", name="workflows/wf_1/agent-b.jsonl")
        self.assertIn("faro (pr merge)", self.close())

    def test_the_subagent_is_still_writing(self):
        self.from_a_subagent("ls")
        self.assertIsNone(self.close())
        whole = json.dumps({"type": "assistant", "isSidechain": True, "timestamp": iso(self.now), "cwd": str(self.repo), "message": {
            "content": [{"type": "tool_use", "id": "z", "name": "Bash", "input": {"command": "gh pr merge 3"}}]}}) + "\n"
        self.from_a_subagent(cut=whole[:90])
        self.assertIsNone(self.close())
        self.from_a_subagent(cut=whole[90:])
        self.assertIsNotNone(self.close())

    def test_many_subagents_are_read_in_parts(self):
        for k in range(4):
            self.from_a_subagent(f"gh pr merge 1 -R acme/r{k}", name=f"agent-{k}.jsonl")
        seen = ""
        with mock.patch.object(guard, "SUBAGENTS_MAX", 1):
            for k in range(4):
                seen += self.close() or ""
                self.assertEqual(seen.count("pr merge"), k + 1)
        self.assertEqual([k for k in range(4) if f"r{k} (pr merge)" in seen], [0, 1, 2, 3])

    def test_another_session_deleting_what_is_old_at_the_same_time(self):
        old_one = self.state / "warned/x"
        old_one.parent.mkdir(parents=True)
        old_one.touch()
        os.utime(old_one, (self.now - 50 * 86400,) * 2)
        self.bash("gh pr merge 1")
        with mock.patch.object(Path, "unlink", side_effect=FileNotFoundError):
            self.assertIsNotNone(self.close())
        self.bash("gh pr merge 2", ago=0)
        self.close()
        self.assertFalse(old_one.exists())

    def test_what_never_got_to_run(self):
        for reason in ("The user doesn't want to proceed with this tool use.", "PreToolUse:Bash hook error: no", "Claude requested permissions to use Bash",
                       "Permission for this action was denied by the Claude Code auto mode classifier.", "Permission for this command was denied by a built-in safety check",
                       "Permission to use Bash has been denied.", "<tool_use_error>Cancelled: parallel tool call Bash errored</tool_use_error>"):
            with self.subTest(reason):
                self.lines = self.lines[:1]
                shutil.rmtree(self.state, ignore_errors=True)
                self.bash("git push")
                self.result(reason)
                self.assertIsNone(self.close())
        self.bash("git push && cat notes.txt; false")  # it ran: naming a rejection isn't a rejection
        self.result("Exit code 1\nPermission for this action was denied")
        self.assertIsNotNone(self.close())

    def test_no_vault(self):
        self.bash("gh pr merge 1")
        with mock.patch.object(guard, "VAULT", self.vault / "not-there"):
            self.assertIsNone(self.close())

    def test_the_vault_itself_under_another_name(self):
        link = self.vault.parent / "link"
        link.symlink_to(self.vault)
        self.git(self.vault, "remote", "add", "origin", "https://github.com/ana/notes.git")
        with mock.patch.object(guard, "VAULT", link):
            self.bash(f"cd {link} && git commit -m lesson && git push")
            self.bash(f"git -C {self.vault} push")
            self.assertIsNone(self.close())

    def test_a_resumed_session_does_not_ask_for_what_is_weeks_old(self):
        self.git(self.repo, "remote", "set-url", "origin", "https://github.com/x/Newrepo.git")
        self.bash("gh pr merge 1", ago=20 * 86400)
        self.assertIsNone(self.close())

    def test_note_written_through_the_real_path_or_another_mcp(self):
        link = self.vault.parent / "link"
        link.symlink_to(self.vault)
        with mock.patch.object(guard, "VAULT", link):
            self.assertTrue(guard.writes_vault("Write", {"file_path": f"{self.vault}/People/Ana.md"}))
            self.assertFalse(guard.writes_vault("Write", {"file_path": f"{self.vault}-old/People/Ana.md"}))
        self.assertTrue(guard.writes_vault("mcp__notes__patch_note", {"path": "People/Ana.md"}))

    def test_excluded_repo(self):
        self.git(self.repo, "remote", "set-url", "origin", "https://github.com/x/second-brain-system.git")
        self.bash("git push")
        self.assertIsNone(self.close())

    def test_a_forked_session_does_not_warn_about_the_same_thing(self):
        self.bash("gh pr merge 3")
        self.assertTrue(self.close())
        self.transcript = self.transcript.with_name("other.jsonl")  # same history, another id
        self.assertIsNone(self.close())
        self.bash("gh pr merge 4", ago=0)
        self.assertTrue(self.close())

    def test_an_odd_line_does_not_switch_off_the_session(self):
        for odd in (None, 7, "cd /tmp/\0 && git push", ["git push"]):
            self.bash(odd)
        self.lines.append({"type": "assistant", "message": "x"})
        self.bash("gh pr merge 3")
        with mock.patch.object(sys, "stderr", io.StringIO()):
            self.assertIn("aurora (pr merge)", self.close())

    def test_a_state_that_makes_no_sense_starts_from_scratch(self):
        self.state.mkdir()
        for k, text in enumerate(("[]", "7", "{", '{"pending": []}', '{"pending": {"aurora": {"t": 1}}}', '{"pending": {"aurora": 3}}', '{"read": 0}')):
            self.bash("gh pr merge 3", ago=50 - k)
            (self.state / "abc.json").write_text(text)
            self.assertTrue(self.close(), text)

    def test_the_vault_written_another_way(self):
        other = self.vault.parent / "SECOND-BRAIN"
        if not other.exists():
            self.skipTest("this disk is case sensitive")
        self.assertEqual(guard.repo_of(str(other / "Projects")), "second-brain")

    def test_vault_inside_another_repo(self):
        shutil.rmtree(self.vault / ".git")
        root = self.vault.parent
        self.git(root, "init", "-q", "-b", "main")
        self.git(root, "add", "second-brain")
        self.git(root, "commit", "-qm", "x", ago=86400)
        self.bash("gh pr merge 3")
        self.note("old", "- another", commit=False)  # only what the planner regenerates
        self.assertTrue(self.close())
        self.bash("gh pr merge 4", ago=0)
        self.note("new", "- another", commit=False)
        self.assertIsNone(self.close())

    def test_many_commits_of_the_tasks_do_not_take_long(self):
        for k in range(60):
            self.note("old", f"- {k}")
        self.bash("gh pr merge 3")
        with mock.patch.object(guard, "git", wraps=guard.git) as git:
            self.assertTrue(self.close())
        self.assertLess(git.call_count, 10)

    def test_an_error_does_not_break_the_close(self):
        with mock.patch.object(sys, "stdin", io.StringIO("not json")), mock.patch.object(sys, "stderr", io.StringIO()):
            self.assertEqual(guard.main(["hook"]), 0)


class AfterAClear(Base):
    """A `/clear`, a fork, a resumed one: several sessions with the same history."""

    def test_what_a_subagent_launched_after_the_last_close_of_the_old_session(self):
        self.assertIsNone(self.close(background_tasks=[{"id": "a1", "type": "subagent", "status": "running"}]))
        self.from_a_subagent("gh pr checks 3 --watch && gh pr merge 3")
        self.another_session(of="abc")
        self.assertIsNone(self.close(background_tasks=[{"id": "a1", "type": "subagent", "status": "running"}]))
        self.from_a_subagent(cut=json.dumps({"type": "user", "isSidechain": True, "timestamp": iso(self.now), "message": {
            "content": [{"type": "tool_result", "tool_use_id": "t0", "content": "ok"}]}}) + "\n")
        self.assertIn("aurora (pr merge)", self.close())
        self.assertIsNone(self.close())

    def test_what_was_left_without_a_warning_before_a_clear(self):
        server = [{"id": "b9", "type": "shell", "status": "running", "command": "npm run dev"}]
        self.bash("git push")
        self.assertIsNone(self.close(background_tasks=server))
        self.bash("gh pr merge 3 -R acme/faro")  # and an Esc: that turn didn't close
        self.another_session(of="abc")
        self.another_session("ghi", of="abc")  # two in a row
        says = self.close(background_tasks=server)
        self.assertIn("aurora (push)", says)
        self.assertIn("faro (pr merge)", says)
        self.assertIsNone(self.close())
        self.transcript = self.transcript.with_name("abc.jsonl")  # if it is resumed, it doesn't repeat it
        self.lines = [json.loads(x) for x in self.transcript.read_text().splitlines()]
        self.assertIsNone(self.close())

    def test_what_the_old_session_had_already_written_down(self):
        self.tool("mcp__gmail__get_thread", ago=100, id="1")
        for step in (lambda: self.tool("Write", ago=90, file_path=str(self.vault / "People/Ana.md")),
                     lambda: self.bash(f"cd {self.vault} && git commit -m x", ago=80)):
            step()
        (self.vault / "People").mkdir()
        (self.vault / "People/Ana.md").write_text("x")
        self.git(self.vault, "add", "-A")
        self.git(self.vault, "commit", "-qm", "x", ago=80)
        self.another_session(of="abc")
        self.assertIsNone(self.close())

    def test_the_old_session_in_another_folder(self):
        (self.transcript.parents[1] / "two").mkdir()
        self.bash("gh pr merge 3")
        self.another_session(of="abc")
        self.transcript = self.transcript.parents[1] / "two/def.jsonl"
        self.assertIsNotNone(self.close())

    def test_small_things_warn_every_two_hours_even_with_a_clear_in_between(self):
        self.bash("git push", ago=5)
        self.assertIsNotNone(self.close())
        self.another_session(of="abc")
        self.bash("git push")
        self.assertIsNone(self.close())

    def test_the_session_of_another_agent_leaves_nothing_to_the_next_one(self):
        self.lines = [self.user("Read /tmp/brief.md")]
        self.bash("gh pr merge 3")
        self.assertIsNone(self.close())
        self.another_session(of="abc")
        self.assertIsNone(self.close())

    def test_what_was_left_without_a_warning_in_the_second_of_several(self):
        self.bash("gh pr merge 3")
        self.assertIn("aurora", self.close())
        self.another_session(of="abc")
        self.assertIsNone(self.close())
        self.bash("gh pr merge 3 -R acme/faro")
        self.another_session("ghi", of="abc")
        says = self.close()
        self.assertIn("faro", says)
        self.assertNotIn("aurora", says)

    def test_a_fork_in_another_terminal_does_not_take_the_warning_from_the_original(self):
        self.lines.append({"type": "attachment", "session_id": "abc"})
        self.bash("git push")
        original, lines = self.transcript, self.lines
        self.another_session(of="abc")
        self.lines.append({"type": "attachment", "session_id": "def"})
        self.assertIsNone(self.close())
        self.transcript, self.lines = original, lines
        self.assertIsNotNone(self.close())

    def test_a_fork_does_not_repeat_what_the_original_already_warned_about(self):
        self.bash("gh pr merge 3", ago=60)
        self.assertIsNotNone(self.close())
        self.transcript = self.transcript.with_name("def.jsonl")  # the copy of the transcript
        self.assertIsNone(self.close())
        self.bash("git push", ago=5)
        self.assertNotIn("merge", self.close())

    def test_the_first_in_the_terminal_follows_no_other(self):
        original, lines = self.transcript, self.lines
        self.another_session(of="abc")
        self.bash("gh pr merge 3")
        self.assertIsNotNone(self.close())
        self.bash("gh pr merge 3 -R acme/faro")
        self.another_session("ghi", of="abc")
        self.transcript, self.lines = original, lines  # the first one is resumed, which had never closed
        self.assertIsNone(self.close())

    def test_sessions_that_name_each_other_in_a_circle(self):
        self.lines.append({"type": "attachment", "session_id": "def"})
        self.another_session(of="abc")
        self.bash("gh pr merge 3")
        self.assertIsNotNone(self.close())

    def test_what_a_command_says_is_not_the_session_before(self):
        self.bash("gh pr merge 3")
        self.another_session(of="abc")
        self.lines[-1] = {"type": "user", "message": {"content": '"session_id":"abc"'}, "toolUseResult": {"session_id": "abc"}}
        self.assertIsNone(self.close())
        for odd in ("not-there", "../abc", "*", 3, None):
            self.another_session(of=odd)
            self.assertIsNone(self.close())
            (self.state / "def.json").unlink()


class InTheBackground(Base):
    """Merges and subagents that are still going when the session closes."""

    def test_with_something_in_the_background_it_waits_and_then_blocks(self):
        self.bash("git push")
        self.assertIsNone(self.close(background_tasks=[{"status": "running"}]))
        self.assertTrue(self.close(background_tasks=[{"status": "completed"}]))

    def still_in_background(self, command, says):
        self.bash(command)
        self.note("3 is waiting for CI", "- a", ago=20)  # what was written before it happens doesn't tell it
        tasks = [{"id": "b1", "type": "shell", "status": "running", "command": says}]
        self.assertIsNone(self.close(background_tasks=tasks))
        self.assertIsNone(self.close(background_tasks=tasks))
        self.assertIn("aurora (pr merge)", self.close())
        self.assertIsNone(self.close())

    def test_a_merge_still_in_the_background_warns_when_it_ends(self):
        self.still_in_background("gh pr checks 3 --watch && gh pr merge 3", "gh pr checks 3 --watch && gh pr merge 3")

    def test_a_background_one_so_long_that_it_arrives_cut(self):
        long = "gh pr checks 3 --watch && gh pr merge 3 --squash --body '" + "x" * 1000 + "'"
        self.still_in_background(long, f"{long[:1000]}… [+{len(long) - 1000} chars]")

    def test_a_merge_still_in_the_background_written_down_when_it_ends(self):
        self.bash("gh pr merge 3")
        self.assertIsNone(self.close(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": "gh pr merge 3"}]))
        self.note("merged", "- a")
        self.assertIsNone(self.close())

    def test_the_merge_and_then_something_that_never_ends(self):
        self.bash("gh pr merge 3 && npm run dev", ago=4 * 3600)
        still = [{"id": "b1", "type": "shell", "status": "running", "command": "gh pr merge 3 && npm run dev"}]
        self.assertIsNotNone(self.close(background_tasks=still))
        self.assertIsNone(self.close(background_tasks=still))

    def test_the_merge_already_written_down_and_something_that_never_ends(self):
        self.bash("gh pr merge 3 && npm run dev", ago=4 * 3600)
        self.note("merged", "- a", ago=3 * 3600)
        self.assertIsNone(self.close(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": "gh pr merge 3 && npm run dev"}]))

    def test_a_ci_of_many_hours_and_then_the_merge(self):
        for k, command in enumerate(("gh pr checks 3 --watch && gh pr merge 3 --squash", "gh pr checks 3 --watch && (gh pr merge 3) && git pull; echo ready", "sleep 9999; gh api -X PUT repos/acme/aurora/pulls/3/merge")):
            with self.subTest(command):
                shutil.rmtree(self.state, ignore_errors=True)
                self.another_session(f"ci{k}")
                self.bash(command, ago=4 * 3600)
                self.assertIsNone(self.close(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": command}]))
                self.assertIsNotNone(self.close())

    def test_a_background_merge_that_ends_after_a_clear(self):
        before, lines = self.transcript, self.lines
        self.bash("gh pr checks 3 --watch && gh pr merge 3")
        still = [{"id": "b1", "type": "shell", "status": "running", "command": "gh pr checks 3 --watch && gh pr merge 3"}]
        self.assertIsNone(self.close(background_tasks=still))
        self.another_session()
        self.assertIsNone(self.close(background_tasks=still))
        self.ends()
        self.assertIn("aurora (pr merge)", self.close())
        self.assertIsNone(self.close())
        self.transcript, self.lines = before, lines
        self.assertIsNone(self.close())

    def test_one_that_ends_before_the_other_session_closes_and_without_notice(self):
        self.bash("gh pr merge 3")
        still = [{"id": "b1", "type": "shell", "status": "running", "command": "gh pr merge 3"}]
        self.assertIsNone(self.close(background_tasks=still))
        self.another_session()
        self.assertIsNone(self.close())  # it neither runs here nor gave notice here: it isn't this one's
        self.assertIsNone(self.close(background_tasks=still))
        self.assertIsNotNone(self.close())

    def test_a_subagent_that_ends_after_a_clear(self):
        self.from_a_subagent("gh pr merge 3")
        still = [{"id": "a1", "type": "subagent", "status": "running"}]
        self.assertIsNone(self.close(background_tasks=still))
        self.another_session()
        self.from_a_subagent(cut=json.dumps({"type": "user", "isSidechain": True, "timestamp": iso(self.now), "message": {
            "content": [{"type": "tool_result", "tool_use_id": "t0", "content": "ok"}]}}) + "\n")
        self.assertIsNotNone(self.close())

    def test_the_note_written_between_the_end_and_the_close(self):
        self.bash("gh pr merge 3", ago=3600)
        self.assertIsNone(self.close(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": "gh pr merge 3"}]))
        self.ends(ago=600)
        self.note("merged", "- a", ago=300)
        self.assertIsNone(self.close())

    def test_a_background_one_that_ends_in_the_same_turn(self):
        self.bash("gh pr checks 3 --watch && gh pr merge 3", ago=3600)
        self.note("3 is waiting for CI", "- a", ago=900)
        self.ends(ago=600)
        self.assertIsNotNone(self.close())

    def test_a_short_background_one_also_counts_when_it_ends(self):
        self.bash("gh pr checks 3 --watch && gh pr merge 3", ago=50)
        self.note("3 is waiting for CI", "- a", ago=40)
        self.ends(ago=10)
        self.assertIsNotNone(self.close())

    def test_until_when_it_waits(self):
        for command, long_wait in (("gh pr checks 3 --watch && gh pr merge 3; echo ready", True), ("gh pr merge 3 && npm run dev", False),
                                   ("gh pr merge 3; npm run dev; git merge main", False)):
            self.assertEqual(guard.until_when(command, 0) > 86400, long_wait, command)

    def test_small_things_already_warned_about_do_not_hide_the_merge_in_the_same_command(self):
        command = "gh pr create --fill && gh pr checks 6 --watch && gh pr merge 6"
        self.bash("gh pr merge 5", ago=70)
        self.bash(command)
        still = [{"id": "b1", "type": "shell", "status": "running", "command": command}]
        self.assertIn("aurora (pr merge, pr create)", self.close(background_tasks=still))
        self.note("6 is waiting for CI", "- a", ago=5)
        self.ends("t2")
        self.assertIn("aurora (pr merge)", self.close())

    def test_the_wait_after_the_first_merge(self):
        for k, command in enumerate(("gh pr merge 3 && gh pr checks 4 --watch && gh pr merge 4", "until gh pr merge 3; do sleep 5; done",
                                     "git merge origin/main && npm test && gh pr merge 3", "gh pr merge 3 || (sleep 900; gh pr merge 3)")):
            for closes in (False, True):
                with self.subTest(command, closes=closes):
                    shutil.rmtree(self.state, ignore_errors=True)
                    self.another_session(f"e{k}{closes}")
                    self.bash(command, ago=3600)
                    self.note(f"waiting for CI {k}{closes}", "- a", ago=3000)
                    if closes:
                        self.assertIsNone(self.close(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": command}]))
                    self.ends(ago=600)
                    self.assertIsNotNone(self.close())

    def test_another_merge_right_away_in_a_fork(self):
        self.bash("gh pr checks 3 --watch; gh pr merge 3", ago=60)
        self.ends(ago=30)
        self.assertIsNotNone(self.close())
        self.transcript = self.transcript.with_name("def.jsonl")
        self.bash("gh pr merge 4", ago=5)
        self.assertIsNotNone(self.close())

    def test_the_one_of_a_subagent_that_never_said_it_ended(self):
        self.note("3 is waiting for CI", "- a", ago=100)
        self.from_a_subagent("gh pr checks 3 --watch; gh pr merge 3")
        p = self.transcript.with_suffix("") / "subagents/agent-a1.jsonl"
        p.write_text(p.read_text().replace(iso(self.now - 60), iso(self.now - 5)))
        still = [{"id": "a1", "type": "subagent", "status": "running"}]
        self.assertIsNone(self.close(background_tasks=still))
        self.assertIsNotNone(self.close())

    def test_a_short_one_of_a_subagent_that_ends_after_a_close(self):
        self.note("3 merged", "- a", ago=100)
        self.from_a_subagent("gh pr merge 3")
        p = self.transcript.with_suffix("") / "subagents/agent-a1.jsonl"
        p.write_text(p.read_text().replace(iso(self.now - 60), iso(self.now - 5)))
        still = [{"id": "a1", "type": "subagent", "status": "running"}]
        self.assertIsNone(self.close(background_tasks=still))
        with open(p, "a") as f:
            f.write(json.dumps({"type": "user", "isSidechain": True, "timestamp": iso(self.now), "message": {
                "content": [{"type": "tool_result", "tool_use_id": "t0", "content": "ok"}]}}) + "\n")
        self.assertIsNone(self.close())
        self.assertFalse(list(self.state.glob("waiting/*")))

    def test_what_never_ends_and_the_note_from_before(self):
        command = "gh pr merge 3 && npm run dev"
        self.note("3 is waiting for CI", "- a", ago=4 * 3600 + 300)
        self.bash(command, ago=4 * 3600)
        self.assertIsNotNone(self.close(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": command}]))

    def test_what_was_pending_in_the_previous_version(self):
        s = guard.new_state()
        guard.record(s, 1000.0, [("aurora", "pr merge", True)])
        del s["pending"]["aurora"]["note"]
        guard.record(s, 990.0, [("aurora", "push", False)])
        self.assertEqual(s["pending"]["aurora"]["note"], 1000 - guard.MARGIN)
        guard.record(s, 1020.0, [("aurora", "pr merge", True)], 1020.0)
        guard.record(s, 1030.0, [("aurora", "push", False)])
        self.assertEqual(s["pending"]["aurora"]["note"], 1020)

    def test_a_wait_saved_by_the_previous_version(self):
        self.bash("gh pr merge 3", ago=3600)
        self.assertIsNone(self.close(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": "gh pr merge 3"}]))
        p, = self.state.glob("waiting/*")
        x = json.loads(p.read_text())
        del x["t"]
        p.write_text(json.dumps({**x, "agent": True}))
        self.ends()
        self.assertIsNotNone(self.close())

    def test_many_tags_with_no_end_do_not_take_long(self):
        self.bash("gh pr merge 3")
        self.lines.append({"type": "user", "message": {"content": "<tool-use-id>t9</tool-use-id>" * 20000}})
        previous = time.time()
        self.assertIsNotNone(self.close())
        self.assertLess(time.time() - previous, 10)

    def test_the_background_one_of_a_subagent_in_the_same_turn(self):
        previous, self.now = self.now, self.now - 3600
        self.lines, before = [], self.lines
        self.tool("Bash", command="gh pr checks 3 --watch && gh pr merge 3", run_in_background=True)
        self.now = previous
        self.lines.append({"type": "user", "timestamp": iso(self.now - 3599), "message": {
            "content": [{"type": "tool_result", "tool_use_id": "t0", "content": "Command running in background with ID: b1"}]}})
        self.ends("t0", ago=600)
        its_lines, self.lines = self.lines, before
        self.from_a_subagent(cut="".join(json.dumps({**x, "isSidechain": True}) + "\n" for x in its_lines))
        self.note("3 is waiting for CI", "- a", ago=3000)
        self.assertIsNotNone(self.close())

    def test_and_the_note_written_afterwards(self):
        self.bash("gh pr checks 3 --watch && gh pr merge 3", ago=3600)
        self.ends(ago=600)
        self.note("merged", "- a", ago=300)
        self.assertIsNone(self.close())

    def test_the_one_of_a_subagent_that_waited_for_the_ci_and_the_one_that_did_not(self):
        for k, (took, warns) in enumerate(((3000, True), (-30, False))):
            with self.subTest(took=took):
                shutil.rmtree(self.state, ignore_errors=True)
                self.another_session(f"s{k}")
                previous, self.now = self.now, self.now - 3600
                self.from_a_subagent("gh pr checks 3 --watch; gh pr merge 3", name=f"agent-s{k}.jsonl", cut=json.dumps(
                    {"type": "user", "isSidechain": True, "timestamp": iso(self.now + took), "message": {
                        "content": [{"type": "tool_result", "tool_use_id": "t0", "content": "ok"}]}}) + "\n")
                self.now = previous
                self.note(f"not closed {k}", "- a", ago=3900)
                self.assertEqual(self.close() is not None, warns)

    def test_a_background_push_does_not_wait(self):
        self.bash("git push")
        self.note("pushed", "- a", ago=30)
        self.assertIsNone(self.close(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": "git push"}]))
        self.assertFalse(list(self.state.glob("waiting/*")))
        self.ends()
        self.assertIsNone(self.close())

    def test_small_things_in_the_same_command_are_not_lost(self):
        command = "git push && gh pr merge 3 -R acme/faro"
        self.bash(command)
        self.assertIsNone(self.close(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": command}]))
        says = self.close()
        self.assertIn("aurora (push)", says)
        self.assertIn("faro (pr merge)", says)

    def test_a_notice_that_is_not_the_end(self):
        self.bash("gh pr merge 3")
        still = [{"id": "b1", "type": "shell", "status": "running", "command": "gh pr merge 3"}]
        self.assertIsNone(self.close(background_tasks=still))
        self.ends()
        self.lines[-1]["message"]["content"] = self.lines[-1]["message"]["content"].replace("<status>completed</status>", "<event>1 of 3</event>")
        self.assertIsNone(self.close(background_tasks=still))

    def test_another_session_that_has_just_warned_about_it(self):
        self.bash("gh pr merge 3")
        self.assertIsNone(self.close(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": "gh pr merge 3"}]))
        with mock.patch.object(Path, "unlink", side_effect=FileNotFoundError):
            self.assertIsNone(self.close())

    def test_a_subagent_that_merged_and_goes_on_with_something_else(self):
        self.from_a_subagent("gh pr merge 3", cut=json.dumps({"type": "user", "isSidechain": True, "message": {
            "content": [{"type": "tool_result", "tool_use_id": "t0", "content": "ok"}]}}) + "\n")
        self.assertIsNotNone(self.close(background_tasks=[{"id": "a1", "type": "subagent", "status": "running"}]))

    def test_monitor_merges_too(self):
        self.tool("Monitor", command="gh pr checks 3 --watch && gh pr merge 3")
        still = [{"id": "m1", "type": "monitor", "status": "running", "command": "gh pr checks 3 --watch && gh pr merge 3"}]
        self.assertIsNone(self.close(background_tasks=still))
        self.assertIsNotNone(self.close())

    def test_what_a_subagent_never_got_to_run(self):
        server = {"id": "b9", "type": "shell", "status": "running", "command": "npm run dev"}
        still = [{"id": "a1", "type": "subagent", "status": "running"}, server]
        rejection = json.dumps({"type": "user", "isSidechain": True, "message": {"content": [{"type": "tool_result", "tool_use_id": "t0", "is_error": True,
                              "content": "The user doesn't want to proceed with this tool use."}]}}) + "\n"
        self.from_a_subagent("gh pr merge 3")
        self.assertIsNone(self.close(background_tasks=still))
        self.from_a_subagent(cut=rejection)
        self.assertIsNone(self.close(background_tasks=still))
        self.assertIsNone(self.close())
        self.from_a_subagent("gh pr merge 3", cut=rejection, name="agent-a2.jsonl")  # rejected before the close, with another call in progress
        self.assertIsNone(self.close(background_tasks=still))
        self.from_a_subagent("gh pr merge 4", name="agent-a3.jsonl")  # it was left without a result and no longer runs: the server doesn't hide it
        self.assertIsNotNone(self.close(background_tasks=[server]))

    def test_one_of_a_workflow_that_goes_on(self):
        self.from_a_subagent("gh pr merge 3", name="workflows/wf_1/agent-b.jsonl")
        self.assertIsNone(self.close(background_tasks=[{"id": "w1", "type": "workflow", "status": "running"}]))
        self.assertIsNotNone(self.close())

    def test_it_does_not_store_what_the_command_says(self):
        command = "TOKEN=secret gh pr merge 3"
        self.bash(command)
        self.assertIsNone(self.close(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": command}]))
        stored = [p.read_text() for p in self.state.rglob("*") if p.is_file()]
        self.assertTrue([x for x in stored if "pr merge" in x])
        self.assertFalse([x for x in stored if "secret" in x])

    def test_the_vault_committed_in_the_background(self):
        self.tool("mcp__gmail__get_thread", ago=100, id="1")
        command = f"cd {self.vault} && git add People/Ana.md && git commit -m x"
        self.bash(command, ago=90)
        still = [{"id": "b1", "type": "shell", "status": "running", "command": command}]
        self.assertIsNone(self.close(background_tasks=still))
        (self.vault / "People").mkdir()
        (self.vault / "People/Ana.md").write_text("x")
        self.git(self.vault, "add", "-A")
        self.git(self.vault, "commit", "-qm", "x", ago=60)
        self.ends("t2")
        self.assertIsNone(self.close())

    def test_a_subagent_that_is_still_merging(self):
        self.from_a_subagent("gh pr merge 3")
        still = [{"id": "a1", "type": "subagent", "status": "running"}]
        self.assertIsNone(self.close(background_tasks=still))
        previous, self.lines = self.lines, [None]
        self.result("ok", error=False)
        result = {**self.lines[-1], "isSidechain": True}
        self.lines = previous
        self.from_a_subagent(cut=json.dumps(result) + "\n")
        self.assertIsNotNone(self.close(background_tasks=still))
        self.from_a_subagent("gh pr merge 4 -R acme/faro")  # and one that was cut halfway
        self.assertIsNone(self.close(background_tasks=still))
        self.assertIsNotNone(self.close())

    def test_several_subagents_do_not_come_in_order(self):
        for k, ago in enumerate((2, 20, 35, 50)):
            previous, self.lines = self.lines, []
            self.bash("gh pr merge 1", ago=ago * 60)
            line, self.lines = self.lines[0], previous
            self.from_a_subagent(cut=json.dumps({**line, "isSidechain": True}) + "\n", name=f"agent-{k}.jsonl")
            p = self.transcript.with_suffix("") / f"subagents/agent-{k}.jsonl"
            os.utime(p, (self.now - ago * 60,) * 2)
        self.note("the first one, merged", "- a", ago=3600)
        self.assertIsNotNone(self.close())

    def test_what_the_main_one_wrote_down_is_not_hidden_by_an_earlier_subagent(self):
        self.tool("mcp__gmail__get_thread", id="1")
        self.tool("Write", ago=30, file_path=str(self.vault / "People/Ana.md"))
        previous, self.lines = self.lines, []
        self.tool("Write", ago=3 * 3600, file_path=str(self.vault / "People/Beto.md"))
        line, self.lines = self.lines[0], previous
        self.from_a_subagent(cut=json.dumps({**line, "isSidechain": True}) + "\n")
        self.assertIsNone(self.close())

    def test_a_merge_does_not_wait_for_what_runs_in_the_background(self):
        self.bash("gh pr merge 1")
        self.assertIsNotNone(self.close(background_tasks=[{"type": "shell", "status": "running", "command": "npm run dev"}]))


class Work(Base):
    def test_repo_of_each_command(self):
        r = str(self.repo)
        for command, expected in {
            f"cd {r} && git add -A && git commit -m 'x'": [("aurora", "commit", False)],
            f"git -C {r} push origin main:main": [("aurora", "push", False)],
            "gh pr merge 3 --repo acme/faro --squash": [("faro", "pr merge", True)],
            'for r in a b; do gh pr merge 1 -R "acme/$r"; done': [("a", "pr merge", True), ("b", "pr merge", True)],
            f"for d in {r} /tmp/x; do for k in 1 2; do (cd $d && git push); done; done; git push": [("aurora", "push", False)] * 3,
            "for d in */ $(ls); do git -C $d push; git commit; done": [("aurora", "commit", False)],
            f"upload() {{\n  cd $1 && git push\n}}\ncd /\nupload {r}; git commit -m x": [("aurora", "push", False), ("aurora", "commit", False)],
            f"{{ a() {{\nb() {{\ncd /\n}}\nb x\ngit -C $1 push\n}}\na {r}\n}}": [("aurora", "push", False)],
            f"function go {{ cd {r}; }}; cd / && git push; go; git push; f() {{ git push; }}": [("aurora", "push", False)],
            "git push --dry-run": [],
            "cat > b.md <<'EOF'\ngit push origin main\nEOF": [],
            "git commit -F - <<'E' && git push\ngit push\nE\ngh pr create": [("aurora", "commit", False), ("aurora", "push", False), ("aurora", "pr create", False)],
            'grep -rn "git push" docs/': [],
            'echo "run git commit whenever you like"; rg "gh pr merge" .github': [],
            "GIT_EDITOR=true caffeinate -i git commit --amend": [("aurora", "commit", False)],
            "if git push; then echo ok; fi": [("aurora", "push", False)],
            f"zsh -lc 'cd {r} && git push'": [("aurora", "push", False)],
            f"cd / && bash -c 'git -C {r} push'": [("aurora", "push", False)],
            # what is in quotes, in a comment or in a heredoc is text
            'rg -n "gh pr create|gh pr merge" .github/ docs/; grep -E "(git push|gh pr merge)" x': [],
            'gh issue create --body "Steps:\ngit push\ngh pr merge 3"': [],
            "echo 'one\ngit push'; ls # git push\n# don't; git push\n": [],
            "cat <<'END-DOC'\ngit push\nEND-DOC\ncat <<\\EOF\ngit push\nEOF\n": [],
            "# don't\ngit push": [("aurora", "push", False)],
            'NEW=$(git commit-tree x)': [],
            # where it stands
            f"W={r}; cd / && git -C $W commit -m x": [("aurora", "commit", False)],
            f'export W="{r}"\ncd "${{W}}" && gh pr merge 3': [("aurora", "pr merge", True)],
            'cd "$(git rev-parse --show-toplevel)" && git push': [("aurora", "push", False)],
            "(cd /tmp && make) && git push 2>&1 | tail -1": [("aurora", "push", False)],
            f"W={r}; (W=/; cd / && cd -); cd /; (cd {r}); git -C $W push": [("aurora", "push", False)],
            "cd /tmp && cd - && git push": [("aurora", "push", False)],
            "cd $UNKNOWN && git push": [],
            f'cd {r}; R=$(git rev-parse --show-toplevel 2>/dev/null); cd /; git -C "$R" push; git -C "$(git -C "{r}" rev-parse --show-toplevel)" push':
                [("aurora", "push", False)] * 2,
            f"pushd / && popd && git push; W={r}/; cd /; git -C ${{W%/}} push; git -C ${{NOTHING:-{r}}} push; D={r}; cd ${{NOTHING:-${{D}}}} && git push": [("aurora", "push", False)] * 4,
            f'cd /; cd {r} && git -C "$PWD" push; W=/x/code/faro/; cd ${{W%/}}2 && git commit -m x': [("aurora", "push", False), ("faro2", "commit", False)],
            # options
            'git -c user.name="Ana Pérez" --no-pager -c a=b commit -m "Fix the --help"': [("aurora", "commit", False)],
            f"cd / && git -c a=b -C {r} push": [("aurora", "push", False)],
            "git push -n; git commit --help": [],
            'git commit --allow-empty-message -m ""': [("aurora", "commit", False)],
            "git push>/dev/null 2>&1 </dev/null; >x git push&>y; git push <<<no": [("aurora", "push", False)] * 3,
            "time -p git push; env -u X A=1 git push; timeout -s KILL 30s git push; nice -n 5 git push": [("aurora", "push", False)] * 4,
            'eval "git push"; X="git push"; eval $X': [("aurora", "push", False)] * 2,
            "bash <<'EOF'\ngit push\nEOF\nsudo bash -s <<EOF && git commit\ngit push\nEOF\ncat bash <<EOF\nx\nEOF":
                [("aurora", "push", False), ("aurora", "push", False), ("aurora", "commit", False)],
            "echo $'it\\'s'; git push; cat <<A\n  A\ngit commit\nA\ncat <<-B\n\tB\ngit push": [("aurora", "push", False)] * 2,
            "cat <<'E'\r\ngit commit\r\nE\r\ngit push\r\n": [("aurora", "push", False)],
            # what the title or the body of a PR says doesn't change its repo
            'gh pr create --title "Tests" --body "Run vitest --reporter verbose"': [("aurora", "pr create", False)],
            "gh pr merge 12 --squash --body 'Goes with https://github.com/acme/api/pull/9 -R acme/x'": [("aurora", "pr merge", True)],
            "gh pr merge 12 --body https://github.com/acme/api/pull/9; gh pr create -t --repo -b https://github.com/a/b/pull/1": [("aurora", "pr merge", True), ("aurora", "pr create", False)],
            'URL="$(gh pr create \\\n  --title "a (b)" --repo acme/faro)"; echo `git push`': [("faro", "pr create", False), ("aurora", "push", False)],
            "gh pr merge https://github.com/acme/faro/pull/3 --squash": [("faro", "pr merge", True)],
            "gh pr merge 3 -R=acme/faro.git": [("faro", "pr merge", True)],
            'gh pr merge 3 -R "acme/$UNKNOWN"': [],
            "gh pr -R acme/faro merge 3; gh pr view 3 merge; gh pr --repo acme/faro view 3": [("faro", "pr merge", True)],
            "gh api -X PUT repos/acme/faro/pulls/12/merge -f merge_method=squash": [("faro", "pr merge", True)],
            "timeout --signal KILL 60 gh pr merge 3; stdbuf -o L gh pr merge 3": [("aurora", "pr merge", True)] * 2,
            "op run --env-file x -- gh pr merge 3 -R acme/faro": [("faro", "pr merge", True)],
            "gh pr merge 3 --disable-auto": [],
            "gh api -X PUT repos/:owner/:repo/pulls/3/merge": [("aurora", "pr merge", True)],
            "GH_REPO=acme/Faro gh pr merge 3; gh pr merge 4": [("faro", "pr merge", True), ("aurora", "pr merge", True)],
            "export GH_REPO=github.com/acme/faro; gh pr merge 3; gh pr merge 4 -R acme/rotor": [("faro", "pr merge", True), ("rotor", "pr merge", True)],
            "GH_REPO=$UNKNOWN gh pr merge 3; GH_REPO=$A/$B gh pr merge 4": [("aurora", "pr merge", True)] * 2,
            "GH_REPO=acme/faro bash -c 'gh pr merge 3'; gh pr merge 4": [("faro", "pr merge", True), ("aurora", "pr merge", True)],
            "declare -x GH_REPO=acme/faro; gh pr merge 3; unset GH_REPO; gh pr merge 4": [("faro", "pr merge", True), ("aurora", "pr merge", True)],
            "GH_REPO=acme/faro gh api -X PUT repos/{owner}/{repo}/pulls/3/merge": [("faro", "pr merge", True)],
            "R=$(gh repo view --json nameWithOwner -q .nameWithOwner); gh pr merge 3 -R $R; gh pr merge 3 --repo=${R}": [("aurora", "pr merge", True)] * 2,
            "R=$(gh repo view --json nameWithOwner -q .nameWithOwner); gh api -X PUT repos/$R/pulls/3/merge": [("aurora", "pr merge", True)],
            "N=3; gh api --method=PUT /repos/{owner}/{repo}/pulls/$N/merge": [("aurora", "pr merge", True)],
            "gh api repos/acme/faro/pulls/12/merge; gh api -X PUT repos/acme/faro/pulls/12/reviews; gh api -X PUT repos/acme/$R/pulls/1/merge": [],
            "echo 12 | xargs -n1 gh pr merge --squash": [("aurora", "pr merge", True)],
            "ls | xargs -P 4 -I {} gh pr merge {} -R acme/faro": [("faro", "pr merge", True)],
            "gtimeout -k 5 60 gh pr merge 12": [("aurora", "pr merge", True)],
            "case $x in a) git push;; esac": [("aurora", "push", False)],
            "wacli messages list --chat x": [(guard.EXTERNAL, "read", False)],
        }.items():
            with self.subTest(command):
                self.assertEqual(guard.work(command, r), expected)

    def test_redirections_are_not_words(self):
        self.assertEqual(guard.commands("git push 2>&1 >/dev/null 1>x 2 >y"), [["git", "push", "2"]])

    def test_a_huge_command_does_not_take_long(self):
        previous = time.time()
        for command in ("cat <<a\n" * 60000, "".join(f"f{i}() {{ f{i + 1}; f{i + 1}; }}\n" for i in range(40)) + "f0\n", "".join(f'K{i}="$HOME/v{i}"\n' for i in range(3000)), "$(" * 3000, "a" * 200000, '"' * 9999, '"' + "a\n$b " * 60000 + '"\n',
                        "A=x\n" + 'A="$A$A"\n' * 60 + "cd $A\n", "for a in 1 2 3 4 5 6 7 8 9; do " * 12 + "ls;" + "done;" * 12, "f() { f; f; }; f; "):
            guard.work(command + "git push", str(self.repo))
        self.assertLess(time.time() - previous, 10)

    def test_ways_of_naming_the_repo(self):
        p = self.vault / "Projects/faro.md"
        for fm in ('type: "project"\nrepos: [Faro]', "type: project\nrepos:\n- acme/Faro\nsummary: x", "type: project\nrepo: ~/code/Faro",
                   "type: project\nrepos: [https://github.com/acme/faro.git]", "type: project\nrepos: ['My Thesis', Faro]", 'type: project\nrepos:\n- "acme/Faro"\n- "My Thesis"'):
            p.write_text(f"---\n{fm}\n---\n")
            self.assertEqual(guard.notes_by_repo().get("faro"), ["Projects/faro.md"], fm)
        self.assertEqual(guard.notes_by_repo().get("my thesis"), ["Projects/faro.md"])

    def test_a_remote_with_a_trailing_slash(self):
        self.git(self.repo, "remote", "set-url", "origin", "https://github.com/acme/Aurora.git/")
        self.assertEqual(guard.repo_of(str(self.repo)), "aurora")

    def test_deleted_worktree(self):
        self.assertEqual(guard.repo_of("/Users/x/code/Aurora-wt/login"), "aurora")
        self.assertIsNone(guard.repo_of("/Users/x/code/.faro-wt/a"))
        (self.repo.parent / "Faro-wt").mkdir()  # the one that holds them isn't a repo
        self.assertEqual([guard.repo_of(str(self.repo.parent / d)) for d in ("Faro-wt", "Faro-wt/x")], ["faro"] * 2)

    def test_simulate_says_when_it_would_have_blocked(self):
        self.bash("git push", ago=120)
        self.lines.append({"type": "system", "subtype": "stop_hook_summary", "timestamp": iso(self.now)})
        self.transcript.write_text("".join(json.dumps(x) + "\n" for x in self.lines))
        out = io.StringIO()
        with redirect_stdout(out):
            guard.simulate([str(self.transcript)])
        self.assertIn("closes=1 blocks=1", out.getvalue())
        self.assertFalse(self.state.exists())

    def test_with_git_dir_set_it_looks_at_the_repo_of_the_folder(self):
        self.git(self.vault, "remote", "add", "origin", "https://github.com/ana/notes.git")
        with mock.patch.dict(os.environ, {"GIT_DIR": str(self.vault / ".git")}):
            self.assertEqual(guard.repo_of(str(self.repo)), "aurora")

    def test_a_long_session_reads_the_beginning_and_the_end(self):
        self.lines = [self.user("Read /x/BRIEF.md")] + [self.user("filler " * 20) for _ in range(300)]
        self.bash("git push")
        with mock.patch.object(guard, "READ_MAX", 5000):
            self.assertIsNone(self.close())
        self.assertTrue(json.loads((self.state / "abc.json").read_text())["agent"])


class Installed(Base):
    """The whole script, as Claude Code runs it: its copy of the planner, its `state/config.json` and the vault in ~/second-brain."""

    def run_hook(self, config=None, vocabulary=(Path(guard.__file__).parents[1] / "vocabulary.json").read_text(), link=None):
        planner = self.vault.parent / "planner"
        shutil.rmtree(self.state, ignore_errors=True)
        for d in ("scripts", "state"):
            (planner / d).mkdir(parents=True, exist_ok=True)
        script = planner / "scripts/vault-up-to-date.py"
        for p in (Path(guard.__file__), Path(guard.__file__).with_name("vocabulary.py")):
            shutil.copy(p, planner / "scripts")
        (planner / "vocabulary.json").unlink(missing_ok=True)
        if vocabulary is not None:
            (planner / "vocabulary.json").write_text(vocabulary)
        if link:
            link.parent.mkdir()
            link.symlink_to(script)
        if config is not None:
            (planner / "state/config.json").write_text(config if isinstance(config, str) else json.dumps(config))
        self.transcript.write_text("".join(json.dumps(x) + "\n" for x in self.lines))
        env = {k: v for k, v in os.environ.items() if not k.startswith("VAULT_HOOK")}
        r = subprocess.run([sys.executable, str(link or script), "hook"], capture_output=True, text=True,
                           input=json.dumps({"transcript_path": str(self.transcript)}),
                           env={**env, "HOME": str(self.vault.parent), "VAULT_HOOK_STATE": str(self.state)})
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return json.loads(r.stdout) if r.stdout else None

    def test_it_blocks_and_the_configuration_silences_it(self):
        self.bash("git push")
        self.assertEqual(self.run_hook()["decision"], "block")
        self.assertEqual({p.stat().st_mode & 0o077 for p in self.state.rglob("*")}, {0})  # only its owner reads it
        for own in ({"no_note": ["Aurora"]}, {"no_note": "acme/aurora"}, {"agents": "^hey"}):
            with self.subTest(own):
                self.assertIsNone(self.run_hook({"vault_up_to_date": own}))
        for own in ({"sin_nota": ["Aurora"]}, {"sin_nota": "acme/aurora"}, {"agentes": "^hey"}):
            with self.subTest(own):
                self.assertIsNone(self.run_hook({"vault_al_dia": own}))
                self.assertIsNone(self.run_hook({"vault_up_to_date": own}))

    def test_an_argument_it_does_not_know_does_not_wait_for_an_event(self):
        for args in (["--help"], ["simular", "x.jsonl"]):
            r = subprocess.run([sys.executable, guard.__file__, *args], capture_output=True, text=True, stdin=subprocess.PIPE, timeout=20)
            self.assertEqual((r.returncode, r.stderr.split(":")[0]), (64, "usage"))

    def test_a_badly_written_configuration_does_not_break_it_and_is_said(self):
        self.bash("git push")
        for config in ('{"a": 1,}', {"vault_up_to_date": ["aurora"]}, {"vault_up_to_date": {"agents": "("}}):
            with self.subTest(config):
                self.assertIn("is written wrong", self.run_hook(config)["reason"])
        for config in ("[]", {"overview": ["x"]}, {"vault_up_to_date": {"days_without_note": "x"}}, "\ufeff{}"):
            with self.subTest(config):
                self.assertNotIn("is written wrong", self.run_hook(config)["reason"])

    def test_the_rest_of_the_configuration_in_spanish(self):
        other = self.vault.rename(self.vault.with_name("notes"))
        self.bash("git push")
        self.assertIsNone(self.run_hook())  # there is no vault where it looks by default
        self.assertIn(str(other), self.run_hook({"panorama": {"vault": str(other)}})["reason"])
        self.assertIn(str(other), self.run_hook({"overview": {"vault": str(other)}})["reason"])
        self.git(self.repo, "remote", "set-url", "origin", "https://github.com/x/Newrepo.git")
        os.utime(self.transcript, (self.now - 86400,) * 2)
        for days, blocks in ((0, True), (10 ** 6, False)):  # more days than there have been since 1970
            for config in ({"vault_up_to_date": {"days_without_note": days}}, {"vault_al_dia": {"dias_sin_nota": days}}):
                with self.subTest(config):
                    self.assertEqual(self.run_hook({**config, "panorama": {"vault": str(other)}}) is not None, blocks)

    def test_the_message_names_the_keys_the_configuration_has(self):
        self.git(self.repo, "remote", "set-url", "origin", "https://github.com/x/Newrepo.git")
        self.bash("git push")
        for config, key in ((None, "vault_up_to_date.no_note"), ({"vault_up_to_date": {}}, "vault_up_to_date.no_note"), ({"vault_al_dia": {"sin_nota": []}}, "vault_al_dia.sin_nota")):
            with self.subTest(config):
                self.assertIn(f"`{key}`", self.run_hook(config)["reason"])
        self.assertIn("`vault_al_dia` has to be an object", self.run_hook({"vault_al_dia": ["aurora"]})["reason"])
        self.assertIn("`agentes` isn't a valid regex", self.run_hook({"vault_al_dia": {"agentes": "("}})["reason"])

    def test_a_vocabulary_that_is_missing_or_broken_does_not_break_it_and_is_said(self):
        self.bash("git push")
        self.assertNotIn("vocabulary.json", self.run_hook()["reason"])
        for vocabulary in (None, "{", "[]", '{"config": {}, "vault": {}}', '{"config": {"agents": 3}, "vault": {"Current state": [], "Active tasks": []}}',
                           '{"config": {}, "vault": {"Current state": "Estado", "Active tasks": []}}',
                           '{"config": {}, "vault": {"Current state": [], "Active tasks": [""]}}'):
            with self.subTest(vocabulary):
                reason = self.run_hook({}, vocabulary)["reason"]
                self.assertIn("vocabulary.json can't be used", reason)
                self.assertIn(NOTE, reason)
                self.assertIn("update `## Current state` (", reason)
        self.assertIsNone(self.run_hook({"vault_up_to_date": {"no_note": ["Aurora"]}}, None))  # the English words go on working

    def test_through_a_link_in_another_repo(self):
        self.bash("git push")
        link = self.vault.parent / "elsewhere/guard.py"
        self.assertNotIn("vocabulary.json", self.run_hook({"vault_al_dia": {}}, link=link)["reason"])


class OtherWords(Base):
    """A vault in Spanish, or halfway: the same decisions, and the message names the section the note has."""
    body = SPANISH

    def test_regenerating_the_tasks_does_not_count_as_state(self):
        self.bash("git push", ago=600)
        self.note("old", "- b")
        self.assertIn("update `## Estado actual` (", self.close())

    def test_updating_the_state_does(self):
        self.bash("git push", ago=600)
        self.note("new", "- a")
        self.assertIsNone(self.close())

    def test_changing_the_name_of_the_tasks_is_still_regenerating_them(self):
        self.bash("git push", ago=600)
        self.body = SPANISH.replace("Tasks activas", "Active tasks")
        self.note("old", "- b")
        self.assertIn(NOTE, self.close())

    def old_note(self, name, text):
        (self.vault / name).write_text(text)
        self.git(self.vault, "add", "-A")
        self.git(self.vault, "commit", "-qm", "x", ago=86400)
        os.utime(self.vault / name, (self.now - 86400,) * 2)

    def test_the_section_of_each_note(self):
        self.bash("gh pr merge 1")
        self.old_note("Projects/faro.md", BODY.replace("Aurora", "Faro").format("x", "- a"))
        self.assertIn("update `## Estado actual` (", self.close())
        self.bash("gh pr merge 1 -R acme/faro", ago=50)
        self.assertIn("update `## Current state` (", self.close())
        self.bash("gh pr merge 2; gh pr merge 2 -R acme/faro", ago=45)
        self.assertIn("update `## Estado actual` or `## Current state` (", self.close())
        either = "update `## Current state` or `## Estado actual` ("  # not known: whichever the note they find has
        self.bash("gh pr merge 2 -R acme/rotor", ago=40)
        self.assertIn(either, self.close())
        self.old_note(NOTE, "---\ntype: project\nrepos: [Aurora]\n---\n### Estado actual\n")  # it has neither: that is another heading
        self.bash("gh pr merge 3", ago=30)
        self.assertIn(either, self.close())

    def test_a_deliverable_is_also_a_note_of_the_project(self):
        for kind in ("deliverable", "entregable"):
            (self.vault / "Projects/faro.md").write_text(f"---\ntype: {kind}\nrepos: [Faro]\n---\n")
            self.assertEqual(guard.notes_by_repo().get("faro"), ["Projects/faro.md"], kind)

    def test_simulate(self):
        self.bash("git push", ago=120)
        self.lines.append({"type": "system", "subtype": "stop_hook_summary", "timestamp": iso(self.now)})
        self.transcript.write_text("".join(json.dumps(x) + "\n" for x in self.lines))
        for state, blocks in (("old", 1), ("new", 0)):
            self.note(state, "- b", ago=60)
            out = io.StringIO()
            with redirect_stdout(out):
                guard.simulate([str(self.transcript)])
            self.assertIn(f"closes=1 blocks={blocks}", out.getvalue())


class CarriedOver(Base):
    """The first close after changing from the Spanish version, `vault-al-dia.py`: what it knew goes on counting."""

    def setUp(self):
        super().setUp()
        self.before = self.state.with_name("vault-al-dia")

    def left(self, name, content="", ago=60):
        p = self.before / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content if isinstance(content, str) else json.dumps(content, ensure_ascii=False))
        os.utime(p, (self.now - ago,) * 2)

    def session(self, **own):
        """What it left of this session, already read up to here."""
        read = sum(len(json.dumps(x)) + 1 for x in self.lines)
        self.left("abc.json", {"sesion": "abc", "leido": read, "subagentes": {}, "agente": False, "sdk": False, "pend": {}, "vault": 0.0, "commits": [],
                               "aviso": 0.0, "worktrees": {}, **own})

    def test_it_does_not_warn_again(self):
        self.bash("gh pr merge 1")
        self.session(aviso=self.now - 60)
        self.assertIsNone(self.close())
        self.bash("git push", ago=5)
        self.assertIsNone(self.close())  # nor about small things before two hours
        self.bash("gh pr merge 2", ago=5)
        self.assertIn("aurora (push, pr merge)", self.close())

    def test_what_was_pending(self):
        self.session(pend={"mensajes o mails de otros": {"desde": self.now - 90, "t": self.now - 60, "que": ["leídos"], "fuerte": False, "nota": self.now - 990},
                           "aurora": {"desde": self.now - 90, "t": self.now - 60, "que": ["push", "pr merge"], "fuerte": True, "nota": self.now - 990}})
        r = self.close()
        self.assertIn(f"- read {guard.EXTERNAL}: ", r)
        self.assertIn("- aurora (push, pr merge): ", r)
        self.assertIsNone(self.close())

    def test_a_merge_still_in_the_background(self):
        self.bash("gh pr merge 3")
        self.session()
        self.left("espera/t1", {"hechos": [["aurora", "pr merge", True]], "t": self.now - 60, "hasta": self.now + 86400, "tareas": ["b1"], "sesion": "abc", "agente": False})
        self.assertIsNone(self.close(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": "gh pr merge 3"}]))
        self.assertIn("aurora (pr merge)", self.close())
        self.assertIsNone(self.close())

    def test_the_marks_of_what_was_warned_about(self):
        self.git(self.repo, "remote", "set-url", "origin", "https://github.com/x/Newrepo.git")
        self.bash("gh pr merge 1")
        self.left("sin-nota/newrepo", ago=6 * 86400)
        self.assertIsNone(self.close())
        self.assertAlmostEqual((self.state / "no-note/newrepo").stat().st_mtime, self.now - 6 * 86400, delta=1)
        self.tool("mcp__gmail__get_thread", ago=30, id="1")
        shutil.rmtree(self.state)
        t = int(guard.seconds(self.lines[-1]["timestamp"]) * 1000)
        self.left(f"avisado/mensajes_o_mails_de_otros-{t}")  # this session is a fork of the one that warned
        self.assertIsNone(self.close())

    def test_only_the_first_time(self):
        self.session()
        self.close()
        self.left("sin-nota/newrepo")
        with mock.patch.object(sys, "stderr", io.StringIO()) as said:
            self.close()
        self.assertEqual(said.getvalue(), "")
        self.assertFalse((self.state / "no-note").exists())

    def test_what_makes_no_sense_stays_behind(self):
        self.bash("gh pr merge 1")
        self.left("sin-nota/newrepo")
        for k, content in enumerate(("{", "[]", "7", '{"pend": []}')):
            with self.subTest(content):
                shutil.rmtree(self.state, ignore_errors=True)
                self.left("abc.json", content)
                self.assertIsNotNone(self.close())
                self.assertTrue((self.state / "no-note/newrepo").exists())

    def test_if_it_cannot_be_read_it_starts_from_scratch(self):
        self.bash("gh pr merge 1")
        self.session()
        with mock.patch.object(Path, "rename", side_effect=PermissionError), mock.patch.object(sys, "stderr", io.StringIO()):
            self.assertIsNotNone(self.close())
        self.assertIsNone(self.close())
        self.assertEqual(sorted(p.name for p in self.state.parent.glob("tmp*")), [])


if __name__ == "__main__":
    unittest.main()
