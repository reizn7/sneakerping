"""Live data in a local SQLite file (stdlib only). Mirrors the collections in CLAUDE.md so it can
be swapped for a hosted database later without changing callers.

Deleting a user cascades to their watches, alerts, clicks and follow-ups (/deleteme, DPDP)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import TracebackType
from typing import Self

SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots (
    listing_id           TEXT PRIMARY KEY,
    price                INTEGER,            -- rupees; lowest in-stock price on the page
    mrp                  INTEGER,
    sizes                TEXT NOT NULL DEFAULT '{}',  -- JSON: {"9": {"price": 7699, "in_stock": true}}
    fetched_at           TEXT,               -- last successful fetch
    ok                   INTEGER NOT NULL DEFAULT 1,
    consecutive_failures INTEGER NOT NULL DEFAULT 0,
    last_attempt_at      TEXT,
    last_error           TEXT
);

CREATE TABLE IF NOT EXISTS price_history (     -- written only when price or stock changes
    id         INTEGER PRIMARY KEY,
    listing_id TEXT NOT NULL,
    uk_size    REAL NOT NULL,
    price      INTEGER,
    in_stock   INTEGER NOT NULL,
    ts         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS price_history_listing ON price_history (listing_id, uk_size, ts);

CREATE TABLE IF NOT EXISTS users (
    telegram_user_id INTEGER PRIMARY KEY,
    chat_id          INTEGER NOT NULL,
    username         TEXT,
    start_param      TEXT,
    plan             TEXT NOT NULL DEFAULT 'free' CHECK (plan IN ('free', 'founding')),
    created_at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS watches (
    id         INTEGER PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users (telegram_user_id) ON DELETE CASCADE,
    sku_id     TEXT NOT NULL,
    uk_size    REAL NOT NULL,
    max_price  INTEGER,                      -- NULL = any price
    active     INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS watches_sku ON watches (sku_id, uk_size, active);

CREATE TABLE IF NOT EXISTS alerts (
    id            TEXT PRIMARY KEY,          -- short random id, used in /r/{alert_id}
    user_id       INTEGER NOT NULL REFERENCES users (telegram_user_id) ON DELETE CASCADE,
    watch_id      INTEGER REFERENCES watches (id) ON DELETE CASCADE,
    listing_id    TEXT NOT NULL,
    uk_size       REAL NOT NULL,
    price         INTEGER NOT NULL,
    type          TEXT NOT NULL CHECK (type IN ('price_drop', 'restock')),
    created_at    TEXT NOT NULL,
    deliver_after TEXT NOT NULL,
    sent_at       TEXT,
    clicked_at    TEXT
);
CREATE INDEX IF NOT EXISTS alerts_due ON alerts (sent_at, deliver_after);
CREATE INDEX IF NOT EXISTS alerts_dedupe ON alerts (watch_id, listing_id, uk_size, price, created_at);

CREATE TABLE IF NOT EXISTS clicks (
    id       INTEGER PRIMARY KEY,
    alert_id TEXT REFERENCES alerts (id) ON DELETE CASCADE,
    post_id  TEXT,
    user_id  INTEGER REFERENCES users (telegram_user_id) ON DELETE CASCADE,
    ts       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS followups (
    alert_id       TEXT PRIMARY KEY REFERENCES alerts (id) ON DELETE CASCADE,
    asked_at       TEXT,
    bought         INTEGER,
    arrived        INTEGER,
    days_to_arrive INTEGER,
    answered_at    TEXT
);

CREATE TABLE IF NOT EXISTS post_links (       -- public-channel post_id -> listing for /c/{post_id}
    post_id    TEXT PRIMARY KEY,
    listing_id TEXT NOT NULL
);
"""

TABLES = ("snapshots", "price_history", "users", "watches", "alerts", "clicks", "followups", "post_links")


class Store:
    def __init__(self, path: Path | str = ":memory:") -> None:
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path), isolation_level=None)  # autocommit; use tx() for batches
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        if str(path) != ":memory:":
            self.conn.execute("PRAGMA journal_mode = WAL")  # poller and api can share the file
        self.conn.executescript(SCHEMA)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: type[BaseException] | None, exc: BaseException | None,
                 tb: TracebackType | None) -> None:
        self.close()

    def close(self) -> None:
        self.conn.close()

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        """All-or-nothing block of writes."""
        self.conn.execute("BEGIN")
        try:
            yield self.conn
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        self.conn.execute("COMMIT")

    def counts(self) -> dict[str, int]:
        return {t: self.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
