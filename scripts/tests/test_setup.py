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
    """Cada test corre en una casa vacía: el módulo se carga con HOME apuntando ahí."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="Ana O'Neil ")  # con espacio y comilla: las rutas van citadas
        self.addCleanup(tmp.cleanup)
        self.casa = Path(tmp.name).resolve()
        (self.casa / ".gitconfig").write_text("[user]\n\tname = Ana\n\temail = ana@example.com\n[commit]\n\tgpgsign = false\n")
        entorno = mock.patch.dict(os.environ, {"HOME": str(self.casa), "GIT_CONFIG_GLOBAL": str(self.casa / ".gitconfig")})
        entorno.start()
        os.environ.pop("CLAUDE_CONFIG_DIR", None)
        self.addCleanup(entorno.stop)
        spec = importlib.util.spec_from_file_location("setup_sbs", REPO / "scripts/setup.py")
        self.s = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.s)
        self.vault, self.claude = self.casa / "second-brain", self.casa / ".claude"
        self.mcp, self.version = [], "2.1.358 (Claude Code)"
        de_verdad = self.s.correr

        def correr(*cmd, **k):  # `claude mcp add` no se corre: se anota
            if cmd[0].endswith("claude") and cmd[1:3] == ("mcp", "add"):
                self.mcp.append(cmd)
                (self.casa / ".claude.json").write_text(json.dumps({"mcpServers": {"second-brain": {"args": []}}}))
                return True, ""
            if cmd[0].endswith("claude") and cmd[1:] == ("--version",):
                return True, self.version
            return de_verdad(*cmd, **k)
        self.s.correr = correr

    def correr(self, *args):
        out = io.StringIO()
        with mock.patch.object(sys, "argv", ["setup.py", *args]), contextlib.redirect_stdout(out):
            self.codigo = self.s.main()
        return out.getvalue()

    def git(self, *a):
        return subprocess.run(["git", "-C", str(self.vault), *a], capture_output=True, text=True).stdout.strip()

    def foto(self):
        return {str(p.relative_to(self.casa)): p.read_bytes() for p in self.casa.rglob("*") if p.is_file() and not p.is_symlink()}


class Vault(Base):
    def test_nuevo_queda_completo_y_commiteado(self):
        self.correr("vault")
        for f in ("Home.md", "_meta/taxonomy.md", "Templates/person.md", "People/.gitkeep", ".obsidian/app.json"):
            self.assertTrue((self.vault / f).exists(), f)
        self.assertEqual((self.vault / "life-planner").resolve(), REPO)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertNotIn("life-planner", self.git("ls-files"))
        self.assertEqual(self.git("branch", "--show-current"), "main")

    def test_el_vault_nuevo_pasa_sus_propios_chequeos(self):
        self.correr("vault")
        for script in ("check-links.py", "check_conventions.py"):
            r = subprocess.run([sys.executable, str(self.vault / "_meta/scripts" / script)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_en_uno_que_ya_existe_no_pisa_ni_commitea(self):
        self.vault.mkdir()
        (self.vault / "Home.md").write_text("mío")
        self.correr("vault")
        self.assertEqual((self.vault / "Home.md").read_text(), "mío")
        self.assertTrue((self.vault / "_meta/taxonomy.md").exists())
        self.assertFalse((self.vault / ".git").exists())

    def test_dry_run_no_escribe(self):
        antes = self.foto()
        self.assertIn("+ Home.md", self.correr("vault", "--dry-run"))
        self.assertEqual(self.foto(), antes)
        self.assertFalse(self.vault.exists())

    def test_sin_identidad_de_git_no_firma_con_un_mail_inventado(self):
        (self.casa / ".gitconfig").write_text("[user]\n\tname = Ana\n")
        with mock.patch.dict(os.environ, {"GIT_CONFIG_NOSYSTEM": "1"}):
            salida = self.correr("vault")
            self.assertIn("Quedó sin commit", salida)
            self.assertFalse((self.vault / ".git").exists())
            (self.casa / ".gitconfig").write_text("[user]\n\tname = Ana\n\temail = ana@example.com\n")
            subprocess.run(salida.splitlines()[-1], shell=True, capture_output=True)  # el comando que muestra alcanza
        self.assertEqual(self.git("log", "--format=%s"), "Vault inicial")

    def test_con_su_git_no_commitea_lo_que_estaba_sin_commitear(self):
        self.vault.mkdir()
        self.git("init", "-b", "main")
        (self.vault / "borrador.md").write_text("a medias")
        (self.vault / ".obsidian").mkdir()
        self.correr("vault")
        self.assertIn("?? borrador.md", self.git("status", "--porcelain"))
        self.assertEqual(self.git("rev-list", "--all"), "")
        self.assertFalse((self.vault / ".obsidian/app.json").exists())  # sus ajustes de Obsidian son suyos

    def test_un_enlace_roto_adentro_es_del_usuario(self):
        self.vault.mkdir()
        (self.vault / "People").symlink_to("/disco/externo/People")
        self.correr("vault")
        self.assertEqual((self.codigo, os.readlink(self.vault / "People")), (0, "/disco/externo/People"))

    def test_una_copia_cortada_no_deja_una_nota_a_medias(self):
        def corta(origen, destino):
            Path(destino).write_text("a med")
            raise OSError("disco lleno")
        with mock.patch.object(self.s.shutil, "copyfile", corta), self.assertRaises(OSError):
            self.correr("vault")
        self.assertFalse((self.vault / ".gitignore").exists() or (self.vault / "Home.md").exists())
        self.correr("vault")
        self.assertIn("Índice del vault", (self.vault / "Home.md").read_text())

    def test_no_commitea_en_otro_repo(self):
        otro = self.casa / "otro"
        subprocess.run(["git", "init", "-q", str(otro)], check=True)
        with mock.patch.dict(os.environ, {"GIT_DIR": str(otro / ".git")}):
            self.correr("vault")
        self.assertEqual(subprocess.run(["git", "-C", str(otro), "rev-list", "--all"], capture_output=True, text=True).stdout, "")
        self.assertEqual(self.git("log", "--format=%s"), "Vault inicial")

    def test_si_no_es_una_carpeta_no_la_toca(self):
        self.vault.symlink_to(self.casa / "no-esta")
        self.assertIn("enlace roto", self.correr("vault"))
        self.assertEqual(self.codigo, 1)
        self.assertTrue(self.vault.is_symlink())

    def test_en_uno_ya_armado_no_vuelve_lo_que_se_saco(self):
        self.correr("vault")
        (self.vault / "MOCs/Vida.md").unlink()
        (self.vault / "life-planner").unlink()  # como queda al clonarlo en otra máquina
        self.correr("vault")
        self.assertFalse((self.vault / "MOCs/Vida.md").exists())
        self.assertEqual((self.vault / "life-planner").resolve(), REPO)

    def test_el_enlace_al_planner_no_se_sube_en_un_vault_propio(self):
        self.vault.mkdir()
        claves = ".env\n.env.*\n**/.obsidian/plugins/*/data.json\n**/.claude/settings.local.json\n"
        for antes, despues in (("*.tmp", "/life-planner\n" + claves + "*.tmp"), ("\ufeff*.tmp\n", "/life-planner\n" + claves + "*.tmp\n"), ("life-planner/\n" + claves, "/life-planner\nlife-planner/\n" + claves),
                               ("life-planner\n.env/\n", claves + "life-planner\n.env/\n"),
                               ("/life-planner\n.obsidian/\n.env\n", ".env.*\n**/.claude/settings.local.json\n/life-planner\n.obsidian/\n.env\n"),
                               ("/life-planner/\n/.env\n.env.*\n", "/life-planner\n.env\n**/.obsidian/plugins/*/data.json\n**/.claude/settings.local.json\n/life-planner/\n/.env\n.env.*\n")):
            (self.vault / ".gitignore").write_text(antes)
            self.correr("vault", "--dry-run")
            self.assertEqual((self.vault / ".gitignore").read_text(), antes)
            for _ in range(2):
                self.correr("vault")
                self.assertEqual((self.vault / ".gitignore").read_text(), despues)

    def test_una_carpeta_life_planner_del_usuario_si_se_sube(self):
        (self.vault / "life-planner").mkdir(parents=True)
        (self.vault / ".gitignore").write_text("*.tmp\n")
        self.correr("vault")
        self.assertNotIn("life-planner", (self.vault / ".gitignore").read_text())

    def test_drive_esta_recien_despues_del_resync(self):
        falso = self.casa / "mi repo"
        (falso / "state").mkdir(parents=True)
        (falso / "state/config.json").write_text('{"drive": true}')
        cache = self.casa / "cache de rclone"
        (cache / "bisync").mkdir(parents=True)
        self.s.REPO, antes = falso, self.s.correr
        self.s.correr = lambda *c, **k: (True, f"Config file: /x\nCache dir:   {cache}\nTemp dir: /y") if c[0] == "rclone" else antes(*c, **k)
        def marca():
            return [m for m, n, _ in self.s.planner() if "Drive" in n]
        (cache / "bisync/otro_repo_state..gdrive_life-planner_state.path1.lst").touch()
        self.assertEqual(marca(), [self.s.NO])
        (cache / "bisync" / (str(falso / "state").strip("/").replace("/", "_").replace(" ", "_") + "..gdrive_life-planner_state.path1.lst")).touch()
        self.assertEqual(marca(), [self.s.SI])

    def test_avisa_si_el_vault_es_publico(self):
        self.correr("vault")
        self.git("remote", "add", "origin", "https://github.com/ana/second-brain.git")
        antes = self.s.correr
        for ve, marca, sube in (("PUBLIC", self.s.NO, False), ("PRIVATE", self.s.SI, True), ("", self.s.INFO, False)):
            self.s.correr = lambda *c, **k: (True, ve) if c[:3] == ("gh", "repo", "view") else antes(*c, **k)
            dice = list(self.s.vault())
            self.assertEqual([m for m, n, _ in dice if n.startswith("copia") or "PÚBLICO" in n], [marca])
            self.assertEqual(any("push" in como for _, _, como in dice), sube, ve)  # a una pública no propone subir nada
            self.assertTrue([n for _, n, _ in dice if "commits del vault" in n])

    def test_un_token_en_la_url_no_se_muestra(self):
        self.correr("vault")
        self.git("remote", "add", "origin", "https://ana:ghp_FALSO@github.com/ana/second-brain.git")
        antes = self.s.correr
        self.s.correr = lambda *c, **k: (False, "") if c[0] == "gh" else antes(*c, **k)
        sale = self.correr()
        self.assertIn("miralo en https://github.com/ana/second-brain.git", sale)
        self.assertNotIn("FALSO", sale)

    def test_en_una_carpeta_de_otro_repo_no_guarda_lo_de_afuera(self):
        notas = self.casa / "notas"
        (notas / "vault").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(notas)], check=True)
        (notas / "vault/a.md").write_text("x")
        self.vault.symlink_to(notas / "vault")
        self.git("add", ".")
        self.git("commit", "-qm", "x")
        self.assertNotIn("git", self.correr("vault").splitlines()[-1])  # ya tiene historial: un segundo repo ahí adentro sobra
        (notas / "secreto.txt").write_text("x")
        self.assertFalse([c for _, _, c in self.s.vault() if "repo create" in c])  # la copia es la del repo de afuera
        como = next(c for _, n, c in self.s.vault() if "lo nuevo" in n)
        subprocess.run(como, shell=True, capture_output=True)
        self.assertFalse([n for _, n, _ in self.s.vault() if "lo nuevo" in n])
        self.assertIn("secreto.txt", self.git("status", "--porcelain"))

    def test_una_carpeta_nueva_de_otro_repo_no_lleva_un_segundo_git(self):
        notas = self.casa / "notas"
        (notas / "vault").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(notas)], check=True)
        self.vault.symlink_to(notas / "vault")
        (self.vault / "a.md").write_text("x")
        self.correr("vault")
        propone = [c for m, _, c in self.s.vault() if m == self.s.NO]
        self.assertTrue(propone)
        self.assertFalse([c for c in propone if "init" in c])

    def test_una_carpeta_vacia_de_otro_repo_tampoco(self):
        notas = self.casa / "notas"
        (notas / "vault").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(notas)], check=True)
        self.vault.symlink_to(notas / "vault")
        self.assertIn("otro repo", self.correr("vault"))
        self.assertFalse((self.vault / ".git").exists())

    def test_si_el_repo_de_afuera_lo_ignora_lleva_el_suyo(self):
        for lleno in (False, True):
            with self.subTest(lleno=lleno):
                notas = self.casa / f"notas{lleno}"
                (notas / "vault").mkdir(parents=True)
                subprocess.run(["git", "init", "-q", str(notas)], check=True)
                (notas / ".gitignore").write_text("vault/\n")
                self.vault.unlink(missing_ok=True)
                self.vault.symlink_to(notas / "vault")
                if lleno:
                    (self.vault / "a.md").write_text("x")
                self.correr("vault")
                como = [c for m, _, c in self.s.vault() if m == self.s.NO and "init" in c]
                self.assertEqual(len(como), lleno)  # al vacío ya se lo creó
                for c in como:
                    subprocess.run(c, shell=True, capture_output=True)
                self.assertEqual(self.git("rev-parse", "--show-toplevel"), str(notas / "vault"))

    def test_un_repo_de_afuera_que_ignora_lo_de_adentro(self):
        notas = self.casa / "notas"
        (notas / "vault").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(notas)], check=True)
        (notas / ".gitignore").write_text("vault/*\n")
        self.vault.symlink_to(notas / "vault")
        (self.vault / "a.md").write_text("x")
        self.correr("vault")
        self.assertTrue([c for m, _, c in self.s.vault() if m == self.s.NO and "init" in c])
        self.assertFalse([c for _, _, c in self.s.vault() if "la copia es la de ese repo" in c])

    def test_algo_que_no_es_una_skill_en_el_lugar_de_una(self):
        skills = self.s.CLAUDE / "skills"
        skills.mkdir(parents=True)
        (skills / "panorama").symlink_to(self.casa / "disco/que-no-esta")
        (skills / "entrada").mkdir()
        self.correr("vault")
        self.correr("agente")
        self.assertTrue((skills / "panorama").is_symlink())
        falta = [(que, c) for m, que, c in self.s.agente() if m == self.s.NO]
        self.assertEqual(len(falta), 1, falta)
        self.assertFalse([que for m, que, _ in self.s.agente() if m == self.s.SI and "skills" in que])
        for s in ("panorama", "entrada"):
            self.assertIn(str(skills / s), falta[0][1])

    def test_la_casa_en_git_que_ya_guarda_el_vault(self):
        self.vault.mkdir()
        (self.vault / "a.md").write_text("x")
        for c in (["init", "-q"], ["add", "second-brain"], ["commit", "-qm", "x"]):
            subprocess.run(["git", "-C", str(self.casa), *c], check=True)
        self.assertNotIn("No tiene git", self.correr("vault"))
        self.assertTrue([c for _, _, c in self.s.vault() if "la copia es la de ese repo" in c])

    def test_la_casa_entera_en_git_no_es_el_git_del_vault(self):
        subprocess.run(["git", "init", "-q", str(self.casa)], check=True)
        self.vault.mkdir()
        (self.vault / "a.md").write_text("x")
        self.assertIn("No tiene git", self.correr("vault"))

    def test_git_que_no_anda_no_es_un_vault_sin_historial(self):
        self.correr("vault")
        antes = self.s.correr
        for falla in (lambda c: c[0] == "git", lambda c: c[:2] == ("git", "-C")):  # la licencia de Xcode; una carpeta de otro dueño
            self.s.correr = lambda *c, **k: (False, "") if falla(c) else antes(*c, **k)
            self.assertFalse([c for _, _, c in self.s.vault() if "init" in c])
            self.assertTrue([n for m, n, _ in self.s.vault() if m == self.s.NO and "no puede leer" in n])
            (self.vault / "_meta/taxonomy.md").unlink()
            salida = self.correr("vault")
            self.assertIn("no puede leer", salida)
            self.assertNotIn("init", salida)

    def test_la_ruta_escrita_con_otra_mayuscula(self):
        real = self.casa / "Notas"
        real.mkdir()
        if not (self.casa / "notas").exists():
            self.skipTest("este disco distingue mayúsculas")
        self.vault.symlink_to(self.casa / "notas")
        self.correr("vault")
        self.assertTrue([c for _, _, c in self.s.vault() if "repo create" in c])

    def test_las_claves_no_entran_al_historial(self):
        self.correr("vault")
        for f in (".env", ".env.local", ".obsidian/plugins/ia/data.json", ".claude/settings.local.json"):
            (self.vault / f).parent.mkdir(parents=True, exist_ok=True)
            (self.vault / f).write_text("clave")
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_en_un_vault_previo_las_claves_tampoco_entran(self):
        ia, otro = (self.vault / f".obsidian/plugins/{p}/data.json" for p in ("ia", "otro"))
        for f in (ia, otro):
            f.parent.mkdir(parents=True)
        otro.write_text("{}")
        (self.vault / ".gitignore").write_text(".obsidian/workspace.json\n")
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-qm", "x")
        (self.vault / "_meta").mkdir()
        (self.vault / "_meta/taxonomy.md").write_text("x")  # ya armado, de antes de que esto existiera
        ia.write_text("clave")
        for _ in range(4):  # lo que propone, hasta que no proponga más
            como = next((c for m, n, c in self.s.vault() if m == self.s.NO and "clave" in n or "lo nuevo" in n), None)
            if como and "setup.py vault" in como:
                self.assertNotIn("add", como)
                self.correr("vault")
            elif como:
                subprocess.run(como, shell=True, capture_output=True)
        self.assertIsNone(como)
        self.assertNotIn("plugins/ia", self.git("ls-files"))
        self.assertIn("plugins/otro", self.git("ls-files"))  # lo que ya guardaba lo sigue guardando
        with open(self.vault / ".gitignore", "a") as f:
            f.write("!.obsidian/plugins/ia/data.json\n")  # una excepción a propósito vale
        self.assertEqual([m for m, n, _ in self.s.vault() if "por entrar" in n and "ia/data.json" in n], [self.s.INFO])

    def test_una_excepcion_que_ya_estaba_sigue_valiendo(self):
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
            self.correr("vault")
            self.git("add", "-A")
            guardo = self.git("ls-files")
            self.assertIn("dataview/data.json", guardo)
            self.assertIn(".env.example", guardo)
            self.assertNotIn(".env.local", guardo)
        self.assertEqual((self.vault / ".gitignore").read_text().count("**/.obsidian"), 1)
        self.assertTrue([n for _, n, _ in self.s.vault() if "por entrar" in n and "dataview" in n])
        self.git("commit", "-qm", "x")
        self.assertFalse([n for _, n, _ in self.s.vault() if "por entrar" in n])  # ya entró

    def test_el_primer_commit_tambien_nombra_las_claves(self):
        ia = self.vault / ".obsidian/plugins/IA/data.json"
        ia.parent.mkdir(parents=True)
        ia.write_text("clave")
        (self.vault / "_meta").mkdir()
        (self.vault / "_meta/taxonomy.md").write_text("x")
        (self.vault / ".gitignore").write_text("*.tmp\n")
        for con_git in (False, True):
            with self.subTest(con_git=con_git):
                if con_git:
                    self.git("init", "-q")
                (self.vault / ".gitignore").write_text("*.tmp\n")
                dice = lambda: [(m, c) for m, n, c in self.s.vault() if "claves" in n + c or "historial" in n]
                self.assertEqual([(m, "setup.py vault" in c) for m, c in dice()], [(self.s.NO, True)])  # antes que el commit
                (self.vault / ".gitignore").write_text("!.obsidian/plugins/*/data.json\n")
                if not con_git:
                    shutil.rmtree(self.vault / "_meta")  # recién se arma: lo dice ahí mismo
                self.assertEqual("plugins/IA/data.json" in self.correr("vault"), not con_git)
                self.assertEqual([m for m, _ in dice()], [self.s.INFO, self.s.NO])
                self.assertIn("add -A", dice()[1][1])
                self.assertEqual((self.vault / ".git").exists(), con_git)

    def test_si_se_corta_queda_el_gitignore_de_antes(self):
        aparte = self.casa / "aparte"
        aparte.write_text("*.tmp\n")
        aparte.chmod(0o600)
        self.vault.mkdir()
        (self.vault / ".gitignore").symlink_to(aparte)
        with mock.patch.object(self.s.Path, "chmod", side_effect=OSError("lleno")), self.assertRaises(OSError):
            self.s.reemplazar(aparte, b"x")
        self.assertFalse(list(self.casa.glob("aparte.*")))  # ni un resto al lado
        self.assertEqual(aparte.read_text(), "*.tmp\n")
        self.correr("vault")
        self.assertTrue((self.vault / ".gitignore").is_symlink())
        self.assertIn(".env.*", aparte.read_text())
        self.assertEqual(aparte.stat().st_mode & 0o777, 0o600)

    def test_el_primer_commit_nombra_las_claves_ya_agregadas(self):
        self.vault.mkdir()
        (self.vault / ".env").write_text("clave")
        self.git("init", "-q")
        self.git("add", "-A")
        self.correr("vault")
        dice = lambda: [(m, c) for m, n, c in self.s.vault() if "claves" in n or "historial" in n]
        self.assertEqual([m for m, _ in dice()], [self.s.INFO, self.s.NO])
        subprocess.run(dice()[0][1].split("clave: ")[1].split(" && ")[0], shell=True, capture_output=True)
        self.assertEqual([m for m, _ in dice()], [self.s.NO])
        subprocess.run(dice()[0][1], shell=True, capture_output=True)
        self.assertTrue(self.git("ls-files"))
        self.assertNotIn(".env", self.git("ls-files").splitlines())

    def test_sin_donde_escribir_el_chequeo_sigue(self):
        self.correr("vault")
        with mock.patch.object(self.s.tempfile, "TemporaryDirectory", side_effect=FileNotFoundError("no hay")):
            self.assertFalse([n for _, n, _ in self.s.vault() if "no pude revisar" in n])  # con commits no le hace falta
            shutil.rmtree(self.vault / ".git")
            dice = [(m, n) for m, n, _ in self.s.vault()]
            self.assertTrue([m for m, n in dice if m == self.s.INFO and "no pude revisar" in n])
            self.assertTrue([m for m, n in dice if "historial de git" in n])

    def test_un_gitignore_que_deja_afuera_los_plugins(self):
        clave = self.vault / ".obsidian/plugins/ia/data.json"
        clave.parent.mkdir(parents=True)
        clave.write_text("clave")
        for previo, suma in ((".obsidian/*\n!.obsidian/plugins\n", True), (".obsidian/\n", False), (".obsidian/*\n", True),
                             (".obsidian/*\n!/.obsidian/plugins/\n", True)):
            with self.subTest(previo):
                (self.vault / ".gitignore").write_text(previo)
                shutil.rmtree(self.vault / "_meta", ignore_errors=True)
                shutil.rmtree(self.vault / ".git", ignore_errors=True)
                salida = self.correr("vault")
                self.assertEqual("**/.obsidian/plugins/*/data.json" in (self.vault / ".gitignore").read_text(), suma)
                subprocess.run(salida.split("historial: ")[1], shell=True, capture_output=True)
                self.assertTrue(self.git("ls-files"))
                self.assertNotIn("plugins/ia", self.git("ls-files"))

    def test_avisa_las_claves_que_ya_estan_en_el_historial(self):
        self.vault.mkdir()
        self.git("init", "-q")
        (self.vault / ".env").write_text("clave")
        self.git("add", "-A")
        self.git("commit", "-qm", "x")
        self.git("rm", "-q", ".env")
        self.git("commit", "-qm", "borrada, pero sigue en el historial")
        self.correr("vault")
        dice = [n for _, n, _ in self.s.vault()]
        aviso = next(k for k, n in enumerate(dice) if "historial" in n and ".env" in n)
        self.assertLess(aviso, dice.index("copia del vault en GitHub"))

    def test_las_claves_de_una_rama_mergeada_y_las_de_afuera_del_vault(self):
        notas = self.casa / "notas"
        for afuera in (False, True):
            with self.subTest(afuera=afuera):
                if afuera:
                    shutil.rmtree(self.vault)
                    (notas / "vault").mkdir(parents=True)
                    subprocess.run(["git", "init", "-q", str(notas)], check=True)
                    self.vault.symlink_to(notas / "vault")
                self.correr("vault")
                raiz = notas if afuera else self.vault
                def git(*a):
                    subprocess.run(["git", "-C", str(raiz), *a], check=True, capture_output=True)
                git("add", "-A")
                git("commit", "-qm", "base", "--allow-empty")
                git("remote", "add", "origin", "https://github.com/ana/second-brain.git")
                git("update-ref", "refs/remotes/origin/main", "HEAD")
                git("checkout", "-qb", "rama")
                (raiz / "Gestión").mkdir()
                (raiz / "Gestión/.env").write_text("clave")
                git("add", "-f", "Gestión/.env")
                git("commit", "-qm", "x")
                git("rm", "-q", "Gestión/.env")
                git("commit", "-qm", "afuera")
                git("checkout", "-q", "-")
                git("merge", "-q", "--no-ff", "-m", "rama", "rama")
                git("branch", "-D", "rama")
                antes = self.s.correr
                with mock.patch.object(self.s, "correr", lambda *c, **k: (True, "PRIVATE") if c[:3] == ("gh", "repo", "view") else antes(*c, **k)):
                    dice = list(self.s.vault())
                self.assertFalse([c for _, _, c in dice if "push" in c])
                self.assertTrue([n for m, n, _ in dice if m == self.s.NO and "Gestión/.env" in n])
                git("update-ref", "refs/remotes/origin/main", "HEAD")  # y una de un plugin, en el vault
                (self.vault / ".obsidian/plugins/ia").mkdir(parents=True)
                (self.vault / ".obsidian/plugins/ia/data.json").write_text("clave")
                self.git("add", "-f", ".obsidian/plugins/ia/data.json")
                git("commit", "-qm", "x")
                with mock.patch.object(self.s, "correr", lambda *c, **k: (True, "PRIVATE") if c[:3] == ("gh", "repo", "view") else antes(*c, **k)):
                    dice = list(self.s.vault())
                    self.assertFalse([c for _, _, c in dice if "push" in c])
                    self.assertTrue([n for m, n, _ in dice if m == self.s.NO and "ia/data.json" in n])
                    git("update-ref", "refs/remotes/origin/main", "HEAD")  # ya subida: el commit que la saca se puede subir
                    self.git("rm", "-q", "--cached", ".obsidian/plugins/ia/data.json")
                    git("commit", "-qm", "afuera")
                    self.assertTrue([c for _, _, c in self.s.vault() if "push" in c])

    def test_una_clave_en_otra_carpeta(self):
        honda = self.vault / "Archive/vieja/.obsidian/plugins/ia/data.json"
        for previo in (False, True):  # por entrar, o ya en git
            with self.subTest(previo=previo):
                shutil.rmtree(self.vault, ignore_errors=True)
                honda.parent.mkdir(parents=True)
                (self.vault / ".gitignore").write_text("/.env\n.obsidian/plugins/*/data.json\n")
                (self.vault / "_meta").mkdir()
                (self.vault / "_meta/taxonomy.md").write_text("x")
                honda.write_text("{}" if previo else "")
                self.git("init", "-q")
                self.git("add", "-A" if previo else ".gitignore")
                self.git("commit", "-qm", "x")
                honda.write_text("clave")
                (self.vault / "Projects/x").mkdir(parents=True)
                (self.vault / "Projects/x/.env").write_text("clave")
                dice = lambda: [c for _, n, c in self.s.vault() if "por entrar" in n or "ya está en git" in n]
                primero = dice()[0]
                self.assertFalse([c for _, _, c in self.s.vault() if "add -A" in c])
                self.assertEqual(len(dice()), 1 + previo)  # lo que está por entrar, con un solo aviso
                if previo:
                    subprocess.run(primero.split("clave: ")[1].split(" && ")[0], shell=True, capture_output=True)
                self.correr("vault")
                self.git("add", "-A", ".")
                self.assertNotIn("data.json", self.git("ls-files"))
                self.assertNotIn("Projects/x/.env", self.git("ls-files"))
                self.git("commit", "-qm", "x")
                self.assertFalse(dice())

    def test_un_env_de_ejemplo_no_es_una_clave(self):
        self.correr("vault")
        self.git("init", "-q")
        (self.vault / "web").mkdir()
        (self.vault / "web/.env.example").write_text("CLAVE=")
        self.git("add", "-A", "-f")
        self.git("commit", "-qm", "x")
        self.assertFalse([n for _, n, _ in self.s.vault() if "claves" in n])

    def test_un_historial_que_no_se_pudo_revisar_se_dice(self):
        self.correr("vault")
        antes = self.s.correr
        with mock.patch.object(self.s, "correr", lambda *c, **k: (False, "") if "--full-history" in c else antes(*c, **k)):
            self.assertTrue([n for m, n, _ in self.s.vault() if m == self.s.INFO and "no pude revisar" in n])

    def test_una_clave_que_cambia_en_un_archivo_que_ya_estaba_en_git(self):
        for afuera in (False, True):  # también en una carpeta de otro repo
            with self.subTest(afuera=afuera):
                if afuera:
                    shutil.rmtree(self.vault)
                    (self.casa / "notas/vault").mkdir(parents=True)
                    self.vault.symlink_to(self.casa / "notas/vault")
                    subprocess.run(["git", "init", "-q", str(self.casa / "notas")], check=True)
                else:
                    self.vault.mkdir()
                    self.git("init", "-q")
                (self.vault / "Gestión").mkdir()
                (self.vault / "Gestión/.env").write_text("vieja")
                self.git("add", "-A")
                self.git("commit", "-qm", "x")
                self.correr("vault")
                dice = lambda: [c for m, n, c in self.s.vault() if m == self.s.INFO and "ya está en git: Gestión/.env" in n]
                self.assertFalse(dice())
                (self.vault / "Gestión/.env").write_text("a medias")
                self.git("add", "-A", "-f")
                (self.vault / "Gestión/.env").write_text("nueva")
                subprocess.run(dice()[0].split("clave: ")[1].split(" && ")[0], shell=True, capture_output=True, check=True)
                self.assertFalse(dice())
                self.git("add", "-A")
                self.git("commit", "-qm", "y")
                self.assertEqual((self.vault / "Gestión/.env").read_text(), "nueva")
                self.assertNotIn(".env", self.git("ls-files"))

    def test_en_uno_nuevo_no_avisa_claves(self):
        self.correr("vault")
        self.assertFalse([n for _, n, _ in self.s.vault() if "claves" in n])

    def test_una_copia_que_no_se_puede_mirar_no_es_un_si(self):
        self.correr("vault")
        self.git("remote", "add", "origin", "x")
        antes, pedidos = self.s.correr, []
        self.s.correr = lambda *c, **k: (pedidos.append(c[3]), (True, "PRIVATE"))[1] if c[:3] == ("gh", "repo", "view") else antes(*c, **k)
        for url, marca in (("git@gitlab.com:ana/x.git", self.s.INFO), ("https://GitHub.com/ana/x", self.s.SI), ("git@github-personal:ana/x.git", self.s.SI)):
            self.git("remote", "set-url", "origin", url)
            dice = list(self.s.vault())
            self.assertEqual([m for m, n, _ in dice if n.startswith("copia")], [marca], url)
            self.assertEqual(any("push" in c for _, _, c in dice), marca == self.s.SI, url)
        self.assertEqual(pedidos, ["ana/x"] * 2)

    def test_no_propone_subir_claves_ni_guardar_en_un_repo_publico(self):
        self.correr("vault")
        self.git("remote", "add", "origin", "https://github.com/ana/second-brain.git")
        antes, ve = self.s.correr, "PRIVATE"
        self.s.correr = lambda *c, **k: (True, ve) if c[:3] == ("gh", "repo", "view") else antes(*c, **k)
        self.assertTrue([c for _, _, c in self.s.vault() if "push" in c])
        (self.vault / ".env").write_text("clave")
        self.git("add", "-f", ".env")
        self.git("commit", "-qm", "x")
        dice = list(self.s.vault())
        self.assertFalse([c for _, _, c in dice if "push" in c])
        self.assertTrue([n for m, n, _ in dice if m == self.s.NO and "sin subir" in n and ".env" in n])
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")  # ya estaba subida: lo que sigue no la lleva
        (self.vault / "Notes/a.md").write_text("x")
        self.assertTrue([c for _, _, c in self.s.vault() if " commit " in c])
        self.git("add", "Notes/a.md")
        self.git("commit", "-qm", "x")
        self.assertTrue([c for _, _, c in self.s.vault() if "push" in c])
        (self.vault / "Notes/a.md").write_text("y")
        ve = "PUBLIC"
        self.assertFalse([c for _, _, c in self.s.vault() if " commit " in c or "push" in c])

    def test_otro_repo_adentro_del_vault(self):
        self.correr("vault")
        subprocess.run(["git", "init", "-q", str(self.vault / "Projects/tesis")], check=True)
        self.assertTrue([n for m, n, _ in self.s.vault() if m == self.s.INFO and n.endswith(": tesis")])

    def test_avisa_lo_que_no_esta_guardado_y_lo_que_no_se_subio(self):
        remoto = self.casa / "copia.git"
        subprocess.run(["git", "init", "-q", "--bare", str(remoto)], check=True)
        self.correr("vault")
        falta = lambda: [(n, como) for m, n, como in self.s.vault() if m == self.s.NO]
        self.assertEqual(falta(), [])
        (self.vault / "People/Ana.md").write_text("x")
        self.git("remote", "add", "origin", str(remoto))
        nombres = []
        while falta() and len(nombres) < 5:  # cada comando que propone alcanza para resolver lo suyo
            nombre, como = falta()[0]
            nombres.append(nombre)
            subprocess.run(como, shell=True, capture_output=True)
        self.assertEqual(nombres, ["guardar en git lo nuevo del vault (1)", "subir a la copia los últimos commits del vault"])
        self.assertIn("People/Ana.md", subprocess.run(["git", "-C", str(remoto), "ls-tree", "-r", "--name-only", "main"], capture_output=True, text=True).stdout)

    @unittest.skipUnless(sys.platform == "darwin", "launchd")
    def test_la_limpieza_que_apunta_a_otra_carpeta(self):
        plists = self.casa / "Library/LaunchAgents"
        plists.mkdir(parents=True)
        for ruta, marca in ((REPO / "scripts/limpieza-semanal.sh", self.s.SI), ("/ruta/vieja/scripts/limpieza-semanal.sh", self.s.NO)):
            (plists / "com.x.limpieza-semanal.plist").write_bytes(plistlib.dumps({"ProgramArguments": ["/bin/bash", str(ruta)]}))
            self.assertEqual([m for m, n, _ in self.s.planner() if "limpieza" in n], [marca])


class Agente(Base):
    def setUp(self):
        super().setUp()
        self.correr("vault")
        self.ajustes = self.claude / "settings.json"

    def test_sin_vault_no_conecta_nada(self):
        (self.vault / "_meta/taxonomy.md").unlink()
        self.assertIn("Primero el vault", self.correr("agente"))
        self.assertEqual(self.codigo, 1)
        self.assertFalse(self.claude.exists())

    def test_conecta_las_cinco_cosas(self):
        self.correr("agente")
        self.assertEqual((self.claude / "skills/entrada").resolve(), REPO / ".claude/skills/entrada")
        self.assertEqual(self.mcp[0][-1], str(self.vault))
        self.assertIn(str(REPO), (self.claude / "CLAUDE.md").read_text())
        self.assertEqual({m for m, *_ in self.s.agente()}, {self.s.SI})

    def test_dos_veces_no_duplica(self):
        self.correr("agente")
        antes = self.foto()
        self.correr("agente")
        self.assertEqual(self.foto(), antes)
        self.assertEqual(len(self.mcp), 1)

    def test_conserva_lo_que_habia_y_deja_copia(self):
        self.claude.mkdir()
        viejo = {"model": "opus", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "afplay x"}]}]}}
        self.ajustes.write_text(json.dumps(viejo))
        (self.claude / "CLAUDE.md").write_text("# Lo mío\n")
        self.correr("agente")
        nuevo = json.loads(self.ajustes.read_text())
        self.assertEqual(nuevo["model"], "opus")
        self.assertEqual(nuevo["hooks"]["Stop"][0], viejo["hooks"]["Stop"][0])
        self.assertEqual(len(nuevo["hooks"]["Stop"]), 2)
        self.assertEqual([json.loads(p.read_text()) for p in self.claude.glob("settings.json.*.bak")], [viejo])
        self.assertEqual([p.read_text() for p in self.claude.glob("CLAUDE.md.*.bak")], ["# Lo mío\n"])
        self.assertTrue((self.claude / "CLAUDE.md").read_text().startswith("# Lo mío\n"))

    def test_si_el_repo_se_movio_lo_arregla(self):
        self.correr("agente")
        md, viejo = self.claude / "CLAUDE.md", "/ruta/vieja/repo"
        md.write_text(md.read_text().replace(str(REPO), viejo).replace("- `workflow.md`", "- `mia.md`: la mía.\n- `workflow.md`") + f"\nafuera {viejo}\n")
        self.ajustes.write_text(self.ajustes.read_text().replace(str(REPO), viejo))
        for enlace, destino in ((self.claude / "skills/entrada", f"{viejo}/.claude/skills/entrada"), (self.vault / "life-planner", viejo)):
            enlace.unlink()
            enlace.symlink_to(destino)
        self.assertEqual([m for m, *_ in self.s.agente()].count(self.s.NO), 3)  # skills, hook y CLAUDE.md
        self.assertIn(self.s.NO, [m for m, n, _ in self.s.vault() if "planner" in n])
        self.correr("vault")
        self.correr("agente")
        self.assertEqual({m for m, *_ in self.s.agente()}, {self.s.SI})
        self.assertEqual((self.vault / "life-planner").resolve(), REPO)
        self.assertEqual(len(json.loads(self.ajustes.read_text())["hooks"]["Stop"]), 1)
        self.assertIn("- `mia.md`: la mía.", md.read_text())
        self.assertIn(f"afuera {viejo}", md.read_text())  # fuera de la sección no toca nada

    def test_un_claude_md_que_nombra_otra_cosa_recibe_la_seccion(self):
        self.claude.mkdir()
        (self.claude / "CLAUDE.md").write_text("Repo: ~/code/second-brain-system\n")
        self.correr("agente")
        self.assertIn(self.s.MARCA, (self.claude / "CLAUDE.md").read_text())

    def test_un_settings_roto_no_se_toca(self):
        self.claude.mkdir()
        self.ajustes.write_text("{ esto no es json")
        self.correr("agente")
        self.assertEqual(self.codigo, 1)
        self.assertEqual(self.ajustes.read_text(), "{ esto no es json")

    def test_un_settings_con_formas_raras(self):
        self.claude.mkdir()
        for hooks, sirve in ((None, True), ([], True), ({"Stop": None}, True), ({"Stop": [None, {"hooks": [{"command": None}, {"command": "[ -f 'x ] || exit 0; exec python3 x"}]}]}, True),
                             ({"Stop": 5}, False), ({"Stop": {"a": 1}}, False), ("x", False)):
            with self.subTest(hooks):
                texto = json.dumps({"hooks": hooks})
                self.ajustes.write_text(texto)
                self.correr()  # mirar tampoco se cae
                self.correr("agente")
                self.assertEqual(self.codigo, 0 if sirve else 1)
                self.assertTrue((self.claude / "CLAUDE.md").exists())  # lo demás sigue
                if sirve:
                    self.assertEqual({m for m, *_ in self.s.agente()}, {self.s.SI})
                else:  # las reglas del mail van igual
                    self.assertEqual(json.loads(self.ajustes.read_text()), {"hooks": hooks, "permissions": {"deny": list(self.s.MAIL)}})
                    self.ajustes.write_text(texto)
                    self.correr("agente", "--sin", "mail")
                    self.assertEqual((self.codigo, self.ajustes.read_text()), (1, texto))

    def test_conserva_los_permisos_y_respeta_el_de_solo_lectura(self):
        self.claude.mkdir()
        self.ajustes.write_text("{}")
        for permisos in (0o600, 0o640):
            self.ajustes.write_text("{}")
            self.ajustes.chmod(permisos)
            self.correr("agente")
            self.assertEqual(stat.S_IMODE(self.ajustes.stat().st_mode), permisos)
        self.assertEqual(stat.S_IMODE((self.claude / "CLAUDE.md").stat().st_mode), 0o644)
        for archivo, texto in ((self.ajustes, "{}"), (self.claude / "CLAUDE.md", "lo mío")):
            archivo.write_text(texto)
            archivo.chmod(0o444)
            self.assertIn("sólo lectura", self.correr("agente"))
            self.assertEqual((self.codigo, archivo.read_text()), (1, texto))

    def test_nadie_mas_lee_las_claves_mientras_escribe(self):
        self.claude.mkdir()
        self.ajustes.write_text("{}")
        self.ajustes.chmod(0o600)
        vistos, de_verdad = [], Path.chmod
        def chmod(tmp, permisos, **k):  # ya está escrito y todavía no tomó los permisos del original
            vistos.append((tmp.name, stat.S_IMODE(tmp.stat().st_mode), self.ajustes.read_text()))
            return de_verdad(tmp, permisos, **k)
        with mock.patch.object(Path, "chmod", chmod):
            self.correr("agente", "--sin", "claude-md")
        self.assertEqual([(n[:14], *v) for n, *v in vistos], [("settings.json.", 0o600, "{}")])  # hasta el último paso, el viejo está entero

    def test_con_dos_copias_del_repo_no_avisa_doble(self):
        otra = self.casa / "otra copia"
        (otra / "scripts").mkdir(parents=True)
        (otra / "scripts/vault-al-dia.py").write_text("")
        (otra / "state").mkdir()
        self.correr("agente")
        md, ajustes = self.claude / "CLAUDE.md", json.loads(self.ajustes.read_text())
        md.write_text(md.read_text().replace(str(REPO), str(otra)))
        ajustes["hooks"]["Stop"][0]["hooks"][0]["command"] = f"exec python3 {shlex.quote(str(otra / 'scripts/vault-al-dia.py'))} hook"
        self.ajustes.write_text(json.dumps(ajustes))
        antes = self.foto()
        self.correr("agente")
        self.assertEqual(self.foto(), antes)

    def test_una_ruta_con_virgulilla_no_se_toca(self):
        self.correr("agente")
        md = self.claude / "CLAUDE.md"
        (self.casa / "repo").symlink_to(REPO)
        md.write_text(md.read_text().replace(str(REPO), "~/repo"))
        antes = md.read_text()
        self.correr("agente")
        self.assertEqual(md.read_text(), antes)

    def test_un_enlace_roto_ajeno_en_skills_no_se_toca(self):
        (self.claude / "skills").mkdir(parents=True)
        (self.claude / "skills/entrada").symlink_to("/disco/externo/mi-entrada")
        self.assertIn("no la toco", self.correr("agente"))
        self.assertEqual(os.readlink(self.claude / "skills/entrada"), "/disco/externo/mi-entrada")

    def test_si_no_puede_escribir_claude_md_queda_el_viejo(self):
        self.claude.mkdir()
        (self.claude / "CLAUDE.md").write_text("# Lo mío\n")
        with mock.patch.object(self.s.tempfile, "mkstemp", side_effect=OSError("lleno")):
            self.assertIn("claude-md: no pude", self.correr("agente"))
        self.assertEqual(self.codigo, 1)
        self.assertEqual((self.claude / "CLAUDE.md").read_text(), "# Lo mío\n")

    def test_claude_md_conserva_sus_saltos_y_otra_codificacion_no_se_toca(self):
        self.claude.mkdir()
        md = self.claude / "CLAUDE.md"
        md.write_bytes(b"uno\r\ndos\r\n")
        self.correr("agente")
        self.assertTrue(md.read_bytes().startswith(b"uno\r\ndos\r\n"))
        self.assertNotRegex(md.read_bytes(), rb"[^\r]\n")
        md.write_bytes("año".encode("latin-1"))
        self.assertIn("UTF-8", self.correr("agente"))
        self.assertEqual(md.read_bytes(), "año".encode("latin-1"))

    def test_otra_carpeta_de_configuracion(self):
        otra = self.casa / "claude-trabajo"
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(otra)}):
            r = subprocess.run([sys.executable, str(REPO / "scripts/setup.py"), "agente", "--sin", "mcp"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((otra / "settings.json").exists() and (otra / "skills/entrada").exists())
        self.assertFalse(self.claude.exists())

    def test_reconoce_el_mcp_con_otro_nombre(self):
        (self.casa / ".claude.json").write_text(json.dumps({"mcpServers": {"notas": {"args": ["x", f"{self.vault}/"]}}}))
        self.correr("agente")
        self.assertEqual(self.mcp, [])

    def test_un_settings_enlazado_sigue_enlazado(self):
        self.claude.mkdir()
        real = self.casa / "dotfiles.json"
        real.write_text("{}")
        self.ajustes.symlink_to(real)
        self.correr("agente")
        self.assertTrue(self.ajustes.is_symlink())
        self.assertIn("Stop", json.loads(real.read_text())["hooks"])

    def test_un_settings_que_no_se_puede_escribir_como_esta(self):
        self.claude.mkdir()
        self.ajustes.write_text('{"a": "\\ud83d", "disableAllHooks": true}')
        self.correr("agente")
        self.assertEqual(self.codigo, 0)
        d = json.loads(self.ajustes.read_text())
        self.assertEqual((d["a"], "Stop" in d["hooks"]), ("\ud83d", True))
        self.assertIn("los hooks están apagados", [n for m, n, _ in self.s.agente() if m == self.s.NO])
        self.ajustes.unlink()
        self.ajustes.symlink_to(self.ajustes)
        self.correr("agente", "--sin", "skills")
        self.assertEqual(self.codigo, 1)
        self.assertTrue(self.ajustes.is_symlink())

    def test_no_pisa_una_skill_del_mismo_nombre(self):
        otra = self.claude / "skills/entrada"
        otra.mkdir(parents=True)
        (otra / "SKILL.md").write_text("la mía")
        self.assertIn("no la toco", self.correr("agente"))
        self.assertEqual((otra / "SKILL.md").read_text(), "la mía")
        self.assertEqual([(m, n) for m, n, _ in self.s.agente() if "skills" in n], [(self.s.INFO, "skills que no son las de este repo: entrada")])

    def test_reconoce_un_hook_llamado_por_un_enlace(self):
        self.claude.mkdir()
        enlace = self.casa / "guarda.py"
        enlace.symlink_to(REPO / "scripts/vault-al-dia.py")
        q = shlex.quote(str(enlace))
        self.ajustes.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [{"command": f"[ -f {q} ] || exit 0; exec python3 {q} hook"}]}]}}))
        self.correr("agente")
        self.assertEqual(len(json.loads(self.ajustes.read_text())["hooks"]["Stop"]), 1)

    def test_el_conector_de_gmail_no_manda_ni_borra(self):
        # las 30 que publica gmailmcp.googleapis.com y las 3 que se ven recién con una cuenta (1/1/2027): delete_* y download_*.
        # La segunda cuenta llega con unas letras atrás.
        quedan = ("create_draft list_drafts get_draft get_thread get_message search_threads unlabel_thread "
                  "list_labels update_message_labels unlabel_message create_label list_filters download_gmail_attachment").split()
        salen = ("send_message reply forward trash_thread untrash_thread mark_thread_spam unmark_thread_spam trash_message "
                 "untrash_message mark_message_spam unmark_message_spam create_filter "
                 "apply_sensitive_thread_label apply_sensitive_message_label label_thread label_message update_label update_draft "
                 "delete_draft delete_label").split()
        self.correr("agente")
        reglas = json.loads(self.ajustes.read_text())["permissions"]["deny"]
        for cuenta in ("claude_ai_Gmail", "claude_ai_Gmail_1a2b3c4d"):
            sale = {x for x in quedan + salen if any(fnmatch.fnmatchcase(f"mcp__{cuenta}__{x}", r) for r in reglas)}
            self.assertEqual(sale, set(salen))
        self.assertFalse([x for x in ("mcp__claude_ai_Google_Calendar__create_event", "mcp__otro__send_message", "SendMessage")
                          if any(fnmatch.fnmatchcase(x, r) for r in reglas)])

    def test_las_reglas_del_mail_se_suman_a_las_que_habia(self):
        self.claude.mkdir()
        for permisos, antes in (({"allow": ["Read"], "deny": ["Read(./.env)", self.s.MAIL[0]]}, ["Read(./.env)", self.s.MAIL[0]]),
                                ({"deny": None}, []), (None, []), ([], [])):
            with self.subTest(permisos):
                self.ajustes.write_text(json.dumps({"permissions": permisos}))
                self.assertIn(self.s.NO, [m for m, n, _ in self.s.agente() if "Gmail" in n])
                self.correr("agente", "--sin", "hooks")
                nuevo = json.loads(self.ajustes.read_text())
                self.assertEqual(nuevo["permissions"]["deny"], antes + [r for r in self.s.MAIL if r not in antes])
                self.assertEqual(nuevo["permissions"].get("allow"), (permisos or {}).get("allow"))
                self.assertNotIn("hooks", nuevo)
        for permisos in ("x", {"deny": "Read"}, {"deny": {"a": 1}}):
            with self.subTest(permisos):
                texto = json.dumps({"permissions": permisos})
                self.ajustes.write_text(texto)
                self.correr()  # mirar tampoco se cae
                self.correr("agente")
                self.assertEqual((self.codigo, json.loads(self.ajustes.read_text())["permissions"]), (1, permisos))
                self.ajustes.write_text(texto)
                self.correr("agente", "--sin", "mail")  # y los hooks van igual
                self.assertEqual((self.codigo, sorted(json.loads(self.ajustes.read_text())["hooks"])), (0, ["PostToolUse", "Stop"]))

    def test_un_claude_code_que_ignora_las_reglas(self):
        self.correr("agente")
        for self.version, marca in (("2.1.165 (Claude Code)", self.s.NO), ("2.0.999", self.s.NO), ("2.1.166 (Claude Code)", self.s.SI),
                                    ("2.2.0", self.s.SI), ("10.0.0", self.s.SI), ("", self.s.SI)):
            with self.subTest(self.version):
                self.assertEqual([(m, "claude update" in como) for m, n, como in self.s.agente() if "Gmail" in n], [(marca, True)])

    def test_sin_mail(self):
        self.correr("agente", "--sin", "mail")
        self.assertEqual(list(json.loads(self.ajustes.read_text())), ["hooks"])

    def test_sin(self):
        self.correr("agente", "--sin", "hooks", "--sin", "mail", "--sin", "mcp", "--sin", "claude-md")
        self.assertTrue((self.claude / "skills/entrada").exists())
        self.assertFalse(self.ajustes.exists() or self.mcp or (self.claude / "CLAUDE.md").exists())

    def test_dry_run_no_escribe(self):
        antes = self.foto()
        self.assertIn("+ hook Stop", self.correr("agente", "--dry-run"))
        self.assertEqual(self.foto(), antes)
        self.assertFalse(self.claude.exists() or self.mcp)

    def test_los_hooks_instalados_corren(self):
        self.correr("agente")
        h = json.loads(self.ajustes.read_text())["hooks"]
        parar, editar = h["Stop"][0]["hooks"][0]["command"], h["PostToolUse"][0]["hooks"][0]["command"]
        r = subprocess.run(["sh", "-c", parar], input="{}", capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        for nombre in ("Edit", "Write", "mcp__second-brain__patch_note"):
            self.assertTrue(re.fullmatch(h["PostToolUse"][0]["matcher"], nombre), nombre)
        self.assertFalse(re.fullmatch(h["PostToolUse"][0]["matcher"], "mcp__second-brain__read_note"))
        self.assertTrue(all(g[0]["hooks"][0]["timeout"] for g in h.values()))
        sin_python = subprocess.run(["/bin/sh", "-c", parar], input="{}", capture_output=True, text=True, env={"PATH": "/nada"})
        self.assertEqual(sin_python.returncode, 0)
        regla = self.vault / "Brain/Conventions/workflow.md"
        evento = json.dumps({"tool_input": {"file_path": str(regla)}})
        self.assertEqual(subprocess.run(["sh", "-c", editar], input=evento, capture_output=True, text=True).returncode, 0)
        regla.write_text(regla.read_text() + "- Caso 2026-01-02: algo.\n")
        r = subprocess.run(["sh", "-c", editar], input=evento, capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("trae una fecha", r.stderr)
        (self.vault / "_meta/scripts/check_conventions.py").unlink()  # si se movió, no rompe la sesión
        self.assertEqual(subprocess.run(["sh", "-c", editar], input=evento, capture_output=True, text=True).returncode, 0)


class MacNueva(Base):
    """El instalador de Claude Code lo deja en ~/.local/bin, que todavía no está en el PATH."""

    def setUp(self):
        super().setUp()
        self.programa = self.casa / ".local/bin/claude"
        self.programa.parent.mkdir(parents=True)
        self.programa.write_text("#!/bin/sh\necho anda\n")
        self.programa.chmod(0o755)
        entorno = mock.patch.dict(os.environ, {"PATH": "/usr/bin:/bin", "SHELL": "/bin/zsh"})
        entorno.start()
        self.addCleanup(entorno.stop)

    def linea(self, salida):
        return next(x for x in salida.splitlines() if "Claude Code" in x and "onboarding" not in x)

    def test_lo_que_propone_alcanza(self):
        linea = self.linea(self.correr())
        self.assertIn(self.s.NO, linea)
        self.assertNotIn("install.sh", linea)
        zsh = shutil.which("zsh")
        if not zsh:
            self.skipTest("sin zsh")
        entorno = {**os.environ, "ZDOTDIR": str(self.casa)}
        subprocess.run([zsh, "-fc", linea.split("terminal: ")[1]], env=entorno, check=True)
        otra = subprocess.run([zsh, "-ic", "claude"], env=entorno, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertIn("anda", otra.stdout)

    def test_sin_instalar_propone_instalarlo(self):
        self.programa.unlink()
        self.assertIn("install.sh", self.linea(self.correr()))

    def test_el_perfil_es_el_de_su_shell(self):
        for shell, perfil in (("/bin/zsh", ">> ~/.zshrc"), ("/bin/bash", ">> ~/.bash"), ("/opt/homebrew/bin/fish", "sumá ~/.local/bin")):
            with self.subTest(shell), mock.patch.dict(os.environ, {"SHELL": shell}):
                self.assertIn(perfil, self.linea(self.correr()))

    def test_el_mcp_se_pone_igual(self):
        self.correr("vault")
        self.correr("agente")
        self.assertEqual(self.mcp[0][0], str(self.programa))
        self.assertEqual(self.codigo, 0)


class Estado(Base):
    def test_no_muestra_claves(self):
        (self.casa / ".claude.json").write_text(json.dumps({"mcpServers": {"x": {"args": ["--token", "SECRETO"], "env": {"K": "SECRETO"}}}}))
        self.claude.mkdir()
        (self.claude / "settings.json").write_text(json.dumps({"env": {"CLAVE": "SECRETO"}, "hooks": {"Stop": [{"hooks": [{"command": "x SECRETO"}]}]}}))
        self.assertNotIn("SECRETO", self.correr())
        self.correr("vault")
        self.assertNotIn("SECRETO", self.correr("agente"))

    def test_no_escribe(self):
        antes = self.foto()
        self.correr()
        self.assertFalse((self.casa / ".wacli").exists())
        self.assertEqual({k: v for k, v in self.foto().items() if k in antes}, antes)
        self.assertFalse(self.vault.exists() or self.claude.exists())


class Convenciones(Base):
    def test_cada_tope(self):
        self.correr("vault")
        regla = self.vault / "Brain/Conventions/workflow.md"
        for texto, que in (("- Caso: algo.", "trae un caso"), ('- Porque *"así lo dijo"*.', "trae una cita"), ("- El 2026-01-02.", "trae una fecha"),
                           ("- " + "x" * 1200, "caracteres"), ("- corta\n" * 4000, "bytes")):
            regla.write_text(texto + "\n")
            r = subprocess.run([sys.executable, str(self.vault / "_meta/scripts/check_conventions.py")], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1, que)
            self.assertIn(que, r.stdout)
        regla.write_bytes("- año\n".encode("latin-1"))
        self.assertEqual(subprocess.run([sys.executable, str(self.vault / "_meta/scripts/check_conventions.py")], capture_output=True).returncode, 0)


class Links(Base):
    def test_roto_ambiguo_y_lo_que_no_es_un_link(self):
        self.correr("vault")
        for ruta, texto in {"Notes/a.md": "[[no-existe]] y `[[codigo]]`\n```\n[[bloque]]\n```\n| [[Ana Pérez\\|Ana]] | [[#acá]] |\n<!-- [[un ejemplo]]\n[[otro]] -->",
                            "People/Ana Pérez.md": "[[doble]] [[Notes/a]] [[ana pérez]]", "Notes/doble.md": "", "Meetings/doble.md": "",
                            "Notes/Jose\u0301.md": "", "Notes/z.md": "[[José]] [[Notes/José]]"}.items():
            (self.vault / ruta).write_text(texto)
        (self.vault / "Notes/enlace.md").symlink_to("/no/esta.md")
        r = subprocess.run([sys.executable, str(self.vault / "_meta/scripts/check-links.py")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout.splitlines(), ["Notes/a.md:1 -> [[no-existe]]", "AMBIGUO People/Ana Pérez.md:1 -> [[doble]]", "rotos: 1 | ambiguos: 1"])


if __name__ == "__main__":
    unittest.main()
