"""A stand-in LangSmith client for tests only: Context Hub commits and tags, runs, feedback.

It implements just the calls the factory makes, with the same names and argument shapes as
langsmith.Client, so the code under test is the code that runs against LangSmith.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS

from langsmith.schemas import AgentContext, FileEntry
from langsmith.utils import LangSmithConflictError, LangSmithNotFoundError, parse_hub_identifier


class FakeLangSmith:
    def __init__(self):
        self.commits: dict[str, list[tuple[str, dict[str, str]]]] = {}  # repo -> [(hash, files)]
        self.tags: dict[tuple[str, str], str] = {}                        # (repo, tag) -> hash
        self.runs: list = []
        self.feedback: list = []

    # ---- Context Hub ------------------------------------------------------------------
    def pull_agent(self, identifier, *, version=None):
        _, name, ref = parse_hub_identifier(identifier)
        ref = version or (None if ref == "latest" else ref)
        history = self.commits.get(name)
        if not history:
            raise LangSmithNotFoundError(f"repo {name} not found")
        if ref is None:
            h, files = history[-1]
        else:
            h = self.tags.get((name, ref), ref)
            match = [c for c in history if c[0] == h]
            if not match:
                raise LangSmithNotFoundError(f"{name}:{ref} not found")
            h, files = match[0]
        return AgentContext(commit_id=uuid.uuid5(uuid.NAMESPACE_URL, f"{name}/{h}"), commit_hash=h,
                            files={p: FileEntry(content=c) for p, c in files.items()})

    def push_agent(self, identifier, *, files, parent_commit=None, **_):
        _, name, _ = parse_hub_identifier(identifier)
        history = self.commits.setdefault(name, [])
        latest = dict(history[-1][1]) if history else {}
        if parent_commit is not None and history and parent_commit != history[-1][0]:
            raise RuntimeError("conflict: parent is not the latest commit")
        for path, entry in files.items():
            if entry is None:
                latest.pop(path, None)
            else:
                latest[path] = entry.content
        h = hashlib.sha1(repr((len(history), sorted(latest.items()))).encode()).hexdigest()[:8]
        history.append((h, latest))
        return f"https://smith.langchain.com/hub/{name}/commits/{h}"

    def _get_settings(self):
        return NS(tenant_handle="acme", id="t1")

    def _create_commit_tags(self, owner_and_name, commit_id, tags):
        # Like the real endpoint: it takes the commit's UUID and rejects a commit hash (HTTP 422).
        name = owner_and_name.split("/", 1)[1]
        by_id = {str(uuid.uuid5(uuid.NAMESPACE_URL, f"{name}/{h}")): h for h, _ in self.commits.get(name, [])}
        if commit_id not in by_id:
            raise RuntimeError(f"422 body.commit_id: Input should be a valid UUID, got {commit_id!r}")
        for t in tags:
            if (name, t) in self.tags:  # like the real endpoint: it creates, it does not move
                raise LangSmithConflictError(f"409 Tag {t} already exists on commit")
            self.tags[(name, t)] = by_id[commit_id]

    def request_with_retries(self, method, path, json=None, **_):
        # PATCH /repos/{owner}/{name}/tags/{tag} {"commit_id": uuid}: move an existing tag
        assert method == "PATCH" and "/tags/" in path, (method, path)
        _, _, name, _, tag = path.strip("/").split("/")
        by_id = {str(uuid.uuid5(uuid.NAMESPACE_URL, f"{name}/{h}")): h for h, _ in self.commits.get(name, [])}
        self.tags[(name, tag)] = by_id[json["commit_id"]]

    # ---- tracing -----------------------------------------------------------------------
    def add_run(self, project, inputs, outputs, metadata=None, minutes_ago=10, name="agent"):
        r = NS(id=uuid.uuid4(), trace_id=None, name=name, project=project, inputs=inputs, outputs=outputs,
               extra={"metadata": metadata or {}},
               start_time=datetime.now(timezone.utc) - timedelta(minutes=minutes_ago))
        self.runs.append(r)
        return r

    def list_runs(self, *, project_name=None, is_root=None, start_time=None, limit=None, **_):
        if limit is not None and limit > 100:  # like the real /runs/query endpoint
            raise RuntimeError("400 Limit exceeds maximum allowed value of 100")
        return [r for r in self.runs if r.project == project_name
                and (start_time is None or r.start_time >= start_time)][:limit]

    def create_run(self, *, name, run_type, project_name, inputs, outputs=None, extra=None, **_):
        self.add_run(project_name, inputs, outputs or {}, (extra or {}).get("metadata"), 1, name)

    def list_feedback(self, *, run_ids):
        if len(run_ids) > 100:
            raise RuntimeError("400 too many run_ids")
        ids = {str(i) for i in run_ids}
        return [f for f in self.feedback if str(f.run_id) in ids]

    def create_feedback(self, run_id, key, *, score=None, comment=None, **_):
        self.feedback.append(NS(run_id=run_id, key=key, score=score, comment=comment))
