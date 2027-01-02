"""python3 -m unittest discover -s scripts/tests"""

import contextlib
import datetime as dt
import importlib.util
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))  # vocabulary.py
spec = importlib.util.spec_from_file_location("check_tasks", HERE.parent / "check-tasks.py")
ct = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ct)

TODAY = dt.date(2026, 12, 15)
REPOS = {
    "my-app": {"slug": "org/my-app", "module": "app-note"},
    "other-app": {"slug": "me/other-app", "module": "college-project"},
    "no-remote": {"slug": None, "module": None},
}


def pr(number, title, body="", branch="x"):
    return {"number": number, "title": title, "body": body, "headRefName": branch,
            "mergedAt": "2026-12-10T10:00:00Z"}


class FakeGh:
    def __init__(self, states=None, prs=None, error=None):
        self.states, self.prs, self.error = states or {}, prs or {}, error
        self.listed = []

    def state(self, slug, n):
        if self.error:
            raise self.error
        if (slug, n) not in self.states:
            raise ct.GhFailed("HTTP 404")
        return self.states[slug, n]

    def merged_prs(self, slug):
        if self.error:
            raise self.error
        self.listed.append(slug)
        return self.prs.get(slug, [])


STATES = {
    ("org/my-app", 10): ("open", False, "Still open"),
    ("org/my-app", 11): ("closed", False, "Already done"),
}


class WithFixture(unittest.TestCase):
    def check(self, gh=None):
        with mock.patch.object(ct, "read_repos", return_value=REPOS):
            return ct.check(HERE / "fixtures", TODAY, gh)

    def ids(self, r, type_):
        return [a["id"] for a in r["alerts"] if a["type"] == type_]


class LocalAlerts(WithFixture):
    def test_overdue(self):
        # fine-due-today is due today, fine-done is closed and paused-overdue is in a paused milestone
        self.assertEqual(self.ids(self.check(), "overdue"), ["ms-bad", "bad-overdue"])

    def test_waits(self):
        # fine-wait has been waiting for exactly 14 days: not yet; bad-same-wait repeats the milestone's
        r = self.check()
        self.assertEqual(self.ids(r, "long-wait"), ["ms-bad", "bad-wait"])
        self.assertIn("Beto (the paper · and the journal) for 15 days",
                      [a["text"] for a in r["alerts"] if a["id"] == "ms-bad" and a["type"] == "long-wait"][0])

    def test_wait_with_al(self):
        # Spanish contracts "a el" into "al"
        ms = ct.parse_tasks((HERE / "fixtures/state-es/tasks.md").read_text()
                            .replace("esperando a Ana (la fecha) desde 2026-11-30", "esperando al proveedor (la fecha) desde 2026-11-30"))
        texts = [a["text"] for a in ct.wait_alerts(ms, TODAY)[0]]
        self.assertTrue(any("waiting on proveedor (la fecha) for 15 days" in t for t in texts), texts)
        for body in ("Restock — esperando al proveedor (la fecha) desde 2026-11-30",
                     "Restock — waiting on the supplier (the date) since 2026-11-30"):
            self.assertEqual(ct.title_of(body), "Restock")

    def test_wait_with_no_date_is_reported(self):
        self.assertTrue(any("bad-no-date" in n for n in self.check()["notes"]))

    def test_depends(self):
        texts = [a["text"] for a in self.check()["alerts"] if a["type"] == "broken-depends"]
        self.assertEqual(len(texts), 6)  # all from bad-depends; fine-due-today depends on an open one
        self.assertTrue(all(t.startswith("bad-depends") for t in texts))
        for dep, reason in [("fine-done", "marked done"), ("old-one", "is archived"),
                            ("old-two", "is paused"), ("no-such-task", "doesn't exist"),
                            ("ms-fine", "is a milestone"), ("Beto getting back to us", "isn't an id")]:
            with self.subTest(dep):
                self.assertTrue(any(dep in t and reason in t for t in texts), texts)

    def test_depends_on_nothing(self):
        for line in ("depends: none", "depende: nada", "depends: —"):
            ms = ct.parse_tasks("## P\n### M (id: ms-m)\n- [ ] T (id: t-t) — " + line)
            self.assertEqual(ct.depends_alerts(ms, set(), set()), [], line)

    def test_no_closes_when(self):
        # ms-fine has it, ms-no-closing-decided says "—" (the user's decision), ms-bad is waiting and ms-paused isn't active
        self.assertEqual(self.ids(self.check(), "no-closes-when"), ["ms-no-closing"])
        for value, flagged in (("—", 0), ("", 1)):
            ms = ct.parse_tasks("## P\n### M (id: ms-m)\npriority: should · status: active\ncloses when: " + value)
            self.assertEqual(len(ct.closing_alerts(ms)), flagged)


