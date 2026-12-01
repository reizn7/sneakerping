from datetime import datetime, timedelta, timezone

import pytest

from sneakerping.config import build_config
from sneakerping.fetchers import manual
from sneakerping.fetchers.base import FetchResult, SizeInfo
from sneakerping.snapshots import FAILURE_ALERT_THRESHOLD, get_snapshot, record_fetch
from sneakerping.store import Store

IST = timezone(timedelta(hours=5, minutes=30))
T0 = datetime(2026, 12, 5, 10, 0, tzinfo=IST)


def ok(sizes: dict[float, tuple[int, bool]], mrp: int = 10999) -> FetchResult:
    r = FetchResult(ok=True, sizes={k: SizeInfo(p, s) for k, (p, s) in sizes.items()}, mrp=mrp)
    r.summarize_prices()
    return r


@pytest.fixture
def store():
    with Store() as s:
        yield s


def history(store):
    return [tuple(r) for r in store.conn.execute(
        "SELECT uk_size, price, in_stock FROM price_history ORDER BY id")]


def test_first_fetch_records_every_size_as_first_sighting(store):
    out = record_fetch(store, "l1", ok({9: (10999, True), 10: (10999, False)}), T0)
    assert out.ok and len(out.changes) == 2
    assert all(c.is_first_sighting and not c.restocked and not c.price_dropped for c in out.changes)
    assert history(store) == [(9.0, 10999, 1), (10.0, 10999, 0)]
    snap = get_snapshot(store, "l1")
    assert snap.price == 10999 and snap.sizes[10.0] == SizeInfo(10999, False)


def test_unchanged_fetch_writes_no_history(store):
    record_fetch(store, "l1", ok({9: (10999, True)}), T0)
    out = record_fetch(store, "l1", ok({9: (10999, True)}), T0 + timedelta(minutes=10))
    assert out.changes == [] and len(history(store)) == 1
    assert get_snapshot(store, "l1").fetched_at.startswith("2026-12-05T10:10")


def test_price_drop_and_restock_detected(store):
    record_fetch(store, "l1", ok({9: (10999, True), 10: (10999, False)}), T0)
    out = record_fetch(store, "l1", ok({9: (7699, True), 10: (10999, True)}), T0 + timedelta(minutes=10))
    by_size = {c.uk_size: c for c in out.changes}
    assert by_size[9.0].price_dropped and not by_size[9.0].restocked
    assert by_size[10.0].restocked and not by_size[10.0].price_dropped
    assert get_snapshot(store, "l1").price == 7699


def test_vanished_size_becomes_out_of_stock(store):
    record_fetch(store, "l1", ok({9: (10999, True), 10: (10999, True)}), T0)
    out = record_fetch(store, "l1", ok({9: (10999, True)}), T0 + timedelta(minutes=10))
    (ch,) = out.changes
    assert (ch.uk_size, ch.old_in_stock, ch.new_in_stock) == (10.0, True, False)
    assert get_snapshot(store, "l1").sizes[10.0].in_stock is False


def test_failures_keep_last_good_snapshot_and_alert_admin_once(store):
    record_fetch(store, "l1", ok({9: (10999, True)}), T0)
    outcomes = [record_fetch(store, "l1", FetchResult.failure("HTTP 403"), T0 + timedelta(minutes=10 * i))
                for i in range(1, 5)]
    assert [o.consecutive_failures for o in outcomes] == [1, 2, 3, 4]
    assert [o.should_alert_admin for o in outcomes] == [False, False, True, False]
    snap = get_snapshot(store, "l1")
    assert not snap.ok and snap.last_error == "HTTP 403"
    assert snap.sizes[9.0] == SizeInfo(10999, True)  # still in stock: a failure is not "sold out"
    assert snap.fetched_at.startswith("2026-12-05T10:00")
    assert FAILURE_ALERT_THRESHOLD == 3

    record_fetch(store, "l1", ok({9: (10999, True)}), T0 + timedelta(hours=1))
    snap = get_snapshot(store, "l1")
    assert snap.ok and snap.consecutive_failures == 0 and snap.last_error is None


def test_failure_on_a_never_seen_listing(store):
    out = record_fetch(store, "new", FetchResult.failure("timeout"), T0)
    assert out.consecutive_failures == 1 and get_snapshot(store, "new").sizes == {}


def test_manual_fetch_from_config():
    cfg = build_config({
        "skus": [{"sku_id": "s", "brand": "Adidas", "model": "Samba OG"}],
        "sellers": [{"store": "Myntra", "authorized": "Y", "confidence": "High"}],
        "listings": [{"listing_id": "m1", "sku_id": "s", "store": "Myntra", "url": "https://myntra.com/1",
                      "fetch_method": "manual"}],
        "manual_prices": [
            {"listing_id": "m1", "uk_size": "9", "price": "8999", "in_stock": "Y", "updated_at": "2026-12-05 10:00"},
            {"listing_id": "m1", "uk_size": "9", "price": "7699", "in_stock": "Y", "updated_at": "2026-12-05 11:00"},
            {"listing_id": "m1", "uk_size": "10", "price": "7699", "in_stock": "N", "updated_at": ""},
        ],
        "paid_users": [],
    })
    r = manual.fetch(cfg, "m1")
    assert r.ok and r.sizes[9.0] == SizeInfo(7699, True) and r.sizes[10.0].in_stock is False
    assert r.price == 7699 and r.mrp is None
    assert not manual.fetch(cfg, "other").ok
