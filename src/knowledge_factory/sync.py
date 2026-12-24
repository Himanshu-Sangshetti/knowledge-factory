"""Write a person's live knowledge into their agent's own files: standard work, goals and standing
preferences in a marked block of CLAUDE.md or AGENTS.md, workflows and domains as skills. The
person's own text and skills are never touched.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from .hub import Snapshot

START = "<!-- knowledge-factory:start -->"
END = "<!-- knowledge-factory:end -->"
MANIFEST = ".knowledge-factory.json"
TARGETS = {"claude": ("CLAUDE.md", ".claude/skills"), "codex": ("AGENTS.md", ".agents/skills"),
           "opencode": ("AGENTS.md", ".agents/skills"), "agents": ("AGENTS.md", ".agents/skills")}
# Inside a git repo the knowledge goes to files git never commits, so a person's knowledge stays theirs.
LOCAL = {"CLAUDE.md": "CLAUDE.local.md", "AGENTS.md": "AGENTS.override.md"}
FLAG_LINE = ("When this knowledge is missing, wrong or unclear for your task, or a person corrects you, "
             "call the `flag_knowledge` tool with the topic and what was wrong. Use `recall` to look up "
             "facts and preferences, and `remember` to save one the person tells you. Do not edit this block.")


def _domain_skill(topic: str, body: str) -> str:
    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    title = lines[0].lstrip("# ").strip() if lines else topic
    covers = next((ln.split(":", 1)[1].strip() for ln in lines if ln.lower().startswith("covers:")), title)
    return (f"---\nname: domain-{topic}\ndescription: How {title} works here ({covers}). Use when the work "
            f"touches {title.lower()}.\n---\n\n{body.strip()}\n")


def skills(snaps: dict[str, Snapshot]) -> dict[str, dict[str, str]]:
    """name -> {file: content}; later (narrower) scopes override earlier ones. Domain topics
    become skills named domain-<topic>."""
    out: dict[str, dict[str, str]] = {}
    for snap in snaps.values():
        names = {p.split("/")[1] for p in snap.files if p.startswith("skills/")}
        for name in names:
            out[name] = {p.split("/", 2)[2]: c for p, c in snap.files.items() if p.startswith(f"skills/{name}/")}
        for p, c in snap.files.items():
            if p.startswith("domain/"):
                topic = p[len("domain/"):-len(".md")]
                out[f"domain-{topic}"] = {"SKILL.md": _domain_skill(topic, c)}
    return out


def _body(skill: str) -> str:
    """A skill without its --- header block."""
    if skill.startswith("---"):
        skill = skill.split("---", 2)[-1]
    return skill.strip()


def preferences(memories: dict[str, dict] | None) -> list[str]:
    """Standing preferences from each level's memory profile."""
    return [f"({scope}) {p}" for scope, data in (memories or {}).items()
            for p in (data or {}).get("profile", {}).get("preferences", [])]


def text(snaps: dict[str, Snapshot], full_skills: bool = False, memories: dict[str, dict] | None = None) -> str:
    """The knowledge as instructions. `full_skills` inlines every workflow and domain topic (used
    when replaying)."""
    parts = []
    goals = [f"({scope}) " + snap.files["goals.md"].strip() for scope, snap in snaps.items()
             if snap.files.get("goals.md", "").strip()]
    if goals:
        parts.append("## Goals\n\n" + "\n\n".join(goals))
    rules = [f"({scope}) " + _body(snap.files["skills/standard-work/SKILL.md"]) for scope, snap in snaps.items()
             if snap.files.get("skills/standard-work/SKILL.md", "").strip()]
    if rules:
        parts.append("## Standard work (every task)\n\n" + "\n\n".join(rules))
    prefs = preferences(memories)
    if prefs:
        parts.append("## How to work with this person\n\n" + "\n".join(f"- {p}" for p in prefs))
    sk = skills(snaps)
    if sk and full_skills:
        parts += [f"## Skill: {n}\n\n{files.get('SKILL.md', '').strip()}" for n, files in sorted(sk.items())]
    elif sk:
        parts.append("Skills (workflows and domain topics): " + ", ".join(f"`{n}`" for n in sorted(sk)))
    return "\n\n".join(parts)


