"""Rules every write to knowledge must pass, enforced in code: cite evidence that was shown, never
show a scope more than its readers could already see, no duplicates, earn a place before
sharing, and stay within each scope's limits.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import date, timedelta

from .config import AGENT, Org

HEADER = re.compile(r"^(---|name:|description:|#)")


@dataclass(frozen=True)
class Evidence:
    id: str
    person: str        # anonymous label, or "unknown"
    kind: str          # "conversation", "flag" or "source"
    access: str        # who may see it: "org", "team:<name>" or "person:<label>"
    agent: str = ""    # the agent it came from, for a conversation: "<label>-claude-code"
    project: str = ""  # the project a conversation ran in, which may learn from it


def can_read(access: str, label: str, org: Org) -> bool:
    if access == "org":
        return True
    if access.startswith("team:"):
        return access[5:] in org.teams(label)
    return access == f"person:{label}"


def readers(scope: str, org: Org) -> set[str]:
    scope = org.owner(scope)
    if scope == "org" or scope.startswith("project:"):  # anyone may work in a project
        return set(org.teams_of)
    if scope.startswith("team:"):
        return org.members(scope[5:])
    return {scope.split(":", 1)[1]}


def visible(e: Evidence, scope: str, org: Org) -> bool:
    """Could every reader of `scope` already see `e`?"""
    scope = org.owner(scope)
    if scope == "org":
        return e.access == "org"
    if scope.startswith("team:"):
        return e.access in ("org", scope)
    if scope.startswith("project:"):  # a conversation in the project is shared with the project
        return e.access == "org" or e.project == scope[8:]
    return can_read(e.access, scope.split(":", 1)[1], org)


def resolve(ids: list[str], seen: dict[str, Evidence], earlier: list[Evidence] = ()) -> tuple[list[Evidence], list[str]]:
    """The cited evidence, plus any ids that resolve to nothing."""
    known = {e.id: e for e in earlier} | seen
    ids = [i.strip() for i in ids if i.strip()]
    return [known[i] for i in ids if i in known], [i for i in ids if i not in known]


def scope_problem(scope: str, evidence: list[Evidence], org: Org) -> str | None:
    if scope.startswith("agent:") and org.owner(scope).startswith("person:"):
        scope = org.owner(scope)  # a person's own agent is guarded like the person
    shown = [e for e in evidence if visible(e, scope, org)]
    hidden = [e for e in evidence if not visible(e, scope, org)]
    if scope.startswith("person:") and hidden:
        return f"{', '.join(e.id for e in hidden)} is not visible to {scope}, so it cannot shape their knowledge."
    outsiders = [e.id for e in hidden if e.person not in readers(scope, org)]
    if outsiders:
        return f"{', '.join(outsiders)} came from outside {scope} and is not visible to it."
    if not shown:
        return (f"none of this evidence is visible to everyone in {scope}. Private chats can only "
                f"signal a pattern; back it with a source, flag or chat that {scope} can see.")
    return None


def allowed_scopes(evidence: list[Evidence], org: Org) -> list[str]:
    """The scopes this evidence could back, broadest first."""
    people = sorted({e.person for e in evidence if e.person != "unknown"})
    teams = sorted({t for p in people for t in org.teams(p)} | {e.access[5:] for e in evidence if e.access.startswith("team:")})
    agents = sorted({f"agent:{e.agent}" for e in evidence if getattr(e, "agent", "")})
    projects = sorted({f"project:{e.project}" for e in evidence if e.project})
    candidates = ["org", *[f"team:{t}" for t in teams], *projects, *[f"person:{p}" for p in people], *agents]
    return [s for s in candidates if scope_problem(s, evidence, org) is None]


LIMITS = {"workflows": int(os.environ.get("KF_MAX_WORKFLOWS", "8")),
          "domains": int(os.environ.get("KF_MAX_DOMAINS", "6")),
          "rules": int(os.environ.get("KF_MAX_RULES", "10"))}


def over_limit(path: str, content: str | None, files: dict[str, str]) -> str | None:
    """Keep each scope small: a new workflow or domain past the limit, or standard work with too
    many rules, is refused until something is merged or retired."""
    if content is None:
        return None
    if path == "skills/standard-work/SKILL.md":
        rules = [ln for ln in content.splitlines() if ln.lstrip().startswith(("-", "*")) or re.match(r"^\s*\d+\.", ln)]
        if len(rules) > LIMITS["rules"]:
            return f"standard work holds at most {LIMITS['rules']} rules; merge rules instead of adding."
        return None
    if not path.startswith(("skills/", "domain/")):
        return None
    kind, folder = ("domains", "domain/") if path.startswith("domain/") else ("workflows", "skills/")
    have = {p.split("/")[1] for p in files if p.startswith(folder) and p != "skills/standard-work/SKILL.md"
            and not p.startswith("skills/standard-work/")}
    name = path.split("/")[1]
    if name not in have and len(have) >= LIMITS[kind]:
        return (f"this scope already has {len(have)} {kind}, the limit; merge into one of them or retire one "
                f"agents no longer open.")
    return None


def _lines(text: str) -> set[str]:
    return {" ".join(l.lower().split()).lstrip("-*0123456789. ") for l in text.splitlines()
            if len(l.strip()) > 15 and not HEADER.match(l.strip())}


def duplicate_of(path: str, new: str, files: dict[str, str]) -> str | None:
    """The other file in the scope that already holds a line this write adds, if any."""
    added = _lines(new) - _lines(files.get(path, ""))
    for other, text in files.items():
        if other != path and not other.startswith("proposals/") and added & _lines(text):
            return other
    return None


def support(evidence: list[Evidence], checked: bool) -> tuple[int, str]:
    people = {e.person for e in evidence if e.kind != "source" and e.person != "unknown"}
    flagged = any(e.kind == "flag" for e in evidence)
    sourced = any(e.kind == "source" for e in evidence)
    score = len(people) + int(flagged) + int(sourced) + int(checked)
    what = f"{len(people)} {'person' if len(people) == 1 else 'people'}"
    what += ", a flag" if flagged else ""
    what += ", a source" if sourced else ""
    what += ", a fact check" if checked else ""
    return score, what


def earned(scope: str, evidence: list[Evidence], checked: bool) -> bool:
    personal = scope.startswith("person:") or (scope.startswith("agent:") and AGENT.match(scope[6:]))
    return bool(personal) or support(evidence, checked)[0] >= 2


# ---- proposals: changes waiting for more support, kept in the scope's repo, read by no agent ----

def proposal_path(file: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", file.lower().replace("/skill.md", "").replace(".md", "")).strip("-")
    return f"proposals/{slug}.json"


def make_proposal(file: str, content: str, reason: str, evidence: list[Evidence], today: date | None = None) -> str:
    today = today or date.today()
    return json.dumps({"target": file, "reason": reason, "updated": today.isoformat(),
                       "evidence": [asdict(e) for e in evidence], "content": content}, indent=1) + "\n"


def read_proposal(text: str) -> dict:
    data = json.loads(text)
    data["evidence"] = [Evidence(**e) for e in data.get("evidence", [])]
    return data


def stale(files: dict[str, str], today: date | None = None) -> list[str]:
    """Proposals that got no new evidence for KF_PROPOSAL_DAYS days."""
    today = today or date.today()
    days = int(os.environ.get("KF_PROPOSAL_DAYS", "14"))
    out = []
    for p, text in files.items():
        if p.startswith("proposals/"):
            try:
                if today - date.fromisoformat(read_proposal(text)["updated"]) > timedelta(days=days):
                    out.append(p)
            except Exception:  # noqa: BLE001 - treat any unreadable proposal as stale
                out.append(p)
    return out
