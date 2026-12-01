"""`manual` listings: the co-founder types prices into the manual_prices tab."""

from __future__ import annotations

from ..config import Config
from .base import FetchResult, SizeInfo


def fetch(cfg: Config, listing_id: str) -> FetchResult:
    rows = [m for m in cfg.manual_prices if m.listing_id == listing_id]
    if not rows:
        return FetchResult.failure("no manual_prices rows")
    result = FetchResult(ok=True)
    for m in sorted(rows, key=lambda r: r.updated_at.timestamp() if r.updated_at else 0):
        result.sizes[m.uk_size] = SizeInfo(price=m.price, in_stock=m.in_stock)  # latest row wins
    # MRP isn't in the manual tab; leave it unknown rather than guess.
    result.summarize_prices()
    return result
