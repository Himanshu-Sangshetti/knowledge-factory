"""Persistent agents: one long-lived lead agent per job, running small worker agents.

Each agent lives in ~/.knowledge-factory/agents/<name>/ with its goal (agent.json), a workspace
the workers write in, and a log of every turn (log.jsonl). On each turn the lead reads its goal,
its template's instructions and skills, the log and the workspace, and picks a few tasks. Each
task runs as a worker on the person's own plan (Claude Code or Codex) inside the workspace.
Before a turn the workspace gets the person's latest knowledge, so lessons reach these agents too.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path

from .config import HOME

LEAD = """You lead a long-running agent. Your goal and the work so far are below.
Pick the next tasks that move the goal forward, at most {n}. Each task is done by a fresh worker
agent that can read and write files in the workspace and search the web, and sees only your
prompt, so write each prompt complete. When the goal is met or nothing is useful now, give no tasks.
Reply with JSON only: {{"note": "one line on where things stand", "tasks": [{{"title": "...", "prompt": "..."}}]}}"""


def root() -> Path:
    return HOME / "agents"


def new(name: str, goal: str, every: int = 60, plan: str = "claude-code", template: str = "", workers: int = 3) -> Path:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", name):
        raise ValueError("name: lowercase letters, digits and dashes")
    d = root() / name
    (d / "workspace").mkdir(parents=True, exist_ok=True)
    (d / "agent.json").write_text(json.dumps({"name": name, "goal": goal, "every": every, "plan": plan,
                                              "template": str(Path(template).expanduser()) if template else "",
                                              "workers": workers, "created": time.time()}, indent=2))
    return d


def load(name: str) -> dict:
    return json.loads((root() / name / "agent.json").read_text())


def log(name: str, limit: int | None = None) -> list[dict]:
    p = root() / name / "log.jsonl"
    rows = [json.loads(ln) for ln in p.read_text().splitlines() if ln.strip()] if p.exists() else []
    return rows[-limit:] if limit else rows


def _write(name: str, row: dict) -> None:
    with (root() / name / "log.jsonl").open("a") as f:
        f.write(json.dumps({"at": time.time(), **row}) + "\n")


def _instructions(cfg: dict) -> str:
    t = Path(cfg["template"]) if cfg.get("template") else None
    if not t or not t.exists():
        return ""
    parts = [(t / "instructions.md").read_text()] if (t / "instructions.md").exists() else []
    parts += [f"Skill {p.parent.name}:\n{p.read_text()}" for p in sorted(t.glob("skills/*/SKILL.md"))]
    return "\n\n".join(parts)


def _lead(plan: str, system: str, prompt: str, cwd: Path) -> str:
    from .subscription import ask

    return ask(plan, prompt, system=system, cwd=str(cwd))["result"]


def _worker(plan: str, prompt: str, cwd: Path, timeout: int = 1200) -> str:
    """One worker on the person's plan, able to change files only inside the workspace."""
    env = {**os.environ}
    if plan == "codex":
        env.pop("OPENAI_API_KEY", None)
        cmd = ["codex", "exec", "--skip-git-repo-check", "-s", "workspace-write", "-C", str(cwd), prompt]
    else:
        env.pop("ANTHROPIC_API_KEY", None)
        cmd = ["claude", "-p", prompt, "--tools", "Read,Write,Edit,Grep,Glob,WebSearch,WebFetch",
               "--permission-mode", "acceptEdits"]
    done = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd, env=env, timeout=timeout,
                          stdin=subprocess.DEVNULL, check=False)
    if done.returncode:
        raise RuntimeError((done.stderr or done.stdout).strip()[-500:] or f"exit {done.returncode}")
    return done.stdout.strip()[-4000:]


def _plan_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.DOTALL)
    try:
        return json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        return {}


def turn(name: str, lead=_lead, worker=_worker, refresh=None) -> dict:
    """One turn: refresh knowledge, let the lead pick tasks, run each worker, log all of it."""
    cfg, d = load(name), root() / name
    ws = d / "workspace"
    if refresh:
        refresh(ws, cfg["plan"])
    past = "\n".join(f"- {r['kind']}: {r.get('title') or r.get('note', '')} [{r.get('status', '')}]"
                     for r in log(name, 30)) or "(nothing yet)"
    files = "\n".join(str(p.relative_to(ws)) for p in sorted(ws.rglob("*")) if p.is_file()
                      and not p.name.startswith("."))[:3000] or "(empty)"
    system = LEAD.format(n=cfg["workers"]) + ("\n\n" + _instructions(cfg) if cfg.get("template") else "")
    prompt = f"Goal: {cfg['goal']}\n\nWork so far:\n{past}\n\nWorkspace files:\n{files}"
    try:
        plan = _plan_json(lead(cfg["plan"], system, prompt, ws))
    except Exception as e:  # noqa: BLE001 - a failed turn is logged, and the next turn tries again
        _write(name, {"kind": "lead", "status": "failed", "note": str(e)[:300]})
        return {"note": str(e)[:300], "tasks": []}
    tasks = [t for t in plan.get("tasks", []) if isinstance(t, dict) and t.get("prompt")][: cfg["workers"]]
    _write(name, {"kind": "lead", "status": "ok", "note": plan.get("note", ""), "tasks": len(tasks)})
    for t in tasks:
        start = time.time()
        try:
            out, status = worker(cfg["plan"], t["prompt"], ws), "done"
        except Exception as e:  # noqa: BLE001 - one failed worker does not stop the others
            out, status = str(e)[:500], "failed"
        _write(name, {"kind": "worker", "title": t.get("title", ""), "prompt": t["prompt"], "status": status,
                      "result": out, "seconds": round(time.time() - start)})
    return {"note": plan.get("note", ""), "tasks": [t.get("title", "") for t in tasks]}


def due(now: float | None = None) -> list[str]:
    """Agents whose next turn is due, judged by their last lead turn and `every` minutes."""
    now = now or time.time()
    out = []
    for p in sorted(root().glob("*/agent.json")) if root().exists() else []:
        cfg = json.loads(p.read_text())
        leads = [r for r in log(cfg["name"]) if r["kind"] == "lead"]
        if cfg.get("paused"):
            continue
        if not leads or now - leads[-1]["at"] >= cfg["every"] * 60:
            out.append(cfg["name"])
    return out


def overview() -> list[dict]:
    out = []
    for p in sorted(root().glob("*/agent.json")) if root().exists() else []:
        cfg = json.loads(p.read_text())
        out.append({**cfg, "log": log(cfg["name"], 40)})
    return out
