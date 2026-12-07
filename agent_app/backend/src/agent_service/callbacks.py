"""AgentOps observability via a LangChain callback handler.

Hooks into every model call, so token usage / errors / latency are measured in ONE place
no matter which provider is plugged in. Scraped by Prometheus at /metrics.
"""
from __future__ import annotations

import time
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from prometheus_client import Counter, Histogram

LLM_TOKENS = Counter("agent_llm_tokens_total", "LLM tokens used", ["direction"])
LLM_ERRORS = Counter("agent_llm_errors_total", "LLM call failures")
LLM_LATENCY = Histogram("agent_llm_call_seconds", "Latency of a single model call")


class MetricsCallback(BaseCallbackHandler):
    def __init__(self) -> None:
        self._starts: dict[Any, float] = {}

    def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs: Any) -> None:
        self._starts[run_id] = time.perf_counter()

    def on_llm_end(self, response, *, run_id, **kwargs: Any) -> None:
        if (t0 := self._starts.pop(run_id, None)) is not None:
            LLM_LATENCY.observe(time.perf_counter() - t0)
        for gens in response.generations:
            for g in gens:
                usage = getattr(getattr(g, "message", None), "usage_metadata", None) or {}
                LLM_TOKENS.labels("input").inc(usage.get("input_tokens", 0))
                LLM_TOKENS.labels("output").inc(usage.get("output_tokens", 0))

    def on_llm_error(self, error, *, run_id, **kwargs: Any) -> None:
        self._starts.pop(run_id, None)
        LLM_ERRORS.inc()
