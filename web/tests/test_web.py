"""End-to-end route tests against a temporary database seeded with two listings."""

import importlib

import pytest
from fastapi.testclient import TestClient

from sneakerping_scrapers.db import DB
from sneakerping_scrapers.models import ListingSnapshot, SearchHit, SellerLabel, SizeOffer, StockState, Store


@pytest.fixture()
def client(tmp_path, monkeypatch):
    path = tmp_path / "t.db"
    monkeypatch.setenv("SNEAKERPING_DB", str(path))
    db = DB(path)

    def add(store, pid, price, seller, label, stock=StockState.IN_STOCK, delivery=None):
        lid = db.upsert_listing(SearchHit(store, pid, f"https://example.com/{pid}", "ASICS GEL-1130", colour="cream"), "asics-gel-1130")
        db.save_snapshot(
            lid,
            ListingSnapshot(store, pid, f"https://example.com/{pid}", "ASICS GEL-1130", delivery_text=delivery,
                            offers=[SizeOffer("UK 9", 9.0, stock, price, 8999, seller=seller, seller_label=label)]),
        )
        return lid

    add(Store.FLIPKART, "a", 4599, "SomeSeller", SellerLabel.THIRD_PARTY)
    add(Store.NYKAA, "b", 7200, "ASICS India", SellerLabel.BRAND)
    add(Store.MAINSTREET, "c", 3999, "Mainstreet", SellerLabel.RESELLER, delivery="SOURCED: Ships In 28 Days")
    add(Store.MYNTRA, "d", 5309, None, SellerLabel.UNKNOWN, stock=StockState.OUT)
    import app.data, app.main
    importlib.reload(app.data)
    importlib.reload(app.main)
    return TestClient(app.main.app, follow_redirects=False)


def test_home(client):
    r = client.get("/")
    assert r.status_code == 200 and "Gel-1130" in r.text and "₹3,999" in r.text


def test_board(client):
    r = client.get("/s/asics-gel-1130?size=9")
    t = r.text
    assert r.status_code == 200
    assert "Best from a trusted seller" in t and "₹7,200" in t  # Nykaa, brand
    assert "Cheapest overall" in t and "₹3,999" in t  # reseller is cheapest
    assert "Ships after sourcing: Ships In 28 Days" in t
    assert "Sold out in UK 9 at 1 listing" in t


def test_size_picker_and_404(client):
    assert "Pick your UK size" in client.get("/s/asics-gel-1130").text
    assert client.get("/s/not-a-shoe").status_code == 404


def test_click_redirect(client):
    r = client.get("/go/1?size=9&p=4599")
    assert r.status_code == 302 and r.headers["location"] == "https://example.com/a"


def test_alert_validation_and_save(client):
    r = client.post("/alert", data={"model_id": "asics-gel-1130", "size": "9"})
    assert "alert=contact" in r.headers["location"]
    r = client.post("/alert", data={"model_id": "asics-gel-1130", "size": "9", "whatsapp": "98765 43210"})
    assert "alert=optin" in r.headers["location"]
    r = client.post("/alert", data={"model_id": "asics-gel-1130", "size": "9", "whatsapp": "98765 43210", "whatsapp_optin": "1", "target_price": "₹4,000"})
    assert "alert=ok" in r.headers["location"]
    import app.main
    row = app.main.data.conn.execute("SELECT whatsapp, target_price, whatsapp_optin FROM alert_requests").fetchone()
    assert tuple(row) == ("919876543210", 4000, 1)


def test_pincode_cookie_and_validation(client):
    r = client.get("/s/asics-gel-1130?size=9&pin=560001")
    assert r.cookies.get("pin") == "560001" and "Checking delivery to 560001" in r.text
    assert "Enter a 6-digit pincode" in client.get("/s/asics-gel-1130?size=9&pin=12345").text
    assert client.get("/delivery/asics-gel-1130?size=9&pin=012345").status_code == 400


def test_pincode_must_be_in_india_post_list(client):
    from app import delivery

    assert delivery.place("560001") == "Bengaluru Urban, Karnataka"
    assert delivery.valid_pin("744101") and not delivery.valid_pin("999999")
    r = client.get("/s/asics-gel-1130?size=9&pin=999999")
    assert "in India Post" in r.text and "pincode list" in r.text and "pin" not in r.cookies
    assert "(Bengaluru Urban, Karnataka)" in client.get("/s/asics-gel-1130?size=9&pin=560001").text
    # fake pincodes never reach a store's checker
    assert client.get("/delivery/asics-gel-1130?size=9&pin=999999").status_code == 400


def test_delivery_endpoint_and_cache(client, monkeypatch):
    import app.delivery as delivery
    from sneakerping_scrapers.models import Delivery, Store

    calls = []

    class Fake:
        def check_pincode(self, ref, pin, variant_id=None, size_uk=None):
            calls.append(ref.store_product_id)
            ok = ref.store_product_id != "a"  # the Flipkart listing doesn't deliver
            return Delivery(pin, ok, eta_text="Delivery by Thu" if ok else None)

    monkeypatch.setattr(delivery, "_adapters", {s: Fake() for s in Store})
    j = client.get("/delivery/asics-gel-1130?size=9&pin=744101").json()
    by_store = {k: v["serviceable"] for k, v in j["status"].items()}
    assert by_store == {"1": False, "2": True, "3": True}  # in-stock listings only
    assert j["status"]["2"]["eta_text"] == "Delivery by Thu"
    n = len(calls)
    client.get("/delivery/asics-gel-1130?size=9&pin=744101")
    assert len(calls) == n  # second call served from the cache
