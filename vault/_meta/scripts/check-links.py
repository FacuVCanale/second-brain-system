#!/usr/bin/env python3
"""Looks for broken or ambiguous wikilinks in the vault.

    python3 _meta/scripts/check-links.py [--vault ~/second-brain]

A link without a path resolves by file name, like in Obsidian; with a path, from the vault's root. It doesn't look at code
blocks, comments or templates. Exits with 1 if any is broken; an ambiguous one (two notes with the same name) is only reported.
"""
import argparse
import os
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

OUTSIDE = {".git", ".obsidian", ".trash", "node_modules", "life-planner"}
NOT_CHECKED = {"Templates"}  # they hold example links
LINK = re.compile(r"!?\[\[([^\]\n]+?)\]\]")
FENCE = re.compile(r"^\s*(```|~~~)")
COMMENT = re.compile(r"<!--.*?-->", re.S)


def key_of(text):
    """Lowercase, and with accents written one way only: a Mac disk can store them in two."""
    return unicodedata.normalize("NFC", str(text)).lower()


def files(vault):
    for folder, subs, names in os.walk(vault):
        subs[:] = [s for s in subs if s not in OUTSIDE]
        for n in names:
            if Path(folder, n).exists():  # a broken link isn't a note
                yield Path(folder, n).relative_to(vault)


def check(vault):
    paths, by_name = set(), defaultdict(list)
    for r in files(vault):
        note = r.suffix == ".md"
        paths.add(key_of((r.with_suffix("") if note else r).as_posix()))
        by_name[key_of(r.stem if note else r.name)].append(r)
    broken, ambiguous = [], []
    for r in sorted(x for found in by_name.values() for x in found if x.suffix == ".md"):
        if r.parts[0] in NOT_CHECKED:
            continue
        in_code = False
        text = COMMENT.sub(lambda m: "\n" * m[0].count("\n"), (vault / r).read_text(encoding="utf-8", errors="replace"))
        for n, line in enumerate(text.splitlines(), 1):
            if FENCE.match(line):
                in_code = not in_code
            if in_code:
                continue
            for m in LINK.finditer(re.sub(r"`[^`]*`", "", line)):
                # in a table the alias is written [[note\|alias]]
                target = re.split(r"[|#]", m[1])[0].strip().rstrip("\\").strip()
                key = key_of(re.sub(r"\.md$", "", target))
                if not key and "#" in m[1]:
                    continue  # [[#section]] of the same note
                if "/" in key:
                    if key not in paths:
                        broken.append((r, n, target))
                elif not by_name.get(key):
                    broken.append((r, n, target))
                elif len(by_name[key]) > 1:
                    ambiguous.append((r, n, target))
    return broken, ambiguous


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vault", type=Path, default=Path(__file__).resolve().parents[2])
    vault = ap.parse_args().vault.expanduser().resolve()
    if not vault.is_dir():
        ap.error(f"{vault} doesn't exist")
    broken, ambiguous = check(vault)
    for r, n, d in broken:
        print(f"{r}:{n} -> [[{d}]]")
    for r, n, d in ambiguous:
        print(f"AMBIGUOUS {r}:{n} -> [[{d}]]")
    print(f"broken: {len(broken)} | ambiguous: {len(ambiguous)}")
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main())
