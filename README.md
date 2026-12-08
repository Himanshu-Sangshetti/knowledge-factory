# Knowledge Factory

Every company runs on knowledge of how work gets done. Agents keep getting smarter, but they still don't understand how you, your team or your company work.

The funny part is that the data they need is already there. It sits in every chat where someone corrected an agent, asked for the same thing twice, or gave up and did it themselves.

A knowledge factory turns those moments into knowledge your agents load the next time. This repo builds one on LangChain's own stack (LangSmith, Context Hub, Deep Agents, LangMem). It works with Claude Code, Codex, OpenCode and Deep Agents, and runs on a Claude subscription or on any model with an API key.

![The knowledge factory on LangChain](docs/architecture.svg)

In this README, we will break down:

- what counts as knowledge, and what counts as memory
- how the factory works, step by step
- who sees what
- how to set it up and use it
- how it is tested, and what it does not do yet

## Knowledge and memory are different things

- **Data:** is what your agents already produce. Chats, tool calls, traces, the docs and tools they reach.
- **Memory:** is what is true about people and past work. A person's standing preferences, durable facts, what happened in a past session. It is recalled during a conversation.
- **Knowledge:** is how the work gets done. Workflows, the domain they sit in, and the rules that hold for every task. It is built in the background and proven before anyone gets it.

![Knowledge and memory](docs/knowledge-and-memory.svg)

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

![Scopes](docs/scopes.svg)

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

## Set it up

You need Python 3.12 or newer, a LangSmith account (the free plan works) and its API key.

```bash
git clone https://github.com/Himanshu-Sangshetti/knowledge-factory && cd knowledge-factory
uv sync
uv run kf setup
```

`kf setup` asks for your work email (kept only as an anonymous label) and your LangSmith key. Then it connects every agent it finds on the machine:

- **Claude Code, Codex, OpenCode:** adds the factory's MCP server and turns on LangChain's tracing plugin.
- **T3 Code:** runs on these agents, so it is covered too.
- **Codex:** asks you once to trust its hooks with `/hooks`.

If you sign in at a regional LangSmith address, pass it: `kf setup --endpoint https://apac.api.smith.langchain.com`.

To join a company, add `--company <prefix>` with the prefix from whoever runs the factory. Who is in which team lives in one file, `~/.knowledge-factory/kf.toml`:

```toml
hub_prefix = "acme"

[people]                        # people and the teams they belong to
"maya@acme.com" = ["finance"]
"li@acme.com" = ["sales"]

[owners]                        # who approves a team's changes (default: any member)
"team:finance" = ["maya@acme.com"]

[agents]                        # shared agents and the scope that owns them
support-bot = "team:support"

[connectors.notion]             # any MCP server the curator may read
url = "https://mcp.notion.com/mcp"
auth_env = "NOTION_TOKEN"
tools = ["search", "fetch"]     # only these read-only tools are loaded
access = "org"                  # who may see what it returns
```

To learn from work you have already done, import past Claude Code sessions. It shows what it would send first, and removes keys, tokens and email addresses.

```bash
uv run kf import claude --days 14          # shows counts and samples, sends nothing
uv run kf import claude --days 14 --send
```

## Use it

After setup, you work with the factory by asking your agent:

| Ask your agent | What happens |
|---|---|
| "What does the knowledge factory know about me?" | lists your workflows, domains, standard work and memory, by scope |
| "Share my client-article workflow with team:finance" | proposes it there; a team approver makes it live |
| "What is waiting for my approval?" | proven changes, untested ones, costly tests, things others shared |
| "Approve it" / "Yes, run the test" | makes a change live, or lets a costly test run tonight |
| "Remember that I want a yes or no first" | adds a note to your memory |
| "Pull the latest knowledge here" | writes your live knowledge into this folder |

The factory itself runs once a night:

```bash
uv run kf run     # catch, curate, prove, keep or wait, dream; prints what changed and the tokens by step
```

