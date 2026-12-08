# How it works

A company runs on knowledge of how its work gets done. Its people already teach their agents that knowledge, one correction at a time, and it is lost when the chat ends. The knowledge factory keeps it.

## Three words

- **Data:** what agents produce. Chats, tool calls, the docs and tools they reach.
- **Memory:** what is true about people and past work. Preferences, facts, past sessions. Recalled during a chat.
- **Knowledge:** how the work gets done. Workflows, domain knowledge, standard work. Built at night, proven before it ships.

## The architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="img/architecture-dark.png">
  <img src="img/architecture-light.png" alt="The architecture. During the day, people work with their agents, which are traced to LangSmith. Every night the factory catches where agents fell short, curates a fix with a Deep Agent, proves it with LangSmith experiments, and keeps or waits. Knowledge lives in Context Hub and memory per tier. The owner approves, and each agent loads its tiers." width="100%">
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
  <source media="(prefers-color-scheme: dark)" srcset="img/curator-dark.png">
  <img src="img/curator-light.png" alt="Inside the curator: it reads where agents fell short and where work lives, clusters, diagnoses, writes only what repeats, and turns each problem into a workflow, domain knowledge, standard work, memory, or drops it." width="100%">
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
  <source media="(prefers-color-scheme: dark)" srcset="img/access-dark.png">
  <img src="img/access-light.png" alt="Four tiers: company, team, person, agent. Maya's Codex loads company, finance, Maya and itself, and nothing from sales or other people." width="100%">
</picture>

Tiers: the company, each team, each person, each agent. An agent reads the company, its person's teams, its person and itself. People share by asking their agent; it goes live when that level's approver says yes.

## Why it works

<img src="img/why-brain.png" alt="Why it works: it learns the way a brain does. A dithered drawing of a human brain." width="100%">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="img/brain-dark.png">
  <img src="img/brain-light.png" alt="In the brain and in the factory: two memory systems and two loops; replay during sleep and the nightly run; dopamine surprise and moments; schemas and domain knowledge; practice and workflows." width="100%">
</picture>

1. **Two memory systems:** the hippocampus stores each episode fast; the neocortex learns slowly from many. Here: memory by day, knowledge at night.
2. **Replay during sleep:** the day's episodes are replayed and consolidated. Here: the nightly run, dreaming and replay tests.
3. **Dopamine signals surprise:** neurons fire when an outcome differs from what was expected. Here: the moments an agent got it wrong are the only signal worth learning from.
4. **Schemas:** new facts that fit what you already know are learned faster. Here: facts sit inside a domain.
5. **Practice becomes habit:** repeated steps turn automatic. Here: repeated work becomes a workflow.

Sources: [McClelland, McNaughton and O'Reilly, 1995](https://stanford.edu/~jlmcc/papers/McCMcNaughtonOReilly95.pdf) on the two memory systems and replay; [Schultz, Dayan and Montague, 1997](https://pubmed.ncbi.nlm.nih.gov/9054347/) on dopamine and surprise.

## Built on LangChain

| Step | Product |
|---|---|
| Catch | [LangSmith tracing plugins](https://docs.langchain.com/langsmith/trace-claude-code) for Claude Code, Codex, OpenCode |
| Curate | [Deep Agents](https://github.com/langchain-ai/deepagents) with skills, MCP connectors, [OpenWiki](https://github.com/langchain-ai/openwiki) |
| Store | [Context Hub](https://docs.langchain.com/langsmith/context-hub), one versioned repo per level |
| Prove | LangSmith datasets and experiments |
| Memory | [LangMem](https://github.com/langchain-ai/langmem) |
| Nightly | `kf run` on your machine (`kf setup --nightly`), or hosted as a [Managed Deep Agent](https://docs.langchain.com/langsmith/managed-deep-agents) |
