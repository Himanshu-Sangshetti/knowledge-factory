"""The factory's tools for working agents, as an MCP server any agent can use: flag knowledge,
recall and remember, see and share knowledge, approve changes, pull the latest into a folder.
"""

from __future__ import annotations

import os
from pathlib import Path

from mcp.server.mcpserver import MCPServer

from . import people
from .config import settings
from .flags import DESCRIPTION, record_flag


def build(client=None) -> MCPServer:
    server = MCPServer(
        "knowledge-factory",
        instructions="Call flag_knowledge when the team knowledge in your instructions is missing, "
                     "wrong or unclear, or a person corrects you. Use recall for facts and preferences, "
                     "and remember to save one the person states.",
    )

    @server.tool(name="flag_knowledge", description=DESCRIPTION)
    def flag_knowledge(topic: str, problem: str, suggestion: str = "") -> str:
        from langsmith import Client

        return record_flag(client or Client(), settings().flags_project, topic, problem, suggestion,
                           agent=os.environ.get("KF_AGENT_NAME", "mcp"),
                           person=os.environ.get("KF_PERSON", os.environ.get("USER", "")))

    def me() -> tuple:
        from .config import load_org
        from .hub import Store
        from .traces import pseudonym

        org = load_org()
        who = pseudonym(os.environ.get("KF_PERSON", os.environ.get("USER", "")))
        return org, Store(org.hub_prefix, client), who

    @server.tool(name="recall", description=RECALL)
    def recall(query: str) -> str:
        from .memory import lines, render

        org, store, who = me()
        found = [x for scope in people.my_scopes(org, who, people.agent_kind(), Path.cwd()) for x in lines(scope, store.mem(scope).load())]
        return render(found[-RECALL_MAX:])

    @server.tool(name="remember", description=REMEMBER)
    def remember(text: str) -> str:
        _, store, who = me()
        nid = store.mem(f"person:{who}").note(text, by=os.environ.get("KF_AGENT_NAME", "agent"))
        return "Noted. It joins your memory tonight." if nid.startswith("n-") else "Already noted."

    @server.tool(name="what_you_know", description="What the knowledge factory holds for this person: "
                 "workflows, domain topics, goals and memory, by scope (company, teams, this project, them, this agent).")
    def what_you_know() -> str:
        org, store, who = me()
        return people.what_you_know(org, store, who, people.agent_kind(), Path.cwd())

    @server.tool(name="share_knowledge", description="Share one of the person's workflows or domain topics, "
                 "by name, with another person (person:<email>), a team they are in (team:<name>), or the "
                 "whole company (org). Their own local skills can be shared too. It goes live when an "
                 "approver of that scope approves it.")
    def share_knowledge(name: str, to: str) -> str:
        org, store, who = me()
        return people.share(org, store, who, name, to, people.agent_kind())

    @server.tool(name="pending_approvals", description="Changes waiting for this person's approval: "
                 "proven changes from the curator and things others shared, per scope.")
    def pending_approvals() -> str:
        org, store, who = me()
        return people.pending(org, store, who)

    @server.tool(name="approve_knowledge", description="Approve everything waiting in one scope "
                 "(for example person:me, team:finance or org), making it live for its readers. Show the "
                 "person pending_approvals first and approve only when they say so.")
    def approve_knowledge(scope: str) -> str:
        org, store, who = me()
        if scope.strip() in ("person:me", "me"):
            scope = f"person:{who}"
        return people.approve(org, store, who, scope)

    @server.tool(name="approve_test", description="Say yes to running a costly test of a new change "
                 "(shown by pending_approvals with its token cost). Only when the person agrees to the cost.")
    def approve_test(scope: str) -> str:
        org, store, who = me()
        if scope.strip() in ("person:me", "me"):
            scope = f"person:{who}"
        return people.approve_test(org, store, who, scope)

    @server.tool(name="pull_knowledge", description="Write the person's latest live knowledge into this "
                 "folder's agent files (CLAUDE.md or AGENTS.md and the skills folder).")
    def pull_knowledge() -> str:
        org, store, who = me()
        return people.pull_here(org, store, who, people.agent_kind(), Path.cwd())

    return server


RECALL = ("Look up remembered facts and preferences about this person and their work (company, team "
          "and personal). Use it before you answer when how the person likes things done, or a fact "
          "about them or the work, could change your answer.")
REMEMBER = ("Note one fact, preference or past event the person states about themselves or their work, in "
            "one short sentence you write (for example 'Wants a yes or no first, then two plain sentences'). "
            "It joins their memory tonight. Only their own memory is written; shared knowledge goes "
            "through the curator.")
RECALL_MAX = 80


def main() -> None:
    build().run()  # stdio by default


if __name__ == "__main__":
    main()
