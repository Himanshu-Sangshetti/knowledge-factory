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


UI = Path(__file__).parent / "icons" / "ui"
TINT = dict(blue="#1f6fd1", purple="#8a5cc8", peach="#d9704f", green="#2f9a5a", white="#3f5878", wrap="#3f5878",
            inner="#3f5878")


def ui_icon(name):
    """The inner shapes of a Lucide outline icon from docs/icons/ui."""
    t = (UI / f"{name}.svg").read_text()
    return t[t.index(">") + 1:t.rindex("</svg>")]


def plain_icon(s, name, x, y, size=28, col=None):
    s.parts.append(f'<g transform="translate({x},{y}) scale({size / 24})" fill="none" stroke="{col or LC["arrow"]}" '
                   f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{ui_icon(name)}</g>')


def plain_logo(s, name, x, y, size=22):
    if name == "codex":
        s.parts.append(f'<rect x="{x}" y="{y + 2}" width="{size}" height="{size - 4}" rx="4" fill="none" '
                       f'stroke="{LC["ink"]}" stroke-width="1.8"/>')
        s.text(">_", x + size / 2, y + size - 7, size * 0.45, LC["ink"], 700)
        return
    s.parts.append(f'<path transform="translate({x},{y}) scale({size / 24})" d="{icon_path(name)}" fill="{LC["ink"]}"/>')


def step(s, x, y, w, h, icon, title, sub, kind="white"):
    """A box with its icon on top, a title and a short subline, centred."""
    s.box(x, y, w, h, kind)
    plain_icon(s, icon, x + w / 2 - 16, y + 22, 32, TINT[kind])
    s.text(title, x + w / 2, y + 88, 22, LC["ink"], 500)
    for k, line in enumerate(sub.split("\n")):
        s.text(line, x + w / 2, y + 116 + k * 23, 16, LC["sub"])


def badge(s, icon, x, y, title, sub=""):
    """A section heading: a round icon badge, then the title and an optional note."""
    s.parts.append(f'<circle cx="{x + 22}" cy="{y}" r="22" fill="#ffffff" stroke="{LC["wrap_line"]}" stroke-width="2"/>')
    plain_icon(s, icon, x + 10, y - 12, 24, TINT["blue"])
    s.text(title, x + 58, y + 8, 23, LC["ink"], 500, "start")
    if sub:
        s.text(sub, x + 58 + len(title) * 12.5 + 14, y + 7, 16, LC["sub"], 400, "start")


def file_row(s, x, y, w, icon, name, note, tint):
    s.box(x, y, w, 50, "white", r=10, width=1.5)
    plain_icon(s, icon, x + 16, y + 13, 24, tint)
    s.text(name, x + 52, y + 32, 18, LC["ink"], 500, "start")
    s.text(note, x + w - 16, y + 32, 15, LC["sub"], 400, "end")


def architecture(theme):
    """The whole system: the team's agents, the nightly run, Context Hub holding knowledge and memory per tier,
    then approval and loading back into every agent."""
    if theme != "light":
        return
    s = Plain(1500, 1210)
    badge(s, "refresh-cw", 40, 62, "The knowledge factory on LangChain")
    s.parts[-2] = s.parts[-2].replace('font-size="23"', 'font-size="30"')
    # the team and where work lives
    s.box(40, 130, 230, 220, "white")
    plain_icon(s, "users", 139, 150, 32, TINT["white"])
    s.text("Your team", 155, 216, 22, LC["ink"], 500)
    for k, (logo, name) in enumerate([("claude", "Claude Code"), ("codex", "Codex"), ("opencode", "OpenCode")]):
        plain_logo(s, logo, 76, 240 + k * 34, 20)
        s.text(name, 106, 256 + k * 34, 17, LC["ink"], 400, "start")
    s.box(40, 380, 230, 220, "white", dashed=True)
    plain_icon(s, "plug", 139, 400, 32, TINT["white"])
    s.text("Work lives in", 155, 466, 22, LC["ink"], 500)
    for k, (logo, name) in enumerate([("notion", "Notion"), ("github", "GitHub"), ("googledrive", "Drive"),
                                      ("modelcontextprotocol", "MCP")]):
        plain_logo(s, logo, 76, 490 + k * 26, 18)
        s.text(name, 104, 504 + k * 26, 16, LC["ink"], 400, "start")
    step(s, 310, 150, 220, 180, "activity", "LangSmith", "traces every chat\nand every flag", "peach")
    s.arrow("M270,240 L306,240")
    # nightly run
    s.box(570, 110, 890, 360, "inner", r=22)
    badge(s, "moon", 590, 150, "Nightly run", "kf run, on your machine or as a Managed Deep Agent")
    step(s, 595, 190, 195, 150, "scan-search", "Reader agent", "finds where\nagents fell short", "peach")
    s.box(812, 190, 195, 150, "blue")
    plain_icon(s, "brain", 893, 206, 32, TINT["blue"])
    s.text("Curator", 909, 266, 22, LC["ink"], 500)
    s.box(830, 280, 160, 48, "blue", r=10)
    s.parts[-1] = s.parts[-1].replace(LC["blue"][0], LC["solid"]).replace(LC["blue"][1], LC["solid"])
    s.text("Deep Agents", 910, 310, 17, "#ffffff", 600)
    step(s, 1029, 190, 195, 150, "flask-conical", "Prove", "LangSmith datasets\nand experiments", "purple")
    step(s, 1246, 190, 195, 150, "shield-check", "Keep or wait", "staging, roll back\nor ask you", "white")
    s.box(1029, 366, 412, 72, "blue", r=36)
    s.parts[-1] = s.parts[-1].replace(LC["blue"][0], LC["solid"]).replace(LC["blue"][1], LC["solid"])
    plain_icon(s, "moon", 1060, 388, 28, "#ffffff")
    s.text("Dreaming", 1100, 410, 22, "#ffffff", 600, "start")
    s.text("LangMem tidies memory", 1238, 410, 16, "#dbe9ff", 400, "start")
    s.arrow("M530,240 L591,240")
    s.arrow("M790,265 L808,265")
    s.arrow("M1007,265 L1025,265")
    s.arrow("M1224,265 L1242,265")
    s.arrow("M270,450 L830,450 L830,344")
    # context hub
    s.box(310, 500, 1150, 420, "wrap", r=22)
    badge(s, "database", 330, 542, "LangSmith Context Hub", "one versioned repo for each tier")
    s.text("Tiers", 445, 606, 18, LC["sub"], 500)
    for k, (icon, name) in enumerate([("building-2", "Company"), ("users", "Team"), ("user-round", "Person"),
                                      ("bot", "Agent")]):
        y = 624 + k * 66
        s.box(335, y, 220, 54, "white", r=10, width=1.5)
        plain_icon(s, icon, 353, y + 15, 24, TINT["white"])
        s.text(name, 391, y + 34, 18, LC["ink"], 500, "start")
    s.text("each tier holds both", 445, 900, 15, LC["sub"])
    s.box(575, 580, 425, 316, "green")
    plain_icon(s, "folder", 597, 600, 28, TINT["green"])
    s.text("Knowledge", 637, 622, 22, LC["ink"], 500, "start")
    s.text("proven before it ships", 980, 622, 15, LC["sub"], 400, "end")
    for k, (icon, name, note) in enumerate([("workflow", "Workflows", "skills/"), ("book-open", "Domains", "domain/"),
                                            ("list-checks", "Standard work", "standard-work"),
                                            ("target", "Goals", "goals.md")]):
        file_row(s, 597, 646 + k * 56, 381, icon, name, note, TINT["green"])
    s.text("staging  →  production", 787, 882, 15, LC["sub"])
    s.box(1020, 580, 420, 316, "white")
    plain_icon(s, "folder", 1042, 600, 28, TINT["blue"])
    s.text("Memory", 1082, 622, 22, LC["ink"], 500, "start")
    s.text("recalled during a chat", 1420, 622, 15, LC["sub"], 400, "end")
    for k, (icon, name, note) in enumerate([("user-round", "Profile", "preferences"), ("file-text", "Facts", "durable"),
                                            ("history", "Past sessions", "what worked"),
                                            ("notebook-pen", "Notes", "tidied nightly")]):
        file_row(s, 1042, 646 + k * 56, 376, icon, name, note, TINT["blue"])
    s.text("agents call recall and remember", 1230, 882, 15, LC["sub"])
    s.arrow("M960,344 L960,576")
    s.arrow("M1235,438 L1235,576")
    # approve and load
    s.box(335, 960, 330, 100, "purple")
    plain_icon(s, "badge-check", 361, 994, 32, TINT["purple"])
    s.text("Owner approves", 409, 1006, 22, LC["ink"], 500, "start")
    s.text("by asking their own agent", 409, 1034, 16, LC["sub"], 400, "start")
    s.box(705, 960, 640, 100, "green")
    plain_icon(s, "share-2", 731, 994, 32, TINT["green"])
    s.text("Every agent loads its tiers", 779, 1006, 22, LC["ink"], 500, "start")
    s.text("into CLAUDE.md or AGENTS.md, and skills, for the next session", 779, 1034, 16, LC["sub"], 400, "start")
    s.arrow("M500,920 L500,956")
    s.arrow("M665,1010 L701,1010")
    s.arrow("M1025,1060 L1025,1096 L18,1096 L18,240 L36,240")
    for k, (kind, t) in enumerate([("peach", "Andon: catch"), ("blue", "Kaizen: curate"),
                                   ("purple", "Jidoka: prove, approve"), ("green", "Yokoten: share")]):
        x = 330 + k * 250
        s.box(x, 1150, 22, 22, kind, r=5, width=1.5)
        s.text(t, x + 32, 1168, 17, LC["ink"], 400, "start")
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
