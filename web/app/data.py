"""Read-side queries over the scraper database, plus the web's own tables (clicks, alert requests)."""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from sneakerping_scrapers.catalog import BY_ID, MODELS, Model
from sneakerping_scrapers.db import DB

DB_PATH = os.environ.get("SNEAKERPING_DB", str(Path(__file__).resolve().parents[2] / "scrapers" / "data" / "sneakerping.db"))
STALE_AFTER_MIN = 45

WEB_SCHEMA = """
CREATE TABLE IF NOT EXISTS web_clicks (
  id INTEGER PRIMARY KEY, ts TEXT NOT NULL, listing_id INTEGER NOT NULL, size_uk REAL,
  price INTEGER, source TEXT
);
CREATE TABLE IF NOT EXISTS alert_requests (
  id INTEGER PRIMARY KEY, ts TEXT NOT NULL, model_id TEXT NOT NULL, size_uk REAL NOT NULL,
  target_price INTEGER, whatsapp TEXT, email TEXT, whatsapp_optin INTEGER NOT NULL DEFAULT 0,
  trusted_only INTEGER NOT NULL DEFAULT 0, source TEXT, active INTEGER NOT NULL DEFAULT 1
);
"""

STORE_NAMES = {
    "myntra": "Myntra", "ajio": "Ajio", "flipkart": "Flipkart", "nykaa": "Nykaa Fashion", "amazon": "Amazon",
    "tatacliq": "Tata CLiQ", "superkicks": "Superkicks", "vegnonveg": "VegNonVeg", "limitededt": "Limited Edt",
    "asics": "ASICS India", "nike": "Nike", "onitsuka": "Onitsuka Tiger", "converse": "Converse India",
    "crepdog": "Crepdog Crew", "hustleculture": "Hustle Culture", "mainstreet": "Mainstreet",
    "culturecircle": "Culture Circle",
}

