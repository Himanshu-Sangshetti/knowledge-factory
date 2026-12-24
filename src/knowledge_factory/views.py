"""What a desktop app or dashboard shows, as plain data: each scope's lessons and whether they are
tested, recent conversations with the problems found in them, and dropping an untested lesson.
Reads only what earlier runs saved; it never calls a model.
"""

from __future__ import annotations

import json
import re

from . import traces
from .config import Org, pseudonym, settings, synced_projects
from .hub import Store
from .people import _production, changed


def _about(path: str, content: str) -> str:
    """A lesson's one-line description: its frontmatter `description`, else its first line."""
    m = re.search(r"^description:\s*(.+)$", content, re.MULTILINE)
    if m:
        return m.group(1).strip()
    first = next((ln.strip("# ").strip() for ln in content.splitlines() if ln.strip() and ln.strip() != "---"), "")
    return first[:160]


def lessons(org: Org, store: Store, who: str) -> list[dict]:
    """Every level this person reads, with each lesson marked production or untested, plus the
    projects of the folders synced on this machine."""
    out = []
    scopes = org.scopes_of(pseudonym(who))
    for scope in scopes[:-1] + [f"project:{p}" for p in synced_projects()] + scopes[-1:]:
        latest, prod = store.kb(scope).pull(), _production(store, scope)
        new = set(changed(latest, prod))
        items = [{"path": p, "status": "untested" if p in new else "production",
                  "about": _about(p, latest.files[p]), "content": latest.files[p]}
                 for p in sorted(latest.files) if not p.startswith("proposals/")]
        out.append({"scope": scope, "latest": latest.commit, "production": prod.commit, "lessons": items})
    return out


def drop(store: Store, scope: str, path: str) -> str:
    """Undo an untested lesson: put back its production version, or remove it."""
    kb = store.kb(scope)
    latest, prod = kb.pull(), _production(store, scope)
    if path not in changed(latest, prod):
        return f"{path} is not an untested change in {scope}."
    kb.push({path: prod.files.get(path)}, parent=latest.commit)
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
    """When the daytime run last looked, and how many conversations with problems it has seen."""
    from .config import HOME

    p = HOME / "watch.json"
    return {"seen": len(json.loads(p.read_text())) if p.exists() else 0,
            "checked": p.stat().st_mtime if p.exists() else None}


TRACER_LOGS = (".claude/state/langsmith_plugins_base/tracer.log", ".codex/langsmith_plugins_base/tracer.log")


def tracing_problem(hours: float = 6) -> str:
    """Why chats are not reaching LangSmith right now, read from the tracing plugins' own logs; '' when
    nothing was dropped lately. A key on file does not mean uploads land: a full plan drops every run."""
    from datetime import UTC, datetime, timedelta
    from pathlib import Path

    since, why = datetime.now(UTC) - timedelta(hours=hours), ""
    for rel in TRACER_LOGS:
        log = Path.home() / rel
        if not log.is_file():
            continue
        with log.open("rb") as f:
            f.seek(max(0, log.stat().st_size - 200_000))
            lines = f.read().decode(errors="replace").splitlines()
        for line in reversed(lines):
            if " DROPPED run " not in line:
                continue
            try:
                when = datetime.fromisoformat(line.split(" ", 1)[0].replace("Z", "+00:00"))
            except ValueError:
                continue
            if when < since:
                break
            limit = "usage limit" in line or any("usage limit" in ln for ln in lines[-400:])
            why = ("your LangSmith plan's monthly trace limit is used up, so new chats are not saved"
                   if limit else "new chats are failing to upload, so the factory cannot read them")
            break
    return why


def connections() -> list[dict]:
    """What this machine has hooked up: agent plans, the trace store, the chat screen, the runs."""
    import os
    import shutil
    import time
    from pathlib import Path

    from .setup import LABEL

    checked, problem = watch_state()["checked"], tracing_problem()
    return [
        {"name": "Claude Code", "ok": bool(shutil.which("claude")), "detail": "your Claude plan runs the factory"},
        {"name": "Codex", "ok": bool(shutil.which("codex")), "detail": "your ChatGPT plan, as a second agent"},
        {"name": "LangSmith", "ok": bool(os.environ.get("LANGSMITH_API_KEY")) and not problem,
         "detail": problem or "where chats and lessons live"},
        {"name": "raven-1", "ok": bool(os.environ.get("OPENROUTER_API_KEY")) and os.environ.get("KF_RAVEN") != "off",
         "detail": "screens chats so only ones with problems are read"},
        {"name": "Nightly run", "ok": (Path.home() / f"Library/LaunchAgents/{LABEL}.plist").exists(),
         "detail": "tests the day's lessons"},
        {"name": "Daytime run", "ok": bool(checked and time.time() - checked < 3600),
         "detail": "learns from new problems during the day"},
    ]
