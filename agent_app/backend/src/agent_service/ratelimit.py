"""Per-key token bucket. In-memory = fine for 1 replica; use Redis or the edge (Cloudflare) for many."""
from __future__ import annotations

import time
from collections import defaultdict


class RateLimiter:
    def __init__(self, per_minute: int, clock=time.monotonic):
        self.capacity = per_minute
        self.rate = per_minute / 60.0
        self.clock = clock
        self._state: dict[str, tuple[float, float]] = defaultdict(lambda: (float(per_minute), clock()))

    def allow(self, key: str) -> bool:
        tokens, last = self._state[key]
        now = self.clock()
        tokens = min(self.capacity, tokens + (now - last) * self.rate)
        if tokens < 1:
            self._state[key] = (tokens, now)
            return False
        self._state[key] = (tokens - 1, now)
        return True