UNTESTED_LINE = ("Knowledge marked untested is new today and not yet proven. Follow it, and call "
                 "`flag_knowledge` if it is wrong.")


def block(snaps: dict[str, Snapshot], memories: dict[str, dict] | None = None, untested: set[str] = frozenset()) -> str:
    versions = ", ".join(f"{s} {(snap.commit or 'none')[:8]}" + (" untested" if s in untested else "")
                         for s, snap in snaps.items())
    head = [START, f"## Company knowledge ({versions})", "", FLAG_LINE, ""]
    head += [UNTESTED_LINE, ""] if untested else []
    return "\n".join(head + [text(snaps, memories=memories) or "(No knowledge yet.)", END])


def replace_block(text_: str, new_block: str) -> str:
    if START in text_ and END in text_:
        head, rest = text_.split(START, 1)
        return head + new_block + rest.split(END, 1)[1]
    sep = "" if not text_ else ("\n" if text_.endswith("\n") else "\n\n")
    return text_ + sep + new_block + "\n"


def sync(snaps: dict[str, Snapshot], target: str, root: Path, memories: dict[str, dict] | None = None,
         untested: set[str] = frozenset()) -> dict:
    """Write `snaps` (scope -> snapshot, broadest first) into `root` for `target`. `memories`
    (scope -> items) supplies the standing preferences; `untested` scopes are marked as such."""
    if target not in TARGETS:
        raise ValueError(f"target must be one of {sorted(TARGETS)}")
    instr_name, skills_dir = TARGETS[target]
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    instr = root / instr_name
    exclude = _exclude_file(root)
    if exclude:  # Codex reads one file per folder, so its local file carries the shared AGENTS.md too
        shared = instr.read_text() if instr_name == "AGENTS.md" and instr.exists() else ""
        instr = root / LOCAL[instr_name]
        base = shared if shared else (instr.read_text() if instr.exists() else "")
    else:
        base = instr.read_text() if instr.exists() else ""
    instr.write_text(replace_block(base, block(snaps, memories, untested)))

    man_path = root / MANIFEST
    manifest = json.loads(man_path.read_text()) if man_path.exists() else {}
    owned = set(manifest.get(target, {}).get("skills", []))
    written = set()
    for name, files in skills(snaps).items():
        dest = root / skills_dir / name
        mine = dest / "SKILL.md"
        if mine.exists() and name not in owned and mine.read_text() != files.get("SKILL.md"):
            continue  # a skill the person wrote themselves with the same name: leave it alone
        shutil.rmtree(dest, ignore_errors=True)
        for f, content in files.items():
            (dest / f).parent.mkdir(parents=True, exist_ok=True)
            (dest / f).write_text(content)
        written.add(name)
    removed = sorted(owned - written)
    for name in removed:
        shutil.rmtree(root / skills_dir / name, ignore_errors=True)
    manifest[target] = {"versions": {s: snap.commit for s, snap in snaps.items()}, "skills": sorted(written)}
    man_path.write_text(json.dumps(manifest, indent=2) + "\n")
    if exclude:
        _ignore(exclude, root, [instr, man_path, *(root / skills_dir / n for n in written)])
    return {"instructions": str(instr), "skills": sorted(written), "removed": removed}


def _exclude_file(root: Path) -> Path | None:
    """The repo's own local ignore list (never committed), or None outside a git repo."""
    done = subprocess.run(["git", "-C", str(root), "rev-parse", "--git-path", "info/exclude"],
                          capture_output=True, text=True, check=False)
    return (root / done.stdout.strip()).resolve() if done.returncode == 0 else None


def _ignore(exclude: Path, root: Path, paths: list[Path]) -> None:
    top = Path(subprocess.run(["git", "-C", str(root), "rev-parse", "--show-toplevel"],
                              capture_output=True, text=True, check=False).stdout.strip())
    have = exclude.read_text().splitlines() if exclude.exists() else []
    new = ["/" + str(p.resolve().relative_to(top.resolve())) for p in paths]
    new = [n for n in new if n not in have]
    if new:
        exclude.parent.mkdir(parents=True, exist_ok=True)
        exclude.write_text("\n".join([*have, *new]) + "\n")
