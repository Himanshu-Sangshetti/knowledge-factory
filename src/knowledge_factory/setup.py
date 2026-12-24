"""`kf setup`: connect every coding agent on this machine to the factory in one step.

For each agent it finds (Claude Code, Codex, OpenCode; T3 Code runs these, so it is covered), it
adds the factory's MCP server (flag, recall, remember, share, approve) and LangChain's own tracing
plugin, so the person's chats reach LangSmith. After that, everything is done by asking the agent.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

from .config import HOME

SERVER = "knowledge-factory"
CLAUDE_MARKET = ("langchain-ai/langsmith-claude-code-plugins", "langsmith-tracing@langsmith-claude-code-plugins")
CODEX_MARKET = ("langchain-ai/langsmith-codex-plugins", "tracing@langsmith-codex-plugins")
OPENCODE_PLUGIN = "@langchain/langsmith-opencode"


def _merge_json(path: Path, update: dict, dry: bool) -> None:
    data = json.loads(path.read_text()) if path.exists() else {}
    for k, v in update.items():
        data[k] = {**data[k], **v} if isinstance(v, dict) and isinstance(data.get(k), dict) else v
    if not dry:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2) + "\n")
        path.chmod(0o600)


def _run(cmd: list[str], dry: bool, log: list[str]) -> bool:
    log.append("$ " + " ".join(cmd))
    if dry:
        return True
    done = subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
    if done.returncode != 0:
        tail = (done.stderr or done.stdout).strip().splitlines()
        log.append(f"  (failed: {tail[-1][:200] if tail else 'no output'})")
    return done.returncode == 0


def set_env(text: str, values: dict[str, str]) -> str:
    """Set keys in the [env] table of a kf.toml, leaving every other line as it is."""
    lines = text.splitlines()
    if "[env]" not in (ln.strip() for ln in lines):
        lines += ["", "[env]"]
    start = next(i for i, ln in enumerate(lines) if ln.strip() == "[env]")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].strip().startswith("[")), len(lines))
    for k, v in values.items():
        row = f"{k} = {json.dumps(v)}"
        hit = next((i for i in range(start + 1, end) if lines[i].split("=")[0].strip() == k), None)
        if hit is None:
            lines.insert(end, row)
            end += 1
        else:
            lines[hit] = row
    return "\n".join(lines).strip() + "\n"


def write_config(email: str, key: str, endpoint: str, company: str, dry: bool, log: list[str]) -> Path:
    path = HOME / "kf.toml"
    text = path.read_text() if path.exists() else f'hub_prefix = "{company or "company"}"\n'
    if company:
        text = "\n".join(f'hub_prefix = "{company}"' if ln.startswith("hub_prefix") else ln
                         for ln in text.splitlines()) + "\n"
    env = {"KF_PERSON": email, "KF_TRACE_PERSON": email, "LANGSMITH_API_KEY": key,
           "LANGSMITH_ENDPOINT": endpoint, "KF_TRACE_PROJECTS": "claude-code,codex,opencode"}
    plan = next((a for cli, a in (("claude", "claude-code"), ("codex", "codex"), ("cursor-agent", "cursor"))
                 if shutil.which(cli)), None)
    if "KF_MODEL" not in tomllib.loads(text).get("env", {}) and plan:
        env["KF_MODEL"] = plan  # the nightly run uses the person's own agent plan, not a small local model
    text = set_env(text, env)
    tomllib.loads(text)  # never write a file that does not parse
    log.append(f"wrote {path} (your label, LangSmith key, company, model {tomllib.loads(text)['env'].get('KF_MODEL', 'default')})")
    if not dry:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(0o600)
    return path


def tracing_file(email: str, key: str, endpoint: str, project: str) -> dict:
    return {"enabled": True, "api_key": key, "api_url": endpoint, "project": project, "metadata": {"user": email}}


def claude(email: str, key: str, endpoint: str, dry: bool, log: list[str]) -> None:
    server = [sys.executable, "-m", "knowledge_factory.cli", "flag-server"]
    _run(["claude", "mcp", "remove", "-s", "user", SERVER], dry, [])
    _run(["claude", "mcp", "add", "-s", "user", SERVER, "-e", "KF_AGENT_NAME=claude-code", "-e",
          f"KF_PERSON={email}", "--", *server], dry, log)
    _run(["claude", "plugin", "marketplace", "add", CLAUDE_MARKET[0]], dry, log)
    _run(["claude", "plugin", "install", CLAUDE_MARKET[1]], dry, log)
    _merge_json(Path.home() / ".claude" / "langsmith.json", tracing_file(email, key, endpoint, "claude-code"), dry)
    log.append("wrote ~/.claude/langsmith.json (tracing on)")


def codex(email: str, key: str, endpoint: str, dry: bool, log: list[str]) -> None:
    server = [sys.executable, "-m", "knowledge_factory.cli", "flag-server"]
    _run(["codex", "mcp", "remove", SERVER], dry, [])
    _run(["codex", "mcp", "add", SERVER, "--env", "KF_AGENT_NAME=codex", "--env", f"KF_PERSON={email}",
          "--", *server], dry, log)
    _run(["codex", "plugin", "marketplace", "add", CODEX_MARKET[0]], dry, log)
    _run(["codex", "plugin", "add", CODEX_MARKET[1]], dry, log)
    _merge_json(Path.home() / ".codex" / "langsmith.json", tracing_file(email, key, endpoint, "codex"), dry)
    log.append("wrote ~/.codex/langsmith.json (tracing on; Codex asks you once to trust its hooks: /hooks)")


def opencode(email: str, key: str, endpoint: str, dry: bool, log: list[str]) -> None:
    home = Path.home() / ".config" / "opencode"
    cfg = home / "opencode.json"
    data = json.loads(cfg.read_text()) if cfg.exists() else {"$schema": "https://opencode.ai/config.json"}
    server = {"type": "local", "command": [sys.executable, "-m", "knowledge_factory.cli", "flag-server"],
              "environment": {"KF_AGENT_NAME": "opencode", "KF_PERSON": email}}
    mcp = data.setdefault("mcp", {})
    (mcp.setdefault("servers", {}) if "servers" in mcp else mcp)[SERVER] = server
    plugins = data.setdefault("plugins", [])
    if OPENCODE_PLUGIN not in plugins and {"package": OPENCODE_PLUGIN} not in plugins:
        plugins.append(OPENCODE_PLUGIN)
    if not dry:
        home.mkdir(parents=True, exist_ok=True)
        cfg.write_text(json.dumps(data, indent=2) + "\n")
    log.append(f"wrote {cfg} (factory server + LangChain tracing plugin)")
    _merge_json(home / "langsmith.json", tracing_file(email, key, endpoint, "opencode"), dry)
    log.append("wrote ~/.config/opencode/langsmith.json (tracing on)")


AGENTS = {"claude": claude, "codex": codex, "opencode": opencode}
LABEL = "com.knowledge-factory.nightly"


def nightly(dry: bool, log: list[str], hour: int = 3, minute: int = 17) -> None:
    """Run `kf run` every night: launchd on macOS, cron elsewhere. Output goes to ~/.knowledge-factory/nightly.log.
    The job keeps this shell's PATH, so it finds the agent CLIs (claude, codex, cursor-agent) the run calls."""
    from shlex import quote
    from xml.sax.saxutils import escape

    kf = str(Path(sys.executable).with_name("kf"))
    out = HOME / "nightly.log"
    path = os.environ.get("PATH", "")
    if sys.platform == "darwin":
        plist = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
        body = (f'<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0"><dict><key>Label</key><string>{LABEL}</string>'
                f'<key>ProgramArguments</key><array><string>{kf}</string><string>run</string></array>'
                f'<key>StartCalendarInterval</key><dict><key>Hour</key><integer>{hour}</integer><key>Minute</key>'
                f'<integer>{minute}</integer></dict><key>StandardOutPath</key><string>{out}</string>'
                f'<key>StandardErrorPath</key><string>{out}</string>'
                f'<key>EnvironmentVariables</key><dict><key>PATH</key><string>{escape(path)}</string></dict></dict></plist>\n')
        log.append(f"wrote {plist} (kf run nightly at {hour:02d}:{minute:02d})")
        if not dry:
            plist.parent.mkdir(parents=True, exist_ok=True)
            plist.write_text(body)
            _run(["launchctl", "unload", str(plist)], dry, [])
            _run(["launchctl", "load", str(plist)], dry, log)
    else:
        line = f"{minute} {hour} * * * PATH={quote(path)} {kf} run >> {out} 2>&1"
        log.append(f"cron: {line}")
        if not dry:
            cur = subprocess.run(["crontab", "-l"], capture_output=True, text=True, check=False).stdout
            keep = "".join(ln + "\n" for ln in cur.splitlines() if f"{kf} run" not in ln)
            subprocess.run(["crontab", "-"], input=keep + line + "\n", text=True, check=False)


def setup(email: str, key: str, endpoint: str = "https://api.smith.langchain.com", company: str = "",
          only: list[str] | None = None, dry: bool = False, run_nightly: bool = False) -> list[str]:
    log: list[str] = []
    write_config(email, key, endpoint, company, dry, log)
    link = HOME / "kf"  # one known place, so the Gyoza app finds this install
    if not dry:
        link.unlink(missing_ok=True)
        link.symlink_to(Path(sys.executable).with_name("kf"))
    found = [a for a in (only or AGENTS) if shutil.which(a)]
    for name in found:
        log.append(f"-- {name}")
        AGENTS[name](email, key, endpoint, dry, log)
    if not found:
        log.append("No Claude Code, Codex or OpenCode found on this machine.")
    if run_nightly:
        nightly(dry, log)
    os.environ.setdefault("KF_PERSON", email)
    if dry:
        return [ln.replace("wrote ", "would write ", 1) for ln in log] + ["Dry run: nothing was changed."]
    log.append("Done. Ask your agent: \"what does the knowledge factory know about me?\" "
               "or \"share my <skill> with team:<name>\".")
    return log
