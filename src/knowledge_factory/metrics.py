"""Is the factory working? Week by week: how often people still hit problems, and what it costs.

If the knowledge helps, the share of conversations with signals falls week over week. The
factory's own tokens (its reviews and replays, LangSmith project KF_FACTORY_PROJECT) should stay
a small fraction of the tokens of the conversations it learns from.
"""

from __future__ import annotations

import os
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from itertools import islice

from . import traces


def weekly(client, projects: list[str], weeks: int = 4) -> list[dict]:
    from .config import HOME
    from .reader import make_reader

    convs = traces.conversations(client, projects, hours=weeks * 168, limit=5000,
                                 reader=make_reader(None, HOME / "moments"))
    factory = os.environ.get("KF_FACTORY_PROJECT", "knowledge-factory")
    since = datetime.now(UTC) - timedelta(weeks=weeks)
    try:
        runs = list(islice(client.list_runs(project_name=factory, is_root=True, start_time=since), 5000))
    except Exception:  # noqa: BLE001 - local conversation counts still work if the client fails
        runs = []
    rows: dict[str, dict] = defaultdict(lambda: {"conversations": 0, "with_signals": 0,
                                                 "chat_tokens": 0, "factory_tokens": 0})
    for c in convs:
        week = datetime.fromisoformat(c["start"]).strftime("%G-W%V")
        rows[week]["conversations"] += 1
        rows[week]["with_signals"] += bool(c["signals"])
        rows[week]["chat_tokens"] += c["tokens"]
    for r in runs:
        if r.start_time:
            rows[r.start_time.strftime("%G-W%V")]["factory_tokens"] += getattr(r, "total_tokens", 0) or 0
    return [{"week": w, **v} for w, v in sorted(rows.items())]


def render(rows: list[dict]) -> str:
    if not rows:
        return "No conversations yet."
    out = ["week      conversations  with signals  chat tokens  factory tokens"]
    for r in rows:
        share = f"{r['with_signals']} ({r['with_signals'] / r['conversations']:.0%})" if r["conversations"] else "0"
        out.append(f"{r['week']}  {r['conversations']:>13}  {share:>12}  {r['chat_tokens']:>11}  {r['factory_tokens']:>14}")
    return "\n".join(out)
