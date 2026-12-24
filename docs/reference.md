# Reference

## Manual setup

Most people let their agent do this from [SETUP.md](../SETUP.md). By hand:

You need Python 3.12 or newer, a LangSmith account (the free plan works) and its API key.

```bash
git clone https://github.com/gyozahq/knowledge-factory && cd knowledge-factory
uv sync
uv run kf setup
```

`kf setup --nightly` also runs the factory every night on this machine (launchd on macOS, cron elsewhere); one machine per company needs it.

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
uv run kf import codex --days 14 --send   # past Codex sessions
```

## Run it hosted

Instead of a machine of your own, the curator can run nightly as a [Managed Deep Agent](https://docs.langchain.com/langsmith/managed-deep-agents) on LangChain's platform. It needs a LangSmith plan that includes Managed Deep Agents, and it has not been deployed by this project yet.

```bash
uv run python scripts/sync_factory.py && cd factory && uv run mda deploy
```

## Models and cost

`KF_MODEL` picks the curator's model. `claude-code`, `codex` or `cursor` (add `:<model>`, for example `claude-code:sonnet`) runs everything on that agent's plan with no API key; setup picks the one you have. Codex runs without your plugins. Cursor has no way to skip plugins, so a Cursor plugin that adds text to every reply will also add it to the factory's answers. Any LangChain model string works too, for example `anthropic:claude-sonnet-5-5` or `ollama:qwen3:8b`. `KF_READER_MODEL` and `KF_DREAM_MODEL` can pick cheaper models for those steps.

Inside a git repo, `kf sync` writes to files git never commits: `CLAUDE.local.md` or `AGENTS.override.md`, and lists them with the skills in the repo's local ignore file. A person's knowledge stays theirs.

`kf watch` is the daytime run. The Gyoza app runs it every 15 minutes while open. It learns from chats with new problems right away; with raven-1 on, chats without problems cost nothing to check. Lessons it writes stay untested until `kf run` tests them at night. After either run, every folder you synced gets the new knowledge.

A run never spends more than `KF_TOKEN_BUDGET`, or more than `KF_TOKEN_SHARE` of the tokens in the chats it learned from. Reading a chat in full costs the most, and it happens once per message. `kf run` prints the tokens for each step: reader, curator, replay, judge, dreaming.

## Settings

Any of these can go in the `[env]` table of `kf.toml`.

| Variable | Default | What it is |
|---|---|---|
| `KF_MODEL` | `ollama:qwen3:8b` | the curator's model |
| `KF_READER_MODEL`, `KF_DREAM_MODEL` | `KF_MODEL` | models for reading chats and for dreaming |
| `OPENROUTER_API_KEY` | none | raven-1 (LangChain's trajectory model) screens each chat first, so the reader reads only the parts that show a problem. `KF_RAVEN=off` turns it off |
| `KF_CHAT_SOURCE` | `auto` | where chats are read from: `langsmith`, `local` (this machine's Claude Code and Codex files), or `auto` (LangSmith while chats reach it, else the local files) |
| `KF_TRACE_PROJECTS` | `claude-code,codex,opencode` | LangSmith projects your agents trace to |
| `KF_REVIEW_HOURS` | `24` | how far back a run reads |
| `KF_APPROVAL` | `person` | `person`: proven changes wait for approval; `auto`: they ship |
| `KF_UNTESTED` | `0` | `1`: your own agents load your personal lessons as soon as they are written, marked untested. Team and company lessons still wait for their owners |
| `KF_WATCH_HOURS`, `KF_WATCH_BUDGET` | `24`, `150000` | how far back `kf watch` looks, and the most it spends |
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
  subscription.py           run on a Claude Code, Codex or Cursor plan
factory/                    the curator as a Managed Deep Agent, for running it hosted
scripts/sync_factory.py     copies the curator into factory/ before a deploy
docs/                       diagrams and the design standard
tests/                      end-to-end scenarios
```

## What it does not do yet

- The test cannot judge work that needs material the replayed agent cannot reach, like a brief in Drive or Notion. Those changes go to a person.
- With few past moments, the test cannot prove a gain, only refuse a clear loss.
- Memory facts that are sensitive, or that loosen a safety step, should wait for the person's OK before agents use them.
- Codex sends nothing until its hooks are trusted once.
