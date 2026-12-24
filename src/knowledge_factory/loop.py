"""`kf run`: review the chats, test each change against past moments, keep or roll back, fold the
day's memory notes, and report what changed and the tokens it took.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field

from . import checks, replay, sync, traces
from .config import Org, settings, synced_projects
from .hub import PENDING, PRODUCTION, REVIEW, STAGING, Snapshot, Store


def chats(cluster: dict) -> int:
    """How many conversations a cluster covers: a list of ids, or a count."""
    v = cluster.get("conversations")
    return len(v) if isinstance(v, list) else v


@dataclass
class Report:
    reply: str = ""
    results: dict = field(default_factory=dict)      # scope -> replay.Result
    offers: list = field(default_factory=list)
    dreams: list = field(default_factory=list)       # memory levels folded tonight
    waiting: list = field(default_factory=list)      # costly tests waiting for a person's OK
    clusters: list = field(default_factory=list)     # every cluster the curator found and what it became
    tokens_spent: int = 0
    tokens_by: dict = field(default_factory=dict)    # step -> tokens
    tokens_read: int = 0

    def text(self) -> str:
        lines = [self.reply.strip(), ""]
        if self.clusters:
            lines.append("Clusters:")
            lines += [f"- {c.get('cluster')} ({c.get('moments')} moments, {chats(c)} chats) -> "
                      f"{c.get('became')}: {c.get('why')}" for c in self.clusters]
            lines.append("")
        lines += [f"{scope}: {r.line()}" for scope, r in self.results.items()] or ([] if self.waiting else ["No knowledge changed."])
        lines += [f"offered {o}" for o in self.offers]
        lines += self.waiting
        lines += [f"memory {d['level']}: {d['preferences']} preferences, {d['facts']} facts, {d['episodes']} past sessions"
                  for d in self.dreams if d.get("changed")]
        ratio = f" ({self.tokens_spent / self.tokens_read:.1%} of the chats it learned from)" if self.tokens_read else ""
        lines.append(f"Factory tokens: {self.tokens_spent:,}{ratio}.")
        if self.tokens_by:
            lines.append("By step: " + ", ".join(f"{k} {v:,}" for k, v in self.tokens_by.items()))
        return "\n".join(lines)


def rollback(kb, latest: Snapshot, prod: Snapshot) -> None:
    """Make the latest version match production again, keeping proposals."""
    changes = {p: None for p in latest.files if p not in prod.files and not p.startswith("proposals/")}
    changes |= {p: c for p, c in prod.files.items() if latest.files.get(p) != c}
    if changes:
        kb.push(changes, parent=latest.commit)


def steps(skill: str) -> set[str]:
    """A workflow's numbered steps, normalised, so two teams' workflows can be compared."""
    out = set()
    for line in skill.splitlines():
        m = re.match(r"^\s*\d+[.)]\s+(.*)", line)
        if m:
            out.add(" ".join(re.sub(r"[^a-z0-9 ]", " ", m.group(1).split("Expected:")[0].lower()).split()))
    return {s for s in out if len(s) > 10}


def offer(store: Store, org: Org, scope: str, snap: Snapshot) -> list[str]:
    """Rule 2: offer a kept team workflow to other teams whose workflows share a step with it."""
    if not scope.startswith("team:"):
        return []
    mine = {p: steps(c) for p, c in snap.files.items() if p.endswith("/SKILL.md")}
    out = []
    for team in sorted({t for ts in org.teams_of.values() for t in ts} - {scope[5:]}):
        kb = store.kb(f"team:{team}")
        theirs = kb.pull()
        changes = {}
        for path, own in mine.items():
            shared = [p for p, c in theirs.files.items() if p.endswith("/SKILL.md") and c != snap.files[path]
                      and (p == path or own & steps(c))]
            if shared:
                changes[checks.proposal_path(path)] = checks.make_proposal(
                    shared[0], snap.files[path], f"kept in {scope}, shares a step with {shared[0]}; offered for review", [])
                out.append(f"{scope}/{path} to team:{team}")
        if changes:
            kb.push(changes, parent=theirs.commit)
    return out


def levels(org: Org) -> list[str]:
    """Every memory level: the company, each team, each synced project, each person, each listed agent."""
    teams = sorted({t for ts in org.teams_of.values() for t in ts})
    return ["org", *[f"team:{t}" for t in teams], *[f"project:{p}" for p in synced_projects()],
            *[f"person:{p}" for p in sorted(org.teams_of)],
            *[f"agent:{a}" for a in sorted(org.agents)]]


def dream_all(org: Org, store: Store, usage=None, model=None) -> list[dict]:
    """Fold each level's notes into its memory (memory.dream), on KF_DREAM_MODEL, else KF_MODEL.
    Models that call tools go through LangMem; an agent plan returns the whole record."""
    from . import memory
    from .models import make_model

    out = []
    for level in levels(org):
        mem = store.mem(level)
        if not mem.load()["notes"]:
            continue
        m = model or make_model(os.environ.get("KF_DREAM_MODEL") or os.environ.get("KF_MODEL") or "ollama:qwen3:8b")
        out.append(memory.dream(mem, m, level, callbacks=[usage] if usage else []))
    return out


def run(model, org: Org, store: Store, client=None, judge_model=None, answer=None,
        judge=None, reader=None, dream_model=None) -> Report:
    from langchain_core.callbacks import UsageMetadataCallbackHandler

    from .curator import account, review

    cfg = settings()
    usage = UsageMetadataCallbackHandler()  # curator (and reader, in-process)
    steps = {k: UsageMetadataCallbackHandler() for k in ("reader", "replay", "judge", "dreaming")}
    steps["curator"] = usage
    other: dict[str, int] = {}  # tokens no callback sees, such as a subscription review, by step
    def by_step() -> dict[str, int]:
        out = {k: sum(u.get("total_tokens", 0) for u in h.usage_metadata.values()) for k, h in steps.items()}
        return {k: out[k] + other.get(k, 0) for k in out}

    spent = lambda: sum(by_step().values())
    ls = client or store.kb("org").client
    read = sum(c["tokens"] for c in traces.recent_conversations(ls, cfg.trace_projects, cfg.review_hours))
    budget = cfg.token_budget
    if read:  # never spend more than a share of the chats it learns from
        budget = min(budget, int(cfg.token_share * read))
    reader = reader or _reader(model, steps["reader"])
    reply, state = asyncio.run(review(model, org=org, store=store, client=client,
                                      callbacks=[usage], stop=lambda: spent() > budget, reader=reader))
    other["curator"] = state.get("tokens", 0)
    other["reader"] = state.get("reader_tokens", 0)
    rep = Report(reply=reply, tokens_read=read, clusters=account(state))
    convs = list(state["convs"].values())
    if answer is None:
        from .subscription import Plan

        answer = (replay.agent_target(model.agent, model.model, lambda n: other.__setitem__("replay", other.get("replay", 0) + n))
                  if isinstance(model, Plan) else replay.qa_target(model.with_config(callbacks=[steps["replay"]])))
    judge = judge or replay.llm_judge((judge_model or model).with_config(callbacks=[steps["judge"]]))

    def test(scope: str, fix: list, rest: list) -> None:
        kb = store.kb(scope)
        latest, prod = kb.pull(), (kb.pull(PRODUCTION) if kb.version(PRODUCTION) else Snapshot(None, {}))
        scorer = None
        if hasattr(ls, "evaluate") and os.environ.get("KF_REPLAY_IN_LANGSMITH", "1") != "0":
            scorer = replay.langsmith_scorer(ls, f"{kb.repo}-replay", answer, judge, cfg.replay_runs, budget, spent)
        res = replay.prove(sync.text({scope: prod}, True), sync.text({scope: latest}, True), fix, rest,
                           answer, judge, cfg.replay_runs, budget, spent, scorer)
        rep.results[scope] = res
        if PENDING in latest.files:
            kb.push({PENDING: None}, parent=latest.commit)
            latest = kb.pull()
        if res.keep and cfg.approval == "auto":
            kb.promote(latest.commit)
            rep.offers += offer(store, org, scope, latest)
        elif res.keep:
            kb.promote(latest.commit, STAGING)
        elif res.untestable:  # the test could not tell old from new: a person decides
            kb.push({REVIEW: json.dumps({"why": res.why, "cases": len(fix)})}, parent=latest.commit)
        else:
            rollback(kb, latest, prod)

    from .subscription import Plan

    per_answer = 52000 if isinstance(model, Plan) else 3000  # rough tokens per replayed answer
    for scope in levels(org):  # tests a person said yes to on an earlier night
        waiting = store.kb(scope).pull().files.get(PENDING)
        if waiting and json.loads(waiting).get("approved"):
            w = json.loads(waiting)
            test(scope, [replay.Case(**c) for c in w["fix"]], [replay.Case(**c) for c in w["rest"]])

    for scope in sorted({w["scope"] for w in state.get("writes", [])}):
        kb = store.kb(scope)
        latest, prod = kb.pull(), (kb.pull(PRODUCTION) if kb.version(PRODUCTION) else Snapshot(None, {}))
        if latest.commit == prod.commit or scope in rep.results:
            continue
        cited = {i for w in state["writes"] if w["scope"] == scope for i in w["evidence"]}
        inside = checks.readers(scope, org)
        mine = [c for c in convs if scope == "org" or c["person"] in inside]
        fix = replay.cases_from(mine, cited)[: cfg.replay_cases]
        rest = [c for c in replay.cases_from(mine) if c.id.split(":")[0] not in cited][: cfg.replay_cases]
        estimate = (len(fix) + len(rest)) * cfg.replay_runs * 2 * per_answer
        if estimate > cfg.ask_over:  # costly: wait for a person to say yes (people.approve_test)
            kb.push({PENDING: json.dumps({"estimate": estimate, "approved": False, "fix": [asdict(c) for c in fix],
                                          "rest": [asdict(c) for c in rest]})}, parent=latest.commit)
            rep.waiting.append(f"{scope}: testing costs about {estimate:,} tokens; waiting for an OK")
            continue
        test(scope, fix, rest)
    rep.dreams = dream_all(org, store, steps["dreaming"], dream_model)
    rep.tokens_spent = spent()
    rep.tokens_by = by_step()
    return rep


@contextmanager
def _env(**values):
    before = {k: os.environ.get(k) for k in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for k, v in before.items():
            os.environ.pop(k) if v is None else os.environ.update({k: v})


def _reader(model, usage):
    """The chat reader: KF_READER_MODEL when set, else the run's model, caching what it read."""
    from .config import HOME
    from .models import make_model
    from .reader import make_reader

    name = os.environ.get("KF_READER_MODEL")
    return make_reader((make_model(name) if name else model).with_config(callbacks=[usage]), HOME / "moments")


