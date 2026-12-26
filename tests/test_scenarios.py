"""End-to-end scenarios: each test walks one real flow through the factory.

LangSmith and the model are replaced by stand-ins (fakes.py, a scripted model); everything else is
the code that runs in production.
"""

from __future__ import annotations

import subprocess
import sys

import pytest
from fakes import FakeLangSmith
from langchain_core.messages import AIMessage
from pydantic import BaseModel

from knowledge_factory import memory, people, replay, subscription, traces
from knowledge_factory.config import Org
from knowledge_factory.curator import make_tools
from knowledge_factory.hub import Store
from knowledge_factory.sync import sync

SKILL = "---\nname: fiscal-year\ndescription: Use for any question about a fiscal year.\n---\n\n1. FY2024 is Jul 2023 to Jun 2024.\n"
MAYA, OMAR, LI = (traces.pseudonym(p) for p in ("maya", "omar", "li"))
ORG = Org({MAYA: ("finance",), OMAR: ("finance",), LI: ("sales",)}, {}, "acme")
FIN = "team:finance"


def reader(thread, turns):
    """Stands in for the reader agent: "No, ..." right after an agent reply is a correction."""
    out, n, after = [], 0, False
    for role, text in turns:
        if role in ("agent", "tool"):
            after = True
            continue
        if after and text.startswith("No"):
            out.append({"turn": n, "kind": "correction", "wanted": text, "quote": text})
        n, after = n + 1, False
    return out


@pytest.fixture
def ls(monkeypatch, tmp_path):
    monkeypatch.setenv("KF_TRACE_PROJECTS", "claude-code")
    monkeypatch.setenv("OPENWIKI_CONFIG_DIR", str(tmp_path / "none"))
    monkeypatch.setattr("knowledge_factory.curator.default_reader", lambda: reader)
    monkeypatch.setattr("knowledge_factory.config.HOME", tmp_path / "home")
    monkeypatch.setenv("HOME", str(tmp_path))  # never this machine's own chats or tracer logs
    monkeypatch.delenv("CODEX_HOME", raising=False)
    monkeypatch.delenv("KF_PERSON", raising=False)
    return FakeLangSmith()


def chat(ls, person, thread, visibility=None, followup="No, our FY runs July to June.", cwd=""):
    meta = {"thread_id": thread, "user": person, "cwd": cwd, **({"kf_visibility": visibility} if visibility else {})}
    ls.add_run("claude-code", {"messages": [{"role": "user", "content": "What was revenue in FY2024?"}]},
               {"messages": [{"role": "assistant", "content": "Revenue in FY2024 was $477.18."}]}, meta, minutes_ago=30)
    ls.add_run("claude-code", {"messages": [{"role": "user", "content": followup}]},
               {"messages": [{"role": "assistant", "content": "Sorry, it is $437.58."}]}, meta, minutes_ago=29)


def curator(path=f"{FIN}/skills/fiscal-year/SKILL.md"):
    from langchain_core.language_models.fake_chat_models import GenericFakeChatModel

    class Scripted(GenericFakeChatModel):
        def bind_tools(self, tools, **kw):
            return self

    return Scripted(messages=iter([
        AIMessage("", tool_calls=[{"name": "review_signals", "args": {}, "id": "1"}]),
        AIMessage("", tool_calls=[{"name": "write_knowledge", "id": "2", "args": {
            "path": path, "content": SKILL, "reason": "two people corrected it", "evidence": ["t-1", "t-2"]}}]),
        AIMessage("Added the fiscal-year workflow."),
    ]))


def knows(knowledge, request, folder=""):
    return "July to June" if "Jul" in knowledge else "calendar year"


def nightly(ls, monkeypatch, judge, store, approval="person"):
    from knowledge_factory.loop import run

    monkeypatch.setenv("KF_APPROVAL", approval)
    return run(curator(), ORG, store, client=ls, answer=knows, judge=judge, reader=reader)


def tools(ls, org=ORG):
    ts, _ = make_tools(Store("acme", ls), ls, org)
    return {t.name: t for t in ts}


def write(t, path, content, evidence):
    return t["write_knowledge"].invoke({"path": path, "content": content, "reason": "r", "evidence": evidence})