class GithubAlerts(WithFixture):
    def test_closed_ref(self):
        r = self.check(FakeGh(STATES))
        self.assertEqual(self.ids(r, "closed-ref"), ["bad-cite"])  # #10 is open
        self.assertTrue(any("#12 (no-repo)" in n for n in r["notes"]))

    def test_pr_with_id(self):
        prs = {"org/my-app": [
            pr(1, "Fix", "closes bad-cite in the planner"),
            pr(2, "Other", "touches bad-overdue-more and my-bad-wait"),  # similar ids: no
            pr(3, "Other", "fine-done"),                                 # already closed: no
            pr(4, "Branch", branch="feat/fine-other"),
        ]}
        r = self.check(FakeGh(STATES, prs))
        self.assertEqual(self.ids(r, "pr-with-id"), ["fine-other", "bad-cite"])

    def test_one_query_per_repo(self):
        gh = FakeGh(STATES)
        self.check(gh)
        self.assertEqual(gh.listed, ["me/other-app", "org/my-app"])

    def test_no_network_says_so_and_goes_on(self):
        r = self.check(FakeGh(error=ct.GhUnavailable("error connecting to api.github.com")))
        self.assertIn("skipped", r["github"])
        self.assertIn("error connecting", ct.to_markdown(r))
        self.assertTrue(self.ids(r, "overdue"))
        self.assertFalse(self.ids(r, "closed-ref"))

    def test_gh_not_installed(self):
        with mock.patch.object(ct.shutil, "which", return_value=None):
            r = self.check(ct.Gh())
        self.assertIn("is not installed", r["github"])

    def test_one_failed_query_is_noted(self):
        r = self.check(FakeGh({("org/my-app", 10): ("open", False, "x")}))
        self.assertEqual(r["github"], "ok")
        self.assertTrue(any("my-app#11" in n for n in r["notes"]))

    def test_hitting_the_pr_limit_is_reported(self):
        many = [pr(i, "x") for i in range(ct.PR_LIMIT)]
        r = self.check(FakeGh(STATES, {"org/my-app": many}))
        self.assertTrue(any("last %d merged PRs" % ct.PR_LIMIT in n for n in r["notes"]))


class RepoDeduction(unittest.TestCase):
    MINE, OTHER = "org/my-app", "me/other-app"

    def test_cases(self):
        for text, note, refs, loose in [
            ("see https://github.com/a/b/pull/5", None, {("a/b", 5)}, []),
            ("see a/b#5", None, {("a/b", 5)}, []),
            ("my-app #5 and other-app#6", None, {(self.MINE, 5), (self.OTHER, 6)}, []),
            ("in my-app, PR #5", None, {(self.MINE, 5)}, []),
            ("the #5", "app-note", {(self.MINE, 5)}, []),
            ("the #5", "other-note", set(), [5]),                          # nothing tells which
            ("from my-app or other-app, the #5", "app-note", set(), [5]),  # ambiguous
            ("PR #3 in their repo", "app-note", set(), [3]),               # someone else's repo
            ("el PR #3 de su repo", "app-note", set(), [3]),
            ("el PR #3 en otro repo", "app-note", set(), [3]),
        ]:
            with self.subTest(text):
                self.assertEqual(ct.refs_in(text, note, REPOS), (refs, loose))


