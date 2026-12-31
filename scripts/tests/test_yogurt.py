#!/usr/bin/env python3
"""Tests de yogurt.py con una base chica armada acá. No toca los datos reales de Yogurt."""
import array, os, shutil, sqlite3, subprocess, sys, tempfile, unittest, wave
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parents[2] / "input"
T0 = int(datetime(2026, 12, 21, 12, 58).timestamp() * 1000)


class Yogurt(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); d = Path(self.tmp.name)
        self.db = d / "yogurt.db"; self.cap = d / "cap"; self.cap.mkdir()
        c = sqlite3.connect(self.db)
        c.executescript("""
          create table meetings (id text, title text, started_at int, ended_at int, state text, source text, attendees text,
            speaker_order text, duration_ms int, trashed_at int, transcription_pending int, transcription_deferred int, transcription_state text);
          create table segments (id integer primary key, meeting_id text, track text, speaker text, start_ms int, end_ms int, text text, hidden int);
          create table notes (meeting_id text, mine text, enhanced text);""")
        def reu(i, t, ini, estado="done", src=None, borrada=None, pend=0, dur=4_000_000, reloj=4_000_000, tr=None):
            c.execute("insert into meetings values (?,?,?,?,?,?,'[]','[]',?,?,?,0,?)",
                      (i, t, ini, ini + reloj, estado, src, dur, borrada, pend, tr))
        reu("aaa1", "Reunión con Ana Pérez", T0)
        reu("bbb1", "Importada nueva", T0 + 9_000_000, src="import")
        reu("ccc1", "Borrada", T0 + 9_500_000, borrada=1)
        reu("ddd1", "Reunión vieja", T0 - 9_000_000, pend=1)
        reu("eee1", "Preparada para mañana", T0 + 86_400_000, estado="prepared")
        reu("fff1", "Grabando", T0 - 20_000_000, estado="recording")
        reu("ggg1", "Sin resumen", T0 - 30_000_000, estado="stopped")
        reu("hhh1", "En cola", T0 - 40_000_000, tr="queued")
        reu("iii1", "Retomada", T0 - 60_000_000, dur=3_600_000, reloj=9_000_000)
        seg = lambda tr, sp, ms, tx, h=0, m="aaa1": c.execute("insert into segments (meeting_id,track,speaker,start_ms,end_ms,text,hidden) values (?,?,?,?,?,?,?)", (m, tr, sp, ms, ms + 900, tx, h))
        for m in ("fff1", "ggg1", "hhh1"):
            seg("them", "Ana", 1000, "algo", m=m)
        seg("me", "Speaker 1", 2000, "lo hago yo", m="ggg1"); seg("me", "Speaker 2", 3000, "no, yo", m="ggg1")
        seg("them", "Beto", 1000, "es el14 de enero"); seg("them", "Beto", 3000, "con R2 y 1A")
        seg("me", "me", 5000, "dale"); seg("them", "Beto", 6000, "OCULTO", 1)
        seg("them", None, 3_661_000, "chau")
        seg("them", "Beto", 3_700_000, "uno"); seg("them", "Beto", 3_760_000, "dos")
        c.execute("insert into notes values ('aaa1','mi nota','el resumen')")
        c.commit(); c.close()
        self.d = d

    def tearDown(self):
        self.tmp.cleanup()

    def y(self, *a):
        r = subprocess.run([sys.executable, str(AQUI / "yogurt.py"), *a], capture_output=True, text=True,
                           env={**os.environ, "YOGURT_DIR": self.tmp.name, "CAPTURAS_DIR": str(self.cap), "USUARIO_NOMBRE": "Ema"})
        return r.returncode, r.stdout, r.stderr

    def test_ultima_saltea_importadas_y_borradas(self):
        self.assertIn("aaa1", self.y("ver", "ultima")[1].splitlines()[0])

    def test_lista_dice_el_estado_y_no_muestra_borradas(self):
        out = self.y("lista", "--todas")[1]
        self.assertIn("sólo resumen (importada)", out); self.assertIn("transcripción sin terminar", out); self.assertNotIn("Borrada", out)

    def test_busca_sin_tildes_y_avisa_si_hay_varias(self):
        self.assertEqual(self.y("ver", "perez")[0], 0)
        rc, _, err = self.y("ver", "reunion"); self.assertEqual(rc, 2); self.assertIn("aaa1", err); self.assertIn("ddd1", err)
        self.assertEqual(self.y("ver", "zzz")[0], 1)

    def test_transcript(self):
        out = self.y("transcript", "aaa1")[1]
        self.assertIn("[0:00:01] **Beto:** es el 14 de enero con R2 y 1A", out)
        self.assertIn("[0:00:05] **Ema (mic):** dale", out)
        self.assertIn("[1:01:01] **Sin identificar:** chau", out)
        self.assertNotIn("OCULTO", out)
        self.assertIn("[1:02:40] **Beto:** dos", out)  # corta el bloque largo

    def test_sin_transcript_falla(self):
        self.assertNotEqual(self.y("transcript", "bbb1")[0], 0)

    def test_ver_trae_notas_y_resumen(self):
        out = self.y("ver", "aaa1")[1]; self.assertIn("mi nota", out); self.assertIn("el resumen", out)

    def test_capturas_sólo_las_de_la_reunion(self):
        for n, ms in (("antes.png", -60_000), ("durante.png", 125_000), ("despues.png", 4_200_000)):
            p = self.cap / n; p.touch(); os.utime(p, ((T0 + ms) / 1000,) * 2)
        out = self.y("capturas", "aaa1")[1]
        self.assertIn("[0:02:05]", out); self.assertNotIn("antes", out); self.assertNotIn("despues", out)

    def test_capturas_donde_las_guarda_la_mac(self):
        casa, bin_ = Path(self.tmp.name, "casa"), Path(self.tmp.name, "bin")
        bin_.mkdir(); (casa / "otra").mkdir(parents=True)
        entorno = {**os.environ, "YOGURT_DIR": self.tmp.name, "HOME": str(casa), "PATH": f"{bin_}:{os.environ['PATH']}"}
        entorno.pop("CAPTURAS_DIR", None)
        def capturas():
            r = subprocess.run([sys.executable, str(AQUI / "yogurt.py"), "capturas", "aaa1"], capture_output=True, text=True, env=entorno)
            return r.returncode, r.stdout + r.stderr
        for responde, carpeta in (("exit 1", casa / "Desktop"), ("echo '~/otra'", casa / "otra")):
            (bin_ / "defaults").write_text(f"#!/bin/sh\n{responde}\n"); (bin_ / "defaults").chmod(0o755)
            if not carpeta.exists():
                codigo, out = capturas()
                self.assertEqual(codigo, 1); self.assertIn("No pude leer", out)
                carpeta.mkdir()
            p = carpeta / "c.png"; p.touch(); os.utime(p, ((T0 + 125_000) / 1000,) * 2)
            self.assertIn(str(p), capturas()[1])

    def test_capturas_de_una_reunion_retomada_van_con_hora_de_reloj(self):
        p = self.cap / "x.png"; p.touch(); os.utime(p, ((T0 - 60_000_000 + 8_000_000) / 1000,) * 2)
        out = self.y("capturas", "iii1")[1]
        self.assertIn("se retomó", out)
        self.assertIn(datetime.fromtimestamp((T0 - 52_000_000) / 1000).strftime("[%H:%M:%S]"), out)

    def test_no_usa_una_reunion_sin_terminar(self):
        for i in ("eee1", "fff1", "hhh1", "ddd1"):
            for cmd in ("transcript", "capturas"):
                rc, _, err = self.y(cmd, i); self.assertNotEqual(rc, 0, i); self.assertIn("Todavía no se puede usar", err)
        self.assertEqual(self.y("transcript", "ggg1")[0], 0)  # terminada, sin resumen

    def test_presencial_no_le_atribuye_todo_al_usuario(self):
        out = self.y("transcript", "ggg1")[1]
        self.assertIn("**Speaker 1 (mic de Ema):** lo hago yo", out); self.assertIn("**Speaker 2 (mic de Ema):** no, yo", out)

    def test_limpio(self):
        sys.path.insert(0, str(AQUI)); from yogurt import limpio
        for a, b in (("el14 de enero", "el 14 de enero"), ("El22", "El 22"), ("tener88%", "tener 88%"), ("(son10)", "(son 10)")):
            self.assertEqual(limpio(a), b)
        for igual in ("MP3", "CO2", "co2", "ch4", "CH4", "R2", "x.com/abc123", "Qwen3"):
            self.assertEqual(limpio(igual), igual)

    def test_salida_escribe_el_archivo(self):
        f = self.d / "t.md"; self.y("transcript", "aaa1", "--salida", str(f)); self.assertIn("**Ema (mic):** dale", f.read_text())

    @unittest.skipUnless(shutil.which("ffmpeg"), "hace falta ffmpeg")
    def test_audio_corta_el_tramo_y_mezcla_las_dos_pistas(self):
        carp = self.d / "meetings/aaa1"; carp.mkdir(parents=True)
        # me: tono de 0 a 2 s; them (wav): tono de 4 a 6 s
        for n, ini in (("me.wav", 0), ("them.wav", 4)):
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"sine=440:d=2,adelay={ini * 1000},apad=whole_dur=8",
                            "-ar", "16000", str(carp / n)], check=True)
        def pico(desde):
            w = self.d / "o.wav"; self.assertEqual(self.y("audio", "aaa1", "--desde", desde, "--dur", "0:01", "--salida", str(w))[0], 0)
            with wave.open(str(w)) as f:
                self.assertAlmostEqual(f.getnframes() / f.getframerate(), 1, delta=0.05)
                return max(abs(x) for x in array.array("h", f.readframes(f.getnframes())))
        self.assertGreater(pico("0:00:00.5"), 1000); self.assertLess(pico("2.5"), 50); self.assertGreater(pico("0:04.5"), 1000)
        self.assertNotEqual(self.y("audio", "aaa1", "--desde", "2:00:00", "--salida", str(self.d / "n.wav"))[0], 0)

    def test_no_escribe_en_la_carpeta(self):
        def foto(): return {p.name: p.read_bytes() for p in self.d.iterdir() if p.is_file()}
        cmds = (("lista",), ("ver", "aaa1"), ("transcript", "aaa1"), ("capturas", "aaa1"))
        c = sqlite3.connect(self.db); c.execute("pragma journal_mode=wal"); c.commit(); c.close()
        antes = foto()                                   # app cerrada: WAL sin -wal ni -shm
        self.assertEqual(set(antes), {"yogurt.db"})
        for a in cmds: self.assertEqual(self.y(*a)[0], 0)
        self.assertEqual(antes, foto())
        c = sqlite3.connect(self.db); c.execute("update meetings set title = 'Recién cambiada' where id = 'aaa1'"); c.commit()
        antes = {k: v for k, v in foto().items() if not k.endswith("-shm")}   # app abierta: el cambio vive en el -wal
        self.assertIn("Recién cambiada", self.y("ver", "aaa1")[1])
        self.assertEqual(antes, {k: v for k, v in foto().items() if not k.endswith("-shm")}); c.close()


if __name__ == "__main__":
    unittest.main()
