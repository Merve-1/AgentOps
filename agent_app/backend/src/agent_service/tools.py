"""Least-privilege tools. Note what is NOT here: no shell, no file write, no arbitrary HTTP.

Every tool: small, typed, validated, allowlisted. Adding a tool = a security review.
"""
from __future__ import annotations

import ast
import operator as op
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from langchain_core.tools import BaseTool, StructuredTool


class ToolError(Exception):
    pass


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    schema: dict[str, Any]  # JSON-schema for the arguments
    fn: Callable[..., str]


_OPS = {
    ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv,
    ast.Mod: op.mod, ast.USub: op.neg, ast.UAdd: op.pos,
}


def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
        base, exp = _eval(node.left), _eval(node.right)
        if abs(exp) > 8 or abs(base) > 1e6:  # prevent CPU/memory bombs (OWASP LLM10)
            raise ToolError("exponent/base too large")
        return base ** exp
    raise ToolError("unsupported expression")


def calculate(expression: str) -> str:
    # NEVER eval(). Walk a whitelisted AST instead.
    if len(expression) > 100:
        raise ToolError("expression too long")
    try:
        tree = ast.parse(expression, mode="eval")
        return str(_eval(tree.body))
    except ZeroDivisionError:
        raise ToolError("division by zero") from None
    except SyntaxError:
        raise ToolError("invalid expression") from None


def get_time() -> str:
    return datetime.now(UTC).isoformat()


_DOCS = {
    "deploy": "Deploys go through the GitLab pipeline: lint, test, SAST, build, staging, manual prod.",
    "rollback": "Rollback with: agentctl rollback --target <name>. The previous version is kept in state.",
    "secrets": "Secrets live in the secret store / CI variables, never in git or in prompts.",
    "monitoring": "Prometheus scrapes /metrics; Grafana dashboards show latency, errors and tool usage.",
}


def search_docs(query: str) -> str:
    q = query.lower()[:200]
    hits = [v for k, v in _DOCS.items() if k in q]
    return " ".join(hits) if hits else "No matching documentation."


ALL_TOOLS: dict[str, Tool] = {
    "get_time": Tool("get_time", "Current UTC time.", {"type": "object", "properties": {}, "required": []}, get_time),
    "calculate": Tool(
        "calculate", "Evaluate a basic arithmetic expression.",
        {"type": "object", "properties": {"expression": {"type": "string"}}, "required": ["expression"]}, calculate),
    "search_docs": Tool(
        "search_docs", "Search the internal runbook for a topic.",
        {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}, search_docs),
}


class ToolRegistry:
    """Allowlisted tools. Exposes them to LangChain (`lc_tools`) but ALWAYS executes via
    `call()`, so allowlist + argument validation are enforced in one place."""

    def __init__(self, allowlist: tuple[str, ...]):
        self._tools = {n: t for n, t in ALL_TOOLS.items() if n in allowlist}

    def specs(self) -> list[dict[str, Any]]:
        return [{"name": t.name, "description": t.description, "input_schema": t.schema} for t in self._tools.values()]

    def lc_tools(self) -> list[BaseTool]:
        """LangChain tool objects for `model.bind_tools(...)` (schema only; we run them via call())."""
        return [
            StructuredTool.from_function(
                func=t.fn, name=t.name, description=t.description, args_schema=t.schema, infer_schema=False,
            )
            for t in self._tools.values()
        ]

    def call(self, name: str, args: dict[str, Any]) -> str:
        tool = self._tools.get(name)
        if tool is None:
            raise ToolError(f"tool '{name}' is not allowed")
        props = tool.schema["properties"]
        extra = set(args) - set(props)
        missing = set(tool.schema["required"]) - set(args)
        if extra or missing:
            raise ToolError(f"bad arguments (extra={sorted(extra)}, missing={sorted(missing)})")
        for k, v in args.items():
            if props[k]["type"] == "string" and not isinstance(v, str):
                raise ToolError(f"argument '{k}' must be a string")
        return tool.fn(**args)