class SpanishData(WithFixture):
    """fixtures/state-es is the same file as fixtures/state, written in Spanish."""

    IDS = {"ms-sano": "ms-fine", "sano-vence-hoy": "fine-due-today", "sano-otra": "fine-other",
           "sano-espera": "fine-wait", "ms-roto": "ms-bad", "rota-vencida": "bad-overdue",
           "rota-espera": "bad-wait", "rota-cita": "bad-cite", "rota-depende": "bad-depends",
           "rota-misma-espera": "bad-same-wait", "rota-sin-fecha": "bad-no-date",
           "ms-sin-cierre": "ms-no-closing", "sin-repo": "no-repo",
           "ms-sin-cierre-decidido": "ms-no-closing-decided", "ms-pausado": "ms-paused",
           "pausada-vencida": "paused-overdue"}

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        shutil.copytree(HERE / "fixtures/state-es", self.root / "state")

    def check_es(self, gh):
        repos = {"mi-app": {"slug": "org/my-app", "module": "nota-app"}, "other-app": REPOS["other-app"]}
        with mock.patch.object(ct, "read_repos", return_value=repos):
            return ct.check(self.root, TODAY, gh)

    def test_same_alerts_as_in_english(self):
        es = self.check_es(FakeGh(STATES, {"org/my-app": [pr(1, "Arreglo", "cierra rota-cita"), pr(2, "x", "sano-hecha")]}))
        en = self.check(FakeGh(STATES, {"org/my-app": [pr(1, "Fix", "closes bad-cite"), pr(2, "x", "fine-done")]}))
        self.assertEqual([(a["type"], self.IDS[a["id"]]) for a in es["alerts"]],
                         [(a["type"], a["id"]) for a in en["alerts"]])
        self.assertEqual({a["type"] for a in es["alerts"]}, set(ct.TITLES))
        reasons = [[a["text"].split("which", 1)[1] for a in r["alerts"] if a["type"] == "broken-depends"] for r in (es, en)]
        self.assertEqual(*reasons)
        self.assertTrue(any("rota-sin-fecha" in n for n in es["notes"]))
        self.assertTrue(any("#12 (sin-repo)" in n for n in es["notes"]))

    def test_comes_out_in_english(self):
        es, en = self.check_es(None), self.check()
        self.assertEqual(len(es["milestones"]), len(en["milestones"]))
        for a, b in zip(es["milestones"], en["milestones"]):
            self.assertEqual((self.IDS[a["id"]], a["priority"], [self.IDS[t] for t in a["tasks"]]),
                             (b["id"], b["priority"], b["tasks"]))
        self.assertEqual([m["status"] for m in es["milestones"]],
                         ["active", "waiting on Beto (el paper · y la revista) since 2026-11-30",
                          "active; con ayuda de Beto", "active", "paused"])

    def test_status(self):
        for es, en in [("en pausa", "paused"), ("cerrado", "closed"),
                       ("esperando al banco (el alta) desde: sin dato", "waiting on banco (el alta) since: unknown"),
                       ("esperando a Ana", "waiting on Ana"),
                       ("esperando aprobación", "esperando aprobación"), ("otra cosa", "otra cosa")]:
            with self.subTest(es):
                self.assertEqual(ct.canon_status(es), en)

    def test_paused_file(self):
        state = self.root / "state"
        self.assertEqual(ct.paused_file(state).name, "tasks-pausadas.md")
        (state / "tasks-paused.md").write_text("")
        self.assertEqual(ct.paused_file(state).name, "tasks-paused.md")


class Output(unittest.TestCase):
    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = ct.main(list(args) + ["--no-gh", "--today", "2026-12-15"])
        return rc, out.getvalue(), err.getvalue()

    def test_zero_even_with_alerts_and_json(self):
        rc, out, _ = self.run_main("--root", str(HERE / "fixtures"), "--json")
        self.assertEqual(rc, 0)
        d = json.loads(out)
        self.assertTrue(d["alerts"])
        self.assertEqual(d["milestones"][0]["tasks"], ["fine-due-today", "fine-other", "fine-wait"])

    def test_could_not_read(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.run_main("--root", d)[0], 2)
            shutil.copytree(HERE / "fixtures" / "state", Path(d) / "state")
            (Path(d) / "state" / "tasks.md").write_text("# another format\n- [ ] something\n")
            rc, _, err = self.run_main("--root", d)  # zero milestones isn't "no alerts"
            self.assertEqual(rc, 2)
            self.assertIn("no milestones", err)

    def test_fresh_install_with_no_paused_or_archive(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "state").mkdir()
            shutil.copy(HERE / "fixtures" / "state" / "tasks.md", Path(d) / "state")
            self.assertEqual(self.run_main("--root", d)[0], 0)


if __name__ == "__main__":
    unittest.main()
