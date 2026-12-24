"""Recent agent conversations from LangSmith, as text the curator can read.

Runs are grouped by thread. People appear as anonymous labels. Test runs and the curator's own
runs are skipped. Each conversation has an evidence id, an access label (private to its person
unless its metadata says `kf_visibility: team:<name>` or `org`), and its signals (reader.py).
"""

from __future__ import annotations

import hashlib
import json
import os
import warnings
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from itertools import islice

from .hub import project_of

SKIP_KINDS = {"eval", "curator"}
MAX_TEXT = 600
THREAD_KEYS = ("thread_id", "session_id", "conversation_id")
PERSON_KEYS = ("user", "user_id", "person", "ls_user", "author")


# Messages the agent's harness adds in the person's place (hook output, reminders, notices).
# They are not the person speaking, so they never count as corrections or repeats.
HARNESS = ("<system-reminder>", "Stop hook feedback", "Stop hook blocking", "<task-notification>",
           "[SYSTEM NOTIFICATION", "Background command ", "<command-", "<local-command", "Caveat:")

def text_of(content) -> str:
    """Text from any message content shape: str, Anthropic/OpenAI content blocks, nested dicts."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(t for t in (text_of(c) for c in content) if t)
    if isinstance(content, dict):
        if content.get("type") in ("text", "input_text", "output_text") or "text" in content:
            return str(content.get("text", ""))
        if "content" in content:
            return text_of(content["content"])
        return ""
    return str(content)


def _role(m: dict) -> str:
    role = str(m.get("type") or m.get("role") or "")
    return {"human": "user", "ai": "assistant", "AIMessageChunk": "assistant"}.get(role, role)


def _calls(m: dict) -> list[dict]:
    calls = list(m.get("tool_calls") or [])
    content = m.get("content")
    if isinstance(content, list):  # Anthropic-style tool_use blocks
        calls += [{"name": b.get("name"), "args": b.get("input", {})}
                  for b in content if isinstance(b, dict) and b.get("type") == "tool_use"]
    return calls


def messages_of(payload) -> list[dict]:
    """Messages from a run's inputs or outputs, whatever framework wrote them."""
    if not isinstance(payload, dict):
        return []
    for key in ("messages", "input", "prompt", "output", "generations"):
        val = payload.get(key)
        if isinstance(val, list) and val and isinstance(val[0], list):
            val = val[-1]  # [[messages]] in chat-model runs
        if isinstance(val, list):
            out = []
            for m in val:
                if isinstance(m, dict):
                    if "message" in m and isinstance(m["message"], dict):
                        m = m["message"]
                    out.append({"role": _role(m), "text": text_of(m.get("content")), "calls": _calls(m)})
            if out:
                return out
        if isinstance(val, str) and val.strip():
            return [{"role": "user" if key in ("input", "prompt") else "assistant", "text": val, "calls": []}]
    return []


def _meta(run) -> dict:
    return dict((getattr(run, "extra", None) or {}).get("metadata", {}) or {})


def _thread(run) -> str:
    meta = _meta(run)
    for k in THREAD_KEYS:
        if meta.get(k):
            return str(meta[k])
    return str(getattr(run, "trace_id", None) or run.id)


def pseudonym(identity: str) -> str:
    """A stable anonymous label for a person: the same identity always gives the same label."""
    if not identity or identity == "unknown":
        return "unknown"
    return "p-" + hashlib.sha256(identity.strip().lower().encode()).hexdigest()[:6]


def _person(run) -> str:
    """Who sent it, from the trace metadata. KF_TRACE_PERSON owns traces that carry no user,
    for a workspace only one person traces to."""
    meta = _meta(run)
    for k in PERSON_KEYS:
        if meta.get(k):
            return str(meta[k])
    return os.environ.get("KF_TRACE_PERSON", "unknown")


def _short(s: str, n: int = MAX_TEXT) -> str:
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1] + "…"


