"""Offline parser tests for converse.in (Shopify), captured 29 Nov 2026."""

import gzip
import json
from pathlib import Path

from sneakerping_scrapers.models import SellerLabel, StockState
from sneakerping_scrapers.stores.base import ListingRef
from sneakerping_scrapers.stores.converse import Converse, find_converse_style

FIX = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads(gzip.decompress((FIX / name).read_bytes()))


def test_converse_style_codes():
    assert find_converse_style("162050C-Black-9") == "162050C"
    assert find_converse_style("converse-chuck-70-blue-a18851c") == "A18851C"
    assert find_converse_style("hoodie") is None


def test_converse_product():
    snap = Converse.parse_product(load("converse_product.json.gz"), ListingRef("x", ""))
    by = {o.size_uk: o for o in snap.offers}
    assert sorted(by) == [float(n) for n in range(3, 13)]
    assert by[9.0].stock == StockState.IN_STOCK and by[9.0].price == 6399 and by[9.0].mrp == 6399
    assert by[12.0].stock == StockState.OUT
    assert by[9.0].size_label == "9 UK"
    assert by[9.0].seller == "Converse India" and by[9.0].seller_label == SellerLabel.BRAND
    assert snap.style_code == "162050C"
    assert snap.colour == "black/black/egret"


def test_converse_suggest():
    hits = Converse.parse_suggest(load("converse_suggest.json.gz"))
    assert len(hits) == 10
    h = hits[0]
    assert h.store_product_id == "unisex-converse-chuck-70-canvas-high-top-162050c-black"
    assert h.price == 6399 and h.style_code == "162050C" and h.available
