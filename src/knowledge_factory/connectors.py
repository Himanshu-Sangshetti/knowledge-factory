"""Connectors the curator reads, over MCP. Only the tools named in the company file are loaded,
and every result is evidence carrying the connector's access label.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Callable

MAX_RESULT = 8000  # characters of one result the curator reads


@asynccontextmanager
async def session(cfg: dict):
    """An open MCP session to one connector's server."""
    from mcp import ClientSession

    if cfg.get("url"):
        from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

        headers = {"Authorization": f"Bearer {os.environ.get(cfg['auth_env'], '')}"} if cfg.get("auth_env") else None
        async with create_mcp_http_client(headers=headers) as http, \
                streamable_http_client(cfg["url"], http_client=http) as streams:
            async with ClientSession(streams[0], streams[1]) as s:
                await s.initialize()
                yield s
    else:
        from mcp.client.stdio import StdioServerParameters, stdio_client

        params = StdioServerParameters(command=cfg["command"], args=list(cfg.get("args", [])),
                                       env={**os.environ, **cfg.get("env", {})})
        async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
            await s.initialize()
            yield s


def _text(result) -> str:
    parts = [getattr(c, "text", None) or str(c) for c in getattr(result, "content", [])]
    return ("ERROR: " if getattr(result, "is_error", False) else "") + "\n".join(parts)


def wrap(name: str, tool, access: str, record: Callable[[str, str], str]):
    """A connector tool whose every result becomes evidence. `tool` is any LangChain tool."""
    from langchain_core.tools import StructuredTool

    async def run(**kwargs):
        out = await tool.ainvoke(kwargs)
        text = out if isinstance(out, str) else str(out)
        if len(text) > MAX_RESULT:
            text = text[:MAX_RESULT] + f"\n[... {len(text) - MAX_RESULT} more characters cut]"
        return f"(evidence id {record(name, access)}, {access})\n{text}"

    return StructuredTool.from_function(coroutine=run, name=f"{name}_{tool.name}",
                                        description=f"[{name}, read-only] {tool.description}",
                                        args_schema=tool.args_schema)


def _remote(cfg: dict, t):
    """One MCP tool as a LangChain tool; each call opens its own session."""
    from langchain_core.tools import StructuredTool

    async def call(**kwargs):
        async with session(cfg) as s:
            return _text(await s.call_tool(t.name, kwargs))

    return StructuredTool.from_function(coroutine=call, name=t.name, description=t.description or t.name,
                                        args_schema=t.input_schema)


async def mcp_tools(connectors: dict[str, dict], record: Callable[[str, str], str]) -> list:
    """Load each MCP connector's allowed tools."""
    out = []
    for name, cfg in connectors.items():
        if cfg.get("kind", "mcp") != "mcp":
            continue
        allowed = set(cfg.get("tools", []))
        if not allowed:
            continue
        async with session(cfg) as s:
            listed = (await s.list_tools()).tools
        out += [wrap(name, _remote(cfg, t), cfg["access"], record) for t in listed if t.name in allowed]
    return out
