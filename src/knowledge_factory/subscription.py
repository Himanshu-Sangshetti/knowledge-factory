"""Run the factory on the coding agent plan a person already pays for, instead of an API key.

Claude Code (`claude -p`), Codex (`codex exec`) and Cursor (`cursor-agent -p`) each answer headless.
The curator's tools (and so all of its rules) are served over MCP by `kf curator-server`, and the
agent drives the review with only those tools and the curator's skills. Replays and the judge use
the same agent. Choose it with KF_MODEL=claude-code, codex or cursor (add :<model> to pick a model,
for example claude-code:sonnet).
"""

from __future__ import annotations

import functools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

PROMPTS = Path(__file__).parent / "prompts"
MAX_TOOL_CALLS = int(os.environ.get("KF_MAX_TOOL_CALLS", "40"))
AGENTS = ("claude-code", "codex", "cursor")


class SubscriptionError(RuntimeError):
    """The agent could not answer: a usage limit, a login problem, or a crash."""


def _run(cmd: list[str], cwd: str | None, env: dict, timeout: int) -> str:
    done = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd, env=env, timeout=timeout,
                          stdin=subprocess.DEVNULL, check=False)
    return done.stdout + ("\n" + done.stderr if done.returncode else "")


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
    done = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd, env=env, timeout=timeout,
                          stdin=subprocess.DEVNULL, check=False)
    try:
        out = json.loads(done.stdout)
    except json.JSONDecodeError:
        out = {"is_error": True, "result": (done.stdout + done.stderr)[-2000:]}
    if out.get("is_error"):  # a usage limit or login problem: stop the run, never treat it as an answer
        raise SubscriptionError(str(out.get("result", "")).strip() or "claude -p failed")
    return out


def tokens(result: dict) -> int:
    u = result.get("usage") or {}
    return sum(int(u.get(k, 0) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "output_tokens"))


def _codex_home(work: Path, model: str, mcp: dict | None) -> Path:
    """A clean Codex home that reuses the person's login but none of their plugins or tools, so the
    factory's own calls are never traced as chats and only the factory's tools are reachable."""
    real = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    home = work / ".kf-codex"
    home.mkdir(parents=True, exist_ok=True)
    if (real / "auth.json").exists():
        (home / "auth.json").symlink_to(real / "auth.json")
    mine = tomllib.loads((real / "config.toml").read_text()) if (real / "config.toml").exists() else {}
    lines = [f"{k} = {json.dumps(mine[k])}" for k in ("model", "model_reasoning_effort") if k in mine and not model]
    for name, srv in (mcp or {}).items():
        lines += [f"[mcp_servers.{name}]", f"command = {json.dumps(srv['command'])}", f"args = {json.dumps(srv['args'])}",
                  "tool_timeout_sec = 600", 'default_tools_approval_mode = "approve"', f"[mcp_servers.{name}.env]",
                  *[f"{json.dumps(k)} = {json.dumps(v)}" for k, v in srv.get("env", {}).items()]]
    (home / "config.toml").write_text("\n".join(lines) + "\n")
    return home


def codex(prompt: str, system: str = "", model: str = "", cwd: str | None = None, mcp: dict | None = None,
          timeout: int = 1800, sandbox: str = "read-only") -> dict:
    """One headless Codex call on the logged-in plan. Read-only unless `sandbox` says otherwise."""
    work = Path(tempfile.mkdtemp(prefix="kf-codex-"))
    try:
        cmd = ["codex", "exec", "--json", "--ephemeral", "--skip-git-repo-check", "-s", sandbox,
               "-C", cwd or str(work)]
        if system:
            cmd += ["-c", f"developer_instructions={json.dumps(system)}"]
        if model:
            cmd += ["-m", model]
        env = {**os.environ, "CODEX_HOME": str(_codex_home(work, model, mcp))}
        env.pop("OPENAI_API_KEY", None)
        text, used, error = "", 0, ""
        for line in _run([*cmd, prompt], cwd, env, timeout).splitlines():
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            item = ev.get("item") or {}
            if ev.get("type") == "item.completed" and item.get("type") == "agent_message":
                text = item.get("text", "")
            elif ev.get("type") == "turn.completed":
                u = ev.get("usage") or {}
                used += int(u.get("input_tokens", 0)) - int(u.get("cached_input_tokens", 0)) + int(u.get("output_tokens", 0))
            elif ev.get("type") in ("turn.failed", "error"):
                error = json.dumps(ev.get("error") or ev.get("message") or ev)[:2000]
        if error or not text:
            raise SubscriptionError(error or "codex exec gave no answer")
        return {"result": text, "tokens": used}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def cursor(prompt: str, system: str = "", model: str = "", cwd: str | None = None, mcp: dict | None = None,
           timeout: int = 1800) -> dict:
    """One headless Cursor agent call on the logged-in plan, in ask mode (read-only)."""
    work = Path(cwd) if cwd else Path(tempfile.mkdtemp(prefix="kf-cursor-"))
    try:
        cmd = ["cursor-agent", "-p", "--trust", "--output-format", "json"]
        if mcp:
            (work / ".cursor").mkdir(exist_ok=True)
            (work / ".cursor" / "mcp.json").write_text(json.dumps({"mcpServers": mcp}))
            cmd += ["--approve-mcps", "--force"]
        else:
            cmd += ["--mode", "ask"]
        if model:
            cmd += ["--model", model]
        raw = _run([*cmd, f"{system}\n\n{prompt}" if system else prompt], str(work), dict(os.environ), timeout)
        try:
            out = json.loads(raw.strip().splitlines()[-1])
        except (json.JSONDecodeError, IndexError):
            out = {"is_error": True, "result": raw[-2000:]}
        if out.get("is_error"):
            raise SubscriptionError(str(out.get("result", "")).strip() or "cursor-agent failed")
        u = out.get("usage") or {}
        return {"result": str(out.get("result", "")),
                "tokens": sum(int(u.get(k, 0) or 0) for k in ("inputTokens", "cacheWriteTokens", "outputTokens"))}
    finally:
        if not cwd:
            shutil.rmtree(work, ignore_errors=True)


