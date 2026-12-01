from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx

from ..settings import Settings


@dataclass(frozen=True)
class SizeInfo:
    price: int | None  # rupees
    in_stock: bool


@dataclass
class FetchResult:
    ok: bool
    sizes: dict[float, SizeInfo] = field(default_factory=dict)  # UK size -> info
    price: int | None = None   # lowest in-stock price (else lowest price) across sizes
    mrp: int | None = None
    error: str | None = None
    unknown_labels: list[str] = field(default_factory=list)  # logged, never guessed

    @classmethod
    def failure(cls, error: str) -> FetchResult:
        return cls(ok=False, error=error)

    def summarize_prices(self) -> None:
        in_stock = [s.price for s in self.sizes.values() if s.in_stock and s.price is not None]
        any_price = [s.price for s in self.sizes.values() if s.price is not None]
        self.price = min(in_stock or any_price, default=None)


class PoliteClient:
    """httpx client with a clear User-Agent, a timeout, and >= N seconds (+ jitter) between
    requests to the same host. No proxies, no browser impersonation: if a store blocks us we
    fall back to another fetch method."""

    def __init__(self, settings: Settings, *, transport: httpx.BaseTransport | None = None,
                 sleep=time.sleep, clock=time.monotonic) -> None:
        self.min_interval = settings.min_seconds_between_requests_per_host
        self.client = httpx.Client(
            headers={"User-Agent": settings.user_agent, "Accept": "application/json, text/html;q=0.9"},
            timeout=settings.http_timeout_s,
            follow_redirects=True,
            transport=transport,  # tests pass a MockTransport
        )
        self._last: dict[str, float] = {}
        self._sleep = sleep
        self._clock = clock

    def get(self, url: str) -> httpx.Response:
        host = urlsplit(url).netloc
        last = self._last.get(host)
        if last is not None:
            wait = self.min_interval + random.uniform(0, 0.5) - (self._clock() - last)
            if wait > 0:
                self._sleep(wait)
        try:
            return self.client.get(url)
        finally:
            self._last[host] = self._clock()

    def close(self) -> None:
        self.client.close()
