"""Memory: preferences, facts and past sessions per level, recalled during a conversation. Agents
add notes; each night, dreaming folds them in, merging and pruning, and never drops more than
half of a level at once.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import date

from pydantic import BaseModel, Field

from .hub import Knowledge

MEMORY_FILE = "memory.json"
MAX_ITEMS = int(os.environ.get("KF_MEMORY_MAX", "60"))
DREAM = """You maintain the memory of one {level}: what is true about them and what happened in past
work, so an AI agent can serve them better. Memory is facts, preferences and past events, never
step-by-step procedures. Read the new notes against the current memory. Merge duplicates, update
what changed, remove what the notes contradict or that no longer matters, and turn repeated
details into one general line. Keep every item short, plain and specific. Keep at most {limit}
facts and episodes."""


PROFILE = "\n\nNow keep only the profile: standing preferences about how work should be done for them, and stable context."
FACTS = ("\n\nNow keep only facts and past sessions. Preferences about how work should be done belong in the "
         "profile, not here: leave them out.")


class Profile(BaseModel):
    """How this person or team wants work done, and stable context about them."""
    preferences: list[str] = Field(default_factory=list, description="Standing preferences, one short line each")
    context: list[str] = Field(default_factory=list, description="Stable context: role, tools, current focus")


class Fact(BaseModel):
    """One durable fact about the person, team, their work or a past event."""
    content: str


class Episode(BaseModel):
    """One past session worth remembering: the situation, what was tried, how it ended."""
    situation: str
    tried: str
    outcome: str


def empty() -> dict:
    return {"profile": Profile().model_dump(), "facts": [], "episodes": [], "notes": []}


class Memory(Knowledge):
    """One level's memory record."""

    def allowed(self, path: str) -> bool:
        return path == MEMORY_FILE

    def load(self) -> dict:
        text = self.pull().files.get(MEMORY_FILE)
        return {**empty(), **json.loads(text)} if text else empty()

    def save(self, data: dict) -> str:
        return self.push({MEMORY_FILE: json.dumps(data, indent=1)}, parent=self.pull().commit)

    def note(self, text: str, by: str = "", evidence: list[str] = ()) -> str:
        data = self.load()
        if any(n["text"].strip().lower() == text.strip().lower() for n in data["notes"]):
            return "already noted"
        nid = "n-" + hashlib.sha1(text.encode()).hexdigest()[:8]
        data["notes"].append({"id": nid, "text": text.strip(), "by": by, "evidence": list(evidence),
                              "at": date.today().isoformat()})
        self.save(data)
        return nid

    def forget(self, mid: str) -> bool:
        data = self.load()
        before = sum(len(data[k]) for k in ("facts", "episodes", "notes"))
        for k in ("facts", "episodes", "notes"):
            data[k] = [i for i in data[k] if i["id"] != mid]
        if sum(len(data[k]) for k in ("facts", "episodes", "notes")) == before:
            return False
        self.save(data)
        return True


def lines(level: str, data: dict) -> list[str]:
    """Everything an agent may recall from one level, one line each, with ids."""
    p = data["profile"]
    out = [f"({level}, preference) {x}" for x in p.get("preferences", [])]
    out += [f"({level}, context) {x}" for x in p.get("context", [])]
    out += [f"({level}, fact {i['id']}) {i['content']}" for i in data["facts"]]
    out += [f"({level}, past {i['id']}) {i['situation']} Tried: {i['tried']} Result: {i['outcome']}"
            for i in data["episodes"]]
    out += [f"({level}, note {i['id']}) {i['text']}" for i in data["notes"]]
    return out


def _id(prefix: str, value: dict) -> str:
    return prefix + hashlib.sha1(json.dumps(value, sort_keys=True).encode()).hexdigest()[:8]


class Record(BaseModel):
    """A level's whole memory after dreaming."""
    profile: Profile
    facts: list[Fact] = Field(default_factory=list)
    episodes: list[Episode] = Field(default_factory=list)


def _apply(mem: Memory, data: dict, rec: Record, level: str) -> dict:
    old = {json.dumps(i, sort_keys=True): i["id"] for i in data["facts"] + data["episodes"]}
    facts = [{"id": _id("f-", f.model_dump()), **f.model_dump()} for f in rec.facts][-MAX_ITEMS:]
    room = MAX_ITEMS - len(facts)
    episodes = [{"id": _id("e-", e.model_dump()), **e.model_dump()} for e in rec.episodes][-room:] if room > 0 else []
    before = len(data["facts"]) + len(data["episodes"])
    if before >= 4 and len(facts) + len(episodes) < before / 2:
        return {"level": level, "changed": False, "error": "would drop more than half of memory in one night; kept as is"}
    data.update(profile=rec.profile.model_dump(), facts=facts, episodes=episodes, notes=[])
    mem.save(data)
    return {"level": level, "changed": True, "facts": len(facts), "episodes": len(episodes),
            "preferences": len(data["profile"]["preferences"])}


