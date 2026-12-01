from pathlib import Path

import httpx

from poller.run import fetch_listing
from sneakerping.config import build_config
from sneakerping.fetchers.base import PoliteClient, SizeInfo
from sneakerping.fetchers.vegnonveg import parse_page
from sneakerping.settings import Settings
from sneakerping.sizes import to_uk

FIX = Path(__file__).parent / "fixtures" / "vegnonveg"


def page(name: str) -> str:
    return (FIX / f"{name}.html").read_text()


def test_real_kayano_sold_out_size_from_inventory():
    r = parse_page(page("asics-gel-kayano-14-concretepure-silver"), "Asics")
    assert r.ok and not r.unknown_labels
    assert r.sizes[7.0] == SizeInfo(13999, False)  # inventory 0, button disabled
    assert r.sizes[8.0] == SizeInfo(13999, True)
    assert sorted(r.sizes) == [7, 8, 9, 10, 11]


def test_real_samba_jane_bracketed_eu_label():
    r = parse_page(page("adidas-originals-samba-jane-white"), "Adidas")
    assert sorted(r.sizes) == [4, 5, 6, 7]  # "6 (EU 39)" is UK 6
    assert r.price == 9999


def test_new_balance_numbers_need_the_listing_override():
    html = page("new-balance-9060-timberwolf")
    as_labelled = parse_page(html, "New Balance")
    assert sorted(as_labelled.sizes) == [7.5, 8.5, 9.5, 10.5, 11.5]  # what the "UK SIZE" header claims
    fixed = parse_page(html, "New Balance", size_system="us")
    assert sorted(fixed.sizes) == [7, 8, 9, 10, 11]  # matches Superkicks' UK run for the 9060


def test_bot_check_or_changed_layout_is_failure():
    assert not parse_page("<html><body>Checking your browser…</body></html>", "Adidas").ok
    no_data = '<div data-value="1" data-size="9" class="size-box">9</div>'
    r = parse_page(no_data, "Adidas")
    assert not r.ok and "googleProductViewed" in r.error


def test_bracketed_labels_in_to_uk():
    assert to_uk("6 (EU 39)", "Adidas", "uk") == 6.0
    assert to_uk("6 (EU 39)", "Adidas") is None  # no hint: don't guess


def test_direct_dispatch_by_host():
    cfg = build_config({
        "skus": [{"sku_id": "k14", "brand": "Asics", "model": "Gel-Kayano 14"}],
        "sellers": [{"store": "VegNonVeg", "authorized": "Y", "confidence": "High"}],
        "listings": [
            {"listing_id": "v1", "sku_id": "k14", "store": "VegNonVeg", "fetch_method": "direct",
             "url": "https://www.vegnonveg.com/products/asics-gel-kayano-14-concretepure-silver"},
            {"listing_id": "m1", "sku_id": "k14", "store": "Myntra", "fetch_method": "direct",
             "url": "https://www.myntra.com/123"},
        ],
        "manual_prices": [], "paid_users": [],
    })
    html = page("asics-gel-kayano-14-concretepure-silver")
    client = PoliteClient(Settings(), transport=httpx.MockTransport(lambda r: httpx.Response(200, text=html)),
                          sleep=lambda s: None)
    v1, m1 = cfg.listings
    assert fetch_listing(cfg, client, v1).sizes[8.0].in_stock
    r = fetch_listing(cfg, client, m1)
    assert not r.ok and "no direct fetcher for www.myntra.com" in r.error


def test_size_system_validation():
    cfg = build_config({
        "skus": [{"sku_id": "s", "brand": "New Balance", "model": "9060"}],
        "sellers": [{"store": "VegNonVeg", "authorized": "Y", "confidence": "High"}],
        "listings": [
            {"listing_id": "ok", "sku_id": "s", "store": "VegNonVeg", "fetch_method": "direct",
             "url": "https://www.vegnonveg.com/products/a", "size_system": "US"},
            {"listing_id": "bad", "sku_id": "s", "store": "VegNonVeg", "fetch_method": "direct",
             "url": "https://www.vegnonveg.com/products/b", "size_system": "inches"},
        ],
        "manual_prices": [], "paid_users": [],
    })
    assert [lst.size_system for lst in cfg.listings] == ["us"]
    assert any("size_system" in p for p in cfg.problems)
