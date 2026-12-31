"""python3 -m unittest discover -s scripts/tests"""

import contextlib
import datetime as dt
import importlib.util
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("control_tareas", AQUI.parent / "control-tareas.py")
ct = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ct)

HOY = dt.date(2026, 12, 15)
REPOS = {
    "mi-app": {"slug": "org/mi-app", "module": "nota-app"},
    "otra-app": {"slug": "yo/otra-app", "module": "facultad-tp"},
    "sin-remoto": {"slug": None, "module": None},
}


def pr(numero, titulo, cuerpo="", rama="x"):
    return {"number": numero, "title": titulo, "body": cuerpo, "headRefName": rama,
            "mergedAt": "2026-12-10T10:00:00Z"}


class GhFalso:
    def __init__(self, estados=None, prs=None, error=None):
        self.estados, self.prs, self.error = estados or {}, prs or {}, error
        self.listados = []

    def estado(self, slug, n):
        if self.error:
            raise self.error
        if (slug, n) not in self.estados:
            raise ct.GhFallo("HTTP 404")
        return self.estados[slug, n]

    def prs_mergeados(self, slug):
        if self.error:
            raise self.error
        self.listados.append(slug)
        return self.prs.get(slug, [])


ESTADOS = {
    ("org/mi-app", 10): ("abierto", False, "Sigue abierto"),
    ("org/mi-app", 11): ("cerrado", False, "Ya se hizo"),
}


class ConFixture(unittest.TestCase):
    def controlar(self, gh=None):
        with mock.patch.object(ct, "leer_repos", return_value=REPOS):
            return ct.controlar(AQUI / "fixtures", HOY, gh)

    def ids(self, r, tipo):
        return [a["id"] for a in r["alertas"] if a["tipo"] == tipo]


class AlertasLocales(ConFixture):
    def test_vencidas(self):
        # sano-vence-hoy vence hoy, sano-hecha está cerrada y pausada-vencida está en un milestone pausado
        self.assertEqual(self.ids(self.controlar(), "vencida"), ["ms-roto", "rota-vencida"])

    def test_esperas(self):
        # sano-espera lleva 14 días justos: todavía no; rota-misma-espera repite la del milestone
        r = self.controlar()
        self.assertEqual(self.ids(r, "espera-larga"), ["ms-roto", "rota-espera"])
        self.assertIn("Beto (el paper · y la revista) hace 15 días",
                      [a["texto"] for a in r["alertas"] if a["id"] == "ms-roto" and a["tipo"] == "espera-larga"][0])

    def test_espera_con_al(self):
        ms = ct.parsear_tasks((AQUI / "fixtures/state/tasks.md").read_text()
                              .replace("esperando a Ana (la fecha) desde 2026-11-30", "esperando al proveedor (la fecha) desde 2026-11-30"))
        textos = [a["texto"] for a in ct.alertas_esperas(ms, HOY)[0]]
        self.assertTrue(any("espera al proveedor (la fecha) hace 15 días" in t for t in textos), textos)
        self.assertEqual(ct.titulo_de("Reponer — esperando al proveedor (la fecha) desde 2026-11-30"), "Reponer")

    def test_espera_sin_fecha_se_dice(self):
        self.assertTrue(any("rota-sin-fecha" in n for n in self.controlar()["notas"]))

    def test_depende(self):
        textos = [a["texto"] for a in self.controlar()["alertas"] if a["tipo"] == "depende-roto"]
        self.assertEqual(len(textos), 6)  # todas de rota-depende; sano-vence-hoy depende de una abierta
        self.assertTrue(all(t.startswith("rota-depende") for t in textos))
        for dep, motivo in [("sano-hecha", "marcada hecha"), ("vieja-uno", "está archivada"),
                            ("vieja-dos", "está pausada"), ("no-existe-esta", "no existe"),
                            ("ms-sano", "es un milestone"), ("que Beto avise", "no es una id")]:
            with self.subTest(dep):
                self.assertTrue(any(dep in t and motivo in t for t in textos), textos)

    def test_sin_cierra_cuando(self):
        # ms-sano lo tiene, ms-sin-cierre-decidido dice «—» (decisión del usuario), ms-roto está en espera y ms-pausado no está activo
        self.assertEqual(self.ids(self.controlar(), "sin-cierra-cuando"), ["ms-sin-cierre"])
        for valor, marca in (("—", 0), ("", 1)):
            ms = ct.parsear_tasks("## P\n### M (id: ms-m)\nprioridad: debería · estado: activo\ncierra cuando: " + valor)
            self.assertEqual(len(ct.alertas_cierre(ms)), marca)


