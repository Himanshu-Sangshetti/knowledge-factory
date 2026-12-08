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


def lane(s, y, h, icon, title, sub=""):
    """One layer of the system: a wide container with a round icon badge."""
    s.box(30, y, 1540, h, "inner", r=24)
    badge(s, icon, 50, y + 40, title, sub)


def tool(s, x, y, icon, name, lines):
    s.box(x, y, 180, 150, "white")
    plain_icon(s, icon, x + 16, y + 18, 24, TINT["blue"])
    s.text(name, x + 50, y + 38, 19, LC["ink"], 600, "start")
    for k, line in enumerate(lines):
        s.text(line, x + 18, y + 74 + k * 22, 15, LC["sub"], 400, "start")


def row_step(s, x, y, icon, title, sub, tint):
    s.box(x, y, 460, 70, "white", r=12, width=1.5)
    plain_icon(s, icon, x + 16, y + 22, 26, tint)
    s.text(title, x + 56, y + 30, 18, LC["ink"], 600, "start")
    s.text(sub, x + 56, y + 53, 15, LC["sub"], 400, "start")


def items(s, x, y, entries, tint):
    """Icon and label pairs in one line, spaced by the label length."""
    for icon, label in entries:
        plain_icon(s, icon, x, y - 15, 20, tint)
        s.text(label, x + 27, y, 15, LC["ink"], 500, "start")
        x += 27 + len(label) * 8 + 20