def _call_line(call: dict) -> str:
    name = call.get("name", "?")
    args = call.get("args", {})
    if "flag_knowledge" in str(name):
        return f"FLAGGED: {json.dumps(args, ensure_ascii=False)[:MAX_TEXT]}"
    text = args if isinstance(args, str) else json.dumps(args, ensure_ascii=False)
    return f"used {name}: {_short(text, 300)}"


def _access(run, who: str) -> str:
    v = str(_meta(run).get("kf_visibility", "")).strip().lower()
    return v if v == "org" or v.startswith("team:") else f"person:{who}"


def _feedback(client, run_ids) -> dict[str, list]:
    out: dict[str, list] = defaultdict(list)
    run_ids = list(run_ids)
    for i in range(0, len(run_ids), 100):  # at most 100 ids per request
        for fb in client.list_feedback(run_ids=run_ids[i:i + 100]):
            if fb.comment or fb.score is not None:
                out[str(fb.run_id)].append(fb)
    return out


def _runs(client, project: str, since, limit: int, root: bool = True) -> list:
    try:
        kw = {"is_root": True} if root else {}
        with warnings.catch_warnings():  # list_runs is deprecated; its replacement is async-only
            warnings.simplefilter("ignore", DeprecationWarning)
            return list(islice(client.list_runs(project_name=project, start_time=since, **kw), limit))
    except Exception as e:  # a project nobody has traced to yet does not exist
        if "not found" in str(e).lower():
            return []
        raise


def _newest_user(r) -> str:
    users = [m["text"] for m in messages_of(r.inputs) if m["role"] == "user" and m["text"].strip()]
    return users[-1].strip() if users else ""


def _drop_imported_copies(rs: list) -> list:
    """An imported message that the live tracer also recorded is the same turn, not a repeat."""
    live = {_newest_user(r) for r in rs if not _meta(r).get("imported")}
    return [r for r in rs if not _meta(r).get("imported") or _newest_user(r) not in live]


def recent_conversations(client, projects: list[str], hours: int = 24, limit: int = 300, reader=None) -> list[dict]:
    """Root runs from the last `hours` in `projects`, grouped into conversations, oldest first.
    `reader` (reader.make_reader) notes where the agent fell short; without it only thumbs-downs
    and flags count."""
    since = datetime.now(UTC) - timedelta(hours=hours)
    runs = [r for p in projects for r in _runs(client, p, since, limit)]
    runs = [r for r in runs if _meta(r).get("kind") not in SKIP_KINDS]
    feedback = _feedback(client, [r.id for r in runs])

    threads: dict[str, list] = defaultdict(list)
    for r in runs:
        threads[_thread(r)].append(r)
    convs = []
    for tid, rs in threads.items():
        rs.sort(key=lambda r: r.start_time or since)
        rs = _drop_imported_copies(rs)
        who = pseudonym(_person(rs[0]))
        events: list[tuple[str, object]] = []
        for r in rs:
            users = [m for m in messages_of(r.inputs) if m["role"] == "user" and m["text"].strip()
                     and not m["text"].lstrip().startswith(HARNESS)]
            if users:  # the newest user message is what this trace was about
                events.append(("user", users[-1]["text"]))
            for m in messages_of(r.outputs) or []:
                events += [("call", c) for c in m["calls"]]
                if m["role"] == "assistant" and m["text"].strip():
                    events.append(("agent", m["text"]))
            events += [("feedback", fb) for fb in feedback.get(str(r.id), [])]
        conv = _conversation(
            tid, who, _access(rs[0], who), _meta(rs[0]).get("ls_integration") or getattr(rs[0], "name", "agent"),
            rs[0].start_time or since, str(_meta(rs[-1]).get("cwd") or ""),
            sum(getattr(r, "total_tokens", 0) or int(_meta(r).get("kf_tokens", 0) or 0) for r in rs), events, reader)
        if conv:
            convs.append(conv)
    convs.sort(key=lambda c: c["start"])
    return convs


