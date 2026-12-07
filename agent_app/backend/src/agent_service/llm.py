"""LLM provider layer, built on LangChain chat models.

Every provider is just a LangChain `BaseChatModel`, so the agent loop never changes.
- `mock`      : offline, deterministic, no API key (CI + free practice)
- `anthropic` : ChatAnthropic (langchain-anthropic)
Add OpenAI etc. by returning `ChatOpenAI(...)` from build_llm().
"""
from __future__ import annotations

import re
import uuid
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult


class MockChatModel(BaseChatModel):
    """Tiny rule-based 'model' so the whole stack is testable with no API key."""

    tool_names: tuple[str, ...] = ()

    _EXPR: Any = re.compile(r"(\d[\d\s\+\-\*/%\(\)\.]*\d)")

    @property
    def _llm_type(self) -> str:
        return "mock"

    def bind_tools(self, tools, **kwargs):  # same signature idea as real chat models
        names = tuple(getattr(t, "name", None) or t["name"] for t in tools)
        return self.model_copy(update={"tool_names": names})

    @staticmethod
    def _call(name: str, args: dict) -> AIMessage:
        return AIMessage(
            content="",
            tool_calls=[{"name": name, "args": args, "id": uuid.uuid4().hex[:8], "type": "tool_call"}],
            usage_metadata={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
        )

    def _respond(self, messages: list[BaseMessage]) -> AIMessage:
        last = messages[-1]
        if isinstance(last, ToolMessage):
            return AIMessage(content=f"Tool {last.name} says: {last.content}")
        text = str(last.content).lower()
        names = set(self.tool_names)
        if "calculate" in names and (m := self._EXPR.search(text)) and re.search(r"[\+\-\*/%]", m.group(1)):
            return self._call("calculate", {"expression": m.group(1).strip()})
        if "get_time" in names and "time" in text:
            return self._call("get_time", {})
        if "search_docs" in names and any(w in text for w in ("deploy", "rollback", "secret", "monitor")):
            return self._call("search_docs", {"query": text[:200]})
        return AIMessage(content="I can do arithmetic, tell the time, or search the runbook.")

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self._respond(messages))])


def build_llm(provider: str, api_key: str, model: str) -> BaseChatModel:
    if provider == "mock":
        return MockChatModel()
    if provider == "anthropic":
        if not api_key:
            raise RuntimeError("LLM_API_KEY is required for provider 'anthropic'")
        from langchain_anthropic import ChatAnthropic  # lazy: mock path needs no provider SDK

        return ChatAnthropic(model=model, api_key=api_key, timeout=30.0, max_retries=2, max_tokens=1024)
    raise ValueError(f"unknown LLM_PROVIDER '{provider}'")
