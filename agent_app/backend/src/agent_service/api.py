"""HTTP layer (FastAPI). Run: uvicorn agent_service.api:app"""
from __future__ import annotations

import hmac
import logging
import time

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

from . import __version__
from .agent import Agent
from .callbacks import MetricsCallback
from .config import Settings
from .llm import build_llm
from .ratelimit import RateLimiter
from .tools import ToolRegistry

settings = Settings.from_env()
logging.basicConfig(level=settings.log_level, format="%(message)s")

REQS = Counter("agent_requests_total", "Agent requests", ["outcome"])
LATENCY = Histogram("agent_request_seconds", "Agent request latency")
TOOLS = Counter("agent_tool_calls_total", "Tool calls", ["tool"])

# OWASP API: don't expose interactive docs in production (also blocked at Cloudflare/nginx)
app = FastAPI(title="agent-service", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
bearer = HTTPBearer(auto_error=False)
limiter = RateLimiter(settings.rate_limit_per_min)
agent = Agent(
    build_llm(settings.llm_provider, settings.llm_api_key, settings.llm_model),
    ToolRegistry(settings.tool_allowlist),
    settings,
    callbacks=[MetricsCallback()],
)


def authenticate(creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> str:
    # Fail closed: no tokens configured => nobody gets in.
    if creds is None or not settings.service_tokens:
        raise HTTPException(401, "unauthorized")
    for tok in settings.service_tokens:
        if hmac.compare_digest(creds.credentials.encode(), tok.encode()):  # constant-time
            return tok[:4]  # opaque client id for rate limiting/logs, never the whole token
    raise HTTPException(401, "unauthorized")


class RunRequest(BaseModel):
    input: str = Field(min_length=1, max_length=settings.max_input_chars)
    session_id: str = Field(default="anon", max_length=64, pattern=r"^[A-Za-z0-9_\-]+$")


class RunResponse(BaseModel):
    answer: str
    steps: int
    blocked: bool
    tools_used: list[str]


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok", "version": __version__}


@app.get("/readyz")
def readyz() -> dict:
    return {"status": "ready", "provider": settings.llm_provider}


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/v1/agent/run", response_model=RunResponse)
def run(body: RunRequest, request: Request, client: str = Depends(authenticate)) -> RunResponse:
    if not limiter.allow(client):
        REQS.labels("rate_limited").inc()
        raise HTTPException(429, "rate limit exceeded")
    start = time.perf_counter()
    result = agent.run(body.input, f"{client}:{body.session_id}")
    LATENCY.observe(time.perf_counter() - start)
    REQS.labels("blocked" if result.blocked else "ok").inc()
    for t in result.tools_used:
        TOOLS.labels(t).inc()
    return RunResponse(answer=result.answer, steps=result.steps, blocked=result.blocked, tools_used=result.tools_used)
