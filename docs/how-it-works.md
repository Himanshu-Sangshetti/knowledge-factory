# How it works

A company runs on knowledge of how its work gets done. Its people already teach their agents that knowledge, one correction at a time, and it is lost when the chat ends. The knowledge factory keeps it.

## Three words

- **Data:** what agents produce. Chats, tool calls, the docs and tools they reach.
- **Memory:** what is true about people and past work. Preferences, facts, past sessions. Recalled during a chat.
- **Knowledge:** how the work gets done. Workflows, domain knowledge, standard work. Built at night, proven before it ships.

## The loop

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="overview-dark.svg">
  <img src="overview-light.svg" alt="The loop: catch, curate, prove, approve, share." width="100%">
</picture>

Each step follows an idea from the Toyota Production System.

1. **Catch (Andon).** LangChain's tracing plugins send every chat to LangSmith. A reader agent reads each chat once, in full, and notes where the agent fell short.
2. **Curate (Kaizen).** A Deep Agent groups those moments across people, asks why, and writes the fix.
3. **Prove (Jidoka).** It replays past moments with the old and the new knowledge, as LangSmith experiments. Better: waits for approval. Worse: rolled back. Unclear: goes to a person.
4. **Approve.** The owner of that knowledge says yes. This is where the human sits.
5. **Share (Yokoten).** Approved knowledge loads into each person's agent: rules and preferences into `CLAUDE.md` or `AGENTS.md`, workflows and domains as skills.

Memory has its own loop. Agents drop notes during the day. Each night, LangMem's memory manager folds them in: it merges, updates and deletes, and never drops more than half of a level at once.

## The curator

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="curator-dark.svg">
  <img src="curator-light.svg" alt="Inside the curator: cluster, diagnose, write, account." width="100%">
</picture>

- **Workflow:** one kind of work, as steps with expected results.
- **Domain knowledge:** one area of work (revenue, DevOps, client content): its terms, rules and company facts. A single fact is never a domain.
- **Standard work:** a few rules every task follows. Always loaded.
- **Memory:** a profile of preferences, facts, past sessions.

Rules in code, so a weak model writes less, never something unsafe:

- every write cites evidence the curator was shown
- a scope never holds what its readers could not already see
- shared knowledge needs two kinds of support: people, a flag, a source, a checked fact
- each scope has limits on workflows, domains and rules

## Who sees what

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="access-dark.svg">
  <img src="access-light.svg" alt="Company, teams, people and their agents." width="100%">
</picture>

Levels: the company, each team, each person, each agent. An agent reads the company, its person's teams, its person and itself. People share by asking their agent; it goes live when that level's approver says yes.

## Why it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="brain-dark.svg">
  <img src="brain-light.svg" alt="How a brain builds knowledge, and the part of the factory that does the same." width="100%">
</picture>

Sources: [McClelland, McNaughton and O'Reilly, 1995](https://stanford.edu/~jlmcc/papers/McCMcNaughtonOReilly95.pdf) on the two memory systems and replay; [Schultz, Dayan and Montague, 1997](https://pubmed.ncbi.nlm.nih.gov/9054347/) on dopamine and surprise.

## Built on LangChain

| Step | Product |
|---|---|
| Catch | [LangSmith tracing plugins](https://docs.langchain.com/langsmith/trace-claude-code) for Claude Code, Codex, OpenCode |
| Curate | [Deep Agents](https://github.com/langchain-ai/deepagents) with skills, MCP connectors, [OpenWiki](https://github.com/langchain-ai/openwiki) |
| Store | [Context Hub](https://docs.langchain.com/langsmith/context-hub), one versioned repo per level |
| Prove | LangSmith datasets and experiments |
| Memory | [LangMem](https://github.com/langchain-ai/langmem) |
| Nightly | [Managed Deep Agents](https://docs.langchain.com/langsmith/managed-deep-agents), or any scheduler |
