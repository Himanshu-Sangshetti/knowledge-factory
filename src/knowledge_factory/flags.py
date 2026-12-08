"""flag_knowledge: an agent reports that its knowledge is missing or wrong.
Each flag is saved as a LangSmith run for the curator to read.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

DESCRIPTION = (
    "Report that the knowledge you were given is missing, wrong or unclear. Use it when you had to "
    "guess a business rule or convention, when your instructions contradicted what you found, or when "
    "a person corrected you. Give the topic (for example 'fiscal year' or 'deploys') and what was "
    "wrong in one sentence, and a suggested fix if you have one. Never include secrets, credentials or "
    "personal details. Do not edit shared instructions yourself: a curator reviews every flag."
)


def record_flag(client, project: str, topic: str, problem: str, suggestion: str = "",
                agent: str = "", person: str = "") -> str:
    now = datetime.now(timezone.utc)
    client.create_run(
        id=uuid.uuid4(),
        name="flag_knowledge",
        run_type="tool",
        project_name=project,
        inputs={"topic": topic, "problem": problem, "suggestion": suggestion, "agent": agent},
        outputs={"recorded": True},
        start_time=now,
        end_time=now,
        extra={"metadata": {"kind": "flag", "agent": agent, "user": person}},
    )
    return "Flag recorded. A curator reviews flags every night. Carry on with your best judgement."
