"""Import past Claude Code and Codex sessions into LangSmith, in the shape the tracing plugins write.

Claude Code keeps every session as a JSONL file under ~/.claude/projects/<folder>/, Codex under
~/.codex/sessions/<year>/<month>/<day>/. Each person message and the agent's reply become one trace;
traces of a session share its thread_id. Keys,
tokens and email addresses are removed before anything leaves the machine, and nothing is sent
unless `send` is set.
"""

from __future__ import annotations

import json
import os
import re
import time
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

ROOT = Path.home() / ".claude" / "projects"
CODEX_ROOT = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "sessions"
MAX_TEXT = 4000
SECRETS = re.compile(
    r"(lsv2_[A-Za-z0-9_]+|sk-[A-Za-z0-9_-]{16,}|gsk_[A-Za-z0-9]{16,}|AQ\.[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{20,}"
    r"|AKIA[0-9A-Z]{16}|xox[abpr]-[A-Za-z0-9-]+|eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"
    r"|(?i:(password|passwd|secret|api[_-]?key|token)\s*[:=]\s*\S+))")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.DOTALL)


def clean(text: str) -> str:
    text = REMINDER.sub("", text)
    text = SECRETS.sub("[removed]", text)
    text = EMAIL.sub("[email]", text)
    text = text.strip()
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + " [...]"


def _text(content) -> str:
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") for b in content or [] if isinstance(b, dict) and b.get("type") == "text")


def _calls(content) -> list[dict]:
    if isinstance(content, str):
        return []
    return [{"name": b.get("name", "?"), "args": clean(json.dumps(b.get("input", {}), ensure_ascii=False))[:600]}
            for b in content or [] if isinstance(b, dict) and b.get("type") == "tool_use"]


def turns(path: Path) -> list[dict]:
    """One dict per person message: what they asked, the agent's replies and tool calls, tokens."""
    out: list[dict] = []
    for line in path.open(errors="replace"):
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        if d.get("isSidechain") or d.get("isMeta") or d.get("type") not in ("user", "assistant"):
            continue
        msg = d.get("message") or {}
        content = msg.get("content")
        if d["type"] == "user":
            text = clean(_text(content))
            if text and not text.startswith(("<command-", "<local-command", "Caveat:")):
                out.append({"session": d.get("sessionId", path.stem), "time": d.get("timestamp"),
                            "folder": Path(d.get("cwd", "")).name, "cwd": d.get("cwd", ""), "request": text, "replies": [],
                            "calls": [], "tokens": 0})
        elif out:
            t = out[-1]
            reply = clean(_text(content))
            if reply:
                t["replies"].append(reply)
            t["calls"] += _calls(content)
            u = msg.get("usage") or {}
            t["tokens"] += sum(int(u.get(k, 0) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "output_tokens"))
            # cache reads are context re-read each step, not new work, so they are left out
    return out


def _copied() -> set[str]:
    """Ids of Codex sessions copied from a Claude Code chat that is still on this machine."""
    found: list[dict] = []
    try:
        json.loads((CODEX_ROOT.parent / "external_agent_session_imports.json").read_text(),
                   object_hook=lambda o: found.append(o) or o)
    except (OSError, ValueError):
        return set()
    return {r["imported_thread_id"] for r in found
            if r.get("imported_thread_id") and Path(r.get("source_path") or "").is_file()}