def architecture(theme):
    """The whole system in four layers: a chat, the nightly run with its test, Context Hub with
    memory and knowledge for each tier, then approval and loading back into every agent."""
    if theme != "light":
        return
    s = Plain(1600, 1830)
    badge(s, "refresh-cw", 30, 58, "The knowledge factory on LangChain")

    # 1. during a chat
    lane(s, 100, 250, "message-square", "During a chat")
    s.box(50, 175, 280, 150, "white")
    s.text("Your agent", 70, 208, 20, LC["ink"], 600, "start")
    for k, (logo, name) in enumerate([("claude", "Claude Code"), ("codex", "Codex"), ("opencode", "OpenCode")]):
        plain_logo(s, logo, 70, 226 + k * 30, 19)
        s.text(name, 100, 241 + k * 30, 16, LC["ink"], 400, "start")
    tool(s, 350, 175, "search", "recall", ["looks up memory", "from every tier", "it reads"])
    tool(s, 545, 175, "pencil", "remember", ["notes a fact or", "preference, saved", "tonight"])
    tool(s, 740, 175, "flag", "flag", ["marks knowledge", "that was missing", "or wrong"])
    tool(s, 935, 175, "check-check", "approve", ["says yes to a", "change or to a", "costly test"])
    s.box(1170, 175, 380, 150, "peach")
    plain_icon(s, "activity", 1190, 195, 28, TINT["peach"])
    s.text("LangSmith tracing", 1230, 217, 20, LC["ink"], 600, "start")
    s.text("every chat and every flag,", 1192, 262, 16, LC["sub"], 400, "start")
    s.text("with names replaced by a code", 1192, 286, 16, LC["sub"], 400, "start")
    s.arrow("M1115,250 L1166,250")

    # 2. every night
    lane(s, 380, 570, "moon", "Every night")
    s.text("kf run, on your machine or as a Managed Deep Agent on a schedule", 1550, 426, 15, LC["sub"], 400, "end")
    s.arrow("M1360,325 L1360,358 L285,358 L285,446")
    step(s, 50, 450, 260, 180, "scan-search", "Reader agent", "reads whole chats, finds\ncorrections, repeats\nand gaps", "peach")
    s.box(50, 660, 260, 130, "white", dashed=True)
    s.text("Your sources", 70, 692, 18, LC["ink"], 600, "start")
    for k, (logo, name) in enumerate([("notion", "Notion"), ("github", "GitHub"), ("googledrive", "Drive"),
                                      ("modelcontextprotocol", "MCP")]):
        plain_logo(s, logo, 70 + (k % 2) * 115, 712 + (k // 2) * 34, 18)
        s.text(name, 96 + (k % 2) * 115, 727 + (k // 2) * 34, 15, LC["ink"], 400, "start")
    s.box(350, 450, 340, 180, "blue")
    plain_icon(s, "brain", 504, 468, 32, TINT["blue"])
    s.text("Curator", 520, 530, 22, LC["ink"], 500)
    s.box(420, 548, 200, 44, "blue", r=10)
    s.parts[-1] = s.parts[-1].replace(LC["blue"][0], LC["solid"]).replace(LC["blue"][1], LC["solid"])
    s.text("Deep Agents", 520, 577, 17, "#ffffff", 600)
    s.text("groups moments across chats, asks why", 520, 614, 15, LC["sub"])
    s.text("One-offs and tool glitches are dropped.", 520, 672, 15, LC["sub"])
    s.arrow("M310,540 L346,540")
    s.arrow("M310,725 L520,725 L520,692")
    # the curator sorts each lesson
    s.box(740, 450, 270, 110, "green")
    plain_icon(s, "folder", 758, 466, 24, TINT["green"])
    s.text("Knowledge", 792, 486, 19, LC["ink"], 600, "start")
    s.text("a way of doing work,", 760, 520, 15, LC["sub"], 400, "start")
    s.text("seen in 2 or more chats", 760, 542, 15, LC["sub"], 400, "start")
    s.box(740, 580, 270, 100, "blue")
    plain_icon(s, "folder", 758, 596, 24, TINT["blue"])
    s.text("Memory note", 792, 616, 19, LC["ink"], 600, "start")
    s.text("what someone likes,", 760, 646, 15, LC["sub"], 400, "start")
    s.text("or what happened", 760, 668, 15, LC["sub"], 400, "start")
    s.arrow("M690,505 L736,505")
    s.arrow("M690,590 L712,590 L712,630 L736,630")
    s.box(740, 706, 270, 76, "blue", r=38)
    s.parts[-1] = s.parts[-1].replace(LC["blue"][0], LC["solid"]).replace(LC["blue"][1], LC["solid"])
    plain_icon(s, "moon", 764, 730, 26, "#ffffff")
    s.text("Dreaming", 802, 738, 19, "#ffffff", 600, "start")
    s.text("LangMem folds notes in", 802, 760, 15, "#dbe9ff", 400, "start")
    s.arrow("M875,680 L875,702")
    # the test
    s.box(1050, 440, 500, 490, "purple", r=20)
    plain_icon(s, "flask-conical", 1070, 458, 28, TINT["purple"])
    s.text("Prove", 1108, 480, 21, LC["ink"], 600, "start")
    s.text("a LangSmith experiment", 1530, 480, 15, LC["sub"], 400, "end")
    row_step(s, 1070, 500, "database", "1  Dataset", "past chats it should fix, and ones it must not break",
             TINT["purple"])
    row_step(s, 1070, 582, "refresh-cw", "2  Replay", "production version vs new version, 3 runs each",
             TINT["purple"])
    row_step(s, 1070, 664, "scale", "3  Judge", "did the person get what they wanted? yes or no",
             TINT["purple"])
    s.text("4  Decide", 1086, 768, 18, LC["ink"], 600, "start")
    for k, (kind, icon, t) in enumerate([("green", "check-check", "Better: to staging"),
                                         ("white", "eye", "Same: you decide"),
                                         ("peach", "undo-2", "Worse: roll back"),
                                         ("white", "hourglass", "Costly: asks you first")]):
        x, y = 1070 + (k % 2) * 235, 786 + (k // 2) * 66
        s.box(x, y, 225, 56, kind, r=12, width=1.5)
        plain_icon(s, icon, x + 14, y + 16, 22, TINT[kind])
        s.text(t, x + 46, y + 34, 15, LC["ink"], 500, "start")
    s.arrow("M1010,505 L1046,505")
    for y in (570, 652):
        s.arrow(f"M1300,{y} L1300,{y + 10}")

    # 3. context hub
    lane(s, 990, 570, "database", "LangSmith Context Hub", "two versioned repos per tier: memory and knowledge")
    s.arrow("M875,782 L875,1046")
    s.arrow("M1300,930 L1300,1046")
    s.text("Memory", 500, 1074, 19, LC["ink"], 600, "start")
    s.text("recalled in a chat, not tested", 590, 1074, 15, LC["sub"], 400, "start")
    s.text("Knowledge", 980, 1074, 19, LC["ink"], 600, "start")
    s.text("tested, then latest → staging → production", 1100, 1074, 15, LC["sub"], 400, "start")
    tiers = [("building-2", "Company", "read by everyone"), ("users", "Team", "read by its members"),
             ("user-round", "Person", "read by that person's agents"), ("bot", "Agent", "one agent setup only")]
    for k, (icon, name, who) in enumerate(tiers):
        x, y = 50 + k * 40, 1090 + k * 96
        s.box(x, y, 1550 - x, 84, "white", r=14, width=1.5)
        plain_icon(s, icon, x + 18, y + 18, 26, TINT["white"])
        s.text(name, x + 56, y + 38, 19, LC["ink"], 600, "start")
        s.text(who, x + 56, y + 62, 15, LC["sub"], 400, "start")
        s.box(500, y + 10, 460, 64, "blue", r=10, width=1.5)
        items(s, 518, y + 48, [("user-round", "Profile"), ("file-text", "Facts"), ("history", "Past sessions"),
                               ("notebook-pen", "Notes")], TINT["blue"])
        s.box(980, y + 10, 550, 64, "green", r=10, width=1.5)
        items(s, 998, y + 48, [("workflow", "Workflows"), ("book-open", "Domains"), ("list-checks", "Standard work"),
                               ("target", "Goals")], TINT["green"])
    s.text("An agent reads its own tier and every tier above it. A lesson is saved in the narrowest tier where it "
           "is true, and only if every reader of that tier could already see its evidence.", 50, 1500, 15,
           LC["sub"], 400, "start")
    s.text("Profile preferences are also written into the instructions. The curator reads memory while it "
           "reviews, so a habit seen in more chats can become knowledge.", 50, 1526, 15, LC["sub"], 400, "start")

    # 4. approve and load
    s.box(500, 1600, 420, 110, "purple")
    plain_icon(s, "badge-check", 524, 1626, 30, TINT["purple"])
    s.text("Owner approves", 568, 1646, 21, LC["ink"], 600, "start")
    s.text("staging becomes production,", 568, 1674, 15, LC["sub"], 400, "start")
    s.text("by asking their own agent", 568, 1696, 15, LC["sub"], 400, "start")
    s.box(960, 1600, 590, 110, "green")
    plain_icon(s, "share-2", 984, 1626, 30, TINT["green"])
    s.text("Every agent loads its tiers", 1028, 1646, 21, LC["ink"], 600, "start")
    s.text("knowledge and preferences: into CLAUDE.md or AGENTS.md, and skills", 1028, 1674, 15, LC["sub"], 400,
           "start")
    s.text("the rest of memory: by recall, when it is needed", 1028, 1696, 15, LC["sub"], 400, "start")
    s.arrow("M710,1560 L710,1596")
    s.arrow("M920,1655 L956,1655")
    s.arrow("M1255,1710 L1255,1745 L14,1745 L14,250 L46,250")
    for k, (kind, t) in enumerate([("peach", "Andon: catch"), ("blue", "Kaizen: curate"),
                                   ("purple", "Jidoka: prove, approve"), ("green", "Yokoten: share")]):
        x = 330 + k * 250
        s.box(x, 1784, 22, 22, kind, r=5, width=1.5)
        s.text(t, x + 32, 1802, 17, LC["ink"], 400, "start")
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