def test_a_team_correction_becomes_a_tested_workflow_that_only_that_team_loads(ls, monkeypatch, tmp_path):
    chat(ls, "maya", "t-1", FIN)
    chat(ls, "omar", "t-2", FIN)
    store = Store("acme", ls)
    rep = nightly(ls, monkeypatch, lambda case, answer: 1.0 if "July" in answer else 0.0, store)
    assert rep.results[FIN].keep and store.kb(FIN).version("staging")
    assert "skills/fiscal-year/SKILL.md" in people.pending(ORG, store, MAYA)
    assert people.approve(ORG, store, LI, FIN) == f"You do not approve {FIN}."
    assert people.approve(ORG, store, MAYA, FIN).startswith(f"Approved: {FIN} is live")
    for who in (MAYA, LI):
        people.pull_here(ORG, store, who, "claude-code", tmp_path / who)
    assert (tmp_path / MAYA / ".claude/skills/fiscal-year/SKILL.md").read_text() == SKILL
    assert not (tmp_path / LI / ".claude/skills/fiscal-year").exists()  # sales never loads finance


def test_a_correction_reaches_the_persons_agents_the_same_day_marked_untested(ls, monkeypatch, tmp_path):
    from knowledge_factory import views
    from knowledge_factory.loop import watch

    chat(ls, "maya", "t-1", FIN)
    chat(ls, "omar", "t-2", FIN)
    store, mine = Store("acme", ls), f"person:{MAYA}"
    assert watch(curator(f"{mine}/skills/fiscal-year/SKILL.md"), ORG, store, client=ls, reader=reader).startswith("2 conversations")
    monkeypatch.setenv("KF_UNTESTED", "1")
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    people.pull_here(ORG, store, MAYA, "codex", repo)  # her agent, in a shared repo
    assert subprocess.run(["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, check=True,
                          text=True).stdout == ""  # nothing of hers can be committed
    assert "untested" in (repo / "AGENTS.override.md").read_text() and (repo / ".agents/skills/fiscal-year").exists()
    people.pull_here(ORG, store, OMAR, "codex", tmp_path / "omar")
    assert not (tmp_path / "omar/.agents/skills/fiscal-year").exists()  # her lesson is hers
    assert watch(curator(), ORG, store, client=ls, reader=reader).startswith("Nothing new")  # no new problem, no spend
    lesson = next(x for x in views.lessons(ORG, store, "maya") if x["scope"] == mine)["lessons"][0]
    assert lesson["status"] == "untested"
    views.drop(store, mine, lesson["path"])  # she drops it
    assert people.refresh_all(ORG, store) == 2 and not (repo / ".agents/skills/fiscal-year").exists()


def test_private_chats_never_reach_people_who_could_not_see_them(ls, tmp_path):
    chat(ls, "maya", "t-1", cwd="/work/billing-api")  # private to Maya, in one repo
    chat(ls, "li", "t-2", cwd="/work/billing-api")
    t = tools(ls)
    t["review_signals"].invoke({})
    assert "visible to everyone in team:finance" in write(t, f"{FIN}/goals.md", "- x\n", ["t-1"])
    assert "visible to everyone in org" in write(t, "org/goals.md", "- x\n", ["t-1", "t-2"])
    assert "not visible to" in write(t, f"person:{LI}/goals.md", "- x\n", ["t-1"])
    assert write(t, f"person:{MAYA}/goals.md", "- Close Q3.\n", ["t-1"]).startswith("Saved")
    assert "not shown to you" in write(t, f"person:{MAYA}/goals.md", "- y\n", ["t-9"])
    assert "Facts and preferences go to memory" in write(t, f"person:{MAYA}/memory.md", "- y\n", ["t-1"])
    assert "A single fact is not a domain" in write(t, f"person:{MAYA}/domain/fy.md", "- FY is Jul-Jun.\n", ["t-1"])
    assert "can back: project:billing-api" in write(t, "project:web/goals.md", "- x\n", ["t-1", "t-2"])
    assert write(t, "project:billing-api/goals.md", "- Ship v2.\n", ["t-1", "t-2"]).startswith("Saved")
    store = Store("acme", ls)
    people.approve(ORG, store, LI, "project:billing-api")
    people.pull_here(ORG, store, LI, "claude-code", tmp_path / "billing-api")
    assert "Ship v2." in (tmp_path / "billing-api/CLAUDE.md").read_text()


def test_chats_on_disk_still_reach_the_curator_when_langsmith_stops_saving_them(ls, monkeypatch, tmp_path):
    import json
    from datetime import UTC, datetime

    monkeypatch.setenv("KF_PERSON", "maya")
    now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    log = tmp_path / ".claude/state/langsmith_plugins_base/tracer.log"
    log.parent.mkdir(parents=True)
    log.write_text(f"{now} DROPPED run 1: usage limit exceeded\n")
    lines = [("user", "What was revenue in FY2024?"), ("assistant", "It was $477.18."),
             ("user", "No, our FY runs July to June."), ("assistant", "Sorry, it is $437.58.")]
    session = tmp_path / ".claude/projects/-work-billing-api/s-local-0001.jsonl"
    session.parent.mkdir(parents=True)
    session.write_text("".join(json.dumps({"type": kind, "sessionId": "s-local-0001", "timestamp": now,
                                           "cwd": "/work/billing-api", "message": {"content": text}}) + "\n"
                               for kind, text in lines))
    # Codex copied that chat, and nobody has continued it there.
    from knowledge_factory import importer

    copy = "01a2b185-3f76-7271-95af-000000000001"
    codex = tmp_path / f".codex/sessions/2026/01/01/rollout-{copy}.jsonl"
    codex.parent.mkdir(parents=True)
    codex.write_text("".join(json.dumps(d) + "\n" for d in [
        {"type": "session_meta", "payload": {"id": copy, "cwd": "/work/billing-api"}},
        *({"type": "response_item", "timestamp": now, "payload": {"type": "message", "role": role, "content": [{"text": text}]}}
          for role, text in lines)]))
    (tmp_path / ".codex/external_agent_session_imports.json").write_text(
        json.dumps({"records": [{"source_path": str(session), "imported_thread_id": copy}]}))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / ".codex"))
    monkeypatch.setattr(importer, "CODEX_ROOT", tmp_path / ".codex/sessions")
    chat(ls, "maya", "s-local-0001", followup="Thanks")  # LangSmith saved only part of the same chat
    chat(ls, "omar", "t-2")  # a chat LangSmith still has from someone else
    page = tools(ls)["review_signals"].invoke({})
    assert f"s-local-0001 ({MAYA}, person:{MAYA}, 1 moments" in page and "t-2 (" in page
    assert page.count("s-local-0001 (") == 2  # once in the index, once in full: counted once
    assert copy[:8] not in page


