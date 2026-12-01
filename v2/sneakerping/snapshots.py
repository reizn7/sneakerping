"""Record each fetch: update the listing's snapshot, append price_history rows only for sizes whose
price or stock changed, and return those changes for the matcher.

A failed fetch keeps the last good sizes and bumps consecutive_failures; it never marks sizes
sold out."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime

from .fetchers.base import FetchResult, SizeInfo
from .sizes import format_uk
from .store import Store

FAILURE_ALERT_THRESHOLD = 3  # DM the admin chat when a listing fails this many times in a row


@dataclass(frozen=True)
class SizeChange:
    listing_id: str
    uk_size: float
    old_price: int | None
    new_price: int | None
    old_in_stock: bool | None  # None: first time we've seen this size
    new_in_stock: bool

    @property
    def is_first_sighting(self) -> bool:
        return self.old_in_stock is None

    @property
    def restocked(self) -> bool:
        return self.old_in_stock is False and self.new_in_stock

    @property
    def price_dropped(self) -> bool:
        return self.old_price is not None and self.new_price is not None and self.new_price < self.old_price


@dataclass
class Snapshot:
    listing_id: str
    price: int | None
    mrp: int | None
    sizes: dict[float, SizeInfo]
    fetched_at: str | None
    ok: bool
    consecutive_failures: int
    last_error: str | None


@dataclass
class RecordOutcome:
    ok: bool
    changes: list[SizeChange]
    consecutive_failures: int

    @property
    def should_alert_admin(self) -> bool:
        return not self.ok and self.consecutive_failures == FAILURE_ALERT_THRESHOLD


def _encode(sizes: dict[float, SizeInfo]) -> str:
    return json.dumps({format_uk(k): {"price": v.price, "in_stock": v.in_stock}
                       for k, v in sorted(sizes.items())})


def _decode(raw: str) -> dict[float, SizeInfo]:
    return {float(k): SizeInfo(price=v["price"], in_stock=bool(v["in_stock"]))
            for k, v in json.loads(raw or "{}").items()}


def get_snapshot(store: Store, listing_id: str) -> Snapshot | None:
    row = store.conn.execute("SELECT * FROM snapshots WHERE listing_id = ?", (listing_id,)).fetchone()
    if row is None:
        return None
    return Snapshot(listing_id=listing_id, price=row["price"], mrp=row["mrp"], sizes=_decode(row["sizes"]),
                    fetched_at=row["fetched_at"], ok=bool(row["ok"]),
                    consecutive_failures=row["consecutive_failures"], last_error=row["last_error"])


def diff_sizes(listing_id: str, old: dict[float, SizeInfo] | None,
               new: dict[float, SizeInfo]) -> tuple[list[SizeChange], dict[float, SizeInfo]]:
    """Returns (changes, sizes to store). A size that vanishes from the page is stored as out of stock."""
    old = old or {}
    merged = dict(new)
    changes = []
    for uk, now in new.items():
        before = old.get(uk)
        if before is None or before.price != now.price or before.in_stock != now.in_stock:
            changes.append(SizeChange(listing_id, uk, before.price if before else None, now.price,
                                      before.in_stock if before else None, now.in_stock))
    for uk, before in old.items():
        if uk in new:
            continue
        merged[uk] = SizeInfo(price=before.price, in_stock=False)
        if before.in_stock:
            changes.append(SizeChange(listing_id, uk, before.price, before.price, True, False))
    return sorted(changes, key=lambda c: c.uk_size), merged


def record_fetch(store: Store, listing_id: str, result: FetchResult, now: datetime) -> RecordOutcome:
    ts = now.isoformat(timespec="seconds")
    prev = get_snapshot(store, listing_id)
    with store.tx() as c:
        if not result.ok:
            failures = (prev.consecutive_failures if prev else 0) + 1
            c.execute(
                """INSERT INTO snapshots (listing_id, ok, consecutive_failures, last_attempt_at, last_error)
                   VALUES (?, 0, ?, ?, ?)
                   ON CONFLICT (listing_id) DO UPDATE SET ok = 0, consecutive_failures = excluded.consecutive_failures,
                   last_attempt_at = excluded.last_attempt_at, last_error = excluded.last_error""",
                (listing_id, failures, ts, result.error),
            )
            return RecordOutcome(ok=False, changes=[], consecutive_failures=failures)

        changes, sizes = diff_sizes(listing_id, prev.sizes if prev else None, result.sizes)
        c.executemany(
            "INSERT INTO price_history (listing_id, uk_size, price, in_stock, ts) VALUES (?, ?, ?, ?, ?)",
            [(listing_id, ch.uk_size, ch.new_price, int(ch.new_in_stock), ts) for ch in changes],
        )
        c.execute(
            """INSERT INTO snapshots (listing_id, price, mrp, sizes, fetched_at, ok, consecutive_failures,
                                      last_attempt_at, last_error)
               VALUES (?, ?, ?, ?, ?, 1, 0, ?, NULL)
               ON CONFLICT (listing_id) DO UPDATE SET price = excluded.price, mrp = excluded.mrp,
               sizes = excluded.sizes, fetched_at = excluded.fetched_at, ok = 1, consecutive_failures = 0,
               last_attempt_at = excluded.last_attempt_at, last_error = NULL""",
            (listing_id, result.price, result.mrp, _encode(sizes), ts, ts),
        )
    return RecordOutcome(ok=True, changes=changes, consecutive_failures=0)
