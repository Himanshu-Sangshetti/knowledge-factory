"""Build a chat model from one string, for example `ollama:qwen3:8b` or
`google_genai:gemini-3.5-flash`. `claude-code`, `codex` or `cursor` (optionally `:<model>`, for example
`claude-code:sonnet`) runs on that agent's logged-in plan instead of an API key. KF_MODEL_RPM caps requests per minute.
"""

from __future__ import annotations

import os

DEFAULT = "ollama:qwen3:8b"


def model_name() -> str:
    return os.environ.get("KF_MODEL", DEFAULT)


def make_model(name: str | None = None):
    name = name or model_name()
    from .subscription import AGENTS, Plan

    if name.split(":")[0] in AGENTS:
        return Plan(agent=name.split(":")[0], model=name.partition(":")[2])
    if name.startswith("ollama:"):
        from langchain_ollama import ChatOllama

        # A small context and no thinking keep a local model fast and light; the caps stop a
        # runaway reply from stalling a nightly run.
        return ChatOllama(model=name.split(":", 1)[1], num_ctx=16384, reasoning=False, temperature=0.3,
                          num_predict=4096, client_kwargs={"timeout": 600})
    from langchain.chat_models import init_chat_model

    rpm = float(os.environ.get("KF_MODEL_RPM", "0") or 0)
    if rpm > 0:
        from langchain_core.rate_limiters import InMemoryRateLimiter

        limiter = InMemoryRateLimiter(requests_per_second=rpm / 60, check_every_n_seconds=0.5, max_bucket_size=1)
        return init_chat_model(name, rate_limiter=limiter, max_retries=6)
    return init_chat_model(name)