def _conversation(tid, who, access, agent, start, cwd, tokens, events, reader) -> dict | None:
    """One conversation from its events in order: ("user"|"agent", text), ("call", call), ("feedback", fb)."""
    lines: list[str] = []
    turns: list[tuple[str, str]] = []
    scores: list = []
    flagged = False
    for kind, x in events:
        if kind == "user":
            turns.append(("user", x))
            lines.append(f"{who}: {_short(x)}")
        elif kind == "agent":
            turns.append(("agent", x))
            lines.append(f"agent: {_short(x)}")
        elif kind == "call":
            flagged |= "flag_knowledge" in str(x.get("name"))
            lines.append("  " + _call_line(x))
            turns.append(("tool", _call_line(x)))
        else:
            scores.append(x.score)
            lines.append(f"  FEEDBACK {x.key}={x.score}:" + (f" {x.comment}" if x.comment else ""))
    lines = list(dict.fromkeys(lines))
    if not lines:
        return None
    moments = reader(tid[:12], turns) if reader else []
    found = [m["kind"] for m in moments] + ["thumbs-down" for x in scores if x is not None and x <= 0] \
        + (["flag"] if flagged else [])
    users = [t for role, t in turns if role == "user"]
    return {
        "thread": tid[:12], "person": who, "access": access, "signals": found, "moments": moments,
        "agent": agent, "start": start.isoformat(timespec="minutes"), "lines": lines,
        "request": users[0] if users else "", "followups": users[1:],
        "folder": cwd, "project": project_of(cwd), "tokens": tokens}


def local_conversations(hours: int = 24, reader=None) -> list[dict]:
    """Claude Code and Codex chats saved on this machine in the last `hours`, in the same shape as
    recent_conversations. They belong to this machine's person and are private to them."""
    from pathlib import Path

    from . import importer

    since = datetime.now(UTC) - timedelta(hours=hours)
    who = pseudonym(os.environ.get("KF_TRACE_PERSON") or os.environ.get("KF_PERSON") or "unknown")
    codex = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "sessions"
    sessions: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for agent, root, read in (("claude-code", Path.home() / ".claude" / "projects", importer.turns),
                              ("codex", codex, importer.codex_turns)):
        for path in importer.sessions(hours / 24, root=root, agent="codex" if agent == "codex" else "claude"):
            for t in read(path):
                try:
                    start = datetime.fromisoformat(t["time"].replace("Z", "+00:00"))
                except (AttributeError, ValueError):
                    continue
                t["start"] = start if start.tzinfo else start.replace(tzinfo=UTC)
                if t["start"] >= since:
                    sessions[(agent, t["session"])].append(t)
    convs = []
    for (agent, tid), items in sessions.items():
        items.sort(key=lambda t: t["start"])
        events: list[tuple[str, object]] = []
        for t in items:
            if not t["request"].lstrip().startswith(HARNESS):
                events.append(("user", t["request"]))
            events += [("call", c) for c in t["calls"]] + [("agent", x) for x in t["replies"]]
        conv = _conversation(tid, who, f"person:{who}", agent, items[0]["start"], items[-1]["cwd"],
                             sum(t["tokens"] for t in items), events, reader)
        if conv:
            convs.append(conv)
    convs.sort(key=lambda c: c["start"])
    return convs


def conversations(client, projects: list[str], hours: int = 24, limit: int = 300, reader=None) -> list[dict]:
    """Recent conversations from the source KF_CHAT_SOURCE picks. `langsmith` reads traces only;
    `local` reads this machine's chat files; `auto` reads LangSmith while chats are reaching it, and
    otherwise this machine's files plus any other chats LangSmith has. A thread is counted once."""
    from .config import settings
    from .views import tracing_problem

    source = settings().chat_source
    if source == "langsmith" or (source == "auto" and client is not None and not tracing_problem()):
        try:
            return recent_conversations(client, projects, hours, limit, reader)
        except Exception:  # noqa: BLE001 - LangSmith unreachable: fall back to the local files
            if source == "langsmith":
                raise
    local = local_conversations(hours, reader)
    if source == "local" or client is None:
        return local
    mine = {c["thread"] for c in local}
    skip = (lambda tid, turns: [] if tid in mine else reader(tid, turns)) if reader else None
    try:
        remote = [c for c in recent_conversations(client, projects, hours, limit, skip) if c["thread"] not in mine]
    except Exception:  # noqa: BLE001
        remote = []
    return sorted(remote + local, key=lambda c: c["start"])


