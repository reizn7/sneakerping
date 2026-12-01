"""Offline parser tests for nike.in (Nykaa-run Nike India store), captured 29 Nov 2026."""

import gzip
import json
from pathlib import Path

from sneakerping_scrapers.models import SellerLabel, StockState
from sneakerping_scrapers.stores.base import ListingRef
from sneakerping_scrapers.stores.nike import Nike

FIX = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads(gzip.decompress((FIX / name).read_bytes()))


def test_nike_product_sizes_stock_price():
    snap = Nike.parse_product(load("nike_product.json.gz"), ListingRef("29403891", ""))
    by = {o.size_uk: o for o in snap.offers}
    assert sorted(by) == [6.0, 7.0, 8.0, 9.0, 10.0, 11.0, 12.0]
    assert by[9.0].stock == StockState.IN_STOCK and by[9.0].price == 10995 and by[9.0].mrp == 10995
    assert by[12.0].stock == StockState.OUT
    assert by[6.0].size_label == "UK 6 (EU 40)"
    assert all(o.seller == "Nike India" and o.seller_label == SellerLabel.BRAND for o in snap.offers)
    assert snap.style_code == "IO7953001"
    assert snap.return_days == 14
    assert "Free" in snap.delivery_text
    assert snap.url == "https://www.nike.in/nike-air-winflo-12-gtx/p/29403891"


def test_nike_search_and_category_listing():
    hits = Nike.parse_listing(load("nike_search.json.gz")["response"])
    assert hits and hits[0].store_product_id == "27765293"
    assert hits[0].price == 6296 and "P-6000" in hits[0].title
    cat = Nike.parse_listing(load("nike_category.json.gz")["response"])
    assert len(cat) == 36 and cat[0].style_code == "CW2288111"
    assert cat[0].url.startswith("https://www.nike.in/")
