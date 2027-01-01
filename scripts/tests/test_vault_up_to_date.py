"""python3 -m unittest discover -s scripts/tests"""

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
        self.transcript = raiz / "projects/uno/abc.jsonl"
        self.transcript.parent.mkdir(parents=True)
        self.lineas = [self.usuario("che arreglá el login")]
        for k, v in (("VAULT", self.vault), ("ESTADO", self.estado), ("AGENTE", re.compile(r"^Leé [/~]"))):
            p = mock.patch.object(guarda, k, v)
            p.start()
            self.addCleanup(p.stop)
        guarda.repo_de.cache_clear()
        guarda.WORKTREES.clear()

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
        self.lineas.append({"type": "assistant", "timestamp": iso(self.ahora - hace), "cwd": str(self.repo), "message": {
            "content": [{"type": "tool_use", "id": f"t{len(self.lineas)}", "name": nombre, "input": entrada}]}})

    def resultado(self, texto, error=True):
        self.lineas.append({"type": "user", "message": {"content": [
            {"type": "tool_result", "tool_use_id": f"t{len(self.lineas) - 1}", "is_error": error, "content": texto}]}})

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

    def test_un_repo_sin_nota_avisa_una_vez_por_semana(self):
        self.git(self.repo, "remote", "set-url", "origin", "https://github.com/x/Nuevo.git")
        self.bash("gh pr merge 1")
        self.assertIn("ninguna nota lo nombra", self.cerrar())
        self.bash("gh pr merge 2", hace=30)
        self.assertIsNone(self.cerrar())
        os.utime(self.estado / "sin-nota/nuevo", (self.ahora - 8 * 86400,) * 2)
        self.bash("gh pr merge 3", hace=20)
        self.assertTrue(self.cerrar())
        self.bash("gh pr merge 4", hace=10)
        with mock.patch.object(guarda, "DIAS_SIN_NOTA", 0):
            self.assertTrue(self.cerrar())

    def test_mail_leido_en_el_navegador_o_por_un_conector(self):
        for nombre, entrada in (("mcp__claude-in-chrome__navigate", {"url": "https://mail.google.com/mail"}),
                                ("mcp__claude_ai_Gmail__search_threads", {"query": "x"}),
                                ("mcp__claude_ai_Microsoft_365__outlook_email_search", {"query": "x"})):
            with self.subTest(nombre):
                self.lineas = self.lineas[:1]
                self.estado.exists() and shutil.rmtree(self.estado)
                self.tool(nombre, **entrada)
                self.assertIn(guarda.EXTERNO, self.cerrar())

    def test_un_pr_mergeado_por_mcp(self):
        self.tool("mcp__github__merge_pull_request", owner="acme", repo="Aurora", pullNumber=3)
        self.assertIn("aurora (pr merge)", self.cerrar())

    def test_un_enlace_roto_en_projects_no_lo_apaga(self):
        (self.vault / "Projects/roto.md").symlink_to("/no/esta.md")
        self.bash("git push")
        self.assertTrue(self.cerrar())

    def test_un_push_que_fallo_cuenta(self):
        self.bash("git push; false")
        self.resultado("Exit code 1")
        self.assertTrue(self.cerrar())

    def test_lo_que_estaba_a_medio_escribir_se_lee_despues(self):
        self.bash("gh pr merge 1")
        entero = "".join(json.dumps(x) + "\n" for x in self.lineas)
        self.transcript.write_text(entero[:-20])
        e = guarda.nuevo()
        guarda.leer_nuevo(self.transcript, e)
        self.assertEqual(e["pend"], {})
        self.transcript.write_text(entero)
        guarda.leer_nuevo(self.transcript, e)
        self.assertIn("aurora", e["pend"])

    def test_no_borra_el_estado_de_las_otras_sesiones(self):
        self.estado.mkdir()
        for nombre, dias in (("otra", 5), ("vieja", 50)):
            (self.estado / f"{nombre}.json").write_text("{}")
            os.utime(self.estado / f"{nombre}.json", (self.ahora - dias * 86400,) * 2)
        self.cerrar()
        self.assertTrue((self.estado / "otra.json").exists())
        self.assertFalse((self.estado / "vieja.json").exists())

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
        for texto in ("clasificá esto", "<command-name>/mergear</command-name>", "<tarea>mergeá el PR</tarea>"):
            with self.subTest(texto):
                shutil.rmtree(self.estado, ignore_errors=True)
                self.lineas = [self.usuario(texto, entrypoint="sdk-cli")]
                self.bash("gh pr merge 1")
                self.assertIsNone(self.cerrar())
        self.lineas.append(self.usuario("seguimos acá"))  # retomada a mano, ya no es de un script
        self.assertIsNotNone(self.cerrar())
        self.bash("gh pr merge 2", hace=30)
        self.lineas.append(self.usuario("y ahora", entrypoint="sdk-cli"))
        self.assertIsNone(self.cerrar())

    def test_con_algo_de_fondo_espera_y_despues_frena(self):
        self.bash("git push")
        self.assertIsNone(self.cerrar(background_tasks=[{"status": "running"}]))
        self.assertTrue(self.cerrar(background_tasks=[{"status": "completed"}]))

    def sigue_de_fondo(self, comando, dice):
        self.bash(comando)
        self.nota("el 3 espera el CI", "- a", hace=20)  # lo anotado antes de que ocurra no lo cuenta
        tareas = [{"id": "b1", "type": "shell", "status": "running", "command": dice}]
        self.assertIsNone(self.cerrar(background_tasks=tareas))
        self.assertIsNone(self.cerrar(background_tasks=tareas))
        self.assertIn("aurora (pr merge)", self.cerrar())
        self.assertIsNone(self.cerrar())

    def test_un_merge_que_sigue_de_fondo_avisa_cuando_termina(self):
        self.sigue_de_fondo("gh pr checks 3 --watch && gh pr merge 3", "gh pr checks 3 --watch && gh pr merge 3")

    def test_uno_de_fondo_tan_largo_que_llega_cortado(self):
        largo = "gh pr checks 3 --watch && gh pr merge 3 --squash --body '" + "x" * 1000 + "'"
        self.sigue_de_fondo(largo, f"{largo[:1000]}… [+{len(largo) - 1000} chars]")

    def test_un_merge_que_sigue_de_fondo_y_se_anota_al_terminar(self):
        self.bash("gh pr merge 3")
        self.assertIsNone(self.cerrar(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": "gh pr merge 3"}]))
        self.nota("mergeado", "- a")
        self.assertIsNone(self.cerrar())

    def termina(self, llamada="t1", estado="completed", hace=0):
        """El renglón con que Claude Code avisa que algo de fondo terminó."""
        self.lineas.append({"type": "user", "timestamp": iso(self.ahora - hace), "entrypoint": "cli", "message": {"content":
            f"<task-notification>\n<task-id>b1</task-id>\n<tool-use-id>{llamada}</tool-use-id>\n<status>{estado}</status>\n</task-notification>"}})

    def otra_sesion(self, nombre="def", de=""):
        """Un transcript nuevo; lo de fondo sigue. Con `/clear`, los renglones nombran a la primera sesión de la terminal (`de`)."""
        if de:
            self.transcript.write_text("".join(json.dumps(x) + "\n" for x in self.lineas))
        self.transcript = self.transcript.with_name(f"{nombre}.jsonl")
        self.lineas = [self.usuario("otra cosa"), *([{"type": "attachment", "sessionId": nombre, "session_id": de}] if de else [])]

    def test_lo_que_un_subagente_lanzo_despues_del_ultimo_cierre_de_la_sesion_vieja(self):
        self.assertIsNone(self.cerrar(background_tasks=[{"id": "a1", "type": "subagent", "status": "running"}]))
        self.de_un_subagente("gh pr checks 3 --watch && gh pr merge 3")
        self.otra_sesion(de="abc")
        self.assertIsNone(self.cerrar(background_tasks=[{"id": "a1", "type": "subagent", "status": "running"}]))
        self.de_un_subagente(corta=json.dumps({"type": "user", "isSidechain": True, "timestamp": iso(self.ahora), "message": {
            "content": [{"type": "tool_result", "tool_use_id": "t0", "content": "ok"}]}}) + "\n")
        self.assertIn("aurora (pr merge)", self.cerrar())
        self.assertIsNone(self.cerrar())

    def test_lo_que_quedo_sin_avisar_antes_de_un_clear(self):
        servidor = [{"id": "b9", "type": "shell", "status": "running", "command": "npm run dev"}]
        self.bash("git push")
        self.assertIsNone(self.cerrar(background_tasks=servidor))
        self.bash("gh pr merge 3 -R acme/faro")  # y un Esc: ese turno no cerró
        self.otra_sesion(de="abc")
        self.otra_sesion("ghi", de="abc")  # dos seguidos
        dice = self.cerrar(background_tasks=servidor)
        self.assertIn("aurora (push)", dice)
        self.assertIn("faro (pr merge)", dice)
        self.assertIsNone(self.cerrar())
        self.transcript = self.transcript.with_name("abc.jsonl")  # si la retoma, no lo repite
        self.lineas = [json.loads(x) for x in self.transcript.read_text().splitlines()]
        self.assertIsNone(self.cerrar())

    def test_lo_que_la_sesion_vieja_ya_habia_anotado(self):
        self.tool("mcp__gmail__get_thread", hace=100, id="1")
        for paso in (lambda: self.tool("Write", hace=90, file_path=str(self.vault / "People/Ana.md")),
                     lambda: self.bash(f"cd {self.vault} && git commit -m x", hace=80)):
            paso()
        (self.vault / "People").mkdir()
        (self.vault / "People/Ana.md").write_text("x")
        self.git(self.vault, "add", "-A")
        self.git(self.vault, "commit", "-qm", "x", hace=80)
        self.otra_sesion(de="abc")
        self.assertIsNone(self.cerrar())

    def test_la_sesion_vieja_en_otra_carpeta(self):
        (self.transcript.parents[1] / "dos").mkdir()
        self.bash("gh pr merge 3")
        self.otra_sesion(de="abc")
        self.transcript = self.transcript.parents[1] / "dos/def.jsonl"
        self.assertIsNotNone(self.cerrar())

    def test_lo_chico_avisa_cada_dos_horas_tambien_con_un_clear_en_el_medio(self):
        self.bash("git push", hace=5)
        self.assertIsNotNone(self.cerrar())
        self.otra_sesion(de="abc")
        self.bash("git push")
        self.assertIsNone(self.cerrar())

    def test_la_sesion_de_otro_agente_no_le_deja_nada_a_la_que_sigue(self):
        self.lineas = [self.usuario("Leé /tmp/brief.md")]
        self.bash("gh pr merge 3")
        self.assertIsNone(self.cerrar())
        self.otra_sesion(de="abc")
        self.assertIsNone(self.cerrar())

    def test_lo_que_quedo_sin_avisar_en_la_segunda_de_varias(self):
        self.bash("gh pr merge 3")
        self.assertIn("aurora", self.cerrar())
        self.otra_sesion(de="abc")
        self.assertIsNone(self.cerrar())
        self.bash("gh pr merge 3 -R acme/faro")
        self.otra_sesion("ghi", de="abc")
        dice = self.cerrar()
        self.assertIn("faro", dice)
        self.assertNotIn("aurora", dice)

    def test_una_bifurcada_en_otra_terminal_no_le_saca_el_aviso_a_la_original(self):
        self.lineas.append({"type": "attachment", "session_id": "abc"})
        self.bash("git push")
        original, lineas = self.transcript, self.lineas
        self.otra_sesion(de="abc")
        self.lineas.append({"type": "attachment", "session_id": "def"})
        self.assertIsNone(self.cerrar())
        self.transcript, self.lineas = original, lineas
        self.assertIsNotNone(self.cerrar())

    def test_una_bifurcada_no_repite_lo_que_la_original_ya_aviso(self):
        self.bash("gh pr merge 3", hace=60)
        self.assertIsNotNone(self.cerrar())
        self.transcript = self.transcript.with_name("def.jsonl")  # la copia del transcript
        self.assertIsNone(self.cerrar())
        self.bash("git push", hace=5)
        self.assertNotIn("merge", self.cerrar())

    def test_la_primera_de_la_terminal_no_sigue_a_ninguna(self):
        original, lineas = self.transcript, self.lineas
        self.otra_sesion(de="abc")
        self.bash("gh pr merge 3")
        self.assertIsNotNone(self.cerrar())
        self.bash("gh pr merge 3 -R acme/faro")
        self.otra_sesion("ghi", de="abc")
        self.transcript, self.lineas = original, lineas  # retoma la primera, que nunca había cerrado
        self.assertIsNone(self.cerrar())

    def test_una_sesion_que_se_nombra_a_si_misma_en_ronda(self):
        self.lineas.append({"type": "attachment", "session_id": "def"})
        self.otra_sesion(de="abc")
        self.bash("gh pr merge 3")
        self.assertIsNotNone(self.cerrar())

    def test_lo_que_dice_un_comando_no_es_la_sesion_de_antes(self):
        self.bash("gh pr merge 3")
        self.otra_sesion(de="abc")
        self.lineas[-1] = {"type": "user", "message": {"content": '"session_id":"abc"'}, "toolUseResult": {"session_id": "abc"}}
        self.assertIsNone(self.cerrar())
        for raro in ("no-existe", "../abc", "*", 3, None):
            self.otra_sesion(de=raro)
            self.assertIsNone(self.cerrar())
            (self.estado / "def.json").unlink()

    def test_el_merge_y_despues_algo_que_no_termina(self):
        self.bash("gh pr merge 3 && npm run dev", hace=4 * 3600)
        sigue = [{"id": "b1", "type": "shell", "status": "running", "command": "gh pr merge 3 && npm run dev"}]
        self.assertIsNotNone(self.cerrar(background_tasks=sigue))
        self.assertIsNone(self.cerrar(background_tasks=sigue))

    def test_el_merge_ya_anotado_y_algo_que_no_termina(self):
        self.bash("gh pr merge 3 && npm run dev", hace=4 * 3600)
        self.nota("mergeado", "- a", hace=3 * 3600)
        self.assertIsNone(self.cerrar(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": "gh pr merge 3 && npm run dev"}]))

    def test_un_ci_de_muchas_horas_y_despues_el_merge(self):
        for k, comando in enumerate(("gh pr checks 3 --watch && gh pr merge 3 --squash", "gh pr checks 3 --watch && (gh pr merge 3) && git pull; echo listo", "sleep 9999; gh api -X PUT repos/acme/aurora/pulls/3/merge")):
            with self.subTest(comando):
                shutil.rmtree(self.estado, ignore_errors=True)
                self.otra_sesion(f"ci{k}")
                self.bash(comando, hace=4 * 3600)
                self.assertIsNone(self.cerrar(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": comando}]))
                self.assertIsNotNone(self.cerrar())

    def test_un_merge_de_fondo_que_termina_despues_de_un_clear(self):
        de_antes, lineas = self.transcript, self.lineas
        self.bash("gh pr checks 3 --watch && gh pr merge 3")
        sigue = [{"id": "b1", "type": "shell", "status": "running", "command": "gh pr checks 3 --watch && gh pr merge 3"}]
        self.assertIsNone(self.cerrar(background_tasks=sigue))
        self.otra_sesion()
        self.assertIsNone(self.cerrar(background_tasks=sigue))
        self.termina()
        self.assertIn("aurora (pr merge)", self.cerrar())
        self.assertIsNone(self.cerrar())
        self.transcript, self.lineas = de_antes, lineas
        self.assertIsNone(self.cerrar())

    def test_uno_que_termina_antes_de_que_la_otra_sesion_cierre_y_sin_aviso(self):
        self.bash("gh pr merge 3")
        sigue = [{"id": "b1", "type": "shell", "status": "running", "command": "gh pr merge 3"}]
        self.assertIsNone(self.cerrar(background_tasks=sigue))
        self.otra_sesion()
        self.assertIsNone(self.cerrar())  # ni corre acá ni avisó acá: no es de ésta
        self.assertIsNone(self.cerrar(background_tasks=sigue))
        self.assertIsNotNone(self.cerrar())

    def test_un_subagente_que_termina_despues_de_un_clear(self):
        self.de_un_subagente("gh pr merge 3")
        sigue = [{"id": "a1", "type": "subagent", "status": "running"}]
        self.assertIsNone(self.cerrar(background_tasks=sigue))
        self.otra_sesion()
        self.de_un_subagente(corta=json.dumps({"type": "user", "isSidechain": True, "timestamp": iso(self.ahora), "message": {
            "content": [{"type": "tool_result", "tool_use_id": "t0", "content": "ok"}]}}) + "\n")
        self.assertIsNotNone(self.cerrar())

    def test_la_nota_escrita_entre_que_termino_y_el_cierre(self):
        self.bash("gh pr merge 3", hace=3600)
        self.assertIsNone(self.cerrar(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": "gh pr merge 3"}]))
        self.termina(hace=600)
        self.nota("mergeado", "- a", hace=300)
        self.assertIsNone(self.cerrar())

    def test_uno_de_fondo_que_termina_en_el_mismo_turno(self):
        self.bash("gh pr checks 3 --watch && gh pr merge 3", hace=3600)
        self.nota("el 3 espera el CI", "- a", hace=900)
        self.termina(hace=600)
        self.assertIsNotNone(self.cerrar())

    def test_uno_corto_de_fondo_tambien_cuenta_al_terminar(self):
        self.bash("gh pr checks 3 --watch && gh pr merge 3", hace=50)
        self.nota("el 3 espera el CI", "- a", hace=40)
        self.termina(hace=10)
        self.assertIsNotNone(self.cerrar())

    def test_hasta_cuando_se_espera(self):
        for comando, lo_que_tarde in (("gh pr checks 3 --watch && gh pr merge 3; echo listo", True), ("gh pr merge 3 && npm run dev", False),
                                      ("gh pr merge 3; npm run dev; git merge main", False)):
            self.assertEqual(guarda.hasta_cuando(comando, 0) > 86400, lo_que_tarde, comando)

    def test_lo_chico_ya_avisado_no_tapa_el_merge_del_mismo_comando(self):
        comando = "gh pr create --fill && gh pr checks 6 --watch && gh pr merge 6"
        self.bash("gh pr merge 5", hace=70)
        self.bash(comando)
        sigue = [{"id": "b1", "type": "shell", "status": "running", "command": comando}]
        self.assertIn("aurora (pr merge, pr create)", self.cerrar(background_tasks=sigue))
        self.nota("el 6 espera el CI", "- a", hace=5)
        self.termina("t2")
        self.assertIn("aurora (pr merge)", self.cerrar())

    def test_la_espera_despues_del_primer_merge(self):
        for k, comando in enumerate(("gh pr merge 3 && gh pr checks 4 --watch && gh pr merge 4", "until gh pr merge 3; do sleep 5; done",
                                     "git merge origin/main && npm test && gh pr merge 3", "gh pr merge 3 || (sleep 900; gh pr merge 3)")):
            for cierra in (False, True):
                with self.subTest(comando, cierra=cierra):
                    shutil.rmtree(self.estado, ignore_errors=True)
                    self.otra_sesion(f"e{k}{cierra}")
                    self.bash(comando, hace=3600)
                    self.nota(f"espera el CI {k}{cierra}", "- a", hace=3000)
                    if cierra:
                        self.assertIsNone(self.cerrar(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": comando}]))
                    self.termina(hace=600)
                    self.assertIsNotNone(self.cerrar())

    def test_otro_merge_enseguida_en_una_bifurcada(self):
        self.bash("gh pr checks 3 --watch; gh pr merge 3", hace=60)
        self.termina(hace=30)
        self.assertIsNotNone(self.cerrar())
        self.transcript = self.transcript.with_name("def.jsonl")
        self.bash("gh pr merge 4", hace=5)
        self.assertIsNotNone(self.cerrar())

    def test_el_de_un_subagente_que_nunca_dijo_que_termino(self):
        self.nota("el 3 espera el CI", "- a", hace=100)
        self.de_un_subagente("gh pr checks 3 --watch; gh pr merge 3")
        p = self.transcript.with_suffix("") / "subagents/agent-a1.jsonl"
        p.write_text(p.read_text().replace(iso(self.ahora - 60), iso(self.ahora - 5)))
        sigue = [{"id": "a1", "type": "subagent", "status": "running"}]
        self.assertIsNone(self.cerrar(background_tasks=sigue))
        self.assertIsNotNone(self.cerrar())

    def test_uno_corto_de_un_subagente_que_termina_despues_de_un_cierre(self):
        self.nota("mergeado el 3", "- a", hace=100)
        self.de_un_subagente("gh pr merge 3")
        p = self.transcript.with_suffix("") / "subagents/agent-a1.jsonl"
        p.write_text(p.read_text().replace(iso(self.ahora - 60), iso(self.ahora - 5)))
        sigue = [{"id": "a1", "type": "subagent", "status": "running"}]
        self.assertIsNone(self.cerrar(background_tasks=sigue))
        with open(p, "a") as f:
            f.write(json.dumps({"type": "user", "isSidechain": True, "timestamp": iso(self.ahora), "message": {
                "content": [{"type": "tool_result", "tool_use_id": "t0", "content": "ok"}]}}) + "\n")
        self.assertIsNone(self.cerrar())
        self.assertFalse(list(self.estado.glob("espera/*")))

    def test_lo_que_no_termina_y_la_nota_de_antes(self):
        comando = "gh pr merge 3 && npm run dev"
        self.nota("el 3 espera el CI", "- a", hace=4 * 3600 + 300)
        self.bash(comando, hace=4 * 3600)
        self.assertIsNotNone(self.cerrar(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": comando}]))

    def test_lo_pendiente_que_guardo_la_version_anterior(self):
        e = guarda.nuevo()
        guarda.anotar(e, 1000.0, [("aurora", "pr merge", True)])
        del e["pend"]["aurora"]["nota"]
        guarda.anotar(e, 990.0, [("aurora", "push", False)])
        self.assertEqual(e["pend"]["aurora"]["nota"], 1000 - guarda.MARGEN)
        guarda.anotar(e, 1020.0, [("aurora", "pr merge", True)], 1020.0)
        guarda.anotar(e, 1030.0, [("aurora", "push", False)])
        self.assertEqual(e["pend"]["aurora"]["nota"], 1020)

    def test_una_espera_guardada_por_la_version_anterior(self):
        self.bash("gh pr merge 3", hace=3600)
        self.assertIsNone(self.cerrar(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": "gh pr merge 3"}]))
        p, = self.estado.glob("espera/*")
        x = json.loads(p.read_text())
        del x["t"]
        p.write_text(json.dumps({**x, "agente": True}))
        self.termina()
        self.assertIsNotNone(self.cerrar())

    def test_muchas_etiquetas_sin_final_no_tardan(self):
        self.bash("gh pr merge 3")
        self.lineas.append({"type": "user", "message": {"content": "<tool-use-id>t9</tool-use-id>" * 20000}})
        antes = time.time()
        self.assertIsNotNone(self.cerrar())
        self.assertLess(time.time() - antes, 10)

    def test_el_de_fondo_de_un_subagente_en_el_mismo_turno(self):
        antes, self.ahora = self.ahora, self.ahora - 3600
        self.lineas, de_antes = [], self.lineas
        self.tool("Bash", command="gh pr checks 3 --watch && gh pr merge 3", run_in_background=True)
        self.ahora = antes
        self.lineas.append({"type": "user", "timestamp": iso(self.ahora - 3599), "message": {
            "content": [{"type": "tool_result", "tool_use_id": "t0", "content": "Command running in background with ID: b1"}]}})
        self.termina("t0", hace=600)
        suyas, self.lineas = self.lineas, de_antes
        self.de_un_subagente(corta="".join(json.dumps({**x, "isSidechain": True}) + "\n" for x in suyas))
        self.nota("el 3 espera el CI", "- a", hace=3000)
        self.assertIsNotNone(self.cerrar())

    def test_y_la_nota_escrita_despues(self):
        self.bash("gh pr checks 3 --watch && gh pr merge 3", hace=3600)
        self.termina(hace=600)
        self.nota("mergeado", "- a", hace=300)
        self.assertIsNone(self.cerrar())

    def test_el_de_un_subagente_que_espero_el_ci_y_el_que_no(self):
        for k, (tardo, avisa) in enumerate(((3000, True), (-30, False))):
            with self.subTest(tardo=tardo):
                shutil.rmtree(self.estado, ignore_errors=True)
                self.otra_sesion(f"s{k}")
                antes, self.ahora = self.ahora, self.ahora - 3600
                self.de_un_subagente("gh pr checks 3 --watch; gh pr merge 3", nombre=f"agent-s{k}.jsonl", corta=json.dumps(
                    {"type": "user", "isSidechain": True, "timestamp": iso(self.ahora + tardo), "message": {
                        "content": [{"type": "tool_result", "tool_use_id": "t0", "content": "ok"}]}}) + "\n")
                self.ahora = antes
                self.nota(f"sin cerrar {k}", "- a", hace=3900)
                self.assertEqual(self.cerrar() is not None, avisa)

    def test_un_push_de_fondo_no_espera(self):
        self.bash("git push")
        self.nota("pusheado", "- a", hace=30)
        self.assertIsNone(self.cerrar(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": "git push"}]))
        self.assertFalse(list(self.estado.glob("espera/*")))
        self.termina()
        self.assertIsNone(self.cerrar())

    def test_lo_chico_del_mismo_comando_no_se_pierde(self):
        comando = "git push && gh pr merge 3 -R acme/faro"
        self.bash(comando)
        self.assertIsNone(self.cerrar(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": comando}]))
        dice = self.cerrar()
        self.assertIn("aurora (push)", dice)
        self.assertIn("faro (pr merge)", dice)

    def test_un_aviso_que_no_es_el_final(self):
        self.bash("gh pr merge 3")
        sigue = [{"id": "b1", "type": "shell", "status": "running", "command": "gh pr merge 3"}]
        self.assertIsNone(self.cerrar(background_tasks=sigue))
        self.termina()
        self.lineas[-1]["message"]["content"] = self.lineas[-1]["message"]["content"].replace("<status>completed</status>", "<event>1 de 3</event>")
        self.assertIsNone(self.cerrar(background_tasks=sigue))

    def test_otra_sesion_que_lo_aviso_recien(self):
        self.bash("gh pr merge 3")
        self.assertIsNone(self.cerrar(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": "gh pr merge 3"}]))
        with mock.patch.object(Path, "unlink", side_effect=FileNotFoundError):
            self.assertIsNone(self.cerrar())

    def test_un_subagente_que_mergeo_y_sigue_con_otra_cosa(self):
        self.de_un_subagente("gh pr merge 3", corta=json.dumps({"type": "user", "isSidechain": True, "message": {
            "content": [{"type": "tool_result", "tool_use_id": "t0", "content": "ok"}]}}) + "\n")
        self.assertIsNotNone(self.cerrar(background_tasks=[{"id": "a1", "type": "subagent", "status": "running"}]))

    def test_monitor_tambien_mergea(self):
        self.tool("Monitor", command="gh pr checks 3 --watch && gh pr merge 3")
        sigue = [{"id": "m1", "type": "monitor", "status": "running", "command": "gh pr checks 3 --watch && gh pr merge 3"}]
        self.assertIsNone(self.cerrar(background_tasks=sigue))
        self.assertIsNotNone(self.cerrar())

    def test_lo_que_un_subagente_no_llego_a_correr(self):
        servidor = {"id": "b9", "type": "shell", "status": "running", "command": "npm run dev"}
        sigue = [{"id": "a1", "type": "subagent", "status": "running"}, servidor]
        rechazo = json.dumps({"type": "user", "isSidechain": True, "message": {"content": [{"type": "tool_result", "tool_use_id": "t0", "is_error": True,
                              "content": "The user doesn't want to proceed with this tool use."}]}}) + "\n"
        self.de_un_subagente("gh pr merge 3")
        self.assertIsNone(self.cerrar(background_tasks=sigue))
        self.de_un_subagente(corta=rechazo)
        self.assertIsNone(self.cerrar(background_tasks=sigue))
        self.assertIsNone(self.cerrar())
        self.de_un_subagente("gh pr merge 3", corta=rechazo, nombre="agent-a2.jsonl")  # rechazado antes del cierre, con otra llamada en curso
        self.assertIsNone(self.cerrar(background_tasks=sigue))
        self.de_un_subagente("gh pr merge 4", nombre="agent-a3.jsonl")  # quedó sin resultado y ya no corre: el servidor no lo tapa
        self.assertIsNotNone(self.cerrar(background_tasks=[servidor]))

    def test_uno_de_un_workflow_que_sigue(self):
        self.de_un_subagente("gh pr merge 3", nombre="workflows/wf_1/agent-b.jsonl")
        self.assertIsNone(self.cerrar(background_tasks=[{"id": "w1", "type": "workflow", "status": "running"}]))
        self.assertIsNotNone(self.cerrar())

    def test_no_guarda_lo_que_dice_el_comando(self):
        comando = "TOKEN=secreto gh pr merge 3"
        self.bash(comando)
        self.assertIsNone(self.cerrar(background_tasks=[{"id": "b1", "type": "shell", "status": "running", "command": comando}]))
        guardado = [p.read_text() for p in self.estado.rglob("*") if p.is_file()]
        self.assertTrue([x for x in guardado if "pr merge" in x])
        self.assertFalse([x for x in guardado if "secreto" in x])

    def test_el_vault_commiteado_de_fondo(self):
        self.tool("mcp__gmail__get_thread", hace=100, id="1")
        comando = f"cd {self.vault} && git add People/Ana.md && git commit -m x"
        self.bash(comando, hace=90)
        sigue = [{"id": "b1", "type": "shell", "status": "running", "command": comando}]
        self.assertIsNone(self.cerrar(background_tasks=sigue))
        (self.vault / "People").mkdir()
        (self.vault / "People/Ana.md").write_text("x")
        self.git(self.vault, "add", "-A")
        self.git(self.vault, "commit", "-qm", "x", hace=60)
        self.termina("t2")
        self.assertIsNone(self.cerrar())

    def test_un_subagente_que_todavia_esta_mergeando(self):
        self.de_un_subagente("gh pr merge 3")
        sigue = [{"id": "a1", "type": "subagent", "status": "running"}]
        self.assertIsNone(self.cerrar(background_tasks=sigue))
        antes, self.lineas = self.lineas, [None]
        self.resultado("ok", error=False)
        resultado = {**self.lineas[-1], "isSidechain": True}
        self.lineas = antes
        self.de_un_subagente(corta=json.dumps(resultado) + "\n")
        self.assertIsNotNone(self.cerrar(background_tasks=sigue))
        self.de_un_subagente("gh pr merge 4 -R acme/faro")  # y uno que se cortó a la mitad
        self.assertIsNone(self.cerrar(background_tasks=sigue))
        self.assertIsNotNone(self.cerrar())

    def test_varios_subagentes_no_vienen_en_orden(self):
        for k, hace in enumerate((2, 20, 35, 50)):
            antes, self.lineas = self.lineas, []
            self.bash("gh pr merge 1", hace=hace * 60)
            renglon, self.lineas = self.lineas[0], antes
            self.de_un_subagente(corta=json.dumps({**renglon, "isSidechain": True}) + "\n", nombre=f"agent-{k}.jsonl")
            p = self.transcript.with_suffix("") / f"subagents/agent-{k}.jsonl"
            os.utime(p, (self.ahora - hace * 60,) * 2)
        self.nota("el primero, mergeado", "- a", hace=3600)
        self.assertIsNotNone(self.cerrar())

    def test_lo_que_anoto_la_principal_no_lo_tapa_un_subagente_de_antes(self):
        self.tool("mcp__gmail__get_thread", id="1")
        self.tool("Write", hace=30, file_path=str(self.vault / "People/Ana.md"))
        antes, self.lineas = self.lineas, []
        self.tool("Write", hace=3 * 3600, file_path=str(self.vault / "People/Beto.md"))
        renglon, self.lineas = self.lineas[0], antes
        self.de_un_subagente(corta=json.dumps({**renglon, "isSidechain": True}) + "\n")
        self.assertIsNone(self.cerrar())

    def test_un_merge_no_espera_a_lo_que_corre_de_fondo(self):
        self.bash("gh pr merge 1")
        self.assertIsNotNone(self.cerrar(background_tasks=[{"type": "shell", "status": "running", "command": "npm run dev"}]))

    def test_un_worktree_que_se_borro_al_mergear(self):
        dev = self.vault.parent / "dev"
        self.git(self.repo, "commit", "-q", "--allow-empty", "-m", "x")
        shutil.copytree(self.repo, dev / "app")
        for lugar, crear in ((dev / "app/.claude/worktrees/login", ""), (dev / "app-login", ""), (dev / "app-otro/web", ""), (dev / "login", f"cd {dev}/app && git worktree add -b login ../login"),
                             (dev / "wt/x", f"W={dev}/wt/x; git -C {dev}/app worktree add --reason 'a b' \"$W\" main")):
            with self.subTest(str(lugar)):
                guarda.repo_de.cache_clear()
                guarda.WORKTREES.clear()
                shutil.rmtree(self.estado, ignore_errors=True)
                self.lineas = self.lineas[:1]
                self.bash(crear or "ls")
                self.bash(f"cd {lugar} && gh pr merge 1 --delete-branch; cd /; git worktree remove {lugar}")
                self.assertIn("- aurora (pr merge): ", self.cerrar())
        self.lineas = self.lineas[:1]  # el que se creó en un turno y se borró en otro
        shutil.rmtree(self.estado)
        self.bash(f"cd {dev}/app && git worktree add ../rama")
        self.assertIsNone(self.cerrar())
        guarda.repo_de.cache_clear()
        guarda.WORKTREES.clear()
        self.bash(f"cd {dev}/rama && gh pr merge 1")
        self.assertIn("- aurora (pr merge): ", self.cerrar())

    def test_con_la_casa_en_git_una_carpeta_borrada_no_es_de_ese_repo(self):
        casa = self.vault.parent / "casa"
        shutil.copytree(self.repo, casa)
        with mock.patch.dict(os.environ, {"HOME": str(casa)}):
            self.assertIsNone(guarda.repo_borrado(casa / "dev/suelta"))
        self.assertEqual(guarda.repo_borrado(casa / "dev/suelta"), "aurora")

    def test_un_repo_sin_remoto(self):
        self.git(self.repo, "remote", "remove", "origin")
        self.git(self.repo, "commit", "-q", "--allow-empty", "-m", "x")
        self.git(self.repo, "worktree", "add", "-q", "../suelto")
        for donde in (self.repo, self.repo.parent / "suelto"):
            guarda.repo_de.cache_clear()
            self.assertIsNone(guarda.repo_de(str(donde)))  # en una carpeta temporal es de prueba
            guarda.repo_de.cache_clear()
            with mock.patch.object(guarda, "TEMPORALES", set()):
                self.assertEqual(guarda.repo_de(str(donde)), "aurora")

    def test_una_copia_de_prueba_de_otra_de_prueba(self):
        copia = self.repo.parent / "copia"
        for origen, nombre in ((str(self.repo), None), (f"file://{self.repo}", None), ("../Aurora", None),
                               ("/Users/ana/code/Faro", "faro"), ("https://github.com/acme/faro", "faro")):
            with self.subTest(origen):
                shutil.rmtree(copia, ignore_errors=True)
                guarda.repo_de.cache_clear()
                self.git(self.repo, "init", "-q", str(copia))
                self.git(copia, "remote", "add", "origin", origen)
                self.assertEqual(guarda.repo_de(str(copia)), nombre)

    def test_una_nota_con_bom(self):
        p = self.vault / NOTA
        p.write_bytes(b"\xef\xbb\xbf" + p.read_bytes())
        os.utime(p, (self.ahora - 86400,) * 2)
        self.git(self.vault, "commit", "-qam", "x", hace=86400)
        self.bash("gh pr merge 1")
        self.assertIn(NOTA, self.cerrar())

    def test_una_nota_que_no_se_puede_leer_no_apaga_el_resto(self):
        otra = self.vault / "Projects/a.md"
        otra.write_text("x")
        otra.chmod(0)
        self.addCleanup(otra.chmod, 0o600)
        self.bash("gh pr merge 1")
        self.assertIn("aurora-app.md", self.cerrar())

    def test_tras_otro_freno(self):
        self.bash("git push")
        self.assertIsNone(self.cerrar(stop_hook_active=True))
        self.assertTrue(self.cerrar())

    def test_mensajes_con_la_nota_de_la_persona(self):
        self.bash("wa.py read x", hace=300)
        self.bash("git -C ~/second-brain add 'People/Ana Pérez.md' && git -C ~/second-brain commit -m x")
        self.assertIsNone(self.cerrar())

    def test_mensajes_anotados_por_bash_en_dos_pasos(self):
        self.bash("wacli messages list --chat x", hace=60)
        self.bash(f"cat > {self.vault}/People/ana.md <<'E'\nx\nE", hace=40)
        self.assertTrue(self.cerrar())
        self.bash("wacli messages list --chat x", hace=0)
        (self.vault / "People").mkdir()
        (self.vault / "People/ana.md").write_text("x")
        self.git(self.vault, "add", "-A")
        self.git(self.vault, "commit", "-qm", "ana")
        self.bash(f"cd {self.vault} && git add -A && git commit -m ana && git push", hace=0)
        e = json.loads((self.estado / "abc.json").read_text())
        (self.estado / "abc.json").write_text(json.dumps({**e, "aviso": 0}))
        self.assertIsNone(self.cerrar())

    def test_un_commit_de_una_leccion_no_cuenta_como_anotarlo(self):
        self.bash("wacli messages list --chat x", hace=5)
        (self.vault / "Brain").mkdir()
        (self.vault / "Brain/x.md").write_text("x")
        self.git(self.vault, "add", "Brain")
        self.git(self.vault, "commit", "-qm", "x")
        self.nota("viejo", "- a", hace=86400, commit=False)
        self.bash(f"git -C {self.vault} commit -m x", hace=0)
        self.assertTrue(self.cerrar())

    def test_leer_no_es_solo_nombrar(self):
        self.bash('grep -rn "wacli messages list" docs/; echo wa.py')
        self.tool("mcp__claude_ai_Gmail__list_labels")
        self.assertIsNone(self.cerrar())

    def test_subagente(self):
        self.bash("git push")
        self.lineas[-1]["isSidechain"] = True
        self.assertIsNone(self.cerrar())

    def de_un_subagente(self, *comandos, nombre="agent-a1.jsonl", corta=""):
        """Lo que escribió un subagente en su archivo. `corta`: lo que quedó a medio escribir."""
        antes, self.lineas = self.lineas, []
        for c in comandos:
            self.bash(c)
        renglones = "".join(json.dumps({**x, "isSidechain": True}) + "\n" for x in self.lineas)
        self.lineas = antes
        p = self.transcript.with_suffix("") / "subagents" / nombre
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a") as f:
            f.write(renglones + corta)

    def test_el_merge_de_un_subagente(self):
        self.de_un_subagente("git commit -m 'merge de x' && git push")
        self.assertIsNone(self.cerrar())
        self.de_un_subagente("gh pr merge 3", corta='{"type": "assis')
        r = self.cerrar()
        self.assertIn("aurora (pr merge)", r)
        self.assertIn(NOTA, r)
        self.assertIsNone(self.cerrar())
        self.de_un_subagente("gh pr merge 4 -R acme/faro", nombre="workflows/wf_1/agent-b.jsonl")
        self.assertIn("faro (pr merge)", self.cerrar())

    def test_el_subagente_sigue_escribiendo(self):
        self.de_un_subagente("ls")
        self.assertIsNone(self.cerrar())
        entero = json.dumps({"type": "assistant", "isSidechain": True, "timestamp": iso(self.ahora), "cwd": str(self.repo), "message": {
            "content": [{"type": "tool_use", "id": "z", "name": "Bash", "input": {"command": "gh pr merge 3"}}]}}) + "\n"
        self.de_un_subagente(corta=entero[:90])
        self.assertIsNone(self.cerrar())
        self.de_un_subagente(corta=entero[90:])
        self.assertIsNotNone(self.cerrar())

    def test_muchos_subagentes_se_leen_de_a_partes(self):
        for k in range(4):
            self.de_un_subagente(f"gh pr merge 1 -R acme/r{k}", nombre=f"agent-{k}.jsonl")
        vistos = ""
        with mock.patch.object(guarda, "SUBAGENTES_MAX", 1):
            for k in range(4):
                vistos += self.cerrar() or ""
                self.assertEqual(vistos.count("pr merge"), k + 1)
        self.assertEqual([k for k in range(4) if f"r{k} (pr merge)" in vistos], [0, 1, 2, 3])

    def test_otra_sesion_que_borra_lo_viejo_a_la_vez(self):
        vieja = self.estado / "avisado/x"
        vieja.parent.mkdir(parents=True)
        vieja.touch()
        os.utime(vieja, (self.ahora - 50 * 86400,) * 2)
        self.bash("gh pr merge 1")
        with mock.patch.object(Path, "unlink", side_effect=FileNotFoundError):
            self.assertIsNotNone(self.cerrar())
        self.bash("gh pr merge 2", hace=0)
        self.cerrar()
        self.assertFalse(vieja.exists())

    def test_lo_que_no_llego_a_correr(self):
        for motivo in ("The user doesn't want to proceed with this tool use.", "PreToolUse:Bash hook error: no", "Claude requested permissions to use Bash",
                       "Permission for this action was denied by the Claude Code auto mode classifier.", "Permission for this command was denied by a built-in safety check",
                       "Permission to use Bash has been denied.", "<tool_use_error>Cancelled: parallel tool call Bash errored</tool_use_error>"):
            with self.subTest(motivo):
                self.lineas = self.lineas[:1]
                shutil.rmtree(self.estado, ignore_errors=True)
                self.bash("git push")
                self.resultado(motivo)
                self.assertIsNone(self.cerrar())
        self.bash("git push && cat notas.txt; false")  # corrió: nombrar un rechazo no es un rechazo
        self.resultado("Exit code 1\nPermission for this action was denied")
        self.assertIsNotNone(self.cerrar())

    def test_sin_vault(self):
        self.bash("gh pr merge 1")
        with mock.patch.object(guarda, "VAULT", self.vault / "no-esta"):
            self.assertIsNone(self.cerrar())

    def test_el_propio_vault_con_otro_nombre(self):
        enlace = self.vault.parent / "enlace"
        enlace.symlink_to(self.vault)
        self.git(self.vault, "remote", "add", "origin", "https://github.com/ana/notas.git")
        with mock.patch.object(guarda, "VAULT", enlace):
            self.bash(f"cd {enlace} && git commit -m leccion && git push")
            self.bash(f"git -C {self.vault} push")
            self.assertIsNone(self.cerrar())

    def test_una_sesion_retomada_no_reclama_lo_de_hace_semanas(self):
        self.git(self.repo, "remote", "set-url", "origin", "https://github.com/x/Nuevo.git")
        self.bash("gh pr merge 1", hace=20 * 86400)
        self.assertIsNone(self.cerrar())

    def test_nota_escrita_por_la_ruta_real_o_por_otro_mcp(self):
        enlace = self.vault.parent / "enlace"
        enlace.symlink_to(self.vault)
        with mock.patch.object(guarda, "VAULT", enlace):
            self.assertTrue(guarda.escribe_vault("Write", {"file_path": f"{self.vault}/People/Ana.md"}))
            self.assertFalse(guarda.escribe_vault("Write", {"file_path": f"{self.vault}-viejo/People/Ana.md"}))
        self.assertTrue(guarda.escribe_vault("mcp__notas__patch_note", {"path": "People/Ana.md"}))

    def test_repo_excluido(self):
        self.git(self.repo, "remote", "set-url", "origin", "https://github.com/x/second-brain-system.git")
        self.bash("git push")
        self.assertIsNone(self.cerrar())

    def test_una_sesion_bifurcada_no_avisa_lo_mismo(self):
        self.bash("gh pr merge 3")
        self.assertTrue(self.cerrar())
        self.transcript = self.transcript.with_name("otra.jsonl")  # misma historia, otro id
        self.assertIsNone(self.cerrar())
        self.bash("gh pr merge 4", hace=0)
        self.assertTrue(self.cerrar())

    def test_un_renglon_raro_no_apaga_la_sesion(self):
        for raro in (None, 7, "cd /tmp/\0 && git push", ["git push"]):
            self.bash(raro)
        self.lineas.append({"type": "assistant", "message": "x"})
        self.bash("gh pr merge 3")
        with mock.patch.object(sys, "stderr", io.StringIO()):
            self.assertIn("aurora (pr merge)", self.cerrar())

    def test_un_estado_que_no_se_entiende_se_empieza_de_cero(self):
        self.estado.mkdir()
        for k, texto in enumerate(("[]", "7", "{", '{"pend": []}', '{"pend": {"aurora": {"t": 1}}}', '{"pend": {"aurora": 3}}', '{"leido": 0}')):
            self.bash("gh pr merge 3", hace=50 - k)
            (self.estado / "abc.json").write_text(texto)
            self.assertTrue(self.cerrar(), texto)

    def test_el_vault_escrito_de_otra_forma(self):
        otra = self.vault.parent / "SECOND-BRAIN"
        if not otra.exists():
            self.skipTest("este disco distingue mayúsculas")
        self.assertEqual(guarda.repo_de(str(otra / "Projects")), "second-brain")

    def test_vault_adentro_de_otro_repo(self):
        shutil.rmtree(self.vault / ".git")
        raiz = self.vault.parent
        self.git(raiz, "init", "-q", "-b", "main")
        self.git(raiz, "add", "second-brain")
        self.git(raiz, "commit", "-qm", "x", hace=86400)
        self.bash("gh pr merge 3")
        self.nota("viejo", "- otra", commit=False)  # sólo lo que regenera el planner
        self.assertTrue(self.cerrar())
        self.bash("gh pr merge 4", hace=0)
        self.nota("nuevo", "- otra", commit=False)
        self.assertIsNone(self.cerrar())

    def test_muchos_commits_de_las_tareas_no_tardan(self):
        for k in range(60):
            self.nota("viejo", f"- {k}")
        self.bash("gh pr merge 3")
        with mock.patch.object(guarda, "git", wraps=guarda.git) as git:
            self.assertTrue(self.cerrar())
        self.assertLess(git.call_count, 10)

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
            'for r in a b; do gh pr merge 1 -R "acme/$r"; done': [("a", "pr merge", True), ("b", "pr merge", True)],
            f"for d in {r} /tmp/x; do for k in 1 2; do (cd $d && git push); done; done; git push": [("aurora", "push", False)] * 3,
            "for d in */ $(ls); do git -C $d push; git commit; done": [("aurora", "commit", False)],
            f"subir() {{\n  cd $1 && git push\n}}\ncd /\nsubir {r}; git commit -m x": [("aurora", "push", False), ("aurora", "commit", False)],
            f"{{ a() {{\nb() {{\ncd /\n}}\nb x\ngit -C $1 push\n}}\na {r}\n}}": [("aurora", "push", False)],
            f"function ir {{ cd {r}; }}; cd / && git push; ir; git push; f() {{ git push; }}": [("aurora", "push", False)],
            "git push --dry-run": [],
            "cat > b.md <<'EOF'\ngit push origin main\nEOF": [],
            "git commit -F - <<'E' && git push\ngit push\nE\ngh pr create": [("aurora", "commit", False), ("aurora", "push", False), ("aurora", "pr create", False)],
            'grep -rn "git push" docs/': [],
            'echo "corré git commit cuando quieras"; rg "gh pr merge" .github': [],
            "GIT_EDITOR=true caffeinate -i git commit --amend": [("aurora", "commit", False)],
            "if git push; then echo ok; fi": [("aurora", "push", False)],
            f"zsh -lc 'cd {r} && git push'": [("aurora", "push", False)],
            f"cd / && bash -c 'git -C {r} push'": [("aurora", "push", False)],
            # lo que está entre comillas, en un comentario o en un heredoc es texto
            'rg -n "gh pr create|gh pr merge" .github/ docs/; grep -E "(git push|gh pr merge)" x': [],
            'gh issue create --body "Pasos:\ngit push\ngh pr merge 3"': [],
            "echo 'uno\ngit push'; ls # git push\n# don't; git push\n": [],
            "cat <<'FIN-DOC'\ngit push\nFIN-DOC\ncat <<\\EOF\ngit push\nEOF\n": [],
            "# don't\ngit push": [("aurora", "push", False)],
            'NEW=$(git commit-tree x)': [],
            # dónde está parado
            f"W={r}; cd / && git -C $W commit -m x": [("aurora", "commit", False)],
            f'export W="{r}"\ncd "${{W}}" && gh pr merge 3': [("aurora", "pr merge", True)],
            'cd "$(git rev-parse --show-toplevel)" && git push': [("aurora", "push", False)],
            "(cd /tmp && make) && git push 2>&1 | tail -1": [("aurora", "push", False)],
            f"W={r}; (W=/; cd / && cd -); cd /; (cd {r}); git -C $W push": [("aurora", "push", False)],
            "cd /tmp && cd - && git push": [("aurora", "push", False)],
            "cd $NO_SE && git push": [],
            f'cd {r}; R=$(git rev-parse --show-toplevel 2>/dev/null); cd /; git -C "$R" push; git -C "$(git -C "{r}" rev-parse --show-toplevel)" push':
                [("aurora", "push", False)] * 2,
            f"pushd / && popd && git push; W={r}/; cd /; git -C ${{W%/}} push; git -C ${{NADA:-{r}}} push; D={r}; cd ${{NADA:-${{D}}}} && git push": [("aurora", "push", False)] * 4,
            f'cd /; cd {r} && git -C "$PWD" push; W=/x/code/faro/; cd ${{W%/}}2 && git commit -m x': [("aurora", "push", False), ("faro2", "commit", False)],
            # opciones
            'git -c user.name="Ana Pérez" --no-pager -c a=b commit -m "Arregla el --help"': [("aurora", "commit", False)],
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
            # lo que dice el título o el cuerpo de un PR no le cambia el repo
            'gh pr create --title "Tests" --body "Corré vitest --reporter verbose"': [("aurora", "pr create", False)],
            "gh pr merge 12 --squash --body 'Va con https://github.com/acme/api/pull/9 -R acme/x'": [("aurora", "pr merge", True)],
            "gh pr merge 12 --body https://github.com/acme/api/pull/9; gh pr create -t --repo -b https://github.com/a/b/pull/1": [("aurora", "pr merge", True), ("aurora", "pr create", False)],
            'URL="$(gh pr create \\\n  --title "a (b)" --repo acme/faro)"; echo `git push`': [("faro", "pr create", False), ("aurora", "push", False)],
            "gh pr merge https://github.com/acme/faro/pull/3 --squash": [("faro", "pr merge", True)],
            "gh pr merge 3 -R=acme/faro.git": [("faro", "pr merge", True)],
            'gh pr merge 3 -R "acme/$NO_SE"': [],
            "gh pr -R acme/faro merge 3; gh pr view 3 merge; gh pr --repo acme/faro view 3": [("faro", "pr merge", True)],
            "gh api -X PUT repos/acme/faro/pulls/12/merge -f merge_method=squash": [("faro", "pr merge", True)],
            "timeout --signal KILL 60 gh pr merge 3; stdbuf -o L gh pr merge 3": [("aurora", "pr merge", True)] * 2,
            "op run --env-file x -- gh pr merge 3 -R acme/faro": [("faro", "pr merge", True)],
            "gh pr merge 3 --disable-auto": [],
            "gh api -X PUT repos/:owner/:repo/pulls/3/merge": [("aurora", "pr merge", True)],
            "GH_REPO=acme/Faro gh pr merge 3; gh pr merge 4": [("faro", "pr merge", True), ("aurora", "pr merge", True)],
            "export GH_REPO=github.com/acme/faro; gh pr merge 3; gh pr merge 4 -R acme/rotor": [("faro", "pr merge", True), ("rotor", "pr merge", True)],
            "GH_REPO=$NO_SE gh pr merge 3; GH_REPO=$A/$B gh pr merge 4": [("aurora", "pr merge", True)] * 2,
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
            "wacli messages list --chat x": [(guarda.EXTERNO, "leídos", False)],
        }.items():
            with self.subTest(comando):
                self.assertEqual(guarda.trabajo(comando, r), esperado)

    def test_las_redirecciones_no_son_palabras(self):
        self.assertEqual(guarda.comandos("git push 2>&1 >/dev/null 1>x 2 >y"), [["git", "push", "2"]])

    def test_un_comando_enorme_no_tarda(self):
        antes = time.time()
        for comando in ("cat <<a\n" * 60000, "".join(f"f{i}() {{ f{i + 1}; f{i + 1}; }}\n" for i in range(40)) + "f0\n", "".join(f'K{i}="$HOME/v{i}"\n' for i in range(3000)), "$(" * 3000, "a" * 200000, '"' * 9999, '"' + "a\n$b " * 60000 + '"\n',
                        "A=x\n" + 'A="$A$A"\n' * 60 + "cd $A\n", "for a in 1 2 3 4 5 6 7 8 9; do " * 12 + "ls;" + "done;" * 12, "f() { f; f; }; f; "):
            guarda.trabajo(comando + "git push", str(self.repo))
        self.assertLess(time.time() - antes, 10)

    def test_formas_de_nombrar_el_repo(self):
        p = self.vault / "Projects/faro.md"
        for fm in ('type: "project"\nrepos: [Faro]', "type: project\nrepos:\n- acme/Faro\nsummary: x", "type: project\nrepo: ~/code/Faro",
                   "type: project\nrepos: [https://github.com/acme/faro.git]", "type: project\nrepos: ['Mi Tesis', Faro]", 'type: project\nrepos:\n- "acme/Faro"\n- "Mi Tesis"'):
            p.write_text(f"---\n{fm}\n---\n")
            self.assertEqual(guarda.notas_por_repo().get("faro"), ["Projects/faro.md"], fm)
        self.assertEqual(guarda.notas_por_repo().get("mi tesis"), ["Projects/faro.md"])

    def test_un_remoto_con_barra_al_final(self):
        self.git(self.repo, "remote", "set-url", "origin", "https://github.com/acme/Aurora.git/")
        self.assertEqual(guarda.repo_de(str(self.repo)), "aurora")

    def test_worktree_borrado(self):
        self.assertEqual(guarda.repo_de("/Users/x/code/Aurora-wt/login"), "aurora")
        self.assertIsNone(guarda.repo_de("/Users/x/code/.faro-wt/a"))
        (self.repo.parent / "Faro-wt").mkdir()  # la que los junta no es un repo
        self.assertEqual([guarda.repo_de(str(self.repo.parent / d)) for d in ("Faro-wt", "Faro-wt/x")], ["faro"] * 2)

    def test_simular_dice_cuando_habria_frenado(self):
        self.bash("git push", hace=120)
        self.lineas.append({"type": "system", "subtype": "stop_hook_summary", "timestamp": iso(self.ahora)})
        self.transcript.write_text("".join(json.dumps(x) + "\n" for x in self.lineas))
        out = io.StringIO()
        with redirect_stdout(out):
            guarda.simular([str(self.transcript)])
        self.assertIn("cierres=1 frenos=1", out.getvalue())
        self.assertFalse(self.estado.exists())

    def test_con_git_dir_puesto_mira_el_repo_de_la_carpeta(self):
        self.git(self.vault, "remote", "add", "origin", "https://github.com/ana/notas.git")
        with mock.patch.dict(os.environ, {"GIT_DIR": str(self.vault / ".git")}):
            self.assertEqual(guarda.repo_de(str(self.repo)), "aurora")

    def test_sesion_larga_lee_el_principio_y_el_final(self):
        self.lineas = [self.usuario("Leé /x/BRIEF.md")] + [self.usuario("relleno " * 20) for _ in range(300)]
        self.bash("git push")
        with mock.patch.object(guarda, "LECTURA_MAX", 5000):
            self.assertIsNone(self.cerrar())
        self.assertTrue(json.loads((self.estado / "abc.json").read_text())["agente"])


class Instalado(Base):
    """El script entero, como lo corre Claude Code: su copia del planner, su `state/config.json` y el vault en ~/second-brain."""

    def correr(self, config=None):
        planner = self.vault.parent / "planner"
        shutil.rmtree(self.estado, ignore_errors=True)
        for d in ("scripts", "state"):
            (planner / d).mkdir(parents=True, exist_ok=True)
        shutil.copy(guarda.__file__, planner / "scripts/vault-al-dia.py")
        if config is not None:
            (planner / "state/config.json").write_text(config if isinstance(config, str) else json.dumps(config))
        self.transcript.write_text("".join(json.dumps(x) + "\n" for x in self.lineas))
        entorno = {k: v for k, v in os.environ.items() if not k.startswith("VAULT_AL_DIA")}
        r = subprocess.run([sys.executable, str(planner / "scripts/vault-al-dia.py"), "hook"], capture_output=True, text=True,
                           input=json.dumps({"transcript_path": str(self.transcript)}),
                           env={**entorno, "HOME": str(self.vault.parent), "VAULT_AL_DIA_ESTADO": str(self.estado)})
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return json.loads(r.stdout) if r.stdout else None

    def test_frena_y_la_configuracion_lo_calla(self):
        self.bash("git push")
        self.assertEqual(self.correr()["decision"], "block")
        self.assertEqual({p.stat().st_mode & 0o077 for p in self.estado.rglob("*")}, {0})  # sólo lo lee su dueño
        for propio in ({"sin_nota": ["Aurora"]}, {"sin_nota": "acme/aurora"}, {"agentes": "^che"}):
            with self.subTest(propio):
                self.assertIsNone(self.correr({"vault_al_dia": propio}))

    def test_una_configuracion_mal_escrita_no_rompe_y_se_dice(self):
        self.bash("git push")
        for config in ('{"a": 1,}', {"vault_al_dia": ["aurora"]}, {"vault_al_dia": {"agentes": "("}}):
            with self.subTest(config):
                self.assertIn("está mal escrito", self.correr(config)["reason"])
        for config in ("[]", {"panorama": ["x"]}, {"vault_al_dia": {"dias_sin_nota": "x"}}, "\ufeff{}"):
            with self.subTest(config):
                self.assertNotIn("está mal escrito", self.correr(config)["reason"])


if __name__ == "__main__":
    unittest.main()
