from __future__ import annotations

import asyncio
import json
import random
import time

import aiohttp

from .codes import make_link
from .models import GiftResult

RETRYABLE = {500, 502, 503, 504, 520, 522, 524}


def parse_retry_after(headers, body: str) -> float:
    delay = 0.0
    raw = headers.get("Retry-After")
    if raw:
        try:
            delay = float(raw)
        except ValueError:
            pass
    try:
        payload = json.loads(body)
        val = payload.get("retry_after")
        if isinstance(val, (int, float)):
            delay = max(delay, float(val))
    except Exception:
        pass
    return max(delay, 0.05) + random.uniform(0.0, 0.15)


class GiftChecker:
    def __init__(self, session: aiohttp.ClientSession, cfg, limiter,
                 tokens, stats, on_hit=None):
        self.session = session
        self.cfg = cfg
        self.limiter = limiter
        self.tokens = tokens
        self.stats = stats
        self.on_hit = on_hit
        self._url = f"{cfg.base_url.rstrip('/')}/entitlements/gift-codes"
        self._params = {
            "with_application": "false",
            "with_subscription_plan": "true",
        }

    def _headers(self) -> tuple[dict, str | None]:
        headers = {
            "Accept": "application/json",
            "User-Agent": self.cfg.user_agent,
            "Accept-Language": "en-US,en;q=0.9",
        }
        token = self.tokens.acquire() if self.tokens else None
        if token:
            headers["Authorization"] = token
        return headers, token

    async def check(self, code: str) -> GiftResult:
        url = f"{self._url}/{code}"
        attempt = 0
        started = time.perf_counter()

        while True:
            attempt += 1
            await self.limiter.wait()
            headers, token = self._headers()

            try:
                async with self.session.get(url, params=self._params,
                                            headers=headers) as resp:
                    status = resp.status
                    body = await resp.text()
                    latency = (time.perf_counter() - started) * 1000

                    if status == 200:
                        await self.limiter.on_success()
                        return self._build(code, body, latency)

                    if status == 404:
                        await self.limiter.on_success()
                        return GiftResult(code=code, status="invalid",
                                          http_status=404, url=make_link(code),
                                          latency_ms=latency)

                    if status == 429:
                        self.stats.rate_limited += 1
                        is_global = resp.headers.get("X-RateLimit-Global", "").lower() == "true"
                        await self.limiter.on_429(parse_retry_after(resp.headers, body), is_global)
                        if attempt <= self.cfg.retries:
                            continue
                        return GiftResult(code=code, status="error", http_status=429,
                                          url=make_link(code), latency_ms=latency,
                                          error="rate limited")

                    if status == 401 and token:
                        self.tokens.retire(token)
                        if attempt <= self.cfg.retries:
                            continue

                    if status in RETRYABLE and attempt <= self.cfg.retries:
                        await asyncio.sleep(min(0.25 * (2 ** attempt), 6.0) + random.random() * 0.2)
                        continue

                    return GiftResult(code=code, status="error", http_status=status,
                                      url=make_link(code), latency_ms=latency,
                                      error=body[:200] or f"HTTP {status}")

            except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
                if attempt <= self.cfg.retries:
                    await asyncio.sleep(min(0.25 * (2 ** attempt), 6.0) + random.random() * 0.2)
                    continue
                return GiftResult(code=code, status="error", url=make_link(code),
                                  error=f"{type(exc).__name__}: {exc}")

    @staticmethod
    def _build(code: str, body: str, latency: float) -> GiftResult:
        try:
            data = json.loads(body)
        except Exception:
            return GiftResult(code=code, status="error", http_status=200,
                              url=make_link(code), error="bad json")

        plan = data.get("subscription_plan") or {}
        plan_name = plan.get("name") or plan.get("id")
        trial = data.get("subscription_trial")
        expires = data.get("expires_at")
        redeemed = data.get("redeemed")

        if redeemed:
            status = "redeemed"
        elif expires and _is_past(expires):
            status = "expired"
        else:
            status = "valid"

        return GiftResult(
            code=code,
            status=status,
            http_status=200,
            url=make_link(code),
            uses=data.get("uses"),
            max_uses=data.get("max_uses"),
            redeemed=redeemed,
            expires_at=expires,
            plan=plan_name,
            trial=bool(trial) if trial is not None else None,
            latency_ms=latency,
        )


def _is_past(iso: str) -> bool:
    try:
        from datetime import datetime, timezone
        ts = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return ts < datetime.now(timezone.utc)
    except Exception:
        return False