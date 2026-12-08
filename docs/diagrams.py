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


LC = dict(bg="#f2f8fd", wrap="#e3f0fb", wrap_line="#a9d3f3", inner="#f6fbff", ink="#16243a", sub="#3a5576",
          arrow="#3f5878", blue=("#dcedfc", "#6fb2ec"), purple=("#efe6f8", "#b996e0"), green=("#e2f5e8", "#86cc9b"),
          peach=("#fdeeea", "#f2a793"), solid="#0b6fdd", white=("#ffffff", "#a9d3f3"))
SANS = "Inter, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"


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


def part(s, x, y, w, title, path, what):
    s.box(x, y, w, 76, "white", r=10, width=1.5)
    s.text(title, x + 18, y + 30, 17, LC["ink"], 600, "start")
    mono(s, path, x + w - 16, y + 30, 13, anchor="end")
    s.text(what, x + 18, y + 58, 15, LC["sub"], 400, "start")


def architecture(theme):
    """The whole system in four layers: a chat, the nightly run with its test, Context Hub with the
    tiers and what each tier holds, then approval and loading back into every agent."""
    if theme != "light":
        return
    s = Plain(1600, 1880)
    product(s, 34, 62, "LangChain", "knowledge factory", 28)

    # during a chat
    s.box(30, 100, 1540, 240, "inner", r=24)
    s.text("During a chat", 50, 142, 23, LC["ink"], 600, "start")
    s.box(50, 165, 290, 150, "white")
    s.text("Your agent", 70, 198, 19, LC["ink"], 600, "start")
    for k, (logo, name) in enumerate([("claude", "Claude Code"), ("codex", "Codex"), ("opencode", "OpenCode")]):
        plain_logo(s, logo, 70, 216 + k * 30, 19)
        s.text(name, 100, 231 + k * 30, 16, LC["ink"], 400, "start")
    s.box(360, 165, 760, 150, "white")
    plain_logo(s, "modelcontextprotocol", 380, 180, 22)
    s.text("Its tools, over MCP", 412, 198, 19, LC["ink"], 600, "start")
    for k, (name, a, b) in enumerate([("recall", "reads memory from", "every tier it can see"),
                                       ("remember", "notes a fact or", "preference for tonight"),
                                       ("flag_knowledge", "marks knowledge that", "was missing or wrong"),
                                       ("approve_knowledge", "says yes to a change", "or to a costly test")]):
        x = 380 + k * 185
        mono(s, name, x, 236, 14, LC["ink"])
        s.text(a, x, 264, 15, LC["sub"], 400, "start")
        s.text(b, x, 286, 15, LC["sub"], 400, "start")
    s.box(1160, 165, 390, 150, "peach")
    product(s, 1180, 204, "LangSmith", "Tracing", 20)
    s.text("every chat and every flag,", 1182, 254, 16, LC["sub"], 400, "start")
    s.text("with names replaced by a code", 1182, 278, 16, LC["sub"], 400, "start")
    s.arrow("M340,240 L356,240")
    s.arrow("M1120,240 L1156,240")

    # every night
    s.box(30, 380, 1540, 560, "inner", r=24)
    s.text("Every night", 50, 422, 23, LC["ink"], 600, "start")
    s.text("kf run, on your machine or as a Managed Deep Agent on a schedule", 1550, 422, 15, LC["sub"], 400, "end")
    s.arrow("M1355,315 L1355,358 L285,358 L285,436")
    s.box(50, 440, 260, 170, "peach")
    n(s, 1, 76, 472)
    s.text("Catch", 100, 479, 21, LC["ink"], 600, "start")
    s.text("A reader agent reads", 70, 520, 15, LC["sub"], 400, "start")
    s.text("whole chats and finds", 70, 542, 15, LC["sub"], 400, "start")
    s.text("corrections, repeats", 70, 564, 15, LC["sub"], 400, "start")
    s.text("and gaps.", 70, 586, 15, LC["sub"], 400, "start")
    s.box(50, 640, 260, 130, "white", dashed=True)
    s.text("Your sources", 70, 672, 17, LC["ink"], 600, "start")
    for k, (logo, name) in enumerate([("notion", "Notion"), ("github", "GitHub"), ("googledrive", "Drive"),
                                      ("modelcontextprotocol", "MCP")]):
        plain_logo(s, logo, 70 + (k % 2) * 115, 692 + (k // 2) * 34, 18)
        s.text(name, 96 + (k % 2) * 115, 707 + (k // 2) * 34, 15, LC["ink"], 400, "start")
    s.box(350, 440, 340, 170, "blue")
    n(s, 2, 376, 472)
    s.text("Curate", 400, 479, 21, LC["ink"], 600, "start")
    solid(s, 372, 500, 296, 44)
    product(s, 392, 529, "Deep", "Agents", 17, "#ffffff")
    s.text("groups moments across chats,", 372, 572, 15, LC["sub"], 400, "start")
    s.text("asks why, sorts each lesson", 372, 594, 15, LC["sub"], 400, "start")
    s.text("One-offs and tool glitches are dropped.", 520, 645, 15, LC["sub"])
    s.arrow("M310,525 L346,525")
    s.arrow("M310,705 L520,705 L520,656")
    s.box(740, 440, 270, 110, "green")
    s.text("Knowledge", 760, 474, 19, LC["ink"], 600, "start")
    s.text("a way of doing work,", 760, 504, 15, LC["sub"], 400, "start")
    s.text("seen in 2 or more chats", 760, 526, 15, LC["sub"], 400, "start")
    s.box(740, 570, 270, 100, "blue")
    s.text("Memory note", 760, 604, 19, LC["ink"], 600, "start")
    s.text("what someone likes,", 760, 634, 15, LC["sub"], 400, "start")
    s.text("or what happened", 760, 656, 15, LC["sub"], 400, "start")
    s.arrow("M690,495 L736,495")
    s.arrow("M690,580 L712,580 L712,620 L736,620")
    solid(s, 740, 696, 270, 76, 38)
    product(s, 764, 730, "LangMem", "dreaming", 18, "#ffffff")
    s.text("folds the notes into memory", 764, 756, 15, "#dbe9ff", 400, "start")
    s.arrow("M875,670 L875,692")
    s.box(1050, 430, 500, 490, "purple", r=20)
    n(s, 3, 1076, 462)
    s.text("Prove", 1100, 469, 21, LC["ink"], 600, "start")
    product(s, 1290, 469, "LangSmith", "Experiments", 16)
    for k, (title, sub) in enumerate([("Dataset", "past chats it should fix, and ones it must not break"),
                                      ("Replay", "production version vs new version, 3 runs each"),
                                      ("Judge", "did the person get what they wanted? yes or no")]):
        y = 490 + k * 82
        s.box(1070, y, 460, 70, "white", r=12, width=1.5)
        s.text(title, 1090, y + 30, 17, LC["ink"], 600, "start")
        s.text(sub, 1090, y + 54, 15, LC["sub"], 400, "start")
        if k < 2:
            s.arrow(f"M1300,{y + 70} L1300,{y + 80}")
    s.arrow("M1300,724 L1300,740")
    for k, (kind, t) in enumerate([("green", "Better: goes to staging"), ("white", "Same: you decide"),
                                   ("peach", "Worse: rolled back"), ("white", "Costly: asks you first")]):
        x, y = 1070 + (k % 2) * 235, 746 + (k // 2) * 76
        s.box(x, y, 225, 64, kind, r=12, width=1.5)
        s.text(t, x + 112, y + 38, 15, LC["ink"], 500)
    s.arrow("M1010,495 L1046,495")

    # context hub
    s.box(30, 980, 1540, 640, "inner", r=24)
    product(s, 50, 1024, "LangSmith", "Context Hub", 23)
    s.text("a knowledge repo and a memory repo per tier", 400, 1022, 15, LC["sub"], 400,
           "start")
    s.arrow("M875,772 L875,1056")
    s.arrow("M1300,920 L1300,1056")
    rings = [("Company", "read by everyone"), ("Team", "read by its members"),
             ("Person", "read by that person's agents"), ("Agent", "one agent setup only")]
    for k, (name, who) in enumerate(rings):
        x, y = 50 + k * 22, 1060 + k * 92
        s.box(x, y, 400 - k * 44, 540 - k * 116, "white" if k % 2 == 0 else "inner", r=16, width=1.5)
        s.text(name, x + 18, y + 32, 18, LC["ink"], 600, "start")
        s.text(who, x + 18, y + 56, 15, LC["sub"], 400, "start")
    s.text("An agent reads its own tier", 156, 1420, 15, LC["ink"], 400, "start")
    s.text("and every tier around it.", 156, 1442, 15, LC["ink"], 400, "start")
    s.text("A lesson goes in the narrowest", 156, 1476, 15, LC["sub"], 400, "start")
    s.text("tier where it is true.", 156, 1498, 15, LC["sub"], 400, "start")
    s.box(480, 1060, 520, 540, "blue")
    s.text("Memory", 500, 1094, 21, LC["ink"], 600, "start")
    mono(s, "<tier>-memory repo · memory.json", 980, 1094, 13, anchor="end")
    s.text("recalled during a chat, not tested", 500, 1120, 15, LC["sub"], 400, "start")
    for k, (t, w) in enumerate([("Profile", "how the person likes things done"),
                                ("Facts", "things that stay true"),
                                ("Past sessions", "what was tried and how it ended"),
                                ("Notes", "new today; dreaming folds them in")]):
        part(s, 500, 1140 + k * 88, 480, t, ("profile", "facts", "episodes", "notes")[k], w)
    s.text("Preferences in the profile also go", 500, 1520, 15, LC["ink"], 400, "start")
    s.text("into the agent's instructions.", 500, 1542, 15, LC["ink"], 400, "start")
    s.text("The curator reads memory while it reviews.", 500, 1576, 15, LC["sub"], 400, "start")
    s.box(1030, 1060, 520, 540, "green")
    s.text("Knowledge", 1050, 1094, 21, LC["ink"], 600, "start")
    mono(s, "<tier> repo", 1530, 1094, 13, anchor="end")
    s.text("tested before it ships", 1050, 1120, 15, LC["sub"], 400, "start")
    for k, (t, path, w) in enumerate([("Workflows", "skills/<work>/SKILL.md", "steps for one kind of work"),
                                      ("Domains", "domain/<area>.md", "what a field means here; workflows link to it"),
                                      ("Standard work", "skills/standard-work/", "rules for every task"),
                                      ("Goals", "goals.md", "what the tier works toward now")]):
        part(s, 1050, 1140 + k * 88, 480, t, path, w)
    for k, t in enumerate(["latest", "staging", "production"]):
        s.box(1050 + k * 160, 1500, 130, 40, "white", r=20, width=1.5)
        s.text(t, 1115 + k * 160, 1526, 15, LC["ink"], 500)
        if k < 2:
            s.arrow(f"M{1180 + k * 160},1520 L{1206 + k * 160},1520")
    s.text("every change is a commit you can roll back", 1050, 1574, 15, LC["sub"], 400, "start")

    # approve and load
    s.box(480, 1660, 420, 110, "purple")
    n(s, 4, 506, 1694)
    s.text("Approve", 530, 1701, 21, LC["ink"], 600, "start")
    s.text("The owner says yes by asking their", 506, 1734, 15, LC["sub"], 400, "start")
    s.text("own agent. Staging becomes production.", 506, 1756, 15, LC["sub"], 400, "start")
    s.box(940, 1660, 610, 110, "green")
    n(s, 5, 966, 1694)
    s.text("Load", 990, 1701, 21, LC["ink"], 600, "start")
    s.text("Each agent writes its tiers into CLAUDE.md or AGENTS.md, and skills.", 966, 1734, 15, LC["sub"],
           400, "start")
    s.text("The rest of memory stays in the hub, read by recall.", 966, 1756, 15, LC["sub"], 400, "start")
    s.arrow("M1290,1600 L1290,1630 L690,1630 L690,1656")
    s.arrow("M900,1715 L936,1715")
    s.arrow("M1245,1770 L1245,1805 L14,1805 L14,240 L46,240")
    for k, (kind, t) in enumerate([("peach", "Andon: catch"), ("blue", "Kaizen: curate"),
                                   ("purple", "Jidoka: prove, approve"), ("green", "Yokoten: share")]):
        x = 330 + k * 250
        s.box(x, 1836, 22, 22, kind, r=5, width=1.5)
        s.text(t, x + 32, 1854, 17, LC["ink"], 400, "start")
    s.save("architecture-light.svg")


def curator(theme):
    """Inside the curator: from moments to the right kind of fix."""
    s = Svg(1200, 400, theme)
    c = s.c
    s.card(20, 20, 330, 360)
    s.text("Reads", 44, 62, 21, c["ink"], 700)
    s.text("where agents fell short", 44, 96, 16, c["mut"])
    s.text("and where work lives", 44, 150, 16, c["mut"])
    for j, (logo, name) in enumerate([("notion", "Notion"), ("github", "GitHub"), ("googledrive", "Drive"),
                                      ("modelcontextprotocol", "MCP")]):
        s.chip(name, 44 + (j % 2) * 140, 170 + (j // 2) * 50, logo)
    s.card(400, 20, 400, 360, stroke=c["acc"], width=2.5)
    for i, name in enumerate(["Cluster", "Diagnose", "Write", "Account"]):
        y = 72 + i * 80
        if i < 3:
            s.parts.append(f'<line x1="444" y1="{y + 15}" x2="444" y2="{y + 65}" stroke="{c["line"]}" stroke-width="2"/>')
        s.num(i + 1, 444, y, acc=(i == 1))
        s.text(name, 474, y + 7, 21, c["acc"] if i == 1 else c["ink"], 700)
    for i, name in enumerate(["Workflow", "Domain", "Standard work", "Memory", "Dropped"]):
        y = 20 + i * 74
        s.card(850, y, 330, 60, dashed=(name == "Dropped"))
        s.text(name, 872, y + 38, 18, c["ink"], 700)
    s.arrow("M350,200 L396,200", c["acc"])
    s.arrow("M800,200 L846,200", c["acc"])
    s.save(f"curator-{theme}.svg")


def access(theme):
    """Who sees what, as tiers: company, team, person, agent."""
    s = Svg(1200, 470, theme)
    c = s.c
    tiers = [("Company", "everyone"), ("Team", "its members"), ("Person", "only them"), ("Agent", "only that agent")]
    for i, (name, who) in enumerate(tiers):
        x, y, w = 20 + i * 40, 20 + i * 106, 720 - i * 80
        acc = i == 3
        s.card(x, y, w, 88, fill=c["acc_soft"] if acc else c["card"], stroke=c["acc"] if acc else c["line"])
        s.text(name, x + 24, y + 52, 22, c["acc"] if acc else c["ink"], 700)
        s.text(who, x + w - 24, y + 52, 16, c["mut"], 400, "end")
    s.card(800, 20, 380, 430)
    s.text("Maya's Codex loads", 824, 62, 21, c["ink"], 700)
    rows = [("Company", True), ("Finance", True), ("Maya", True), ("Maya's Codex", True),
            ("Sales", False), ("Omar", False), ("Li's agents", False)]
    for k, (name, yes) in enumerate(rows):
        y = 112 + k * 46
        col = c["acc"] if yes else c["mut"]
        s.parts.append(f'<circle cx="838" cy="{y - 6}" r="10" fill="{col if yes else "none"}" stroke="{col}" stroke-width="2"/>')
        s.text("✓" if yes else "×", 838, y - 1, 13, c["card"] if yes else c["mut"], 700, "middle")
        s.text(name, 862, y, 17, c["text"] if yes else c["mut"])
    s.save(f"access-{theme}.svg")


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