def test_a_change_is_kept_only_when_the_test_shows_it_helps(ls, monkeypatch):
    chat(ls, "maya", "t-1", FIN)
    chat(ls, "omar", "t-2", FIN)
    helps = nightly(ls, monkeypatch, lambda case, answer: 1.0 if "July" in answer else 0.0, Store("acme", ls))
    assert helps.results[FIN].keep

    store = Store("acme", FakeLangSmith())
    ls2 = store.client
    chat(ls2, "maya", "t-1", FIN)
    chat(ls2, "omar", "t-2", FIN)
    from knowledge_factory.loop import run

    broke = run(curator(), ORG, store, client=ls2, answer=knows, judge=lambda c, a: 1.0 if "calendar" in a else 0.0,
                reader=reader)
    assert not broke.results[FIN].keep and "skills/fiscal-year/SKILL.md" not in store.kb(FIN).pull().files

    store = Store("acme", FakeLangSmith())
    chat(store.client, "maya", "t-1", FIN)
    chat(store.client, "omar", "t-2", FIN)
    unsure = run(curator(), ORG, store, client=store.client, answer=knows, judge=lambda c, a: 0.0, reader=reader)
    assert unsure.results[FIN].untestable and "could not judge" in people.pending(ORG, store, MAYA)

    store = Store("acme", FakeLangSmith())
    chat(store.client, "maya", "t-1", FIN)
    chat(store.client, "omar", "t-2", FIN)
    monkeypatch.setenv("KF_REPLAY_ASK_OVER", "1")
    costly = run(curator(), ORG, store, client=store.client, answer=knows, judge=lambda c, a: 0.0, reader=reader)
    assert "waiting for an OK" in costly.waiting[0] and people.approve_test(ORG, store, MAYA, FIN).startswith("OK.")


