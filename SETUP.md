# Set up the knowledge factory (instructions for an AI agent)

You are setting up the knowledge factory on this person's machine. Do every step yourself. Ask the person only for what you cannot get: their email and their LangSmith API key. Keep your messages to them short.

## 1. Check what is installed

Run `python3 --version` (3.12 or newer is needed) and `uv --version`. If uv is missing, install it:
`curl -LsSf https://astral.sh/uv/install.sh | sh`. Note which of these agents exist: `claude`, `codex`, `opencode`.

## 2. Get the code

```bash
git clone https://github.com/Himanshu-Sangshetti/knowledge-factory ~/knowledge-factory
cd ~/knowledge-factory && uv sync
```

If `~/knowledge-factory` already exists, run `git pull && uv sync` there instead.

## 3. Ask the person for two things

Ask in one short message:

1. Their work email. It is stored only as an anonymous label.
2. A LangSmith API key: smith.langchain.com, then Settings, then API Keys, then Create API Key. The free plan works. If they sign in at a regional address (for example `apac.smith.langchain.com` or `eu.smith.langchain.com`), note it.

Also ask, in the same message: "Is your company already running a knowledge factory? If so, what is its company name (hub prefix)?" If not, they run their own and nothing else is needed.

Never print the key back, never write it into a file in a repo, and never put it in a URL.

## 4. Connect every agent

```bash
cd ~/knowledge-factory
LANGSMITH_API_KEY='<key>' uv run kf setup --email '<email>' --nightly \
  [--endpoint https://apac.api.smith.langchain.com] [--company <prefix>]
```

- Add `--endpoint` only for a regional address. The API address is the sign-in address with `api.` in front: `apac.smith.langchain.com` becomes `https://apac.api.smith.langchain.com`.
- Add `--company` only if they named one.
- Leave out `--nightly` if their company already runs the factory on another machine. Every person needs setup; only one machine needs the nightly run.

This adds the factory's MCP server and LangChain's tracing plugin to Claude Code, Codex and OpenCode, writes `~/.knowledge-factory/kf.toml`, and schedules `kf run` every night.

## 5. Check it worked

Run each of these. Every one must succeed before you report back.

```bash
uv run kf status                       # lists the person's scopes; "none" versions are fine on day one
claude mcp list | grep knowledge-factory    # if Claude Code is installed: shows Connected
codex mcp list | grep knowledge-factory     # if Codex is installed
```

Then tell the person:

- Setup is done. From now on their chats are traced, and each night the factory turns the moments their agents fell short into knowledge.
- If Codex is installed, they need to type `/hooks` in Codex once and trust the LangSmith hook. That is the one step you cannot do for them.
- To start from past work today: `uv run kf import claude --days 14 --send` (or `codex`), then `uv run kf run`.
- From now on they use it by asking their agent: "what does the knowledge factory know about me?", "share my <workflow> with team:<name>", "what is waiting for my approval?".

## If something fails

- `kf setup` printed "(failed: ...)" for one agent: run the printed command yourself and read its error. A missing agent is skipped, which is fine.
- `kf status` says the key was refused: the address is wrong. Retry step 4 with the right `--endpoint`.
- Stop and ask the person only when a step needs something you do not have.
