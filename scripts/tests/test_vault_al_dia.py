"""python3 -m unittest discover -s scripts/tests"""

import datetime as dt
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

spec = importlib.util.spec_from_file_location("vault_al_dia", Path(__file__).resolve().parents[1] / "vault-al-dia.py")
guarda = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guarda)

NOTA = "Projects/Aurora/aurora-app.md"
CUERPO = "---\ntype: project\nrepos: [\"~/code/Aurora\"]\n---\n## Estado actual\n{}\n\n## Tasks activas\n{}\n\n## Aprendizajes\nx\n"


def iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat().replace("+00:00", "Z")


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        raiz = Path(self.dir.name).resolve()
        self.vault, self.estado = raiz / "second-brain", raiz / "estado"
        self.repo = raiz / "code/Aurora"
        for d in (self.vault, self.repo):
            d.mkdir(parents=True)
            self.git(d, "init", "-q", "-b", "main")
        self.git(self.repo, "remote", "add", "origin", "git@github.com:acme/Aurora.git")
        self.ahora = time.time()
        self.nota("viejo", "- a", hace=86400)
        self.transcript = raiz / "abc.jsonl"
        self.lineas = [self.usuario("che arreglá el login")]
        for k, v in (("VAULT", self.vault), ("ESTADO", self.estado), ("AGENTE", re.compile(r"^Leé [/~]"))):
            p = mock.patch.object(guarda, k, v)
            p.start()
            self.addCleanup(p.stop)
        guarda.repo_de.cache_clear()

    def git(self, d, *a, hace=0):
        f = f"{int(time.time() - hace)} +0000"
        subprocess.run(["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *a],
                       check=True, capture_output=True, env={**os.environ, "GIT_COMMITTER_DATE": f, "GIT_AUTHOR_DATE": f})

    def nota(self, estado, tareas, hace=0, commit=True):
        p = self.vault / NOTA
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(CUERPO.format(estado, tareas))
        if commit:
            self.git(self.vault, "add", "-A")
            self.git(self.vault, "commit", "-qm", "x", hace=hace)
        os.utime(p, (self.ahora - hace,) * 2)

    def usuario(self, texto, **k):
        return {"type": "user", "message": {"content": texto}, "entrypoint": "cli", **k}

    def tool(self, nombre, hace=60, **entrada):
        self.lineas.append({"type": "assistant", "timestamp": iso(self.ahora - hace), "cwd": str(self.repo),
                            "message": {"content": [{"type": "tool_use", "name": nombre, "input": entrada}]}})

    def bash(self, comando, hace=60):
        self.tool("Bash", hace, command=comando)

    def cerrar(self, **evento):
        self.transcript.write_text("".join(json.dumps(x) + "\n" for x in self.lineas))
        out = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps({"transcript_path": str(self.transcript), **evento}))), \
                redirect_stdout(out):
            self.assertEqual(guarda.hook(), 0)
        return json.loads(out.getvalue())["reason"] if out.getvalue() else None


class Frena(Base):
    def test_push_con_la_nota_vieja(self):
        self.bash("git push origin main")
        r = self.cerrar()
        self.assertIn(NOTA, r)
        self.assertIn("aurora (push)", r)

    def test_una_sola_vez_por_trabajo(self):
        self.bash("gh pr merge 12")
        self.assertTrue(self.cerrar())
        self.assertIsNone(self.cerrar())

    def test_lo_chico_espera_dos_horas_y_un_merge_no(self):
        self.bash("git push")
        self.assertTrue(self.cerrar())
        self.bash("git commit -m y", hace=0)
        self.assertIsNone(self.cerrar())
        self.bash("gh pr merge 12 --squash", hace=0)
        self.assertIn("pr merge", self.cerrar())

    def test_lo_que_espero_no_se_pierde(self):
        self.bash("git push")
        self.cerrar()
        self.bash("git commit -m y", hace=0)
        self.assertIsNone(self.cerrar())
        f = self.estado / "abc.json"
        e = json.loads(f.read_text())
        e["aviso"] -= guarda.ENTRE_AVISOS + 1
        f.write_text(json.dumps(e))
        self.assertIn("commit", self.cerrar())

    def test_regenerar_las_tareas_no_cuenta_como_estado(self):
        self.bash("git push", hace=600)
        self.nota("viejo", "- b")
        self.assertIn(NOTA, self.cerrar())

    def test_mensajes_de_otros(self):
        self.bash("python3 ~/.claude/skills/whatsapp/wa.py read 'Proveedores'")
        self.assertIn(guarda.EXTERNO, self.cerrar())

    def test_repo_sin_nota(self):
        self.git(self.repo, "remote", "set-url", "origin", "https://github.com/x/Nuevo.git")
        self.bash("git push")
        self.assertIn("ninguna nota lo nombra", self.cerrar())

    def test_una_leccion_no_es_el_estado(self):
        self.bash("wa.py read x", hace=300)
        self.tool("Write", file_path=str(self.vault / "Brain/Lessons/x.md"))
        self.assertTrue(self.cerrar())

    def test_de_fondo_mas_de_tres_horas(self):
        self.bash("git push", hace=4 * 3600)
        self.assertTrue(self.cerrar(background_tasks=[{"status": "running"}]))