def test_memory_is_noted_by_day_and_dreamed_by_night_without_losing_anything(ls):
    class RemoveDoc(BaseModel):
        json_doc_id: str

    class Manager:
        def __init__(self, schemas, wipe=False):
            self.schemas, self.wipe = schemas, wipe

        def invoke(self, state):
            if memory.Profile in self.schemas:
                return [("profile", memory.Profile(preferences=["Wants a yes or no first."]))]
            if self.wipe:
                return []
            return [("f-0", RemoveDoc(json_doc_id="f-0")), ("x", memory.Fact(content="Runs Postgres 16."))]

    mem = Store("acme", ls).mem(f"person:{MAYA}")
    mem.save({**memory.empty(), "facts": [{"id": "f-0", "content": "Runs Postgres 14."}]})
    mem.note("Moved to Postgres 16.")
    mem.note("Wants a yes or no first.")
    assert memory.dream(mem, None, "person", manager=lambda m, schemas, **kw: Manager(schemas))["changed"]
    data = mem.load()
    assert data["notes"] == [] and data["profile"]["preferences"] == ["Wants a yes or no first."]
    assert [f["content"] for f in data["facts"]] == ["Runs Postgres 16."]

    mem.save({**data, "facts": [{"id": f"f-{i}", "content": f"fact {i}"} for i in range(4)]})
    mem.note("Something new.")
    out = memory.dream(mem, None, "person", manager=lambda m, schemas, **kw: Manager(schemas, wipe=True))
    assert not out["changed"] and len(mem.load()["facts"]) == 4 and mem.load()["notes"]  # a bad dream changes nothing


def test_people_share_approve_and_recall_by_asking_their_agent(ls, monkeypatch, tmp_path):
    import anyio

    from knowledge_factory.mcp_server import build

    cfg = tmp_path / "kf.toml"
    cfg.write_text('hub_prefix = "acme"\n[people]\nmaya = ["finance"]\nomar = ["finance"]\nli = ["sales"]\n'
                   '[owners]\n"team:finance" = ["omar"]\n')
    monkeypatch.setenv("KF_CONFIG", str(cfg))
    store = Store("acme", ls)
    store.kb(f"person:{MAYA}").push({"skills/fiscal-year/SKILL.md": SKILL})
    store.kb(f"person:{MAYA}").promote(store.kb(f"person:{MAYA}").pull().commit)
    store.mem(FIN).note("Month-end close runs on the 3rd working day.")
    server = build(client=ls)

    async def ask(person, tool, args=None):
        monkeypatch.setenv("KF_PERSON", person)
        return str(await server.call_tool(tool, args or {}))

    shared = anyio.run(ask, "maya", "share_knowledge", {"name": "fiscal-year", "to": FIN})
    assert "goes live when an approver" in shared
    assert "Nothing is waiting" in anyio.run(ask, "maya", "pending_approvals")  # Omar owns finance
    assert "fiscal-year" in anyio.run(ask, "omar", "pending_approvals")
    assert "is live" in anyio.run(ask, "omar", "approve_knowledge", {"scope": FIN})
    assert "Month-end close" in anyio.run(ask, "maya", "recall", {"query": "close"})
    assert "Month-end close" not in anyio.run(ask, "li", "recall", {"query": "close"})
    anyio.run(ask, "maya", "remember", {"text": "Wants short replies."})
    assert store.mem(f"person:{MAYA}").load()["notes"][0]["text"] == "Wants short replies."


