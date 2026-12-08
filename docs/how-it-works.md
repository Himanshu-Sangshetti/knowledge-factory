# How it works

## Knowledge and memory are different things

- **Data:** is what your agents already produce. Chats, tool calls, traces, the docs and tools they reach.
- **Memory:** is what is true about people and past work. A person's standing preferences, durable facts, what happened in a past session. It is recalled during a conversation.
- **Knowledge:** is how the work gets done. Workflows, the domain they sit in, and the rules that hold for every task. It is built in the background and proven before anyone gets it.

![Knowledge and memory](knowledge-and-memory.svg)

Knowledge comes in three kinds:

- **Workflow:** is one kind of work written down as steps, in order, each with its expected result. The code a step runs can sit next to it.
- **Domain:** is one area of work the company operates in (revenue, DevOps, client content). It holds the area's terms, its rules, and the facts specific to this company. A single fact is never a domain; it sits inside one.
- **Standard work:** is a short list of rules that hold for every task in a scope, like "verify a claim before stating it". Agents always load it.

Memory comes in three parts: a **profile** of standing preferences that is rewritten in place, **facts**, and **past sessions**.

## How it works

The factory runs as five steps, each named after the Toyota Production System idea it follows.

### 1. Catch (Andon)

Your agents trace every chat to LangSmith through LangChain's own tracing plugins. A reader agent then reads each chat in full and notes the moments where the agent fell short: a correction, frustration, the same ask again, a stated preference, a routine done by hand. Agents can also flag their own knowledge with the `flag_knowledge` tool.

Each chat is read once. Later runs read only new messages.

### 2. Curate (Kaizen)

The curator is a Deep Agent. It works the way a good manager reviews a week of work:

1. **Gather** the moments from every chat.
2. **Cluster** them by the underlying failure across chats, not chat by chat.
3. **Diagnose** each cluster. A broken step becomes a workflow step. A misunderstood field becomes domain knowledge. A failure across many kinds of work becomes standard work. A preference becomes memory. A tool glitch is dropped.
4. **Write** only what repeats: two or more chats, or three or more moments. A single correction becomes a memory note.
5. **Account** for every cluster, so nothing is silently skipped.

It reads the places where work really happens through connectors (any MCP server, and OpenWiki). Every write goes through rules in code, so a weak model can write less, never something unsafe:

- every write cites evidence the curator was actually shown
- a scope never holds anything its readers could not already see
- shared knowledge needs two kinds of support (people, a flag, a source, a checked fact)
- each scope has limits on workflows, domains and rules, so it stays small

### 3. Prove (Jidoka)

Before a change ships, the factory replays past moments: the conversation up to the moment, answered once with the old knowledge and once with the new. A judge asks whether the person would still have had to step in. These run as a LangSmith dataset and two experiments, so you can compare them side by side.

- A change that clearly helps waits in `staging`.
- A change that makes things worse is rolled back.
- A change the test cannot judge goes to a person, never to the bin.
- A test that would cost more than a set number of tokens waits for a yes first.

### 4. Approve

The owner of a scope approves what waits there: a person for their own, a team's listed owners for the team. This is where the human sits.

### 5. Share (Yokoten)

Approved knowledge lands where each agent already looks. Standard work, goals and standing preferences go into a marked block of `CLAUDE.md` or `AGENTS.md`. Workflows and domains go in as skills, which the agent opens only when its work matches. A person's own text and skills are never touched.

Memory follows its own loop. Agents and the curator drop notes during the day. Each night, dreaming hands the notes and the current memory to LangMem's memory manager, which merges duplicates, updates what changed and deletes what is contradicted. It never drops more than half of a level in one night.

## Who sees what

![Scopes](scopes.svg)

Knowledge and memory live in levels called scopes: the company (`org`), each team, each person, and each agent. A person's agent reads the company, its person's teams, its person, and itself. Nothing else.

The rule that keeps one person's context out of another's is simple: a scope can only hold what every reader of that scope could already see. A private chat can show that a team has a problem, but the team's knowledge has to rest on something the whole team can see.

People share by asking their agent. A workflow can go to another person, a team they belong to, or the whole company. It goes live when an approver of that scope says yes.

## Built on LangChain

| Step | LangChain product |
|---|---|
| Catch | [LangSmith tracing plugins](https://docs.langchain.com/langsmith/trace-claude-code) for Claude Code, Codex and OpenCode; LangSmith traces and feedback |
| Curate | [Deep Agents](https://github.com/langchain-ai/deepagents) with skills; MCP connectors; [OpenWiki](https://github.com/langchain-ai/openwiki) |
| Store | [Context Hub](https://docs.langchain.com/langsmith/context-hub): one versioned repo per scope, with `staging` and `production` tags |
| Prove | LangSmith datasets and experiments |
| Memory | [LangMem](https://github.com/langchain-ai/langmem) memory manager for dreaming |
| Run nightly | [Managed Deep Agents](https://docs.langchain.com/langsmith/managed-deep-agents) with a schedule, or any scheduler on your machine |
