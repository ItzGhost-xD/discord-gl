from __future__ import annotations

import asyncio
import itertools
import random
import time


class AdaptiveLimiter:
    """Spaces out requests and reacts to 429s by widening the gap.

    Discord's gift-code endpoint puts *unknown* codes in a very tight
    global bucket, so a fixed high concurrency just melts into 429s.
    This limiter tunes itself from live feedback instead.
    """

    def __init__(self, initial: float = 0.0, minimum: float = 0.0,
                 maximum: float = 5.0, grow: float = 1.6, shrink: float = 0.02):
        self._delay = initial
        self._min = minimum
        self._max = maximum
        self._grow = grow
        self._shrink = shrink
        self._next_slot = 0.0
        self._streak = 0
        self._lock = asyncio.Lock()

    @property
    def delay(self) -> float:
        return self._delay

    async def wait(self) -> None:
        async with self._lock:
            now = time.monotonic()
            sleep_for = max(0.0, self._next_slot - now)
            self._next_slot = max(now, self._next_slot) + self._delay
        if sleep_for > 0:
            await asyncio.sleep(sleep_for)

    async def on_429(self, retry_after: float, is_global: bool = False) -> None:
        async with self._lock:
            self._streak = 0
            target = max(self._delay * self._grow, 0.08)
            self._delay = min(self._max, target)
            now = time.monotonic()
            penalty = retry_after + (0.25 if is_global else 0.0) + random.uniform(0, 0.15)
            self._next_slot = max(self._next_slot, now + penalty)

    async def on_success(self) -> None:
        async with self._lock:
            self._streak += 1
            if self._streak >= 25 and self._delay > self._min:
                self._streak = 0
                self._delay = max(self._min, self._delay - self._shrink)


class TokenPool:
    """Round-robins Authorization headers.

    Each token gets its own rate-limit bucket server-side, so N tokens
    multiplies your practical throughput. Bad tokens are retired.
    """

    def __init__(self, tokens: list[str]):
        self._tokens = [t.strip() for t in tokens if t.strip()]
        self._cycle = itertools.cycle(self._tokens) if self._tokens else None
        self._bad: set[str] = set()

    def __bool__(self) -> bool:
        return bool(self._tokens) and len(self._bad) < len(self._tokens)

    def acquire(self) -> str | None:
        if not self._tokens:
            return None
        for _ in range(len(self._tokens)):
            token = next(self._cycle)
            if token not in self._bad:
                return token
        return None

    def retire(self, token: str | None) -> None:
        if token:
            self._bad.add(token)