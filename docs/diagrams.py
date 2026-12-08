"""Draw the diagrams, light and dark, in the design standard (docs/design.md), and render them to
PNG in docs/img/ with headless Chrome, so the fonts are part of the image.

    uv run python docs/diagrams.py
"""

from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

DOCS = Path(__file__).parent
OUT = Path(tempfile.mkdtemp(prefix="kf-diagrams-"))
IMG = DOCS / "img"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
FONTS = ("https://fonts.googleapis.com/css2?family=Fustat:wght@400;500;600;700&family=Instrument+Serif"
         "&family=IBM+Plex+Mono:wght@400;500;600&display=swap")
DISPLAY = "'Instrument Serif', Georgia, serif"
BODY = "Fustat, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "'IBM Plex Mono', Menlo, monospace"
THEMES = {
    "light": dict(bg="#f2f0ed", card="#fbfaf8", line="#e3dfda", text="#3b3835", ink="#2a2826", mut="#8e8983",
                  acc="#e08a68", acc_soft="#fae3d8"),
    "dark": dict(bg="#242220", card="#2f2d2b", line="#45423e", text="#ece7e1", ink="#fbf6f0", mut="#a39d96",
                 acc="#eda287", acc_soft="#4a3329"),
}


def icon_path(name: str) -> str:
    return re.search(r'<path d="([^"]+)"', (DOCS / "icons" / f"{name}.svg").read_text()).group(1)


class Svg:
    def __init__(self, w: int, h: int, theme: str):
        self.w, self.h, self.c, self.n = w, h, THEMES[theme], 0
        self.parts = [f'<rect width="{w}" height="{h}" rx="18" fill="{self.c["bg"]}"/>']

    def card(self, x, y, w, h, fill=None, stroke=None, dashed=False, r=14, width=1.5):
        dash = ' stroke-dasharray="6 5"' if dashed else ""
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill or self.c["card"]}" '
                          f'stroke="{stroke or self.c["line"]}" stroke-width="{width}"{dash}/>')

    def text(self, s, x, y, size=16, col=None, weight=400, anchor="start"):
        """Labels in capitals use the mono face, titles the display serif, the rest the body face."""
        if s.isupper() and len(s) > 3:
            font, size, weight = MONO, size - 1, 500
        elif weight >= 700 and size >= 19:
            font, size, weight = DISPLAY, size * 1.3, 400
        else:
            font = BODY
        self.parts.append(f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size:.0f}" font-weight="{weight}" '
                          f'fill="{col or self.c["text"]}" text-anchor="{anchor}">{escape(s)}</text>')

    def lines(self, rows, x, y, size=15, col=None, gap=21):
        for i, row in enumerate(rows):
            self.text(row, x, y + i * gap, size, col or self.c["mut"])

    def logo(self, name, x, y, size=20, col=None):
        col = col or self.c["text"]
        if name == "codex":  # no official mark in the icon set: a plain terminal glyph
            self.parts.append(f'<rect x="{x}" y="{y + 2}" width="{size}" height="{size - 4}" rx="4" fill="none" '
                              f'stroke="{col}" stroke-width="1.8"/>')
            self.text(">_", x + size / 2, y + size - 7, size * 0.48, col, 700, "middle")
            return
        self.parts.append(f'<path transform="translate({x},{y}) scale({size / 24})" d="{icon_path(name)}" fill="{col}"/>')

    def chip(self, label, x, y, logo=None):
        w = 14 + (28 if logo else 0) + len(label) * 9 + 14
        self.card(x, y, w, 36, fill=self.c["bg"], r=18)
        if logo:
            self.logo(logo, x + 13, y + 8, 20)
        self.text(label, x + 14 + (28 if logo else 0), y + 24, 16, self.c["text"], 600)

    def num(self, n, x, y, acc=False):
        self.parts.append(f'<circle cx="{x}" cy="{y}" r="15" fill="{self.c["acc"] if acc else self.c["text"]}"/>')
        self.text(str(n), x, y + 5.5, 15, "#ffffff" if acc else self.c["card"], 700, "middle")

    def arrow(self, d, col=None, dashed=False):
        col = col or self.c["mut"]
        self.n += 1
        dash = ' stroke-dasharray="6 5"' if dashed else ""
        self.parts.append(f'<defs><marker id="m{self.n}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" '
                          f'markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{col}"/>'
                          f'</marker></defs><path d="{d}" fill="none" stroke="{col}" stroke-width="2"{dash} '
                          f'marker-end="url(#m{self.n})"/>')

    def save(self, name):
        (OUT / name).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" '
                                f'width="{self.w}" height="{self.h}">' + "".join(self.parts) + "</svg>\n")


