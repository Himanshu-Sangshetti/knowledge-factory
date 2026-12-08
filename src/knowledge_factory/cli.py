"""kf: the knowledge factory's command line. `kf setup` connects the agents on a machine; after that,
people work with the factory by asking their agent. `kf --help` lists the commands.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import sys
from pathlib import Path

from .config import label_scope, load_org, settings
from .hub import FILE, PRODUCTION, STAGING, Snapshot, Store
from .traces import pseudonym

def _load(spec: str):
    mod, _, attr = spec.partition(":")
    return getattr(importlib.import_module(mod), attr)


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
    snaps, memories = {}, {}
    for scope in org.scopes_of(pseudonym(who)):
        kb = store.kb(scope)
        snaps[scope] = kb.pull(PRODUCTION) if kb.version(PRODUCTION) else Snapshot(None, {})
        memories[scope] = store.mem(scope).load()
    out = sync(snaps, a.agent, Path(a.dir), memories)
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


def cmd_review(a) -> int:
    import asyncio

    _trace_factory()
    from .curator import review

    extra = _load(a.tools)() if a.tools else []
    reply, _ = asyncio.run(review(_model(a.model), extra_tools=extra))
    print(reply)
    return 0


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
    extra = _load(a.tools)() if a.tools else []
    answer = None
    if os.environ.get("KF_REPLAY_REPO"):
        from .replay import repo_target
        answer = repo_target(_model(a.model), os.environ["KF_REPLAY_REPO"])
    rep = run(_model(a.model), org, _store(org), judge_model=_model(a.judge) if a.judge else None,
              extra_tools=extra, answer=answer)
    print(rep.text())
    return 0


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


def cmd_sources(a) -> int:
    from . import sources

    if a.ingest:
        print(sources.ingest())
    conf = load_org().connectors.get("openwiki", {"access": f"person:{pseudonym(os.environ.get('KF_PERSON', ''))}"})
    items = sources.catalog(conf)
    if a.search:
        for s, line in sources.search(items, a.search):
            print(f"{s.id}: {line}")
        return 0
    print(sources.render(items))
    return 0


def cmd_seed(a) -> int:
    src, scope = Path(a.dir), label_scope(a.scope)
    changes: dict[str, str | None] = {}
    if (src / "goals.md").exists():
        changes["goals.md"] = (src / "goals.md").read_text()
    for f in sorted((src / "domain").glob("*.md")):
        changes[f"domain/{f.name}"] = f.read_text()
    for f in sorted((src / "skills").glob("*/*")):
        rel = f"skills/{f.parent.name}/{f.name}"
        if FILE.match(rel):
            changes[rel] = f.read_text()
    if not changes:
        print(f"nothing to seed in {src}")
        return 1
    kb = _store().kb(scope)
    print(f"pushed {len(changes)} files to {kb.repo}: {kb.push(changes, parent=kb.pull().commit)}")
    if a.promote:
        kb.promote(kb.pull().commit)
        print("promoted to production")
    return 0


def cmd_import(a) -> int:
    from . import importer

    who = a.person or os.environ.get("KF_PERSON")
    if not who:
        print("Who are you? Pass --person you@company.com or set KF_PERSON.")
        return 1
    files = importer.sessions(a.days, a.folder)
    items = [t for f in files for t in importer.turns(f)]
    print(f"{len(files)} sessions, {len(items)} messages, {sum(t['tokens'] for t in items)} tokens, "
          f"last {a.days} days; keys, tokens and emails removed.")
    for t in items[:3]:
        print(f"- [{t['folder']}] {t['request'][:160]!r} -> {len(t['replies'])} replies, {len(t['calls'])} tool calls")
    if not a.send:
        print(f"Nothing sent. Run again with --send to import into LangSmith project {a.project!r}.")
        return 0
    from langsmith import Client

    client = Client()
    n = importer.send(client, a.project, who, items)
    client.flush() if hasattr(client, "flush") else None
    print(f"sent {n} traces to {a.project}")
    return 0


def cmd_whoami(a) -> int:
    print(f"{a.identity} -> {pseudonym(a.identity)} (your scope is person:{pseudonym(a.identity)})")
    return 0


def cmd_flag_server(a) -> int:
    from .mcp_server import main as serve

    serve()
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="kf", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    agents = ["claude", "codex", "agents"]

    for name, fn, help_ in (("run", cmd_run, "review, replay test, keep or roll back"),
                            ("review", cmd_review, "only the curator's review")):
        s = sub.add_parser(name, help=help_)
        s.add_argument("--model", default=None, help="for example ollama:qwen3:8b (default: KF_MODEL)")
        s.add_argument("--tools", default=None, help="MODULE:FUNC returning extra tools to check facts with")
        if name == "run":
            s.add_argument("--judge", default=None, help="model for the replay judge (default: --model)")
        s.set_defaults(fn=fn)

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

    s = sub.add_parser("sources", help="what OpenWiki pulled in")
    s.add_argument("--ingest", action="store_true", help="run `openwiki ingest all` first")
    s.add_argument("--search", default=None, help="find files containing these words")
    s.set_defaults(fn=cmd_sources)

    s = sub.add_parser("seed", help="load existing skills/, domain/, goals.md into a scope")
    s.add_argument("dir")
    s.add_argument("--scope", default="org")
    s.add_argument("--promote", action="store_true")
    s.set_defaults(fn=cmd_seed)

    s = sub.add_parser("import", help="past Claude Code sessions into LangSmith")
    s.add_argument("agent", choices=["claude"])
    s.add_argument("--days", type=int, default=14)
    s.add_argument("--folder", default=None, help="only sessions from project folders containing this")
    s.add_argument("--person", default=None, help="you@company.com (default: KF_PERSON)")
    s.add_argument("--project", default="claude-code")
    s.add_argument("--send", action="store_true", help="actually send (default: only show)")
    s.set_defaults(fn=cmd_import)

    s = sub.add_parser("whoami", help="your anonymous label")
    s.add_argument("identity")
    s.set_defaults(fn=cmd_whoami)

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