class AlertasGithub(ConFixture):
    def test_ref_cerrada(self):
        r = self.controlar(GhFalso(ESTADOS))
        self.assertEqual(self.ids(r, "ref-cerrada"), ["rota-cita"])  # el #10 está abierto
        self.assertTrue(any("#12 (sin-repo)" in n for n in r["notas"]))

    def test_pr_con_id(self):
        prs = {"org/mi-app": [
            pr(1, "Arreglo", "cierra rota-cita en el planner"),
            pr(2, "Otro", "toca rota-vencida-mas y mi-rota-espera"),  # ids parecidas: no
            pr(3, "Otro", "sano-hecha"),                              # ya está cerrada: no
            pr(4, "Rama", rama="feat/sano-otra"),
        ]}
        r = self.controlar(GhFalso(ESTADOS, prs))
        self.assertEqual(self.ids(r, "pr-con-id"), ["sano-otra", "rota-cita"])

    def test_una_consulta_por_repo(self):
        gh = GhFalso(ESTADOS)
        self.controlar(gh)
        self.assertEqual(gh.listados, ["org/mi-app", "yo/otra-app"])

    def test_sin_red_lo_dice_y_sigue(self):
        r = self.controlar(GhFalso(error=ct.GhNoDisponible("error connecting to api.github.com")))
        self.assertIn("salteado", r["github"])
        self.assertIn("error connecting", ct.a_markdown(r))
        self.assertTrue(self.ids(r, "vencida"))
        self.assertFalse(self.ids(r, "ref-cerrada"))

    def test_sin_gh_instalado(self):
        with mock.patch.object(ct.shutil, "which", return_value=None):
            r = self.controlar(ct.Gh())
        self.assertIn("no está instalado", r["github"])

    def test_consulta_puntual_fallida_se_anota(self):
        r = self.controlar(GhFalso({("org/mi-app", 10): ("abierto", False, "x")}))
        self.assertEqual(r["github"], "ok")
        self.assertTrue(any("mi-app#11" in n for n in r["notas"]))

    def test_tope_de_prs_se_dice(self):
        muchos = [pr(i, "x") for i in range(ct.LIMITE_PRS)]
        r = self.controlar(GhFalso(ESTADOS, {"org/mi-app": muchos}))
        self.assertTrue(any("últimos %d PRs" % ct.LIMITE_PRS in n for n in r["notas"]))


class DeduccionDelRepo(unittest.TestCase):
    PROPIA, OTRA = "org/mi-app", "yo/otra-app"

    def test_casos(self):
        for texto, nota, refs, sueltos in [
            ("ver https://github.com/a/b/pull/5", None, {("a/b", 5)}, []),
            ("ver a/b#5", None, {("a/b", 5)}, []),
            ("mi-app #5 y otra-app#6", None, {(self.PROPIA, 5), (self.OTRA, 6)}, []),
            ("en mi-app, el PR #5", None, {(self.PROPIA, 5)}, []),
            ("el #5", "nota-app", {(self.PROPIA, 5)}, []),
            ("el #5", "otra-nota", set(), [5]),                        # nada que lo diga
            ("de mi-app o otra-app, el #5", "nota-app", set(), [5]),  # ambiguo
            ("el PR #3 de su repo", "nota-app", set(), [3]),        # repo de otro
        ]:
            with self.subTest(texto):
                self.assertEqual(ct.refs_de(texto, nota, REPOS), (refs, sueltos))


class Salida(unittest.TestCase):
    def correr(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = ct.main(list(args) + ["--sin-gh", "--hoy", "2026-12-15"])
        return rc, out.getvalue(), err.getvalue()

    def test_cero_aunque_haya_alertas_y_json(self):
        rc, out, _ = self.correr("--root", str(AQUI / "fixtures"), "--json")
        self.assertEqual(rc, 0)
        d = json.loads(out)
        self.assertTrue(d["alertas"])
        self.assertEqual(d["milestones"][0]["tareas"], ["sano-vence-hoy", "sano-otra", "sano-espera"])

    def test_no_pudo_leer(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.correr("--root", d)[0], 2)
            shutil.copytree(AQUI / "fixtures" / "state", Path(d) / "state")
            (Path(d) / "state" / "tasks.md").write_text("# otro formato\n- [ ] algo\n")
            rc, _, err = self.correr("--root", d)  # cero milestones no es «sin alertas»
            self.assertEqual(rc, 2)
            self.assertIn("ningún milestone", err)

    def test_recien_instalado_sin_pausadas_ni_archivo(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "state").mkdir()
            shutil.copy(AQUI / "fixtures" / "state" / "tasks.md", Path(d) / "state")
            self.assertEqual(self.correr("--root", d)[0], 0)


if __name__ == "__main__":
    unittest.main()
