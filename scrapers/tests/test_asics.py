"""Offline ASICS India parser tests (Magento GraphQL responses captured 29 Nov 2026)."""

import gzip
import json
from pathlib import Path

from sneakerping_scrapers.models import SellerLabel, StockState
from sneakerping_scrapers.stores.asics import Asics, _uk
from sneakerping_scrapers.stores.base import ListingRef

FIX = Path(__file__).parent / "fixtures"


def load(name: str) -> dict:
    return json.loads(gzip.decompress((FIX / name).read_bytes()).decode("utf-8"))


def test_uk_labels():
    assert _uk("US10/UK9") == 9.0
    assert _uk("US10H/UK9H") == 9.5
    assert _uk("US5H/UK4H") == 4.5
    assert _uk("UK 9.5") == 9.5
    assert _uk("US9") is None


def test_asics_search():
    hits = Asics.parse_search(load("asics_search.json.gz"))
    assert len(hits) >= 3
    h = hits[0]
    assert h.title == "GEL-1130" and h.store_product_id == "1203B077.101"
    assert h.style_code == "1203B077101" and h.url.endswith("1203b077-101-gel-1130.html")
    assert h.price and h.mrp and h.price <= h.mrp
    sale = next(x for x in hits if x.store_product_id == "1203A609.021")
    assert (sale.price, sale.mrp) == (6299, 8999)


def test_asics_product():
    snap = Asics.parse_product(load("asics_product.json.gz"), ListingRef("1203B077.101", "", ""))
    assert snap.style_code == "1203B077101" and snap.colour == "CREAM/PINK CLOUD"
    by = {o.size_label: o for o in snap.offers}
    assert by["US10/UK9"].size_uk == 9.0 and by["US10/UK9"].stock == StockState.IN_STOCK
    assert by["US10H/UK9H"].size_uk == 9.5
    assert by["US5/UK4"].stock == StockState.OUT and by["US6/UK5"].stock == StockState.OUT
    assert by["US10/UK9"].price == 9999 and by["US10/UK9"].mrp == 9999
    assert by["US10/UK9"].seller == "ASICS India" and by["US10/UK9"].seller_label == SellerLabel.BRAND
    assert by["US10/UK9"].variant_id == "1203B077.101.10"
    assert 9.0 in snap.in_stock_sizes() and 4.0 not in snap.in_stock_sizes()
