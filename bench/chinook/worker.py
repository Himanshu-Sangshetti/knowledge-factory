"""The benchmark's working agent: LangChain's text-to-SQL Deep Agent on Chinook.

It gets the team knowledge exactly the way a user's own agent would. The agent's folder holds its
own AGENTS.md and skills (from deepagents/examples/text-to-sql-agent), then `kf sync agents` writes
the production knowledge into it. A Deep Agent reads that folder: AGENTS.md as memory, and
.agents/skills/ as skills.
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from knowledge_factory.curator import flag_tool
from knowledge_factory.hub import Snapshot
from knowledge_factory.sync import sync

from .db import SQL_TOOLS

HERE = Path(__file__).resolve().parent


def agent_folder(snaps: dict[str, Snapshot], root: Path | None = None, extra: str = "") -> Path:
    """A fresh copy of the agent's own files with the person's knowledge synced in (`snaps`:
    scope -> version). `extra` is knowledge given as plain text instead, used when replaying."""
    root = Path(root or tempfile.mkdtemp(prefix="chinook-agent-"))
    shutil.copy(HERE / "AGENTS.md", root / "AGENTS.md")
    shutil.copytree(HERE / "skills", root / ".agents" / "skills", dirs_exist_ok=True)
    sync(snaps, "agents", root)
    if extra:
        with (root / "AGENTS.md").open("a") as f:
            f.write("\n\n" + extra + "\n")
    return root


def make_worker(model, snaps: dict[str, Snapshot], person: str = "", flag_client=None, extra: str = ""):
    from deepagents import create_deep_agent
    from deepagents.backends import FilesystemBackend
    from langgraph.checkpoint.memory import InMemorySaver

    folder = agent_folder(snaps, extra=extra)
    return create_deep_agent(
        model=model,
        tools=[*SQL_TOOLS, flag_tool(agent_name="chinook-agent", person=person, client=flag_client)],
        memory=["/AGENTS.md"],
        skills=["/.agents/skills/"],
        backend=FilesystemBackend(root_dir=folder, virtual_mode=True),
        checkpointer=InMemorySaver(),
        name="chinook-agent",
    )


def final_text(result) -> str:
    for m in reversed(result["messages"]):
        if getattr(m, "type", "") == "ai" and m.content and not getattr(m, "tool_calls", None):
            c = m.content
            return c if isinstance(c, str) else " ".join(b.get("text", "") for b in c if isinstance(b, dict))
    return ""
