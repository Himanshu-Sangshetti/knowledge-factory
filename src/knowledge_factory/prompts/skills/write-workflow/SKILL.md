---
name: write-workflow
description: Use when writing or fixing a skills/<name>/SKILL.md, so it is a workflow an agent can follow.
---

# Write a workflow

A workflow is standard work: steps, their order, and the expected result of each.

```
---
name: <short-name>
description: <one sentence: when an agent should open this>
---

# <Kind of work>

1. <Step>. Expected: <what is true when the step is done>.
2. ...

Checks: <how the agent knows the whole job is right>
```

- One workflow per skill. Under 40 lines.
- Every step is something an agent can do or check, not advice.
- If a step is mechanical (a query, a format, a check), put it in a file next to the skill and
  have the step run it.
- The description decides when the skill is opened: name the work, not the fix.