def ask(agent: str, prompt: str, system: str = "", model: str = "", cwd: str | None = None,
        read: str = "", timeout: int = 1800) -> dict:
    """One answer from the person's agent, with no tools, or able to read (never change) `cwd` and `read`.
    Returns {"result": text, "tokens": n}."""
    if agent == "claude-code":
        extra = ["--tools", ""] if cwd is None else [
            "--tools", "Read,Grep,Glob", "--allowedTools", "Read", "Grep", "Glob", "--permission-mode", "dontAsk",
            *(["--add-dir", read] if read else [])]
        out = claude(prompt, system=system, model=model, cwd=cwd, extra=extra, timeout=timeout)
        return {"result": str(out.get("result", "")), "tokens": tokens(out)}
    if agent == "codex":
        return codex(prompt, system=system, model=model, cwd=cwd, timeout=timeout)
    if agent == "cursor":
        return cursor(prompt, system=system, model=model, cwd=cwd, timeout=timeout)
    raise ValueError(f"unknown agent {agent!r}; use one of {', '.join(AGENTS)}")


class Plan(BaseChatModel):
    """A chat model that answers through the person's own agent with no tools, for replays and the judge."""
    agent: str = "claude-code"
    model: str = ""

    @property
    def _llm_type(self) -> str:
        return self.agent

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        system = "\n\n".join(str(m.content) for m in messages if m.type == "system")
        prompt = "\n\n".join(str(m.content) for m in messages if m.type != "system")
        out = ask(self.agent, prompt, system=system or "Answer the request.", model=self.model)
        n = out["tokens"]
        msg = AIMessage(content=out["result"], response_metadata={"model_name": self.agent},
                        usage_metadata={"input_tokens": n, "output_tokens": 0, "total_tokens": n})
        return ChatResult(generations=[ChatGeneration(message=msg)])


# ---- the curator's tools over MCP --------------------------------------------------------

def serve(state_file: str) -> None:
    """`kf curator-server`: the curator's tools over stdio, with the same checks as in the Deep
    Agent. MCP connectors are reached through `use_connector`. What it saw and wrote is saved to
    `state_file` after every call, for the test step that follows."""
    import asyncio

    from langchain_core.callbacks import UsageMetadataCallbackHandler
    from mcp.server.mcpserver import MCPServer

    from .config import HOME, load_org
    from .connectors import mcp_tools
    from .curator import make_tools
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


def review(agent: str = "claude-code", model: str = "") -> tuple[str, dict]:
    """One review by the person's agent on their plan. Returns its reply and what it saw and wrote."""
    work = Path(tempfile.mkdtemp(prefix="kf-curator-"))
    try:
        state_file = work / "state.json"
        mcp = {"kf": {"command": sys.executable,
                      "args": ["-m", "knowledge_factory.cli", "curator-server", "--state", str(state_file)],
                      "env": {k: v for k, v in os.environ.items() if k.startswith(("KF_", "LANGSMITH_", "OPENWIKI_"))}}}
        from .curator import REVIEW_PROMPT, curator_instructions

        system = curator_instructions()
        if agent == "claude-code":
            shutil.copytree(PROMPTS / "skills", work / ".claude" / "skills")
            (work / "mcp.json").write_text(json.dumps({"mcpServers": mcp}))
            out = claude(REVIEW_PROMPT, system=system, model=model, cwd=str(work),
                         extra=["--mcp-config", str(work / "mcp.json"), "--strict-mcp-config", "--tools", "Skill",
                                "--allowedTools", "mcp__kf", "Skill", "--permission-mode", "dontAsk"])
            reply, used = str(out.get("result", "")), tokens(out)
        else:  # agents without Claude's skill loader get the curator's skills in their instructions
            skills = "\n\n".join(f.read_text() for f in sorted((PROMPTS / "skills").glob("*/SKILL.md")))
            run = codex if agent == "codex" else cursor
            out = run(REVIEW_PROMPT, system=f"{system}\n\n# Your skills\n\n{skills}", model=model, cwd=str(work), mcp=mcp)
            reply, used = out["result"], out["tokens"]
        state = json.loads(state_file.read_text()) if state_file.exists() else {"writes": [], "convs": {}}
        state["tokens"] = used
        return reply, state
    finally:
        shutil.rmtree(work, ignore_errors=True)