Schedule it with cron or launchd, or deploy the curator as a Managed Deep Agent:

```bash
uv run python scripts/sync_factory.py && cd factory && uv run mda deploy
```

## Models and cost

`KF_MODEL` picks the curator's model. `claude-code` (or `claude-code:sonnet`) runs everything on a Claude subscription with no API key. Any LangChain model string works too, for example `anthropic:claude-sonnet-5-5` or `ollama:qwen3:8b`. `KF_READER_MODEL` and `KF_DREAM_MODEL` can pick cheaper models for those steps.

A run never spends more than `KF_TOKEN_BUDGET`, or more than `KF_TOKEN_SHARE` of the tokens in the chats it learned from. Reading a chat in full costs the most, and it happens once per message. `kf run` prints the tokens for each step: reader, curator, replay, judge, dreaming.

## Settings

Any of these can go in the `[env]` table of `kf.toml`.

| Variable | Default | What it is |
|---|---|---|
| `KF_MODEL` | `ollama:qwen3:8b` | the curator's model |
| `KF_READER_MODEL`, `KF_DREAM_MODEL` | `KF_MODEL` | models for reading chats and for dreaming |
| `KF_TRACE_PROJECTS` | `claude-code,codex,opencode` | LangSmith projects your agents trace to |
| `KF_REVIEW_HOURS` | `24` | how far back a run reads |
| `KF_APPROVAL` | `person` | `person`: proven changes wait for approval; `auto`: they ship |
| `KF_REPLAY_CASES`, `KF_REPLAY_RUNS` | `5`, `3` | past moments per test, runs per moment |
| `KF_REPLAY_ASK_OVER` | `300000` | a test estimated above this many tokens waits for a yes |
| `KF_TOKEN_BUDGET`, `KF_TOKEN_SHARE` | `200000`, `0.5` | most tokens a run may spend, absolute and as a share of the chats read |
| `KF_MAX_WORKFLOWS`, `KF_MAX_DOMAINS`, `KF_MAX_RULES` | `8`, `6`, `10` | limits per scope |
| `KF_MEMORY_MAX` | `60` | facts and past sessions kept per level |
| `KF_PERSON` | set by `kf setup` | who you are |
| `KF_CONFIG` | `~/.knowledge-factory/kf.toml` | the company file |
| `LANGSMITH_API_KEY`, `LANGSMITH_ENDPOINT` | set by `kf setup` | your LangSmith key and address |

## Testing

The tests are nine end-to-end scenarios, not a pile of unit tests. Each one walks a real flow through the real code, with only LangSmith and the model replaced by stand-ins. For example: a team's correction becomes a tested workflow that only that team loads; private chats never reach people who could not see them; people share and approve by asking their agent over MCP.

```bash
uv run pytest
```

To check a real setup end to end, run `uv run kf run` on your own traces and read its report.

## Project layout

```
src/knowledge_factory/
  traces.py, reader.py      catch: read chats from LangSmith, note where agents fell short
  curator.py, prompts/      curate: the Deep Agent, its tools, prompt and skills
  checks.py                 the rules every write must pass
  replay.py, loop.py        prove, keep or roll back; kf run
  hub.py, memory.py         knowledge in Context Hub; memory and dreaming
  sync.py, people.py        share into agent files; share and approve between people
  mcp_server.py, setup.py   the agents' tools; kf setup
  subscription.py           run on a Claude subscription
factory/                    the curator as a Managed Deep Agent
bench/                      a pretend company for benchmarking the factory
docs/                       diagrams and the design standard
tests/                      end-to-end scenarios
```

## What it does not do yet

- The test cannot judge work that needs material the replayed agent cannot reach, like a brief in Drive or Notion. Those changes go to a person.
- With few past moments, the test cannot prove a gain, only refuse a clear loss.
- Memory facts that are sensitive, or that loosen a safety step, should wait for the person's OK before agents use them.
- Codex sends nothing until its hooks are trusted once.

## Contributing

Issues and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
