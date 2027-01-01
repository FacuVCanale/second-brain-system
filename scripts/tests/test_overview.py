#!/usr/bin/env python3
"""python3 -m unittest scripts/tests/test_overview.py"""
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / ".claude/skills/overview"))
import gather  # noqa: E402

TASKS = """# Projects

## One

### Delivery (id: ms-delivery)
priority: must · status: waiting on Ana (the figure) since 2026-12-01 · due: 2027-01-07 · note: [[x]]
closes when: it was delivered
next: ask for the figure
- [ ] Gather everything (id: a) — due 2026-12-29
  - [ ] a sub-item — due 2026-12-01
- [ ] Get the signature — waiting on Beto (the signature, by email) since 2026-12-16 (id: b)
- [x] Already done (id: c) — DONE 2026-12-25
- [ ] Restock — waiting on the supplier (the date) since 2026-12-20 (id: d)

## Unsorted
- Buy something
"""

TASKS_ES = """# Proyectos

## Uno

### Entrega (id: ms-delivery)
prioridad: tengo que · estado: esperando a Ana (el dato) desde 2026-12-01 · vence: 2027-01-07 · nota: [[x]]
cierra cuando: se entregó
próxima: pedir el dato
- [ ] Juntar todo (id: a) — vence 2026-12-29
  - [ ] un sub-ítem — vence 2026-12-01
- [ ] Conseguir la firma — esperando a Beto (la firma, por mail) desde 2026-12-16 (id: b)
- [x] Ya está (id: c) — HECHA 25/12
- [ ] Reponer — esperando al proveedor (la fecha) desde 2026-12-20 (id: d)

## Bandeja
- Comprar algo
"""


class Tasks(unittest.TestCase):
    def setUp(self):
        self.f = {x["id"]: x for x in gather.read_tasks(TASKS)}

    def test_milestone(self):
        m = self.f["ms-delivery"]
        self.assertEqual((m["priority"], m["due"], m["next"]), ("must", date(2027, 1, 7), "ask for the figure"))
        self.assertEqual((m["waiting"], m["since"]), ("Ana (the figure)", date(2026, 12, 1)))

    def test_tasks(self):
        self.assertEqual(set(self.f), {"ms-delivery", "a", "b", "c", "d"})  # neither sub-items nor unsorted
        self.assertEqual(self.f["a"]["due"], date(2026, 12, 29))
        self.assertEqual(self.f["b"]["title"], "Get the signature")
        self.assertEqual(self.f["b"]["waiting"], "Beto (the signature, by email)")
        self.assertTrue(self.f["c"]["done"])
        self.assertEqual((self.f["d"]["title"], self.f["d"]["waiting"]), ("Restock", "the supplier (the date)"))

    def test_in_spanish_it_reads_the_same(self):
        es = {x["id"]: x for x in gather.read_tasks(TASKS_ES)}
        free = ("title", "ms", "next", "waiting")  # the user's own words stay as they are
        self.assertEqual([{k: v for k, v in x.items() if k not in free} for x in es.values()],
                         [{k: v for k, v in x.items() if k not in free} for x in self.f.values()])
        self.assertEqual((es["ms-delivery"]["next"], es["ms-delivery"]["waiting"]), ("pedir el dato", "Ana (el dato)"))
        self.assertEqual((es["b"]["title"], es["b"]["waiting"]), ("Conseguir la firma", "Beto (la firma, por mail)"))
        self.assertEqual((es["d"]["title"], es["d"]["waiting"]), ("Reponer", "el proveedor (la fecha)"))

    def test_the_sections_come_out_the_same_in_either_language(self):
        outs = []
        for text in (TASKS, TASKS_ES):
            with tempfile.TemporaryDirectory() as d, mock.patch.object(gather, "PLANNER", Path(d)), \
                    mock.patch.object(gather, "run", return_value=""):
                Path(d, "state").mkdir()
                Path(d, "state/tasks.md").write_text(text)
                outs.append(gather.planner(date(2026, 12, 30), 7))
        self.assertIn("### Overdue\n- 2026-12-29 Gather everything (Delivery, a)", outs[0])
        self.assertIn("### Due the week after\n- 2027-01-07 Delivery (milestone, ms-delivery)", outs[0])
        self.assertIn("### Waiting\n- 29 days, Ana (the figure): Delivery", outs[0])
        self.assertIn("### Next action of each `must`\n- Delivery: ask for the figure", outs[0])
        self.assertIn("### Next action of each `must`\n- Entrega: pedir el dato", outs[1])
        self.assertIn("### Marked done, not archived\n- Ya está (Entrega, c)", outs[1])
        en, es = ([x for x in o.splitlines() if not x.startswith("- ")] for o in outs)
        self.assertEqual(en, es)
        self.assertEqual(len(outs[0].splitlines()), len(outs[1].splitlines()))


