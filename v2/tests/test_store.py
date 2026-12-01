import sqlite3

import pytest

from sneakerping.store import TABLES, Store

NOW = "2026-12-05T10:00:00+05:30"


@pytest.fixture
def store():
    with Store() as s:
        yield s


def add_user_with_data(s: Store, uid: int = 1) -> None:
    c = s.conn
    c.execute("INSERT INTO users VALUES (?, ?, 'p', 'a', 'free', ?)", (uid, uid, NOW))
    c.execute("INSERT INTO watches (id, user_id, sku_id, uk_size, max_price, created_at) "
              "VALUES (?, ?, 'nb-9060', 10, 12000, ?)", (uid, uid, NOW))
    c.execute("INSERT INTO alerts (id, user_id, watch_id, listing_id, uk_size, price, type, created_at, "
              "deliver_after) VALUES (?, ?, ?, 'l1', 10, 11999, 'price_drop', ?, ?)",
              (f"a{uid}", uid, uid, NOW, NOW))
    c.execute("INSERT INTO clicks (alert_id, user_id, ts) VALUES (?, ?, ?)", (f"a{uid}", uid, NOW))
    c.execute("INSERT INTO followups (alert_id, bought) VALUES (?, 1)", (f"a{uid}",))


def test_schema_creates_all_tables(store):
    assert store.counts() == dict.fromkeys(TABLES, 0)


def test_deleting_user_removes_all_their_data(store):
    add_user_with_data(store, 1)
    add_user_with_data(store, 2)
    store.conn.execute("DELETE FROM users WHERE telegram_user_id = 1")
    counts = store.counts()
    assert {k: counts[k] for k in ("users", "watches", "alerts", "clicks", "followups")} == dict.fromkeys(
        ("users", "watches", "alerts", "clicks", "followups"), 1)


def test_constraints(store):
    with pytest.raises(sqlite3.IntegrityError):  # unknown plan
        store.conn.execute("INSERT INTO users VALUES (1, 1, 'p', 'a', 'pro', ?)", (NOW,))
    with pytest.raises(sqlite3.IntegrityError):  # watch for a user that doesn't exist
        store.conn.execute("INSERT INTO watches (user_id, sku_id, uk_size, created_at) VALUES (9, 's', 9, ?)",
                           (NOW,))


def test_file_db_is_created_and_reopens(tmp_path):
    path = tmp_path / "nested" / "db.sqlite"
    with Store(path) as s:
        add_user_with_data(s)
    with Store(path) as s:
        assert s.counts()["users"] == 1
