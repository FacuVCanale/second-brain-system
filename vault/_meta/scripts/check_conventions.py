#!/usr/bin/env python3
"""Keeps the conventions short.

A convention is the current rule in 1 to 3 lines, with its why and the link to the lesson that keeps the cases.

    python3 _meta/scripts/check_conventions.py     checks them all; exits with 1 if any of them fails
    ... --hook                                     Claude Code PostToolUse hook: reads from stdin what was edited and, if
                                                   that convention fails, exits with 2 and tells the agent what to move
"""
import json
import re
import sys
from pathlib import Path

VAULT = Path(__file__).resolve().parents[2]
FOLDER = "Brain/Conventions"
MAX_BYTES, MAX_LINE = 24_000, 1_100
EXTRA = [
    (re.compile(r"\b(?:Cases?|Casos?)\b(?!\s*→|-)"), "holds a case"),  # in Spanish too: from here there's no vocabulary.json to read
    (re.compile(r'\*"[^"]+"\*|\*«[^»]+»\*'), "holds a quote"),
    (re.compile(r"\b20\d\d-\d\d-\d\d\b"), "holds a date"),
]
FIX = ("A convention is the current rule in 1 to 3 lines, with its why in one sentence and the link to its lesson. The case, "
       "the quote and the date go in Brain/Lessons/ (the `lesson` template, or the lesson that already exists), and what stays here is "
       "`→ [[lesson]]`.")


def problems(note):
    text = note.read_text(encoding="utf-8", errors="replace")
    size = len(text.encode())
    found = [f"it is {size} bytes and the cap is {MAX_BYTES}"] if size > MAX_BYTES else []
    body = re.sub(r"\A---\n.*?\n---\n", lambda m: "\n" * m[0].count("\n"), text, flags=re.S)
    for n, line in enumerate(body.splitlines(), 1):
        if len(line) > MAX_LINE:
            found.append(f"L{n}: it has {len(line)} characters and the cap per rule is {MAX_LINE}")
        found += [f"L{n}: {what} ({m[0][:40]!r})" for rx, what in EXTRA for m in [rx.search(line)] if m]
    return found


def edited(tool_input, notes):
    """The conventions the tool's input names: the path of Edit or Write, or the one of the vault's MCP."""
    values = [str(v) for k, v in tool_input.items() if k in ("file_path", "path")] if isinstance(tool_input, dict) else []
    return [n for n in notes if any(re.sub(r"\.md$", "", v).endswith(f"{FOLDER}/{n.stem}") for v in values)]


def main():
    hook = "--hook" in sys.argv[1:]
    notes = [n for n in sorted((VAULT / FOLDER).glob("*.md")) if n.name != "_index.md"]
    if hook:
        try:
            notes = edited(json.load(sys.stdin).get("tool_input"), notes)
        except (ValueError, AttributeError):
            return 0
    bad = {n.stem: p for n in notes for p in [problems(n)] if p}
    if not bad:
        if not hook:
            print(f"ok: {len(notes)} conventions")
        return 0
    message = "\n".join(f"{FOLDER}/{n}.md:\n  - " + "\n  - ".join(p) for n, p in bad.items()) + "\n" + FIX
    print(message, file=sys.stderr if hook else sys.stdout)
    return 2 if hook else 1


if __name__ == "__main__":
    sys.exit(main())