def codex_turns(path: Path) -> list[dict]:
    """turns() for a Codex session file. A copy of a Claude Code chat only counts from its first turn in Codex."""
    out: list[dict] = []
    cwd, session = "", path.stem
    copy = path.stem[-36:] in _copied()  # the file name ends with the session id
    for line in path.open(errors="replace"):
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        p = d.get("payload") or {}
        if d.get("type") == "session_meta":
            cwd, session = p.get("cwd", ""), p.get("id", session)
        elif copy and d.get("type") == "turn_context":
            out, copy = [], False
        elif d.get("type") == "response_item" and p.get("type") == "message" and p.get("role") in ("user", "assistant"):
            text = clean("\n".join(b.get("text", "") for b in p.get("content") or [] if isinstance(b, dict)))
            if p["role"] == "user":
                if text and not text.startswith(("<environment_context>", "<user_instructions>", "# AGENTS.md")):
                    out.append({"session": session, "time": d.get("timestamp"), "folder": Path(cwd).name, "cwd": cwd,
                                "request": text, "replies": [], "calls": [], "tokens": 0})
            elif out and text:
                out[-1]["replies"].append(text)
        elif out and d.get("type") == "response_item" and p.get("type") in ("function_call", "custom_tool_call"):
            out[-1]["calls"].append({"name": p.get("name", "?"), "args": clean(str(p.get("arguments") or p.get("input") or ""))[:600]})
        elif out and d.get("type") == "event_msg" and p.get("type") == "token_count":
            u = (p.get("info") or {}).get("last_token_usage") or {}
            out[-1]["tokens"] += int(u.get("input_tokens", 0)) - int(u.get("cached_input_tokens", 0)) + int(u.get("output_tokens", 0))
    return [] if copy else out


def sessions(days: int, folder: str | None = None, root: Path | None = None, agent: str = "claude") -> list[Path]:
    """Session files changed in the last `days`; `folder` keeps Claude Code projects whose folder contains it."""
    since = time.time() - days * 86400
    files = (root or CODEX_ROOT).glob("*/*/*/*.jsonl") if agent == "codex" else (root or ROOT).glob("*/*.jsonl")
    return sorted((p for p in files if p.stat().st_mtime >= since and (folder is None or folder in p.parent.name)),
                  key=lambda p: p.stat().st_mtime)


def _limit_reason(error: Exception) -> str:
    # The SDK wraps an HTTP error whose message includes the request URL and the entire response.
    response = getattr(error.__cause__ or error.__context__, "response", None)
    if response is None:
        detail = str(error)
    else:
        try:
            detail = response.json()
        except ValueError:
            detail = response.text
        if isinstance(detail, dict):
            detail = detail.get("detail") or detail.get("message") or detail.get("error")
            if isinstance(detail, dict):
                detail = detail.get("message")
    if not isinstance(detail, str) or detail.lstrip().startswith("<"):
        return "HTTP 429"
    line = " ".join(clean(detail).split())
    return "".join(c for c in line if c.isprintable())[:240] or "HTTP 429"


def oldest_message_date(items: list[dict]) -> date | None:
    dates = []
    for t in items:
        try:
            stamp = datetime.fromisoformat(t["time"])
            utc = stamp.replace(tzinfo=stamp.tzinfo or UTC).astimezone(UTC)
            dates.append(utc.date())
        except (TypeError, ValueError, OverflowError):
            continue
    return min(dates, default=None)


def send(client, project: str, person: str, items: list[dict], agent: str = "claude-code") -> tuple[int, str | None]:
    """Return the number processed and, if LangSmith stopped the import, its reason."""
    from langsmith.utils import LangSmithRateLimitError

    seen: dict[str, int] = {}
    for sent, t in enumerate(items):
        start = datetime.fromisoformat(t["time"]) if t["time"] else datetime.now(UTC)
        key = f"{project}/{t['session']}/{t['time']}"
        n = seen[key] = seen.get(key, -1) + 1  # resumed chats write many messages with one timestamp
        try:
            client.create_run(
                id=uuid.uuid5(uuid.NAMESPACE_URL, key + (f"/{n}" if n else "")), name=agent, run_type="chain",
                project_name=project, start_time=start, end_time=start + timedelta(seconds=1),
                inputs={"messages": [{"role": "user", "content": t["request"]}]},
                outputs={"messages": [{"role": "assistant", "content": "\n\n".join(t["replies"]), "tool_calls": t["calls"]}]},
                extra={"metadata": {"thread_id": t["session"], "user": person, "ls_integration": agent,
                                    "folder": t["folder"], "cwd": t.get("cwd", ""), "kf_tokens": t["tokens"],
                                    "imported": True}})
        except LangSmithRateLimitError as e:
            return sent, _limit_reason(e)
    if hasattr(client, "flush"):  # uploads are queued in the background; send them before returning
        client.flush()
    return len(items), None
