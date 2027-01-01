"""The words the scripts look for in the user's data: the English ones, and the ones vocabulary.json accepts as the same."""
import json
import re
from pathlib import Path

WORDS = json.loads((Path(__file__).resolve().parents[1] / "vocabulary.json").read_text(encoding="utf-8"))


def words(section, word):
    """The word and every other one read as the same thing."""
    return [word, *WORDS[section][word]]


def alt(section, *names):
    """A regex group that matches any of those words, whatever the language: alt("tasks", "due") → (?:vence|due)."""
    every = {w for n in names for w in words(section, n)}
    return "(?:" + "|".join(re.escape(w) for w in sorted(every, key=lambda w: (-len(w), w))) + ")"


def canon(section, word):
    """The English word for one in the user's language. One that isn't listed comes back as it was."""
    return next((k for k, others in WORDS[section].items() if word == k or word in others), word)


def canon_keys(section, d):
    """The same dict with its own keys in English. Nested ones are left alone: they may be the user's."""
    return {canon(section, k): v for k, v in d.items()}
