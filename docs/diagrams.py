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
        w = 14 + (28 if logo else 0) + len(label) * 8.4 + 14
        self.card(x, y, w, 36, fill=self.c["bg"], r=18)
        if logo:
            self.logo(logo, x + 13, y + 8, 20)
        self.text(label, x + 14 + (28 if logo else 0), y + 23, 15, self.c["text"], 600)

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
    s = Svg(1600, 700, theme)
    c = s.c
    s.card(40, 60, 430, 540)
    s.text("YOUR COMPANY", 70, 104, 14, c["mut"], 700)
    s.text("People work with their own agents", 70, 134, 20, c["ink"], 700)
    people = [("M", "Maya", "Finance", ["claude", "codex"]), ("O", "Omar", "Finance", ["claude"]),
              ("L", "Li", "Sales", ["opencode"]), ("Y", "You", "Product", ["claude", "codex"])]
    for i, (ini, name, team, agents) in enumerate(people):
        y = 170 + i * 98
        s.card(64, y, 382, 82, fill=c["bg"])
        s.parts.append(f'<circle cx="104" cy="{y + 41}" r="22" fill="{c["acc"] if name == "You" else c["text"]}"/>')
        s.text(ini, 104, y + 47, 17, c["card"] if name != "You" else "#ffffff", 700, "middle")
        s.text(name, 140, y + 36, 17, c["ink"], 700)
        s.text(f"{team} team", 140, y + 60, 14, c["mut"])
        for j, a in enumerate(agents):
            s.logo(a, 400 - j * 38, y + 29, 24)
    for k, (a, name) in enumerate([("claude", "Claude Code"), ("codex", "Codex"), ("opencode", "OpenCode")]):
        s.logo(a, 70 + k * 128, 562, 18, c["mut"])
        s.text(name, 94 + k * 128, 577, 14, c["mut"], 500)
    s.card(540, 40, 520, 580, stroke=c["acc"], width=2.5)
    s.text("KNOWLEDGE FACTORY", 570, 84, 14, c["acc"], 700)
    s.text("Runs every night", 570, 114, 20, c["ink"], 700)
    s.logo("langchain", 1004, 86, 30, c["acc"])
    steps = [("Catch", "a reader agent finds where agents fell short", "LangSmith traces"),
             ("Curate", "groups the same mistake across people, writes the fix", "Deep Agents"),
             ("Prove", "replays past mistakes with old vs new knowledge", "LangSmith experiments"),
             ("Approve", "the owner of that knowledge says yes", "a person"),
             ("Share", "loads into the agents of the right people", "Context Hub")]
    for i, (name, what, tool) in enumerate(steps):
        y = 146 + i * 92
        if i < 4:
            s.parts.append(f'<line x1="586" y1="{y + 41}" x2="586" y2="{y + 103}" stroke="{c["line"]}" stroke-width="2"/>')
        s.num(i + 1, 586, y + 26, acc=(i == 1))
        s.text(name, 614, y + 32, 19, c["acc"] if i == 1 else c["ink"], 700)
        s.text(what, 614, y + 56, 15, c["text"])
        s.text(tool, 614, y + 77, 13, c["mut"], 500)
    s.card(1130, 60, 430, 540)
    s.text("WHAT EACH AGENT GETS", 1160, 104, 14, c["mut"], 700)
    s.text("Only what its person may see", 1160, 134, 20, c["ink"], 700)
    layers = [("Company knowledge", "everyone"), ("Team knowledge", "your team only"),
              ("Your knowledge + memory", "only you"), ("Your agent's own setup", "that agent only")]
    for i, (name, who) in enumerate(layers):
        y = 170 + i * 98
        acc = i == 2
        s.card(1154, y, 382, 82, fill=c["acc_soft"] if acc else c["bg"], stroke=c["acc"] if acc else c["line"])
        s.text(name, 1176, y + 36, 17, c["acc"] if acc else c["ink"], 700)
        s.text(who, 1176, y + 60, 14, c["mut"])
    s.text("Workflows, domain knowledge, rules, memory.", 1160, 578, 15, c["mut"])
    s.arrow("M470,330 L536,330", c["acc"])
    s.text("chats", 503, 316, 13, c["mut"], 500, "middle")
    s.arrow("M1060,330 L1126,330", c["acc"])
    s.text("tested", 1095, 316, 13, c["mut"], 500, "middle")
    s.arrow("M1345,600 L1345,650 L255,650 L255,604", c["mut"], dashed=True)
    s.text("the next session starts with it", 800, 676, 15, c["mut"], 500, "middle")
    s.save(f"overview-{theme}.svg")


