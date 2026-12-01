"""Polite HTTP client.

Rules (see docs/product-plan.md §3.1):
- light, per-host rate limit with jitter;
- retry only network errors and 5xx;
- a block (401/403, "Access Denied", challenge page) raises `Blocked` and is never
  retried or worked around. Callers mark the store unhealthy instead.
"""

from __future__ import annotations

import logging
import random
import threading
import time
from typing import Any
from urllib.parse import urlparse

from curl_cffi import requests

log = logging.getLogger(__name__)

BLOCK_MARKERS = ("access denied", "you don't have permission", "verify you are human", "captcha-container")


class FetchError(Exception):
    """Network failure, 5xx after retries, or an unexpected response shape."""


class Blocked(FetchError):
    """The store refused us (403/401/challenge). Do not retry; do not bypass."""


class Http:
    def __init__(self, min_interval: float = 2.0, timeout: float = 30.0, retries: int = 2) -> None:
        self.min_interval = min_interval
        self.timeout = timeout
        self.retries = retries
        self._session = requests.Session(impersonate="chrome")
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()
        self.requests_made = 0

    def _wait_turn(self, host: str) -> None:
        with self._lock:
            now = time.monotonic()
            wait = self._last.get(host, 0.0) + self.min_interval + random.uniform(0, 0.8) - now
            self._last[host] = max(now, now + wait)
        if wait > 0:
            time.sleep(wait)

    def get(self, url: str, *, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None):
        return self.request("GET", url, params=params, headers=headers)

    def post(self, url: str, *, params: dict[str, Any] | None = None, json: Any = None, headers: dict[str, str] | None = None):
        """POST, for checks a store's page makes with POST (e.g. Tata CLiQ's pincode check)."""
        return self.request("POST", url, params=params, json=json, headers=headers)

    def request(self, method: str, url: str, *, params=None, json=None, headers=None):
        host = urlparse(url).netloc
        last_exc: Exception | None = None
        for attempt in range(self.retries + 1):
            self._wait_turn(host)
            try:
                r = self._session.request(method, url, params=params, json=json, headers=headers, timeout=self.timeout)
                self.requests_made += 1
            except Exception as exc:  # curl errors, timeouts
                last_exc = exc
                log.warning("%s %s failed (%s), attempt %d", method, url, exc, attempt + 1)
                time.sleep(2 * (attempt + 1))
                continue
            if r.status_code in (401, 403) or (
                len(r.text) < 3000 and any(m in r.text.lower() for m in BLOCK_MARKERS)
            ):
                raise Blocked(f"{host} refused {url} ({r.status_code})")
            if r.status_code == 429:
                raise Blocked(f"{host} rate-limited us ({url})")
            if r.status_code >= 500:
                last_exc = FetchError(f"{host} {r.status_code}")
                time.sleep(3 * (attempt + 1))
                continue
            if r.status_code == 404:
                raise FetchError(f"404 {url}")
            if r.status_code != 200:
                raise FetchError(f"{r.status_code} {url}")
            return r
        raise FetchError(f"giving up on {url}: {last_exc}")

    def get_json(self, url: str, **kw) -> Any:
        r = self.get(url, **kw)
        try:
            return r.json()
        except Exception as exc:
            raise FetchError(f"not JSON from {url}: {exc}") from exc
