"""Offline parser tests for onitsukatiger.com/in (Magento GraphQL), captured 29 Nov 2026."""

import gzip
import json
from pathlib import Path

from sneakerping_scrapers.models import SellerLabel, StockState
from sneakerping_scrapers.stores.base import ListingRef
from sneakerping_scrapers.stores.onitsuka import Onitsuka, uk_from_label

FIX = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads(gzip.decompress((FIX / name).read_bytes()))["data"]


def test_uk_from_label():
    assert uk_from_label("Men US 10/Women US 11.5") == 9.0
    assert uk_from_label("Men US 10.5/Women US 12") == 9.5
    assert uk_from_label("Men US 4/Women US 5.5") == 3.0
    assert uk_from_label("K4") is None


def test_onitsuka_product():
    snap = Onitsuka.parse_product(load("onitsuka_product.json.gz"), ListingRef("1183A201.126", ""))
    by = {o.size_uk: o for o in snap.offers}
    assert len(snap.offers) == 20 and by[9.0].size_label == "Men US 10/Women US 11.5"
    assert by[9.0].stock == StockState.IN_STOCK and by[9.0].price == 12500 and by[9.0].mrp == 12500
    assert by[9.5].stock == StockState.OUT and by[10.0].stock == StockState.OUT
    assert by[9.0].variant_id == "1183A201.126.10"
    assert all(o.seller == "Onitsuka Tiger India" and o.seller_label == SellerLabel.BRAND for o in snap.offers)
    assert snap.style_code == "1183A201126" and snap.colour == "WHITE/BLACK"
    assert snap.url == "https://www.onitsukatiger.com/in/en-in/product/mexico-66/1183a201.126.html"


def test_onitsuka_search():
    hits = Onitsuka.parse_search(load("onitsuka_search.json.gz"))
    assert len(hits) == 20
    h = next(x for x in hits if x.store_product_id == "1183A201.126")
    assert h.price == 12500 and h.style_code == "1183A201126" and h.available
    assert not next(x for x in hits if x.store_product_id == "1183A844.100").available
