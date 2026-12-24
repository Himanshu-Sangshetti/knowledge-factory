"""kf: the knowledge factory's command line. `kf setup` connects the agents on a machine; after that,
people work with the factory by asking their agent. `kf --help` lists the commands.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .config import label_scope, load_org, settings
from .hub import PRODUCTION, STAGING, Store
from .traces import pseudonym


def _store(org=None) -> Store:
    return Store((org or load_org()).hub_prefix)


def cmd_sync(a) -> int:
    from .sync import sync

    who = a.person or os.environ.get("KF_PERSON")
    if not who:
        print("Who are you? Pass --person you@company.com or set KF_PERSON.")
        return 1
    org = load_org()
    store = _store(org)
    from .people import live

    scopes = org.scopes_of(pseudonym(who))
    snaps, untested = live(store, scopes)
    memories = {scope: store.mem(scope).load() for scope in scopes}
    out = sync(snaps, a.agent, Path(a.dir), memories, untested)
    print(f"synced {', '.join(f'{s} {(v.commit or 'none')[:8]}' for s, v in snaps.items())} into "
          f"{out['instructions']}; skills: {', '.join(out['skills']) or 'none'}"
          + (f"; removed: {', '.join(out['removed'])}" if out["removed"] else ""))
    return 0


def _model(name):
    from .models import make_model
    return make_model(name)


def _trace_factory() -> None:
    """Trace the factory's own runs to their own project, so their cost shows in kf metrics."""
    os.environ.setdefault("LANGSMITH_TRACING", "true")
    os.environ["LANGSMITH_PROJECT"] = os.environ.get("KF_FACTORY_PROJECT", "knowledge-factory")




def cmd_setup(a) -> int:
    import getpass

    from .setup import setup

    email = a.email or input("Your work email (kept as an anonymous label): ").strip()
    key = os.environ.get("LANGSMITH_API_KEY") or getpass.getpass("LangSmith API key: ").strip()
    for line in setup(email, key, a.endpoint, a.company, a.only, a.dry_run, a.nightly):
        print(line)
    return 0


def cmd_curator_server(a) -> int:
    from .subscription import serve

    serve(a.state)
    return 0


def cmd_run(a) -> int:
    from .loop import run

    _trace_factory()
    org = load_org()
    rep = run(_model(a.model), org, _store(org), judge_model=_model(a.judge) if a.judge else None)
    print(rep.text())
    return 0


def cmd_watch(a) -> int:
    from .loop import watch

    _trace_factory()
    org = load_org()
    print(watch(_model(a.model), org, _store(org), hours=a.hours))
    return 0


def cmd_view(a) -> int:
    from . import views

    org = load_org()
    store = _store(org)
    who = os.environ.get("KF_PERSON", "")
    data = {"lessons": lambda: views.lessons(org, store, who),
            "conversations": lambda: views.conversations(store.kb("org").client, a.hours),
            "watch": views.watch_state, "connections": views.connections, "agents": _agents}[a.what]()
    print(json.dumps(data, default=str))
    return 0


def _agents():
    from .agents import overview

    return overview()


def cmd_drop(a) -> int:
    from .views import drop

    print(drop(_store(), label_scope(a.scope), a.path))
    return 0


def cmd_agent(a) -> int:
    from . import agents

    if a.action == "new":
        print(f"made {agents.new(a.name, a.goal, a.every, a.plan, a.template or '')}")
        return 0
    names = [a.name] if a.name else agents.due()
    if not names:
        print("No agent is due.")
    for name in names:
        out = agents.turn(name, refresh=_refresh)
        print(f"{name}: {out['note']} ({len(out['tasks'])} tasks: {', '.join(out['tasks']) or 'none'})")
    return 0


def _refresh(folder, plan) -> None:
    """Give an agent's workspace the person's latest knowledge before it works."""
    who = os.environ.get("KF_PERSON")
    if not who:
        return
    from .people import pull_here

    org = load_org()
    pull_here(org, _store(org), who, plan, folder)


