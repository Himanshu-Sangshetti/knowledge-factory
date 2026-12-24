<img src=".github/assets/hero.png" alt="Knowledge Factory: peach koi in a dithered charcoal pond. Your company's agents learn from every correction." width="100%">

<h3 align="center">Your company's agents learn from every correction.</h3>

<p align="center">
  A knowledge factory finds where your team's agents fell short, turns it into tested workflows,<br>
  domain knowledge and memory, and gives each person's agent only what they may see.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/built_on-LangChain-e08a68?labelColor=3b3835" alt="Built on LangChain">
  <img src="https://img.shields.io/badge/works_with-Claude_Code_·_Codex_·_OpenCode-8e8983?labelColor=3b3835" alt="Works with Claude Code, Codex and OpenCode">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-8e8983?labelColor=3b3835" alt="MIT license"></a>
</p>

<p align="center">
  <a href="#set-it-up"><b>Set it up</b></a> ·
  <a href="docs/how-it-works.md"><b>How it works</b></a> ·
  <a href="docs/reference.md"><b>Reference</b></a> ·
  <a href="CONTRIBUTING.md"><b>Contributing</b></a>
</p>

## Set it up

Paste this into Claude Code, Codex or OpenCode:

```
Set up the knowledge factory for me. Clone https://github.com/gyozahq/knowledge-factory and follow SETUP.md in it.
```

Your agent does the rest. It asks you for two things: your work email and a LangSmith API key (the free plan works).

## Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/architecture-dark.png">
  <img src="docs/img/architecture-light.png" alt="The architecture. During the day, people work with their agents, which are traced to LangSmith. Every night the factory catches where agents fell short, curates a fix with a Deep Agent, proves it with LangSmith experiments, and keeps or waits. Knowledge lives in Context Hub and memory per tier. The owner approves, and each agent loads its tiers." width="100%">
</picture>

It runs in two loops.

**During the day,** you work with your agents as usual. Every chat is traced to LangSmith, and your agent can flag knowledge that is off or recall what it knows about you. With same-day learning on, your own lessons reach your agents within 15 minutes, marked untested until the night tests them.

**Every night,** the factory learns from the day:

1. **Catch:** a reader agent goes through each chat and notes where you had to correct the agent, got frustrated, or asked twice.
2. **Curate:** a Deep Agent groups the same mistake across people, asks why, and writes the fix.
3. **Prove:** the fix is replayed on those past mistakes, with and without it.
4. **Keep or wait:** better waits for approval, worse is rolled back, unclear goes to you.
5. **Approve and share:** the owner says yes, and it loads into everyone's agent who should have it.

Memory has its own night shift: the day's notes are folded in, merged and pruned.

## What it learns

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/curator-dark.png">
  <img src="docs/img/curator-light.png" alt="Inside the curator: it reads where agents fell short and where work lives, clusters, diagnoses, writes only what repeats, and turns each problem into a workflow, domain knowledge, standard work, memory, or drops it." width="100%">
</picture>

The curator asks one question of every mistake: what kind of problem is this?

- **Workflow:** a step was missing in one kind of work. The steps get written down, with your corrections built in.
- **Domain:** the agent misread the field. The area's terms, rules and facts get written down.
- **Standard work:** the same failure shows up across many tasks. It becomes a rule every task follows.
- **Memory:** it is just how you like things done.
- **Dropped:** a tool glitch or a one-off.

Only what repeats gets written: two or more chats, or three or more moments.

## Who sees what

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/access-dark.png">
  <img src="docs/img/access-light.png" alt="Four tiers: company, team, person, agent. Maya's Codex loads company, finance, Maya and itself, and nothing from sales or other people." width="100%">
</picture>

Knowledge sits in four tiers. Each agent loads only its own path, nothing else.

A private chat can point at a problem, but shared knowledge has to rest on something the whole team can see. So Maya's corrections never leak into Omar's agent.

## Use it

| Ask your agent | What happens |
|---|---|
| "What does the knowledge factory know about me?" | your workflows, domains, rules and memory |
| "What is waiting for my approval?" | changes ready for your yes |
| "Approve it" | it goes live for the right people |
| "Share my article workflow with team:finance" | the team gets it once their approver says yes |
| "Remember that I want a yes or no first" | saved to your memory |

## Learn more

- [How it works](docs/how-it-works.md): each step, and the LangChain products behind it.
- [Reference](docs/reference.md): manual setup, the company file, models, settings, tests.
- [Gyoza](https://github.com/gyozahq/gyoza): a small Mac app for your agents, traces and lessons, plus persistent agents that keep working on one goal.

MIT licensed.
