## flow request 
HTTP request → api.py (auth, rate limit, validation)
            → agent.py (guard → LangChain model ⇄ tools → redact)
            → response + metrics

## `agent-app/`: the application

| File | Role |
|---|---|
|`__init__.py`| holds the version string (0.1.0) |
| `api.py` | The FastAPI web layer. Endpoints are /healthz, /readyz, /metrics and `POST /v1/agent/run`. It checks the berar token (constant-time comparison, fails closed), applies the rate limit, validates input size, then calls the agent  |
| `agent.py` | The agent loop, It scans the input, then calls the model. If the model asks for tools, it runs them, fences the results as untrusted, and calls the model again. It stops at the step limit, redacts secrets from the final answer, and writes JSON audit logs  |
| `llm.py` | Builds the LangChain chat model. MockChatModel runs offlien for tests, and ChatAnthropic the real provider.  |
| `tools.py` | Defiens the 3 tools (get_time, calculate, search_docs) and ToolRegistry. The registry enforces the allowlist and validates argument names and types. calculate walks a whitelist AST instead of using eval().  |
| `guards.py` | 3 defenses. scan_input scores prompt-injection patterns after normalizing Unicode and stripping invisible characters wrap_untruested fences tool output in <untrusted_data> tags. redact_output masks API keys, AWS keys and private keys in the model's reply|
| `callbacks.py` | A LangChain callback that records token usage, model-call latency and errors as Prometheus metrics |
| `config.py` | Reads all settings from environment variables: provider.model, API key, service tokens, step limit, rate limit, tool allowlist, injection threshold. |
| `ratelimit.py` | An in-memory token bucket per client. |
| `test_agent.py` | checks that the calculator tool round=trips, injections are blocked before model is called, and a disallowed tool is denied. it also checks the step limit, that tool output is fenced, that secrets in model output are redacted, taht the calculator rejects code, and that the rate limiter refills |
| `test_guards` | checks the guard function directly, including the zero-width character evasion case. |
| `Dockerfile`, `.dockerignore` | Multi-stage, non-root image with a health check. |
| `requirements*.txt`, `.env.example` | Dependencies (runtime and dev) and a config template. |

