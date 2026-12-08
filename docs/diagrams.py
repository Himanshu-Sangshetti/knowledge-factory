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
    """The whole system: daytime work, the nightly run, the stores, approval and sync."""
    s = Svg(1200, 1060, theme)
    c = s.c
    s.text("ARCHITECTURE", 20, 44, 15, c["acc"], 700)
    s.text("The knowledge factory on LangChain", 20, 78, 25, c["ink"], 700)
    # daytime
    s.text("DURING THE DAY", 20, 124, 15, c["mut"], 700)
    s.card(20, 138, 380, 200)
    s.text("Your agents", 42, 176, 21, c["ink"], 700)
    for x, (a, name) in zip((42, 172, 262), [("claude", "Claude Code"), ("codex", "Codex"), ("opencode", "OpenCode")]):
        s.logo(a, x, 196, 22)
        s.text(name, x + 28, 213, 15, c["text"], 500)
    s.text("factory tools over MCP:", 42, 258, 15, c["mut"])
    s.text("flag · recall · remember · share · approve", 42, 282, 15, c["text"], 500)
    s.text("people use it by asking their agent", 42, 312, 14, c["mut"])
    s.card(450, 138, 300, 200)
    s.logo("langchain", 472, 160, 22, c["acc"])
    s.text("LangSmith", 504, 178, 21, c["ink"], 700)
    s.lines(["every chat, traced by", "LangChain's tracing plugins", "", "flags agents raise"], 472, 214, 15, c["text"], 22)
    s.card(800, 138, 380, 200, dashed=True)
    s.text("Where the work lives", 822, 176, 21, c["ink"], 700)
    for j, (logo, name) in enumerate([("notion", "Notion"), ("github", "GitHub"), ("googledrive", "Drive"),
                                      ("modelcontextprotocol", "MCP")]):
        s.chip(name, 822 + (j % 2) * 150, 196 + (j // 2) * 46, logo)
    s.text("read-only, access label kept", 822, 318, 14, c["mut"])
    s.arrow("M400,238 L446,238", c["acc"])
    # nightly run
    s.text("EVERY NIGHT: kf run", 20, 384, 15, c["acc"], 700)
    s.card(20, 398, 1160, 330, stroke=c["acc"], width=2.5)
    nodes = [(44, "Catch", "Reader agent", ["reads each chat once,", "notes where the agent", "fell short"]),
             (324, "Curate", "Curator, a Deep Agent", ["clusters across people,", "asks why, writes the fix;", "rules checked in code"]),
             (604, "Prove", "LangSmith experiments", ["replays past moments", "with old vs new; a judge", "scores each answer"]),
             (884, "Keep or wait", "Decision", ["better: waits for approval", "worse: rolled back", "unsure or costly: asks you"])]
    for k, (x, name, sub, rows) in enumerate(nodes):
        acc = k == 1
        s.card(x, 422, 252, 190, fill=c["acc_soft"] if acc else c["card"], stroke=c["acc"] if acc else c["line"])
        s.num(k + 1, x + 30, 452, acc=acc)
        s.text(name, x + 54, 459, 20, c["acc"] if acc else c["ink"], 700)
        s.text(sub, x + 22, 492, 15, c["text"], 600)
        s.lines(rows, x + 22, 520, 14, c["mut"], 21)
        if k < 3:
            s.arrow(f"M{x + 252},{517} L{x + 276},{517}", c["acc"])
    s.card(324, 630, 532, 80, fill=c["bg"])
    s.text("Dreaming", 346, 664, 19, c["ink"], 700)
    s.text("LangMem folds the day's memory notes in: merge, update, delete", 346, 690, 14, c["mut"])
    s.arrow("M600,338 L170,418", c["mut"])
    s.arrow("M990,338 L470,418", c["mut"], dashed=True)
    s.arrow("M590,612 L590,626", c["mut"])
    # stores
    s.text("WHERE IT LIVES", 20, 774, 15, c["mut"], 700)
    s.card(20, 788, 560, 150)
    s.text("Knowledge, in Context Hub", 42, 826, 20, c["ink"], 700)
    s.lines(["workflows · domain knowledge · standard work · goals", "one versioned repo per tier: company, team, person, agent",
             "production is live; staging waits for approval"], 42, 858, 14, c["mut"], 23)
    s.card(620, 788, 560, 150)
    s.text("Memory", 642, 826, 20, c["ink"], 700)
    s.lines(["a profile of preferences · facts · past sessions", "per tier, recalled during a chat", "never replay-tested; folded in each night"],
            642, 858, 14, c["mut"], 23)
    s.arrow("M450,728 L330,784", c["mut"])
    s.arrow("M600,710 L860,784", c["mut"])
    # approve and sync
    s.card(20, 966, 1160, 70, fill=c["acc_soft"], stroke=c["acc"])
    s.num(5, 50, 1001, acc=True)
    s.text("Approve and share", 76, 1008, 20, c["acc"], 700)
    s.text("the owner says yes; each agent loads its tiers: rules in CLAUDE.md or AGENTS.md, workflows and domains as skills",
           300, 1007, 14, c["text"])
    s.arrow("M300,938 L300,962", c["mut"])
    s.save(f"architecture-{theme}.svg")


def curator(theme):
    """Inside the curator: from moments to the right kind of fix, with the checks every write passes."""
    s = Svg(1200, 600, theme)
    c = s.c
    s.text("INSIDE THE CURATOR", 20, 44, 15, c["acc"], 700)
    s.text("From mistakes to the right fix", 20, 76, 25, c["ink"], 700)
    s.card(20, 100, 330, 440)
    s.text("It reads", 44, 138, 20, c["ink"], 700)
    s.lines(["where agents fell short:", "corrections, frustration,", "the same ask twice"], 44, 170, 17, c["text"], 25)
    s.text("and where work lives", 44, 270, 20, c["ink"], 700)
    for j, (logo, name) in enumerate([("notion", "Notion"), ("github", "GitHub"), ("googledrive", "Drive"),
                                      ("modelcontextprotocol", "MCP")]):
        s.chip(name, 44 + (j % 2) * 140, 292 + (j // 2) * 50, logo)
    s.lines(["read-only, access kept"], 44, 420, 16, c["mut"])
    s.card(400, 100, 400, 440, stroke=c["acc"], width=2.5)
    for i, (name, what) in enumerate([("Cluster", "same mistake, many chats"), ("Diagnose", "ask why until clear"),
                                      ("Write", "only what repeats"), ("Account", "every cluster has an outcome")]):
        y = 126 + i * 100
        if i < 3:
            s.parts.append(f'<line x1="444" y1="{y + 41}" x2="444" y2="{y + 111}" stroke="{c["line"]}" stroke-width="2"/>')
        s.num(i + 1, 444, y + 26, acc=(i == 1))
        s.text(name, 474, y + 32, 21, c["acc"] if i == 1 else c["ink"], 700)
        s.text(what, 474, y + 58, 17, c["text"])
    outs = [("Workflow", "a step was missing"), ("Domain", "the field was misread"), ("Standard work", "fails across tasks"),
            ("Memory", "a person's preference"), ("Dropped", "a glitch or one-off")]
    s.text("It becomes", 850, 128, 20, c["ink"], 700)
    for i, (name, why) in enumerate(outs):
        y = 146 + i * 80
        s.card(850, y, 330, 68, dashed=(name == "Dropped"))
        s.text(name, 872, y + 30, 19, c["ink"], 700)
        s.text(why, 872, y + 54, 16, c["mut"])
    s.arrow("M350,320 L396,320", c["acc"])
    s.arrow("M800,320 L846,320", c["acc"])
    s.text("Checked in code: real evidence · readers could see it · within limits", 600, 580, 17, c["mut"], 500, "middle")
    s.save(f"curator-{theme}.svg")


def access(theme):
    """Who sees what, as tiers: company, team, person, agent."""
    s = Svg(1200, 560, theme)
    c = s.c
    s.text("WHO SEES WHAT", 20, 44, 15, c["acc"], 700)
    s.text("Four tiers. An agent loads only its own path.", 20, 76, 25, c["ink"], 700)
    tiers = [("Company", "everyone", "standard work, company domains", True),
             ("Team: Finance", "its members", "the month-end close workflow", True),
             ("Person: Maya", "only Maya", "her preferences and workflows", True),
             ("Agent: Maya's Codex", "only that agent", "a Codex-only quirk", True)]
    for i, (name, who, example, on) in enumerate(tiers):
        x, y, w = 20 + i * 36, 104 + i * 104, 740 - i * 72
        s.card(x, y, w, 88, fill=c["acc_soft"] if i == 3 else c["card"], stroke=c["acc"] if i == 3 else c["line"])
        s.text(name, x + 22, y + 36, 20, c["acc"] if i == 3 else c["ink"], 700)
        s.text(f"read by {who}", x + 22, y + 64, 15, c["mut"])
        s.text(example, x + w - 22, y + 50, 15, c["text"], 400, "end")
    s.card(800, 104, 380, 400)
    s.text("Maya's Codex loads", 822, 142, 20, c["ink"], 700)
    rows = [("Company", True), ("Finance", True), ("Maya", True), ("Maya's Codex", True),
            ("Sales", False), ("Omar", False), ("Li's agents", False)]
    for k, (name, yes) in enumerate(rows):
        y = 184 + k * 44
        col = c["acc"] if yes else c["mut"]
        s.parts.append(f'<circle cx="836" cy="{y - 6}" r="10" fill="{col if yes else "none"}" stroke="{col}" stroke-width="2"/>')
        s.text("✓" if yes else "×", 836, y - 1, 13, c["card"] if yes else c["mut"], 700, "middle")
        s.text(name, 860, y, 17, c["text"] if yes else c["mut"])
    s.text("A private chat alone never shapes a shared tier.", 600, 540, 17, c["mut"], 500, "middle")
    s.save(f"access-{theme}.svg")


def brain(theme):
    """Why it works: how a brain builds knowledge, and the part of the factory that does the same."""
    s = Svg(1200, 560, theme)
    c = s.c
    s.text("In the brain", 20, 44, 17, c["mut"], 700)
    s.text("In the factory", 640, 44, 17, c["mut"], 700)
    rows = [("Two memory systems", "hippocampus keeps each episode fast; neocortex learns slowly",
             "Two loops", "memory notes by day; knowledge built at night"),
            ("Replay during sleep", "the day's episodes are replayed and consolidated",
             "Nightly run", "dreaming folds notes in; replays prove each change"),
            ("Dopamine signals surprise", "neurons fire when the outcome differs from the prediction",
             "Moments", "the reader catches where the agent got it wrong"),
            ("Schemas", "new facts that fit what you know are learned faster",
             "Domain knowledge", "facts sit inside an area of work"),
            ("Practice becomes habit", "repeated steps turn automatic",
             "Workflows", "repeated work becomes steps every agent follows")]
    for i, (b, bwhy, f, fwhy) in enumerate(rows):
        y = 60 + i * 96
        s.card(20, y, 560, 80)
        s.text(b, 42, y + 33, 19, c["ink"], 700)
        s.text(bwhy, 42, y + 58, 15, c["mut"])
        acc = i == 2
        s.card(640, y, 540, 80, fill=c["acc_soft"] if acc else c["card"], stroke=c["acc"] if acc else c["line"])
        s.text(f, 662, y + 33, 19, c["acc"] if acc else c["ink"], 700)
        s.text(fwhy, 662, y + 58, 15, c["mut"])
        s.arrow(f"M584,{y + 40} L636,{y + 40}", c["acc"])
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