def test_chats_are_read_whole_and_only_what_the_person_said_counts(ls):
    from langchain_core.language_models.fake_chat_models import FakeListChatModel

    from knowledge_factory.reader import chunks, make_reader

    meta = {"thread_id": "t-h", "user": "maya"}
    ls.add_run("claude-code", {"messages": [{"role": "user", "content": "Summarise Q3"}]},
               {"messages": [{"role": "assistant", "content": "Q3 was up 4%."}]}, meta, minutes_ago=30)
    for i in range(3):
        ls.add_run("claude-code", {"messages": [{"role": "user", "content": "Stop hook feedback:\nrun the checks"}]},
                   {"messages": [{"role": "assistant", "content": "Done."}]}, meta, minutes_ago=29 - i)
    ls.add_run("claude-code", {"messages": [{"role": "user", "content": "Summarise Q3"}]},
               {"messages": [{"role": "assistant", "content": "x"}]}, {**meta, "imported": True}, minutes_ago=30)
    c = traces.recent_conversations(ls, ["claude-code"], 24, reader=reader)[0]
    assert c["followups"] == [] and not any("Stop hook" in ln for ln in c["lines"])

    found = '[{"turn": 1, "kind": "frustration", "wanted": "a yes or no first", "quote": "done or not?"}]'
    model = FakeListChatModel(responses=[found, "[]", "[]"])
    read = make_reader(model)
    turns = [("user", "set it up"), ("agent", "Long summary " * 50), ("tool", "Bash: ls"), ("user", "done or not?")]
    assert read("t-9", turns)[0]["wanted"] == "a yes or no first"
    assert "agent called: Bash: ls" in chunks(turns, 0)[0][1] and "Long summary " * 50 in chunks(turns, 0)[0][1]

    # raven-1 screens first: a clean chat costs the reader nothing
    from knowledge_factory import raven
    def ravens(answers):
        reply = type("R", (), {"raise_for_status": lambda s: None, "json": lambda s: {"answers": answers}})()
        return raven.screen("key", client=type("C", (), {"post": lambda s, *a, **k: reply})())
    assert make_reader(FakeListChatModel(responses=[]), screen=ravens({"correction": {"type": "noul", "noul": 0.02}}))("t-10", turns) == []
    hit = {"type": "noul", "noul": 0.9, "evidence": [{"text": "done or not?", "sources": [{"message": 3}]}]}
    assert ravens({"frustration": hit})(turns, 0) == {1}

    case = replay.cases_from([{"thread": "t", "person": MAYA, "signals": ["correction"], "folder": "/w",
                               "request": "Explain it", "followups": ["Show the code", "No, file and line"],
                               "lines": [f"{MAYA}: Explain it", "agent: It plans.", f"{MAYA}: Show the code",
                                         "agent: In prompts.", f"{MAYA}: No, file and line"],
                               "moments": [{"turn": 2, "kind": "correction", "wanted": "file and line"}]}])[0]
    assert case.request.startswith("Earlier in this conversation:") and case.problem == "No, file and line"


def test_it_runs_on_a_claude_plan_and_stops_cleanly_at_a_usage_limit(monkeypatch, tmp_path, capsys):
    from knowledge_factory import cli

    seen = {}

    def claude(prompt, **kw):
        seen.update(kw, prompt=prompt)
        return {"result": "done", "usage": {"input_tokens": 4, "output_tokens": 1}}

    monkeypatch.setattr(subscription, "claude", claude)
    counted = []
    assert replay.agent_target("claude-code", "sonnet", counted.append)("FY is Jul-Jun.", "FY2024 revenue?", str(tmp_path)) == "done"
    assert "Read,Grep,Glob" in seen["extra"] and str(tmp_path) in seen["extra"] and counted == [5]

    monkeypatch.undo()  # back to the real claude(), with a usage limit coming back from the CLI
    limit = subprocess.CompletedProcess([], 1, stdout='{"is_error": true, "result": "You\'ve hit your limit"}', stderr="")
    monkeypatch.setattr(subscription.subprocess, "run", lambda *a, **k: limit)
    with pytest.raises(subscription.SubscriptionError):
        subscription.claude("hi")
    monkeypatch.setattr(cli, "parser", lambda: type("P", (), {"parse_args": lambda self, a: type(
        "A", (), {"fn": staticmethod(lambda a: subscription.claude("hi"))})()})())
    assert cli.main([]) == 2 and "Nothing was shipped" in capsys.readouterr().err