class DejaCerrar(Base):
    def test_sin_trabajo(self):
        self.bash("git status && git log --oneline")
        self.assertIsNone(self.cerrar())

    def test_nota_actualizada_y_commiteada(self):
        self.bash("git push", hace=600)
        self.nota("nuevo", "- a")
        self.assertIsNone(self.cerrar())

    def test_nota_actualizada_sin_commitear(self):
        self.bash("git push", hace=600)
        self.nota("nuevo", "- a", commit=False)
        self.assertIsNone(self.cerrar())

    def test_nota_escrita_un_rato_antes_del_push(self):
        self.nota("nuevo", "- a", hace=600)
        self.bash("git push", hace=60)
        self.assertIsNone(self.cerrar())

    def test_agente_con_brief(self):
        self.lineas = [self.usuario("Leé /code/x/BRIEF.md y hacelo entero.")]
        self.bash("git push")
        self.assertIsNone(self.cerrar())

    def test_claude_p(self):
        self.lineas = [self.usuario("clasificá esto", entrypoint="sdk-cli")]
        self.bash("git push")
        self.assertIsNone(self.cerrar())

    def test_con_algo_de_fondo_espera_y_despues_frena(self):
        self.bash("git push")
        self.assertIsNone(self.cerrar(background_tasks=[{"status": "running"}]))
        self.assertTrue(self.cerrar(background_tasks=[{"status": "completed"}]))

    def test_tras_otro_freno(self):
        self.bash("git push")
        self.assertIsNone(self.cerrar(stop_hook_active=True))
        self.assertTrue(self.cerrar())

    def test_mensajes_con_la_nota_de_la_persona(self):
        self.bash("wa.py read x", hace=300)
        self.bash("git -C ~/second-brain add 'People/Ana Pérez.md' && git -C ~/second-brain commit -m x")
        self.assertIsNone(self.cerrar())

    def test_subagente(self):
        self.bash("git push")
        self.lineas[-1]["isSidechain"] = True
        self.assertIsNone(self.cerrar())

    def test_repo_excluido(self):
        self.git(self.repo, "remote", "set-url", "origin", "https://github.com/x/second-brain-system.git")
        self.bash("git push")
        self.assertIsNone(self.cerrar())

    def test_un_error_no_rompe_el_cierre(self):
        with mock.patch.object(sys, "stdin", io.StringIO("no es json")), mock.patch.object(sys, "stderr", io.StringIO()):
            self.assertEqual(guarda.main(["hook"]), 0)


class Trabajo(Base):
    def test_repo_de_cada_comando(self):
        r = str(self.repo)
        for comando, esperado in {
            f"cd {r} && git add -A && git commit -m 'x'": [("aurora", "commit", False)],
            f"git -C {r} push origin main:main": [("aurora", "push", False)],
            "gh pr merge 3 --repo acme/faro --squash": [("faro", "pr merge", True)],
            'for r in a b; do gh pr merge 1 -R "acme/$r"; done': [],
            "git push --dry-run": [],
            "cat > b.md <<'EOF'\ngit push origin main\nEOF": [],
        }.items():
            with self.subTest(comando):
                self.assertEqual(guarda.trabajo(comando, r), esperado)

    def test_worktree_borrado(self):
        self.assertEqual(guarda.repo_de("/Users/x/code/Aurora-wt/login"), "aurora")
        self.assertIsNone(guarda.repo_de("/Users/x/code/.etapa3-wt/a"))

    def test_sesion_larga_lee_el_principio_y_el_final(self):
        self.lineas = [self.usuario("Leé /x/BRIEF.md")] + [self.usuario("relleno " * 20) for _ in range(300)]
        self.bash("git push")
        with mock.patch.object(guarda, "LECTURA_MAX", 5000):
            self.assertIsNone(self.cerrar())
        self.assertTrue(json.loads((self.estado / "abc.json").read_text())["agente"])


if __name__ == "__main__":
    unittest.main()
