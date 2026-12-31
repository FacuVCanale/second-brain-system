# /// script
# requires-python = ">=3.9"
# dependencies = ["uharfbuzz", "fonttools"]
# ///
"""Draws the README figure: docs/img/system.<lang>.<theme>[.mobile].svg

Run it with `uv run scripts/build-figures.py`. It needs the Latin Modern fonts (they come with TeX Live;
otherwise set LM_DIR=<folder with the .otf files>). Text is drawn as outlines, so it looks the same everywhere.
"""
import os
import subprocess
from html import escape
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

OUT = Path(__file__).resolve().parent.parent / "docs" / "img"
FONTS = {"r": "lmroman10-regular.otf", "b": "lmroman10-bold.otf", "i": "lmroman10-italic.otf", "m": "lmmono10-regular.otf"}

# Each source keeps its colour all the way to the answer.
FILL = {"meeting": "#d0dff2", "chat": "#d5e8ce", "mail": "#fbe5cd", "calendar": "#e6dcf2"}
LINE = {"meeting": "#5b84b8", "chat": "#6a9a58", "mail": "#cf8f45", "calendar": "#9478bd"}
INK = "#1e1e20"
THEMES = {
    "light": {"text": "#1f2328", "soft": "#59636e", "edge": "#3c3c3c", "panel": "#ffffff", "box": "#f6f8fa", "card": "#3c3c3c"},
    "dark": {"text": "#e6edf3", "soft": "#9aa4af", "edge": "#8b949e", "panel": "#0d1117", "box": "#161b22", "card": "none"},
}
TEXT = {
    "en": {
        "title": "Four pieces of information come in through one door, each is filed as something to know or something to do, and one question returns a single answer.",
        "heads": ["Scattered information", "One system", "One answer"],
        "cards": [("meeting", "Meeting", "“We need the export in CSV.”"),
                  ("chat", "WhatsApp, from Ana", "“OK, the demo is on Thursday.”"),
                  ("mail", "Email, you to Ana", "“I’ll send the quote before the demo.”"),
                  ("calendar", "Calendar", "Aurora demo, Wednesday 10:00")],
        "know": ("To know", "vault"), "do": ("To do", "planner"),
        "nodes": ["Acme Corp", "Aurora", "Ana Pérez"],
        "facts": [("chat", "Demo: Thursday"), ("calendar", "Calendar says Wednesday"), ("meeting", "Export: CSV")],
        "task": ("mail", "Send Ana the quote before Thursday"),
        "ask": "“How is everything going?”",
        "answer": [(None, "The Aurora demo moved to"), ("chat", "Thursday."), (None, "Your calendar still says"), ("calendar", "Wednesday."),
                   (None, "Before the demo you owe Ana the"), ("mail", "quote."), (None, "Acme wants the export in"), ("meeting", "CSV.")],
    },
    "es": {
        "title": "Cuatro pedazos de información entran por una sola puerta, cada uno queda anotado como algo para saber o algo para hacer, y una pregunta devuelve una sola respuesta.",
        "heads": ["Información suelta", "Un solo sistema", "Una sola respuesta"],
        "cards": [("meeting", "Reunión", "«Necesitamos el export en CSV.»"),
                  ("chat", "WhatsApp, de Ana", "«Listo, la demo es el jueves.»"),
                  ("mail", "Mail, de vos a Ana", "«Te paso el presupuesto antes de la demo.»"),
                  ("calendar", "Calendario", "Demo de Aurora, miércoles 10:00")],
        "know": ("Para saber", "vault"), "do": ("Para hacer", "planner"),
        "nodes": ["Acme Corp", "Aurora", "Ana Pérez"],
        "facts": [("chat", "Demo: jueves"), ("calendar", "El calendario dice miércoles"), ("meeting", "Export: CSV")],
        "task": ("mail", "Mandar presupuesto a Ana antes del jueves"),
        "ask": "«¿Cómo viene todo?»",
        "answer": [(None, "La demo de Aurora pasó al"), ("chat", "jueves."), (None, "Tu calendario todavía dice"), ("calendar", "miércoles."),
                   (None, "Antes de la demo le debés a Ana el"), ("mail", "presupuesto."), (None, "Acme quiere el export en"), ("meeting", "CSV.")],
    },
}


