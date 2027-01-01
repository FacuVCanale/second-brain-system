#!/usr/bin/env python3
"""Tests of yogurt.py with a small database built here. Doesn't touch Yogurt's real data."""
import array, os, shutil, sqlite3, subprocess, sys, tempfile, unittest, wave
from datetime import datetime
from pathlib import Path

INPUT = Path(__file__).resolve().parents[2] / "input"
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
        def meet(i, t, start, state="done", src=None, trashed=None, pend=0, dur=4_000_000, clock=4_000_000, tr=None):
            c.execute("insert into meetings values (?,?,?,?,?,?,'[]','[]',?,?,?,0,?)",
                      (i, t, start, start + clock, state, src, dur, trashed, pend, tr))
        meet("aaa1", "Reunión con Ana Pérez", T0)
        meet("bbb1", "New imported one", T0 + 9_000_000, src="import")
        meet("ccc1", "Trashed", T0 + 9_500_000, trashed=1)
        meet("ddd1", "Reunión vieja", T0 - 9_000_000, pend=1)
        meet("eee1", "Prepared for tomorrow", T0 + 86_400_000, state="prepared")
        meet("fff1", "Recording", T0 - 20_000_000, state="recording")
        meet("ggg1", "No summary", T0 - 30_000_000, state="stopped")
        meet("hhh1", "Queued", T0 - 40_000_000, tr="queued")
        meet("iii1", "Resumed", T0 - 60_000_000, dur=3_600_000, clock=9_000_000)
        seg = lambda tr, sp, ms, tx, h=0, m="aaa1": c.execute("insert into segments (meeting_id,track,speaker,start_ms,end_ms,text,hidden) values (?,?,?,?,?,?,?)", (m, tr, sp, ms, ms + 900, tx, h))
        for m in ("fff1", "ggg1", "hhh1"):
            seg("them", "Ana", 1000, "something", m=m)
        seg("me", "Speaker 1", 2000, "I'll do it", m="ggg1"); seg("me", "Speaker 2", 3000, "no, I will", m="ggg1")
        seg("them", "Beto", 1000, "es el14 de enero"); seg("them", "Beto", 3000, "con R2 y 1A")
        seg("me", "me", 5000, "ok"); seg("them", "Beto", 6000, "HIDDEN", 1)
        seg("them", None, 3_661_000, "bye")
        seg("them", "Beto", 3_700_000, "one"); seg("them", "Beto", 3_760_000, "two")
        c.execute("insert into notes values ('aaa1','my note','the summary')")
        c.commit(); c.close()
        self.d = d

    def tearDown(self):
        self.tmp.cleanup()

    def y(self, *a):
        r = subprocess.run([sys.executable, str(INPUT / "yogurt.py"), *a], capture_output=True, text=True,
                           env={**os.environ, "YOGURT_DIR": self.tmp.name, "SCREENSHOTS_DIR": str(self.cap), "PLANNER_USER_NAME": "Ema"})
        return r.returncode, r.stdout, r.stderr

    def test_latest_skips_imported_and_trashed_ones(self):
        self.assertIn("aaa1", self.y("show", "latest")[1].splitlines()[0])

    def test_list_says_the_state_and_does_not_show_trashed_ones(self):
        out = self.y("list", "--all")[1]
        self.assertIn("summary only (imported)", out); self.assertIn("transcription not finished", out); self.assertNotIn("Trashed", out)

    def test_searches_without_accents_and_warns_if_there_are_several(self):
        self.assertEqual(self.y("show", "perez")[0], 0)
        rc, _, err = self.y("show", "reunion"); self.assertEqual(rc, 2); self.assertIn("aaa1", err); self.assertIn("ddd1", err)
        self.assertEqual(self.y("show", "zzz")[0], 1)

    def test_transcript(self):
        out = self.y("transcript", "aaa1")[1]
        self.assertIn("[0:00:01] **Beto:** es el 14 de enero con R2 y 1A", out)
        self.assertIn("[0:00:05] **Ema (mic):** ok", out)
        self.assertIn("[1:01:01] **Unidentified:** bye", out)
        self.assertNotIn("HIDDEN", out)
        self.assertIn("[1:02:40] **Beto:** two", out)  # it cuts the long block

    def test_without_a_transcript_it_fails(self):
        self.assertNotEqual(self.y("transcript", "bbb1")[0], 0)

    def test_show_brings_notes_and_summary(self):
        out = self.y("show", "aaa1")[1]; self.assertIn("my note", out); self.assertIn("the summary", out)

    def test_screenshots_only_the_ones_from_the_meeting(self):
        for n, ms in (("before.png", -60_000), ("during.png", 125_000), ("after.png", 4_200_000)):
            p = self.cap / n; p.touch(); os.utime(p, ((T0 + ms) / 1000,) * 2)
        out = self.y("screenshots", "aaa1")[1]
        self.assertIn("[0:02:05]", out); self.assertNotIn("before", out); self.assertNotIn("after", out)

    def test_screenshots_where_the_mac_keeps_them(self):
        home, bin_ = Path(self.tmp.name, "home"), Path(self.tmp.name, "bin")
        bin_.mkdir(); (home / "other").mkdir(parents=True)
        env = {**os.environ, "YOGURT_DIR": self.tmp.name, "HOME": str(home), "PATH": f"{bin_}:{os.environ['PATH']}"}
        env.pop("SCREENSHOTS_DIR", None)
        def screenshots():
            r = subprocess.run([sys.executable, str(INPUT / "yogurt.py"), "screenshots", "aaa1"], capture_output=True, text=True, env=env)
            return r.returncode, r.stdout + r.stderr
        for answer, folder in (("exit 1", home / "Desktop"), ("echo '~/other'", home / "other")):
            (bin_ / "defaults").write_text(f"#!/bin/sh\n{answer}\n"); (bin_ / "defaults").chmod(0o755)
            if not folder.exists():
                code, out = screenshots()
                self.assertEqual(code, 1); self.assertIn("Could not read", out)
                folder.mkdir()
            p = folder / "c.png"; p.touch(); os.utime(p, ((T0 + 125_000) / 1000,) * 2)
            self.assertIn(str(p), screenshots()[1])

    def test_screenshots_of_a_resumed_meeting_carry_the_clock_time(self):
        p = self.cap / "x.png"; p.touch(); os.utime(p, ((T0 - 60_000_000 + 8_000_000) / 1000,) * 2)
        out = self.y("screenshots", "iii1")[1]
        self.assertIn("stopped and resumed", out)
        self.assertIn(datetime.fromtimestamp((T0 - 52_000_000) / 1000).strftime("[%H:%M:%S]"), out)

    def test_does_not_use_an_unfinished_meeting(self):
        for i in ("eee1", "fff1", "hhh1", "ddd1"):
            for cmd in ("transcript", "screenshots"):
                rc, _, err = self.y(cmd, i); self.assertNotEqual(rc, 0, i); self.assertIn("It can't be used yet", err)
        self.assertEqual(self.y("transcript", "ggg1")[0], 0)  # finished, without a summary

    def test_in_person_it_does_not_attribute_everything_to_the_user(self):
        out = self.y("transcript", "ggg1")[1]
        self.assertIn("**Speaker 1 (Ema's mic):** I'll do it", out); self.assertIn("**Speaker 2 (Ema's mic):** no, I will", out)

    def test_clean(self):
        sys.path.insert(0, str(INPUT)); from yogurt import clean
        for a, b in (("el14 de enero", "el 14 de enero"), ("El22", "El 22"), ("tener88%", "tener 88%"), ("(son10)", "(son 10)")):
            self.assertEqual(clean(a), b)
        for same in ("MP3", "CO2", "co2", "ch4", "CH4", "R2", "x.com/abc123", "Qwen3"):
            self.assertEqual(clean(same), same)

    def test_the_name_comes_from_the_config_in_either_language(self):
        sys.path.insert(0, str(INPUT)); from yogurt import read_name
        f = self.d / "config.json"
        for text, name in (('{"name": "Ema"}', "Ema"), ('{"nombre": "Ema"}', "Ema"), ("{}", "User"), ("{", "User")):
            f.write_text(text); self.assertEqual(read_name(f), name)
        f.unlink(); self.assertEqual(read_name(f), "User")

    def test_out_writes_the_file(self):
        f = self.d / "t.md"; self.y("transcript", "aaa1", "--out", str(f)); self.assertIn("**Ema (mic):** ok", f.read_text())

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_audio_cuts_the_stretch_and_mixes_the_two_tracks(self):
        folder = self.d / "meetings/aaa1"; folder.mkdir(parents=True)
        # me: tone from 0 to 2 s; them (wav): tone from 4 to 6 s
        for n, start in (("me.wav", 0), ("them.wav", 4)):
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"sine=440:d=2,adelay={start * 1000},apad=whole_dur=8",
                            "-ar", "16000", str(folder / n)], check=True)
        def peak(start):
            w = self.d / "o.wav"; self.assertEqual(self.y("audio", "aaa1", "--from", start, "--dur", "0:01", "--out", str(w))[0], 0)
            with wave.open(str(w)) as f:
                self.assertAlmostEqual(f.getnframes() / f.getframerate(), 1, delta=0.05)
                return max(abs(x) for x in array.array("h", f.readframes(f.getnframes())))
        self.assertGreater(peak("0:00:00.5"), 1000); self.assertLess(peak("2.5"), 50); self.assertGreater(peak("0:04.5"), 1000)
        self.assertNotEqual(self.y("audio", "aaa1", "--from", "2:00:00", "--out", str(self.d / "n.wav"))[0], 0)

    def test_does_not_write_in_the_folder(self):
        def snapshot(): return {p.name: p.read_bytes() for p in self.d.iterdir() if p.is_file()}
        cmds = (("list",), ("show", "aaa1"), ("transcript", "aaa1"), ("screenshots", "aaa1"))
        c = sqlite3.connect(self.db); c.execute("pragma journal_mode=wal"); c.commit(); c.close()
        before = snapshot()                              # app closed: WAL without -wal or -shm
        self.assertEqual(set(before), {"yogurt.db"})
        for a in cmds: self.assertEqual(self.y(*a)[0], 0)
        self.assertEqual(before, snapshot())
        c = sqlite3.connect(self.db); c.execute("update meetings set title = 'Just changed' where id = 'aaa1'"); c.commit()
        before = {k: v for k, v in snapshot().items() if not k.endswith("-shm")}   # app open: the change lives in the -wal
        self.assertIn("Just changed", self.y("show", "aaa1")[1])
        self.assertEqual(before, {k: v for k, v in snapshot().items() if not k.endswith("-shm")}); c.close()


if __name__ == "__main__":
    unittest.main()
