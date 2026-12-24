"""What a desktop app or dashboard shows, as plain data: each scope's lessons and whether they are
tested, recent conversations with the problems found in them, and dropping an untested lesson.
Reads only what earlier runs saved; it never calls a model.
"""

from __future__ import annotations

import json
import re

from . import traces
from .config import Org, pseudonym, settings
from .hub import PRODUCTION, Store


def _about(path: str, content: str) -> str:
    """A lesson's one-line description: its frontmatter `description`, else its first line."""
    m = re.search(r"^description:\s*(.+)$", content, re.MULTILINE)
    if m:
        return m.group(1).strip()
    first = next((ln.strip("# ").strip() for ln in content.splitlines() if ln.strip() and ln.strip() != "---"), "")
    return first[:160]


def lessons(org: Org, store: Store, who: str) -> list[dict]:
    """Every scope this person reads, with each lesson marked production, untested or removed."""
    out = []
    for scope in org.scopes_of(pseudonym(who)):
        kb = store.kb(scope)
        latest = kb.pull()
        prod_commit = kb.version(PRODUCTION)
        prod = kb.pull(prod_commit).files if prod_commit else {}
        items = []
        for path in sorted(set(latest.files) | set(prod)):
            if path.startswith("proposals/"):
                continue
            now, live = latest.files.get(path), prod.get(path)
            status = "production" if now == live else ("removed" if now is None else "untested")
            items.append({"path": path, "status": status, "about": _about(path, now or live or ""),
                          "content": now if now is not None else live})
        out.append({"scope": scope, "latest": latest.commit, "production": prod_commit, "lessons": items})
    return out


def drop(store: Store, scope: str, path: str) -> str:
    """Undo an untested lesson: put back the production version of the file, or remove it."""
    kb = store.kb(scope)
    latest = kb.pull()
    prod_commit = kb.version(PRODUCTION)
    live = kb.pull(prod_commit).files.get(path) if prod_commit else None
    if latest.files.get(path) == live:
        return f"{path} is not an untested change in {scope}."
    kb.push({path: live}, parent=latest.commit)
    return f"Dropped the untested change to {path} in {scope}."


def conversations(client, hours: int | None = None, limit: int = 60) -> list[dict]:
    """Recent conversations, newest first, with the problems the reader saved for them."""
    from .config import HOME
    from .reader import make_reader

    hours = hours or settings().review_hours
    convs = traces.recent_conversations(client, settings().trace_projects, hours,
                                        reader=make_reader(None, HOME / "moments", screen=None))
    return [{"thread": c["thread"], "agent": c.get("agent", ""), "person": c["person"],
             "signals": c["signals"], "moments": c["moments"], "lines": c["lines"][:400],
             "size": len(c["lines"])} for c in reversed(convs)][:limit]


def watch_state() -> dict:
    """When the daytime run last looked, and how many conversations it has seen."""
    from .config import HOME

    p = HOME / "watch.json"
    return {"seen": len(json.loads(p.read_text())) if p.exists() else 0,
            "checked": p.stat().st_mtime if p.exists() else None}