def font_path(name):
    if folder := os.environ.get("LM_DIR"):
        return Path(folder) / name
    return Path(subprocess.run(["kpsewhich", name], capture_output=True, text=True, check=True).stdout.strip())


class Font:
    def __init__(self, key):
        path = font_path(FONTS[key])
        self.key, self.hb = key, hb.Font(hb.Face(path.read_bytes()))
        tt = TTFont(path)
        self.upem, self.names, self.set = tt["head"].unitsPerEm, tt.getGlyphOrder(), tt.getGlyphSet()

    def shape(self, text):
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(self.hb, buf, {"kern": True, "liga": True})
        return [(i.codepoint, p.x_advance) for i, p in zip(buf.glyph_infos, buf.glyph_positions)]

    def width(self, text, size):
        return sum(a for _, a in self.shape(text)) * size / self.upem


F = {k: Font(k) for k in FONTS}


class Svg:
    def __init__(self, theme):
        self.t, self.body, self.glyphs = THEMES[theme], [], {}

    def add(self, s):
        self.body.append(s)

    def text(self, x, y, s, size, font="r", fill=None, anchor="start"):
        f, k = F[font], size / F[font].upem
        x -= {"start": 0, "middle": .5, "end": 1}[anchor] * f.width(s, size)
        out, pos = [], 0
        for gid, adv in f.shape(s):
            pen = SVGPathPen(f.set, ntos=lambda v: str(round(v)))
            f.set[f.names[gid]].draw(pen)
            if d := pen.getCommands():
                self.glyphs[f"{font}{gid}"] = d
                out.append(f'<use href="#{font}{gid}" x="{round(pos)}"/>')
            pos += adv
        self.add(f'<g transform="translate({x:.1f} {y:.1f}) scale({k:.5f} {-k:.5f})" fill="{fill or self.t["text"]}">{"".join(out)}</g>')

    def rect(self, x, y, w, h, fill, stroke="none", r=5, extra=""):
        self.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{r}" fill="{fill}" stroke="{stroke}"{extra}/>')

    def path(self, d, stroke, width=1.4):
        self.add(f'<path d="{d}" fill="none" stroke="{stroke}" stroke-width="{width}" stroke-linecap="round"/>')

    def arrow(self, x, y, down=False):
        turn = " rotate(90)" if down else ""
        self.add(f'<path transform="translate({x:.1f} {y:.1f}){turn}" d="M0 0L-8 -4V4Z" fill="{self.t["edge"]}"/>')

    def save(self, name, w, h, title):
        defs = "".join(f'<path id="{k}" d="{d}"/>' for k, d in self.glyphs.items())
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h:.0f}" width="{w}" height="{h:.0f}" role="img">'
               f"<title>{escape(title)}</title><defs>{defs}</defs>{''.join(self.body)}</svg>\n")
        (OUT / name).write_text(svg, encoding="utf-8")


def wrap(text, size, width, font="r"):
    lines = [""]
    for word in text.split():
        test = f"{lines[-1]} {word}".strip()
        if lines[-1] and F[font].width(test, size) > width:
            lines.append(word)
        else:
            lines[-1] = test
    return lines


def balance(text, size, width):
    """Same number of lines as wrap(), but even: no word left alone on the last one."""
    n = len(wrap(text, size, width))
    while len(wrap(text, size, width - 2)) == n and width > 40:
        width -= 2
    return wrap(text, size, width)


B, L = 15.5, 20  # body size and line height


def card(s, x, y, w, kind, label, quote, tilt=0):
    lines = balance(quote, B, w - 24)
    h = 36 + L * len(lines)
    s.add(f'<g transform="rotate({tilt} {x + w / 2:.1f} {y + h / 2:.1f})">')
    s.rect(x, y, w, h, FILL[kind], s.t["card"])
    s.text(x + 12, y + 21, label, 13.5, "b", INK)
    for i, line in enumerate(lines):
        s.text(x + 12, y + 41 + i * L, line, B, "r", INK)
    s.add("</g>")
    return h