LC = dict(bg="#f2f0ed", wrap="#ebe8e3", wrap_line="#e3dfda", inner="#f7f5f2", ink="#2a2826", sub="#7d7873",
          arrow="#6b6560", blue=("#ece6f3", "#b3a1d1"), purple=("#f1ebe1", "#cdb796"), green=("#e6eee2", "#9bb68f"),
          peach=("#fae3d8", "#e08a68"), solid="#e08a68", white=("#fbfaf8", "#e3dfda"))
SANS = "Fustat, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"


class Plain:
    """A light, boxes-in-boxes diagram in the style of LangChain's own blog figures."""

    def __init__(self, w, h):
        self.w, self.h, self.parts, self.n = w, h, [f'<rect width="{w}" height="{h}" fill="{LC["bg"]}"/>'], 0

    def box(self, x, y, w, h, kind="white", r=16, width=2, dashed=False):
        fill, stroke = LC[kind] if isinstance(LC[kind], tuple) else (LC[kind], LC["wrap_line"])
        dash = ' stroke-dasharray="8 6"' if dashed else ""
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" '
                          f'stroke-width="{width}"{dash}/>')

    def text(self, t, x, y, size=22, col=None, weight=400, anchor="middle"):
        self.parts.append(f'<text x="{x}" y="{y}" font-family="{SANS}" font-size="{size}" font-weight="{weight}" '
                          f'fill="{col or LC["ink"]}" text-anchor="{anchor}">{escape(t)}</text>')

    def label(self, x, y, w, h, title, sub="", kind="white", dashed=False, size=23):
        self.box(x, y, w, h, kind, dashed=dashed)
        lines = sub.split("\n") if sub else []
        top = y + h / 2 - (len(lines) * 13) + 8
        self.text(title, x + w / 2, top, size, LC["ink"], 500)
        for k, line in enumerate(lines):
            self.text(line, x + w / 2, top + 30 + k * 24, 17, LC["sub"])

    def chip(self, t, x, y, w, kind="white", h=40):
        self.box(x, y, w, h, kind, r=10, width=1.5)
        self.text(t, x + w / 2, y + h / 2 + 6, 17, LC["ink"])

    def arrow(self, d, label="", lx=0, ly=0):
        self.n += 1
        self.parts.append(f'<defs><marker id="p{self.n}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" '
                          f'markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{LC["arrow"]}"/>'
                          f'</marker></defs><path d="{d}" fill="none" stroke="{LC["arrow"]}" stroke-width="2.2" '
                          f'marker-end="url(#p{self.n})"/>')
        if label:
            self.text(label, lx, ly, 16, LC["sub"])

    def save(self, name):
        (OUT / name).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" '
                                f'width="{self.w}" height="{self.h}">' + "".join(self.parts) + "</svg>\n")






def plain_logo(s, name, x, y, size=22):
    if name == "codex":
        s.parts.append(f'<rect x="{x}" y="{y + 2}" width="{size}" height="{size - 4}" rx="4" fill="none" '
                       f'stroke="{LC["ink"]}" stroke-width="1.8"/>')
        s.text(">_", x + size / 2, y + size - 7, size * 0.45, LC["ink"], 700)
        return
    s.parts.append(f'<path transform="translate({x},{y}) scale({size / 24})" d="{icon_path(name)}" fill="{LC["ink"]}"/>')








def mono(s, t, x, y, size=14, col=None, anchor="start"):
    s.parts.append(f'<text x="{x}" y="{y}" font-family="IBM Plex Mono, Menlo, monospace" font-size="{size}" '
                   f'fill="{col or LC["sub"]}" text-anchor="{anchor}">{escape(t)}</text>')


