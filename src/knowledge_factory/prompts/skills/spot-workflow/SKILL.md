---
name: spot-workflow
description: Use when several signals are about the same kind of work, to find the workflow behind them and where it breaks.
---

# Spot a workflow

1. Name the kind of work in a few words ("closing the month", "shipping a release").
2. Collect its steps from the evidence: what people ask agents to do, in what order, and what the
   connectors show (a release checklist in Notion, a channel where every release is announced).
3. Mark the step where agents fail. That step is what the change must fix.
4. Check it is one workflow, not two: if the steps differ by team, it is a team workflow for each.
5. Before writing a new skill, check `list_knowledge` for one that already covers this work, and
   fix that one instead.
