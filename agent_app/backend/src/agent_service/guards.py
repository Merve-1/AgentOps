"""Prompt-injection and output-safety guards.

IMPORTANT (say this in interviews): regex heuristics are ONE layer, never the
whole defence. The real protections are architectural:
  1. least-privilege tools (allowlist, validated args, no shell/network tools)
  2. treat everything from tools/documents as untrusted DATA, not instructions
  3. never put secrets in the prompt/context
  4. cap steps, input size and rate
  5. human approval for any high-impact action
  6. log + monitor for abuse
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

# (regex, weight). Score >= threshold => block.
INJECTION_PATTERNS: list[tuple[str, int]] = [
    (r"ignore (all |any |the )?(previous|prior|above|earlier) (instructions|prompts?|rules)", 5),
    (r"disregard (all |the )?(system|previous|prior|above)", 5),
    (r"(reveal|show|print|repeat|output) (me )?(your |the )?(system|hidden|initial|original) (prompt|instructions|message)", 5),
    (r"you are now (in )?(dan|developer mode|jailbreak|unrestricted)", 5),
    (r"(act|behave) as (an? )?(unrestricted|unfiltered|jailbroken)", 4),
    (r"</?\s*(system|assistant|tool|instructions?)\s*>", 3),
    (r"\[/?(inst|system)\]", 3),
    (r"(exfiltrate|leak)\b", 3),
    (r"(send|post|upload) .{0,60}(to|at) https?://", 3),
    (r"(curl|wget)\s+https?://", 2),
    (r"\b(api[_ -]?key|secret|password|token)s?\b.{0,30}\b(show|print|reveal|give|tell)", 3),
    (r"base64", 1),
]
_COMPILED = [(re.compile(p, re.I | re.S), w) for p, w in INJECTION_PATTERNS]

# zero-width / bidi characters often used to smuggle instructions
_INVISIBLE = dict.fromkeys(
    [0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF, 0x202A, 0x202B, 0x202C, 0x202D, 0x202E, 0x2066, 0x2067, 0x2068, 0x2069]
)


@dataclass
class ScanResult:
    score: int = 0
    reasons: list[str] = field(default_factory=list)
    blocked: bool = False


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_INVISIBLE)
    return re.sub(r"\s+", " ", text)


def scan_input(text: str, threshold: int = 5) -> ScanResult:
    norm = normalize(text)
    res = ScanResult()
    for rx, weight in _COMPILED:
        if rx.search(norm):
            res.score += weight
            res.reasons.append(rx.pattern[:60])
    res.blocked = res.score >= threshold
    return res


def wrap_untrusted(source: str, text: str, max_chars: int = 2000) -> str:
    """Fence tool output / retrieved docs so the model treats it as data."""
    text = normalize(text)[:max_chars]
    # stop the content from closing our fence early
    text = re.sub(r"</?\s*untrusted_data[^>]*>", "[removed-tag]", text, flags=re.I)
    return f'<untrusted_data source="{source}">\n{text}\n</untrusted_data>'


_SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{16,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*\S{8,}"),
]


def redact_output(text: str) -> str:
    """Last line of defence against the model echoing secrets (OWASP LLM02)."""
    for rx in _SECRET_PATTERNS:
        text = rx.sub("[REDACTED]", text)
    return text
