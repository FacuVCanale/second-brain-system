# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#   "faster-whisper>=1.2,<2",
#   "parakeet-mlx>=0.5,<0.6; sys_platform == 'darwin' and platform_machine == 'arm64'",
#   "jiwer>=3,<5",
# ]
# ///
"""Transcribe audios locales a texto con faster-whisper o Parakeet (MLX).

Pipeline: ffmpeg decodifica cualquier formato a WAV 16 kHz mono PCM -> motor ASR -> texto.

Motores (--engine):
  whisper   faster-whisper (CTranslate2) en CPU, int8, VAD. Default large-v3, --lang es.
  parakeet  parakeet-mlx en GPU Apple Silicon. Default mlx-community/parakeet-tdt-0.6b-v3
            (multilingue, detecta el idioma solo; --lang no aplica).

Uso:
    uv run transcribe.py audio1.opus audio2.m4a
    uv run transcribe.py --dir ~/Downloads --last 2
    uv run transcribe.py --engine parakeet --json a.opus

    # bench: corre ambos motores sobre los mismos archivos y escribe un JSON sidecar
    uv run transcribe.py --bench --ref-dir refs/ --bench-out bench.json a.opus b.m4a

Progreso -> stderr ([i/N] · elapsed · ETA + barra por audio). Transcripcion -> stdout.
"""

from __future__ import annotations

import argparse
import datetime as dt
import gc
import json
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
import wave
from pathlib import Path

TARGET_SAMPLE_RATE = 16_000
ENGINES = ("whisper", "parakeet")

AUDIO_EXTS = {
    ".ogg", ".opus", ".m4a", ".mp3", ".wav", ".aac", ".amr", ".aiff", ".aif",
    ".flac", ".wma", ".caf", ".mp4", ".mov", ".m4v", ".webm",
}


def log(msg: str, end: str = "\n") -> None:
    print(msg, file=sys.stderr, flush=True, end=end)


def human_dur(seconds: float | None) -> str:
    if seconds is None:
        return "?"
    s = int(round(seconds))
    m, s = divmod(s, 60)
    return f"{m}m{s:02d}s" if m else f"{s}s"


def resolve_files(args: argparse.Namespace) -> list[Path]:
    """Lista de audios a transcribir, ordenada del mas viejo al mas nuevo."""
    files: list[Path] = [Path(f).expanduser() for f in args.files]
    if args.dir:
        d = Path(args.dir).expanduser()
        if not d.is_dir():
            log(f"ERROR: --dir no es una carpeta: {d}")
            sys.exit(2)
        found = [p for p in d.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXTS]
        found.sort(key=lambda p: p.stat().st_mtime)
        if args.last is not None:
            found = found[-args.last:] if args.last > 0 else found
        files.extend(found)

    seen: set[Path] = set()
    out: list[Path] = []
    for f in files:
        rf = f.resolve()
        if rf in seen:
            continue
        seen.add(rf)
        if not f.exists():
            log(f"WARN: no existe, lo salteo: {f}")
            continue
        out.append(f)
    if not files:
        log("ERROR: no se pasaron archivos ni --dir. Ver --help.")
        sys.exit(2)
    if not out:
        log("ERROR: no quedo ningun audio valido para transcribir.")
        sys.exit(1)
    return out


def decode_to_wav(audio_path: Path, wav_path: Path) -> float:
    """Decodifica a WAV 16 kHz mono PCM con ffmpeg. Devuelve la duracion en segundos."""
    cmd = [
        "ffmpeg", "-y", "-i", str(audio_path),
        "-ar", str(TARGET_SAMPLE_RATE), "-ac", "1", "-f", "wav", str(wav_path),
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, check=False)
    except FileNotFoundError as exc:
        raise RuntimeError("ffmpeg no esta en el PATH (brew install ffmpeg).") from exc
    if r.returncode != 0:
        raise RuntimeError(
            f"ffmpeg fallo al decodificar {audio_path.name} "
            f"(exit {r.returncode}): {r.stderr.strip()[-400:]}"
        )
    with wave.open(str(wav_path)) as w:
        return w.getnframes() / w.getframerate()


def read_wav(wav_path: Path):
    """Muestras float32 en [-1, 1] del WAV PCM de 16 bits que escribe decode_to_wav."""
    import numpy as np
    with wave.open(str(wav_path)) as w:
        pcm = w.readframes(w.getnframes())
    return np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0


def progress_bar(frac: float, eta_s: float, width: int = 24) -> str:
    frac = max(0.0, min(1.0, frac))
    filled = int(frac * width)
    return f"[{'#' * filled}{'-' * (width - filled)}] {frac*100:4.0f}%  ETA {human_dur(eta_s)}"


