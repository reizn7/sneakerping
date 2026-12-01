"""Offline tests for the Shopify boutiques/resellers and Culture Circle (pages captured 29 Nov 2026)."""

import gzip
import json
from pathlib import Path

from sneakerping_scrapers.models import SellerLabel, StockState, Store
from sneakerping_scrapers.stores.base import ListingRef
from sneakerping_scrapers.stores.crepdog import Crepdog
from sneakerping_scrapers.stores.culturecircle import CultureCircle
from sneakerping_scrapers.stores.hustleculture import HustleCulture
from sneakerping_scrapers.stores.limitededt import LimitedEdt
from sneakerping_scrapers.stores.mainstreet import Mainstreet

FIX = Path(__file__).parent / "fixtures"


def load(name: str) -> str:
    return gzip.decompress((FIX / name).read_bytes()).decode("utf-8")


def js(name: str) -> dict:
    return json.loads(load(name))


def snap(cls, name):
    return cls.parse_product(js(name), ListingRef("x", ""))


def test_limitededt():
    hits = LimitedEdt.parse_search(js("limitededt_suggest.json.gz"))
    assert hits and hits[0].store == Store.LIMITEDEDT and hits[0].url.startswith("https://limitededt.in/products/")
    s = snap(LimitedEdt, "limitededt_product.js.json.gz")
    by = {o.size_uk: o for o in s.offers}
    assert by[7.0].stock == StockState.OUT and by[7.5].stock == StockState.IN_STOCK
    assert by[7.5].price == 8999 and by[7.5].seller_label == SellerLabel.STORE
    assert s.style_code == "1203A609001" and s.delivery_text is None


def test_crepdog_size_is_second_option():
    assert Crepdog.parse_search(js("crepdog_suggest.json.gz"))
    s = snap(Crepdog, "crepdog_product.js.json.gz")
    assert {o.size_uk for o in s.offers} >= {6.0, 6.5, 11.0}
    o = next(o for o in s.offers if o.size_uk == 6.0)
    assert o.price == 18999 and o.mrp == 22500 and o.seller_label == SellerLabel.RESELLER
    assert s.style_code == "1201A906001"  # from the description (variant SKU is internal)
    assert s.delivery_text.startswith("SOURCED:")


def test_hustleculture_sourced():
    assert HustleCulture.parse_search(js("hustleculture_suggest.json.gz"))
    s = snap(HustleCulture, "hustleculture_product.js.json.gz")
    assert len(s.offers) == 16 and s.offers[0].size_uk == 3.5 and s.offers[0].price == 16499
    assert s.delivery_text == "SOURCED: ships in 21 - 28 Days"
    assert s.style_code == "JI0217"
    assert all(o.seller_label == SellerLabel.RESELLER for o in s.offers)


def test_mainstreet_sourced():
    assert Mainstreet.parse_search(js("mainstreet_suggest.json.gz"))
    s = snap(Mainstreet, "mainstreet_product.js.json.gz")
    assert s.offers[0].size_uk == 3.0 and s.offers[0].price == 18399
    assert s.delivery_text == "SOURCED: Ships In 28 Days"
    assert s.style_code == "1201B019100"


def test_culturecircle_search():
    hits = CultureCircle.parse_search(load("culturecircle_search.html.gz"))
    assert len(hits) >= 10 and hits[0].store == Store.CULTURECIRCLE
    h = hits[0]
    assert h.url == f"https://www.culture-circle.com/products/all/{h.store_product_id}" and h.price and h.price > 1000


def test_culturecircle_pdp_instant_and_sourced():
    s = CultureCircle.parse_pdp(load("culturecircle_pdp_instant.html.gz"), ListingRef("x", ""))
    by = {o.size_uk: o for o in s.offers if o.size_uk}
    assert by[9.5].price == 7192 and by[9.5].stock == StockState.IN_STOCK and "instant" in by[9.5].seller
    assert by[8.5].price == 7999 and "partner" in by[8.5].seller
    assert by[12.5].stock == StockState.OUT and by[12.5].price is None
    assert s.delivery_text.startswith("Instant in")
    assert all(o.seller_label == SellerLabel.RESELLER for o in s.offers)

    s2 = CultureCircle.parse_pdp(load("culturecircle_pdp_sourced.html.gz"), ListingRef("x", ""))
    assert s2.delivery_text.startswith("SOURCED:")
    assert any(o.size_label == "39" and o.size_uk is None for o in s2.offers)  # EU-only label
    assert 4.0 in s2.in_stock_sizes()
