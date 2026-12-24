"""Screen: raven-1, LangChain's trajectory model, reads a whole conversation first and points at
the person messages where the agent fell short. The reader then reads only those parts.

raven-1 runs on OpenRouter's Decisions API (OPENROUTER_API_KEY). It answers yes/no questions about
a conversation and quotes the messages that prove each answer. Without a key, or if a call fails,
nothing is screened and the reader reads everything, as before.
"""

from __future__ import annotations

import os

URL = "https://openrouter.ai/api/v1/decisions"
THRESHOLD = float(os.environ.get("KF_RAVEN_THRESHOLD", "0.1"))
QUESTIONS = {
    "correction": "Did the person correct the agent: say that what it did or said was wrong?",
    "frustration": "Did the person show frustration with the agent's work (swearing, sarcasm, "
                   "or asking if it is done because a reply was unclear)?",
    "re_ask": "Did the person ask for the same thing again because the last answer did not land?",
    "preference": "Did the person state how they want things done every time (a standing "
                  "preference, not an instruction for this one task)?",
    "routine": "Did the person walk the agent through a set of steps they have clearly done before?",
}


def state_of(turns: list[tuple[str, str]], start: int = 0) -> tuple[list[dict], dict[int, int]]:
    """The conversation from person message `start` on, as chat messages, and a map from each
    message's index to its person-message number."""
    msgs, where, n = [], {}, -1
    for role, text in turns:
        if role == "user":
            n += 1
        if n < start or not text.strip():
            continue
        if role == "user":
            where[len(msgs)] = n
            msgs.append({"role": "user", "content": text})
        else:
            msgs.append({"role": "assistant", "content": text if role == "agent" else f"(called) {text}"})
    return msgs, where


def screen(key: str | None = None, model: str | None = None, client=None):
    """A screen for `reader.make_reader`: (turns, start) -> person-message numbers to read, or
    None to read everything. None of these returns is ever a reason to drop a conversation unread
    except a clear "no" on every question."""
    key = key or os.environ.get("OPENROUTER_API_KEY")
    if not key or os.environ.get("KF_RAVEN") == "off":
        return None
    model = model or os.environ.get("KF_RAVEN_MODEL", "langchain/raven-1")

    def ask(turns: list[tuple[str, str]], start: int) -> set[int] | None:
        import httpx

        msgs, where = state_of(turns, start)
        if not where:
            return set()
        body = {"model": model, "state": msgs,
                "questions": {k: {"type": "noul", "instructions": q} for k, q in QUESTIONS.items()}}
        try:
            r = (client or httpx).post(URL, json=body, timeout=300,
                                       headers={"Authorization": f"Bearer {key}"})
            r.raise_for_status()
            answers = r.json()["answers"]
        except Exception as e:  # noqa: BLE001 - never lose moments to a failed screen
            print(f"raven-1 screen failed, reading everything: {str(e)[:200]}")
            return None
        hits = [a for a in answers.values() if a.get("type") == "noul" and a.get("noul", 1) >= THRESHOLD]
        if any(a.get("type") != "noul" for a in answers.values()):
            return None  # a refusal or unknown answer: read everything
        if not hits:
            return set()
        turns_hit = set()
        for a in hits:
            for ev in a.get("evidence") or []:
                for s in ev.get("sources") or []:
                    i = s.get("message")
                    if i is None and s.get("path"):
                        i = s["path"][0]
                    if isinstance(i, int):  # the person message itself, or the next one after the agent's turn
                        turns_hit.add(where.get(i, next((n for j, n in sorted(where.items()) if j > i), start)))
        return turns_hit or None  # a "yes" with no evidence: read everything

    return ask
