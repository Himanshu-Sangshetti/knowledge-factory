"""The Chinook benchmark: does the knowledge factory make an agent better at a company's own rules?

Chinook Records has five house rules that are not in its tables (company.py). Five analysts share
one team. Each simulated day:

1. Work. The analysts ask the agent this week's six questions. When an answer is wrong, the asker
   corrects it in the same thread, up to twice, and leaves a thumbs-down if it stays wrong. The
   agent may call flag_knowledge. Each message is its own trace with a shared thread_id, the same
   shape Claude Code's and Codex's tracing plugins produce. Chats are shared with the team.
2. Run the loop (`kf run`): the curator reads the day's signals and writes team knowledge, with
   read-only SQL tools to check a rule against the data; each change is replayed on the day's
   corrected cases, old knowledge vs new, and kept only if it fixes them.
3. Score. Ten held-out questions (two of them controls with no house rule), never asked during the
   day, are answered with the knowledge in production.

The score is held-out accuracy after each day, against day 0 with no knowledge.

    uv run python -m bench.chinook.run --days 2        (needs LANGSMITH_API_KEY; KF_MODEL picks the model)
"""

from __future__ import annotations

import argparse
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from langsmith import Client

from knowledge_factory.config import Org
from knowledge_factory.hub import PRODUCTION, Snapshot, Store
from knowledge_factory.loop import run as run_loop
from knowledge_factory.models import make_model, model_name
from knowledge_factory.traces import pseudonym

from .company import HELD_OUT, OPEN, correction, passed
from .db import SQL_TOOLS
from .worker import final_text, make_worker

BENCH = {
    "KF_HUB_PREFIX": "chinook-bench",
    "KF_TRACE_PROJECTS": "chinook-bench",
    "KF_FLAGS_PROJECT": "chinook-bench-flags",
    "KF_FACTORY_PROJECT": "chinook-bench-factory",
    "KF_APPROVAL": "auto",  # the benchmark plays the person who approves a passing version
}
PEOPLE = ["maya", "omar", "li", "sara", "jun"]
TEAM = "team:analytics"
TEAMMATE = {"maya": "omar", "omar": "maya", "li": "sara", "sara": "li", "jun": "maya"}
RESULTS = Path(__file__).resolve().parents[2] / "results"


def configure() -> Org:
    for k, v in BENCH.items():
        os.environ.setdefault(k, v)
    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_PROJECT"] = os.environ["KF_TRACE_PROJECTS"].split(",")[0]
    return Org({pseudonym(p): ("analytics",) for p in PEOPLE}, {}, os.environ["KF_HUB_PREFIX"])


def exact_number(outputs: dict, reference_outputs: dict) -> dict:
    """1 when the right number (to the cent) appears in the answer."""
    from .company import numbers

    t = float(reference_outputs["answer"])
    return {"key": "exact_number", "score": int(any(abs(n - t) <= 0.011 for n in numbers(outputs.get("answer", ""))))}


EVALUATORS = [exact_number]


def ask(agent, text: str, cfg: dict) -> str:
    """One turn. An agent that loops until the step limit gave no answer: score it wrong, keep going."""
    from langgraph.errors import GraphRecursionError

    try:
        return final_text(agent.invoke({"messages": [{"role": "user", "content": text}]}, cfg))
    except GraphRecursionError:
        return "(no answer: the agent hit its step limit)"


def worker_model():
    """The company's own agent. BENCH_WORKER_MODEL can differ from the curator's KF_MODEL, for example
    a free local model for the many worker runs and a hosted one for the nightly review."""
    return make_model(os.environ.get("BENCH_WORKER_MODEL") or None)


def replay_target(model):
    """How the loop replays a past case: the worker, with the knowledge under test as text."""
    def answer(knowledge: str, request: str, folder: str = "") -> str:
        agent = make_worker(model, {}, extra=knowledge)
        cfg = {"configurable": {"thread_id": str(uuid.uuid4())}, "recursion_limit": 60, "metadata": {"kind": "eval"}}
        return ask(agent, request, cfg)
    return answer


