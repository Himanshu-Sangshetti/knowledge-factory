"""Copy the package, curator instructions and curator skills into factory/ before `mda deploy`
(mda build does not follow symlinks).

    uv run python scripts/sync_factory.py
"""

from __future__ import annotations

import filecmp
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "knowledge_factory"
DST = ROOT / "factory" / "knowledge_factory"
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc")


def instructions() -> str:
    return (SRC / "prompts" / "curator.md").read_text().strip() + "\n"


def differs() -> list[str]:
    out = []
    cmp = filecmp.dircmp(SRC, DST, ignore=["__pycache__"]) if DST.exists() else None
    if cmp is None:
        return ["factory/knowledge_factory missing"]

    def walk(c, rel=""):
        out.extend(f"{rel}{n}" for n in c.left_only + c.right_only + c.diff_files)
        for name, sub in c.subdirs.items():
            walk(sub, f"{rel}{name}/")

    walk(cmp)
    skills = filecmp.dircmp(SRC / "prompts" / "skills", ROOT / "factory" / "skills") if (ROOT / "factory" / "skills").exists() else None
    if skills is None:
        out.append("factory/skills missing")
    else:
        walk(skills, "skills/")
    inst = ROOT / "factory" / "instructions.md"
    if not inst.exists() or inst.read_text() != instructions():
        out.append("factory/instructions.md")
    return out


if __name__ == "__main__":
    if "--check" in sys.argv:
        bad = differs()
        print("factory/ is up to date" if not bad else "out of date: " + ", ".join(bad))
        sys.exit(1 if bad else 0)
    shutil.rmtree(DST, ignore_errors=True)
    shutil.copytree(SRC, DST, ignore=IGNORE)
    (ROOT / "factory" / "instructions.md").write_text(instructions())
    shutil.rmtree(ROOT / "factory" / "skills", ignore_errors=True)
    shutil.copytree(SRC / "prompts" / "skills", ROOT / "factory" / "skills", ignore=IGNORE)
    print("factory/ updated")
