"""Settings come ONLY from environment variables (12-factor).

Secrets (LLM_API_KEY, SERVICE_TOKENS) are injected at runtime by compose/k8s,
never baked into the image or committed to git.
"""
from __future__ import annotations

import os
from dataclasses import dataclass


def _csv(name: str, default: str = "") -> tuple[str, ...]:
    return tuple(x.strip() for x in os.getenv(name, default).split(",") if x.strip())


@dataclass(frozen=True)
class Settings:
    llm_provider: str = "mock"
    llm_model: str = "claude-sonnet-4-6"
    llm_api_key: str = ""
    service_tokens: tuple[str, ...] = ()
    max_steps: int = 5
    max_input_chars: int = 4000
    rate_limit_per_min: int = 30
    tool_allowlist: tuple[str, ...] = ("get_time", "calculate", "search_docs")
    injection_threshold: int = 5
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            llm_provider=os.getenv("LLM_PROVIDER", "mock"),
            llm_model=os.getenv("LLM_MODEL", "claude-sonnet-4-6"),
            llm_api_key=os.getenv("LLM_API_KEY", ""),
            service_tokens=_csv("SERVICE_TOKENS"),
            max_steps=int(os.getenv("MAX_STEPS", "5")),
            max_input_chars=int(os.getenv("MAX_INPUT_CHARS", "4000")),
            rate_limit_per_min=int(os.getenv("RATE_LIMIT_PER_MIN", "30")),
            tool_allowlist=_csv("TOOL_ALLOWLIST", "get_time,calculate,search_docs"),
            injection_threshold=int(os.getenv("INJECTION_THRESHOLD", "5")),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
        )