def conversation(model, snaps, case, asker, day, client) -> dict:
    agent = make_worker(model, snaps, person=asker)
    tid = str(uuid.uuid4())
    text, answer, turns = case.question, "", 0
    run_id = None
    for turn in range(3):
        run_id = uuid.uuid4()
        cfg = {"configurable": {"thread_id": tid}, "recursion_limit": 60, "run_id": run_id,
               "metadata": {"thread_id": tid, "user": asker, "workflow": case.workflow, "day": day,
                            "kf_visibility": TEAM}}
        answer = ask(agent, text, cfg)
        turns += 1
        if passed(case, answer) or turn == 2:
            break
        text = correction(case, attempt=turn)
    ok = passed(case, answer)
    if not ok:
        project = client.read_project(project_name=os.environ["LANGSMITH_PROJECT"])
        client.create_feedback(run_id, key="correct", score=0, comment=correction(case, attempt=1),
                               session_id=project.id)
    return {"case": case.id, "user": asker, "turns": turns, "first": turns == 1 and ok, "final": ok}


def heldout(model, snaps) -> float:
    right = 0
    for case in HELD_OUT:
        agent = make_worker(model, snaps, person="eval")
        cfg = {"configurable": {"thread_id": str(uuid.uuid4())}, "recursion_limit": 60, "metadata": {"kind": "eval"}}
        right += passed(case, ask(agent, case.question, cfg))
    return right / len(HELD_OUT)


def run(days: int, repeats: int) -> dict:
    org = configure()
    client = Client()
    store = Store(org.hub_prefix, client)
    model, curator_model = worker_model(), make_model()
    report = {"model": model_name(), "worker_model": os.environ.get("BENCH_WORKER_MODEL") or model_name(),
              "started": datetime.now(timezone.utc).isoformat(), "days": []}

    def production() -> dict[str, Snapshot]:
        out = {}
        for scope in ("org", TEAM):
            kb = store.kb(scope)
            out[scope] = kb.pull(PRODUCTION) if kb.version(PRODUCTION) else Snapshot(None, {})
        return out

    report["day0_heldout"] = heldout(model, production())
    print(f"[d0] held-out accuracy {report['day0_heldout']:.0%}", flush=True)
    for d in range(1, days + 1):
        day = f"d{d}"
        snaps = production()
        print(f"[{day}] work, with production {', '.join(f'{s} {(v.commit or 'none')[:8]}' for s, v in snaps.items())}", flush=True)
        work = []
        for case in OPEN:
            for asker in [case.asker, TEAMMATE[case.asker]][:repeats]:
                r = conversation(model, snaps, case, asker, day, client)
                work.append(r)
                print(f"  {r['case']} {r['user']:<5} turns={r['turns']} first={'pass' if r['first'] else 'FAIL'}", flush=True)
        client.flush() if hasattr(client, "flush") else None

        print(f"[{day}] loop", flush=True)
        rep = run_loop(curator_model, org, store, client=client, extra_tools=SQL_TOOLS, answer=replay_target(model))
        print("  " + rep.text()[:1500].replace("\n", "\n  "), flush=True)
        acc = heldout(model, production())
        print(f"[{day}] held-out accuracy {acc:.0%}", flush=True)
        report["days"].append({"day": day, "first_try": sum(r["first"] for r in work) / len(work),
                               "heldout": acc, "work": work, "loop": rep.text(),
                               "factory_tokens": rep.tokens_spent})

    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f"chinook-{datetime.now():%Y%m%d-%H%M}.json"
    path.write_text(json.dumps(report, indent=2, default=str))
    print(f"report: {path}")
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--days", type=int, default=2)
    p.add_argument("--repeats", type=int, default=2, help="people asking each question per day (1 or 2)")
    a = p.parse_args()
    run(a.days, a.repeats)
