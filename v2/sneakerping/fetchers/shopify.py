"""Shopify stores: GET {product_url}.js returns the product JSON with one variant per size.

Prices are in paise. `available` is per variant. Known limit: some stores report a size as
available until it reaches the cart; we can't see that from here."""

from __future__ import annotations

import json
import logging
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx

from ..sizes import system_hint, to_uk
from .base import FetchResult, PoliteClient, SizeInfo

log = logging.getLogger(__name__)

SIZE_OPTION_WORDS = ("size", "uk", "us", "eu")


def js_url(product_url: str) -> str:
    """https://x.in/products/handle?variant=1#a -> https://x.in/products/handle.js"""
    parts = urlsplit(product_url)
    path = parts.path.rstrip("/")
    if "/products/" not in path:
        raise ValueError(f"not a Shopify product URL: {product_url}")
    if not path.endswith(".js"):
        path += ".js"
    return urlunsplit((parts.scheme or "https", parts.netloc, path, "", ""))


def _size_option_index(options: list[Any]) -> tuple[int, str] | None:
    names = [(o.get("name", "") if isinstance(o, dict) else str(o)) for o in options]
    for i, name in enumerate(names):
        if any(w in name.lower() for w in SIZE_OPTION_WORDS):
            return i, name
    if len(names) == 1:
        return 0, names[0]
    return None


def parse_product(data: dict[str, Any], brand: str, size_system: str | None = None) -> FetchResult:
    """size_system: the listing's override (uk/us/eu); when None, the size option's name decides."""
    variants = data.get("variants")
    if not isinstance(variants, list) or not variants:
        return FetchResult.failure("no variants in product JSON")
    found = _size_option_index(data.get("options") or [])
    if found is None:
        return FetchResult.failure(f"no size option among {data.get('options')!r}")
    idx, option_name = found
    hint = size_system or system_hint(option_name)

    result = FetchResult(ok=True)
    mrps: list[int] = []
    for v in variants:
        label = v.get(f"option{idx + 1}")
        if label is None:
            continue
        uk = to_uk(str(label), brand, hint)
        if uk is None:
            result.unknown_labels.append(str(label))
            continue
        price = round(v["price"] / 100) if v.get("price") is not None else None
        compare = round(v["compare_at_price"] / 100) if v.get("compare_at_price") else None
        if compare and price and compare > price:
            mrps.append(compare)
        elif price:
            mrps.append(price)
        info = SizeInfo(price=price, in_stock=bool(v.get("available")))
        prev = result.sizes.get(uk)
        if prev is not None:  # several variants per UK size (widths, labels): in stock if any is
            in_stock = prev.in_stock or info.in_stock
            prices = [p.price for p in (prev, info) if p.price is not None and (p.in_stock or not in_stock)]
            info = SizeInfo(price=min(prices, default=None), in_stock=in_stock)
        result.sizes[uk] = info

    if result.unknown_labels:
        log.warning("unknown size labels for %s (%s): %s", data.get("handle"), brand, result.unknown_labels)
    if not result.sizes:
        return FetchResult.failure(f"no recognisable sizes (labels: {result.unknown_labels})")
    result.mrp = max(mrps, default=None)
    result.summarize_prices()
    return result


def fetch(client: PoliteClient, product_url: str, brand: str, size_system: str | None = None) -> FetchResult:
    try:
        resp = client.get(js_url(product_url))
    except (httpx.HTTPError, ValueError) as e:
        return FetchResult.failure(f"request failed: {e}")
    if resp.status_code != 200:
        return FetchResult.failure(f"HTTP {resp.status_code}")
    try:
        data = resp.json()
    except json.JSONDecodeError:
        # An HTML page here usually means a bot check or a redirect to a non-product page.
        return FetchResult.failure(f"not JSON (content-type {resp.headers.get('content-type')})")
    if not isinstance(data, dict):
        return FetchResult.failure("unexpected JSON shape")
    return parse_product(data, brand, size_system)