class FileProgress:
    """Barra dentro de un audio: recibe fraccion procesada, rinde cada >=0.3 s."""

    def __init__(self) -> None:
        self.t0 = time.monotonic()
        self.last = 0.0

    def __call__(self, frac: float) -> None:
        now = time.monotonic()
        if now - self.last < 0.3:
            return
        elapsed = now - self.t0
        eta = (elapsed / frac - elapsed) if frac > 0 else 0.0
        log(f"\r  {progress_bar(frac, eta)}    ", end="")
        self.last = now

    def done(self) -> None:
        log(f"\r  {progress_bar(1.0, 0)}    ")


# --------------------------------------------------------------------------- motores

class WhisperEngine:
    name = "whisper"

    def __init__(self, args: argparse.Namespace) -> None:
        self.model_id = args.model
        self.compute_type = args.compute_type
        self.lang = args.lang
        self.vad = not args.no_vad

    def load(self) -> None:
        from faster_whisper import WhisperModel
        log(f"Cargando faster-whisper '{self.model_id}' ({self.compute_type}, cpu)...")
        self.model = WhisperModel(self.model_id, device="cpu", compute_type=self.compute_type)

    def transcribe(self, wav: Path, duration: float, prog: FileProgress) -> tuple[str, str]:
        # Muestras y no la ruta: con una ruta, faster-whisper 1.2.1 decodifica con PyAV y falla con av 19.
        segments, info = self.model.transcribe(read_wav(wav), language=self.lang, vad_filter=self.vad)
        parts: list[str] = []
        for seg in segments:
            if seg.text.strip():
                parts.append(seg.text.strip())
            if duration:
                prog(min(seg.end / duration, 1.0))
        return " ".join(parts), getattr(info, "language", self.lang)


class ParakeetEngine:
    name = "parakeet"

    def __init__(self, args: argparse.Namespace) -> None:
        self.model_id = args.parakeet_model
        self.chunk = args.parakeet_chunk if args.parakeet_chunk > 0 else None
        self.overlap = args.parakeet_overlap

    def load(self) -> None:
        try:
            from parakeet_mlx import from_pretrained
        except ImportError as exc:
            raise RuntimeError(
                "parakeet-mlx no esta disponible (requiere macOS Apple Silicon)."
            ) from exc
        log(f"Cargando parakeet-mlx '{self.model_id}' (mlx, gpu)...")
        self.model = from_pretrained(self.model_id)

    def transcribe(self, wav: Path, duration: float, prog: FileProgress) -> tuple[str, str]:
        res = self.model.transcribe(
            str(wav),
            chunk_duration=self.chunk,
            overlap_duration=self.overlap,
            chunk_callback=lambda cur, tot: prog(cur / tot if tot else 0.0),
        )
        return res.text.strip(), "auto"

    def unload(self) -> None:
        self.model = None
        gc.collect()
        try:
            import mlx.core as mx
            mx.clear_cache()
        except Exception:  # noqa: BLE001
            pass


def make_engine(name: str, args: argparse.Namespace):
    return WhisperEngine(args) if name == "whisper" else ParakeetEngine(args)


def load_engine(engine) -> float:
    t = time.monotonic()
    engine.load()
    load_s = time.monotonic() - t
    log(f"Modelo listo en {load_s:.1f}s.")
    return load_s


def run_one(engine, audio_path: Path, load_s: float) -> dict:
    """Decodifica, transcribe y mide. transcribe_s excluye el decode de ffmpeg."""
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        wav = Path(tmp.name)
    try:
        duration = decode_to_wav(audio_path, wav)
        prog = FileProgress()
        t = time.monotonic()
        text, lang = engine.transcribe(wav, duration, prog)
        tr_s = time.monotonic() - t
        prog.done()
    finally:
        wav.unlink(missing_ok=True)
    return {
        "file": str(audio_path),
        "name": audio_path.name,
        "engine": engine.name,
        "model": engine.model_id,
        "duration_s": round(duration, 3),
        "language": lang,
        "text": text,
        "load_s": round(load_s, 3),
        "transcribe_s": round(tr_s, 3),
        # factor de tiempo real: segundos de audio por segundo de computo (>1 = mas rapido que tiempo real)
        "rtf": round(duration / tr_s, 3) if tr_s > 0 else None,
    }


class Overall:
    """Linea [i/N] · elapsed · ETA a nivel lote (ETA por audio restante promedio)."""

    def __init__(self, n: int) -> None:
        self.n = n
        self.t0 = time.monotonic()

    def header(self, i: int, label: str) -> None:
        elapsed = time.monotonic() - self.t0
        done = i - 1
        eta = (elapsed / done) * (self.n - done) if done else None
        log(f"[{i}/{self.n}] ({done / self.n * 100:.0f}%) · elapsed {human_dur(elapsed)} "
            f"· ETA {human_dur(eta)} · {label}")


