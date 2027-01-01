# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["faster-whisper>=1.2,<2"]
# ///
"""Tests of transcribe.py. Run: uv run test_transcribe.py

The end-to-end one makes a sentence with `say` and puts it through the real Whisper tiny, with the
dependency versions uv resolves today: that is where an update that breaks the engine shows up."""
import argparse
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import transcribe as t  # noqa: E402


def whisper_args(**kw) -> argparse.Namespace:
    base = {"engine": "whisper", "model": "tiny", "compute_type": "int8", "lang": "es",
            "no_vad": False, "json": True}
    return argparse.Namespace(**{**base, **kw})


class ReadWav(unittest.TestCase):
    def test_scale_and_length(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "a.wav"
            with wave.open(str(p), "w") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(t.TARGET_SAMPLE_RATE)
                w.writeframes(b"".join(v.to_bytes(2, "little", signed=True) for v in (0, 16384, -32768)))
            x = t.read_wav(p)
        self.assertEqual(str(x.dtype), "float32")
        self.assertEqual(x.tolist(), [0.0, 0.5, -1.0])


class EndToEnd(unittest.TestCase):
    def test_whisper_transcribes_a_sentence(self):  # in Spanish, which is the default --lang
        with tempfile.TemporaryDirectory() as td:
            audio = Path(td) / "sentence.aiff"
            subprocess.run(["say", "-v", "Paulina", "-o", str(audio),
                            "La reunión empieza mañana a la mañana en la oficina"], check=True)
            engine = t.WhisperEngine(whisper_args())
            with contextlib.redirect_stderr(io.StringIO()):
                engine.load()
                res = t.run_one(engine, audio, 0.0)
        self.assertIn("mañana", res["text"].lower())
        self.assertIn("oficina", res["text"].lower())


class ExitCode(unittest.TestCase):
    """The caller throws everything away if the code isn't 0: a partial failure can't give 1."""

    def run_it(self, failing: set[str], names: list[str]) -> tuple[int, list[dict], str]:
        def run_one(engine, f, load_s):
            if f.name in failing:
                raise RuntimeError("broken")
            return {"file": str(f), "name": f.name, "duration_s": 1.0, "transcribe_s": 1.0,
                    "rtf": 1.0, "language": "es", "text": "hello"}
        out, err = io.StringIO(), io.StringIO()
        with patch.object(t, "load_engine", return_value=0.0), patch.object(t, "run_one", run_one), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = t.run_transcribe(whisper_args(), [Path(n) for n in names])
        return rc, json.loads(out.getvalue()), err.getvalue()

    def test_all_fine(self):
        rc, res, err = self.run_it(set(), ["a.ogg", "b.ogg"])
        self.assertEqual((rc, len(res)), (0, 2))
        self.assertNotIn("ERROR", err)

    def test_a_partial_failure_keeps_the_others(self):
        rc, res, err = self.run_it({"a.ogg"}, ["a.ogg", "b.ogg"])
        self.assertEqual(rc, 0)
        self.assertEqual([r.get("text") for r in res], [None, "hello"])
        self.assertIn("1 of 2 audio file(s) not transcribed", err)

    def test_if_they_all_fail_it_exits_with_1(self):
        rc, res, _ = self.run_it({"a.ogg", "b.ogg"}, ["a.ogg", "b.ogg"])
        self.assertEqual((rc, len(res)), (1, 2))


if __name__ == "__main__":
    unittest.main()
