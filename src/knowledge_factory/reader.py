"""Catch: an agent reads each conversation and notes where the agent's knowledge fell short.

It reads the whole conversation: the person's messages, the agent's replies and its tool calls.
Long conversations are read in chunks, each with the few messages before it for context. What it
found is saved per conversation, so each message is read once and later runs read only new ones.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

PROMPT = (Path(__file__).parent / "prompts" / "reader.md").read_text()
KINDS = ("frustration", "correction", "re-ask", "preference", "routine")
CHUNK_CHARS = int(os.environ.get("KF_READER_CHUNK", "120000"))


def blocks(turns: list[tuple[str, str]]) -> list[tuple[int, str]]:
    """One block per person message: the agent's work before it (replies and tool calls), then
    the message itself, numbered."""
    out, n, before = [], 0, []
    for role, text in turns:
        if role == "agent":
            before.append(f"   agent: {text}")
        elif role == "tool":
            before.append(f"   agent called: {text}")
        else:
            out.append((n, "\n".join(before + [f"[{n}] person: {text}"])))
            n, before = n + 1, []
    return out


def _lead(bl: list[tuple[int, str]], first: int) -> list[str]:
    """The three person messages before `first`, short, for context."""
    return [f"(earlier) [{i}] person: {t.rsplit('person: ', 1)[-1][:300]}" for i, t in bl[max(0, first - 3):first]]


def chunks(turns: list[tuple[str, str]], start: int) -> list[tuple[int, str]]:
    """Whole blocks from `start`, grouped up to CHUNK_CHARS, each with a short lead-in."""
    bl = blocks(turns)
    out, cur, first = [], [], start
    for i, t in bl[start:]:
        if cur and sum(len(x) for x in cur) + len(t) > CHUNK_CHARS:
            out.append((first, "\n".join(_lead(bl, first) + cur)))
            cur, first = [], i
        cur.append(t[-CHUNK_CHARS:])  # one huge block keeps its end, where the person speaks
    if cur:
        out.append((first, "\n".join(_lead(bl, first) + cur)))
    return out


def parse(text: str) -> list[dict]:
    m = re.search(r"\[.*\]", text, re.DOTALL)
    try:
        items = json.loads(m.group(0)) if m else []
    except json.JSONDecodeError:
        return []
    return [i for i in items if isinstance(i, dict) and i.get("kind") in KINDS and isinstance(i.get("turn"), int)]


def make_reader(model, cache: Path | None = None, screen="auto"):
    """A reader for `traces.recent_conversations`: (thread, turns) -> moments. With no model it
    only returns what earlier runs found. `screen` (raven.screen) picks the parts worth reading;
    "auto" uses raven-1 when OPENROUTER_API_KEY is set."""
    from langchain_core.messages import HumanMessage, SystemMessage

    if screen == "auto":
        from .raven import screen as raven_screen
        screen = raven_screen()

    def read(thread: str, turns: list[tuple[str, str]]) -> list[dict]:
        saved = {"read": 0, "moments": []}
        path = cache / f"{re.sub(r'[^A-Za-z0-9-]', '_', thread)}.json" if cache else None
        if path and path.exists():
            saved = json.loads(path.read_text())
        total = len(blocks(turns))
        if model is not None and total > saved["read"]:
            found = []
            parts = chunks(turns, saved["read"])
            hit = screen(turns, saved["read"]) if screen else None
            if hit is not None:  # keep only the parts holding a message raven-1 pointed at
                ends = [f for f, _ in parts[1:]] + [total]
                parts = [(f, t) for (f, t), end in zip(parts, ends) if any(f <= n < end for n in hit)]
            for first, text in parts:
                note = f"\n\nNote only moments from message [{first}] on." if first else ""
                reply = model.invoke([SystemMessage(PROMPT), HumanMessage(text + note)])
                found += [m for m in parse(str(reply.content)) if m["turn"] >= first]
            saved = {"read": total, "moments": saved["moments"] + found}
            if path:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(saved))
        return saved["moments"]

    return read
