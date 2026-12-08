<img src=".github/assets/hero.png" alt="Knowledge factory: orange koi in a dithered pond. Your company's agents learn from every correction." width="100%">

<h3 align="center">Your company's agents learn from every correction.</h3>

<p align="center">
  A knowledge factory finds where your team's agents fell short, turns it into tested workflows,<br>
  domain knowledge and memory, and gives each person's agent only what they may see.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/built_on-LangChain-e4572e?labelColor=2b2621" alt="Built on LangChain">
  <img src="https://img.shields.io/badge/works_with-Claude_Code_·_Codex_·_OpenCode-8c8277?labelColor=2b2621" alt="Works with Claude Code, Codex and OpenCode">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-8c8277?labelColor=2b2621" alt="MIT license"></a>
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

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/overview-dark.svg">
  <img src="docs/overview-light.svg" alt="People in a company work with their own agents. Each night the knowledge factory catches where agents fell short, curates a fix, proves it, gets it approved and shares it. Each agent gets only the knowledge its person may see." width="100%">
</picture>

## What it learns

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/curator-dark.svg">
  <img src="docs/curator-light.svg" alt="The curator reads the moments agents fell short and where the work lives, clusters and diagnoses them, and writes a workflow, domain knowledge, standard work or memory, or drops it." width="100%">
</picture>

- **Workflow:** the steps of one kind of work, with your corrections built in.
- **Domain knowledge:** an area of work, its terms, rules and facts.
- **Standard work:** rules every task follows.
- **Memory:** how each person likes things done.

A change ships only after it is replayed on past mistakes and approved by its owner.

## Who sees what

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/access-dark.svg">
  <img src="docs/access-light.svg" alt="Company, teams and people. Each person's agents load the company's knowledge, their team's and their own. A private chat never shapes shared knowledge on its own." width="100%">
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