def product(s, x, y, brand, name, size=20, col=None):
    """LangChain's own way of naming a product: their mark, the brand in bold, the product in regular."""
    col = col or LC["ink"]
    s.parts.append(f'<path transform="translate({x},{y - size + 2}) scale({size / 24})" d="{icon_path("langchain")}" '
                   f'fill="{col}"/>')
    s.parts.append(f'<text x="{x + size + 10}" y="{y}" font-family="{SANS}" font-size="{size}" fill="{col}">'
                   f'<tspan font-weight="700">{escape(brand)}</tspan> {escape(name)}</text>')


def n(s, k, x, y):
    s.parts.append(f'<circle cx="{x}" cy="{y}" r="14" fill="{LC["solid"]}"/>')
    s.text(str(k), x, y + 5, 15, "#ffffff", 700)


def solid(s, x, y, w, h, r=10):
    s.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{LC["solid"]}"/>')


def heading(s, y, title, note=""):
    s.box(30, y, 1540, 0, "inner")
    s.text(title, 50, y + 42, 23, LC["ink"], 600, "start")
    if note:
        s.text(note, 1550, y + 42, 15, LC["sub"], 400, "end")


def part(s, x, y, w, title, note, mono_note=False):
    s.box(x, y, w, 56, "white", r=10, width=1.5)
    s.text(title, x + 18, y + 35, 17, LC["ink"], 600, "start")
    if mono_note:
        mono(s, note, x + w - 16, y + 35, 13, anchor="end")
    else:
        s.text(note, x + w - 16, y + 35, 15, LC["sub"], 400, "end")


def chip(s, t, x, y, w, kind="white"):
    s.box(x, y, w, 44, kind, r=22, width=1.5)
    s.text(t, x + w / 2, y + 28, 16, LC["ink"], 500)


def save_both(s, name):
    """One light picture, also used for dark mode."""
    s.save(f"{name}-light.svg")
    s.save(f"{name}-dark.svg")


def rings(s, x, y, w, h, labels, step=24, gap=70):
    """Tiers drawn as nested boxes, outermost first."""
    for k, (name, who) in enumerate(labels):
        bx, by = x + k * step, y + k * gap
        s.box(bx, by, w - 2 * k * step, h - k * (gap + step), "white" if k % 2 == 0 else "inner", r=16, width=1.5)
        s.text(name, bx + 18, by + 34, 18, LC["ink"], 600, "start")
        s.text(who, bx + w - 2 * k * step - 18, by + 34, 15, LC["sub"], 400, "end")


