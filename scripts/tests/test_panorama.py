#!/usr/bin/env python3
"""python3 -m unittest scripts/tests/test_panorama.py"""
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / ".claude/skills/panorama"))
import juntar  # noqa: E402

TASKS = """# Proyectos

## Uno

### Entrega (id: ms-entrega)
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


class Tareas(unittest.TestCase):
    def setUp(self):
        self.f = {x["id"]: x for x in juntar.leer_tareas(TASKS)}

    def test_milestone(self):
        m = self.f["ms-entrega"]
        self.assertEqual((m["prioridad"], m["vence"], m["proxima"]), ("tengo que", date(2027, 1, 7), "pedir el dato"))
        self.assertEqual((m["espera"], m["desde"]), ("Ana (el dato)", date(2026, 12, 1)))

    def test_tareas(self):
        self.assertEqual(set(self.f), {"ms-entrega", "a", "b", "c", "d"})  # ni sub-ítems ni bandeja
        self.assertEqual(self.f["a"]["vence"], date(2026, 12, 29))
        self.assertEqual(self.f["b"]["titulo"], "Conseguir la firma")
        self.assertEqual(self.f["b"]["espera"], "Beto (la firma, por mail)")
        self.assertTrue(self.f["c"]["hecha"])
        self.assertEqual((self.f["d"]["titulo"], self.f["d"]["espera"]), ("Reponer", "el proveedor (la fecha)"))


class Mensajes(unittest.TestCase):
    Z = timezone(timedelta(hours=1))

    def m(self, **k):
        return {"Timestamp": "2026-12-30T23:12:46Z", "FromMe": False, "SenderName": "Ana", "MsgID": "M1", **k}

    def test_texto_en_la_zona(self):
        self.assertEqual(juntar.renglon(self.m(Text="hola\nche"), self.Z), "31/12 00:12 Ana: hola che")

    def test_audio_lleva_el_id(self):
        self.assertIn("[audio M1]", juntar.renglon(self.m(MediaType="audio", Text=""), self.Z))

    def test_reaccion_y_vacio_no_van(self):
        self.assertIsNone(juntar.renglon(self.m(Text="x", ReactionToID="z"), self.Z))
        self.assertIsNone(juntar.renglon(self.m(Text=""), self.Z))

    def test_chats(self):
        self.assertEqual(juntar.leer_chats("# nota\n1@g.us | Uno | dos\n\n"), [("1@g.us", "Uno | dos")])

    def test_si_la_sincronizacion_no_termina_va_lo_que_hay(self):
        def correr(cmd, *a, **k):
            return '{"data": {"messages": [%s]}}' % juntar.json.dumps(self.m(Text="hola")) if "messages" in cmd else '{"data": []}'
        with tempfile.NamedTemporaryFile("w", suffix=".txt") as f, \
                mock.patch.object(juntar, "correr", correr), \
                mock.patch.object(juntar.subprocess, "run", side_effect=subprocess.TimeoutExpired("wacli", 90)):
            f.write("1@g.us | Uno\n")
            f.flush()
            with mock.patch.object(juntar, "CHATS", Path(f.name)):
                texto = juntar.whatsapp(date(2026, 12, 24), self.Z)
        self.assertIn("NO SE PUDO confirmar", texto)
        self.assertIn("Ana: hola", texto)


class Vault(unittest.TestCase):
    def test_sin_copia_en_github_no_es_una_falla(self):
        with tempfile.TemporaryDirectory() as d:
            def git(*a):
                subprocess.run(["git", "-c", "user.name=Ana", "-c", "user.email=a@example.com", "-c", "commit.gpgsign=false", *a], cwd=d, check=True, capture_output=True)
            git("init", "-q")
            Path(d, "ana.md").write_text("x")
            git("add", "-A"); git("commit", "-qm", "una nota")
            hace = date.today() - timedelta(days=2)
            sale = juntar.vault(hace, Path(d))
            self.assertNotIn("NO SE PUDO", sale); self.assertIn("ana.md", sale)
            git("remote", "add", "origin", str(Path(d, "no-esta")))
            self.assertIn("NO SE PUDO", juntar.vault(hace, Path(d)))


class Config(unittest.TestCase):
    def test_sin_nada_y_con_todo(self):
        self.assertEqual(juntar.leer_config("{}"), {"vault": Path.home() / "second-brain", "agentes": []})
        c = juntar.leer_config('{"panorama": {"vault": "/v", "agentes": "python3 ~/a.py lista"}}')
        self.assertEqual(c, {"vault": Path("/v"), "agentes": ["python3", str(Path.home() / "a.py"), "lista"]})


if __name__ == "__main__":
    unittest.main()