# --------------------------------------------------------------------------- WER

_PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)


def normalize_text(s: str) -> str:
    """Minusculas, sin puntuacion (conserva acentos y ñ), espacios colapsados."""
    s = unicodedata.normalize("NFC", s).lower()
    s = _PUNCT_RE.sub(" ", s).replace("_", " ")
    return " ".join(s.split())


def load_ref(ref_dir: Path | None, audio: Path) -> str | None:
    if ref_dir is None:
        return None
    for cand in (ref_dir / f"{audio.stem}.txt", ref_dir / f"{audio.name}.txt"):
        if cand.exists():
            return cand.read_text(encoding="utf-8")
    return None


def wer(ref: str, hyp: str) -> float | None:
    import jiwer
    r, h = normalize_text(ref), normalize_text(hyp)
    if not r:
        return None
    return round(jiwer.wer(r, h), 4)


def summarize(bench: dict) -> None:
    """Agrega por motor: WER de corpus (sobre refs disponibles) y RTF total."""
    import jiwer
    summary: dict[str, dict] = {}
    for eng in bench["engines"]:
        rows = [r for r in bench["results"] if r["engine"] == eng and "error" not in r]
        audio = sum(r["duration_s"] for r in rows)
        comp = sum(r["transcribe_s"] for r in rows)
        with_ref = [r for r in rows if r.get("ref_text") is not None and normalize_text(r["ref_text"])]
        corpus_wer = None
        if with_ref:
            corpus_wer = round(jiwer.wer(
                [normalize_text(r["ref_text"]) for r in with_ref],
                [normalize_text(r["text"]) for r in with_ref],
            ), 4)
        summary[eng] = {
            "files_ok": len(rows),
            "files_error": sum(1 for r in bench["results"] if r["engine"] == eng and "error" in r),
            "load_s": rows[0]["load_s"] if rows else None,
            "audio_s": round(audio, 3),
            "transcribe_s": round(comp, 3),
            "rtf": round(audio / comp, 3) if comp > 0 else None,
            "files_with_ref": len(with_ref),
            "corpus_wer": corpus_wer,
        }
    bench["summary"] = summary


# --------------------------------------------------------------------------- modos

def run_transcribe(args: argparse.Namespace, files: list[Path]) -> int:
    engine = make_engine(args.engine, args)
    load_s = load_engine(engine)
    log(f"{len(files)} audio(s) a transcribir.\n")
    ov = Overall(len(files))
    results: list[dict] = []
    for i, f in enumerate(files, 1):
        ov.header(i, f.name)
        try:
            res = run_one(engine, f, load_s)
        except Exception as exc:  # noqa: BLE001
            log(f"  ERROR transcribiendo {f.name}: {exc}\n")
            results.append({"file": str(f), "name": f.name, "engine": engine.name, "error": str(exc)})
            continue
        log(f"  ok · {human_dur(res['duration_s'])} de audio en {res['transcribe_s']:.1f}s "
            f"(RTF {res['rtf']}x)\n")
        results.append(res)
    log(f"Total: {len(files)} audio(s) en {human_dur(time.monotonic() - ov.t0)}.")

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for res in results:
            if res.get("error"):
                print(f"\n=== {res['name']} (ERROR) ===\n{res['error']}")
                continue
            print(f"\n=== {res['name']} ({human_dur(res.get('duration_s'))}, {res.get('language')}) ===")
            print(res["text"] or "(sin texto / audio en silencio)")
    failed = sum(1 for res in results if res.get("error"))
    if failed:
        log(f"ERROR: {failed} de {len(results)} audio(s) sin transcribir.")
    # Con una falla parcial sale 0: quien lo llama descarta todo si el codigo no es 0.
    return 1 if failed == len(results) else 0


