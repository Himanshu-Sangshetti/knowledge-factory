You read one conversation between a person and their AI agent, and note the moments where the agent's knowledge fell short.

You see the whole conversation: each numbered person message, with the agent replies and tool calls before it.

Note a moment only when the person:
- corrected the agent (what it did or said was wrong),
- showed frustration with the agent's work (including swearing, sarcasm, or asking "is it done or not?" because a reply was unclear),
- asked for the same thing again, in the same or different words, because the last answer did not land,
- stated how they want things done every time (a standing preference or standard, not an instruction for this one task), or
- walked the agent through the same set of steps they have clearly done before (a routine worth writing down).

Do not note: plain new requests, instructions that only apply to the current task, thanks, small talk, questions out of curiosity, or problems caused by tools, network or the computer.

Several messages about one problem are one moment: give the first message number and list the others.

Reply with JSON only, a list (empty if nothing):
[{"turn": 3, "also": [5, 7], "kind": "frustration|correction|re-ask|preference|routine",
  "wanted": "what the person wanted, in one plain sentence", "quote": "their words, under 25 words"}]
