"""Pincode delivery checks for the offers on a page, with a 6-hour cache.

The page renders straight away; the browser then calls /delivery/... which runs the
store checks (in parallel across stores, each store's own rate limit still applies)
and returns one status per offer.
"""

from __future__ import annotations

import csv
import gzip
import logging
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from functools import cache
from pathlib import Path

from sneakerping_scrapers.http import FetchError, Http
from sneakerping_scrapers.models import Delivery, Store
from sneakerping_scrapers.stores import ADAPTERS, ListingRef

log = logging.getLogger(__name__)

PIN_RE = re.compile(r"^[1-9]\d{5}$")
CACHE_HOURS = 6
MAX_CHECKS = 12  # cheapest in-stock offers checked per page view
BUDGET_S = 15.0

SCHEMA = """
CREATE TABLE IF NOT EXISTS delivery_cache (
  listing_id INTEGER NOT NULL, variant_key TEXT NOT NULL, pincode TEXT NOT NULL,
  serviceable INTEGER, eta_text TEXT, eta_days INTEGER, cod INTEGER, fee INTEGER, note TEXT,
  checked_at TEXT NOT NULL,
  PRIMARY KEY (listing_id, variant_key, pincode)
);
"""

_http = Http(min_interval=1.5, timeout=10, retries=0)
_adapters = {s: cls(_http) for s, cls in ADAPTERS.items()}
_pool = ThreadPoolExecutor(max_workers=8)


# India Post's All India Pincode Directory (data.gov.in, downloaded 1 Dec 2026), reduced to one
# row per pincode: pincode,district,state. Some stores (Myntra, Superkicks) say "deliverable"
# even for made-up pincodes, so we only check pincodes India Post actually lists.
PINCODE_FILE = Path(__file__).with_name("pincodes.csv.gz")


@cache
def _directory() -> dict[str, tuple[str, str]]:
    with gzip.open(PINCODE_FILE, "rt", encoding="utf-8", newline="") as f:
        return {r["pincode"]: (r["district"], r["state"]) for r in csv.DictReader(f)}


def place(pin: str | None) -> str | None:
    """'Bengaluru Urban, Karnataka' for a listed pincode, else None."""
    hit = _directory().get(pin or "")
    return f"{hit[0]}, {hit[1]}" if hit else None


def valid_pin(pin: str | None) -> str | None:
    """A 6-digit pincode that India Post lists, else None."""
    pin = (pin or "").strip()
    return pin if PIN_RE.match(pin) and pin in _directory() else None


def _from_row(r: sqlite3.Row) -> dict:
    return {
        "serviceable": None if r["serviceable"] is None else bool(r["serviceable"]),
        "eta_text": r["eta_text"],
        "eta_days": r["eta_days"],
        "cod": None if r["cod"] is None else bool(r["cod"]),
        "fee": r["fee"],
        "note": r["note"],
    }


def _save(conn: sqlite3.Connection, listing_id: int, key: str, d: Delivery) -> None:
    conn.executescript(SCHEMA)
    conn.execute(
        """INSERT OR REPLACE INTO delivery_cache(listing_id, variant_key, pincode, serviceable, eta_text, eta_days, cod, fee, note, checked_at)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (
            listing_id, key, d.pincode,
            None if d.serviceable is None else int(d.serviceable),
            d.eta_text, d.eta_days, None if d.cod is None else int(d.cod), d.fee, d.note,
            datetime.now(timezone.utc).isoformat(timespec="seconds"),
        ),
    )


def check_offers(db, offers: list[dict], pin: str) -> dict[int, dict]:
    """offers: [{listing_id, store, store_product_id, url, title, variant_id, size_uk}] -> {listing_id: status}

    `db` is the scrapers DB object: its `.conn` is per-thread, so each worker thread
    writes its own result to the cache even if it finishes after the page's budget.
    """
    conn = db.conn
    conn.executescript(SCHEMA)
    fresh_after = (datetime.now(timezone.utc) - timedelta(hours=CACHE_HOURS)).isoformat(timespec="seconds")
    out: dict[int, dict] = {}
    todo = []
    for o in offers[:MAX_CHECKS]:
        key = o.get("variant_id") or f"uk{o.get('size_uk')}"
        r = conn.execute(
            "SELECT * FROM delivery_cache WHERE listing_id=? AND variant_key=? AND pincode=? AND checked_at>=?",
            (o["listing_id"], key, pin, fresh_after),
        ).fetchone()
        if r:
            out[o["listing_id"]] = _from_row(r)
        else:
            todo.append((o, key))

    def run(o: dict, key: str) -> tuple[dict, str, Delivery | None]:
        adapter = _adapters.get(Store(o["store"]))
        if adapter is None:
            return o, key, None
        try:
            ref = ListingRef(o["store_product_id"], o["url"], o.get("title") or "")
            d = adapter.check_pincode(ref, pin, o.get("variant_id"), o.get("size_uk"))
            _save(db.conn, o["listing_id"], key, d)
            return o, key, d
        except FetchError as exc:
            log.warning("pincode check %s %s failed: %s", o["store"], o["listing_id"], exc)
            return o, key, None
        except Exception:
            log.exception("pincode check crashed for %s", o["store"])
            return o, key, None

    futures = [_pool.submit(run, o, key) for o, key in todo]
    done, _ = wait(futures, timeout=BUDGET_S)
    for f in done:
        o, key, d = f.result()
        if d is None:
            out[o["listing_id"]] = {"serviceable": None, "note": "Couldn't check right now"}
        else:
            out[o["listing_id"]] = {k: v for k, v in asdict(d).items() if k != "pincode"}
    for o, _ in todo:  # still running after the budget: report as pending, the page can retry
        out.setdefault(o["listing_id"], {"serviceable": None, "note": "Still checking", "pending": True})
    return out
