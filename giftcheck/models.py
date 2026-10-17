from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass(slots=True)
class GiftResult:
    code: str
    status: str                      # valid | redeemed | expired | invalid | error
    http_status: int = 0
    url: str = ""
    uses: int | None = None
    max_uses: int | None = None
    redeemed: bool | None = None
    expires_at: str | None = None
    plan: str | None = None
    trial: bool | None = None
    error: str | None = None
    latency_ms: float | None = None
    checked_at: float = field(default_factory=time.time)

    @property
    def is_valid(self) -> bool:
        """Unclaimed and not expired."""
        return self.status == "valid"

    @property
    def is_hit(self) -> bool:
        """Any code Discord recognised (200 response)."""
        return self.status in ("valid", "redeemed", "expired")

    def to_row(self) -> dict:
        return {
            "code": self.code,
            "status": self.status,
            "http_status": self.http_status,
            "url": self.url,
            "uses": self.uses,
            "max_uses": self.max_uses,
            "redeemed": self.redeemed,
            "expires_at": self.expires_at,
            "plan": self.plan,
            "trial": self.trial,
            "latency_ms": None if self.latency_ms is None else round(self.latency_ms, 1),
            "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(self.checked_at)),
            "error": self.error,
        }


@dataclass(slots=True)
class Stats:
    checked: int = 0
    valid: int = 0
    redeemed: int = 0
    expired: int = 0
    invalid: int = 0
    errors: int = 0
    rate_limited: int = 0
    started: float = field(default_factory=time.time)

    @property
    def elapsed(self) -> float:
        return max(time.time() - self.started, 1e-9)

    @property
    def speed(self) -> float:
        return self.checked / self.elapsed

    def record(self, result: GiftResult) -> None:
        self.checked += 1
        if result.status == "valid":
            self.valid += 1
        elif result.status == "redeemed":
            self.redeemed += 1
        elif result.status == "expired":
            self.expired += 1
        elif result.status == "invalid":
            self.invalid += 1
        else:
            self.errors += 1