class Messages(unittest.TestCase):
    Z = timezone(timedelta(hours=1))

    def m(self, **k):
        return {"Timestamp": "2026-12-30T23:12:46Z", "FromMe": False, "SenderName": "Ana", "MsgID": "M1", **k}

    def test_text_in_the_zone(self):
        self.assertEqual(gather.message_line(self.m(Text="hello\nthere"), self.Z), "2026-12-31 00:12 Ana: hello there")

    def test_audio_carries_the_id(self):
        self.assertIn("[audio M1]", gather.message_line(self.m(MediaType="audio", Text=""), self.Z))

    def test_a_reaction_and_an_empty_one_are_left_out(self):
        self.assertIsNone(gather.message_line(self.m(Text="x", ReactionToID="z"), self.Z))
        self.assertIsNone(gather.message_line(self.m(Text=""), self.Z))

    def test_chats(self):
        self.assertEqual(gather.read_chats("# note\n1@g.us | One | two\n\n"), [("1@g.us", "One | two")])

    def test_if_the_sync_does_not_finish_it_uses_what_is_there(self):
        def run(cmd, *a, **k):
            return '{"data": {"messages": [%s]}}' % gather.json.dumps(self.m(Text="hello")) if "messages" in cmd else '{"data": []}'
        with tempfile.NamedTemporaryFile("w", suffix=".txt") as f, \
                mock.patch.object(gather, "run", run), \
                mock.patch.object(gather.subprocess, "run", side_effect=subprocess.TimeoutExpired("wacli", 90)):
            f.write("1@g.us | One\n")
            f.flush()
            with mock.patch.object(gather, "CHATS", Path(f.name)):
                text = gather.whatsapp(date(2026, 12, 24), self.Z)
        self.assertIn("COULD NOT confirm", text)
        self.assertIn("Ana: hello", text)


class Vault(unittest.TestCase):
    def test_without_a_copy_on_github_it_is_not_a_failure(self):
        with tempfile.TemporaryDirectory() as d:
            def git(*a):
                subprocess.run(["git", "-c", "user.name=Ana", "-c", "user.email=a@example.com", "-c", "commit.gpgsign=false", *a], cwd=d, check=True, capture_output=True)
            git("init", "-q")
            Path(d, "ana.md").write_text("x")
            git("add", "-A"); git("commit", "-qm", "a note")
            since = date.today() - timedelta(days=2)
            out = gather.vault(since, Path(d))
            self.assertNotIn("COULD NOT", out); self.assertIn("ana.md", out)
            git("remote", "add", "origin", str(Path(d, "not-there")))
            self.assertIn("COULD NOT", gather.vault(since, Path(d)))


class Config(unittest.TestCase):
    def test_with_nothing_and_with_everything(self):
        self.assertEqual(gather.read_config("{}"), {"vault": Path.home() / "second-brain", "agents": []})
        for text in ('{"overview": {"vault": "/v", "agents": "python3 ~/a.py list"}}',
                     '{"panorama": {"vault": "/v", "agentes": "python3 ~/a.py list"}}'):
            self.assertEqual(gather.read_config(text), {"vault": Path("/v"), "agents": ["python3", str(Path.home() / "a.py"), "list"]})


if __name__ == "__main__":
    unittest.main()
