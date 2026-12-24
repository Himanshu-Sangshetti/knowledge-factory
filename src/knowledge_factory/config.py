"""The company file (kf.toml): people, teams, agents, owners and connectors, plus settings read
from the environment. Every setting is listed in the README.
"""

from __future__ import annotations

import json
import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .traces import pseudonym

HOME = Path.home() / ".knowledge-factory"


def _list(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


AGENT = re.compile(r"^(p-[0-9a-f]{6,})-([a-z0-9][a-z0-9-]*)$")


def agent_name(label: str, kind: str) -> str:
    """A person's own agent: `p-1a2b3c` + `claude-code` -> `p-1a2b3c-claude-code`."""
    return f"{label}-{re.sub(r'[^a-z0-9-]+', '-', kind.lower()).strip('-')}"


@dataclass(frozen=True)
class Org:
    """Who is in which team, and who owns which agent. People are kept by anonymous label, never
    by name. A person's own agents (Claude Code, Codex, OpenCode) belong to them; shared agents,
    such as a team's cloud agent, are listed with their owner."""
    teams_of: dict[str, tuple[str, ...]] = field(default_factory=dict)   # label -> teams
    connectors: dict[str, dict] = field(default_factory=dict)
    hub_prefix: str = "company"
    agents: dict[str, str] = field(default_factory=dict)                  # shared agent -> owner scope
    owners: dict[str, tuple[str, ...]] = field(default_factory=dict)      # team scope -> labels who approve

    def teams(self, label: str) -> tuple[str, ...]:
        return self.teams_of.get(label, ())

    def members(self, team: str) -> set[str]:
        return {p for p, ts in self.teams_of.items() if team in ts}

    def scopes_of(self, label: str, agent: str = "", project: str = "") -> list[str]:
        """Every scope a person reads: the company, their teams, the project they work in,
        themselves, and, for one of their agents, that agent's own scope."""
        out = ["org", *[f"team:{t}" for t in self.teams(label)], *([f"project:{project}"] if project else []),
               f"person:{label}"]
        return out + ([f"agent:{agent_name(label, agent)}"] if agent else [])

    def owner(self, scope: str) -> str:
        """The scope an agent scope reads and is guarded through; other scopes are their own."""
        if not scope.startswith("agent:"):
            return scope
        name = scope[6:]
        if name in self.agents:
            return self.agents[name]
        m = AGENT.match(name)
        return f"person:{m.group(1)}" if m else "org"

    def approvers(self, scope: str) -> set[str]:
        """Who may approve changes to a scope: a person for their own (and their agents'), a team's
        listed owners (else its members), a project's listed owners (else anyone who may work in
        it), the listed owners of org."""
        scope = self.owner(scope)
        if scope.startswith("person:"):
            return {scope[7:]}
        if scope in self.owners:
            return set(self.owners[scope])
        if scope.startswith("project:"):
            return set(self.teams_of)
        return self.members(scope[5:]) if scope.startswith("team:") else set()


def label_scope(scope: str) -> str:
    """`person:maya@acme.com` -> `person:p-1a2b3c`; other scopes unchanged."""
    if scope.startswith("person:") and not scope.startswith("person:p-"):
        return "person:" + pseudonym(scope.split(":", 1)[1])
    return scope


def synced_projects() -> list[str]:
    """The projects of every folder knowledge was synced into on this machine."""
    from .hub import project_of

    path = HOME / "synced.json"
    folders = json.loads(path.read_text()) if path.exists() else {}
    return sorted({p for p in map(project_of, folders) if p})


def config_path() -> Path:
    return Path(os.environ.get("KF_CONFIG") or next(
        (p for p in (Path("kf.toml"), HOME / "kf.toml") if p.exists()), "kf.toml")).expanduser()


def apply_env(path: str | Path | None = None) -> None:
    """Settings from the file's [env] table, unless already set. Keep the file private (chmod 600) if it holds a key."""
    path = Path(path or config_path())
    if path.exists():
        for k, v in tomllib.loads(path.read_text()).get("env", {}).items():
            os.environ.setdefault(k, str(v))


def load_org(path: str | Path | None = None) -> Org:
    path = Path(path or config_path())
    data = tomllib.loads(path.read_text()) if path.exists() else {}
    teams = {pseudonym(who): tuple(ts) for who, ts in data.get("people", {}).items()}
    me = os.environ.get("KF_PERSON")
    if me and pseudonym(me) not in teams:
        teams[pseudonym(me)] = ()
    conns = {name: {**c, "access": label_scope(c.get("access", "org")),
                    "access_by": {k: label_scope(v) for k, v in c.get("access_by", {}).items()}}
             for name, c in data.get("connectors", {}).items()}
    prefix = os.environ.get("KF_HUB_PREFIX") or data.get("hub_prefix", "company")
    agents = {name: label_scope(owner) for name, owner in data.get("agents", {}).items()}
    owners = {label_scope(scope): tuple(pseudonym(w) for w in who) for scope, who in data.get("owners", {}).items()}
    return Org(teams, conns, prefix, agents, owners)


@dataclass(frozen=True)
class Settings:
    chat_source: str = field(default_factory=lambda: os.environ.get("KF_CHAT_SOURCE", "auto"))
    trace_projects: list[str] = field(
        default_factory=lambda: _list(os.environ.get("KF_TRACE_PROJECTS", "claude-code,codex,opencode")))
    flags_project: str = field(default_factory=lambda: os.environ.get("KF_FLAGS_PROJECT", "knowledge-flags"))
    review_hours: int = field(default_factory=lambda: int(os.environ.get("KF_REVIEW_HOURS", "24")))
    approval: str = field(default_factory=lambda: os.environ.get("KF_APPROVAL", "person"))
    replay_cases: int = field(default_factory=lambda: int(os.environ.get("KF_REPLAY_CASES", "5")))
    replay_runs: int = field(default_factory=lambda: int(os.environ.get("KF_REPLAY_RUNS", "3")))
    token_budget: int = field(default_factory=lambda: int(os.environ.get("KF_TOKEN_BUDGET", "200000")))
    token_share: float = field(default_factory=lambda: float(os.environ.get("KF_TOKEN_SHARE", "0.5")))
    ask_over: int = field(default_factory=lambda: int(os.environ.get("KF_REPLAY_ASK_OVER", "300000")))
    untested: bool = field(default_factory=lambda: os.environ.get("KF_UNTESTED", "0") == "1")
    watch_budget: int = field(default_factory=lambda: int(os.environ.get("KF_WATCH_BUDGET", "150000")))
    watch_hours: int = field(default_factory=lambda: int(os.environ.get("KF_WATCH_HOURS", "24")))


def settings() -> Settings:
    return Settings()
