"""python3 -m unittest discover -s scripts/tests"""

import contextlib
import importlib.util
import io
import json
import os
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
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.casa = Path(tmp.name).resolve()
        (self.casa / ".gitconfig").write_text("[user]\n\tname = Ana\n\temail = ana@example.com\n[commit]\n\tgpgsign = false\n")
        entorno = mock.patch.dict(os.environ, {"HOME": str(self.casa), "GIT_CONFIG_GLOBAL": str(self.casa / ".gitconfig")})
        entorno.start()
        self.addCleanup(entorno.stop)
        spec = importlib.util.spec_from_file_location("setup_sbs", REPO / "scripts/setup.py")
        self.s = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.s)
        self.vault, self.claude = self.casa / "second-brain", self.casa / ".claude"
        self.mcp = []
        de_verdad = self.s.correr

        def correr(*cmd, **k):  # `claude mcp add` no se corre: se anota
            if cmd[:3] == ("claude", "mcp", "add"):
                self.mcp.append(cmd)
                (self.casa / ".claude.json").write_text(json.dumps({"mcpServers": {"second-brain": {"args": []}}}))
                return True, ""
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

    def test_sin_identidad_de_git_lo_dice(self):
        (self.casa / ".gitconfig").write_text("[user]\n\tuseConfigOnly = true\n")
        self.assertIn("user.name", self.correr("vault"))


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

    def test_conecta_las_cuatro_cosas(self):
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
        self.assertEqual([json.loads(p.read_text()) for p in self.claude.glob("*.bak")], [viejo])
        self.assertTrue((self.claude / "CLAUDE.md").read_text().startswith("# Lo mío\n"))

    def test_un_settings_roto_no_se_toca(self):
        self.claude.mkdir()
        self.ajustes.write_text("{ esto no es json")
        self.correr("agente")
        self.assertEqual(self.codigo, 1)
        self.assertEqual(self.ajustes.read_text(), "{ esto no es json")

    def test_un_settings_enlazado_sigue_enlazado(self):
        self.claude.mkdir()
        real = self.casa / "dotfiles.json"
        real.write_text("{}")
        self.ajustes.symlink_to(real)
        self.correr("agente")
        self.assertTrue(self.ajustes.is_symlink())
        self.assertIn("Stop", json.loads(real.read_text())["hooks"])

    def test_no_pisa_una_skill_del_mismo_nombre(self):
        otra = self.claude / "skills/entrada"
        otra.mkdir(parents=True)
        (otra / "SKILL.md").write_text("la mía")
        self.assertIn("no la toco", self.correr("agente"))
        self.assertEqual((otra / "SKILL.md").read_text(), "la mía")

    def test_reconoce_un_hook_llamado_por_un_enlace(self):
        self.claude.mkdir()
        enlace = self.casa / "guarda.py"
        enlace.symlink_to(REPO / "scripts/vault-al-dia.py")
        self.ajustes.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [{"command": f"[ -f '{enlace}' ] || exit 0; exec python3 '{enlace}' hook"}]}]}}))
        self.correr("agente")
        self.assertEqual(len(json.loads(self.ajustes.read_text())["hooks"]["Stop"]), 1)

    def test_sin(self):
        self.correr("agente", "--sin", "hooks", "--sin", "mcp", "--sin", "claude-md")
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
        regla = self.vault / "Brain/Conventions/workflow.md"
        evento = json.dumps({"tool_input": {"file_path": str(regla)}})
        self.assertEqual(subprocess.run(["sh", "-c", editar], input=evento, capture_output=True, text=True).returncode, 0)
        regla.write_text(regla.read_text() + "- Caso 2026-01-02: algo.\n")
        r = subprocess.run(["sh", "-c", editar], input=evento, capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertIn("trae una fecha", r.stderr)
        (self.vault / "_meta/scripts/check_conventions.py").unlink()  # si se movió, no rompe la sesión
        self.assertEqual(subprocess.run(["sh", "-c", editar], input=evento, capture_output=True, text=True).returncode, 0)


class Estado(Base):
    def test_no_muestra_claves(self):
        (self.casa / ".claude.json").write_text(json.dumps({"mcpServers": {"x": {"args": ["--token", "SECRETO"], "env": {"K": "SECRETO"}}}}))
        self.assertNotIn("SECRETO", self.correr())

    def test_no_escribe(self):
        antes = self.foto()
        self.correr()
        self.assertEqual({k: v for k, v in self.foto().items() if k in antes}, antes)
        self.assertFalse(self.vault.exists() or self.claude.exists())


class Links(Base):
    def test_roto_ambiguo_y_lo_que_no_es_un_link(self):
        self.correr("vault")
        for ruta, texto in {"Notes/a.md": "[[no-existe]] y `[[codigo]]`\n```\n[[bloque]]\n```\n| [[Ana Pérez\\|Ana]] | [[#acá]] |",
                            "People/Ana Pérez.md": "[[doble]] [[Notes/a]] [[ana pérez]]", "Notes/doble.md": "", "Meetings/doble.md": ""}.items():
            (self.vault / ruta).write_text(texto)
        r = subprocess.run([sys.executable, str(self.vault / "_meta/scripts/check-links.py")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout.splitlines(), ["Notes/a.md:1 -> [[no-existe]]", "AMBIGUO People/Ana Pérez.md:1 -> [[doble]]", "rotos: 1 | ambiguos: 1"])


if __name__ == "__main__":
    unittest.main()
