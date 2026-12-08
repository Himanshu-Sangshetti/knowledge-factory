"""Run the factory on a Claude subscription instead of an API key.

The curator's tools (and so all of its rules) are served over MCP by `kf curator-server`, and
Claude Code drives the review headless (`claude -p`) with only those tools and the curator's
skills. Replays and the judge call `claude -p` with no tools. Choose it with
KF_MODEL=claude-code (or claude-code:<model>, for example claude-code:sonnet).
"""

from __future__ import annotations

import functools
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

PROMPTS = Path(__file__).parent / "prompts"
MAX_TOOL_CALLS = int(os.environ.get("KF_MAX_TOOL_CALLS", "40"))


def claude(prompt: str, system: str = "", model: str = "", cwd: str | None = None, extra: list[str] = (),
           timeout: int = 1800) -> dict:
    """One headless Claude Code call on the logged-in subscription. Returns its JSON result."""
    cmd = ["claude", "-p", prompt, "--output-format", "json", "--no-session-persistence",
           "--setting-sources", "project", *extra]
    if system:
        cmd += ["--system-prompt", system]
    if model:
        cmd += ["--model", model]
    env = {**os.environ, "TRACE_TO_LANGSMITH": "false"}  # the factory's own calls are not chats to learn from
    env.pop("ANTHROPIC_API_KEY", None)
    done = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd, env=env, timeout=timeout, stdin=subprocess.DEVNULL)
    try:
        out = json.loads(done.stdout)
    except json.JSONDecodeError:
        out = {"is_error": True, "result": (done.stdout + done.stderr)[-2000:]}
    if out.get("is_error"):  # a usage limit or login problem: stop the run, never treat it as an answer
        raise SubscriptionError(str(out.get("result", "")).strip() or "claude -p failed")
    return out


class SubscriptionError(RuntimeError):
    """Claude Code could not answer: a usage limit, a login problem, or a crash."""


def tokens(result: dict) -> int:
    u = result.get("usage") or {}
    return sum(int(u.get(k, 0) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "output_tokens"))


class ClaudeCode(BaseChatModel):
    """A chat model that answers through `claude -p` with no tools, for replays and the judge."""
    model: str = ""

    @property
    def _llm_type(self) -> str:
        return "claude-code"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        system = "\n\n".join(str(m.content) for m in messages if m.type == "system")
        prompt = "\n\n".join(str(m.content) for m in messages if m.type != "system")
        out = claude(prompt, system=system or "Answer the request.", model=self.model, extra=["--tools", ""])
        n = tokens(out)
        msg = AIMessage(content=str(out.get("result", "")), response_metadata={"model_name": "claude-code"},
                        usage_metadata={"input_tokens": n, "output_tokens": 0, "total_tokens": n})
        return ChatResult(generations=[ChatGeneration(message=msg)])


# ---- the curator's tools over MCP --------------------------------------------------------

def serve(state_file: str) -> None:
    """`kf curator-server`: the curator's tools over stdio, with the same checks as in the Deep
    Agent. MCP connectors are reached through `use_connector`. What it saw and wrote is saved to
    `state_file` after every call, for the test step that follows."""
    import asyncio

    from mcp.server.mcpserver import MCPServer

    from .config import load_org
    from .connectors import mcp_tools
    from .curator import make_tools

    from langchain_core.callbacks import UsageMetadataCallbackHandler

    from .config import HOME
    from .models import make_model
    from .reader import make_reader

    calls = {"n": 0}
    usage = UsageMetadataCallbackHandler()
    reader = make_reader(make_model(os.environ.get("KF_READER_MODEL") or None).with_config(callbacks=[usage]),
                         HOME / "moments")
    tools, state = make_tools(stop=lambda: calls["n"] >= MAX_TOOL_CALLS, reader=reader)
    conn = {t.name: t for t in asyncio.run(mcp_tools(load_org().connectors, state["record"]))}

    def dump() -> None:
        read = sum(u.get("total_tokens", 0) for u in usage.usage_metadata.values())
        Path(state_file).write_text(json.dumps({"writes": state.get("writes", []), "convs": state["convs"],
                                                "reader_tokens": read, "clusters": state.get("clusters", []),
                                                "memory_writes": state.get("memory_writes", [])}, default=str))

    server = MCPServer("knowledge-curator", instructions="The knowledge curator's tools. Every write is checked in code.")
    for t in tools:
        @functools.wraps(t.func)
        def call(*a, _fn=t.func, **kw):
            calls["n"] += 1
            try:
                return _fn(*a, **kw)
            finally:
                dump()

        server.add_tool(call, name=t.name, description=t.description)

    if conn:
        listing = "\n".join(f"- {n}: {t.description[:200]} args: {json.dumps(t.args)}" for n, t in conn.items())

        async def use_connector(tool: str, arguments: dict) -> str:
            calls["n"] += 1
            if tool not in conn:
                return f"No connector tool {tool}. Use one of: {', '.join(conn)}."
            return await conn[tool].ainvoke(arguments)

        server.add_tool(use_connector, name="use_connector",
                        description="Call one read-only connector tool. Each result is evidence with an id.\n" + listing)
    dump()
    server.run()


def review(model: str = "") -> tuple[str, dict]:
    """One review by Claude Code on the subscription. Returns its reply and what it saw and wrote."""
    work = Path(tempfile.mkdtemp(prefix="kf-curator-"))
    try:
        shutil.copytree(PROMPTS / "skills", work / ".claude" / "skills")
        state_file = work / "state.json"
        (work / "mcp.json").write_text(json.dumps({"mcpServers": {"kf": {
            "command": sys.executable, "args": ["-m", "knowledge_factory.cli", "curator-server", "--state", str(state_file)],
            "env": {k: v for k, v in os.environ.items() if k.startswith(("KF_", "LANGSMITH_", "OPENWIKI_"))}}}}))
        from .curator import REVIEW_PROMPT, curator_instructions

        out = claude(REVIEW_PROMPT, system=curator_instructions(), model=model, cwd=str(work),
                     extra=["--mcp-config", str(work / "mcp.json"), "--strict-mcp-config", "--tools", "Skill",
                            "--allowedTools", "mcp__kf", "Skill", "--permission-mode", "dontAsk"])
        state = json.loads(state_file.read_text()) if state_file.exists() else {"writes": [], "convs": {}}
        state["tokens"] = tokens(out)
        return str(out.get("result", "")), state
    finally:
        shutil.rmtree(work, ignore_errors=True)
