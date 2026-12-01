"""End-to-end poller pass against the real Superkicks fixtures, served by a mock transport."""

import copy
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from poller.run import run_once
from sneakerping.config import build_config
from sneakerping.fetchers.base import PoliteClient
from sneakerping.settings import Settings
from sneakerping.store import Store

FIX = Path(__file__).parent / "fixtures" / "superkicks"
HANDLE = "samba-og-core-black-cloud-white-gum-shoes-for-men"
T0 = datetime(2026, 12, 5, 10, 0, tzinfo=timezone(timedelta(hours=5, minutes=30)))

CFG = build_config({
    "skus": [{"sku_id": "samba-bw", "brand": "Adidas", "model": "Samba OG", "active": "Y"}],
    "sellers": [{"store": "Superkicks", "authorized": "Y", "confidence": "High"}],
    "listings": [
        {"listing_id": "sk1", "sku_id": "samba-bw", "store": "Superkicks", "fetch_method": "shopify_js",
         "url": f"https://www.superkicks.in/products/{HANDLE}", "affiliate_url": "https://x.in/a"},
        {"listing_id": "d1", "sku_id": "samba-bw", "store": "Superkicks", "fetch_method": "distill",
         "url": "https://www.superkicks.in/products/other", "affiliate_url": "https://x.in/b"},
    ],
    "manual_prices": [], "paid_users": [],
})


def serve(data):
    def handler(req):
        return httpx.Response(200, json=data) if HANDLE in str(req.url) else httpx.Response(404)
    return PoliteClient(Settings(), transport=httpx.MockTransport(handler), sleep=lambda s: None)


def test_simulated_drop_and_restock_then_quiet_rerun():
    base = json.loads((FIX / f"{HANDLE}.js").read_text())
    changed = copy.deepcopy(base)
    for v in changed["variants"]:
        if v["option1"] == "9":
            v["price"] = 769900          # ₹10,999 -> ₹7,699
        if v["option1"] == "7":
            v["available"] = True        # UK 7 restocks

    with Store() as store:
        first = run_once(CFG, store, serve(base), T0)
        assert {lr.listing.listing_id: lr.note for lr in first.listings}["d1"] == "skipped (distill)"
        assert all(c.is_first_sighting for c in first.changes) and len(first.changes) == 10

        second = run_once(CFG, store, serve(changed), T0 + timedelta(minutes=10))
        by_size = {c.uk_size: c for c in second.changes}
        assert set(by_size) == {7.0, 9.0}
        assert by_size[9.0].price_dropped and by_size[9.0].new_price == 7699
        assert by_size[7.0].restocked

        third = run_once(CFG, store, serve(changed), T0 + timedelta(minutes=20))
        assert third.changes == []
        assert store.counts()["price_history"] == 12


def test_store_outage_does_not_mark_sold_out():
    base = json.loads((FIX / f"{HANDLE}.js").read_text())
    blocked = PoliteClient(Settings(), transport=httpx.MockTransport(lambda r: httpx.Response(403)),
                           sleep=lambda s: None)
    with Store() as store:
        run_once(CFG, store, serve(base), T0)
        reports = [run_once(CFG, store, blocked, T0 + timedelta(minutes=10 * i)) for i in (1, 2, 3)]
        assert [len(r.admin_alerts) for r in reports] == [0, 0, 1]
        assert all(r.changes == [] for r in reports)
        sizes = store.conn.execute("SELECT sizes FROM snapshots WHERE listing_id = 'sk1'").fetchone()[0]
        assert json.loads(sizes)["9"]["in_stock"] is True