def pill(s, cx, cy, label):
    w = F["m"].width(label, 14) + 20
    s.rect(cx - w / 2, cy - 13, w, 26, s.t["panel"], s.t["edge"], 13)
    s.text(cx, cy + 4.5, label, 14, "m", anchor="middle")
    return w


def chip(s, x, y, kind, text, size=B):
    s.rect(x, y - 14.5, F["r"].width(text, size) + 12, 20, FILL[kind], r=3)
    s.text(x + 6, y, text, size, "r", INK)


def system(s, x, y, w, t):
    """The box with the two halves. Returns its height."""
    task = balance(t["task"][1], B, w - 78)
    kh, dh = 191, 52 + 22 * len(task)
    h = kh + dh + 36
    s.rect(x, y, w, h, s.t["box"], s.t["edge"], 8)
    px, pw = x + 12, w - 24
    s.rect(px, y + 12, pw, kh, s.t["panel"], s.t["edge"], 5, ' stroke-opacity=".45"')
    s.text(px + 12, y + 33, t["know"][0], B, "b")
    s.text(px + pw - 12, y + 33, t["know"][1], 14.5, "i", s.t["soft"], "end")
    widths = [F["r"].width(n, 14.5) + 14 for n in t["nodes"]]
    gap = (pw - 24 - sum(widths)) / 2
    nx, ny = px + 12, y + 62
    s.path(f"M{nx + 5:.1f} {ny}H{px + pw - 17:.1f}", s.t["edge"], 1)
    for i, (n, nw) in enumerate(zip(t["nodes"], widths)):
        s.rect(nx, ny - 12, nw, 24, s.t["box"], s.t["edge"], 12)
        s.text(nx + nw / 2, ny + 4.8, n, 14.5, "r", anchor="middle")
        if i == 1:
            s.path(f"M{nx + nw / 2:.1f} {ny + 12}V{ny + 26}", s.t["edge"], 1)
        nx += nw + gap
    s.rect(px + 12, ny + 26, pw - 24, 100, s.t["box"], s.t["edge"], 5)
    for i, (kind, fact) in enumerate(t["facts"]):
        chip(s, px + 24, ny + 51 + i * 28, kind, fact)
    dy = y + kh + 24
    s.rect(px, dy, pw, dh, s.t["panel"], s.t["edge"], 5, ' stroke-opacity=".45"')
    s.text(px + 12, dy + 21, t["do"][0], B, "b")
    s.text(px + pw - 12, dy + 21, t["do"][1], 14.5, "i", s.t["soft"], "end")
    s.rect(px + 13, dy + 39, 13, 13, "none", s.t["text"], 2)
    for i, line in enumerate(task):
        chip(s, px + 34, dy + 51 + i * 22, t["task"][0], line)
    return h


def answer(s, x, y, w, t, size=B + 1, lead=26):
    """Question and answer, with each fact on the colour of its source. Returns the height."""
    s.rect(x, y, w, 36, s.t["panel"], s.t["edge"], 5)
    s.text(x + 14, y + 23, t["ask"], B, "i")
    space = F["r"].width(" ", size)
    words = [(k, word) for k, part in t["answer"] for word in part.split()]
    lines, cur = [[]], 0
    for i, (k, word) in enumerate(words):
        ww, first, last = F["r"].width(word, size), i and words[i - 1][0] != k, words[i + 1:i + 2] and words[i + 1][0] != k
        if lines[-1] and cur + ww > w - 28:
            lines.append([])
            cur = 0
        if k and first and lines[-1]:
            cur += 3
        lines[-1].append((k, word, cur, ww - (F["r"].width(".", size) if word.endswith(".") else 0)))
        cur += ww + space + (4 if k and last else 0)
    top, h = y + 48, 24 + lead * len(lines)
    s.rect(x, top, w, h, s.t["panel"], s.t["edge"], 5)
    for i, line in enumerate(lines):
        base = top + 30 + i * lead
        for kind in dict.fromkeys(k for k, *_ in line if k):
            same = [(a, a + b) for k, _, a, b in line if k == kind]
            s.rect(x + 14 + same[0][0] - 3, base - size * .95, same[-1][1] - same[0][0] + 6, size * 1.32, FILL[kind], r=3)
        for kind, word, a, _ in line:
            bare = word.rstrip(".") if kind else word
            s.text(x + 14 + a, base, bare, size, "r", INK if kind else None)
            if bare != word:
                s.text(x + 14 + a + F["r"].width(bare, size) + 3, base, ".", size)
    return 48 + h


