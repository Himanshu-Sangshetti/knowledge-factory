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


def architecture(theme):
    """The whole system: daytime work, the nightly run, Context Hub with knowledge and memory per tier,
    then approval and sharing back into each agent."""
    s = Svg(1200, 1230, theme)
    c = s.c
    # during the day
    s.text("DURING THE DAY", 20, 30, 15, c["mut"], 700)
    s.card(20, 44, 380, 170)
    s.text("Your agents", 44, 84, 21, c["ink"], 700)
    for x, (a, name) in zip((44, 172, 262), [("claude", "Claude Code"), ("codex", "Codex"), ("opencode", "OpenCode")]):
        s.logo(a, x, 112, 22)
        s.text(name, x + 28, 129, 15, c["text"], 500)
    s.text("tools: flag · recall · remember", 44, 168, 15, c["mut"])
    s.text("share · approve", 44, 192, 15, c["mut"])
    s.card(450, 44, 300, 170)
    s.logo("langchain", 474, 66, 22, c["acc"])
    s.text("LangSmith", 506, 84, 21, c["ink"], 700)
    s.chip("Traces", 474, 116)
    s.chip("Flags", 580, 116)
    s.text("every chat, anonymised", 474, 190, 15, c["mut"])
    s.card(800, 44, 380, 170, dashed=True)
    s.text("Where work lives", 824, 84, 21, c["ink"], 700)
    for j, (logo, name) in enumerate([("notion", "Notion"), ("github", "GitHub"), ("googledrive", "Drive"),
                                      ("modelcontextprotocol", "MCP")]):
        s.chip(name, 824 + (j % 2) * 150, 104 + (j // 2) * 46, logo)
    s.arrow("M400,129 L446,129", c["acc"])
    # every night
    s.text("EVERY NIGHT · kf run", 20, 262, 15, c["acc"], 700)
    s.card(20, 276, 1160, 312, stroke=c["acc"], width=2.5)
    nodes = [(44, "Catch", "Reader agent", "→ moments"), (324, "Curate", "Deep Agent", "3 skills · rules in code"),
             (604, "Prove", "LangSmith", "datasets · experiments"), (884, "Keep or wait", "staging · roll back", "or ask you")]
    for k, (x, name, sub, sub2) in enumerate(nodes):
        acc = k == 1
        s.card(x, 300, 252, 150, fill=c["acc_soft"] if acc else c["card"], stroke=c["acc"] if acc else c["line"])
        s.num(k + 1, x + 30, 334, acc=acc)
        s.text(name, x + 54, 341, 21, c["acc"] if acc else c["ink"], 700)
        s.text(sub, x + 24, 392, 16, c["text"], 600)
        s.text(sub2, x + 24, 420, 15, c["mut"])
        if k < 3:
            s.arrow(f"M{x + 252},375 L{x + 276},375", c["acc"])
    s.card(324, 470, 532, 94, fill=c["bg"])
    s.text("Dreaming", 348, 510, 21, c["ink"], 700)
    s.text("LangMem: merge · update · delete", 348, 542, 15, c["mut"])
    s.arrow("M600,214 L170,296", c["mut"])
    s.arrow("M990,214 L470,296", c["mut"], dashed=True)
    s.arrow("M590,450 L590,466", c["mut"])
    # context hub
    s.text("CONTEXT HUB · one versioned repo per tier", 20, 640, 15, c["mut"], 700)
    s.card(20, 654, 1160, 420)
    s.text("Tiers", 44, 694, 19, c["ink"], 700)
    for k, name in enumerate(["Company", "Team", "Person", "Agent"]):
        s.card(44, 712 + k * 82, 190, 66, fill=c["bg"])
        s.text(name, 66, 752 + k * 82, 17, c["ink"], 600)
    s.text("each tier has both →", 44, 1052, 14, c["mut"])
    s.card(264, 678, 450, 372, fill=c["acc_soft"], stroke=c["acc"])
    s.text("Knowledge", 288, 716, 22, c["acc"], 700)
    s.text("built at night, proven first", 288, 742, 15, c["mut"])
    for k, (name, where) in enumerate([("Workflows", "skills/"), ("Domains", "domain/"), ("Standard work", "skills/standard-work"),
                                       ("Goals", "goals.md")]):
        y = 760 + k * 58
        s.card(288, y, 402, 48)
        s.text(name, 306, y + 30, 16, c["ink"], 600)
        s.text(where, 672, y + 30, 13, c["mut"], 400, "end")
    s.chip("staging", 288, 998)
    s.text("→", 388, 1022, 18, c["mut"], 600)
    s.chip("production", 414, 998)
    s.card(738, 678, 418, 372)
    s.text("Memory", 762, 716, 22, c["ink"], 700)
    s.text("recalled during a chat", 762, 742, 15, c["mut"])
    for k, (name, what) in enumerate([("Profile", "preferences"), ("Facts", "durable"), ("Past sessions", "what worked"),
                                       ("Notes", "folded in nightly")]):
        y = 760 + k * 58
        s.card(762, y, 370, 48)
        s.text(name, 780, y + 30, 16, c["ink"], 600)
        s.text(what, 1114, y + 30, 13, c["mut"], 400, "end")
    s.chip("recall", 762, 998)
    s.chip("remember", 858, 998)
    s.text("agents, during a chat", 990, 1022, 14, c["mut"])
    s.arrow("M470,588 L480,674", c["acc"])
    s.arrow("M760,564 L900,674", c["mut"])
    # approve and share
    s.card(20, 1110, 1160, 96, fill=c["acc_soft"], stroke=c["acc"])
    s.num(5, 50, 1158, acc=True)
    s.text("Approve and share", 76, 1165, 21, c["acc"], 700)
    s.text("the owner says yes · each agent loads its tiers into CLAUDE.md, AGENTS.md and skills", 1156, 1164, 15,
           c["text"], 400, "end")
    s.arrow("M490,1074 L490,1106", c["acc"])
    s.save(f"architecture-{theme}.svg")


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