def curator(theme):
    """Inside the curator: from moments to the right kind of fix, with the checks every write passes."""
    s = Svg(1600, 640, theme)
    c = s.c
    s.text("INSIDE THE CURATOR", 40, 56, 14, c["acc"], 700)
    s.text("From the moments agents fell short, to the right fix", 40, 88, 24, c["ink"], 700)
    s.card(40, 120, 380, 460)
    s.text("What it reads", 64, 158, 18, c["ink"], 700)
    s.lines(["Moments the reader found: a", "correction, frustration, the same", "ask twice, a preference, a routine",
             "done by hand."], 64, 190, 15, c["text"])
    s.text("Where the work lives", 64, 310, 18, c["ink"], 700)
    for j, (logo, name) in enumerate([("notion", "Notion"), ("github", "GitHub"), ("googledrive", "Drive"),
                                      ("modelcontextprotocol", "any MCP")]):
        s.chip(name, 64 + (j % 2) * 170, 330 + (j // 2) * 48, logo)
    s.lines(["Read-only. Every result keeps", "its access label."], 64, 470, 15)
    s.card(470, 120, 520, 460, stroke=c["acc"], width=2.5)
    for i, (name, what) in enumerate([("Cluster", "the same mistake across chats and people"),
                                      ("Diagnose", "ask why until the cause is clear"),
                                      ("Write", "only what repeats: 2+ chats or 3+ moments"),
                                      ("Account", "every cluster ends with an outcome")]):
        y = 150 + i * 104
        if i < 3:
            s.parts.append(f'<line x1="506" y1="{y + 41}" x2="506" y2="{y + 115}" stroke="{c["line"]}" stroke-width="2"/>')
        s.num(i + 1, 506, y + 26, acc=(i == 1))
        s.text(name, 534, y + 32, 19, c["acc"] if i == 1 else c["ink"], 700)
        s.text(what, 534, y + 58, 15, c["text"])
    outs = [("Workflow", "a step in one kind of work was missing"),
            ("Domain knowledge", "the agent did not understand the field"),
            ("Standard work", "the same failure across many tasks"),
            ("Memory", "how a person likes things done"),
            ("Dropped", "a tool glitch or a one-off")]
    s.text("What it becomes", 1040, 146, 18, c["ink"], 700)
    for i, (name, why) in enumerate(outs):
        y = 166 + i * 82
        s.card(1040, y, 520, 68, dashed=(name == "Dropped"))
        s.text(name, 1062, y + 29, 17, c["ink"], 700)
        s.text(why, 1062, y + 52, 14, c["mut"])
    s.arrow("M420,350 L466,350", c["acc"])
    s.arrow("M990,350 L1036,350", c["acc"])
    s.text("Checked in code on every write: evidence it was shown · its readers could already see it · within limits",
           800, 616, 15, c["mut"], 500, "middle")
    s.save(f"curator-{theme}.svg")


def access(theme):
    """Who sees what: company, teams, people, agents."""
    s = Svg(1600, 520, theme)
    c = s.c
    s.text("WHO SEES WHAT", 40, 56, 14, c["acc"], 700)
    s.text("Knowledge only reaches people who could already see what it was built from", 40, 88, 24, c["ink"], 700)
    s.card(640, 120, 320, 74)
    s.text("Company", 800, 152, 18, c["ink"], 700, "middle")
    s.text("everyone", 800, 176, 14, c["mut"], 400, "middle")
    for x, team in ((260, "Finance team"), (1020, "Sales team")):
        s.card(x, 240, 320, 74)
        s.text(team, x + 160, 272, 18, c["ink"], 700, "middle")
        s.text("its members", x + 160, 296, 14, c["mut"], 400, "middle")
    people = [(80, "Maya", True, ["claude", "codex"]), (400, "Omar", False, ["claude"]),
              (900, "Li", False, ["opencode"]), (1220, "Ana", False, ["codex"])]
    for x, name, acc, agents in people:
        s.card(x, 370, 280, 90, fill=c["acc_soft"] if acc else c["card"], stroke=c["acc"] if acc else c["line"])
        s.text(name, x + 22, 405, 18, c["acc"] if acc else c["ink"], 700)
        s.text("loads company, finance, her own" if acc else "only them and their agents", x + 22, 432, 14,
               c["acc"] if acc else c["mut"])
        for j, a in enumerate(agents):
            s.logo(a, x + 236 - j * 34, 388, 22)
    for d in ("M720,194 L470,236", "M880,194 L1130,236", "M380,314 L240,366", "M460,314 L520,366",
              "M1140,314 L1060,366", "M1220,314 L1340,366"):
        s.arrow(d, c["mut"])
    s.text("A private chat alone never shapes team or company knowledge. Shared knowledge needs evidence the whole team can see.",
           800, 500, 15, c["mut"], 500, "middle")
    s.save(f"access-{theme}.svg")


if __name__ == "__main__":
    for t in THEMES:
        overview(t)
        curator(t)
        access(t)
    print("wrote", ", ".join(p.name for p in sorted(OUT.glob("*.svg"))))