def run_bench(args: argparse.Namespace, files: list[Path]) -> int:
    out = Path(args.bench_out).expanduser()
    ref_dir = Path(args.ref_dir).expanduser() if args.ref_dir else None
    if ref_dir and not ref_dir.is_dir():
        log(f"ERROR: --ref-dir no es una carpeta: {ref_dir}")
        return 2
    engines = args.bench_engines

    bench: dict = {"results": []}
    if args.resume and out.exists():
        bench = json.loads(out.read_text(encoding="utf-8"))
        log(f"Reanudando {out} ({len(bench['results'])} resultado(s) previos).")
    bench.update({
        "created": bench.get("created") or dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "engines": engines,
        "config": {
            "whisper": {"model": args.model, "compute_type": args.compute_type,
                        "lang": args.lang, "vad": not args.no_vad},
            "parakeet": {"model": args.parakeet_model, "chunk_s": args.parakeet_chunk,
                         "overlap_s": args.parakeet_overlap},
            "ref_dir": str(ref_dir) if ref_dir else None,
            "wer_normalization": "NFC, lowercase, punctuation stripped, whitespace collapsed",
        },
    })
    done = {(r["engine"], str(Path(r["file"]).resolve())) for r in bench["results"] if "error" not in r}
    bench["results"] = [r for r in bench["results"] if "error" not in r]

    def save() -> None:
        summarize(bench)
        tmp = out.with_suffix(out.suffix + ".tmp")
        tmp.write_text(json.dumps(bench, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(out)

    # Un motor a la vez (nunca dos modelos cargados juntos).
    jobs = [(e, f) for e in engines for f in files if (e, str(f.resolve())) not in done]
    ov = Overall(len(jobs))
    i = 0
    for eng_name in engines:
        pending = [f for (e, f) in jobs if e == eng_name]
        if not pending:
            continue
        engine = make_engine(eng_name, args)
        try:
            load_s = load_engine(engine)
        except Exception as exc:  # noqa: BLE001
            log(f"ERROR cargando {eng_name}: {exc}")
            for f in pending:
                i += 1
                bench["results"].append({"file": str(f), "name": f.name, "engine": eng_name,
                                         "error": f"load: {exc}"})
            save()
            continue
        for f in pending:
            i += 1
            ov.header(i, f"{eng_name} · {f.name}")
            try:
                res = run_one(engine, f, load_s)
            except Exception as exc:  # noqa: BLE001
                log(f"  ERROR: {exc}")
                bench["results"].append({"file": str(f), "name": f.name, "engine": eng_name,
                                         "error": str(exc)})
                save()
                continue
            ref = load_ref(ref_dir, f)
            res["ref_text"] = ref
            res["wer"] = wer(ref, res["text"]) if ref is not None else None
            log(f"  ok · RTF {res['rtf']}x" + (f" · WER {res['wer']}" if res["wer"] is not None else ""))
            bench["results"].append(res)
            save()
        if hasattr(engine, "unload"):
            engine.unload()
        del engine
        gc.collect()

    save()
    log(f"\nBench escrito en {out}")
    print(json.dumps(bench["summary"], ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Transcribe audios locales (faster-whisper o Parakeet MLX).")
    ap.add_argument("files", nargs="*", help="Rutas de audio a transcribir.")
    ap.add_argument("--dir", help="Carpeta donde buscar audios.")
    ap.add_argument("--last", type=int, help="Tomar los N audios mas recientes de --dir.")
    ap.add_argument("--engine", choices=ENGINES, default="whisper", help="Motor ASR. Default: whisper.")
    ap.add_argument("--json", action="store_true", help="Salida JSON en vez de texto formateado.")

    g = ap.add_argument_group("whisper")
    g.add_argument("--lang", default="es", help="Idioma (ISO-639-1). Default: es.")
    g.add_argument("--model", default="large-v3", help="Modelo faster-whisper. Default: large-v3.")
    g.add_argument("--compute-type", default="int8", help="CTranslate2 compute_type. Default: int8.")
    g.add_argument("--no-vad", action="store_true", help="Desactiva el filtro VAD (mas fiel, mas loops).")

    g = ap.add_argument_group("parakeet")
    g.add_argument("--parakeet-model", default="mlx-community/parakeet-tdt-0.6b-v3",
                   help="Modelo parakeet-mlx (HF id o ruta). Default: mlx-community/parakeet-tdt-0.6b-v3.")
    g.add_argument("--parakeet-chunk", type=float, default=120.0,
                   help="Largo de chunk en s para audios largos (0 = sin chunking). Default: 120.")
    g.add_argument("--parakeet-overlap", type=float, default=15.0,
                   help="Solape entre chunks en s. Default: 15.")

    g = ap.add_argument_group("bench")
    g.add_argument("--bench", action="store_true",
                   help="Corre todos los motores de --bench-engines sobre los mismos archivos y escribe un JSON sidecar.")
    g.add_argument("--bench-engines", nargs="+", choices=ENGINES, default=list(ENGINES),
                   help="Motores a comparar. Default: whisper parakeet.")
    g.add_argument("--bench-out", default="asr-bench.json", help="Ruta del JSON sidecar. Default: ./asr-bench.json.")
    g.add_argument("--ref-dir", help="Carpeta con <nombre>.txt de referencia corregida a mano (habilita WER).")
    g.add_argument("--resume", action="store_true", help="Reanuda un --bench-out existente salteando lo ya hecho.")
    args = ap.parse_args()

    files = resolve_files(args)
    return run_bench(args, files) if args.bench else run_transcribe(args, files)


if __name__ == "__main__":
    raise SystemExit(main())
