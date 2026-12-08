---
name: read-frustration
description: Use when reading conversations with signals, to tell what actually went wrong and whether it is a knowledge problem.
---

# Read a frustrated conversation

1. Find the turn where it went wrong: the agent answer right before the correction or frustration.
2. Name what the person expected in one line. Their correction usually says it; repeated asks show
   it by what stays the same between attempts.
3. Decide the kind of problem:
   - **Missing knowledge**: the agent could not have known (a company rule, a team's way of working).
     This is yours to fix.
   - **Wrong knowledge**: the agent followed what it was told, and that was wrong. Fix or remove it.
   - **Not knowledge**: a model slip, a bug, a broken tool, a one-off taste. Leave it.
4. Look for the same expectation in other conversations. A repeated failure across people or days
   is the strongest signal there is.