def watch(model, org: Org, store: Store, client=None, reader=None, hours: int | None = None) -> str:
    """`kf watch`: a short daytime run. When a chat shows a new problem, the curator writes the
    lesson right away; it stays untested until the nightly run tests it."""
    from langchain_core.callbacks import UsageMetadataCallbackHandler

    from .config import HOME
    from .curator import review

    cfg = settings()
    hours = hours or cfg.watch_hours
    usage = UsageMetadataCallbackHandler()
    reader = reader or _reader(model, usage)
    convs = traces.recent_conversations(client or store.kb("org").client, cfg.trace_projects, hours, reader=reader)
    seen_path = HOME / "watch.json"
    seen = json.loads(seen_path.read_text()) if seen_path.exists() else {}
    now = {c["thread"]: len(c["moments"]) for c in convs if c["signals"]}
    new = [t for t, n in now.items() if n > seen.get(t, 0)]
    reply = ""
    if new:
        spent = lambda: sum(u.get("total_tokens", 0) for u in usage.usage_metadata.values())
        # the curator, here or in the person's agent, sees the same window and only the new chats
        with _env(KF_REVIEW_HOURS=str(hours), KF_ONLY_THREADS=",".join(new)):
            reply, _ = asyncio.run(review(model, org=org, store=store, client=client, callbacks=[usage],
                                          stop=lambda: spent() > cfg.watch_budget, reader=reader))
    HOME.mkdir(parents=True, exist_ok=True)
    seen_path.write_text(json.dumps({**seen, **now}))  # also records when it last looked
    if not new:
        return f"Nothing new in {len(convs)} conversations from the last {hours} hours."
    return f"{len(new)} conversations with new problems.\n\n{reply.strip()}"
