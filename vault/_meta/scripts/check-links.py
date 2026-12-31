#!/usr/bin/env python3
"""Busca wikilinks rotos o ambiguos en el vault.

    python3 _meta/scripts/check-links.py [--vault ~/second-brain]

Un link sin ruta se resuelve por nombre de archivo, como Obsidian; con ruta, desde la raíz del vault. No mira los
bloques de código, los comentarios ni las plantillas. Sale con 1 si hay alguno roto; un ambiguo (dos notas con el mismo nombre) se avisa.
"""
import argparse
import os
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

FUERA = {".git", ".obsidian", ".trash", "node_modules", "life-planner"}
SIN_REVISAR = {"Templates"}  # traen links de ejemplo
LINK = re.compile(r"!?\[\[([^\]\n]+?)\]\]")
CERCO = re.compile(r"^\s*(```|~~~)")
COMENTARIO = re.compile(r"<!--.*?-->", re.S)


def clave_de(texto):
    """Sin mayúsculas y con las tildes escritas de una sola forma: un disco de Mac puede guardarlas de dos."""
    return unicodedata.normalize("NFC", str(texto)).lower()


def archivos(vault):
    for carpeta, subs, nombres in os.walk(vault):
        subs[:] = [s for s in subs if s not in FUERA]
        for n in nombres:
            if Path(carpeta, n).exists():  # un enlace roto no es una nota
                yield Path(carpeta, n).relative_to(vault)


def revisar(vault):
    rutas, por_nombre = set(), defaultdict(list)
    for r in archivos(vault):
        nota = r.suffix == ".md"
        rutas.add(clave_de((r.with_suffix("") if nota else r).as_posix()))
        por_nombre[clave_de(r.stem if nota else r.name)].append(r)
    rotos, ambiguos = [], []
    for r in sorted(x for lista in por_nombre.values() for x in lista if x.suffix == ".md"):
        if r.parts[0] in SIN_REVISAR:
            continue
        en_codigo = False
        texto = COMENTARIO.sub(lambda m: "\n" * m[0].count("\n"), (vault / r).read_text(encoding="utf-8", errors="replace"))
        for n, linea in enumerate(texto.splitlines(), 1):
            if CERCO.match(linea):
                en_codigo = not en_codigo
            if en_codigo:
                continue
            for m in LINK.finditer(re.sub(r"`[^`]*`", "", linea)):
                # en una tabla el alias se escribe [[nota\|alias]]
                destino = re.split(r"[|#]", m[1])[0].strip().rstrip("\\").strip()
                clave = clave_de(re.sub(r"\.md$", "", destino))
                if not clave and "#" in m[1]:
                    continue  # [[#sección]] de la misma nota
                if "/" in clave:
                    if clave not in rutas:
                        rotos.append((r, n, destino))
                elif not por_nombre.get(clave):
                    rotos.append((r, n, destino))
                elif len(por_nombre[clave]) > 1:
                    ambiguos.append((r, n, destino))
    return rotos, ambiguos


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vault", type=Path, default=Path(__file__).resolve().parents[2])
    vault = ap.parse_args().vault.expanduser().resolve()
    if not vault.is_dir():
        ap.error(f"no existe {vault}")
    rotos, ambiguos = revisar(vault)
    for r, n, d in rotos:
        print(f"{r}:{n} -> [[{d}]]")
    for r, n, d in ambiguos:
        print(f"AMBIGUO {r}:{n} -> [[{d}]]")
    print(f"rotos: {len(rotos)} | ambiguos: {len(ambiguos)}")
    return 1 if rotos else 0


if __name__ == "__main__":
    sys.exit(main())