# How we describe each seller type to buyers. "trusted" = brand or authorised store.
TIERS = {
    "brand": ("Sold by the brand", "trusted"),
    "store": ("Authorised store", "trusted"),
    "third_party": ("Third-party seller", "caution"),
    "reseller": ("Reseller", "caution"),
    "unknown": ("Seller not shown", "neutral"),
}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _age_min(ts: str | None) -> int | None:
    if not ts:
        return None
    return int((datetime.now(timezone.utc) - datetime.fromisoformat(ts)).total_seconds() // 60)


@dataclass
class Offer:
    listing_id: int
    store: str
    store_name: str
    colour: str
    title: str
    url: str
    size_uk: float
    stock: str
    price: int | None
    mrp: int | None
    offer_price: int | None
    stock_left: int | None
    seller: str | None
    seller_label: str
    tier_text: str
    tier: str
    sourced: str | None  # reseller ships-after-payment promise, if any
    return_days: int | None
    age_min: int | None
    store_product_id: str = ""
    variant_id: str | None = None

    @property
    def stale(self) -> bool:
        return self.age_min is None or self.age_min > STALE_AFTER_MIN

    @property
    def discount_pct(self) -> int | None:
        if self.price and self.mrp and self.mrp > self.price:
            return round(100 * (self.mrp - self.price) / self.mrp)
        return None


class Data:
    def __init__(self, path: str = DB_PATH) -> None:
        self.db = DB(path)  # creates/migrates the scraper schema if needed
        self.db.conn.executescript(WEB_SCHEMA)

    @property
    def conn(self) -> sqlite3.Connection:
        return self.db.conn

    # --- catalogue ------------------------------------------------------------

    def models(self) -> list[Model]:
        return MODELS

    def model(self, model_id: str) -> Model | None:
        return BY_ID.get(model_id)

    def model_summaries(self) -> dict[str, dict]:
        """Lowest in-stock price and number of stores per model (home page cards)."""
        out = {}
        for r in self.conn.execute(
            """SELECT l.model_id, MIN(t.price) low, COUNT(DISTINCT l.store) stores, MAX(t.updated_at) upd
               FROM latest t JOIN listings l ON l.id=t.listing_id
               WHERE l.active=1 AND t.stock!='out' AND t.price IS NOT NULL AND t.size_uk IS NOT NULL
               GROUP BY l.model_id"""
        ):
            out[r["model_id"]] = dict(r)
        return out

    def sizes(self, model_id: str) -> list[dict]:
        """UK sizes with how many stores have them in stock right now."""
        return [
            dict(r)
            for r in self.conn.execute(
                """SELECT t.size_uk, COUNT(DISTINCT CASE WHEN t.stock!='out' THEN l.store END) stores,
                          MIN(CASE WHEN t.stock!='out' THEN t.price END) low
                   FROM latest t JOIN listings l ON l.id=t.listing_id
                   WHERE l.model_id=? AND l.active=1 AND t.size_uk BETWEEN 3 AND 14
                   GROUP BY t.size_uk ORDER BY t.size_uk""",
                (model_id,),
            )
        ]

    # --- the board ------------------------------------------------------------

    def offers(self, model_id: str, size: float) -> list[Offer]:
        rows = self.conn.execute(
            """SELECT l.id, l.store, l.store_product_id, l.colour, l.title, l.url, l.delivery_text, l.return_days,
                      t.variant_id, t.size_uk, t.stock, t.price, t.mrp, t.offer_price, t.stock_left, t.seller, t.seller_label, t.updated_at
               FROM latest t JOIN listings l ON l.id=t.listing_id
               WHERE l.model_id=? AND l.active=1 AND t.size_uk=?""",
            (model_id, size),
        ).fetchall()
        offers = []
        for r in rows:
            label = r["seller_label"] or "unknown"
            if r["store"] in ("crepdog", "hustleculture", "mainstreet", "culturecircle"):
                label = "reseller"
            tier_text, tier = TIERS.get(label, TIERS["unknown"])
            dt = r["delivery_text"] or ""
            offers.append(
                Offer(
                    listing_id=r["id"],
                    store=r["store"],
                    store_name=STORE_NAMES.get(r["store"], r["store"]),
                    colour=(r["colour"] or "").replace("_", " ").title() or "—",
                    title=r["title"] or "",
                    url=r["url"],
                    size_uk=r["size_uk"],
                    stock=r["stock"],
                    price=r["price"],
                    mrp=r["mrp"],
                    offer_price=r["offer_price"],
                    stock_left=r["stock_left"],
                    seller=r["seller"],
                    seller_label=label,
                    tier_text=tier_text,
                    tier=tier,
                    sourced=dt.removeprefix("SOURCED:").strip() if dt.startswith("SOURCED:") else None,
                    return_days=r["return_days"],
                    age_min=_age_min(r["updated_at"]),
                    store_product_id=r["store_product_id"],
                    variant_id=r["variant_id"],
                )
            )
        # Buyable first, then cheapest; unpriced rows (e.g. Flipkart sizes not fetched yet) last.
        offers.sort(key=lambda o: (o.stock == "out", o.price is None, o.price or 0))
        return offers

    def lowest_seen(self, model_id: str, size: float) -> dict | None:
        r = self.conn.execute(
            """SELECT s.price, s.ts, l.store FROM snapshots s JOIN listings l ON l.id=s.listing_id
               WHERE l.model_id=? AND s.size_uk=? AND s.stock!='out' AND s.price IS NOT NULL
               ORDER BY s.price ASC, s.ts ASC LIMIT 1""",
            (model_id, size),
        ).fetchone()
        if not r:
            return None
        first = self.conn.execute("SELECT MIN(ts) FROM snapshots").fetchone()[0]
        return {"price": r["price"], "ts": r["ts"][:10], "store": STORE_NAMES.get(r["store"], r["store"]), "since": (first or "")[:10]}

    def last_updated_min(self) -> int | None:
        return _age_min(self.conn.execute("SELECT MAX(updated_at) FROM latest").fetchone()[0])

    # --- writes ---------------------------------------------------------------

    def listing_url(self, listing_id: int) -> str | None:
        r = self.conn.execute("SELECT url FROM listings WHERE id=?", (listing_id,)).fetchone()
        return r["url"] if r else None

    def log_click(self, listing_id: int, size: float | None, price: int | None, source: str | None) -> None:
        self.conn.execute(
            "INSERT INTO web_clicks(ts, listing_id, size_uk, price, source) VALUES (?,?,?,?,?)",
            (now(), listing_id, size, price, source),
        )

    def add_alert(self, **kw) -> int:
        cols = ["ts", *kw.keys()]
        return self.conn.execute(
            f"INSERT INTO alert_requests({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
            (now(), *kw.values()),
        ).lastrowid