def cmd_approve(a) -> int:
    from .loop import offer

    org = load_org()
    store = _store(org)
    scope = label_scope(a.scope)
    kb = store.kb(scope)
    commit = a.commit or kb.version(STAGING)
    if not commit:
        print(f"nothing waiting in staging for {scope}")
        return 1
    kb.promote(commit)
    print(f"approved: {scope} {commit[:8]} is now production. Agents get it on their next kf sync.")
    for o in offer(store, org, scope, kb.pull(commit)):
        print(f"offered {o}")
    return 0


def cmd_status(a) -> int:
    org = load_org()
    store = _store(org)
    who = os.environ.get("KF_PERSON")
    scopes = ["org", *sorted({f"team:{t}" for ts in org.teams_of.values() for t in ts}),
              *([f"person:{pseudonym(who)}"] if who else [])]
    for scope in scopes:
        kb = store.kb(scope)
        latest = kb.pull()
        print(f"{scope} ({kb.repo}): latest {(latest.commit or 'none')[:8]}, "
              f"staging {(kb.version(STAGING) or 'none')[:8]}, production {(kb.version(PRODUCTION) or 'none')[:8]}")
        for p in sorted(latest.files):
            print(f"    {p}")
    print(f"Reads traces from {', '.join(settings().trace_projects)}; connectors: "
          f"{', '.join(org.connectors) or 'none'}")
    return 0


def cmd_metrics(a) -> int:
    from langsmith import Client

    from . import metrics

    print(metrics.render(metrics.weekly(Client(), settings().trace_projects, a.weeks)))
    return 0




def cmd_import(a) -> int:
    from datetime import UTC, datetime

    from . import importer

    who = a.person or os.environ.get("KF_PERSON")
    if not who:
        print("Who are you? Pass --person you@company.com or set KF_PERSON.")
        return 1
    files = importer.sessions(a.days, a.folder, agent=a.agent)
    read = importer.codex_turns if a.agent == "codex" else importer.turns
    # --days selects files by mtime. Keep the whole original window so repeated timestamps retain their IDs.
    since = datetime.fromtimestamp(files[0].stat().st_mtime, UTC).date() if files else None
    items = [t for f in files for t in read(f)]
    print(f"{len(files)} sessions, {len(items)} messages, {sum(t['tokens'] for t in items)} tokens, "
          f"last {a.days} days; keys, tokens and emails removed.")
    for t in items[:3]:
        print(f"- [{t['folder']}] {t['request'][:160]!r} -> {len(t['replies'])} replies, {len(t['calls'])} tool calls")
    if not a.send:
        print("Nothing sent. Run again with --send to import into LangSmith.")
        return 0
    from langsmith import Client

    client = Client(auto_batch_tracing=False)  # observe quota errors before moving to the next message
    project = a.project or ("codex" if a.agent == "codex" else "claude-code")
    n, limit = importer.send(client, project, who, items, agent="codex" if a.agent == "codex" else "claude-code")
    sampled = client.tracing_sample_rate is not None and client.tracing_sample_rate < 1
    if limit is not None:
        action = "Processed" if sampled else "Sent"
        note = " (trace sampling is enabled)" if sampled else ""
        oldest = importer.oldest_message_date(items[n:])
        dates = f" Oldest dated unsent message: {oldest} UTC." if oldest else ""
        print(f"{action} {n} of {len(items)} messages{note} before hitting a LangSmith limit ({limit}).{dates} "
              f"Rerun the same import with --days reaching back to the start of {since} UTC.", file=sys.stderr)
        return 1
    if sampled:
        print(f"processed {n} messages for {project} (trace sampling is enabled)")
    else:
        print(f"sent {n} traces to {project}")
    return 0