def desktop(lang, theme):
    t, s = TEXT[lang], Svg(theme)
    w, top = 1008, 44
    c1, c2, c3 = (4, 218), (370, 294), (782, 222)
    probe = Svg(theme)
    sh = system(probe, 0, 0, c2[1], t)
    ah = answer(probe, 0, 0, c3[1], t, 17.5, 30)
    heights = [card(probe, 0, 0, c1[1] - 14, *c) for c in t["cards"]]
    for (x, cw), head in zip((c1, c2, c3), t["heads"]):
        s.text(x + cw / 2, 20, head, 17, "b", anchor="middle")
    gap = 11
    tall = max(sh, sum(heights) + 3 * gap)
    mid, box = top + tall / 2, top + (tall - sh) / 2
    pw = F["m"].width("/entrada", 14) + 20
    y, door = top + (tall - sum(heights) - 3 * gap) / 2, c2[0] - 24 - pw / 2
    places = []
    for i, (c, h) in enumerate(zip(t["cards"], heights)):
        places.append((c1[0] + (0, 14, 2, 12)[i], y, (-1.6, 1.3, -1.0, 1.7)[i], h))
        y += h + gap
    a, b = c1[0] + c1[1] + 6, door - pw / 2 + 4
    for i, ((x, cy, _, h), c) in enumerate(zip(places, t["cards"])):
        start, end = cy + h / 2, mid + (i - 1.5) * 5
        s.path(f"M{x + c1[1] - 18:.1f} {start:.1f}H{a}C{(a + b) / 2:.1f} {start:.1f} {(a + b) / 2:.1f} {end:.1f} {b:.1f} {end:.1f}", LINE[c[0]], 1.8)
    for (x, cy, tilt, _), c in zip(places, t["cards"]):
        card(s, x, cy, c1[1] - 14, *c, tilt)
    s.path(f"M{door + pw / 2:.1f} {mid:.1f}H{c2[0] - 9}", s.t["edge"])
    s.arrow(c2[0] - 2, mid)
    pill(s, door, mid, "/entrada")
    system(s, c2[0], box, c2[1], t)
    out = (c2[0] + c2[1] + c3[0]) / 2
    s.path(f"M{c2[0] + c2[1] + 2} {mid:.1f}H{c3[0] - 9}", s.t["edge"])
    s.arrow(c3[0] - 2, mid)
    pill(s, out, mid, "/panorama")
    answer(s, c3[0], mid - ah / 2, c3[1], t, 17.5, 30)
    s.save(f"system.{lang}.{theme}.svg", w, top + tall + 8, t["title"])


def mobile(lang, theme):
    t, s = TEXT[lang], Svg(theme)
    w, x, cw, y = 400, 12, 376, 20
    s.text(w / 2, y, t["heads"][0], 18, "b", anchor="middle")
    y += 18
    for i, c in enumerate(t["cards"]):
        y += card(s, (12, 40, 18, 46)[i], y, 342, *c, (-1.0, .8, -.7, 1.0)[i]) + 10
    for head, command, draw in ((t["heads"][1], "/entrada", system), (t["heads"][2], "/panorama", answer)):
        s.path(f"M{w / 2} {y + 2}V{y + 53}", s.t["edge"])
        s.arrow(w / 2, y + 60, down=True)
        pill(s, w / 2, y + 26, command)
        s.text(w / 2, y + 82, head, 18, "b", anchor="middle")
        y += 98
        y += draw(s, x, y, cw, t) + 8
    s.save(f"system.{lang}.{theme}.mobile.svg", w, y, t["title"])


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for lang in TEXT:
        for theme in THEMES:
            desktop(lang, theme)
            mobile(lang, theme)
    print(*sorted(p.name for p in OUT.glob("system.*.svg")), sep="\n")
