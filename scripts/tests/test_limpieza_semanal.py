"""La compuerta con hora fingida, y la corrida entera con claude, drive-sync y osascript falsos."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SCRIPT = AQUI.parent / "limpieza-semanal.sh"
DOMINGO = "2026-12-20 06:01"

CLAUDE_FALSO = r"""#!/bin/bash
echo x >> "$REGISTRO/claude"
printf '%s\n' "$@" > "$REGISTRO/args"
cat > "$REGISTRO/encargo"
[ -f "$REGISTRO/claude-falla" ] && { echo "sin cupo" >&2; exit 1; }
cat "$REGISTRO/respuesta.json"
"""
DRIVE_FALSO = r"""#!/bin/bash
echo "$1" >> "$REGISTRO/drive"
[ -f "$REGISTRO/falla-$1" ] && exit 2
exit 0
"""
OSASCRIPT_FALSO = r"""#!/bin/bash
echo "${@: -2}" >> "$REGISTRO/notificaciones"
"""


def epoch(hora):
    return subprocess.run(["/bin/date", "-j", "-f", "%Y-%m-%d %H:%M:%S", hora + ":00", "+%s"], check=True,
                          env={"TZ": "Europe/Lisbon"}, capture_output=True, text=True).stdout.strip()


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.repo, self.reg, self.cache = self.dir / "repo", self.dir / "reg", self.dir / "cache"
        for p in (self.repo / "scripts", self.repo / "reviews", self.reg, self.cache, self.dir / "codigo/r/.git"):
            p.mkdir(parents=True)
        shutil.copytree(AQUI / "fixtures/state", self.repo / "state")
        shutil.copy(AQUI.parent / "control-tareas.py", self.repo / "scripts")
        # el control, sin red
        real = self.repo / "scripts/control-tareas.py"
        real.write_text(real.read_text().replace("a.sin_gh else Gh()", "True else Gh()"))
        self.zona("Europe/Lisbon")
        self.ejecutable(self.repo / "scripts/drive-sync.sh", DRIVE_FALSO)
        self.claude = self.ejecutable(self.dir / "claude", CLAUDE_FALSO)
        self.osa = self.ejecutable(self.dir / "osascript", OSASCRIPT_FALSO)
        self.responder("## Cerrar\n1. `ms-sano`, sano-vence-hoy, sano-otra, sano-espera, ms-roto, rota-vencida, "
                       "rota-espera, rota-cita, rota-depende, rota-sin-fecha, ms-sin-cierre, sin-repo, "
                       "rota-misma-espera, ms-sin-cierre-decidido")

    def zona(self, nombre):
        (self.repo / "state/config.json").write_text(json.dumps({"limpieza_zona": nombre}))

    def ejecutable(self, ruta, texto):
        ruta.write_text(texto)
        ruta.chmod(0o755)
        return ruta

    def responder(self, texto, **extra):
        (self.reg / "respuesta.json").write_text(json.dumps(dict({"result": texto, "is_error": False}, **extra)))

    def marcar(self, hora):
        (self.cache / "ultima").write_text(epoch(hora) + "\n")

    def marca(self):
        f = self.cache / "ultima"
        return f.read_text().strip() if f.exists() else None

    def correr(self, hora, *args, tz="America/Argentina/Buenos_Aires"):
        env = {"HOME": str(self.dir), "PATH": "/usr/bin:/bin", "TZ": tz, "REGISTRO": str(self.reg),
               "LIMPIEZA_AHORA": hora, "LIMPIEZA_REPO": str(self.repo), "LIMPIEZA_CACHE": str(self.cache),
               "LIMPIEZA_LOG": str(self.dir / "log"), "LIMPIEZA_CLAUDE": str(self.claude),
               "LIMPIEZA_OSASCRIPT": str(self.osa), "LIMPIEZA_CODIGO": str(self.dir / "codigo"),
               "LIMPIEZA_VAULT": str(self.dir / "vault")}
        return subprocess.run(["/bin/bash", str(SCRIPT)] + list(args), env=env, capture_output=True, text=True)

    def lineas(self, nombre):
        f = self.reg / nombre
        return f.read_text().splitlines() if f.exists() else []

    def salida(self, fecha="2026-12-20"):
        return self.repo / ("reviews/limpieza-semanal-%s.md" % fecha)


class Compuerta(Base):
    def decide(self, hora, marca=None, **kw):
        if marca:
            self.marcar(marca)
        p = self.correr(hora, "--dry-run", **kw)
        self.assertEqual(p.returncode, 0, p.stderr)
        return "decisión:         CORRE" in p.stdout

    def test_horas(self):
        vieja, nueva = "2026-12-13 06:05", "2026-12-20 06:05"
        for hora, marca, corre in [
            ("2026-12-19 12:00", vieja, False),   # sábado
            ("2026-12-20 05:59", vieja, False),
            ("2026-12-20 06:00", vieja, True),
            ("2026-12-20 06:01", vieja, True),
            ("2026-12-21 09:00", vieja, True),    # lunes: la Mac dormía el domingo
            ("2026-12-21 09:00", nueva, False),
            ("2026-12-26 23:00", vieja, True),    # sábado siguiente, todavía sin correr
            ("2027-03-28 05:59", "2027-03-21 06:05", False),  # domingo del cambio de hora
            ("2027-03-28 06:01", "2027-03-21 06:05", True),
            ("2027-07-04 06:01", "2027-06-27 06:05", True),   # horario de verano
        ]:
            for tz in ("Europe/Lisbon", "America/Argentina/Buenos_Aires", "Asia/Tokyo"):
                with self.subTest(hora=hora, marca=marca, tz=tz):
                    self.assertEqual(self.decide(hora, marca, tz=tz), corre)

    def test_sin_marca(self):
        self.assertFalse(self.decide("2026-12-16 10:00"))  # recién instalada un miércoles
        self.assertTrue(self.decide("2026-12-20 06:01"))

    def test_zona(self):
        for config in (None, "{}", "{"):  # sin config, sin la clave y rota: Buenos Aires
            with self.subTest(config=config):
                (self.repo / "state/config.json").unlink(missing_ok=True)
                if config:
                    (self.repo / "state/config.json").write_text(config)
                self.assertIn("-03", self.correr(DOMINGO, "--dry-run").stdout)
        self.zona("Asia/Tokyo")
        self.assertIn("JST", self.correr(DOMINGO, "--dry-run").stdout)
    def test_dry_run_no_toca_nada(self):
        self.decide(DOMINGO)
        self.assertIsNone(self.marca())
        self.assertFalse((self.dir / "log").exists())
        self.assertEqual(self.lineas("drive"), [])

    def test_hora_fingida_no_corre_de_verdad(self):
        # la marca futura es la red: sin la guarda, esto iría contra el repo real
        self.marcar("2027-12-20 06:05")
        p = subprocess.run(["/bin/bash", str(SCRIPT)], capture_output=True, text=True,
                           env={"HOME": str(self.dir), "LIMPIEZA_AHORA": DOMINGO,
                                "LIMPIEZA_CACHE": str(self.cache), "LIMPIEZA_LOG": str(self.dir / "log")})
        self.assertEqual(p.returncode, 64)


class Corrida(Base):
    def test_sale_bien(self):
        p = self.correr(DOMINGO)
        self.assertEqual(p.returncode, 0, (self.dir / "log").read_text())
        texto = self.salida().read_text()
        self.assertIn("\nestado: pendiente\n", texto)
        self.assertNotIn("sin veredicto", texto)
        self.assertEqual(self.lineas("drive"), ["pull", "push"])
        self.assertEqual(self.marca(), epoch(DOMINGO))
        self.assertIn("lista", self.lineas("notificaciones")[0])
        encargo = (self.reg / "encargo").read_text()
        self.assertIn("rota-vencida venció", encargo)
        self.assertIn("Repos: `%s/codigo/<repo>`. Vault: `%s/vault`." % (self.dir, self.dir), encargo)
        self.assertNotIn("ms-pausado", encargo)
        self.assertRegex(encargo, r"ms-sin-cierre \(.*NO TIENE")
        self.assertRegex(encargo, r"ms-sin-cierre-decidido \(.*sin cierre por decisión del usuario")
        self.assertFalse((self.cache / "lock").exists())
        # la hora siguiente ya no corre
        self.correr("2026-12-20 07:05")
        self.assertEqual(len(self.lineas("claude")), 1)

    def test_permisos_de_solo_lectura(self):
        self.correr(DOMINGO)
        args = self.lineas("args")
        self.assertIn("--restricted", args)
        self.assertIn("dontAsk", args)
        self.assertEqual(args[args.index("--tools") + 1], "Read,Grep,Glob,Bash")
        self.assertIn("Bash(git -C %s/codigo/r log *)" % self.dir, args)
        self.assertFalse([a for a in args if "dangerously" in a or "git -C *" in a or a in ("Bash", "Edit", "Write")])

    def test_falta_un_veredicto_se_avisa(self):
        self.responder("Hola.\n## Cerrar\n1. sano-otra")
        self.correr(DOMINGO)
        texto = self.salida().read_text()
        self.assertIn("rota-cita", texto.split("## Cerrar")[0])
        self.assertNotIn("Hola", texto)

    def test_claude_falla(self):
        (self.reg / "claude-falla").touch()
        for hora in ("06:05", "07:05", "08:05", "09:05"):
            self.correr("2026-12-20 " + hora)
        self.assertEqual(len(self.lineas("claude")), 3)  # el tope
        self.assertIsNone(self.marca())
        self.assertFalse(self.salida().exists())
        self.assertEqual(len(self.lineas("notificaciones")), 3)
        self.assertIn("sin cupo", (self.dir / "log").read_text())
        (self.reg / "claude-falla").unlink()
        self.correr("2026-12-27 06:05")  # ciclo nuevo: vuelve a intentar
        self.assertTrue(self.salida("2026-12-27").exists())

    def test_respuesta_invalida_no_es_exito(self):
        for extra in ({"texto": "No pude."}, {"texto": "## Cerrar\n1. x", "is_error": True}):
            with self.subTest(extra):
                self.responder(extra.pop("texto"), **extra)
                self.assertEqual(self.correr(DOMINGO).returncode, 1)
                self.assertFalse(self.salida().exists())
                self.assertIsNone(self.marca())

    def test_pull_falla(self):
        (self.reg / "falla-pull").touch()
        self.assertEqual(self.correr(DOMINGO).returncode, 1)
        self.assertEqual(self.lineas("claude"), [])
        self.assertIsNone(self.marca())

    def test_push_falla_y_reintenta_sin_claude(self):
        (self.reg / "falla-push").touch()
        self.assertEqual(self.correr(DOMINGO).returncode, 1)
        self.assertIsNone(self.marca())
        (self.reg / "falla-push").unlink()
        self.assertEqual(self.correr("2026-12-20 07:05").returncode, 0)
        self.assertEqual(len(self.lineas("claude")), 1)
        self.assertEqual(self.marca(), epoch("2026-12-20 07:05"))

    def test_recien_instalada_siembra_la_marca(self):
        self.correr("2026-12-16 10:05")
        self.assertEqual(self.lineas("claude"), [])
        self.assertEqual(self.marca(), epoch("2026-12-16 10:05"))
        self.correr(DOMINGO)
        self.assertEqual(len(self.lineas("claude")), 1)

    def test_lock(self):
        (self.cache / "lock").mkdir()
        otra = subprocess.Popen(["limpieza-semanal", "30"], executable="/bin/sleep")
        self.addCleanup(otra.wait)
        self.addCleanup(otra.kill)
        (self.cache / "lock/pid").write_text(str(otra.pid))
        self.assertEqual(self.correr(DOMINGO).returncode, 0)
        self.assertEqual(self.lineas("claude"), [])
        (self.cache / "lock/pid").write_text(str(os.getpid()))  # vivo, pero no es la limpieza
        self.correr(DOMINGO)
        self.assertEqual(len(self.lineas("claude")), 1)


if __name__ == "__main__":
    unittest.main()