def cmd_flag_server(a) -> int:
    from .mcp_server import main as serve

    serve()
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="kf", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    agents = ["claude", "codex", "agents"]

    s = sub.add_parser("run", help="the nightly run: read chats, curate, test, keep or wait, dream")
    s.add_argument("--model", default=None, help="claude-code, codex or cursor (add :<model>), or a provider model (default: KF_MODEL)")
    s.add_argument("--judge", default=None, help="model for the replay judge (default: --model)")
    s.set_defaults(fn=cmd_run)

    s = sub.add_parser("watch", help="the daytime run: learn from new problems now, untested until tonight")
    s.add_argument("--model", default=None, help="as for run (default: KF_MODEL)")
    s.add_argument("--hours", type=int, default=None, help="how far back to look (default: KF_WATCH_HOURS or 24)")
    s.set_defaults(fn=cmd_watch)

    s = sub.add_parser("view", help="lessons, conversations or the daytime run, as JSON for an app")
    s.add_argument("what", choices=["lessons", "conversations", "watch", "connections", "agents"])
    s.add_argument("--hours", type=int, default=None)
    s.set_defaults(fn=cmd_view)

    s = sub.add_parser("drop", help="undo an untested lesson")
    s.add_argument("--scope", required=True)
    s.add_argument("--path", required=True)
    s.set_defaults(fn=cmd_drop)

    s = sub.add_parser("agent", help="persistent agents: make one, or run the ones that are due")
    s.add_argument("action", choices=["new", "turn"])
    s.add_argument("name", nargs="?", default=None)
    s.add_argument("--goal", default="")
    s.add_argument("--every", type=int, default=60, help="minutes between turns")
    s.add_argument("--plan", default="claude-code", choices=["claude-code", "codex"])
    s.add_argument("--template", default=None, help="a template folder with instructions.md and skills/")
    s.set_defaults(fn=cmd_agent)

    s = sub.add_parser("approve", help="move a scope's staging version to production")
    s.add_argument("--scope", required=True, help="org, team:<name> or person:<email>")
    s.add_argument("--commit", default=None)
    s.set_defaults(fn=cmd_approve)

    s = sub.add_parser("sync", help="write your knowledge into this folder")
    s.add_argument("agent", choices=agents)
    s.add_argument("--dir", default=".")
    s.add_argument("--person", default=None, help="you@company.com (default: KF_PERSON)")
    s.set_defaults(fn=cmd_sync)

    sub.add_parser("status", help="every scope's versions").set_defaults(fn=cmd_status)

    s = sub.add_parser("metrics", help="week by week: problems per conversation, tokens")
    s.add_argument("--weeks", type=int, default=4)
    s.set_defaults(fn=cmd_metrics)



    s = sub.add_parser("import", help="past Claude Code or Codex sessions into LangSmith")
    s.add_argument("agent", choices=["claude", "codex"])
    s.add_argument("--days", type=int, default=14)
    s.add_argument("--folder", default=None, help="only sessions from project folders containing this")
    s.add_argument("--person", default=None, help="you@company.com (default: KF_PERSON)")
    s.add_argument("--project", default=None, help="default: claude-code or codex")
    s.add_argument("--send", action="store_true", help="actually send (default: only show)")
    s.set_defaults(fn=cmd_import)


    sub.add_parser("flag-server", help="the flag_knowledge MCP server (stdio)").set_defaults(fn=cmd_flag_server)
    s = sub.add_parser("setup", help="connect every agent on this machine (Claude Code, Codex, OpenCode)")
    s.add_argument("--email", default=None)
    s.add_argument("--company", default="", help="your company's hub prefix, from whoever runs the factory")
    s.add_argument("--endpoint", default=os.environ.get("LANGSMITH_ENDPOINT", "https://api.smith.langchain.com"))
    s.add_argument("--only", nargs="*", choices=["claude", "codex", "opencode"], default=None)
    s.add_argument("--dry-run", action="store_true", help="show what would change")
    s.add_argument("--nightly", action="store_true", help="also run the factory every night on this machine")
    s.set_defaults(fn=cmd_setup)
    s = sub.add_parser("curator-server", help="the curator's tools over MCP, for KF_MODEL=claude-code")
    s.add_argument("--state", required=True)
    s.set_defaults(fn=cmd_curator_server)
    return p


def main(argv: list[str] | None = None) -> int:
    from .config import apply_env

    apply_env()
    a = parser().parse_args(argv)
    from .subscription import SubscriptionError

    try:
        return a.fn(a)
    except SubscriptionError as e:  # nothing reaches production; staging and production are untouched
        print(f"Stopped: Claude Code could not answer ({e}). Nothing was shipped.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
