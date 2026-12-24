"""Where knowledge is stored: one Context Hub repo per scope (org, team, project, person, agent). Every write
is a new version; `production` is what agents load and `staging` waits for approval.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from langsmith.schemas import FileEntry
from langsmith.utils import (
    LangSmithConflictError,
    LangSmithNotFoundError,
    parse_hub_identifier,
)

PRODUCTION = "production"
STAGING = "staging"
SCOPE = re.compile(r"^(org|team:[a-z0-9][a-z0-9-]*|project:[a-z0-9][a-z0-9-]*|person:p-[0-9a-f]{6,}|agent:[a-z0-9][a-z0-9-]*)$")
FILE = re.compile(r"^(goals\.md|domain/[a-z0-9][a-z0-9-]*\.md|"
                  r"skills/[a-z0-9][a-z0-9-]*/(SKILL\.md|[a-z0-9_-]+\.(py|sh|sql|md|txt|json)))$")

PENDING = "proposals/replay-test.json"   # a costly test waiting for a person's OK
REVIEW = "proposals/needs-review.json"   # a change the test could not judge, waiting for a person
PROPOSAL = re.compile(r"^proposals/[a-z0-9][a-z0-9-]*\.json$")


def project_of(folder: str | Path) -> str:
    """The project a folder belongs to: its git repo's folder name (the main one for a worktree), else
    its own name, as a slug."""
    if not str(folder):
        return ""
    git = subprocess.run(["git", "-C", str(folder), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                         capture_output=True, text=True, check=False).stdout.strip()
    top = Path(git).parent if git.endswith(".git") else Path(folder)  # worktrees share the main repo's name
    return re.sub(r"[^a-z0-9]+", "-", top.name.lower()).strip("-")


def split_path(path: str) -> tuple[str, str]:
    """`team:finance/skills/close/SKILL.md` -> (`team:finance`, `skills/close/SKILL.md`)."""
    scope, _, rest = path.strip().lstrip("/").partition("/")
    return scope, rest


def valid(path: str) -> bool:
    scope, rest = split_path(path)
    return bool(SCOPE.match(scope) and FILE.match(rest))


def repo_name(prefix: str, scope: str, part: str = "") -> str:
    kind, _, name = scope.partition(":")
    head = f"{prefix}-{part}" if part else prefix
    return f"{head}-org" if kind == "org" else f"{head}-{kind}-{name}"


@dataclass
class Snapshot:
    commit: str | None
    files: dict[str, str]


class Knowledge:
    """Read, write and promote one scope's repo."""

    def __init__(self, repo: str, client=None):
        from langsmith import Client

        self.repo = repo
        self.client = client or Client()

    def pull(self, version: str | None = None) -> Snapshot:
        """`version` is a commit hash or a tag; None means the latest commit."""
        try:
            ctx = self.client.pull_agent(self.repo, version=version)
        except LangSmithNotFoundError:
            return Snapshot(None, {})
        files = {p.lstrip("/"): e.content for p, e in ctx.files.items() if isinstance(e, FileEntry)}
        return Snapshot(ctx.commit_hash, files)

    def allowed(self, path: str) -> bool:
        return bool(FILE.match(path) or PROPOSAL.match(path))

    def push(self, changes: dict[str, str | None], parent: str | None = None) -> str:
        """Commit file changes in one go (None deletes a file). Returns the commit URL."""
        bad = [p for p in changes if not self.allowed(p)]
        if bad:
            raise ValueError(f"not a knowledge path: {bad}")
        files = {p: (None if c is None else FileEntry(content=c)) for p, c in changes.items()}
        return self.client.push_agent(self.repo, files=files, parent_commit=parent)

    def promote(self, commit: str, environment: str = PRODUCTION) -> None:
        """Point a tag at `commit`. The SDK has no public method for this yet, so it uses the tag
        endpoint directly."""
        owner, name, _ = parse_hub_identifier(self.repo)
        if owner == "-":
            owner = self.client._get_settings().tenant_handle or "-"
        commit_id = str(self.client.pull_agent(self.repo, version=commit).commit_id)
        try:
            self.client._create_commit_tags(f"{owner}/{name}", commit_id, [environment])
        except LangSmithConflictError:  # the tag exists: move it
            self.client.request_with_retries("PATCH", f"/repos/{owner}/{name}/tags/{environment}",
                                             json={"commit_id": commit_id})

    def version(self, tag: str) -> str | None:
        try:
            return self.pull(tag).commit
        except Exception:  # noqa: BLE001 - version lookup is best effort across hub providers
            return None


class Store:
    """All scopes' repos, opened on first use."""

    def __init__(self, prefix: str, client=None):
        self.prefix, self.client, self._open, self._mem = prefix, client, {}, {}

    def kb(self, scope: str) -> Knowledge:
        if scope not in self._open:
            self._open[scope] = Knowledge(repo_name(self.prefix, scope), self.client)
        return self._open[scope]

    def mem(self, scope: str):
        from .memory import Memory

        if scope not in self._mem:
            self._mem[scope] = Memory(repo_name(self.prefix, scope, "memory"), self.client)
        return self._mem[scope]

    def touched(self) -> list[str]:
        return list(self._open)
