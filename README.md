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
Set up the knowledge factory for me. Clone https://github.com/Himanshu-Sangshetti/knowledge-factory and follow SETUP.md in it.
```

Your agent does the rest. It asks you for two things: your work email and a LangSmith API key (the free plan works).

## Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/architecture-dark.png">
  <img src="docs/img/architecture-light.png" alt="The architecture. During the day, people work with their agents, which are traced to LangSmith. Every night the factory catches where agents fell short, curates a fix with a Deep Agent, proves it with LangSmith experiments, and keeps or waits. Knowledge lives in Context Hub and memory per tier. The owner approves, and each agent loads its tiers." width="100%">
</picture>

## What it learns

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/curator-dark.png">
  <img src="docs/img/curator-light.png" alt="Inside the curator: it reads where agents fell short and where work lives, clusters, diagnoses, writes only what repeats, and turns each problem into a workflow, domain knowledge, standard work, memory, or drops it." width="100%">
</picture>

- **Workflow:** the steps of one kind of work, with your corrections built in.
- **Domain knowledge:** an area of work, its terms, rules and facts.
- **Standard work:** rules every task follows.
- **Memory:** how each person likes things done.

A change ships only after it is replayed on past mistakes and approved by its owner.

## Who sees what

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/access-dark.png">
  <img src="docs/img/access-light.png" alt="Four tiers: company, team, person, agent. Maya's Codex loads company, finance, Maya and itself, and nothing from sales or other people." width="100%">
</picture>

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

MIT licensed.