def dream_whole(mem: Memory, model, level: str, data: dict, callbacks=()) -> dict:
    """Dreaming as one call that returns the whole updated record, for models without tool calls
    (Claude through a subscription). Same rules, same structure, same guard."""
    import re

    current = {k: data[k] for k in ("profile", "facts", "episodes")}
    notes = "\n".join(f"- {n['text']}" for n in data["notes"])
    prompt = (DREAM.format(level=level, limit=MAX_ITEMS) + "\n\nPut standing preferences and stable context in "
              "the profile, durable facts in facts, and past sessions worth remembering in episodes. Never repeat "
              "an item in two places.\n\nCurrent memory:\n" + json.dumps(current, indent=1) + "\n\nNew notes:\n"
              + notes + "\n\nReply with the whole updated memory as JSON only, in this shape: "
              + json.dumps(Record.model_json_schema()))
    reply = str(model.invoke(prompt, config={"callbacks": list(callbacks)}).content)
    m = re.search(r"\{.*\}", reply, re.S)
    try:
        rec = Record.model_validate_json(m.group(0)) if m else None
    except Exception:
        rec = None
    if rec is None:
        return {"level": level, "changed": False, "error": "the reply was not a valid memory record; kept as is"}
    return _apply(mem, data, rec, level)


def dream(mem: Memory, model, level: str, manager=None, callbacks=()) -> dict:
    """Fold the day's notes into the level's memory with LangMem, then clear the notes."""
    from langmem import create_memory_manager

    from .subscription import ClaudeCode

    data = mem.load()
    if not data["notes"]:
        return {"level": level, "changed": False}
    if isinstance(model, ClaudeCode) and manager is None:
        return dream_whole(mem, model, level, data, callbacks)
    if callbacks and manager is None:
        model = model.with_config(callbacks=list(callbacks))
    notes = "\n".join(f"- {n['text']}" for n in data["notes"])
    msgs = [{"role": "user", "content": f"New notes about this {level}:\n{notes}"}]
    instructions = DREAM.format(level=level, limit=MAX_ITEMS)

    make = manager or create_memory_manager
    has_profile = any(data["profile"].get(k) for k in ("preferences", "context"))
    prof = make(model, schemas=[Profile], instructions=instructions + PROFILE, enable_inserts=not has_profile,
                enable_deletes=False).invoke({"messages": msgs, "existing": [("profile", Profile(**data["profile"]))]
                                              if has_profile else []})
    for _, value in prof:
        if isinstance(value, Profile):
            data["profile"] = value.model_dump()

    profile = data["profile"]["preferences"] + data["profile"]["context"]
    if profile:  # so facts do not repeat the profile, and old copies get removed
        msgs = msgs + [{"role": "user", "content": "Already kept in the profile, so remove any fact that repeats "
                        "these:\n" + "\n".join(f"- {x}" for x in profile)}]
    existing = [(i["id"], Fact(content=i["content"])) for i in data["facts"]]
    existing += [(i["id"], Episode(**{k: i[k] for k in ("situation", "tried", "outcome")})) for i in data["episodes"]]
    try:  # an update is a delete plus an insert, which small local models handle reliably
        kept = make(model, schemas=[Fact, Episode], instructions=instructions + FACTS, enable_inserts=True,
                    enable_updates=False, enable_deletes=True).invoke({"messages": msgs, "existing": existing})
    except Exception as e:  # keep everything, notes included, for the next night
        return {"level": level, "changed": False, "error": str(e)[:200]}
    facts, episodes = [], []
    for mid, value in kept:
        if isinstance(value, Fact):
            facts.append({"id": mid if mid.startswith("f-") else _id("f-", value.model_dump()), **value.model_dump()})
        elif isinstance(value, Episode):
            episodes.append({"id": mid if mid.startswith("e-") else _id("e-", value.model_dump()), **value.model_dump()})
    kept_ids = {i["id"] for i in facts + episodes}
    dropped = [mid for mid, _ in existing if mid not in kept_ids]
    if len(existing) >= 4 and len(dropped) > len(existing) / 2:
        return {"level": level, "changed": False, "error": "would drop more than half of memory in one night; kept as is"}
    facts = facts[-MAX_ITEMS:]
    room = MAX_ITEMS - len(facts)
    data.update(facts=facts, episodes=episodes[-room:] if room > 0 else [], notes=[])
    mem.save(data)
    return {"level": level, "changed": True, "facts": len(facts), "episodes": len(episodes),
            "preferences": len(data["profile"]["preferences"])}


def render(found: list[str]) -> str:
    return "\n".join(f"- {x}" for x in found) if found else "Nothing remembered about this."
