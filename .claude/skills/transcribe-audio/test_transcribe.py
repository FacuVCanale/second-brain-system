# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["faster-whisper>=1.2,<2"]
# ///
"""Tests de transcribe.py. Correr: uv run test_transcribe.py

El de punta a punta genera una frase con `say` y la pasa por Whisper tiny real, con las
versiones de dependencias que uv resuelva hoy: ahí se ve si una actualización rompe el motor."""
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
    def test_escala_y_largo(self):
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


class PuntaAPunta(unittest.TestCase):
    def test_whisper_transcribe_una_frase(self):
        with tempfile.TemporaryDirectory() as td:
            audio = Path(td) / "frase.aiff"
            subprocess.run(["say", "-v", "Paulina", "-o", str(audio),
                            "La reunión empieza mañana a la mañana en la oficina"], check=True)
            engine = t.WhisperEngine(whisper_args())
            with contextlib.redirect_stderr(io.StringIO()):
                engine.load()
                res = t.run_one(engine, audio, 0.0)
        self.assertIn("mañana", res["text"].lower())
        self.assertIn("oficina", res["text"].lower())


class CodigoDeSalida(unittest.TestCase):
    """Quien lo llama descarta todo si el código no es 0: una falla parcial no puede dar 1."""

    def correr(self, fallan: set[str], nombres: list[str]) -> tuple[int, list[dict], str]:
        def run_one(engine, f, load_s):
            if f.name in fallan:
                raise RuntimeError("roto")
            return {"file": str(f), "name": f.name, "duration_s": 1.0, "transcribe_s": 1.0,
                    "rtf": 1.0, "language": "es", "text": "hola"}
        out, err = io.StringIO(), io.StringIO()
        with patch.object(t, "load_engine", return_value=0.0), patch.object(t, "run_one", run_one), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = t.run_transcribe(whisper_args(), [Path(n) for n in nombres])
        return rc, json.loads(out.getvalue()), err.getvalue()

    def test_todo_bien(self):
        rc, res, err = self.correr(set(), ["a.ogg", "b.ogg"])
        self.assertEqual((rc, len(res)), (0, 2))
        self.assertNotIn("ERROR", err)

    def test_falla_parcial_conserva_los_demas(self):
        rc, res, err = self.correr({"a.ogg"}, ["a.ogg", "b.ogg"])
        self.assertEqual(rc, 0)
        self.assertEqual([r.get("text") for r in res], [None, "hola"])
        self.assertIn("1 de 2 audio(s) sin transcribir", err)

    def test_si_fallan_todos_sale_con_1(self):
        rc, res, _ = self.correr({"a.ogg", "b.ogg"}, ["a.ogg", "b.ogg"])
        self.assertEqual((rc, len(res)), (1, 2))


if __name__ == "__main__":
    unittest.main()
