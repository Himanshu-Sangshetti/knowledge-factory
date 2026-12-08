# Knowledge Factory

Your agents keep making the same mistakes because nothing they learn from you sticks. A knowledge factory reads the moments they fell short, turns them into tested workflows, domain knowledge and memory, and gives them back to the right people's agents. Built on LangChain: LangSmith, Context Hub, Deep Agents and LangMem.

## Set it up

Paste this into Claude Code, Codex, OpenCode or any coding agent:

```
Set up the knowledge factory for me. Clone https://github.com/Himanshu-Sangshetti/knowledge-factory and follow SETUP.md in it.
```

Your agent does the rest. It asks you for two things: your email and a LangSmith API key (the free plan works).

![How the knowledge factory works](docs/architecture.svg)

## How it works

1. **Catch.** Every chat is traced to LangSmith. A reader agent notes each moment your agent fell short: a correction, frustration, the same ask twice.
2. **Curate.** Each night a curator agent groups those moments across chats, works out why they happened, and writes the fix: a workflow, domain knowledge, a rule for every task, or a memory.
3. **Prove.** It replays your past moments with the old and the new knowledge, and keeps a change only if it helps.
4. **Approve.** You approve changes to your own knowledge; a team's owners approve the team's.
5. **Share.** Approved knowledge loads into each person's agent. Nobody sees knowledge built from chats they could not see.

## Use it

You use it by asking your agent:

| Ask your agent | What happens |
|---|---|
| "What does the knowledge factory know about me?" | your workflows, domains, rules and memory |
| "What is waiting for my approval?" | changes ready for your yes |
| "Approve it" | it goes live for everyone who should have it |
| "Share my article workflow with team:finance" | the team gets it once their approver says yes |
| "Remember that I want a yes or no first" | saved to your memory |

## Learn more

- [How it works](docs/how-it-works.md): knowledge vs memory, each step, who sees what, the LangChain products used.
- [Reference](docs/reference.md): manual setup, the company file, models and cost, settings, tests, layout, limits.
- [Contributing](CONTRIBUTING.md) · [MIT License](LICENSE)
