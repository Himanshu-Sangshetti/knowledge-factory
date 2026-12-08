"""Prove a change before it ships: replay past moments with the old and the new knowledge, judge
whether the person would still have had to step in, and keep the change only on a clear gain.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from dataclasses import dataclass, field
from statistics import mean, stdev
from typing import Callable

T95 = {1: 6.314, 2: 2.920, 3: 2.353, 4: 2.132, 5: 2.015, 6: 1.943, 7: 1.895, 8: 1.860, 9: 1.833,
       10: 1.812, 12: 1.782, 15: 1.753, 20: 1.725, 30: 1.697}

JUDGE = """A person asked an agent:
{request}

The agent answered badly before, and the person had to reply:
{problem}

Here is a new answer to the same request:
{answer}

Would the person still have to reply the same way? Answer only YES or NO."""


def t_crit(df: int) -> float:
    return next((v for k, v in sorted(T95.items()) if df <= k), 1.645) if df > 0 else float("inf")


@dataclass
class Case:
    id: str
    request: str
    problem: str
    folder: str = ""   # where the person was working, so a replay can read the same files


@dataclass
class Result:
    gain: float = 0.0
    lower: float = 0.0
    rest_lower: float = 0.0
    n: int = 0
    tokens: int = 0
    keep: bool = False
    untestable: bool = False   # old and new scored the same on every case: the test could not tell them apart
    why: str = ""
    scores: dict = field(default_factory=dict)

    def line(self) -> str:
        verdict = "kept" if self.keep else ("waiting for a person" if self.untestable else "not kept")
        return (f"{verdict}: gain {self.gain:+.2f} (lower bound {self.lower:+.2f}) "
                f"over {self.n} runs, other cases lower bound {self.rest_lower:+.2f}, {self.tokens} tokens. {self.why}")


CONTEXT_CHARS = 6000


def _context(conv: dict, turn: int) -> str:
    """The conversation before person message `turn`, newest last, up to CONTEXT_CHARS."""
    who = f"{conv['person']}: "
    seen, before = 0, []
    for line in conv["lines"]:
        if line.startswith(who):
            if seen == turn:
                break
            seen += 1
        before.append(line)
    text = "\n".join(before)
    return text[-CONTEXT_CHARS:]


def _request(conv: dict, turn: int, said: str) -> str:
    ctx = _context(conv, turn)
    return (f"Earlier in this conversation:\n{ctx}\n\nNow the person says:\n{said}" if ctx else said)


def cases_from(convs: list[dict], ids: set[str] | None = None) -> list[Case]:
    """One case per moment the reader found: the conversation up to the ask, the ask, and what
    the person had to say after the answer. Conversations with only a thumbs-down or flag replay
    as a whole."""
    out = []
    for c in convs:
        if not c["signals"] or (ids is not None and c["thread"] not in ids):
            continue
        said = [c["request"], *c["followups"]]
        for m in c.get("moments", []):
            t = m["turn"]
            if t >= len(said):
                continue
            if m["kind"] in ("preference", "routine") or t == 0:
                out.append(Case(f"{c['thread']}:{t}", _request(c, t, said[t]), f"Expected: {m['wanted']}",
                                c.get("folder", "")))
            else:
                after = [said[i] for i in [t, *m.get("also", [])] if i < len(said)]
                out.append(Case(f"{c['thread']}:{t}", _request(c, t - 1, said[t - 1]), "\n".join(after)[:1500],
                                c.get("folder", "")))
        if not c.get("moments") and c["request"] and c["followups"]:
            out.append(Case(c["thread"], c["request"], "\n".join(c["followups"])[:1500], c.get("folder", "")))
    return out


def bound(d: list[float]) -> tuple[float, float]:
    """Mean of d and its one-sided 95% lower bound."""
    if not d:
        return 0.0, 0.0
    if len(d) == 1:
        return d[0], float("-inf")
    m = mean(d)
    return m, m - t_crit(len(d) - 1) * stdev(d) / len(d) ** 0.5


def qa_target(model) -> Callable[..., str]:
    """Answers in text only, with the knowledge as instructions."""
    def answer(knowledge: str, request: str, folder: str = "") -> str:
        msgs = [("system", knowledge or "(no company knowledge)"), ("user", request)]
        return str(model.invoke(msgs, config={"metadata": {"kind": "eval"}}).content)
    return answer


def agent_target(model: str = "", count: Callable[[int], None] = lambda n: None) -> Callable[..., str]:
    """Answers as the person's own Claude Code would, on their subscription: the knowledge is its
    CLAUDE.md, and it can read (never change) the folder the person was working in."""
    from . import subscription

    def answer(knowledge: str, request: str, folder: str = "") -> str:
        tmp = Path(tempfile.mkdtemp(prefix="kf-replay-"))
        try:
            (tmp / "CLAUDE.md").write_text(knowledge or "(no company knowledge)")
            extra = ["--tools", "Read,Grep,Glob", "--allowedTools", "Read", "Grep", "Glob", "--permission-mode", "dontAsk"]
            if folder and Path(folder).is_dir():
                extra += ["--add-dir", folder]
            out = subscription.claude(request, model=model, cwd=str(tmp), extra=extra, timeout=600)
            count(subscription.tokens(out))
            return str(out.get("result", ""))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return answer


def repo_target(model, repo: str) -> Callable[..., str]:
    """Answers inside a fresh, read-only copy of `repo` (git worktree at HEAD)."""
    from deepagents import create_deep_agent
    from deepagents.backends.filesystem import FilesystemBackend
    from deepagents.middleware.filesystem import FilesystemPermission

    def answer(knowledge: str, request: str, folder: str = "") -> str:
        tmp = tempfile.mkdtemp(prefix="kf-replay-")
        try:
            subprocess.run(["git", "-C", repo, "worktree", "add", "--detach", tmp, "HEAD"],
                           check=True, capture_output=True)
            agent = create_deep_agent(model=model, system_prompt=knowledge, backend=FilesystemBackend(tmp),
                                      permissions=[FilesystemPermission(["write"], ["/**"], "deny")])
            out = agent.invoke({"messages": [{"role": "user", "content": request}]},
                               config={"recursion_limit": 40, "metadata": {"kind": "eval"}})
            return str(out["messages"][-1].content)
        finally:
            subprocess.run(["git", "-C", repo, "worktree", "remove", "--force", tmp], capture_output=True)
            shutil.rmtree(tmp, ignore_errors=True)
    return answer


def llm_judge(model) -> Callable[[Case, str], float]:
    def judge(case: Case, answer: str) -> float:
        reply = model.invoke(JUDGE.format(request=case.request, problem=case.problem, answer=answer[:4000]),
                             config={"metadata": {"kind": "eval"}})
        return 0.0 if "YES" in str(reply.content).upper()[:10] else 1.0
    return judge


def local_scorer(answer, judge, runs: int, budget: int, spent: Callable[[], int]):
    """Score knowledge on cases in this process: case id -> one score per run."""
    def score(knowledge: str, cases: list[Case], label: str) -> tuple[dict, bool]:
        out: dict[str, list[float]] = {}
        for case in cases:
            for _ in range(runs):
                if spent() > budget:
                    return out, True
                out.setdefault(case.id, []).append(judge(case, answer(knowledge, case.request, case.folder)))
        return out, False
    return score


def langsmith_scorer(client, dataset: str, answer, judge, runs: int, budget: int, spent: Callable[[], int]):
    """Score knowledge as a LangSmith experiment on a dataset of the past cases, so old and new can
    be compared side by side in LangSmith."""
    def examples(cases: list[Case]) -> list:
        if client.has_dataset(dataset_name=dataset):
            ds = client.read_dataset(dataset_name=dataset)
        else:
            ds = client.create_dataset(dataset, description="Past conversations with a signal, replayed to test knowledge changes.")
        have = {(e.metadata or {}).get("case_id") for e in client.list_examples(dataset_id=ds.id)}
        new = [c for c in cases if c.id not in have]
        if new:
            client.create_examples(dataset_id=ds.id, inputs=[{"request": c.request, "folder": c.folder} for c in new],
                                   outputs=[{"problem": c.problem} for c in new],
                                   metadata=[{"case_id": c.id} for c in new])
        ids = {c.id for c in cases}
        return [e for e in client.list_examples(dataset_id=ds.id) if (e.metadata or {}).get("case_id") in ids]

    def score(knowledge: str, cases: list[Case], label: str) -> tuple[dict, bool]:
        stopped = {"yes": False}

        def target(inputs: dict) -> dict:
            if spent() > budget:
                stopped["yes"] = True
                return {"answer": ""}
            return {"answer": answer(knowledge, inputs["request"], inputs.get("folder", ""))}

        def fixed(run, example) -> dict:
            if stopped["yes"]:
                return {"key": "fixed", "score": None}
            case = Case(example.metadata["case_id"], example.inputs["request"], example.outputs["problem"])
            return {"key": "fixed", "score": judge(case, (run.outputs or {}).get("answer", ""))}

        res = client.evaluate(target, data=examples(cases), evaluators=[fixed], experiment_prefix=f"{dataset}-{label}",
                              num_repetitions=runs, max_concurrency=1, metadata={"kind": "eval", "knowledge": label})
        out: dict[str, list[float]] = {}
        for row in res:
            r = row["evaluation_results"]["results"]
            if r and r[0].score is not None:
                out.setdefault(row["example"].metadata["case_id"], []).append(float(r[0].score))
        return out, stopped["yes"]
    return score


def prove(old: str, new: str, cases: list[Case], rest: list[Case], answer=None, judge=None, runs: int = 3,
          budget: int = 10**9, spent: Callable[[], int] = lambda: 0, scorer=None) -> Result:
    """Replay `cases` (what the change should fix) and `rest` (what it must not break), old vs new."""
    eps = float(os.environ.get("KF_EPSILON", "0.1"))
    margin = float(os.environ.get("KF_MARGIN", "0.05"))
    scorer = scorer or local_scorer(answer, judge, runs, budget, spent)
    res = Result()
    if not cases:
        res.why = "no past cases to replay."
        return res
    before, stop_a = scorer(old, cases + rest, "old")
    after, stop_b = scorer(new, cases + rest, "new")
    diffs: dict[str, list[float]] = {"fix": [], "rest": []}
    for group, items in (("fix", cases), ("rest", rest)):
        for case in items:
            pairs = list(zip(before.get(case.id, []), after.get(case.id, [])))
            diffs[group] += [n - o for o, n in pairs]
            res.scores[case.id] = pairs
    res.gain, res.lower = bound(diffs["fix"])
    _, res.rest_lower = bound(diffs["rest"]) if diffs["rest"] else (0.0, 0.0)
    res.n, res.tokens = len(diffs["fix"]), spent()
    if stop_a or stop_b:
        res.why = f"stopped at the token budget ({budget})."
    elif diffs["fix"] and all(o == n for c in cases for o, n in res.scores.get(c.id, [])) \
            and not any(d < 0 for d in diffs["rest"]):
        res.untestable = True
        res.why = "old and new scored the same on every case, so the test could not judge it; a person decides."
    elif res.lower <= 0:
        res.why = "the gain is not clearly above zero."
    elif res.gain <= eps:
        res.why = f"the gain is within noise ({eps})."
    elif res.rest_lower < -margin:
        res.why = "other cases got worse."
    else:
        res.keep, res.why = True, "fixes the past cases and breaks nothing else."
    return res
