"""VegNonVeg (custom platform, not Shopify). A plain GET of the product page returns:

- size buttons: <div data-value="<variant_id>" data-size="7.5" class="... size-box [disabled] ...">
  under a "UK SIZE" heading;
- the page's own analytics object `googleProductViewed` with each variant's price and
  inventory_quantity.

Caution: for some brands (New Balance) the numbers under "UK SIZE" match US sizes. Set
`size_system` on those listings after checking one page against the brand's chart."""

from __future__ import annotations

import json
import logging
import re

import httpx

from ..sizes import to_uk
from .base import FetchResult, PoliteClient, SizeInfo

log = logging.getLogger(__name__)

_BOX = re.compile(r'<div\s+data-value="(\d+)"[^>]*?data-size="([^"]*)"[^>]*?class="([^"]*size-box[^"]*)"', re.DOTALL)
_ANALYTICS = re.compile(r"let\s+googleProductViewed\s*=\s*(\{.*?\});", re.DOTALL)


def _rupees(v: object) -> int | None:
    try:
        return round(float(str(v)))
    except ValueError:
        return None


def parse_page(html: str, brand: str, size_system: str | None = None) -> FetchResult:
    boxes = _BOX.findall(html)
    if not boxes:
        return FetchResult.failure("no size buttons on page (layout changed or bot check?)")
    m = _ANALYTICS.search(html)
    if not m:
        return FetchResult.failure("no googleProductViewed data on page")
    try:
        data = json.loads(m.group(1))
        variants = {int(v["variant_id"]): v for v in data["variants"]}
    except (ValueError, KeyError, TypeError) as e:
        return FetchResult.failure(f"unreadable product data: {e}")

    hint = size_system or ("uk" if "UK SIZE" in html else None)
    result = FetchResult(ok=True)
    for variant_id, label, classes in boxes:
        uk = to_uk(label, brand, hint)
        if uk is None:
            result.unknown_labels.append(label)
            continue
        v = variants.get(int(variant_id))
        if v is not None:
            in_stock = int(v.get("inventory_quantity") or 0) > 0
            price = _rupees(v.get("price"))
        else:  # button without data: trust the button state, price unknown
            in_stock = "disabled" not in classes.split()
            price = None
        result.sizes[uk] = SizeInfo(price=price if price is not None else _rupees(data.get("price")),
                                    in_stock=in_stock)
    if result.unknown_labels:
        log.warning("vegnonveg: unknown size labels (%s): %s", brand, result.unknown_labels)
    if not result.sizes:
        return FetchResult.failure(f"no recognisable sizes (labels: {result.unknown_labels})")
    # The page shows one price labelled MRP; no markdown field seen yet. Treat it as MRP.
    result.mrp = max((s.price for s in result.sizes.values() if s.price), default=None)
    result.summarize_prices()
    return result


def fetch(client: PoliteClient, url: str, brand: str, size_system: str | None = None) -> FetchResult:
    try:
        resp = client.get(url)
    except httpx.HTTPError as e:
        return FetchResult.failure(f"request failed: {e}")
    if resp.status_code != 200:
        return FetchResult.failure(f"HTTP {resp.status_code}")
    return parse_page(resp.text, brand, size_system)
