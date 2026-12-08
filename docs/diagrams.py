"""Draw the README diagrams as SVG in the project's design standard (docs/design.md).

    uv run python docs/diagrams.py
"""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

BG, INK, DIM, HI, HI_INK = "#121416", "#ededed", "#a4a4a4", "#ffd84a", "#121416"
FONT = "'Source Serif 4', 'Source Serif Pro', Georgia, serif"
OUT = Path(__file__).parent


class Svg:
    def __init__(self, w: int, h: int):
        self.w, self.h = w, h
        self.parts = [f'<rect width="{w}" height="{h}" fill="{BG}"/>']

    def box(self, x, y, w, h, title="", sub="", hi=False, dashed=False, num=None, size=26):
        fill, stroke, col = (HI, HI, HI_INK) if hi else ("none", DIM if dashed else INK, INK)
        dash = ' stroke-dasharray="7 6"' if dashed else ""
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="{fill}" '
                          f'stroke="{stroke}" stroke-width="2.4"{dash}/>')
        cy = y + h / 2 + (12 if num else 0) - (12 if sub else 0)
        if num:
            self.parts.append(f'<circle cx="{x + w / 2}" cy="{y + 34}" r="16" fill="none" stroke="{col}" stroke-width="2"/>')
            self.text(str(num), x + w / 2, y + 41, 18, col)
        if title:
            self.text(title, x + w / 2, cy + 9, size, col if not dashed else DIM, bold=not dashed)
        for i, line in enumerate(sub.split("\n") if sub else []):
            self.text(line, x + w / 2, cy + 40 + i * 24, 19, HI_INK if hi else DIM)

    def text(self, s, x, y, size, col=INK, bold=False, anchor="middle"):
        weight = ' font-weight="700"' if bold else ""
        self.parts.append(f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" fill="{col}" '
                          f'text-anchor="{anchor}"{weight}>{escape(s)}</text>')

    def arrow(self, x1, y1, x2, y2, label="", col=INK):
        self.parts.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{col}" stroke-width="2.4" '
                          f'marker-end="url(#a)"/>')
        if label:
            self.text(label, (x1 + x2) / 2 + (10 if x1 == x2 else 0), (y1 + y2) / 2 - 8, 17, DIM,
                      anchor="start" if x1 == x2 else "middle")

    def path(self, d, dashed=False):
        dash = ' stroke-dasharray="7 6"' if dashed else ""
        self.parts.append(f'<path d="{d}" fill="none" stroke="{DIM}" stroke-width="2.4"{dash} marker-end="url(#a2)"/>')

    def save(self, name: str):
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" '
                f'height="{self.h}"><defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
                f'markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{INK}"/></marker>'
                f'<marker id="a2" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
                f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{DIM}"/></marker></defs>')
        (OUT / name).write_text(head + "".join(self.parts) + "</svg>\n")


def architecture():
    s = Svg(1500, 790)
    s.text("Knowledge factory on LangChain", 750, 52, 30, bold=True)
    s.box(40, 110, 300, 150, "Your agents", "Claude Code, Codex,\nOpenCode, Deep Agents")
    s.box(420, 110, 300, 150, "LangSmith", "every chat traced,\nflags from agents")
    s.box(800, 110, 300, 150, "Reader", "notes where the\nagent fell short", num=1)
    s.box(1180, 110, 280, 150, "Connectors", "MCP servers, OpenWiki:\nwhere the work lives", dashed=True)
    s.box(1180, 330, 280, 190, "Curator", "Deep Agent: cluster,\ndiagnose, write", hi=True, num=2)
    s.box(800, 330, 300, 190, "Prove", "replay past moments,\nold vs new knowledge\n(LangSmith experiments)", num=3)
    s.box(420, 330, 300, 190, "Approve", "the owner of the scope;\nuntestable changes\nalways come here", num=4)
    s.box(40, 330, 300, 190, "Share", "sync into CLAUDE.md,\nAGENTS.md and skills", num=5)
    s.box(800, 600, 300, 135, "Context Hub", "knowledge, versioned")
    s.box(1180, 600, 280, 135, "Memory", "notes by day,\ndreaming by night")
    s.arrow(340, 185, 416, 185)
    s.arrow(720, 185, 796, 185)
    s.arrow(1050, 260, 1214, 326)
    s.text("moments", 1150, 278, 17, DIM)
    s.path("M1320,260 L1320,326", dashed=True)
    s.arrow(1180, 425, 1104, 425, "change")
    s.arrow(800, 425, 724, 425, "result")
    s.arrow(420, 425, 344, 425, "live")
    s.arrow(1320, 520, 1320, 596, "remember")
    s.arrow(1250, 520, 1050, 596, "write")
    s.arrow(190, 330, 190, 264, "next session")
    s.save("architecture.svg")


def scopes():
    s = Svg(1300, 490)
    s.box(480, 30, 340, 90, "org", "everyone")
    s.box(160, 170, 340, 90, "team:finance", "its members")
    s.box(800, 170, 340, 90, "team:sales", "its members")
    s.box(40, 320, 260, 135, "person:maya", "only Maya", hi=True)
    s.box(330, 320, 300, 135, "agent:maya-codex", "Maya's Codex,\nreads all Maya reads")
    s.box(670, 320, 260, 135, "person:omar", "only Omar")
    s.box(970, 320, 290, 135, "person:li", "only Li")
    s.arrow(570, 120, 400, 166)
    s.arrow(730, 120, 900, 166)
    s.arrow(250, 260, 170, 316)
    s.arrow(400, 260, 760, 316)
    s.arrow(970, 260, 1100, 316)
    s.arrow(300, 387, 326, 387)
    s.save("scopes.svg")


def kinds():
    s = Svg(1300, 330)
    s.text("Knowledge: how the work is done", 330, 46, 24, bold=True)
    s.text("Memory: about people and past work", 1000, 46, 24, bold=True)
    for i, (t, sub) in enumerate([("Workflows", "steps, order,\nexpected result"), ("Domains", "an area of work:\nterms, rules, facts"),
                                  ("Standard work", "rules for\nevery task")]):
        s.box(30 + i * 210, 80, 190, 170, t, sub, hi=(i == 0), size=22)
    for i, (t, sub) in enumerate([("Profile", "standing\npreferences"), ("Facts", "durable,\none per item"),
                                  ("Past sessions", "what happened,\nwhat worked")]):
        s.box(700 + i * 200, 80, 180, 170, t, sub, size=22)
    s.text("tested before it ships, loaded as skills", 330, 300, 19, DIM)
    s.text("folded in each night, recalled when needed", 1000, 300, 19, DIM)
    s.save("knowledge-and-memory.svg")


if __name__ == "__main__":
    architecture()
    scopes()
    kinds()
    print("wrote", ", ".join(p.name for p in sorted(OUT.glob("*.svg"))))
