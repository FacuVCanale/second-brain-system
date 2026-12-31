#!/usr/bin/env python3
"""Cuida que las convenciones sigan siendo cortas.

Una convención es la regla vigente en 1 a 3 líneas, con su porqué y el link a la lección que guarda los casos.

    python3 _meta/scripts/check_conventions.py     las revisa todas; sale con 1 si alguna no cumple
    ... --hook                                     hook PostToolUse de Claude Code: lee por stdin qué se editó y, si
                                                   esa convención no cumple, sale con 2 y le dice al agente qué mover
"""
import json
import re
import sys
from pathlib import Path

VAULT = Path(__file__).resolve().parents[2]
CARPETA = "Brain/Conventions"
MAX_BYTES, MAX_LINEA = 24_000, 1_100
SOBRA = [
    (re.compile(r"\bCasos?\b(?!\s*→)"), "trae un caso"),
    (re.compile(r'\*"[^"]+"\*|\*«[^»]+»\*'), "trae una cita"),
    (re.compile(r"\b20\d\d-\d\d-\d\d\b"), "trae una fecha"),
]
ARREGLO = ("Una convención es la regla vigente en 1 a 3 líneas, con su porqué en una frase y el link a su lección. El caso, "
           "la cita y la fecha van a Brain/Lessons/ (plantilla `lesson`, o la lección que ya existe), y acá queda "
           "`→ [[lección]]`.")


def problemas(nota):
    texto = nota.read_text(encoding="utf-8", errors="replace")
    peso = len(texto.encode())
    lista = [f"pesa {peso} bytes y el tope es {MAX_BYTES}"] if peso > MAX_BYTES else []
    cuerpo = re.sub(r"\A---\n.*?\n---\n", lambda m: "\n" * m[0].count("\n"), texto, flags=re.S)
    for n, linea in enumerate(cuerpo.splitlines(), 1):
        if len(linea) > MAX_LINEA:
            lista.append(f"L{n}: tiene {len(linea)} caracteres y el tope por regla es {MAX_LINEA}")
        lista += [f"L{n}: {que} ({m[0][:40]!r})" for rx, que in SOBRA for m in [rx.search(linea)] if m]
    return lista


def editada(entrada, notas):
    """Las convenciones que nombra el input de la herramienta: la ruta de Edit o Write, o la del MCP del vault."""
    valores = [str(v) for k, v in entrada.items() if k in ("file_path", "path")] if isinstance(entrada, dict) else []
    return [n for n in notas if any(re.sub(r"\.md$", "", v).endswith(f"{CARPETA}/{n.stem}") for v in valores)]


def main():
    hook = "--hook" in sys.argv[1:]
    notas = [n for n in sorted((VAULT / CARPETA).glob("*.md")) if n.name != "_index.md"]
    if hook:
        try:
            notas = editada(json.load(sys.stdin).get("tool_input"), notas)
        except (ValueError, AttributeError):
            return 0
    mal = {n.stem: p for n in notas for p in [problemas(n)] if p}
    if not mal:
        if not hook:
            print(f"ok: {len(notas)} convenciones")
        return 0
    aviso = "\n".join(f"{CARPETA}/{n}.md:\n  - " + "\n  - ".join(p) for n, p in mal.items()) + "\n" + ARREGLO
    print(aviso, file=sys.stderr if hook else sys.stdout)
    return 2 if hook else 1


if __name__ == "__main__":
    sys.exit(main())
