"""The curator: a Deep Agent that turns the moments agents fell short into knowledge or memory.
It reads those moments and the connectors, then writes workflows, domains, standard work, goals
or memory notes into the right tier. Every write passes the rules in checks.py.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from langchain_core.tools import tool

from . import checks, sources, traces
from .config import Org, agent_name, load_org, settings
from .flags import DESCRIPTION as FLAG_DESCRIPTION
from .hub import FILE, SCOPE, Store, split_path, valid

PROMPTS = Path(__file__).parent / "prompts"
REVIEW_PROMPT = "Run the knowledge review."
MAX_REFUSALS = 3
STEP_LIMIT = 150
BUDGET = "The token budget for this review is spent. Stop now and reply with what you changed."


def learned(kind: str, scope: str, item: str, evidence: list[str], reason: str = "") -> None:
    """Keep, on this machine, which conversations each change came from, so an app can show what a
    chat taught. One JSON line per change in ~/.knowledge-factory/learned.jsonl."""
    import json
    import time

    from .config import HOME

    HOME.mkdir(parents=True, exist_ok=True)
    with (HOME / "learned.jsonl").open("a") as f:
        f.write(json.dumps({"at": time.time(), "kind": kind, "scope": scope, "item": item,
                            "evidence": list(evidence), "reason": reason}) + "\n")


def curator_instructions() -> str:
    return (PROMPTS / "curator.md").read_text().strip()


def default_reader():
    """The reader agent on KF_READER_MODEL (else KF_MODEL); what it found is kept in ~/.knowledge-factory."""
    from .config import HOME
    from .models import make_model
    from .reader import make_reader

    return make_reader(make_model(os.environ.get("KF_READER_MODEL") or None), HOME / "moments")


def curator_skills() -> dict:
    """The curator's own skills, as files for Deep Agents' skills loader."""
    from deepagents.backends.utils import create_file_data

    return {f"/skills/{p.parent.name}/SKILL.md": create_file_data(p.read_text())
            for p in sorted((PROMPTS / "skills").glob("*/SKILL.md"))}


def is_domain(content: str) -> bool:
    """A domain document: a '# Title' line and a 'Covers:' line. Terms, Rules, Facts and Connects to
    are optional sections."""
    lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
    return bool(lines) and lines[0].startswith("# ") and any(ln.lower().startswith("covers:") for ln in lines[:4])


def has_skill_header(content: str) -> bool:
    lines = content.splitlines()
    if not lines or lines[0].strip() != "---" or "---" not in [l.strip() for l in lines[1:]]:
        return False
    header = lines[1:[l.strip() for l in lines[1:]].index("---") + 1]
    return any(l.startswith("name:") for l in header) and any(l.startswith("description:") for l in header)


def clean(content: str) -> str:
    """Turn escaped newlines ("\\n") from small models into real ones."""
    if "\n" not in content.strip() and "\\n" in content:
        content = content.replace("\\n", "\n")
    return content if content.endswith("\n") else content + "\n"




def unaccounted(state: dict) -> list[str]:
    """Conversations with signals that no reported cluster names."""
    named = {str(i).strip() for c in state.get("clusters", []) if isinstance(c.get("conversations"), list)
             for i in c["conversations"]}
    return [t for t, c in state.get("convs", {}).items() if c.get("signals") and t not in named]


def account(state: dict) -> list[dict]:
    """The reported clusters, plus one "dropped" cluster for any conversation the review never
    reached, so no conversation ends the night without a reason."""
    clusters, missing = list(state.get("clusters", [])), unaccounted(state)
    if missing:
        clusters.append({"cluster": "Not reached in this review", "conversations": missing,
                         "moments": sum(len(state["convs"][t].get("moments", [])) for t in missing),
                         "became": "dropped",
                         "why": "the review stopped before reading them; the next run sees them again"})
    return clusters


def make_tools(store: Store | None = None, client=None, org: Org | None = None,
               stop=lambda: False, reader=None):
    """The curator's own tools, plus a `state` it shares with connector tools. `stop()` turns true
    when the token budget is spent. `store`, `client` and `org` can be swapped out in tests."""
    cfg = settings()
    org = org or load_org()
    state: dict = {"seen": {}, "checked": False, "convs": {}, "n": 0, "refused": {}}
    store = store or Store(org.hub_prefix, client)

    def ls_client():
        return client or store.kb("org").client

    def record(connector: str, access: str) -> str:
        state["n"] += 1
        eid = f"src:{connector}:{state['n']}"
        state["seen"][eid] = checks.Evidence(eid, "unknown", "source", access)
        return eid

    state["record"] = record

    def conversation_evidence(conv: dict) -> checks.Evidence:
        agent = agent_name(conv["person"], conv["agent"]) if conv["person"] != "unknown" else ""
        return checks.Evidence(conv["thread"], conv["person"], "conversation", conv["access"], agent,
                               conv.get("project", ""))

    @tool
    def review_signals(page: int = 1) -> str:
        """The recent conversations that show a problem (a correction, frustration, a repeated
        request, a thumbs-down, a flag), strongest first, plus every flag agents raised.
        Conversations without signals are counted, not shown. Each has an evidence id.
        Page 1 indexes every conversation; read every page before clustering."""
        hours = cfg.review_hours
        if "signals" not in state:  # fetch and read once; later pages reuse it
            c = ls_client()
            convs = traces.conversations(c, cfg.trace_projects, hours, reader=reader or default_reader())
            only = os.environ.get("KF_ONLY_THREADS")  # a daytime run reviews only the chats with something new
            convs = [v for v in convs if v["thread"] in only.split(",")] if only else convs
            try:
                flag_list = traces.flags(c, cfg.flags_project, hours)
            except Exception:  # noqa: BLE001 - LangSmith unreachable; the local chats still count
                flag_list = []
            state["signals"] = (convs, flag_list)
        convs, flag_list = state["signals"]
        for conv in convs:
            state["convs"][conv["thread"]] = conv
            if conv["signals"]:
                state["seen"][conv["thread"]] = conversation_evidence(conv)
        for f in flag_list:
            state["seen"][f["id"]] = checks.Evidence(f["id"], f["person"], "flag", f["access"])
        return traces.render(convs, flag_list, hours, page)

    @tool
    def read_conversation(evidence_id: str, page: int = 1) -> str:
        """One conversation, by its evidence id, 80 lines per page. Read further pages only if you need them."""
        if stop():
            return BUDGET
        conv = state["convs"].get(evidence_id.strip())
        if conv is None:
            return f"No conversation {evidence_id}. Call review_signals first."
        state["seen"][conv["thread"]] = conversation_evidence(conv)
        lines, size = conv["lines"], 80
        pages = max(1, -(-len(lines) // size))
        page = min(max(page, 1), pages)
        more = f"\n[page {page} of {pages}; read_conversation(evidence_id, page={page + 1}) for more]" if page < pages else ""
        return (f"{conv['thread']} ({conv['person']}, {conv['access']}, signals: {', '.join(conv['signals']) or 'none'})\n"
                + "\n".join(lines[(page - 1) * size: page * size]) + more)

    def ow() -> tuple[dict, list]:
        me = traces.pseudonym(os.environ.get("KF_PERSON", ""))
        conf = org.connectors.get("openwiki", {"access": f"person:{me}"})
        return conf, sources.catalog(conf)

    @tool
    def search_openwiki(query: str) -> str:
        """Search what OpenWiki pulled in (Slack, Notion, Gmail, git, ...). Use a few key words; files
        are ranked by how many they contain. Use read_openwiki on a hit to cite it."""
        if stop():
            return BUDGET
        _, items = ow()
        if not items:
            return sources.render(items)
        hits = sources.search(items, query)
        return "\n".join(f"- {s.id} ({s.access}): {line}" for s, line in hits) or f"Nothing matches {query!r}."

    @tool
    def read_openwiki(source_id: str, offset: int = 0) -> str:
        """Read one OpenWiki file by id. Long files come in parts: pass the offset shown."""
        if stop():
            return BUDGET
        _, items = ow()
        found = next((s for s in items if s.id == source_id.strip()), None)
        if found is None:
            return f"No file {source_id}. Use search_openwiki."
        state["seen"][found.id] = checks.Evidence(found.id, "unknown", "source", found.access)
        return f"(evidence id {found.id}, {found.access})\n" + sources.read(found, offset=offset)

    @tool
    def list_knowledge() -> str:
        """Every scope's knowledge files (latest version) and the proposals waiting for evidence.
        Scopes: org, team:<name>, project:<repo>, person:<label>, agent:<name>."""
        scopes = ["org", *[f"team:{t}" for t in sorted({t for ts in org.teams_of.values() for t in ts})],
                  *sorted({f"project:{e.project}" for e in state["seen"].values() if e.project}),
                  *sorted({f"person:{e.person}" for e in state["seen"].values() if e.person != "unknown"}),
                  *sorted({f"agent:{e.agent}" for e in state["seen"].values() if e.agent}),
                  *[f"agent:{a}" for a in sorted(org.agents)]]
        used: dict[str, int] = {}  # how often agents opened each skill, from the conversations read
        for conv in state["convs"].values():
            for line in conv["lines"]:
                m = re.search(r"Skill\W+(?:skill\W+)?([a-z0-9-]+)", line)
                if m:
                    used[m.group(1)] = used.get(m.group(1), 0) + 1
        out = []
        for scope in scopes:
            kb = store.kb(scope)
            snap = kb.pull()
            gone = checks.stale(snap.files)
            if gone:  # proposals that waited too long without new evidence
                kb.push({p: None for p in gone}, parent=snap.commit)
                out.append(f"(dropped {len(gone)} stale proposals in {scope})")
            files = {p: c for p, c in snap.files.items() if p not in gone}
            if not files:
                continue
            out.append(f"## {scope}")
            for path in sorted(files):
                if path.startswith("proposals/"):
                    prop = checks.read_proposal(files[path])
                    out.append(f"- {path}: proposal for {prop['target']}, support so far: "
                               f"{checks.support(prop['evidence'], False)[1]}")
                else:
                    opened = used.get(path.split("/")[1], 0) if path.startswith("skills/") else None
                    seen = f", opened {opened} times in the window" if opened is not None else ""
                    out.append(f"- {scope}/{path} ({len(files[path].splitlines())} lines{seen})")
        return "\n".join(out) or "No knowledge yet in any scope."

    @tool
    def read_knowledge(path: str) -> str:
        """Read one knowledge file: `<scope>/<file>`, for example team:finance/skills/close/SKILL.md."""
        scope, file = split_path(path)
        if not SCOPE.match(scope):
            return f"{scope} is not a scope. Use org, team:<name> or person:<label>."
        return store.kb(scope).pull().files.get(file, f"{path} does not exist yet.")

    def save(path: str, content: str | None, reason: str, evidence: list[str], problem: str = "") -> str:
        """Every write goes through here, so a write refused too often is stopped whatever the reason."""
        if stop():
            return BUDGET
        if state["refused"].get(path, 0) >= MAX_REFUSALS:
            return f"Refused {MAX_REFUSALS} times already in this review. Leave {path} and move on."
        out = problem or _save(path, content, reason, evidence)
        if out.startswith("Refused"):
            state["refused"][path] = state["refused"].get(path, 0) + 1
        return out

    def _save(path: str, content: str | None, reason: str, evidence: list[str]) -> str:
        scope, file = split_path(path)
        if not state["seen"]:
            return "Refused: call review_signals first, and cite the evidence ids you were shown."
        kb = store.kb(scope)
        snap = kb.pull()
        prop_path = checks.proposal_path(file)
        earlier = checks.read_proposal(snap.files[prop_path])["evidence"] if prop_path in snap.files else []
        found, unknown = checks.resolve(evidence, state["seen"], earlier)
        if unknown:
            return f"Refused: these evidence ids were not shown to you: {', '.join(unknown)}."
        if not found:
            return "Refused: cite at least one evidence id."
        problem = checks.scope_problem(scope, found, org)
        if problem:
            ok = checks.allowed_scopes(found, org)
            return f"Refused: {problem}" + (f" This evidence can back: {', '.join(ok)}." if ok else "")
        if content is None:
            state.setdefault("writes", []).append({"scope": scope, "file": file, "evidence": [e.id for e in found]})
            learned("deleted", scope, file, [e.id for e in found], reason)
            return f"Deleted {path} ({reason}). Version: {kb.push({file: None}, parent=snap.commit)}"
        limit = checks.over_limit(file, content, {p: c for p, c in snap.files.items() if not p.startswith("proposals/")})
        if limit:
            return f"Refused: {limit}"
        dup = checks.duplicate_of(file, content, snap.files)
        if dup:
            return f"Refused: a line you added is already in {scope}/{dup}. Edit that file instead."
        allev = list({e.id: e for e in [*earlier, *found]}.values())
        if not checks.earned(scope, allev, state["checked"]):
            what = checks.support(allev, state["checked"])[1]
            url = kb.push({prop_path: checks.make_proposal(file, content, reason, allev)}, parent=snap.commit)
            learned("proposed", scope, file, [e.id for e in found], reason)
            return (f"Saved as a proposal ({scope}/{prop_path}), not in the knowledge yet. Support so far: "
                    f"{what}. Shared knowledge needs two of: different people, a flag, a source, a fact "
                    f"check you ran. Version: {url}")
        changes = {file: content, **({prop_path: None} if prop_path in snap.files else {})}
        state.setdefault("writes", []).append({"scope": scope, "file": file, "evidence": [e.id for e in allev]})
        learned("saved", scope, file, [e.id for e in found], reason)
        return f"Saved {path} ({reason}). Version: {kb.push(changes, parent=snap.commit)}"

    @tool
    def write_knowledge(path: str, content: str, reason: str, evidence: list[str]) -> str:
        """Create or replace one knowledge file as a new version: `<scope>/skills/<name>/SKILL.md`
        (a workflow), `<scope>/skills/<name>/<file>` (code it runs), `<scope>/domain/<topic>.md`
        (domain knowledge) or `<scope>/goals.md`. `reason` is one line. `evidence` lists the ids
        this rests on. Facts and preferences are memory: use remember instead."""
        content = clean(content)
        problem = ""
        if not valid(path):
            problem = ("Refused: write <scope>/skills/<name>/SKILL.md, <scope>/skills/<name>/<file>.py|sh|sql, "
                       "<scope>/domain/<topic>.md or <scope>/goals.md, with scope org, team:<name>, project:<repo> or person:<label>. "
                       "Facts and preferences go to memory with remember.")
        elif path.endswith("/SKILL.md") and not has_skill_header(content):
            problem = ("Refused: a skill needs a header with name: and description: between --- lines. "
                       "Start the file exactly like this:\n---\nname: <short-name>\ndescription: <when to use it>\n---")
        elif "/domain/" in path and not is_domain(content):
            problem = ("Refused: a domain starts with '# <Area of work>' and a 'Covers:' line saying what area it is. "
                       "A single fact is not a domain: add it under '## Facts' in its domain, or remember it.")
        return save(path, content, reason, evidence, problem)

    @tool
    def edit_knowledge(path: str, old_text: str, new_text: str, reason: str, evidence: list[str]) -> str:
        """Replace exact text in one knowledge file (empty new_text deletes it)."""
        scope, file = split_path(path)
        cur = store.kb(scope).pull().files.get(file) if SCOPE.match(scope) and FILE.match(file) else None
        if cur is None:
            return f"{path} does not exist; use write_knowledge."
        if cur.count(old_text) != 1:
            return f"old_text must appear exactly once in {path}; it appears {cur.count(old_text)} times."
        return save(path, cur.replace(old_text, new_text), reason, evidence)

    @tool
    def delete_knowledge(path: str, reason: str, evidence: list[str]) -> str:
        """Delete one knowledge file that turned out wrong."""
        scope, file = split_path(path)
        if not (SCOPE.match(scope) and file in store.kb(scope).pull().files):
            return f"{path} does not exist."
        return save(path, None, reason, evidence)

    def evidence_problem(scope: str, evidence: list[str]) -> tuple[str | None, list]:
        if not SCOPE.match(scope):
            return f"Refused: {scope} is not a scope. Use org, team:<name> or person:<label>.", []
        if not state["seen"]:
            return "Refused: call review_signals first, and cite the evidence ids you were shown.", []
        found, unknown = checks.resolve(evidence, state["seen"], [])
        if unknown:
            return f"Refused: these evidence ids were not shown to you: {', '.join(unknown)}.", []
        if not found:
            return "Refused: cite at least one evidence id.", []
        problem = checks.scope_problem(scope, found, org)
        if problem:
            return f"Refused: {problem}", []
        if not checks.earned(scope, found, state["checked"]):
            return f"Refused: shared memory in {scope} needs two kinds of support (people, a flag, a source).", []
        return None, found

    @tool
    def remember(scope: str, text: str, evidence: list[str]) -> str:
        """Note one fact, preference or past event for a level's memory, in one short sentence you
        write ("Prefers a yes or no first, then two plain sentences"). Tonight's dreaming folds notes
        into memory, merging and pruning. Memory is recalled by agents; it is not replay-tested."""
        if stop():
            return BUDGET
        problem, found = evidence_problem(scope.strip(), evidence)
        if problem:
            return problem
        nid = store.mem(scope.strip()).note(clean(text), by="curator", evidence=[e.id for e in found])
        state.setdefault("memory_writes", []).append({"scope": scope.strip(), "id": nid})
        if nid.startswith("n-"):
            learned("remembered", scope.strip(), clean(text), [e.id for e in found])
        return f"Noted for {scope}." if nid.startswith("n-") else f"Already noted for {scope}."

    @tool
    def read_memory(scope: str) -> str:
        """One level's memory: profile, facts, past sessions and today's notes, with ids."""
        from .memory import lines

        if not SCOPE.match(scope.strip()):
            return f"{scope} is not a scope."
        return "\n".join(lines(scope.strip(), store.mem(scope.strip()).load())) or f"No memory in {scope} yet."

    @tool
    def forget(scope: str, memory_id: str, reason: str, evidence: list[str]) -> str:
        """Remove a fact, past session or note the evidence shows is wrong."""
        problem, _ = evidence_problem(scope.strip(), evidence)
        if problem:
            return problem
        return f"Forgot {memory_id}." if store.mem(scope.strip()).forget(memory_id) else f"No memory {memory_id} in {scope}."

    @tool
    def report_clusters(clusters: list[dict]) -> str:
        """Account for every cluster you found, at the end. Each item: {"cluster": short name,
        "moments": how many, "conversations": [evidence ids], "became": "workflow <path>" |
        "standard work <path>" | "domain <path>" | "memory <scope>" | "dropped", "why": one line}.
        Every conversation with signals must be in a cluster; call again until none is missing."""
        state["clusters"] = [c for c in clusters if isinstance(c, dict)]
        missing = unaccounted(state)
        if missing:
            return (f"Recorded {len(state['clusters'])} clusters, but {len(missing)} conversations with signals are "
                    f"in none: {', '.join(missing)}. Read their moments (review_signals pages) and call "
                    "report_clusters again with every cluster; one you leave out goes in a \"dropped\" "
                    "cluster with its reason.")
        return f"Recorded {len(state['clusters'])} clusters."

    tools = [review_signals, read_conversation, list_knowledge, read_knowledge, report_clusters,
             write_knowledge, edit_knowledge, delete_knowledge, remember, read_memory, forget]
    if "openwiki" in org.connectors or sources.home().is_dir():
        tools[2:2] = [search_openwiki, read_openwiki]
    return tools, state


def make_curator(model, store: Store | None = None, client=None, org: Org | None = None,
                 connector_tools=(), stop=lambda: False, reader=None):
    """The curator as a Deep Agent, with its own skills. Returns (agent, state)."""
    from deepagents import create_deep_agent

    tools, state = make_tools(store, client, org, stop=stop, reader=reader)
    agent = create_deep_agent(model=model, tools=[*tools, *connector_tools], skills=["/skills/"],
                              system_prompt=curator_instructions(), name="knowledge-curator")
    return agent, state


async def review(model, org: Org | None = None, store: Store | None = None, client=None,
                 callbacks=(), stop=lambda: False, reader=None) -> tuple[str, dict]:
    """One review: load the connectors, run the curator. Returns its reply and what it saw and wrote."""
    from .connectors import mcp_tools
    from .subscription import Plan

    if isinstance(model, Plan):  # the person's agent runs its own loop over the same tools
        import asyncio

        from . import subscription
        return await asyncio.to_thread(subscription.review, model.agent, model.model)
    org = org or load_org()
    holder: dict = {}
    conn = await mcp_tools(org.connectors, lambda name, access: holder["state"]["record"](name, access))
    agent, holder["state"] = make_curator(model, store, client, org, connector_tools=conn, stop=stop,
                                          reader=reader)
    from langgraph.errors import GraphRecursionError

    try:
        out = await agent.ainvoke({"messages": [{"role": "user", "content": REVIEW_PROMPT}],
                                   "files": curator_skills()},
                                  config={"recursion_limit": STEP_LIMIT, "metadata": {"kind": "curator"},
                                          "run_name": "knowledge-review", "callbacks": list(callbacks)})
    except GraphRecursionError:  # keep what was written so far; the rest of the night still runs
        return f"Stopped at the step limit ({STEP_LIMIT}) before finishing the review.", holder["state"]
    return out["messages"][-1].content, holder["state"]


def flag_tool(agent_name: str = "", person: str = "", client=None):
    """flag_knowledge as a LangChain tool, for agents built with LangChain or Deep Agents."""
    from .flags import record_flag

    @tool(description=FLAG_DESCRIPTION)
    def flag_knowledge(topic: str, problem: str, suggestion: str = "") -> str:
        from langsmith import Client

        return record_flag(client or Client(), settings().flags_project, topic, problem, suggestion,
                           agent=agent_name, person=person)

    return flag_knowledge