def flags(client, project: str, hours: int = 24, limit: int = 300) -> list[dict]:
    """flag_knowledge calls recorded by the MCP server (flags.py)."""
    since = datetime.now(UTC) - timedelta(hours=hours)
    out = []
    for r in _runs(client, project, since, limit, root=False):
        if r.name == "flag_knowledge":
            who = pseudonym(_person(r))
            out.append({**dict(r.inputs or {}), "id": "flag-" + str(r.id).replace("-", "")[:8],
                        "person": who, "access": _access(r, who)})
    return out


PAGE_CHARS = 15000  # agents cut long tool results, so every page stays well under their limits


def render(convs: list[dict], flag_list: list[dict], hours: int, page: int = 1) -> str:
    """Only conversations with signals, strongest first; the rest are counted, not shown.
    Page 1 starts with a short index of every conversation; flags and moments follow in pages."""
    hot = sorted((c for c in convs if c["signals"]), key=lambda c: -len(c["signals"]))
    if not hot and not flag_list:
        return f"No signals in {len(convs)} conversations from the last {hours} hours. Nothing to learn."
    head = [
        (f"{len(convs)} conversations from the last {hours} hours, {len(hot)} with signals, "
         f"{len(flag_list)} flags, {len({c['person'] for c in convs})} people. "
         "Open a conversation in full with read_conversation.")
    ]
    head.append("## Index\n" + "\n".join(
        f"- {c['thread']} ({c['person']}, {c['access']}, {len(c['moments'])} moments, {len(c['lines'])} lines)"
        for c in hot))
    sections = []
    if flag_list:
        sections.append(("## Flags agents raised", [
            f"- {f['id']} ({f['person']}, {f['access']}) [{f.get('topic', '?')}] {f.get('problem', '')}"
            + (f" Suggested: {f['suggestion']}" if f.get("suggestion") else "") for f in flag_list]))
    for c in hot:
        found = [f"- [{m['turn']}] {m['kind']}: {m['wanted']} (\"{m.get('quote', '')}\")" for m in c["moments"]]
        found += [f"- {s}" for s in c["signals"] if s in ("thumbs-down", "flag")]
        agent = f"agent:{c['person']}-{c['agent']}" if c["person"] != "unknown" else c["agent"]
        where = f", project:{c['project']}" if c.get("project") else ""
        sections.append((f"## {c['thread']} ({c['person']}, {c['access']}, {agent}{where}, {len(c['lines'])} lines)",
                         found))
    blocks = []
    for title, found in sections:
        chunk = [title]  # a long conversation spreads over pages instead of filling one
        for line in found:
            if len("\n".join(chunk)) + len(line) > PAGE_CHARS and len(chunk) > 1:
                blocks.append("\n".join(chunk))
                chunk = [title + " (continued)"]
            chunk.append(line)
        blocks.append("\n".join(chunk))
    pages, cur = [], "\n\n".join(head)
    for b in blocks:
        if len(cur) + len(b) > PAGE_CHARS and cur:
            pages.append(cur)
            cur = ""
        cur = f"{cur}\n\n{b}" if cur else b
    pages.append(cur)
    page = min(max(page, 1), len(pages))
    if page < len(pages):  # first, so an agent that cuts the end of a long result still sees it
        return f"[page {page} of {len(pages)}; call review_signals(page={page + 1}) next]\n\n" + pages[page - 1]
    return (f"[page {page} of {len(pages)}, the last]\n\n" if len(pages) > 1 else "") + pages[page - 1]
