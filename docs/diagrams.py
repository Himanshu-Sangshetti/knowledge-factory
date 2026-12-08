"""Draw the README diagrams as SVG, light and dark, in the design standard (docs/design.md).

    uv run python docs/diagrams.py
"""

from __future__ import annotations

import re
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).parent
FONT = "Inter, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"
THEMES = {
    "light": dict(bg="#f6f1e9", card="#fffcf7", line="#e9e1d5", text="#2b2621", ink="#16140f", mut="#8c8277",
                  acc="#e4572e", acc_soft="#fbe3d8"),
    "dark": dict(bg="#16140f", card="#221f1a", line="#3a342c", text="#efe8dc", ink="#fffcf7", mut="#a39a8d",
                 acc="#f0693f", acc_soft="#3a2219"),
}


def icon_path(name: str) -> str:
    return re.search(r'<path d="([^"]+)"', (OUT / "icons" / f"{name}.svg").read_text()).group(1)


class Svg:
    def __init__(self, w: int, h: int, theme: str):
        self.w, self.h, self.c, self.n = w, h, THEMES[theme], 0
        self.parts = [f'<rect width="{w}" height="{h}" rx="18" fill="{self.c["bg"]}"/>']

    def card(self, x, y, w, h, fill=None, stroke=None, dashed=False, r=14, width=1.5):
        dash = ' stroke-dasharray="6 5"' if dashed else ""
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill or self.c["card"]}" '
                          f'stroke="{stroke or self.c["line"]}" stroke-width="{width}"{dash}/>')

    def text(self, s, x, y, size=16, col=None, weight=400, anchor="start"):
        self.parts.append(f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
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


def overview(theme):
    """The whole loop: a company's people and agents, the factory, what each agent gets back."""
    s = Svg(1200, 640, theme)
    c = s.c
    s.card(20, 40, 330, 520)
    s.text("YOUR COMPANY", 44, 80, 15, c["mut"], 700)
    s.text("People and their agents", 44, 110, 21, c["ink"], 700)
    people = [("M", "Maya", "Finance", ["claude", "codex"]), ("O", "Omar", "Finance", ["claude"]),
              ("L", "Li", "Sales", ["opencode"]), ("Y", "You", "Product", ["claude", "codex"])]
    for i, (ini, name, team, agents) in enumerate(people):
        y = 136 + i * 90
        you = name == "You"
        s.card(40, y, 290, 76, fill=c["bg"])
        s.parts.append(f'<circle cx="78" cy="{y + 38}" r="21" fill="{c["acc"] if you else c["text"]}"/>')
        s.text(ini, 78, y + 45, 18, "#ffffff" if you else c["card"], 700, "middle")
        s.text(name, 112, y + 34, 19, c["ink"], 700)
        s.text(team, 112, y + 58, 16, c["mut"])
        for j, a in enumerate(agents):
            s.logo(a, 290 - j * 38, y + 26, 26)
    for x, (a, name) in zip((44, 168, 248), [("claude", "Claude Code"), ("codex", "Codex"), ("opencode", "OpenCode")]):
        s.logo(a, x, 522, 18, c["mut"])
        s.text(name, x + 23, 536, 14, c["mut"], 500)
    s.card(400, 20, 400, 560, stroke=c["acc"], width=2.5)
    s.text("KNOWLEDGE FACTORY", 428, 62, 15, c["acc"], 700)
    s.text("Every night", 428, 92, 21, c["ink"], 700)
    s.logo("langchain", 746, 62, 30, c["acc"])
    steps = [("Catch", "finds where agents fell short"), ("Curate", "groups mistakes, writes the fix"),
             ("Prove", "replays past mistakes, old vs new"), ("Approve", "the owner says yes"),
             ("Share", "loads into the right agents")]
    for i, (name, what) in enumerate(steps):
        y = 122 + i * 90
        if i < 4:
            s.parts.append(f'<line x1="444" y1="{y + 41}" x2="444" y2="{y + 101}" stroke="{c["line"]}" stroke-width="2"/>')
        s.num(i + 1, 444, y + 26, acc=(i == 1))
        s.text(name, 474, y + 32, 21, c["acc"] if i == 1 else c["ink"], 700)
        s.text(what, 474, y + 58, 17, c["text"])
    s.card(850, 40, 330, 520)
    s.text("EACH AGENT GETS", 874, 80, 15, c["mut"], 700)
    s.text("What its person may see", 874, 110, 21, c["ink"], 700)
    layers = [("Company", "everyone"), ("Team", "your team"), ("Yours + memory", "only you"), ("Your agent's setup", "that agent")]
    for i, (name, who) in enumerate(layers):
        y = 136 + i * 90
        acc = i == 2
        s.card(870, y, 290, 76, fill=c["acc_soft"] if acc else c["bg"], stroke=c["acc"] if acc else c["line"])
        s.text(name, 892, y + 34, 19, c["acc"] if acc else c["ink"], 700)
        s.text(who, 892, y + 58, 16, c["mut"])
    s.text("workflows · domains · rules", 874, 537, 15, c["mut"], 500)
    s.arrow("M350,300 L396,300", c["acc"])
    s.arrow("M800,300 L846,300", c["acc"])
    s.arrow("M1015,560 L1015,606 L185,606 L185,564", c["mut"], dashed=True)
    s.text("the next session starts with it", 600, 630, 16, c["mut"], 500, "middle")
    s.save(f"overview-{theme}.svg")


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
    """Who sees what: company, teams, people, agents."""
    s = Svg(1200, 470, theme)
    c = s.c
    s.text("WHO SEES WHAT", 20, 44, 15, c["acc"], 700)
    s.text("Knowledge reaches only people who could see its source", 20, 76, 25, c["ink"], 700)
    s.card(480, 104, 240, 70)
    s.text("Company", 600, 134, 20, c["ink"], 700, "middle")
    s.text("everyone", 600, 158, 16, c["mut"], 400, "middle")
    for x, team in ((180, "Finance"), (780, "Sales")):
        s.card(x, 214, 240, 70)
        s.text(team, x + 120, 244, 20, c["ink"], 700, "middle")
        s.text("its members", x + 120, 268, 16, c["mut"], 400, "middle")
    people = [(20, "Maya", True, ["claude", "codex"]), (310, "Omar", False, ["claude"]),
              (620, "Li", False, ["opencode"]), (910, "Ana", False, ["codex"])]
    for x, name, acc, agents in people:
        s.card(x, 330, 270, 86, fill=c["acc_soft"] if acc else c["card"], stroke=c["acc"] if acc else c["line"])
        s.text(name, x + 20, 366, 20, c["acc"] if acc else c["ink"], 700)
        s.text("loads company, finance, hers" if acc else "only them", x + 20, 394, 16, c["acc"] if acc else c["mut"])
        for j, a in enumerate(agents):
            s.logo(a, x + 226 - j * 36, 346, 24)
    for d in ("M540,174 L340,210", "M660,174 L860,210", "M270,284 L170,326", "M330,284 L430,326",
              "M870,284 L770,326", "M930,284 L1030,326"):
        s.arrow(d, c["mut"])
    s.text("A private chat alone never shapes shared knowledge.", 600, 452, 17, c["mut"], 500, "middle")
    s.save(f"access-{theme}.svg")


def brain(theme):
    """Why it works: how a brain builds knowledge, and the part of the factory that does the same."""
    s = Svg(1200, 640, theme)
    c = s.c
    s.text("WHY IT WORKS", 20, 44, 15, c["acc"], 700)
    s.text("It learns the way a brain does", 20, 76, 25, c["ink"], 700)
    s.text("In the brain", 20, 120, 17, c["mut"], 700)
    s.text("In the factory", 640, 120, 17, c["mut"], 700)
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
        y = 136 + i * 96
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
        overview(t)
        curator(t)
        access(t)
        brain(t)
    print("wrote", ", ".join(p.name for p in sorted(OUT.glob("*.svg"))))