def architecture(theme):
    """The whole system in four layers: a chat, the nightly run with its test, Context Hub with the
    tiers and what each tier holds, then approval and loading back into every agent."""
    if theme != "light":
        return
    s = Plain(1600, 1640)
    product(s, 34, 62, "LangChain", "knowledge factory", 28)

    # during a chat
    s.box(30, 100, 1540, 210, "inner", r=24)
    s.text("During a chat", 50, 142, 23, LC["ink"], 600, "start")
    s.box(50, 165, 290, 120, "white")
    for k, (logo, name) in enumerate([("claude", "Claude Code"), ("codex", "Codex"), ("opencode", "OpenCode")]):
        plain_logo(s, logo, 70, 184 + k * 30, 19)
        s.text(name, 100, 199 + k * 30, 16, LC["ink"], 400, "start")
    s.box(380, 165, 740, 120, "white")
    s.text("Agent tools", 400, 200, 18, LC["ink"], 600, "start")
    for k, t in enumerate(["recall", "remember", "flag", "approve"]):
        chip(s, t, 400 + k * 175, 220, 155, "blue")
    s.box(1160, 165, 390, 120, "peach")
    product(s, 1180, 214, "LangSmith", "Tracing", 20)
    s.text("every chat and flag", 1182, 254, 16, LC["sub"], 400, "start")
    s.arrow("M340,225 L376,225")
    s.arrow("M1120,225 L1156,225")

    # every night
    s.box(30, 350, 1540, 470, "inner", r=24)
    s.text("Every night", 50, 392, 23, LC["ink"], 600, "start")
    s.text("on your machine or as a Managed Deep Agent", 1550, 392, 15, LC["sub"], 400, "end")
    s.arrow("M1355,285 L1355,326 L285,326 L285,416")
    s.box(50, 420, 260, 130, "peach")
    n(s, 1, 76, 452)
    s.text("Catch", 100, 459, 21, LC["ink"], 600, "start")
    s.text("a reader agent finds", 70, 498, 15, LC["sub"], 400, "start")
    s.text("where agents fell short", 70, 520, 15, LC["sub"], 400, "start")
    s.box(50, 580, 260, 110, "white", dashed=True)
    s.text("Your sources", 70, 610, 17, LC["ink"], 600, "start")
    for k, (logo, name) in enumerate([("notion", "Notion"), ("github", "GitHub"), ("googledrive", "Drive"),
                                      ("modelcontextprotocol", "MCP")]):
        plain_logo(s, logo, 70 + (k % 2) * 115, 626 + (k // 2) * 32, 18)
        s.text(name, 96 + (k % 2) * 115, 641 + (k // 2) * 32, 15, LC["ink"], 400, "start")
    s.box(350, 420, 340, 130, "blue")
    n(s, 2, 376, 452)
    s.text("Curate", 400, 459, 21, LC["ink"], 600, "start")
    solid(s, 372, 482, 296, 44)
    product(s, 392, 511, "Deep", "Agents", 17, "#ffffff")
    s.arrow("M310,485 L346,485")
    s.arrow("M310,635 L520,635 L520,554")
    s.box(740, 420, 270, 80, "green")
    s.text("Knowledge", 760, 452, 19, LC["ink"], 600, "start")
    s.text("a way of doing work", 760, 480, 15, LC["sub"], 400, "start")
    s.box(740, 520, 270, 80, "blue")
    s.text("Memory note", 760, 552, 19, LC["ink"], 600, "start")
    s.text("a preference or event", 760, 580, 15, LC["sub"], 400, "start")
    s.box(740, 620, 270, 50, "white", dashed=True)
    s.text("Dropped: one-offs", 760, 651, 15, LC["sub"], 400, "start")
    s.arrow("M690,460 L736,460")
    s.arrow("M712,460 L712,560 L736,560")
    s.arrow("M712,560 L712,645 L736,645")
    solid(s, 740, 700, 270, 60, 30)
    product(s, 764, 738, "LangMem", "dreaming", 18, "#ffffff")
    s.box(1050, 410, 500, 390, "purple", r=20)
    n(s, 3, 1076, 442)
    s.text("Prove", 1100, 449, 21, LC["ink"], 600, "start")
    product(s, 1310, 449, "LangSmith", "Experiments", 16)
    for k, (t, w) in enumerate([("Dataset", "past chats"), ("Replay", "old vs new, 3 runs"),
                                ("Judge", "yes or no")]):
        part(s, 1070, 470 + k * 70, 460, t, w)
        if k < 2:
            s.arrow(f"M1300,{526 + k * 70} L1300,{536 + k * 70}")
    s.arrow("M1300,666 L1300,676")
    for k, (kind, t) in enumerate([("green", "Better → staging"), ("white", "Same → you decide"),
                                   ("peach", "Worse → roll back"), ("white", "Costly → asks first")]):
        chip(s, t, 1070 + (k % 2) * 235, 682 + (k // 2) * 54, 225, kind)
    s.arrow("M1010,460 L1046,460")

    # context hub
    s.box(30, 860, 1540, 520, "inner", r=24)
    product(s, 50, 904, "LangSmith", "Context Hub", 23)
    s.arrow("M875,760 L875,936")
    s.arrow("M1300,800 L1300,936")
    rings(s, 50, 940, 400, 420, [("Company", "everyone"), ("Team", "members"), ("Person", "its owner"),
                                 ("Agent", "one agent")], 22, 76)
    s.text("an agent reads", 250, 1244, 15, LC["sub"])
    s.text("every tier around it", 250, 1266, 15, LC["sub"])
    s.box(480, 940, 520, 420, "blue")
    s.text("Memory", 500, 976, 21, LC["ink"], 600, "start")
    s.text("each tier · recalled, not tested", 980, 976, 15, LC["sub"], 400, "end")
    for k, (t, w) in enumerate([("Profile", "preferences"), ("Facts", "stays true"),
                                ("Past sessions", "what worked"), ("Notes", "new today")]):
        part(s, 500, 1000 + k * 68, 480, t, w)
    s.text("Profile preferences also load into instructions.", 500, 1300, 15, LC["sub"], 400, "start")
    s.box(1030, 940, 520, 420, "green")
    s.text("Knowledge", 1050, 976, 21, LC["ink"], 600, "start")
    s.text("each tier · tested", 1530, 976, 15, LC["sub"], 400, "end")
    for k, (t, w) in enumerate([("Workflows", "skills/<work>/SKILL.md"), ("Domains", "domain/<area>.md"),
                                ("Standard work", "skills/standard-work/"), ("Goals", "goals.md")]):
        part(s, 1050, 1000 + k * 68, 480, t, w, True)
    for k, t in enumerate(["latest", "staging", "production"]):
        chip(s, t, 1050 + k * 165, 1284, 135)
        if k < 2:
            s.arrow(f"M{1185 + k * 165},1306 L{1211 + k * 165},1306")

    # approve and load
    s.box(480, 1420, 420, 96, "purple")
    n(s, 4, 506, 1454)
    s.text("Approve", 530, 1461, 21, LC["ink"], 600, "start")
    s.text("staging → production", 506, 1494, 15, LC["sub"], 400, "start")
    s.box(940, 1420, 610, 96, "green")
    n(s, 5, 966, 1454)
    s.text("Load", 990, 1461, 21, LC["ink"], 600, "start")
    s.text("into CLAUDE.md, AGENTS.md and skills", 966, 1494, 15, LC["sub"], 400, "start")
    s.arrow("M1290,1360 L1290,1390 L690,1390 L690,1416")
    s.arrow("M900,1468 L936,1468")
    s.arrow("M1245,1516 L1245,1550 L14,1550 L14,225 L46,225")
    for k, (kind, t) in enumerate([("peach", "Andon: catch"), ("blue", "Kaizen: curate"),
                                   ("purple", "Jidoka: prove, approve"), ("green", "Yokoten: share")]):
        x = 330 + k * 250
        s.box(x, 1588, 22, 22, kind, r=5, width=1.5)
        s.text(t, x + 32, 1606, 17, LC["ink"], 400, "start")
    save_both(s, "architecture")


def curator(theme):
    """Inside the curator: what it reads, its five steps, how a diagnosis picks the kind of fix,
    and the checks in code that every write must pass."""
    if theme != "light":
        return
    s = Plain(1600, 900)
    # what it reads
    s.box(30, 30, 330, 600, "inner", r=20)
    s.text("Reads", 52, 70, 20, LC["ink"], 600, "start")
    s.box(50, 90, 290, 170, "peach", r=14, width=1.5)
    product(s, 66, 124, "LangSmith", "Tracing", 17)
    s.text("moments a reader agent found:", 66, 156, 14, LC["sub"], 400, "start")
    for k, t in enumerate(["corrections", "repeats", "preferences", "flags", "thumbs-down"]):
        s.box(64 + (k % 3) * 92, 170 + (k // 3) * 40, 88, 30, "white", r=15, width=1)
        s.text(t, 108 + (k % 3) * 92, 190 + (k // 3) * 40, 12.5, LC["ink"])
    s.box(50, 280, 290, 120, "white", r=14, width=1.5)
    s.text("Where work lives", 66, 310, 16, LC["ink"], 600, "start")
    for k, (logo, name) in enumerate([("notion", "Notion"), ("github", "GitHub"), ("googledrive", "Drive"),
                                      ("modelcontextprotocol", "MCP")]):
        plain_logo(s, logo, 66 + (k % 2) * 130, 326 + (k // 2) * 32, 18)
        s.text(name, 92 + (k % 2) * 130, 341 + (k // 2) * 32, 15, LC["ink"], 400, "start")
    s.box(50, 420, 290, 90, "green", r=14, width=1.5)
    s.text("Knowledge it has", 66, 450, 16, LC["ink"], 600, "start")
    s.text("and how often agents open it", 66, 476, 14, LC["sub"], 400, "start")
    s.box(50, 524, 290, 90, "blue", r=14, width=1.5)
    s.text("Memory per tier", 66, 554, 16, LC["ink"], 600, "start")
    s.text("profile, facts, past sessions", 66, 580, 14, LC["sub"], 400, "start")
    s.arrow("M360,330 L396,330")
    # the deep agent
    s.box(400, 30, 560, 600, "blue", r=20)
    solid(s, 420, 50, 520, 50)
    product(s, 440, 83, "Deep", "Agents", 18, "#ffffff")
    for k, (t, w) in enumerate([("Gather", "every moment, every chat"), ("Cluster", "same failure across chats"),
                                ("Diagnose", "ask why until clear"), ("Write", "only what earned it"),
                                ("Account", "report every cluster")]):
        y = 118 + k * 86
        s.box(420, y, 520, 66, "white", r=12, width=1.5)
        n(s, k + 1, 450, y + 33)
        s.text(t, 476, y + 40, 18, LC["ink"], 600, "start")
        s.text(w, 920, y + 40, 15, LC["sub"], 400, "end")
        if k < 4:
            s.arrow(f"M680,{y + 66} L680,{y + 82}")
    s.text("earned: 2+ chats or 3+ moments", 680, 612, 14, LC["sub"])
    # diagnosis picks the fix
    s.text("Diagnosis picks the fix", 1000, 70, 20, LC["ink"], 600, "start")
    fixes = [("green", "a step missing in one kind of work", "Workflow", "skills/<work>/SKILL.md"),
             ("green", "the field was not understood", "Domain", "domain/<area>.md"),
             ("green", "the same slip across kinds of work", "Standard work", "skills/standard-work/"),
             ("blue", "how a person likes things done", "Memory note", "remember"),
             ("white", "a one-off or a tool glitch", "Dropped", "")]
    for k, (kind, when, what, where) in enumerate(fixes):
        y = 96 + k * 104
        s.text(when, 1000, y + 16, 14, LC["sub"], 400, "start")
        s.box(1000, y + 26, 570, 64, kind, r=12, width=1.5, dashed=kind == "white")
        s.text(what, 1020, y + 66, 18, LC["ink"], 600, "start")
        if where:
            mono(s, where, 1550, y + 66, 13, anchor="end")
    s.arrow("M940,325 L976,325 L976,155 L996,155")
    s.arrow("M976,325 L976,571 L996,571")
    for y in (259, 363, 467):
        s.arrow(f"M976,{y} L996,{y}")
    # checks in code
    s.box(30, 670, 1540, 200, "inner", r=20)
    s.text("Checked in code before any write", 52, 710, 20, LC["ink"], 600, "start")
    for k, (t, w) in enumerate([("Evidence", "cites the chats it came from"),
                                ("Visibility", "every reader could already see it"),
                                ("Limits", "8 workflows, 6 domains, 10 rules"),
                                ("Budget", "stops at the token budget")]):
        x = 52 + k * 380
        s.box(x, 732, 360, 110, "white", r=14, width=1.5)
        s.text(t, x + 20, 772, 18, LC["ink"], 600, "start")
        s.text(w, x + 20, 806, 15, LC["sub"], 400, "start")
    s.arrow("M680,630 L680,666")
    save_both(s, "curator")


def access(theme):
    """Who sees what: one company with nested teams, people and agents, the tiers one agent loads,
    and the two rules that decide where a lesson is saved and who it is offered to."""
    if theme != "light":
        return
    s = Plain(1600, 660)
    s.box(30, 30, 1020, 460, "white", r=22, width=1.5)
    s.text("Company", 52, 66, 20, LC["ink"], 600, "start")
    s.text("everyone", 1030, 66, 15, LC["sub"], 400, "end")
    on = ("peach", 2.5)

    def ring(x, y, w, h, name, who, kind="inner", hot=False):
        s.box(x, y, w, h, "peach" if hot else kind, r=16, width=2.5 if hot else 1.5)
        s.text(name, x + 18, y + 32, 17, LC["ink"], 600, "start")
        s.text(who, x + w - 16, y + 32, 14, LC["sub"], 400, "end")

    ring(52, 90, 560, 380, "Finance team", "its members", hot=True)
    ring(74, 140, 300, 310, "Maya", "only her", "white", hot=True)
    ring(94, 190, 260, 110, "Maya's Codex", "this agent", "inner", hot=True)
    ring(94, 316, 260, 110, "Maya's Claude Code", "", "inner")
    ring(394, 140, 196, 310, "Omar", "only him", "white")
    ring(636, 90, 392, 380, "Sales team", "its members")
    ring(658, 140, 348, 310, "Li", "only her", "white")
    ring(678, 190, 308, 110, "Li's agents", "", "inner")
    s.box(1090, 30, 480, 460, "white", r=22, width=1.5)
    s.text("Maya's Codex loads", 1114, 72, 20, LC["ink"], 600, "start")
    for k, (t, ok) in enumerate([("Company", 1), ("Finance team", 1), ("Maya", 1), ("Maya's Codex", 1),
                                 ("Maya's Claude Code", 0), ("Omar", 0), ("Sales team", 0), ("Li", 0)]):
        y = 96 + k * 47
        s.box(1114, y, 432, 38, "green" if ok else "white", r=12, width=1.5)
        s.text(("✓   " if ok else "✕   ") + t, 1134, y + 25, 16, LC["ink"] if ok else LC["sub"], 500, "start")
    s.box(30, 510, 760, 130, "inner", r=20)
    s.text("Where a lesson is saved", 52, 548, 19, LC["ink"], 600, "start")
    s.text("the narrowest tier where it is true, and only", 52, 582, 15, LC["sub"], 400, "start")
    s.text("if every reader there could already see its evidence", 52, 606, 15, LC["sub"], 400, "start")
    s.box(810, 510, 760, 130, "inner", r=20)
    s.text("Who it is offered to", 832, 548, 19, LC["ink"], 600, "start")
    s.text("a kept team workflow is offered to other teams", 832, 582, 15, LC["sub"], 400, "start")
    s.text("whose workflows share a step; their owner says yes", 832, 606, 15, LC["sub"], 400, "start")
    save_both(s, "access")


def brain(theme):
    """Why it works: how a brain builds knowledge, and the part of the factory that does the same."""
    s = Svg(1200, 520, theme)
    c = s.c
    s.text("IN THE BRAIN", 20, 40, 15, c["mut"], 700)
    s.text("IN THE FACTORY", 640, 40, 15, c["mut"], 700)
    rows = [("Two memory systems", "Two loops"), ("Replay during sleep", "The nightly run"),
            ("Dopamine signals surprise", "Moments the agent fell short"), ("Schemas", "Domain knowledge"),
            ("Practice becomes habit", "Workflows")]
    for i, (b, f) in enumerate(rows):
        y = 60 + i * 90
        acc = i == 2
        s.card(20, y, 560, 72)
        s.text(b, 44, y + 45, 20, c["ink"], 700)
        s.card(640, y, 540, 72, fill=c["acc_soft"] if acc else c["card"], stroke=c["acc"] if acc else c["line"])
        s.text(f, 664, y + 45, 20, c["acc"] if acc else c["ink"], 700)
        s.arrow(f"M584,{y + 36} L636,{y + 36}", c["acc"])
    s.save(f"brain-{theme}.svg")


if __name__ == "__main__":
    for t in THEMES:
        architecture(t)
        curator(t)
        access(t)
        brain(t)
    IMG.mkdir(exist_ok=True)
    for svg in sorted(OUT.glob("*.svg")):
        text = svg.read_text()
        w, h = re.search(r'width="(\d+)" height="(\d+)"', text).groups()
        page = svg.with_suffix(".html")
        page.write_text(f'<html><head><link href="{FONTS}" rel="stylesheet"><style>body{{margin:0}}</style></head>'
                        f'<body>{text}</body></html>')
        subprocess.run([CHROME, "--headless=new", "--hide-scrollbars", "--force-device-scale-factor=2",
                        f"--window-size={w},{h}", "--virtual-time-budget=4000",
                        f"--screenshot={IMG / svg.with_suffix('.png').name}", page.as_uri()],
                       capture_output=True, check=True)
    print("wrote", ", ".join(p.name for p in sorted(IMG.glob("*.png"))))
