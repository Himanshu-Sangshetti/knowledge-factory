"""What a person does with the factory, by asking their agent: see what it knows, share a workflow,
approve changes waiting for them, and pull the latest into this folder.

Each function returns plain text for the agent to relay. Access follows the scopes: a person can
share what they own, only into scopes they belong to or to another person, and only the approvers
of a scope can move it to production.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from .config import Org, agent_name, label_scope, synced_projects
from .hub import FILE, PENDING, PRODUCTION, REVIEW, SCOPE, STAGING, Snapshot, Store, project_of

LOCAL_SKILLS = (".claude/skills", ".agents/skills", ".opencode/skills")
AGENT_TARGET = {"claude-code": "claude", "codex": "codex", "opencode": "opencode"}


def _production(store: Store, scope: str) -> Snapshot:
    try:
        return store.kb(scope).pull(PRODUCTION)
    except Exception:  # noqa: BLE001 - no production tag yet
        return Snapshot(None, {})


def changed(latest: Snapshot, prod: Snapshot) -> list[str]:
    """Knowledge files that differ between two versions (proposals are the factory's own notes)."""
    return sorted(p for p in set(latest.files) | set(prod.files)
                  if not p.startswith("proposals/") and latest.files.get(p) != prod.files.get(p))


def live(store: Store, scopes: list[str]) -> tuple[dict[str, Snapshot], set[str]]:
    """What agents load: each level's production version. With KF_UNTESTED=1 a person's own level
    loads its newest version, so their lessons reach their agents the same day."""
    from .config import settings

    snaps, untested, newest = {}, set(), settings().untested
    for s in scopes:
        snaps[s] = _production(store, s)
        if newest and s.startswith("person:"):  # shared levels still wait for their owners' OK
            latest = store.kb(s).pull()
            if latest.commit and latest.commit != snaps[s].commit:
                snaps[s], _ = latest, untested.add(s)
    return snaps, untested


def my_scopes(org: Org, who: str, agent: str = "", folder: Path | None = None) -> list[str]:
    return org.scopes_of(who, agent, project_of(folder) if folder else "")


def what_you_know(org: Org, store: Store, who: str, agent: str = "", folder: Path | None = None) -> str:
    out = []
    for scope in my_scopes(org, who, agent, folder):
        files = sorted(p for p in _production(store, scope).files if not p.startswith("proposals/"))
        from .memory import lines

        memories = lines(scope, store.mem(scope).load())
        if not files and not memories:
            continue
        skills = sorted({p.split("/")[1] for p in files if p.startswith("skills/")})
        domain = [p[7:-3] for p in files if p.startswith("domain/")]
        line = [f"## {scope}"]
        if skills:
            line.append("workflows: " + ", ".join(skills))
        if domain:
            line.append("domain: " + ", ".join(domain))
        if "goals.md" in files:
            line.append("goals: yes")
        if memories:
            line.append(f"memory: {len(memories)} items (preferences, facts, past sessions)")
        out.append("\n".join(line))
    return "\n\n".join(out) or "The factory has nothing for you yet."


def _find(store: Store, who: str, agent: str, name: str, roots: list[Path]) -> dict[str, str]:
    """A workflow or domain topic by name: from the person's own scopes first, then their local skill folders."""
    for scope in (f"person:{who}", *([f"agent:{agent_name(who, agent)}"] if agent else [])):
        files = store.kb(scope).pull().files
        found = {p: c for p, c in files.items() if p.startswith(f"skills/{name}/") or p == f"domain/{name}.md"}
        if found:
            return found
    for root in roots:
        for base in LOCAL_SKILLS:
            folder = root / base / name
            if (folder / "SKILL.md").exists():
                files = {f"skills/{name}/{f.name}": f.read_text() for f in folder.iterdir() if f.is_file()}
                return {p: c for p, c in files.items() if FILE.match(p)}
    return {}


def share(org: Org, store: Store, who: str, name: str, to: str, agent: str = "", roots: list[Path] = ()) -> str:
    target = label_scope(to.strip())
    if not SCOPE.match(target):
        return f"{to} is not a scope. Use org, team:<name>, or person:<their email>."
    if target.startswith("team:") and target[5:] not in org.teams(who):
        return f"You are not in {target}, so you cannot share into it."
    roots = list(roots) or [Path.cwd(), Path.home()]
    files = _find(store, who, agent, name.strip(), roots)
    if not files:
        return f"No workflow or domain topic named {name} in your knowledge or your skill folders."
    kb = store.kb(target)
    kb.push(files, parent=kb.pull().commit)
    if who in org.approvers(target):
        kb.promote(kb.pull().commit)
        return f"Shared {name} into {target}. You approve that scope, so it is live now."
    return f"Shared {name} into {target}. It goes live when an approver of {target} approves it."


def waiting(org: Org, store: Store, who: str) -> list[dict]:
    """What waits for this person's OK, per scope: a costly test to run, or tested changes to make live."""
    scopes = ["org", *[f"team:{t}" for t in org.teams(who)], *[f"project:{p}" for p in synced_projects()],
              f"person:{who}", *[f"agent:{a}" for a in org.agents]]
    out = []
    for scope in scopes:
        if who not in org.approvers(scope):
            continue
        latest, prod = store.kb(scope).pull(), _production(store, scope)
        if latest.commit is None or latest.commit == prod.commit:
            continue
        test = json.loads(latest.files[PENDING]) if PENDING in latest.files else None
        if test and not test.get("approved"):
            out.append({"scope": scope, "kind": "test", "cases": len(test["fix"]) + len(test["rest"]),
                        "tokens": test["estimate"], "files": changed(latest, prod)})
        elif changed(latest, prod):
            why = json.loads(latest.files[REVIEW])["why"] if REVIEW in latest.files else ""
            kb = store.kb(scope)
            won = kb.version(STAGING) and kb.pull(STAGING).commit == latest.commit
            # "live": tested and won, or the test could not judge it; "untested": tonight's test comes first
            out.append({"scope": scope, "kind": "live" if won or why else "untested",
                        "files": changed(latest, prod), "unjudged": why})
    return out


def pending(org: Org, store: Store, who: str) -> str:
    out = []
    for w in waiting(org, store, who):
        if w["kind"] == "test":
            out.append(f"## {w['scope']}\nA new change needs testing first. The test replays {w['cases']} "
                       f"past cases and costs about {w['tokens']:,} tokens. Say yes to run it tonight (approve_test).")
            continue
        note = f"\nThe test could not judge this change ({w['unjudged']}) Read it, then approve or not." if w["unjudged"] else ""
        if w["kind"] == "untested":
            note = "\nNot tested yet; tonight's test checks it first. Approving now makes it live without the test."
        out.append(f"## {w['scope']}\n" + "\n".join(f"- {p}" for p in w["files"]) + note)
    return "\n\n".join(out) or "Nothing is waiting for your approval."


def approve_test(org: Org, store: Store, who: str, scope: str) -> str:
    scope = label_scope(scope.strip())
    if who not in org.approvers(scope):
        return f"You do not approve {scope}."
    kb = store.kb(scope)
    latest = kb.pull()
    if PENDING not in latest.files:
        return f"No test is waiting in {scope}."
    test = {**json.loads(latest.files[PENDING]), "approved": True}
    kb.push({PENDING: json.dumps(test)}, parent=latest.commit)
    return f"OK. The test for {scope} runs tonight; the change goes live only if it wins and you approve."


def approve(org: Org, store: Store, who: str, scope: str) -> str:
    scope = label_scope(scope.strip())
    if who not in org.approvers(scope):
        return f"You do not approve {scope}."
    kb = store.kb(scope)
    latest = kb.pull()
    if latest.commit is None:
        return f"{scope} has nothing yet."
    if PENDING in latest.files:
        return f"{scope} has a change that has not been tested yet. Say yes to the test first (approve_test)."
    if REVIEW in latest.files:
        kb.push({REVIEW: None}, parent=latest.commit)
        latest = kb.pull()
    kb.promote(latest.commit)
    from .loop import offer

    offered = offer(store, org, scope, latest)  # teams doing the same work get it as a proposal
    return f"Approved: {scope} is live at {latest.commit[:8]}." + (f" Offered to {', '.join(offered)}." if offered else "")


def pull_here(org: Org, store: Store, who: str, agent: str, folder: Path) -> str:
    """Write this person's live knowledge into the folder for the agent asking, and remember the
    folder so later runs keep it fresh."""
    from .config import HOME
    from .sync import sync

    target = AGENT_TARGET.get(agent, "agents")
    scopes = my_scopes(org, who, agent, folder)
    snaps, untested = live(store, scopes)
    out = sync(snaps, target, folder, {s: store.mem(s).load() for s in scopes}, untested)
    folders = json.loads((HOME / "synced.json").read_text()) if (HOME / "synced.json").exists() else {}
    folders[str(Path(folder).resolve())] = [who, agent]
    HOME.mkdir(parents=True, exist_ok=True)
    (HOME / "synced.json").write_text(json.dumps(folders, indent=1))
    return f"Updated {out['instructions']}; skills: {', '.join(out['skills']) or 'none'}."


def refresh_all(org: Org, store: Store) -> int:
    """Rewrite every folder knowledge was synced into, after a run changed what is live."""
    from .config import HOME

    path = HOME / "synced.json"
    folders = json.loads(path.read_text()) if path.exists() else {}
    done = [pull_here(org, store, who, agent, Path(f)) for f, (who, agent) in folders.items() if Path(f).is_dir()]
    return len(done)


def agent_kind() -> str:
    return os.environ.get("KF_AGENT_NAME", "")
