"""SQLite storage.

listings   one row per store listing (a colourway of a model on a store)
latest     current state per (listing, size) — what the bot will read
snapshots  history, appended only when a size's price/stock/seller changes
events     price_drop / price_up / restock / sold_out — what alerts will consume
runs       one row per store per cycle (health monitoring)
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

from .models import ListingSnapshot, SearchHit, SizeOffer, StockState

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS listings (
  id INTEGER PRIMARY KEY,
  store TEXT NOT NULL,
  store_product_id TEXT NOT NULL,
  model_id TEXT NOT NULL,
  url TEXT NOT NULL,
  title TEXT,
  colour TEXT,
  style_code TEXT,
  active INTEGER NOT NULL DEFAULT 1,
  first_seen TEXT NOT NULL,
  last_seen TEXT NOT NULL,
  last_fetch_at TEXT,
  last_fetch_ok INTEGER,
  last_error TEXT,
  UNIQUE(store, store_product_id)
);
CREATE INDEX IF NOT EXISTS listings_model ON listings(model_id, store);

CREATE TABLE IF NOT EXISTS latest (
  listing_id INTEGER NOT NULL REFERENCES listings(id),
  size_label TEXT NOT NULL,
  size_uk REAL,
  stock TEXT NOT NULL,
  price INTEGER,
  mrp INTEGER,
  offer_price INTEGER,
  stock_left INTEGER,
  seller TEXT,
  seller_label TEXT,
  variant_id TEXT,
  updated_at TEXT NOT NULL,
  changed_at TEXT NOT NULL,
  PRIMARY KEY (listing_id, size_label)
);
CREATE INDEX IF NOT EXISTS latest_size ON latest(size_uk);

CREATE TABLE IF NOT EXISTS snapshots (
  listing_id INTEGER NOT NULL,
  size_label TEXT NOT NULL,
  size_uk REAL,
  ts TEXT NOT NULL,
  stock TEXT NOT NULL,
  price INTEGER,
  mrp INTEGER,
  offer_price INTEGER,
  seller TEXT,
  seller_label TEXT
);
CREATE INDEX IF NOT EXISTS snapshots_listing ON snapshots(listing_id, size_label, ts);

CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY,
  ts TEXT NOT NULL,
  listing_id INTEGER NOT NULL,
  size_uk REAL,
  size_label TEXT,
  kind TEXT NOT NULL,
  old_price INTEGER,
  new_price INTEGER,
  seller_label TEXT
);
CREATE INDEX IF NOT EXISTS events_ts ON events(ts);

CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY,
  store TEXT NOT NULL,
  kind TEXT NOT NULL,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  requests INTEGER,
  ok INTEGER,
  failed INTEGER,
  blocked INTEGER,
  error TEXT
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class DB:
    def __init__(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = str(path)
        self._local = threading.local()
        self.conn.executescript(SCHEMA)
        self._migrate()

    def _migrate(self) -> None:
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(listings)")}
        for col, typ in (("delivery_text", "TEXT"), ("return_days", "INTEGER")):
            if col not in cols:
                self.conn.execute(f"ALTER TABLE listings ADD COLUMN {col} {typ}")

    @property
    def conn(self) -> sqlite3.Connection:
        """One connection per thread (stores run in parallel threads)."""
        c = getattr(self._local, "conn", None)
        if c is None:
            c = sqlite3.connect(self.path, timeout=30, isolation_level=None)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA busy_timeout=30000")
            self._local.conn = c
        return c

    # --- listings -------------------------------------------------------------

    def upsert_listing(self, hit: SearchHit, model_id: str) -> int:
        t = now()
        self.conn.execute(
            """INSERT INTO listings(store, store_product_id, model_id, url, title, colour, style_code, first_seen, last_seen)
               VALUES (?,?,?,?,?,?,?,?,?)
               ON CONFLICT(store, store_product_id) DO UPDATE SET
                 url=excluded.url, title=excluded.title,
                 colour=COALESCE(excluded.colour, listings.colour),
                 style_code=COALESCE(excluded.style_code, listings.style_code),
                 last_seen=excluded.last_seen, active=1""",
            (hit.store.value, hit.store_product_id, model_id, hit.url, hit.title, hit.colour, hit.style_code, t, t),
        )
        return self.conn.execute(
            "SELECT id FROM listings WHERE store=? AND store_product_id=?", (hit.store.value, hit.store_product_id)
        ).fetchone()[0]

    def listings(self, store: str | None = None, model_id: str | None = None) -> list[sqlite3.Row]:
        q, args = "SELECT * FROM listings WHERE active=1", []
        if store:
            q, args = q + " AND store=?", [*args, store]
        if model_id:
            q, args = q + " AND model_id=?", [*args, model_id]
        return self.conn.execute(q + " ORDER BY model_id, store, id", args).fetchall()

    def deactivate(self, listing_id: int, reason: str) -> None:
        self.conn.execute("UPDATE listings SET active=0, last_error=? WHERE id=?", (reason[:300], listing_id))

    def mark_fetch(self, listing_id: int, ok: bool, error: str | None = None) -> None:
        self.conn.execute(
            "UPDATE listings SET last_fetch_at=?, last_fetch_ok=?, last_error=? WHERE id=?",
            (now(), int(ok), error, listing_id),
        )

    # --- snapshots / change detection ----------------------------------------

    def save_snapshot(self, listing_id: int, snap: ListingSnapshot) -> list[tuple[str, SizeOffer]]:
        """Store a fetch. Returns change events as (kind, offer)."""
        t = now()
        events: list[tuple[str, SizeOffer]] = []
        cur = self.conn.cursor()
        cur.execute("BEGIN IMMEDIATE")
        try:
            cur.execute(
                """UPDATE listings SET style_code=COALESCE(?, style_code), colour=COALESCE(colour, ?),
                     delivery_text=?, return_days=COALESCE(?, return_days) WHERE id=?""",
                (snap.style_code, snap.colour, snap.delivery_text, snap.return_days, listing_id),
            )
            for o in snap.offers:
                prev = cur.execute(
                    "SELECT stock, price, seller, offer_price FROM latest WHERE listing_id=? AND size_label=?",
                    (listing_id, o.size_label),
                ).fetchone()
                # Flipkart only prices the sizes we asked for; keep the last known price for the rest.
                price = o.price if o.price is not None else (prev["price"] if prev else None)
                changed = prev is None or (
                    prev["stock"] != o.stock.value
                    or prev["price"] != price
                    or prev["offer_price"] != o.offer_price
                    or (o.seller is not None and prev["seller"] != o.seller)
                )
                if prev is not None and changed:
                    was_out = prev["stock"] == StockState.OUT.value
                    is_out = o.stock == StockState.OUT
                    kind = None
                    if was_out and not is_out:
                        kind = "restock"
                    elif is_out and not was_out:
                        kind = "sold_out"
                    elif not is_out and price is not None and prev["price"] is not None:
                        if price < prev["price"]:
                            kind = "price_drop"
                        elif price > prev["price"]:
                            kind = "price_up"
                    if kind:
                        events.append((kind, o))
                        cur.execute(
                            """INSERT INTO events(ts, listing_id, size_uk, size_label, kind, old_price, new_price, seller_label)
                               VALUES (?,?,?,?,?,?,?,?)""",
                            (t, listing_id, o.size_uk, o.size_label, kind, prev["price"], price, o.seller_label.value),
                        )
                cur.execute(
                    """INSERT INTO latest(listing_id, size_label, size_uk, stock, price, mrp, offer_price, stock_left,
                                          seller, seller_label, variant_id, updated_at, changed_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(listing_id, size_label) DO UPDATE SET
                         size_uk=excluded.size_uk, stock=excluded.stock, price=excluded.price, mrp=excluded.mrp,
                         offer_price=excluded.offer_price, stock_left=excluded.stock_left,
                         seller=COALESCE(excluded.seller, latest.seller),
                         seller_label=CASE WHEN excluded.seller IS NULL THEN latest.seller_label ELSE excluded.seller_label END,
                         variant_id=excluded.variant_id, updated_at=excluded.updated_at,
                         changed_at=CASE WHEN ? THEN excluded.changed_at ELSE latest.changed_at END""",
                    (
                        listing_id,
                        o.size_label,
                        o.size_uk,
                        o.stock.value,
                        price,
                        o.mrp,
                        o.offer_price,
                        o.stock_left,
                        o.seller,
                        o.seller_label.value,
                        o.variant_id,
                        t,
                        t,
                        int(changed),
                    ),
                )
                if changed:
                    cur.execute(
                        """INSERT INTO snapshots(listing_id, size_label, size_uk, ts, stock, price, mrp, offer_price, seller, seller_label)
                           VALUES (?,?,?,?,?,?,?,?,?,?)""",
                        (listing_id, o.size_label, o.size_uk, t, o.stock.value, price, o.mrp, o.offer_price, o.seller, o.seller_label.value),
                    )
            cur.execute("COMMIT")
        except Exception:
            cur.execute("ROLLBACK")
            raise
        self.mark_fetch(listing_id, True)
        return events

    # --- runs -----------------------------------------------------------------

    def start_run(self, store: str, kind: str) -> int:
        return self.conn.execute(
            "INSERT INTO runs(store, kind, started_at) VALUES (?,?,?)", (store, kind, now())
        ).lastrowid

    def finish_run(self, run_id: int, requests: int, ok: int, failed: int, blocked: bool, error: str | None) -> None:
        self.conn.execute(
            "UPDATE runs SET finished_at=?, requests=?, ok=?, failed=?, blocked=?, error=? WHERE id=?",
            (now(), requests, ok, failed, int(blocked), error, run_id),
        )