def test_setup_connects_every_agent_and_keeps_the_config_valid(monkeypatch, tmp_path):
    import tomllib

    from knowledge_factory import setup as s

    before = 'hub_prefix = "acme"\n\n[connectors.openwiki]\nkind = "openwiki"\n\n[env]\nKF_PERSON = "old"\n'
    data = tomllib.loads(s.set_env(before, {"KF_PERSON": "maya@acme.com"}))
    assert data["env"]["KF_PERSON"] == "maya@acme.com" and data["connectors"]["openwiki"]["kind"] == "openwiki"
    monkeypatch.setattr(s, "HOME", tmp_path / "kf")
    monkeypatch.setattr(s.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(s.shutil, "which", lambda name: f"/bin/{name}")
    log = s.setup("maya@acme.com", "k", dry=True)
    assert any("claude mcp add -s user knowledge-factory" in ln for ln in log)
    assert any("codex mcp add knowledge-factory" in ln for ln in log) and any("opencode.json" in ln for ln in log)
    assert not any(tmp_path.iterdir()) and log[-1] == "Dry run: nothing was changed."
    assert not any(ln.startswith("wrote ") for ln in log)
    assert any("model claude-code" in ln for ln in log)


def test_the_flag_server_speaks_mcp_over_stdio():
    import anyio
    from mcp import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client

    async def go():
        params = StdioServerParameters(command=sys.executable, args=["-m", "knowledge_factory.cli", "flag-server"])
        async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
            await session.initialize()
            return [t.name for t in (await session.list_tools()).tools]

    assert {"flag_knowledge", "recall", "remember", "share_knowledge", "approve_knowledge"} <= set(anyio.run(go))
    assert sync({}, "claude", __import__("pathlib").Path(__import__("tempfile").mkdtemp()))["skills"] == []



def test_a_curator_stuck_on_a_refused_write_is_stopped_and_the_night_still_finishes(ls, monkeypatch):
    from knowledge_factory.loop import run

    chat(ls, MAYA, "t-1")
    bad = {"path": f"{FIN}/skills/x/SKILL.md", "content": "## no header\n", "reason": "r", "evidence": ["t-1"]}
    calls = [AIMessage("", tool_calls=[{"name": "write_knowledge", "id": f"w{i}", "args": bad}]) for i in range(200)]
    model = curator().__class__(messages=iter([AIMessage("", tool_calls=[{"name": "review_signals", "args": {}, "id": "1"}]), *calls]))
    monkeypatch.setenv("KF_APPROVAL", "person")
    rep = run(model, ORG, Store("acme", ls), client=ls, answer=knows, judge=lambda *a: 1.0, reader=reader)
    assert "step limit" in rep.reply
    assert rep.clusters[-1]["conversations"] == ["t-1"] and rep.clusters[-1]["became"] == "dropped"
    t = tools(ls)
    t["review_signals"].invoke({})
    assert [write(t, bad["path"], bad["content"], ["t-1"])[:10] for _ in range(4)][-1] == "Refused 3 "

    for i in range(2, 26):  # a big night: every page says where it is, and none of 25 chats is skipped
        chat(ls, MAYA, f"t-{i}", followup="No, " + "our FY runs July to June. " * 40)
    t = tools(ls)
    pages = [t["review_signals"].invoke({})]
    while "next]" in pages[-1].splitlines()[0]:
        pages.append(t["review_signals"].invoke({"page": len(pages) + 1}))
    assert len(pages) > 1 and all(f"## t-{i} (" in "".join(pages) for i in range(1, 26))
    said = t["report_clusters"].invoke({"clusters": [{"cluster": "FY", "conversations": ["t-1"], "became": "dropped"}]})
    assert "24 conversations with signals are in none" in said and "t-25" in said


def test_import_can_resume_after_a_langsmith_limit(monkeypatch, tmp_path, capsys):
    import json
    import os
    from datetime import UTC, datetime
    from types import SimpleNamespace

    import langsmith
    from langsmith.utils import LangSmithRateLimitError

    from knowledge_factory import cli, importer

    now = datetime(2026, 1, 4, tzinfo=UTC).timestamp()
    monkeypatch.setattr(importer, "time", SimpleNamespace(time=lambda: now))
    monkeypatch.setattr(importer, "ROOT", tmp_path)
    project = tmp_path / "demo"
    project.mkdir()
    for modified_day, turns in [(1, [(3, "one")]), (2, [(3, "two"), (2, "three")])]:
        path = project / f"part-{modified_day}.jsonl"
        path.write_text("".join(
            json.dumps({"type": "user", "sessionId": "demo", "timestamp": f"2026-01-{day:02d}T10:00:00Z",
                        "message": {"content": text}}) + "\n" for day, text in turns
        ))
        modified = datetime(2026, 1, modified_day, tzinfo=UTC).timestamp()
        os.utime(path, (modified, modified))
    stored = {}
    limited = True

    class Client:
        tracing_sample_rate = None

        def __init__(self, *, auto_batch_tracing):
            assert not auto_batch_tracing

        def create_run(self, *, id, inputs, **kwargs):
            if limited and len(stored) == 1:
                raise LangSmithRateLimitError("Hourly event limit exceeded")
            stored[id] = inputs["messages"][0]["content"]

    monkeypatch.setattr(langsmith, "Client", Client)
    command = ["import", "claude", "--person", "demo", "--send", "--days"]
    assert cli.main([*command, "3"]) == 1
    line, = capsys.readouterr().err.splitlines()
    assert "Sent 1 of 3" in line and "Hourly event limit exceeded" in line
    assert "2026-01-02" in line and "--days" in line and "2026-01-01" in line
    assert list(stored.values()) == ["one"]

    limited = False
    now += 7 * 86400
    assert cli.main([*command, "10"]) == 0
    assert "sent 3 traces" in capsys.readouterr().out
    assert list(stored.values()) == ["one", "two", "three"]
